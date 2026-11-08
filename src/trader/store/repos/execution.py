"""Durable intent admission and tx1; receipts carry no permission to send.

E2/admission remains the producer of approvals and dispatch records. This store
checks their existing seals/bindings, fences the native whole-book ledger and
commits intent CAS + reservation + dispatch + order + audit + outbox together.
No database read can reconstruct a DispatchToken or restore LIVE authority.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING, Final
from weakref import WeakKeyDictionary

from pydantic import TypeAdapter

from trader.store.audit_db import AuditContext, AuditHead, now
from trader.store.audit_db import AuditLog as Audit
from trader.store.connection import WriterConnection
from trader.store.journal_db import DbJournal, key_text
from trader.store.migrate import require_full
from trader.store.repos.base import (
    RepositoryConflictError,
    effect_hash,
    insert_pending,
    load_row,
    outbox_pending,
    replace_pending,
)
from trader.store.repos.events import read_events
from trader.store.repos.models import (
    MAX_SQL_INT,
    AccountSnapshotRow,
    DispatchRow,
    FillRow,
    OrderEventRow,
    OrderRow,
    PositionRow,
    Record,
    RiskCheckRow,
    RiskReservationRow,
    TradeIntentRow,
    TradeLegRow,
    TradeRow,
)
from trader.store.repos.native import intent_copy, model_copy
from trader.store.repos.order_machine import decode_order
from trader.store.repos.reservations import keep_pending, last_snapshot, ledger_copy, ledger_data
from trader.store.repos.risk import append_pending, checked_record
from trader_domain.canonical_json import loads_strict
from trader_domain.contract_family import decimal_text
from trader_domain.exchange_models import OrderKind
from trader_domain.exec_ids import DispatchKey, DispatchPurpose, Ownership
from trader_domain.exec_journal import DispatchRecord, note_payload
from trader_domain.exec_machine import (
    EvidenceSource,
    LocalAction,
    LocalEvidence,
    OrderEffect,
    OrderEvidence,
    OrderRecord,
    OrderState,
    PendingOp,
    apply_evidence,
)
from trader_domain.guard_wire import GateEffect, GateOrigin, WriteRequest, decode
from trader_domain.risk_intent import RiskBook, TradeIntent, parse_intent_json
from trader_domain.risk_records import (
    JsonObject,
    RiskCheckRecord,
    canonical_json,
    content_hash,
    plain,
    plain_object,
)
from trader_domain.risk_reservations import (
    ReservationEvent,
    ReservationLedger,
    ReservationPhase,
    expire,
    mark_dispatched,
)
from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict, VerdictDecision
from trader_domain.venue_models import VenueFill, VenueOrder
from trader_domain.venues import venue_of

if TYPE_CHECKING:
    from trader.store.repos.risk_publication import PublicationRow
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import Clock


def _money(value: object) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def intent_row(intent: TradeIntent, timestamp: int) -> TradeIntentRow:
    intent = intent_copy(intent)
    values = {name: getattr(intent, name) for name in TradeIntent.model_fields}
    for name in (
        "origin",
        "action",
        "order_kind",
        "time_in_force",
        "margin_type_pref",
        "timeframe",
        "authority_kind",
    ):
        value = values.pop(name)
        values[name] = None if value is None else value.value
    for name in TradeIntentRow.money_fields:
        values[name] = _money(getattr(intent, name))
    for name in ("sizing", "protection", "authority_scope"):
        value = values.pop(name)
        values[name + "_json"] = None if value is None else canonical_json(value)
    values["evidence_refs_json"] = canonical_json(values.pop("evidence_refs"))
    body = plain_object(intent)
    return TradeIntentRow.model_validate(
        {
            **values,
            "venue_id": venue_of(intent.venue),
            "intent_id": intent.intent_id,
            "state": "RECEIVED",
            "content_hash": content_hash(body),
            "intent_json": canonical_json(body),
            "revision": 1,
            "ts_utc_ns": timestamp,
        },
        strict=True,
    )


@dataclass(frozen=True, slots=True)
class Tx1Receipt:
    dispatch_key: str
    intent_id: str
    ledger: ReservationLedger
    duplicate: bool


def _duplicate_ledger(
    writer: WriterConnection,
    ledger: ReservationLedger,
    reservation_id: str,
    event: ReservationEvent,
    clock: Clock,
) -> ReservationLedger:
    Audit(writer, clock).verify()
    replay = mark_dispatched(ledger, reservation_id, event)
    current = last_snapshot(writer, ledger.book)
    if (
        replay.faults
        or current is None
        or current.get("ledger_revision") != replay.ledger.revision
        or current.get("ledger") != plain_object(ledger_data(replay.ledger))
    ):
        raise RepositoryConflictError("DUPLICATE_COMMITTED_LEDGER_REFUSED")
    stored_ids = {
        row[0]
        for row in writer.query(
            "SELECT reservation_id FROM risk_reservation WHERE book=?", (ledger.book.value,)
        )
    }
    expected_ids = {item.spec.original.reservation_id for item in replay.ledger.items}
    if stored_ids != expected_ids:
        raise RepositoryConflictError("DUPLICATE_COMMITTED_LEDGER_REFUSED")
    for item in replay.ledger.items:
        stored = load_row(writer, RiskReservationRow, (item.spec.original.reservation_id,), clock)
        if (
            stored is None
            or stored.ledger_revision != replay.ledger.revision
            or stored.reservation_json != canonical_json(ledger_data(item))
        ):
            raise RepositoryConflictError("DUPLICATE_COMMITTED_LEDGER_REFUSED")
    # This detached native value matches the actual committed whole-book snapshot.
    # It is history data, never a reconstructed admission or LIVE authorization.
    return replay.ledger


_ABSENCE_HASH_HEX_LENGTH: Final = 64
_POSITION_KEY_LENGTH: Final = 4


@dataclass(frozen=True, slots=True)
class PositionAbsenceProof:
    """Closed replay DATA for a derived financial mirror, never exchange evidence.

    The actual native full-pass owner still authorizes the live transaction.
    Neither this object, its hash nor an audit row is an adoption capability.
    """

    before: PositionRow
    before_audit_sequence: int
    projection: PositionRow
    native_pass_sha256: str
    read_sha256: str
    financial_before_sha256: str
    financial_after_sha256: str
    boot_id: str
    started_mono_ns: int
    observed_mono_ns: int
    as_of_utc_ns: int

    def body(self) -> JsonObject:
        before, row = self.before, self.projection
        if (
            type(before) is not PositionRow
            or type(row) is not PositionRow
            or type(self.before_audit_sequence) is not int
            or self.before_audit_sequence <= 0
            or type(self.boot_id) is not str
            or not self.boot_id
            or not self.boot_id.isascii()
            or self.boot_id != self.boot_id.strip()
            or "\x00" in self.boot_id
            or any(
                type(value) is not int or value < 0
                for value in (self.started_mono_ns, self.observed_mono_ns, self.as_of_utc_ns)
            )
            or self.started_mono_ns > self.observed_mono_ns
            or not before.family.is_known
            or not before.margin_asset
            or row.book is not before.book
            or row.venue_id is not before.venue_id
            or row.venue is not before.venue
            or row.symbol != before.symbol
            or row.family is not before.family
            or row.qty_unit != before.qty_unit
            or row.margin_asset != before.margin_asset
            or row.signed_qty != 0
            or row.margin_type != "UNKNOWN"
            or row.revision != before.revision + 1
            or row.ts_utc_ns != self.as_of_utc_ns
            or any(
                getattr(row, name) is not None
                for name in (
                    "entry_price",
                    "mark_price",
                    "liquidation_price",
                    "leverage",
                    "unrealized_pnl",
                    "update_time_ms",
                    "owned_trade_id",
                )
            )
        ):
            raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_DATA_CHANGED")
        for value in (
            self.native_pass_sha256,
            self.read_sha256,
            self.financial_before_sha256,
            self.financial_after_sha256,
        ):
            if (
                type(value) is not str
                or len(value) != _ABSENCE_HASH_HEX_LENGTH
                or any(char not in "0123456789abcdef" for char in value)
            ):
                raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_HASH_CHANGED")
        return plain_object(
            {
                "format": "trader.native-position-absence.v1",
                "position_key": [
                    before.book.value,
                    before.venue_id.value,
                    before.venue.value,
                    before.symbol,
                ],
                "before": plain_object(before),
                "before_hash": effect_hash(before),
                "before_audit_sequence": self.before_audit_sequence,
                "projection_hash": effect_hash(row),
                "native_pass_sha256": self.native_pass_sha256,
                "read_sha256": self.read_sha256,
                "financial_before_sha256": self.financial_before_sha256,
                "financial_after_sha256": self.financial_after_sha256,
                "boot_id": self.boot_id,
                "started_mono_ns": self.started_mono_ns,
                "observed_mono_ns": self.observed_mono_ns,
                "as_of_utc_ns": self.as_of_utc_ns,
            }
        )


def position_absence_proof(payload: JsonObject, projection: PositionRow) -> PositionAbsenceProof:
    """Decode one exact derived-projection proof; it cannot create native custody."""
    if (
        set(payload)
        != {
            "format",
            "position_key",
            "before",
            "before_hash",
            "before_audit_sequence",
            "projection_hash",
            "native_pass_sha256",
            "read_sha256",
            "financial_before_sha256",
            "financial_after_sha256",
            "boot_id",
            "started_mono_ns",
            "observed_mono_ns",
            "as_of_utc_ns",
        }
        or payload.get("format") != "trader.native-position-absence.v1"
    ):
        raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_FORMAT_CHANGED")
    original = payload["before"]
    if type(original) is not dict:
        raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_BEFORE_REQUIRED")
    before = PositionRow.model_validate_json(canonical_json(original), strict=True)
    # Constructor validation below is deliberately strict about bool vs int.
    sequence = payload["before_audit_sequence"]
    started, observed, at = (
        payload["started_mono_ns"],
        payload["observed_mono_ns"],
        payload["as_of_utc_ns"],
    )
    values = tuple(
        payload[name]
        for name in (
            "native_pass_sha256",
            "read_sha256",
            "financial_before_sha256",
            "financial_after_sha256",
            "boot_id",
        )
    )
    if (
        type(sequence) is not int
        or type(started) is not int
        or type(observed) is not int
        or type(at) is not int
        or not all(type(value) is str for value in values)
    ):
        raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_NATIVE_TYPES_REQUIRED")
    native_pass, read, financial_before, financial_after, boot = values
    if not (
        isinstance(native_pass, str)
        and isinstance(read, str)
        and isinstance(financial_before, str)
        and isinstance(financial_after, str)
        and isinstance(boot, str)
    ):
        raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_NATIVE_TYPES_REQUIRED")
    proof = PositionAbsenceProof(
        before,
        sequence,
        projection,
        native_pass,
        read,
        financial_before,
        financial_after,
        boot,
        started,
        observed,
        at,
    )
    if proof.body() != payload:
        raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_CANONICAL_CHANGED")
    return proof


@dataclass(frozen=True, slots=True)
class OwnershipPositionObservation:
    """A strict position projection retained in the verified immutable audit chain."""

    row: PositionRow
    audit_sequence: int
    absence: PositionAbsenceProof | None = None


@dataclass(frozen=True, slots=True)
class OwnershipSnapshot:
    """One actual FULL Store observation, never admission or exchange authority."""

    book: RiskBook
    publication: PublicationRow
    observed_monotonic_ns: int
    observed_utc_ns: int
    intents: tuple[TradeIntentRow, ...]
    orders: tuple[OrderRow, ...]
    reservations: tuple[RiskReservationRow, ...]
    positions: tuple[PositionRow, ...]
    trades: tuple[TradeRow, ...]
    trade_legs: tuple[TradeLegRow, ...]
    accounts: tuple[AccountSnapshotRow, ...]
    dispatches: tuple[DispatchRow, ...]
    position_history: tuple[OwnershipPositionObservation, ...]
    order_sequences: tuple[tuple[str, int], ...]
    trade_sequences: tuple[tuple[str, int], ...]
    order_economic_sequences: tuple[tuple[str, int], ...]


def _ownership_rows[R: Record](
    writer: WriterConnection,
    cls: type[R],
    sql: str,
    book: RiskBook,
    clock: Clock,
) -> tuple[R, ...]:
    # Each caller below supplies one fixed literal SQL query and native row class.
    result = []
    for key in writer.query(sql, (book.value,)):
        row = load_row(writer, cls, tuple(key), clock)
        if row is None or getattr(row, "book", None) is not book:
            raise RepositoryConflictError("OWNERSHIP_ROW_DISAPPEARED_OR_FOREIGN")
        result.append(row)
    return tuple(result)


def _ownership_sequences(
    writer: WriterConnection, sql: str, book: RiskBook
) -> tuple[tuple[str, int], ...]:
    result = []
    for identity, sequence in writer.query(sql, (book.value,)):
        if type(identity) is not str or type(sequence) is not int or sequence < 1:
            raise RepositoryConflictError("OWNERSHIP_AUDIT_REFERENCE_REFUSED")
        result.append((identity, sequence))
    return tuple(result)


def _ownership_sent_projection(
    payload: JsonObject,
    row: OrderRow,
    sequence: int,
    prior: tuple[OrderRow, int, int] | None,
) -> None:
    # The original TX2 producer omits the key and before_hash. Bind its exact
    # transition to the verified prior row; it cannot carry a prior anchor.
    if set(payload) != {"table", "after", "effect_hash"} or prior is None:
        raise RepositoryConflictError("OWNERSHIP_ORDER_SENT_SHAPE_CHANGED")
    old, old_sequence, _ = prior
    row_values = plain_object(row)
    old_values = plain_object(old)
    for field in ("state", "revision", "ts_utc_ns"):
        del row_values[field]
        del old_values[field]
    if (
        sequence <= old_sequence
        or row.revision != old.revision + 1
        or row.state != "SENT"
        or row_values != old_values
    ):
        raise RepositoryConflictError("OWNERSHIP_ORDER_SENT_TRANSITION_CHANGED")


def _ownership_order_projection(  # noqa: C901, PLR0912 -- Preserve the original PRIMARY branches beside the two closed SYSTEM routes.
    payload: JsonObject,
    action: str,
    book: RiskBook,
    sequence: int,
    previous: dict[str, tuple[OrderRow, int, int]],
    *,
    writer: WriterConnection | None = None,
    audit: Audit | None = None,
) -> None:
    if action not in {
        "ORDER_CREATED",
        "ORDER_SENT_TO_GATE",
        "ROW_INSERT",
        "ROW_REPLACE",
        "OMS_ORDER_ACKNOWLEDGED",
        "OMS_ORDER_FILLED",
        "OMS_ORDER_OUTCOME_STATE",
        "OMS_QUERY_ORDER_RECONCILED",
        "OMS_SYSTEM_QUERY_ORDER_RECONCILED",
        "SYSTEM_ORDER_NOT_SENT",
    }:
        raise RepositoryConflictError("OWNERSHIP_ORDER_HISTORY_ACTION_REFUSED")
    after = payload.get("after")
    if type(after) is not dict:
        raise RepositoryConflictError("OWNERSHIP_ORDER_HISTORY_REFUSED")
    row = OrderRow.model_validate_json(canonical_json(after), strict=True)
    if (
        row.book is not book
        or not row.client_id
        or payload.get("table") != "order"
        or plain_object(row) != after
        or payload.get("effect_hash") != effect_hash(row)
    ):
        raise RepositoryConflictError("OWNERSHIP_ORDER_HISTORY_EFFECT_CHANGED")
    prior = previous.get(row.client_id)
    if action == "ORDER_CREATED":
        # The original DbJournal producer has exactly these three fields and no
        # explicit key. Its strict full after-image/effect supplies the native ID.
        if (
            set(payload) != {"table", "after", "effect_hash"}
            or row.revision != 1
            or prior is not None
        ):
            raise RepositoryConflictError("OWNERSHIP_ORDER_CREATION_SHAPE_CHANGED")
    elif action == "ORDER_SENT_TO_GATE":
        _ownership_sent_projection(payload, row, sequence, prior)
    elif action == "OMS_QUERY_ORDER_RECONCILED":
        _ownership_query_projection(writer, audit, payload, row, sequence, prior)
    elif action == "OMS_SYSTEM_QUERY_ORDER_RECONCILED":
        _ownership_system_query_projection(writer, audit, payload, row, sequence, prior)
    elif action == "SYSTEM_ORDER_NOT_SENT":
        _ownership_system_not_sent_projection(writer, audit, payload, row, sequence, prior)
    elif payload.get("key") != [row.client_id]:
        raise RepositoryConflictError("OWNERSHIP_ORDER_HISTORY_KEY_CHANGED")
    anchor = sequence
    if prior is not None:
        old, old_sequence, old_anchor = prior
        row_values = plain_object(row)
        old_values = plain_object(old)
        for field in ("revision", "ts_utc_ns"):
            del row_values[field]
            del old_values[field]
        if (
            sequence > old_sequence
            and row.revision == old.revision + 1
            and payload.get("before_hash") == effect_hash(old)
            and row_values == old_values
        ):
            anchor = old_anchor
    previous[row.client_id] = row, sequence, anchor


def _ownership_query_projection(  # noqa: C901, PLR0912, PLR0915 -- Keep the complete original QUERY note/fill/order/outcome causal protocol together.
    writer: WriterConnection | None,
    audit: Audit | None,
    payload: JsonObject,
    row: OrderRow,
    sequence: int,
    prior: tuple[OrderRow, int, int] | None,
) -> None:
    """Authenticate one original QUERY successor; no reconstructed send/adoption grant."""
    if (
        type(writer) is not WriterConnection
        or type(audit) is not Audit
        or audit.handle is not writer
        or not writer.transaction_active
        or prior is None
        or type(sequence) is not int
        or sequence <= 0
        or audit.payload(sequence) != payload
        or set(payload) != {"table", "key", "after", "effect_hash", "before_hash"}
    ):
        raise RepositoryConflictError("OWNERSHIP_QUERY_NATIVE_CONTEXT_REQUIRED")
    require_full(writer)
    old, old_sequence, _ = prior
    mutable = {
        "state",
        "pending_op",
        "cum_qty",
        "order_id",
        "last_source",
        "last_exchange_T",
        "er",
        "revision",
        "ts_utc_ns",
        "avg_price",
        "terminal_unfilled_qty",
    }
    if (
        payload["key"] != [row.client_id]
        or payload["before_hash"] != effect_hash(old)
        or sequence <= old_sequence
        or row.revision != old.revision + 1
        or row.ts_utc_ns < old.ts_utc_ns
        or any(
            getattr(row, name) != getattr(old, name)
            for name in OrderRow.model_fields
            if name not in mutable
        )
        or row.qty is None
        or row.cum_qty < old.cum_qty
        or row.cum_qty > row.qty
        or (old.order_id is not None and row.order_id != old.order_id)
        or (
            old.last_exchange_T is not None
            and (row.last_exchange_T is None or row.last_exchange_T < old.last_exchange_T)
        )
        or row.last_source not in {old.last_source, EvidenceSource.QUERY.value}
        or row.er != old.er
        or row.state
        not in {state.value for state in OrderState}
        - {OrderState.CREATED.value, OrderState.ACKED.value}
        or row.pending_op not in {op.value for op in PendingOp}
    ):
        raise RepositoryConflictError("OWNERSHIP_QUERY_SUCCESSOR_CHANGED")
    if row.state in {"FILLED", "CANCELED", "EXPIRED", "REJECTED"} and Fraction(
        row.terminal_unfilled_qty if row.terminal_unfilled_qty is not None else -1
    ) != Fraction(row.qty) - Fraction(row.cum_qty):
        raise RepositoryConflictError("OWNERSHIP_QUERY_TERMINAL_QUANTITY_CHANGED")

    def context(at: int, component: str) -> str:
        values = writer.query(
            "SELECT action,book,actor,component FROM audit_log WHERE seq=?", (at,)
        )
        if (
            len(values) != 1
            or values[0][1:] != (row.book.value, old.origin, component)
            or type(values[0][0]) is not str
        ):
            raise RepositoryConflictError("OWNERSHIP_QUERY_AUDIT_OWNER_CHANGED")
        return values[0][0]

    def outbox(at: int, body: JsonObject, kind: str) -> None:
        found = writer.query("SELECT seq FROM event_outbox WHERE audit_seq=?", (at,))
        if len(found) != 1 or type(found[0][0]) is not int:
            raise RepositoryConflictError("OWNERSHIP_QUERY_OUTBOX_REQUIRED")
        events = read_events(writer, after=found[0][0] - 1, limit=1)
        if (
            len(events) != 1
            or events[0].sequence != found[0][0]
            or events[0].audit_sequence != at
            or events[0].kind != kind
            or events[0].payload != body
        ):
            raise RepositoryConflictError("OWNERSHIP_QUERY_OUTBOX_CHANGED")

    if context(sequence, "execution.oms.query") != "OMS_QUERY_ORDER_RECONCILED":
        raise RepositoryConflictError("OWNERSHIP_QUERY_ACTION_CHANGED")
    # One original synchronous producer emits note -> zero/many fresh fills ->
    # order. Follow exactly that contiguous chunk, never a newest-row heuristic.
    cursor = sequence - 1
    fills: list[tuple[int, JsonObject]] = []
    while cursor > old_sequence:
        actions = writer.query("SELECT action FROM audit_log WHERE seq=?", (cursor,))
        if actions != [("OMS_QUERY_FILL_RECORDED",)]:
            break
        if context(cursor, "execution.oms.query") != "OMS_QUERY_FILL_RECORDED":
            raise RepositoryConflictError("OWNERSHIP_QUERY_FILL_ACTION_CHANGED")
        fills.append((cursor, audit.payload(cursor)))
        cursor -= 1
    if cursor <= old_sequence or context(cursor, "execution.db_journal") != "DISPATCH_EVIDENCE":
        raise RepositoryConflictError("OWNERSHIP_QUERY_ORIGINAL_NOTE_REQUIRED")
    note = audit.payload(cursor)
    if (
        set(note) != {"table", "after", "effect_hash"}
        or note["table"] != "order_event"
        or type(note["after"]) is not dict
    ):
        raise RepositoryConflictError("OWNERSHIP_QUERY_NOTE_SHAPE_CHANGED")
    event = OrderEventRow.model_validate_json(canonical_json(note["after"]), strict=True)
    if (
        plain_object(event) != note["after"]
        or effect_hash(event) != note["effect_hash"]
        or load_row(writer, OrderEventRow, (event.event_id,), audit.clock) != event
        or writer.query("SELECT audit_seq FROM order_event WHERE event_id=?", (event.event_id,))
        != [(cursor,)]
        or event.source != EvidenceSource.QUERY.value
        or event.event_kind != "OrderEvidence"
        or event.client_id != row.client_id
        or (event.book, event.venue_id, event.venue, event.symbol)
        != (row.book, row.venue_id, row.venue, row.symbol)
        or event.dispatch_key is None
    ):
        raise RepositoryConflictError("OWNERSHIP_QUERY_PHYSICAL_NOTE_CHANGED")
    encoded = event.evidence_json.encode("ascii")
    document = loads_strict(encoded)
    if type(document) is not dict or set(document) != {"key", "evidence"}:
        raise RepositoryConflictError("OWNERSHIP_QUERY_EVIDENCE_SHAPE_CHANGED")
    key = TypeAdapter(DispatchKey).validate_json(canonical_json(document["key"]), strict=True)
    evidence = TypeAdapter(OrderEvidence).validate_json(
        canonical_json(document["evidence"]), strict=True
    )
    if (
        note_payload(key, evidence) != encoded
        or event.evidence_hash != content_hash(document)
        or event.event_id != content_hash({"dk": key_text(key), "evidence": document})
        or event.dispatch_key != key_text(key)
        or key.purpose is not DispatchPurpose.PRIMARY
        or (key.intent_id, key.purpose.value, key.attempt)
        != (row.intent_id, row.purpose, row.attempt)
        or evidence.source is not EvidenceSource.QUERY
        or evidence.event is not None
        or evidence.result is None
        or type(evidence.result.snapshot) is not VenueOrder
        or evidence.client_id != row.client_id
        or (
            evidence.scope.book,
            evidence.scope.venue_id,
            evidence.scope.segment,
            evidence.key.symbol,
            evidence.family,
        )
        != (row.book, row.venue_id, row.venue, row.symbol, row.family)
    ):
        raise RepositoryConflictError("OWNERSHIP_QUERY_ORIGINAL_EVIDENCE_CHANGED")
    dispatch = load_row(writer, DispatchRow, (event.dispatch_key,), audit.clock)
    if dispatch is None:
        raise RepositoryConflictError("OWNERSHIP_QUERY_DISPATCH_REQUIRED")
    native = DispatchRecord.from_body(loads_strict(dispatch.record_json.encode("ascii")))
    if (
        native.key != key
        or native.client_id != row.client_id
        or native.scope != evidence.scope
        or native.instrument != evidence.key
        or native.family != row.family
        or (
            dispatch.client_id,
            dispatch.intent_id,
            dispatch.purpose,
            dispatch.attempt,
            dispatch.slice,
            dispatch.origin,
        )
        != (row.client_id, key.intent_id, key.purpose.value, key.attempt, key.slice, old.origin)
        or (dispatch.book, dispatch.venue_id, dispatch.venue, dispatch.symbol, dispatch.family)
        != (row.book, row.venue_id, row.venue, row.symbol, row.family)
    ):
        raise RepositoryConflictError("OWNERSHIP_QUERY_NATIVE_DISPATCH_CHANGED")
    snapshot = evidence.result.snapshot
    if (
        (snapshot.client_id is not None and snapshot.client_id != row.client_id)
        or (snapshot.client_id is None and old.order_id != snapshot.order_id)
        or (row.order_id is not None and snapshot.order_id != row.order_id)
        or (snapshot.scope, snapshot.key, snapshot.family)
        != (evidence.scope, evidence.key, evidence.family)
        or snapshot.quantity != row.qty
        or (snapshot.average_price is not None and row.avg_price != snapshot.average_price)
    ):
        raise RepositoryConflictError("OWNERSHIP_QUERY_NATIVE_ORDER_CHANGED")
    quantity = Fraction(0)
    seen: set[tuple[str, ...]] = set()
    for at, body in fills:
        if (
            set(body)
            != {
                "table",
                "key",
                "after",
                "effect_hash",
                "dispatch_key",
                "effects",
                "order",
                "query_event_id",
                "query_evidence_json",
                "reception",
            }
            or type(body["after"]) is not dict
        ):
            raise RepositoryConflictError("OWNERSHIP_QUERY_FILL_SHAPE_CHANGED")
        fill = FillRow.model_validate_json(canonical_json(body["after"]), strict=True)
        fill_key = (fill.venue_id.value, fill.venue.value, fill.symbol, fill.trade_id)
        if (
            body["table"] != "fill"
            or body["key"] != list(fill_key)
            or fill_key in seen
            or plain_object(fill) != body["after"]
            or effect_hash(fill) != body["effect_hash"]
            or load_row(writer, FillRow, fill_key, audit.clock) != fill
            or writer.query(
                "SELECT audit_seq FROM fill WHERE venue_id=? AND venue=? "
                "AND symbol=? AND trade_id=?",
                fill_key,
            )
            != [(at,)]
            or (fill.book, fill.venue_id, fill.venue, fill.symbol, fill.client_id, fill.order_id)
            != (row.book, row.venue_id, row.venue, row.symbol, row.client_id, row.order_id)
            or fill.qty <= 0
            or body["dispatch_key"] != event.dispatch_key
            or body["query_event_id"] != event.event_id
            or body["query_evidence_json"] != event.evidence_json
            or body["order"] != payload
            or body["effects"]
            != [
                {"kind": "PROTECT_FILL", "quantity": plain(fill.qty)},
                {"kind": "VERIFY_ORDER", "quantity": None},
            ]
        ):
            raise RepositoryConflictError("OWNERSHIP_QUERY_FILL_CAUSE_CHANGED")
        seen.add(fill_key)
        quantity += Fraction(fill.qty)
        outbox(at, body, "ORDER_FILLED" if row.state == "FILLED" else "ORDER_PARTIAL_FILL")
    if quantity != Fraction(row.cum_qty) - Fraction(old.cum_qty):
        raise RepositoryConflictError("OWNERSHIP_QUERY_FILL_DELTA_CHANGED")
    # A new nonterminal query with no fresh fills legitimately has no outbox.
    # Terminal producers may first close SENT, or retain an already closed row.
    following = sequence + 1
    actions = writer.query("SELECT action FROM audit_log WHERE seq=?", (following,))
    if row.state in {"FILLED", "CANCELED", "EXPIRED", "REJECTED"} and actions == [
        ("DISPATCH_OUTCOME",)
    ]:
        closed = audit.payload(following)
        if closed.get("key") == event.dispatch_key:
            if (
                context(following, "execution.db_journal") != "DISPATCH_OUTCOME"
                or set(closed) != {"table", "key", "after", "effect_hash", "exchange_outcome"}
                or type(closed["after"]) is not dict
            ):
                raise RepositoryConflictError("OWNERSHIP_QUERY_DISPATCH_CLOSE_CHANGED")
            after = DispatchRow.model_validate_json(canonical_json(closed["after"]), strict=True)
            if (
                closed["table"] != "dispatch"
                or closed["exchange_outcome"] is not None
                or plain_object(after) != closed["after"]
                or effect_hash(after) != closed["effect_hash"]
                or after.dk != event.dispatch_key
                or after.state != "OUTCOME"
                or after.record_json != dispatch.record_json
            ):
                raise RepositoryConflictError("OWNERSHIP_QUERY_DISPATCH_CLOSE_CHANGED")
            following += 1
    kinds = {
        "CANCELED": "ORDER_CANCELED",
        "EXPIRED": "ORDER_EXPIRED",
        "REJECTED": "ORDER_REJECTED",
        "UNKNOWN": "ORDER_OUTCOME_UNKNOWN",
    }
    if row.state in kinds:
        if context(following, "execution.oms.query") != "OMS_QUERY_OUTCOME_RECORDED":
            raise RepositoryConflictError("OWNERSHIP_QUERY_OUTCOME_REQUIRED")
        outcome = audit.payload(following)
        if (
            set(outcome) != {"dispatch_key", "cause_event_id", "kind", "effects", "order"}
            or outcome["dispatch_key"] != event.dispatch_key
            or outcome["cause_event_id"] != event.event_id
            or outcome["kind"] != kinds[row.state]
            or outcome["order"] != payload
        ):
            raise RepositoryConflictError("OWNERSHIP_QUERY_OUTCOME_CHANGED")
        effects = TypeAdapter(tuple[OrderEffect, ...]).validate_json(
            canonical_json(outcome["effects"]), strict=True
        )
        if [
            {"kind": effect.kind.value, "quantity": plain(effect.quantity)} for effect in effects
        ] != outcome["effects"]:
            raise RepositoryConflictError("OWNERSHIP_QUERY_OUTCOME_EFFECTS_CHANGED")
        outbox(following, outcome, kinds[row.state])


# These codecs describe historical SQL DATA. Neither format issues a native
# Source context; V2 admission belongs to the original Engine/Task producer.
_SYSTEM_OWNERSHIP_EVIDENCE: TypeAdapter[LocalEvidence | OrderEvidence] = TypeAdapter(
    LocalEvidence | OrderEvidence
)
_SYSTEM_OWNERSHIP_EFFECTS = TypeAdapter(tuple[OrderEffect, ...])
_SYSTEM_OWNERSHIP_FILL = TypeAdapter(VenueFill)
_SYSTEM_OWNERSHIP_SHA256_LENGTH = 64
_SYSTEM_OWNERSHIP_FORMATS = {
    "SYSTEM_ORDER_SNAPSHOT": "trader.native-system-order.v1",
    "SYSTEM_ORDER_SNAPSHOT_V2": "trader.native-system-order.v2",
}

type _SystemOwnershipSnapshot = tuple[
    DispatchRecord,
    OrderRecord,
    OrderRecord,
    LocalEvidence | OrderEvidence,
    tuple[OrderEffect, ...],
    JsonObject,
]


def _ownership_system_context(
    writer: WriterConnection,
    audit: Audit,
    row: OrderRow,
    at: int,
    component: str,
    action: str | None = None,
) -> JsonObject:
    found = writer.query("SELECT action,book,actor,component FROM audit_log WHERE seq=?", (at,))
    if (
        type(at) is not int
        or at <= 0
        or len(found) != 1
        or found[0][1:] != (row.book.value, "SYSTEM", component)
        or type(found[0][0]) is not str
        or (action is not None and found[0][0] != action)
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_AUDIT_OWNER_CHANGED")
    return audit.payload(at)


def _ownership_system_outbox(
    writer: WriterConnection,
    row: OrderRow,
    at: int,
    body: JsonObject,
    kind: str,
) -> None:
    found = writer.query("SELECT seq FROM event_outbox WHERE audit_seq=?", (at,))
    if len(found) != 1 or type(found[0][0]) is not int:
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_OUTBOX_REQUIRED")
    events = read_events(writer, after=found[0][0] - 1, limit=1)
    if (
        len(events) != 1
        or events[0].sequence != found[0][0]
        or events[0].audit_sequence != at
        or events[0].kind != kind
        or events[0].payload != body
        or row.book is not RiskBook.LIVE
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_OUTBOX_CHANGED")


def _ownership_system_row_matches(
    row: OrderRow,
    order: OrderRecord,
    record: DispatchRecord,
) -> bool:
    return (
        order.state is not None
        and (row.client_id, row.intent_id, row.purpose, row.attempt)
        == (order.client_id, record.key.intent_id, record.key.purpose.value, record.key.attempt)
        and (row.book, row.venue_id, row.venue, row.symbol, row.family)
        == (
            order.scope.book,
            order.scope.venue_id,
            order.key.segment,
            order.key.symbol,
            order.family,
        )
        and row.qty == order.quantity
        and row.state == order.state.value
        and row.pending_op == order.pending_op.value
        and row.cum_qty == order.cumulative_quantity
        and row.order_id == order.order_id
        and row.last_source == (None if order.last_source is None else order.last_source.value)
        and row.last_exchange_T == order.last_exchange_ms
        and row.er == order.expiry_reason_raw
    )


def _ownership_system_successor(
    writer: WriterConnection | None,
    audit: Audit | None,
    payload: JsonObject,
    row: OrderRow,
    sequence: int,
    prior: tuple[OrderRow, int, int] | None,
    *,
    not_sent: bool,
) -> tuple[WriterConnection, Audit, OrderRow, int]:
    if (
        type(writer) is not WriterConnection
        or type(audit) is not Audit
        or audit.handle is not writer
        or not writer.transaction_active
        or prior is None
        or type(sequence) is not int
        or sequence <= 0
        or audit.payload(sequence) != payload
        or set(payload) != {"table", "key", "after", "effect_hash", "before_hash"}
        or row.book is not RiskBook.LIVE
        or row.origin != "SYSTEM"
        or row.purpose == DispatchPurpose.PRIMARY.value
        or row.reservation_id is not None
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_NATIVE_CONTEXT_REQUIRED")
    require_full(writer)
    old, old_sequence, _ = prior
    mutable = (
        {"state", "revision", "ts_utc_ns"}
        if not_sent
        else {
            "state",
            "pending_op",
            "cum_qty",
            "order_id",
            "last_source",
            "last_exchange_T",
            "er",
            "revision",
            "ts_utc_ns",
            "avg_price",
            "terminal_unfilled_qty",
        }
    )
    if (
        payload["key"] != [row.client_id]
        or payload["before_hash"] != effect_hash(old)
        or sequence <= old_sequence
        or row.revision != old.revision + 1
        or row.ts_utc_ns < old.ts_utc_ns
        or any(
            getattr(row, name) != getattr(old, name)
            for name in OrderRow.model_fields
            if name not in mutable
        )
        or row.qty is None
        or row.qty <= 0
        or row.cum_qty < old.cum_qty
        or row.cum_qty > row.qty
        or (old.order_id is not None and row.order_id != old.order_id)
        or (
            old.last_exchange_T is not None
            and (row.last_exchange_T is None or row.last_exchange_T < old.last_exchange_T)
        )
        or row.er != old.er
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_SUCCESSOR_CHANGED")
    return writer, audit, old, old_sequence


def _ownership_system_dispatch(
    writer: WriterConnection,
    audit: Audit,
    row: OrderRow,
    encoded: object,
) -> tuple[DispatchRecord, DispatchRow]:
    if type(encoded) is not str:
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_DISPATCH_DOCUMENT_REQUIRED")
    record = DispatchRecord.from_body(loads_strict(encoded.encode("ascii")))
    physical = load_row(writer, DispatchRow, (key_text(record.key),), audit.clock)
    if (
        canonical_json(record.body()) != encoded
        or physical is None
        or physical.record_json != encoded
        or row.kind != OrderKind.ORDER.value
        or record.kind is not OrderKind.ORDER
        or record.origin is not GateOrigin.SYSTEM
        or record.scope.book is not RiskBook.LIVE
        or not record.reduce_only
        or record.key.purpose is DispatchPurpose.PRIMARY
        or record.quantity is None
        or record.quantity <= 0
        or record.side is None
        or record.client_id is None
        or record.trade_id is None
        or (row.client_id, row.intent_id, row.purpose, row.attempt, row.side, row.qty)
        != (
            record.client_id,
            record.key.intent_id,
            record.key.purpose.value,
            record.key.attempt,
            record.side.value,
            record.quantity,
        )
        or (row.book, row.venue_id, row.venue, row.symbol, row.family)
        != (
            record.scope.book,
            record.scope.venue_id,
            record.scope.segment,
            record.instrument.symbol,
            record.family,
        )
        or row.reduce_only is not True
        or row.reservation_id is not None
        or (
            physical.client_id,
            physical.intent_id,
            physical.purpose,
            physical.attempt,
            physical.slice,
            physical.origin,
            physical.kind,
            physical.side,
            physical.qty,
            physical.reduce_only,
            physical.trade_id,
        )
        != (
            record.client_id,
            record.key.intent_id,
            record.key.purpose.value,
            record.key.attempt,
            record.key.slice,
            record.origin.value,
            record.kind.value,
            record.side.value,
            record.quantity,
            record.reduce_only,
            record.trade_id,
        )
        or (physical.book, physical.venue_id, physical.venue, physical.symbol, physical.family)
        != (
            record.scope.book,
            record.scope.venue_id,
            record.scope.segment,
            record.instrument.symbol,
            record.family,
        )
        or physical.request_hash != record.request_hash
        or physical.canonical_request != record.canonical_request.decode("ascii")
        or physical.gate_request_sha256 != record.gate_request_sha256
        or physical.tx2_boot_id != record.tx2_boot_id
        or physical.horizon_local_ns != record.horizon_local_ns
        or physical.recv_window_ms != record.recv_window_ms
        or physical.journal_source != record.journal_source
        or physical.safety_exit != record.safety_exit
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_NATIVE_DISPATCH_CHANGED")
    wire = decode(WriteRequest, record.canonical_request)
    if (
        wire.venue is not record.scope.venue_id
        or wire.client_id != record.client_id
        or wire.intent_id != record.key.intent_id
        or wire.params.get("side") != record.side.value
        or wire.params.get("quantity") != decimal_text(record.quantity)
        or wire.params.get("reduceOnly") != "true"
        or wire.envelope is None
        or wire.envelope.origin is not GateOrigin.SYSTEM
        or wire.envelope.effect is not GateEffect.RISK_REDUCING
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_ORIGINAL_REQUEST_CHANGED")
    return record, physical


def _ownership_system_snapshot(
    writer: WriterConnection,
    audit: Audit,
    row: OrderRow,
    at: int,
    stage: str,
) -> _SystemOwnershipSnapshot:
    body = _ownership_system_context(writer, audit, row, at, "execution.system_orders")
    metadata = writer.query("SELECT action,input_ref FROM audit_log WHERE seq=?", (at,))
    if (
        len(metadata) != 1
        or metadata[0][0] not in _SYSTEM_OWNERSHIP_FORMATS
        or set(body) != {"format", "dispatch", "before", "after", "stage", "evidence", "effects"}
        or body["format"] != _SYSTEM_OWNERSHIP_FORMATS[metadata[0][0]]
        or stage not in {"QUERY", "NOT_SENT"}
        or body["stage"] != stage
        or type(body["before"]) is not str
        or type(body["after"]) is not str
        or type(body["evidence"]) is not str
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_SNAPSHOT_SHAPE_CHANGED")
    record, _physical = _ownership_system_dispatch(writer, audit, row, body["dispatch"])
    if metadata[0][1] != record.request_hash:
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_SNAPSHOT_DISPATCH_CHANGED")
    before, after = decode_order(body["before"]), decode_order(body["after"])
    evidence = _SYSTEM_OWNERSHIP_EVIDENCE.validate_json(body["evidence"], strict=True)
    # Exact Pydantic evidence/effect bytes are kept separately from the journal's
    # canonical Decimal text. Equal typed values need not have equal raw lexemes.
    if (
        canonical_json(
            loads_strict(_SYSTEM_OWNERSHIP_EVIDENCE.dump_json(evidence, warnings="error"))
        )
        != body["evidence"]
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_SNAPSHOT_EVIDENCE_CHANGED")
    if (
        (stage == "QUERY" and type(evidence) is not OrderEvidence)
        or (
            stage == "NOT_SENT"
            and (type(evidence) is not LocalEvidence or evidence.action is not LocalAction.NOT_SENT)
        )
        or any(
            (order.scope, order.key, order.family, order.client_id, order.quantity)
            != (record.scope, record.instrument, record.family, record.client_id, record.quantity)
            for order in (before, after)
        )
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_SNAPSHOT_CAUSE_CHANGED")
    expected, effects = apply_evidence(before, evidence)
    if after != expected or body["effects"] != loads_strict(
        _SYSTEM_OWNERSHIP_EFFECTS.dump_json(effects, warnings="error")
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_SNAPSHOT_REDUCER_CHANGED")
    # This is the immediate predecessor in the original per-request audit chain,
    # not a choice of a newest venue result or a donated row as authority.
    previous = writer.query(
        "SELECT seq FROM audit_log WHERE action IN (?,?) AND input_ref=? AND seq<? "
        "ORDER BY seq DESC LIMIT 1",
        ("SYSTEM_ORDER_SNAPSHOT", "SYSTEM_ORDER_SNAPSHOT_V2", record.request_hash, at),
    )
    if len(previous) != 1 or type(previous[0][0]) is not int:
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_SNAPSHOT_PREDECESSOR_REQUIRED")
    prior_body = _ownership_system_context(
        writer, audit, row, previous[0][0], "execution.system_orders"
    )
    previous_metadata = writer.query(
        "SELECT action,input_ref FROM audit_log WHERE seq=?", (previous[0][0],)
    )
    if (
        set(prior_body) != set(body)
        or len(previous_metadata) != 1
        or previous_metadata[0][0] not in _SYSTEM_OWNERSHIP_FORMATS
        or previous_metadata[0][1] != record.request_hash
        or prior_body["format"] != _SYSTEM_OWNERSHIP_FORMATS[previous_metadata[0][0]]
        or prior_body["format"] != body["format"]
        or type(prior_body["stage"]) is not str
        or prior_body["stage"] not in {"CREATED", "CLAIMED", "NOT_SENT", "QUERY"}
        or prior_body["dispatch"] != body["dispatch"]
        or prior_body["after"] != body["before"]
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_SNAPSHOT_PREDECESSOR_CHANGED")
    _ownership_system_outbox(writer, row, previous[0][0], prior_body, previous_metadata[0][0])
    _ownership_system_outbox(writer, row, at, body, metadata[0][0])
    return record, before, after, evidence, effects, body


def _ownership_system_note(
    writer: WriterConnection,
    audit: Audit,
    row: OrderRow,
    old: OrderRow,
    at: int,
    snapshot_data: _SystemOwnershipSnapshot,
) -> OrderEventRow:
    record, before, after, evidence, _, _ = snapshot_data
    if type(evidence) is not OrderEvidence:
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_NOTE_EVIDENCE_REQUIRED")
    note = _ownership_system_context(
        writer, audit, row, at, "execution.db_journal", "DISPATCH_EVIDENCE"
    )
    if (
        set(note) != {"table", "after", "effect_hash"}
        or note["table"] != "order_event"
        or type(note["after"]) is not dict
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_NOTE_SHAPE_CHANGED")
    event = OrderEventRow.model_validate_json(canonical_json(note["after"]), strict=True)
    encoded = note_payload(record.key, evidence)
    document = loads_strict(encoded)
    snapshot = None if evidence.result is None else evidence.result.snapshot
    if (
        plain_object(event) != note["after"]
        or effect_hash(event) != note["effect_hash"]
        or load_row(writer, OrderEventRow, (event.event_id,), audit.clock) != event
        or writer.query("SELECT audit_seq FROM order_event WHERE event_id=?", (event.event_id,))
        != [(at,)]
        or event.evidence_json != encoded.decode("ascii")
        or event.evidence_hash != content_hash(document)
        or event.event_id != content_hash({"dk": key_text(record.key), "evidence": document})
        or event.dispatch_key != key_text(record.key)
        or event.client_id != row.client_id
        or event.source != EvidenceSource.QUERY.value
        or event.event_kind != "OrderEvidence"
        or (event.book, event.venue_id, event.venue, event.symbol)
        != (row.book, row.venue_id, row.venue, row.symbol)
        or evidence.source is not EvidenceSource.QUERY
        or evidence.event is not None
        or evidence.scope != record.scope
        or evidence.key != record.instrument
        or evidence.family != record.family
        or evidence.client_id != row.client_id
        or type(snapshot) is not VenueOrder
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_PHYSICAL_NOTE_CHANGED")
    if (
        snapshot.scope != record.scope
        or snapshot.key != record.instrument
        or snapshot.family != record.family
        or snapshot.side is not record.side
        or snapshot.quantity != record.quantity
        or snapshot.reduce_only is not True
        or (snapshot.client_id is not None and snapshot.client_id != row.client_id)
        or (snapshot.client_id is None and before.order_id != snapshot.order_id)
        or (after.order_id is not None and after.order_id != snapshot.order_id)
        or row.avg_price
        != (old.avg_price if snapshot.average_price is None else snapshot.average_price)
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_NATIVE_ORDER_CHANGED")
    return event


def _ownership_system_fills(
    writer: WriterConnection,
    audit: Audit,
    row: OrderRow,
    payload: JsonObject,
    event: OrderEventRow,
    fills: list[tuple[int, JsonObject]],
    snapshot: _SystemOwnershipSnapshot,
) -> None:
    record, before, _after, _evidence, effects, _body = snapshot
    quantity = Fraction(0)
    seen: set[tuple[str, ...]] = set()
    rendered = [
        {"kind": effect.kind.value, "quantity": plain(effect.quantity)} for effect in effects
    ]
    for at, body in fills:
        if (
            set(body)
            != {
                "table",
                "key",
                "after",
                "effect_hash",
                "dispatch_key",
                "effects",
                "order",
                "query_event_id",
                "query_evidence_json",
                "reception",
            }
            or type(body["after"]) is not dict
        ):
            raise RepositoryConflictError("OWNERSHIP_SYSTEM_FILL_SHAPE_CHANGED")
        fill = FillRow.model_validate_json(canonical_json(body["after"]), strict=True)
        key = (fill.venue_id.value, fill.venue.value, fill.symbol, fill.trade_id)
        if (
            body["table"] != "fill"
            or body["key"] != list(key)
            or key in seen
            or plain_object(fill) != body["after"]
            or effect_hash(fill) != body["effect_hash"]
            or load_row(writer, FillRow, key, audit.clock) != fill
            or writer.query(
                "SELECT audit_seq FROM fill WHERE venue_id=? AND venue=? "
                "AND symbol=? AND trade_id=?",
                key,
            )
            != [(at,)]
            or (fill.book, fill.venue_id, fill.venue, fill.symbol, fill.client_id, fill.order_id)
            != (row.book, row.venue_id, row.venue, row.symbol, row.client_id, row.order_id)
            or fill.qty <= 0
            or fill.ownership != Ownership.OWN.value
            or fill.trade_ref != record.trade_id
            or record.side is None
            or fill.side != record.side.value
            or body["dispatch_key"] != event.dispatch_key
            or body["query_event_id"] != event.event_id
            or body["query_evidence_json"] != event.evidence_json
            or body["order"] != payload
            or body["effects"] != rendered
        ):
            raise RepositoryConflictError("OWNERSHIP_SYSTEM_FILL_CAUSE_CHANGED")
        receipt = body["reception"]
        if type(receipt) is not dict or set(receipt) != {
            "format",
            "book",
            "venue_id",
            "segment",
            "boot_id",
            "received_mono_ns",
            "result_sha256",
            "fill_json",
        }:
            raise RepositoryConflictError("OWNERSHIP_SYSTEM_RECEPTION_SHAPE_CHANGED")
        digest, mono, fill_json = (
            receipt["result_sha256"],
            receipt["received_mono_ns"],
            receipt["fill_json"],
        )
        if (
            receipt["format"] != "trader.native-query-fill-observation.v1"
            or (receipt["book"], receipt["venue_id"], receipt["segment"], receipt["boot_id"])
            != (row.book.value, row.venue_id.value, row.venue.value, record.tx2_boot_id)
            or type(mono) is not int
            or not 0 <= mono <= MAX_SQL_INT
            or type(digest) is not str
            or len(digest) != _SYSTEM_OWNERSHIP_SHA256_LENGTH
            or any(c not in "0123456789abcdef" for c in digest)
            or type(fill_json) is not str
        ):
            raise RepositoryConflictError("OWNERSHIP_SYSTEM_RECEPTION_IDENTITY_CHANGED")
        captured = _SYSTEM_OWNERSHIP_FILL.validate_json(fill_json, strict=True)
        if canonical_json(
            loads_strict(_SYSTEM_OWNERSHIP_FILL.dump_json(captured, warnings="error"))
        ) != fill_json or (
            captured.scope.book,
            captured.scope.venue_id,
            captured.key.segment,
            captured.key.symbol,
            captured.trade_id,
            captured.order_id,
            captured.client_id,
            captured.side.value,
            captured.quantity,
            captured.price,
            captured.commission,
            captured.commission_asset,
            captured.realized_pnl,
            captured.event_time_ms,
            captured.ownership.value,
        ) != (
            fill.book,
            fill.venue_id,
            fill.venue,
            fill.symbol,
            fill.trade_id,
            fill.order_id,
            fill.client_id,
            fill.side,
            fill.qty,
            fill.price,
            fill.commission,
            fill.commission_asset,
            fill.realized_pnl,
            fill.event_time_ms,
            fill.ownership,
        ):
            raise RepositoryConflictError("OWNERSHIP_SYSTEM_RECEPTION_FILL_CHANGED")
        _ownership_system_outbox(
            writer, row, at, body, "ORDER_FILLED" if row.state == "FILLED" else "ORDER_PARTIAL_FILL"
        )
        quantity += Fraction(fill.qty)
        seen.add(key)
    if quantity != Fraction(row.cum_qty) - Fraction(before.cumulative_quantity):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_FILL_DELTA_CHANGED")


def _ownership_system_dispatch_outcome(
    writer: WriterConnection,
    audit: Audit,
    row: OrderRow,
    record: DispatchRecord,
    *,
    note_sequence: int,
    following: int,
    evidence: OrderEvidence,
) -> None:
    references = writer.query("SELECT audit_seq FROM dispatch WHERE dk=?", (key_text(record.key),))
    physical = load_row(writer, DispatchRow, (key_text(record.key),), audit.clock)
    if physical is None or len(references) != 1 or type(references[0][0]) is not int:
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_DISPATCH_OUTCOME_REQUIRED")
    at = references[0][0]
    if row.state not in {"FILLED", "CANCELED", "REJECTED", "EXPIRED"}:
        # UNKNOWN/nonterminal never invents a close. An earlier genuine outcome
        # is not re-opened by a later uncertain query.
        if at == following:
            raise RepositoryConflictError("OWNERSHIP_SYSTEM_UNEXPECTED_DISPATCH_OUTCOME")
        return
    if physical.state != "OUTCOME" or not (at == following or at < note_sequence):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_DISPATCH_OUTCOME_REQUIRED")
    body = _ownership_system_context(
        writer, audit, row, at, "execution.db_journal", "DISPATCH_OUTCOME"
    )
    if (
        set(body) != {"table", "key", "after", "effect_hash", "exchange_outcome"}
        or body["table"] != "dispatch"
        or body["key"] != key_text(record.key)
        or body["after"] != plain_object(physical)
        or body["effect_hash"] != effect_hash(physical)
        or body["exchange_outcome"] is not None
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_DISPATCH_OUTCOME_CHANGED")
    if at == following:
        result = evidence.result
        expected_class = (
            None if row.state == "FILLED" or result is None else result.outcome.outcome_class.value
        )
        if physical.outcome_class != expected_class or physical.exchange_id != row.order_id:
            raise RepositoryConflictError("OWNERSHIP_SYSTEM_DISPATCH_OUTCOME_CAUSE_CHANGED")


def _ownership_system_query_projection(
    writer: WriterConnection | None,
    audit: Audit | None,
    payload: JsonObject,
    row: OrderRow,
    sequence: int,
    prior: tuple[OrderRow, int, int] | None,
) -> None:
    writer, audit, old, old_sequence = _ownership_system_successor(
        writer, audit, payload, row, sequence, prior, not_sent=False
    )
    if (
        _ownership_system_context(
            writer,
            audit,
            row,
            sequence,
            "execution.oms.system_query",
            "OMS_SYSTEM_QUERY_ORDER_RECONCILED",
        )
        != payload
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_QUERY_PAYLOAD_CHANGED")
    snapshot = _ownership_system_snapshot(writer, audit, row, sequence + 1, "QUERY")
    record, before, after, evidence, effects, _ = snapshot
    if (
        type(evidence) is not OrderEvidence
        or not _ownership_system_row_matches(old, before, record)
        or not _ownership_system_row_matches(row, after, record)
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_QUERY_ROW_CHANGED")
    if row.qty is None:
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_TERMINAL_QUANTITY_CHANGED")
    if (
        row.state not in {"FILLED", "CANCELED", "REJECTED", "EXPIRED"}
        and row.terminal_unfilled_qty != old.terminal_unfilled_qty
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_TERMINAL_QUANTITY_CHANGED")
    if row.state in {"FILLED", "CANCELED", "REJECTED", "EXPIRED"} and Fraction(
        -1 if row.terminal_unfilled_qty is None else row.terminal_unfilled_qty
    ) != Fraction(row.qty) - Fraction(row.cum_qty):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_TERMINAL_QUANTITY_CHANGED")
    cursor, fills = sequence - 1, []
    while cursor > old_sequence:
        if writer.query("SELECT action FROM audit_log WHERE seq=?", (cursor,)) != [
            ("OMS_SYSTEM_QUERY_FILL_RECORDED",)
        ]:
            break
        fills.append(
            (
                cursor,
                _ownership_system_context(
                    writer,
                    audit,
                    row,
                    cursor,
                    "execution.oms.system_query",
                    "OMS_SYSTEM_QUERY_FILL_RECORDED",
                ),
            )
        )
        cursor -= 1
    if cursor <= old_sequence:
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_ORIGINAL_NOTE_REQUIRED")
    event = _ownership_system_note(writer, audit, row, old, cursor, snapshot)
    _ownership_system_fills(writer, audit, row, payload, event, fills, snapshot)
    rendered = [
        {"kind": effect.kind.value, "quantity": plain(effect.quantity)} for effect in effects
    ]
    retained = _ownership_system_context(
        writer, audit, row, sequence + 2, "execution.oms.system_query", "OMS_SYSTEM_QUERY_EFFECTS"
    )
    if (
        set(retained) != {"dispatch_key", "cause_event_id", "effects", "order"}
        or retained["dispatch_key"] != event.dispatch_key
        or retained["cause_event_id"] != event.event_id
        or retained["effects"] != rendered
        or retained["order"] != payload
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_RETAINED_EFFECTS_CHANGED")
    _ownership_system_outbox(writer, row, sequence + 2, retained, "SYSTEM_ORDER_EFFECTS")
    _ownership_system_dispatch_outcome(
        writer, audit, row, record, note_sequence=cursor, following=sequence + 3, evidence=evidence
    )


def _ownership_system_not_sent_projection(
    writer: WriterConnection | None,
    audit: Audit | None,
    payload: JsonObject,
    row: OrderRow,
    sequence: int,
    prior: tuple[OrderRow, int, int] | None,
) -> None:
    writer, audit, old, old_sequence = _ownership_system_successor(
        writer, audit, payload, row, sequence, prior, not_sent=True
    )
    if (
        _ownership_system_context(
            writer, audit, row, sequence, "execution.system_orders", "SYSTEM_ORDER_NOT_SENT"
        )
        != payload
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_NOT_SENT_PAYLOAD_CHANGED")
    record, before, after, evidence, _, _ = _ownership_system_snapshot(
        writer, audit, row, sequence + 1, "NOT_SENT"
    )
    if (
        type(evidence) is not LocalEvidence
        or evidence.action is not LocalAction.NOT_SENT
        or before.state is not OrderState.CREATED
        or after.state is not OrderState.REJECTED
        or old.state != "CREATED"
        or row.state != "REJECTED"
        or old.cum_qty != 0
        or row.cum_qty != 0
        or not _ownership_system_row_matches(old, before, record)
        or not _ownership_system_row_matches(row, after, record)
        or sequence - 1 <= old_sequence
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_NOT_SENT_STATE_CHANGED")
    body = _ownership_system_context(
        writer, audit, row, sequence - 1, "execution.db_journal", "DISPATCH_NOT_SENT"
    )
    physical = load_row(writer, DispatchRow, (key_text(record.key),), audit.clock)
    if (
        physical is None
        or physical.state != "NOT_SENT"
        or writer.query("SELECT audit_seq FROM dispatch WHERE dk=?", (key_text(record.key),))
        != [(sequence - 1,)]
        or set(body) != {"table", "key", "after", "effect_hash", "exchange_outcome"}
        or body["table"] != "dispatch"
        or body["key"] != key_text(record.key)
        or body["after"] != plain_object(physical)
        or body["effect_hash"] != effect_hash(physical)
        or body["exchange_outcome"] is not None
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_NOT_SENT_DISPATCH_CHANGED")


@dataclass(frozen=True, slots=True)
class OwnershipSystemQueryCause:
    """Original audited projection DATA; no current query or close permission."""

    book: RiskBook
    client_id: str
    before: OrderRow
    before_sequence: int
    before_economic_sequence: int
    after: OrderRow
    query_sequence: int
    query_row_hash: str


@dataclass(frozen=True, slots=True)
class _OwnershipHistory:
    """The book's order/position audit projection as of one verified audit head."""

    sequence: int
    row_hash: str
    observations: list[OwnershipPositionObservation]
    projections: dict[str, tuple[OrderRow, int, int]]
    position_projections: dict[tuple[str, str, str, str], tuple[PositionRow, int]]
    system_queries: tuple[OwnershipSystemQueryCause, ...] = ()


# Per single-writer connection and book (this process only): a work bound, never authority.
# Rows up to the cached verified head are append-only and were projected by this writer; the
# entry is removed before it is advanced, and a changed head row projects the history again.
_OWNERSHIP_HISTORY: Final[
    WeakKeyDictionary[WriterConnection, dict[RiskBook, _OwnershipHistory]]
] = WeakKeyDictionary()


def _ownership_cached(
    writer: WriterConnection,
    books: dict[RiskBook, _OwnershipHistory],
    book: RiskBook,
    verified: AuditHead,
) -> _OwnershipHistory | None:
    """Remove and return the book's projection while its verified head row is unchanged."""
    cached = books.pop(book, None)
    if cached is None or cached.sequence > verified.sequence:
        return None
    if cached.sequence and writer.query(
        "SELECT row_hash FROM audit_log WHERE seq=?", (cached.sequence,)
    ) != [(cached.row_hash,)]:
        return None
    return cached


def _ownership_history(  # noqa: C901, PLR0912, PLR0915 -- One original incremental audit pass keeps paired proof, successor and materialized rows coherent.
    writer: WriterConnection,
    book: RiskBook,
    clock: Clock,
    orders: tuple[OrderRow, ...],
    order_sequences: tuple[tuple[str, int], ...],
    positions: tuple[PositionRow, ...],
) -> tuple[tuple[OwnershipPositionObservation, ...], tuple[tuple[str, int], ...]]:
    audit = Audit(writer, clock)
    verified = audit.verify_new()
    books = _OWNERSHIP_HISTORY.setdefault(writer, {}) if type(writer) is WriterConnection else {}
    history_type = _system_query_history_cache_type()
    candidate = books.get(book)
    if candidate is not None and type(candidate) is not history_type:
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_ORIGINAL_HISTORY_CACHE_REQUIRED")
    cached = _ownership_cached(writer, books, book, verified)
    observations = [] if cached is None else cached.observations
    projections: dict[str, tuple[OrderRow, int, int]] = {} if cached is None else cached.projections
    position_projections = {} if cached is None else cached.position_projections
    system_queries = [] if cached is None else list(cached.system_queries)
    events = writer.query(
        "SELECT seq,action FROM audit_log WHERE book=? AND seq>? ORDER BY seq",
        (book.value, 0 if cached is None else cached.sequence),
    )
    publications: list[tuple[int, JsonObject]] = []
    for sequence, action in events:
        if action == "reconciliation.native.full_pass":
            if type(sequence) is not int or not 1 <= sequence <= verified.sequence:
                raise RepositoryConflictError("OWNERSHIP_POSITION_PUBLICATION_SEQUENCE_CHANGED")
            publication = audit.payload(sequence)
            if (
                set(publication)
                != {
                    "format",
                    "native_pass_sha256",
                    "financial_before_sha256",
                    "financial_after_sha256",
                    "position_absence_effects",
                }
                or publication.get("format") != "trader.native-reconciliation-publication.v1"
            ):
                raise RepositoryConflictError("OWNERSHIP_POSITION_PUBLICATION_FORMAT_CHANGED")
            if type(publication.get("position_absence_effects")) is not list:
                raise RepositoryConflictError("OWNERSHIP_POSITION_PUBLICATION_REFERENCES_CHANGED")
            for field in (
                "native_pass_sha256",
                "financial_before_sha256",
                "financial_after_sha256",
            ):
                digest = publication[field]
                if (
                    type(digest) is not str
                    or len(digest) != _ABSENCE_HASH_HEX_LENGTH
                    or any(character not in "0123456789abcdef" for character in digest)
                ):
                    raise RepositoryConflictError("OWNERSHIP_POSITION_PUBLICATION_HASH_CHANGED")
            references = publication["position_absence_effects"]
            if not isinstance(references, list):
                raise RepositoryConflictError("OWNERSHIP_POSITION_PUBLICATION_REFERENCES_CHANGED")
            reference_keys: set[str] = set()
            reference_sequences: set[int] = set()
            for reference in references:
                if type(reference) is not dict or set(reference) != {
                    "position_key",
                    "proof_audit_sequence",
                    "effect_audit_sequence",
                    "proof_sha256",
                    "before_hash",
                    "projection_hash",
                }:
                    raise RepositoryConflictError("OWNERSHIP_POSITION_PUBLICATION_REFERENCE_SHAPE")
                position_key = reference["position_key"]
                proof_sequence = reference["proof_audit_sequence"]
                effect_sequence = reference["effect_audit_sequence"]
                if (
                    type(position_key) is not list
                    or len(position_key) != _POSITION_KEY_LENGTH
                    or any(type(part) is not str or not part for part in position_key)
                    or position_key[0] != book.value
                    or type(proof_sequence) is not int
                    or type(effect_sequence) is not int
                    or not (0 if cached is None else cached.sequence)
                    < proof_sequence
                    < effect_sequence
                    < sequence
                    or effect_sequence != proof_sequence + 1
                ):
                    raise RepositoryConflictError("OWNERSHIP_POSITION_PUBLICATION_REFERENCE_SCOPE")
                reference_key = canonical_json(position_key)
                if (
                    reference_key in reference_keys
                    or proof_sequence in reference_sequences
                    or effect_sequence in reference_sequences
                ):
                    raise RepositoryConflictError(
                        "OWNERSHIP_POSITION_PUBLICATION_REFERENCE_DUPLICATE"
                    )
                reference_keys.add(reference_key)
                reference_sequences.update((proof_sequence, effect_sequence))
                for field in ("proof_sha256", "before_hash", "projection_hash"):
                    digest = reference[field]
                    if (
                        type(digest) is not str
                        or len(digest) != _ABSENCE_HASH_HEX_LENGTH
                        or any(character not in "0123456789abcdef" for character in digest)
                    ):
                        raise RepositoryConflictError(
                            "OWNERSHIP_POSITION_PUBLICATION_REFERENCE_HASH"
                        )
                if writer.query(
                    "SELECT seq,action,book FROM audit_log WHERE seq IN (?,?) ORDER BY seq",
                    (proof_sequence, effect_sequence),
                ) != [
                    (proof_sequence, "reconciliation.native.position_absence", book.value),
                    (effect_sequence, "POSITION_ABSENT", book.value),
                ]:
                    raise RepositoryConflictError("OWNERSHIP_POSITION_PUBLICATION_REFERENCE_ACTION")
            publications.append((sequence, publication))
    matched_absences: set[tuple[int, int]] = set()
    for values in events:
        sequence, action = values
        if type(sequence) is not int or not 1 <= sequence <= verified.sequence:
            raise RepositoryConflictError("OWNERSHIP_HISTORY_SEQUENCE_REFUSED")
        payload = audit.payload(sequence)
        if payload.get("table") == "order":
            if type(action) is not str:
                raise RepositoryConflictError("OWNERSHIP_ORDER_HISTORY_ACTION_REFUSED")
            system_key = payload.get("key")
            system_prior = (
                projections.get(system_key[0])
                if action == "OMS_SYSTEM_QUERY_ORDER_RECONCILED"
                and type(system_key) is list
                and len(system_key) == 1
                and type(system_key[0]) is str
                else None
            )
            if action in {
                "OMS_QUERY_ORDER_RECONCILED",
                "OMS_SYSTEM_QUERY_ORDER_RECONCILED",
                "SYSTEM_ORDER_NOT_SENT",
            }:
                _ownership_order_projection(
                    payload, action, book, sequence, projections, writer=writer, audit=audit
                )
            else:
                _ownership_order_projection(payload, action, book, sequence, projections)
            if system_prior is not None:
                projected = projections.get(system_prior[0].client_id)
                if (
                    projected is not None
                    and projected[0].cum_qty > system_prior[0].cum_qty
                    and writer.query(
                        "SELECT action,book,actor,component FROM audit_log WHERE seq=?",
                        (sequence - 1,),
                    )
                    == [
                        (
                            "OMS_SYSTEM_QUERY_FILL_RECORDED",
                            book.value,
                            "SYSTEM",
                            "execution.oms.system_query",
                        )
                    ]
                ):
                    # The unchanged grammar above authenticated the complete
                    # contiguous fill block. Retain its real predecessor once;
                    # zero-fill polling adds no history/retention work.
                    cause_type = _system_query_history_cause_type()
                    hashes = writer.query("SELECT row_hash FROM audit_log WHERE seq=?", (sequence,))
                    if len(hashes) != 1 or type(hashes[0][0]) is not str:
                        raise RepositoryConflictError(
                            "OWNERSHIP_SYSTEM_QUERY_HISTORY_HASH_REQUIRED"
                        )
                    system_queries.append(
                        cause_type(
                            book,
                            projected[0].client_id,
                            system_prior[0],
                            system_prior[1],
                            system_prior[2],
                            projected[0],
                            sequence,
                            hashes[0][0],
                        )
                    )
        elif payload.get("table") == "position" and action == "POSITION_ABSENT":
            if set(payload) != {"table", "key", "after", "effect_hash", "before_hash"}:
                raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_EFFECT_SHAPE_CHANGED")
            after = payload["after"]
            if type(after) is not dict:
                raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_PROJECTION_REQUIRED")
            row = PositionRow.model_validate_json(canonical_json(after), strict=True)
            key = (row.book.value, row.venue_id.value, row.venue.value, row.symbol)
            prior_position = position_projections.get(key)
            if (
                row.book is not book
                or prior_position is None
                or payload["key"] != list(key)
                or plain_object(row) != after
                or payload["effect_hash"] != effect_hash(row)
                or payload["before_hash"] != effect_hash(prior_position[0])
            ):
                raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_PREDECESSOR_CHANGED")
            if writer.query("SELECT action,book FROM audit_log WHERE seq=?", (sequence - 1,)) != [
                ("reconciliation.native.position_absence", book.value)
            ]:
                raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_PROOF_PAIR_REQUIRED")
            proof_payload = audit.payload(sequence - 1)
            proof = position_absence_proof(proof_payload, row)
            if (
                proof.before != prior_position[0]
                or proof.before_audit_sequence != prior_position[1]
            ):
                raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_ORIGINAL_CHANGED")
            reference = plain_object(
                {
                    "position_key": list(key),
                    "proof_audit_sequence": sequence - 1,
                    "effect_audit_sequence": sequence,
                    "proof_sha256": content_hash(proof_payload),
                    "before_hash": effect_hash(prior_position[0]),
                    "projection_hash": effect_hash(row),
                }
            )
            matches = []
            for published_at, publication in publications:
                references = publication["position_absence_effects"]
                if (
                    published_at > sequence
                    and publication["native_pass_sha256"] == proof.native_pass_sha256
                    and publication["financial_before_sha256"] == proof.financial_before_sha256
                    and publication["financial_after_sha256"] == proof.financial_after_sha256
                    and isinstance(references, list)
                    and references.count(reference) == 1
                ):
                    matches.append(published_at)
            if len(matches) != 1:
                raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_PUBLICATION_REQUIRED")
            matched_absences.add((matches[0], sequence))
            observations.append(OwnershipPositionObservation(row, sequence, proof))
            position_projections[key] = row, sequence
        elif payload.get("table") == "position" and action in {"ROW_INSERT", "ROW_REPLACE"}:
            after = payload.get("after")
            if type(after) is not dict:
                raise RepositoryConflictError("OWNERSHIP_POSITION_HISTORY_REFUSED")
            row = PositionRow.model_validate_json(canonical_json(after), strict=True)
            if (
                row.book is not book
                or plain_object(row) != after
                or payload.get("effect_hash") != effect_hash(row)
                or payload.get("key")
                != [row.book.value, row.venue_id.value, row.venue.value, row.symbol]
            ):
                raise RepositoryConflictError("OWNERSHIP_POSITION_HISTORY_EFFECT_CHANGED")
            if row.signed_qty == 0:
                observations.append(OwnershipPositionObservation(row, sequence))
            position_projections[
                (row.book.value, row.venue_id.value, row.venue.value, row.symbol)
            ] = (row, sequence)
    for published_at, publication in publications:
        references = publication["position_absence_effects"]
        if not isinstance(references, list) or any(
            not isinstance(reference, dict)
            or (published_at, reference["effect_audit_sequence"]) not in matched_absences
            for reference in references
        ):
            raise RepositoryConflictError("OWNERSHIP_POSITION_PUBLICATION_UNMATCHED_REFERENCE")
    if type(writer) is WriterConnection:
        history_type = _system_query_history_cache_type()
        books[book] = history_type(
            verified.sequence,
            verified.row_hash,
            observations,
            projections,
            position_projections,
            tuple(system_queries),
        )
    current_positions = {
        (row.book.value, row.venue_id.value, row.venue.value, row.symbol): row for row in positions
    }
    if set(current_positions) != set(position_projections) or any(
        effect_hash(row) != effect_hash(position_projections[key][0])
        for key, row in current_positions.items()
    ):
        raise RepositoryConflictError("OWNERSHIP_POSITION_MATERIALIZED_HISTORY_CHANGED")
    current_sequences = dict(order_sequences)
    anchors = []
    for current_order in orders:
        sequence = current_sequences[current_order.client_id]
        prior = projections.get(current_order.client_id)
        anchor = sequence
        if (
            prior is not None
            and prior[1] == sequence
            and effect_hash(prior[0]) == effect_hash(current_order)
        ):
            anchor = prior[2]
        anchors.append((current_order.client_id, anchor))
    return tuple(observations), tuple(anchors)


class IntentRepository:
    def __init__(self, owner: WriterThread, *, timeout_ms: int) -> None:
        self.owner = owner
        self.journal = DbJournal(owner, timeout_ms=timeout_ms)

    def position_absence_pending(
        self, writer: WriterConnection, proof: PositionAbsenceProof
    ) -> JsonObject:
        """Append one derived mirror effect inside the caller's owned FULL publication.

        This is a row primitive, not a pass/adoption capability. The native Source
        must authorize the complete publication and append its final paired marker
        before commit. A lone effect is rejected by ownership-history replay.
        """
        if (
            type(writer) is not WriterConnection
            or not self.owner.audit_connection_is_owned(writer)
            or not writer.transaction_active
            or type(proof) is not PositionAbsenceProof
        ):
            raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_NATIVE_TRANSACTION_REQUIRED")
        require_full(writer)
        payload = proof.body()
        before, projection = proof.before, proof.projection
        key = (before.book.value, before.venue_id.value, before.venue.value, before.symbol)
        actual = load_row(writer, PositionRow, key, self.owner.clock)
        if actual != before or writer.query(
            'SELECT audit_seq FROM "position" WHERE book=? AND venue_id=? AND venue=? AND symbol=?',
            key,
        ) != [(proof.before_audit_sequence,)]:
            raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_CURRENT_ROW_CHANGED")
        # The original Source owns the captured corrected cut. Raw host time is
        # a different clock domain and cannot veto that already captured value.
        if type(projection.ts_utc_ns) is not int or not 0 <= projection.ts_utc_ns <= MAX_SQL_INT:
            raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_CAPTURED_CUT_REFUSED")
        context = AuditContext("SYSTEM", "reconciliation.native.position_absence", before.book)
        head = Audit(writer, self.owner.clock).append_pending(
            "reconciliation.native.position_absence", payload, context
        )
        sequence = replace_pending(
            writer, projection, before, self.owner.clock, context, "POSITION_ABSENT"
        )
        if sequence != head.sequence + 1:
            raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_ADJACENT_EFFECT_REQUIRED")
        return plain_object(
            {
                "position_key": list(key),
                "proof_audit_sequence": head.sequence,
                "effect_audit_sequence": sequence,
                "proof_sha256": content_hash(payload),
                "before_hash": effect_hash(before),
                "projection_hash": effect_hash(projection),
            }
        )

    def receive(self, intent: TradeIntent) -> TradeIntentRow:
        # Refuse non-native content before queueing; trade_intent has its own writer
        # (never the generic Repository), the same one recovery uses in its transaction.
        intent_row(intent, now(self.owner.clock))

        def write(writer: WriterConnection) -> TradeIntentRow:
            with writer.transaction():
                return self.receive_pending(writer, intent)

        return self.owner.call(write)

    def record_verdict(self, proposed: RiskCheckRecord) -> TradeIntentRow:
        checked = checked_record(proposed)
        if type(checked) is not RiskCheckRecord:
            raise ValueError("native risk check required")
        verdict = RiskVerdict.from_record(checked.verdict)
        intent = parse_intent_json(canonical_json(checked.intent))
        if (intent.intent_id, intent.book, intent.venue) != (
            verdict.intent_id,
            verdict.book,
            verdict.venue,
        ):
            raise ValueError("intent/verdict binding refused")

        def write(writer: WriterConnection) -> TradeIntentRow:
            with writer.transaction():
                old = load_row(writer, TradeIntentRow, (checked.intent_id,), self.owner.clock)
                if old is None or old.content_hash != content_hash(plain_object(intent)):
                    raise RepositoryConflictError("INTENT_NOT_RECEIVED")
                state = (
                    "APPROVED"
                    if verdict.decision
                    in {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}
                    else "REJECTED"
                )
                if old.state == state:
                    rows = writer.query(
                        "SELECT record_hash FROM risk_check WHERE check_id=?",
                        (checked.record_hash,),
                    )
                    if rows:
                        return old
                if old.state != "RECEIVED":
                    raise RepositoryConflictError("INTENT_ALREADY_DECIDED")
                append_pending(writer, self.owner, checked)
                row = TradeIntentRow.model_validate(
                    {
                        **vars(old),
                        "state": state,
                        "revision": old.revision + 1,
                        "ts_utc_ns": now(self.owner.clock),
                    },
                    strict=True,
                )
                replace_pending(
                    writer,
                    row,
                    old,
                    self.owner.clock,
                    AuditContext("SYSTEM", "intent.verdict", row.book),
                    "INTENT_DECIDED",
                )
                context = AuditContext("SYSTEM", "intent.verdict", row.book)
                payload = {"intent": checked.intent, "verdict": checked.verdict}
                published = Audit(writer, self.owner.clock).append_pending(
                    "VERDICT_RECORDED", payload, context
                )
                outbox_pending(
                    writer,
                    self.owner.clock,
                    context,
                    "TRADE_REJECTED"
                    if verdict.decision is VerdictDecision.REJECTED
                    else "TRADE_APPROVED",
                    payload,
                    published.sequence,
                )
                return row

        return self.owner.call(write)

    def tx1(  # noqa: C901, PLR0915 - fixed native contract checks in one atomic operation
        self,
        *,
        intent: TradeIntent,
        approval: ApprovedOrderIntent,
        verdict: RiskVerdict,
        dispatch: DispatchRecord,
        ledger: ReservationLedger,
        event: ReservationEvent,
    ) -> Tx1Receipt:
        intent = intent_copy(intent)
        approval = model_copy(ApprovedOrderIntent, approval)
        approval.verify()
        verdict = model_copy(RiskVerdict, verdict)
        record = DispatchRecord.from_body(dispatch.body())
        copied = ledger_copy(ledger)
        copied_event = ledger_copy(event)
        if type(copied) is not ReservationLedger or type(copied_event) is not ReservationEvent:
            raise ValueError("native ledger/event required")
        if (intent.intent_id, intent.book, intent.venue, intent.symbol) != (
            approval.intent_id,
            approval.book,
            approval.venue,
            approval.symbol,
        ):
            raise ValueError("approval intent binding refused")
        if (
            verdict.intent_id,
            verdict.book,
            verdict.venue,
            verdict.verdict_hash,
            verdict.reservation_id,
            verdict.inputs_hash,
            verdict.limit_set_hash,
        ) != (
            approval.intent_id,
            approval.book,
            approval.venue,
            approval.verdict_hash,
            approval.reservation_id,
            approval.inputs_hash,
            approval.limit_set_hash,
        ):
            raise ValueError("approval verdict binding refused")
        if (
            verdict.decision not in {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}
            or verdict.dry_run
            or approval.reservation_id is None
        ):
            raise ValueError("real approved reservation required")
        if (
            record.key.intent_id,
            record.scope.book,
            record.instrument,
            record.family,
            record.side,
            record.quantity,
            record.client_id,
            record.origin.value,
        ) != (
            intent.intent_id,
            approval.book,
            approval.key,
            approval.family,
            approval.side,
            approval.quantity,
            copied_event.binding.client_order_id,
            intent.origin.value,
        ):
            raise ValueError("dispatch approval binding refused")
        if copied.book is not approval.book or copied_event.binding.key != approval.key:
            raise ValueError("reservation dispatch scope refused")

        if (approval.quantity, approval.margin_asset, approval.valid_until_utc_ns) != (
            verdict.approved_quantity,
            verdict.margin_asset,
            verdict.valid_until_utc_ns,
        ):
            raise ValueError("approval sizing/expiry verdict binding refused")
        if (
            copied_event.binding.book is not approval.book
            or copied_event.evidence_sha256 != record.request_hash
        ):
            raise ValueError("reservation event/request binding refused")
        reservation_id = approval.reservation_id
        if reservation_id is None:
            raise ValueError("reservation identity required")

        def write(writer: WriterConnection) -> Tx1Receipt:
            with writer.transaction():
                old = load_row(writer, TradeIntentRow, (intent.intent_id,), self.owner.clock)
                if old is None or old.content_hash != content_hash(plain_object(intent)):
                    raise RepositoryConflictError("INTENT_CONTENT_REFUSED")
                present = load_row(writer, DispatchRow, (key_text(record.key),), self.owner.clock)
                if present is not None:
                    if present.record_json != canonical_json(record.body()):
                        raise RepositoryConflictError("DISPATCH_CONTENT_REFUSED")
                    committed = _duplicate_ledger(
                        writer, copied, reservation_id, copied_event, self.owner.clock
                    )
                    return Tx1Receipt(present.dk, intent.intent_id, committed, duplicate=True)
                if old.state != "APPROVED":
                    raise RepositoryConflictError("INTENT_NOT_APPROVED")
                checks = writer.query(
                    "SELECT check_id FROM risk_check WHERE verdict_id=?", (verdict.verdict_hash,)
                )
                if (
                    len(checks) != 1
                    or load_row(writer, RiskCheckRow, (checks[0][0],), self.owner.clock) is None
                ):
                    raise RepositoryConflictError("DURABLE_RISK_CHECK_REQUIRED")
                current = last_snapshot(writer, copied.book)
                if current is None or current.get("ledger") != plain_object(ledger_data(copied)):
                    raise RepositoryConflictError("RESERVATION_SNAPSHOT_CAS_LOST")
                timestamp = now(self.owner.clock)
                if timestamp >= approval.valid_until_utc_ns:
                    raise RepositoryConflictError("APPROVAL_EXPIRED")
                expired = expire(copied, timestamp).ledger
                item = next(
                    (
                        item
                        for item in expired.items
                        if item.spec.original.reservation_id == approval.reservation_id
                    ),
                    None,
                )
                if (
                    item is None
                    or item.phase is not ReservationPhase.RESERVED
                    or item.spec.original.intent_id != intent.intent_id
                ):
                    raise RepositoryConflictError("RESERVATION_NOT_RESERVED")
                original = item.spec.original
                if (
                    original.book,
                    original.key,
                    original.quantity,
                    original.margin_asset,
                    original.entry_price,
                    original.stop_price,
                    original.valid_until_utc_ns,
                    original.trade_ref,
                ) != (
                    approval.book,
                    approval.key,
                    approval.quantity,
                    approval.margin_asset,
                    approval.entry_price,
                    approval.stop.trigger_price,
                    approval.valid_until_utc_ns,
                    copied_event.binding.trade_ref,
                ):
                    raise RepositoryConflictError("RESERVATION_APPROVAL_BINDING_REFUSED")
                transition = mark_dispatched(expired, reservation_id, copied_event)
                if transition.faults or not transition.changed:
                    raise RepositoryConflictError("RESERVATION_DISPATCH_REFUSED")
                context = AuditContext(intent.origin.value, "intent.tx1", intent.book)
                row = TradeIntentRow.model_validate(
                    {
                        **vars(old),
                        "state": "DISPATCHED",
                        "revision": old.revision + 1,
                        "ts_utc_ns": timestamp,
                    },
                    strict=True,
                )
                replace_pending(writer, row, old, self.owner.clock, context, "TX1_INTENT_CAS")
                keep_pending(writer, self.owner, transition.ledger, copied.revision)
                if record.scope.book.value != "LIVE":
                    raise RepositoryConflictError("TX1_REAL_ORDER_REQUIRES_LIVE_BOOK")
                initial = self.journal.initial_order(record)
                order = type(initial).model_validate(
                    {
                        **vars(initial),
                        "margin_asset": approval.margin_asset,
                        "limit_set_hash": approval.limit_set_hash,
                        "verdict_id": approval.verdict_hash,
                        "reservation_id": approval.reservation_id,
                        "strategy_version_id": intent.strategy_version_id,
                        "decision_id": intent.decision_id,
                        "price": approval.entry_price,
                        "order_type": approval.order_kind.value,
                        "tif": None
                        if approval.time_in_force is None
                        else approval.time_in_force.value,
                    },
                    strict=True,
                )
                self.journal.reserve_pending(writer, record, initial_order=order)
                return Tx1Receipt(
                    key_text(record.key), intent.intent_id, transition.ledger, duplicate=False
                )

        return self.owner.call(write)

    def receive_pending(self, writer: WriterConnection, intent: TradeIntent) -> TradeIntentRow:
        """Receive exact native content in the caller's FULL transaction, including recovery."""
        require_full(writer)
        row = intent_row(intent, now(self.owner.clock))
        prior = load_row(writer, TradeIntentRow, (row.intent_id,), self.owner.clock)
        if prior is not None:
            if (prior.content_hash, prior.intent_json) != (row.content_hash, row.intent_json):
                raise RepositoryConflictError("INTENT_CONTENT_REFUSED")
            return prior
        context = AuditContext(row.origin, "intent.receive", row.book)
        payload = {
            "table": "trade_intent",
            "key": (row.intent_id,),
            "after": plain_object(row),
            "effect_hash": effect_hash(row),
        }
        audit = Audit(writer, self.owner.clock).append_pending("ROW_INSERT", payload, context)
        insert_pending(writer, row, audit.sequence)
        outbox_pending(
            writer, self.owner.clock, context, "TRADE_INTENT_CREATED", payload, audit.sequence
        )
        return row

    def verdict_pending(
        self, writer: WriterConnection, proposed: RiskCheckRecord
    ) -> TradeIntentRow:
        """The original verdict operation inside the native publisher's FULL transaction."""
        require_full(writer)
        checked = checked_record(proposed)
        if type(checked) is not RiskCheckRecord:
            raise ValueError("native risk check required")
        verdict = RiskVerdict.from_record(checked.verdict)
        intent = parse_intent_json(canonical_json(checked.intent))
        if (intent.intent_id, intent.book, intent.venue) != (
            verdict.intent_id,
            verdict.book,
            verdict.venue,
        ):
            raise ValueError("intent/verdict binding refused")

        old = load_row(writer, TradeIntentRow, (checked.intent_id,), self.owner.clock)
        if old is None or old.content_hash != content_hash(plain_object(intent)):
            raise RepositoryConflictError("INTENT_NOT_RECEIVED")
        state = (
            "APPROVED"
            if verdict.decision in {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}
            else "REJECTED"
        )
        if old.state == state:
            rows = writer.query(
                "SELECT record_hash FROM risk_check WHERE check_id=?",
                (checked.record_hash,),
            )
            if rows:
                return old
        if old.state != "RECEIVED":
            raise RepositoryConflictError("INTENT_ALREADY_DECIDED")
        append_pending(writer, self.owner, checked)
        row = TradeIntentRow.model_validate(
            {
                **vars(old),
                "state": state,
                "revision": old.revision + 1,
                "ts_utc_ns": now(self.owner.clock),
            },
            strict=True,
        )
        replace_pending(
            writer,
            row,
            old,
            self.owner.clock,
            AuditContext("SYSTEM", "intent.verdict", row.book),
            "INTENT_DECIDED",
        )
        context = AuditContext("SYSTEM", "intent.verdict", row.book)
        payload = {"intent": checked.intent, "verdict": checked.verdict}
        published = Audit(writer, self.owner.clock).append_pending(
            "VERDICT_RECORDED", payload, context
        )
        outbox_pending(
            writer,
            self.owner.clock,
            context,
            "TRADE_REJECTED" if verdict.decision is VerdictDecision.REJECTED else "TRADE_APPROVED",
            payload,
            published.sequence,
        )
        return row

    def tx1_pending(  # noqa: C901, PLR0912, PLR0915 - original fixed TX1 checks
        self,
        writer: WriterConnection,
        *,
        intent: TradeIntent,
        approval: ApprovedOrderIntent,
        verdict: RiskVerdict,
        dispatch: DispatchRecord,
        ledger: ReservationLedger,
        event: ReservationEvent,
    ) -> Tx1Receipt:
        require_full(writer)
        intent = intent_copy(intent)
        approval = model_copy(ApprovedOrderIntent, approval)
        approval.verify()
        verdict = model_copy(RiskVerdict, verdict)
        record = DispatchRecord.from_body(dispatch.body())
        copied = ledger_copy(ledger)
        copied_event = ledger_copy(event)
        if type(copied) is not ReservationLedger or type(copied_event) is not ReservationEvent:
            raise ValueError("native ledger/event required")
        if (intent.intent_id, intent.book, intent.venue, intent.symbol) != (
            approval.intent_id,
            approval.book,
            approval.venue,
            approval.symbol,
        ):
            raise ValueError("approval intent binding refused")
        if (
            verdict.intent_id,
            verdict.book,
            verdict.venue,
            verdict.verdict_hash,
            verdict.reservation_id,
            verdict.inputs_hash,
            verdict.limit_set_hash,
        ) != (
            approval.intent_id,
            approval.book,
            approval.venue,
            approval.verdict_hash,
            approval.reservation_id,
            approval.inputs_hash,
            approval.limit_set_hash,
        ):
            raise ValueError("approval verdict binding refused")
        if (
            verdict.decision not in {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}
            or verdict.dry_run
            or approval.reservation_id is None
        ):
            raise ValueError("real approved reservation required")
        if (
            record.key.intent_id,
            record.scope.book,
            record.instrument,
            record.family,
            record.side,
            record.quantity,
            record.client_id,
            record.origin.value,
        ) != (
            intent.intent_id,
            approval.book,
            approval.key,
            approval.family,
            approval.side,
            approval.quantity,
            copied_event.binding.client_order_id,
            intent.origin.value,
        ):
            raise ValueError("dispatch approval binding refused")
        if copied.book is not approval.book or copied_event.binding.key != approval.key:
            raise ValueError("reservation dispatch scope refused")

        if (approval.quantity, approval.margin_asset, approval.valid_until_utc_ns) != (
            verdict.approved_quantity,
            verdict.margin_asset,
            verdict.valid_until_utc_ns,
        ):
            raise ValueError("approval sizing/expiry verdict binding refused")
        if (
            copied_event.binding.book is not approval.book
            or copied_event.evidence_sha256 != record.request_hash
        ):
            raise ValueError("reservation event/request binding refused")
        reservation_id = approval.reservation_id
        if reservation_id is None:
            raise ValueError("reservation identity required")

        old = load_row(writer, TradeIntentRow, (intent.intent_id,), self.owner.clock)
        if old is None or old.content_hash != content_hash(plain_object(intent)):
            raise RepositoryConflictError("INTENT_CONTENT_REFUSED")
        present = load_row(writer, DispatchRow, (key_text(record.key),), self.owner.clock)
        if present is not None:
            if present.record_json != canonical_json(record.body()):
                raise RepositoryConflictError("DISPATCH_CONTENT_REFUSED")
            committed = _duplicate_ledger(
                writer, copied, reservation_id, copied_event, self.owner.clock
            )
            return Tx1Receipt(present.dk, intent.intent_id, committed, duplicate=True)
        if old.state != "APPROVED":
            raise RepositoryConflictError("INTENT_NOT_APPROVED")
        checks = writer.query(
            "SELECT check_id FROM risk_check WHERE verdict_id=?", (verdict.verdict_hash,)
        )
        if (
            len(checks) != 1
            or load_row(writer, RiskCheckRow, (checks[0][0],), self.owner.clock) is None
        ):
            raise RepositoryConflictError("DURABLE_RISK_CHECK_REQUIRED")
        current = last_snapshot(writer, copied.book)
        if current is None or current.get("ledger") != plain_object(ledger_data(copied)):
            raise RepositoryConflictError("RESERVATION_SNAPSHOT_CAS_LOST")
        timestamp = now(self.owner.clock)
        if timestamp >= approval.valid_until_utc_ns:
            raise RepositoryConflictError("APPROVAL_EXPIRED")
        expired = expire(copied, timestamp).ledger
        item = next(
            (
                item
                for item in expired.items
                if item.spec.original.reservation_id == approval.reservation_id
            ),
            None,
        )
        if (
            item is None
            or item.phase is not ReservationPhase.RESERVED
            or item.spec.original.intent_id != intent.intent_id
        ):
            raise RepositoryConflictError("RESERVATION_NOT_RESERVED")
        original = item.spec.original
        if (
            original.book,
            original.key,
            original.quantity,
            original.margin_asset,
            original.entry_price,
            original.stop_price,
            original.valid_until_utc_ns,
            original.trade_ref,
        ) != (
            approval.book,
            approval.key,
            approval.quantity,
            approval.margin_asset,
            approval.entry_price,
            approval.stop.trigger_price,
            approval.valid_until_utc_ns,
            copied_event.binding.trade_ref,
        ):
            raise RepositoryConflictError("RESERVATION_APPROVAL_BINDING_REFUSED")
        transition = mark_dispatched(expired, reservation_id, copied_event)
        if transition.faults or not transition.changed:
            raise RepositoryConflictError("RESERVATION_DISPATCH_REFUSED")
        context = AuditContext(intent.origin.value, "intent.tx1", intent.book)
        row = TradeIntentRow.model_validate(
            {
                **vars(old),
                "state": "DISPATCHED",
                "revision": old.revision + 1,
                "ts_utc_ns": timestamp,
            },
            strict=True,
        )
        replace_pending(writer, row, old, self.owner.clock, context, "TX1_INTENT_CAS")
        keep_pending(writer, self.owner, transition.ledger, copied.revision)
        if record.scope.book.value != "LIVE":
            raise RepositoryConflictError("TX1_REAL_ORDER_REQUIRES_LIVE_BOOK")
        initial = self.journal.initial_order(record)
        order = type(initial).model_validate(
            {
                **vars(initial),
                "margin_asset": approval.margin_asset,
                "limit_set_hash": approval.limit_set_hash,
                "verdict_id": approval.verdict_hash,
                "reservation_id": approval.reservation_id,
                "strategy_version_id": intent.strategy_version_id,
                "decision_id": intent.decision_id,
                "price": approval.entry_price,
                "order_type": approval.order_kind.value,
                "tif": None if approval.time_in_force is None else approval.time_in_force.value,
            },
            strict=True,
        )
        self.journal.reserve_pending(writer, record, initial_order=order)
        return Tx1Receipt(
            key_text(record.key), intent.intent_id, transition.ledger, duplicate=False
        )

    def ownership_snapshot(
        self, book: RiskBook, expected_financial: str | bytes
    ) -> OwnershipSnapshot:
        """Read audited ownership rows and their exact financial predecessor in one transaction.

        The caller binds its current native financial owner; these returned facts
        cannot publish RESTORED, permission, a dispatch token, or a financial state.
        ``expected_financial`` is the bounded head digest (the hot path), or the complete
        canonical graph (inspection; that comparison rebuilds the graph, O(history)).
        """
        # The native publication repository already imports IntentRepository for tx1.
        # Resolve its concrete owner only when both Store modules are initialized.
        from trader.store.repos.risk_publication import RiskPublicationRepository  # noqa: PLC0415

        if type(book) is not RiskBook or type(expected_financial) not in {str, bytes}:
            raise ValueError("ownership requires a native book and financial identity")
        owner = self.owner
        financial = RiskPublicationRepository(owner)
        financial._verify_native_owner()  # noqa: SLF001 - fixed native Store sibling

        def read(writer: WriterConnection) -> OwnershipSnapshot:
            require_full(writer)
            with writer.transaction():
                verified = financial._verified(writer)  # noqa: SLF001 - same FULL observation
                if verified is None or (
                    verified.row.sha256 != expected_financial
                    if type(expected_financial) is str
                    else verified.head.snapshot() != expected_financial
                ):
                    raise RepositoryConflictError("OWNERSHIP_FINANCIAL_PREDECESSOR_CHANGED")
                actual = verified.row
                if self.owner is not owner:
                    raise RepositoryConflictError("OWNERSHIP_ORIGINAL_WRITER_CHANGED")
                clock = owner.clock
                intents = _ownership_rows(
                    writer,
                    TradeIntentRow,
                    "SELECT intent_id FROM trade_intent WHERE book=? ORDER BY intent_id",
                    book,
                    clock,
                )
                orders = _ownership_rows(
                    writer,
                    OrderRow,
                    'SELECT client_id FROM "order" WHERE book=? ORDER BY client_id',
                    book,
                    clock,
                )
                reservations = _ownership_rows(
                    writer,
                    RiskReservationRow,
                    "SELECT reservation_id FROM risk_reservation WHERE book=? "
                    "ORDER BY reservation_id",
                    book,
                    clock,
                )
                positions = _ownership_rows(
                    writer,
                    PositionRow,
                    "SELECT book,venue_id,venue,symbol FROM position WHERE book=? "
                    "ORDER BY venue_id,venue,symbol",
                    book,
                    clock,
                )
                trades = _ownership_rows(
                    writer,
                    TradeRow,
                    "SELECT trade_id FROM trade WHERE book=? ORDER BY trade_id",
                    book,
                    clock,
                )
                legs = _ownership_rows(
                    writer,
                    TradeLegRow,
                    "SELECT leg_id FROM trade_leg WHERE book=? ORDER BY leg_id",
                    book,
                    clock,
                )
                accounts = _ownership_rows(
                    writer,
                    AccountSnapshotRow,
                    "SELECT snapshot_id FROM account_snapshot WHERE book=? ORDER BY snapshot_id",
                    book,
                    clock,
                )
                dispatches = _ownership_rows(
                    writer,
                    DispatchRow,
                    "SELECT dk FROM dispatch WHERE book=? ORDER BY dk",
                    book,
                    clock,
                )
                order_sequences = _ownership_sequences(
                    writer,
                    'SELECT client_id,audit_seq FROM "order" WHERE book=? ORDER BY client_id',
                    book,
                )
                trade_sequences = _ownership_sequences(
                    writer,
                    "SELECT trade_id,audit_seq FROM trade WHERE book=? ORDER BY trade_id",
                    book,
                )
                position_history, order_economic_sequences = _ownership_history(
                    writer, book, clock, orders, order_sequences, positions
                )
                monotonic = clock.monotonic_ns()
                observed = now(clock)
                return OwnershipSnapshot(
                    book,
                    actual,
                    monotonic,
                    observed,
                    intents,
                    orders,
                    reservations,
                    positions,
                    trades,
                    legs,
                    accounts,
                    dispatches,
                    position_history,
                    order_sequences,
                    trade_sequences,
                    order_economic_sequences,
                )

        result = owner.call(read)
        if self.owner is not owner:
            raise RepositoryConflictError("OWNERSHIP_ORIGINAL_WRITER_CHANGED")
        return result

    def _system_query_history_pending(
        self, writer: WriterConnection, book: RiskBook, through_sequence: int
    ) -> tuple[OwnershipSystemQueryCause, ...]:
        """Read original folded cause DATA on its actual Writer; never grant a pass."""
        history_type = _system_query_history_cache_type()
        cause_type = _system_query_history_cause_type()
        if (
            type(self) is not _NATIVE_SYSTEM_QUERY_HISTORY_INTENTS_CLASS
            or "_system_query_history_pending" in vars(self)
        ):
            raise RepositoryConflictError("OWNERSHIP_SYSTEM_QUERY_HISTORY_OWNER_REQUIRED")
        owner = self.owner
        if (
            type(writer) is not WriterConnection
            or not owner.audit_connection_is_owned(writer)
            or type(book) is not RiskBook
            or type(through_sequence) is not int
            or not 0 <= through_sequence <= MAX_SQL_INT
        ):
            raise RepositoryConflictError("OWNERSHIP_SYSTEM_QUERY_HISTORY_WRITER_REQUIRED")
        require_full(writer)
        if not writer.transaction_active:
            raise RepositoryConflictError("OWNERSHIP_SYSTEM_QUERY_HISTORY_FULL_REQUIRED")
        verified = Audit(writer, owner.clock).verify_new()
        cached = _OWNERSHIP_HISTORY.get(writer, {}).get(book)
        if (
            type(cached) is not history_type
            or cached.sequence != verified.sequence
            or cached.row_hash != verified.row_hash
            or through_sequence > verified.sequence
            or type(cached.system_queries) is not tuple
        ):
            raise RepositoryConflictError("OWNERSHIP_SYSTEM_QUERY_HISTORY_UNAVAILABLE")
        result: list[OwnershipSystemQueryCause] = []
        previous = 0
        for cause in cached.system_queries:
            if type(cause) is not cause_type:
                raise RepositoryConflictError("OWNERSHIP_SYSTEM_QUERY_HISTORY_DEFINITION_CHANGED")
            if (
                cause.book is not book
                or type(cause.before) is not OrderRow
                or type(cause.after) is not OrderRow
                or type(cause.client_id) is not str
                or not cause.client_id
                or cause.before.client_id != cause.client_id
                or cause.after.client_id != cause.client_id
                or type(cause.before_sequence) is not int
                or type(cause.before_economic_sequence) is not int
                or type(cause.query_sequence) is not int
                or not 0
                < cause.before_economic_sequence
                <= cause.before_sequence
                < cause.query_sequence
                <= cached.sequence
                or cause.query_sequence <= previous
                or type(cause.query_row_hash) is not str
                or len(cause.query_row_hash) != _ABSENCE_HASH_HEX_LENGTH
                or any(character not in "0123456789abcdef" for character in cause.query_row_hash)
            ):
                raise RepositoryConflictError("OWNERSHIP_SYSTEM_QUERY_HISTORY_SHAPE_CHANGED")
            previous = cause.query_sequence
            if cause.query_sequence <= through_sequence:
                result.append(cause)
        if self.owner is not owner:
            raise RepositoryConflictError("OWNERSHIP_ORIGINAL_WRITER_CHANGED")
        return tuple(result)


# The original SYSTEM grammar above stays exact. This finite EOF declaration
# permits another Store receiver to reuse it without accepting a donated
# callback, class, projection tuple or readiness flag.
from types import FunctionType as _SystemProtocolFunction  # noqa: E402

_NATIVE_SYSTEM_QUERY_NAMESPACE = globals()
_NATIVE_SYSTEM_QUERY_ORIGINAL_PROJECTION = _ownership_system_query_projection
_NATIVE_SYSTEM_QUERY_HELPERS = tuple(
    (name, function, function.__code__, function.__globals__)
    for name, function in (
        ("_ownership_system_context", _ownership_system_context),
        ("_ownership_system_outbox", _ownership_system_outbox),
        ("_ownership_system_row_matches", _ownership_system_row_matches),
        ("_ownership_system_successor", _ownership_system_successor),
        ("_ownership_system_dispatch", _ownership_system_dispatch),
        ("_ownership_system_snapshot", _ownership_system_snapshot),
        ("_ownership_system_note", _ownership_system_note),
        ("_ownership_system_fills", _ownership_system_fills),
        ("_ownership_system_dispatch_outcome", _ownership_system_dispatch_outcome),
        ("_ownership_system_query_projection", _ownership_system_query_projection),
        ("_ownership_system_not_sent_projection", _ownership_system_not_sent_projection),
    )
)
_NATIVE_SYSTEM_QUERY_CODECS = (
    ("_SYSTEM_OWNERSHIP_EVIDENCE", _SYSTEM_OWNERSHIP_EVIDENCE),
    ("_SYSTEM_OWNERSHIP_EFFECTS", _SYSTEM_OWNERSHIP_EFFECTS),
    ("_SYSTEM_OWNERSHIP_FILL", _SYSTEM_OWNERSHIP_FILL),
    ("_SYSTEM_OWNERSHIP_FORMATS", _SYSTEM_OWNERSHIP_FORMATS),
)
_NATIVE_SYSTEM_QUERY_FORMAT_ITEMS = tuple(_SYSTEM_OWNERSHIP_FORMATS.items())
_NATIVE_SYSTEM_QUERY_PROTOCOL_CAPSULE = (
    _NATIVE_SYSTEM_QUERY_NAMESPACE,
    _NATIVE_SYSTEM_QUERY_HELPERS,
    _NATIVE_SYSTEM_QUERY_CODECS,
    _NATIVE_SYSTEM_QUERY_FORMAT_ITEMS,
)


def _validate_native_system_query_projection_pending(
    writer: WriterConnection,
    audit: Audit,
    payload: JsonObject,
    row: OrderRow,
    sequence: int,
    prior: tuple[OrderRow, int, int],
) -> None:
    """Reuse the exact original finite grammar; these are validation DATA only."""
    namespace, helpers, codecs, formats = _NATIVE_SYSTEM_QUERY_PROTOCOL_CAPSULE
    if (
        namespace is not _NATIVE_SYSTEM_QUERY_NAMESPACE
        or namespace.get("_NATIVE_SYSTEM_QUERY_PROTOCOL_CAPSULE")
        is not _NATIVE_SYSTEM_QUERY_PROTOCOL_CAPSULE
        or helpers is not _NATIVE_SYSTEM_QUERY_HELPERS
        or codecs is not _NATIVE_SYSTEM_QUERY_CODECS
        or formats is not _NATIVE_SYSTEM_QUERY_FORMAT_ITEMS
        or helpers[9][1] is not _NATIVE_SYSTEM_QUERY_ORIGINAL_PROJECTION
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_ORIGINAL_PROTOCOL_CHANGED")
    for name, original, code, original_globals in helpers:
        current = namespace.get(name)
        if (
            type(current) is not _SystemProtocolFunction
            or current is not original
            or current.__code__ is not code
            or current.__globals__ is not original_globals
            or original_globals is not namespace
        ):
            raise RepositoryConflictError("OWNERSHIP_SYSTEM_ORIGINAL_PROTOCOL_CHANGED")
    for name, original_codec in codecs:
        if namespace.get(name) is not original_codec:
            raise RepositoryConflictError("OWNERSHIP_SYSTEM_ORIGINAL_PROTOCOL_CHANGED")
    if (
        type(_SYSTEM_OWNERSHIP_FORMATS) is not dict
        or tuple(dict.items(_SYSTEM_OWNERSHIP_FORMATS)) != formats
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_ORIGINAL_PROTOCOL_CHANGED")
    # This is the captured defining original, not a caller-supplied validator.
    _NATIVE_SYSTEM_QUERY_ORIGINAL_PROJECTION(writer, audit, payload, row, sequence, prior)


_NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_ORIGINAL = _validate_native_system_query_projection_pending
_NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_CODE = (
    _validate_native_system_query_projection_pending.__code__
)
_NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_GLOBALS = (
    _validate_native_system_query_projection_pending.__globals__
)


def _system_query_history_cause_type() -> type[OwnershipSystemQueryCause]:
    original = _NATIVE_SYSTEM_QUERY_HISTORY_PROTOCOL_ORIGINAL
    if (
        original.__code__ is not _NATIVE_SYSTEM_QUERY_HISTORY_PROTOCOL_CODE
        or original.__globals__ is not _NATIVE_SYSTEM_QUERY_HISTORY_NAMESPACE
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_ORIGINAL_HISTORY_DEFINITION_CHANGED")
    original()
    return _NATIVE_SYSTEM_QUERY_HISTORY_CAUSE_CLASS


def _system_query_history_cache_type() -> type[_OwnershipHistory]:
    original = _NATIVE_SYSTEM_QUERY_HISTORY_PROTOCOL_ORIGINAL
    if (
        original.__code__ is not _NATIVE_SYSTEM_QUERY_HISTORY_PROTOCOL_CODE
        or original.__globals__ is not _NATIVE_SYSTEM_QUERY_HISTORY_NAMESPACE
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_ORIGINAL_HISTORY_DEFINITION_CHANGED")
    original()
    return _NATIVE_SYSTEM_QUERY_HISTORY_CACHE_CLASS


def _native_system_query_history_protocol_pending() -> None:
    """Fixed defining metadata only; successful metadata is not a native pass."""
    namespace, functions, definitions = _NATIVE_SYSTEM_QUERY_HISTORY_CAPSULE
    if (
        namespace is not _NATIVE_SYSTEM_QUERY_HISTORY_NAMESPACE
        or namespace.get("_NATIVE_SYSTEM_QUERY_HISTORY_CAPSULE")
        is not _NATIVE_SYSTEM_QUERY_HISTORY_CAPSULE
        or functions is not _NATIVE_SYSTEM_QUERY_HISTORY_FUNCTIONS
        or definitions is not _NATIVE_SYSTEM_QUERY_HISTORY_DEFINITIONS
    ):
        raise RepositoryConflictError("OWNERSHIP_SYSTEM_ORIGINAL_HISTORY_DEFINITION_CHANGED")
    for name, original, code, original_globals in functions:
        current = (
            vars(_NATIVE_SYSTEM_QUERY_HISTORY_INTENTS_CLASS).get("_system_query_history_pending")
            if name == "IntentRepository._system_query_history_pending"
            else namespace.get(name)
        )
        if (
            type(current) is not _SystemProtocolFunction
            or current is not original
            or current.__code__ is not code
            or current.__globals__ is not original_globals
            or original_globals is not namespace
        ):
            raise RepositoryConflictError("OWNERSHIP_SYSTEM_ORIGINAL_HISTORY_DEFINITION_CHANGED")
    for name, kind, mro, attributes, methods in definitions:
        if namespace.get(name) is not kind or kind.__mro__ != mro:
            raise RepositoryConflictError("OWNERSHIP_SYSTEM_ORIGINAL_HISTORY_DEFINITION_CHANGED")
        actual = vars(kind)
        if any(
            actual.get(field, _NATIVE_SYSTEM_QUERY_HISTORY_ABSENT) is not value
            for field, value in attributes
        ):
            raise RepositoryConflictError("OWNERSHIP_SYSTEM_ORIGINAL_HISTORY_DEFINITION_CHANGED")
        for original, code, original_globals, defaults, keywords in methods:
            if (
                original.__code__ is not code
                or original.__globals__ is not original_globals
                or original.__defaults__ is not defaults
                or original.__kwdefaults__ is not keywords
            ):
                raise RepositoryConflictError(
                    "OWNERSHIP_SYSTEM_ORIGINAL_HISTORY_DEFINITION_CHANGED"
                )


_NATIVE_SYSTEM_QUERY_HISTORY_NAMESPACE = globals()
_NATIVE_SYSTEM_QUERY_HISTORY_ABSENT = object()
_NATIVE_SYSTEM_QUERY_HISTORY_CAUSE_CLASS = OwnershipSystemQueryCause
_NATIVE_SYSTEM_QUERY_HISTORY_CACHE_CLASS = _OwnershipHistory
_NATIVE_SYSTEM_QUERY_HISTORY_INTENTS_CLASS = IntentRepository
_NATIVE_SYSTEM_QUERY_HISTORY_FUNCTIONS = tuple(
    (name, function, function.__code__, function.__globals__)
    for name, function in (
        ("_ownership_history", _ownership_history),
        ("_system_query_history_cause_type", _system_query_history_cause_type),
        ("_system_query_history_cache_type", _system_query_history_cache_type),
        (
            "_native_system_query_history_protocol_pending",
            _native_system_query_history_protocol_pending,
        ),
        (
            "IntentRepository._system_query_history_pending",
            IntentRepository._system_query_history_pending,  # noqa: SLF001 -- Defining-module original, never first-use capture.
        ),
    )
)
_NATIVE_SYSTEM_QUERY_HISTORY_DEFINITIONS = tuple(
    (
        kind.__name__,
        kind,
        kind.__mro__,
        tuple(
            (name, vars(kind).get(name, _NATIVE_SYSTEM_QUERY_HISTORY_ABSENT))
            for name in (
                *fields,
                "__init__",
                "__new__",
                "__getattribute__",
                "__getattr__",
                "__hash__",
                "__eq__",
                "__setattr__",
                "__delattr__",
                "__slots__",
                "__dict__",
            )
        ),
        tuple(
            (value, value.__code__, value.__globals__, value.__defaults__, value.__kwdefaults__)
            for name, value in vars(kind).items()
            if name
            in (
                *fields,
                "__init__",
                "__new__",
                "__getattribute__",
                "__getattr__",
                "__hash__",
                "__eq__",
                "__setattr__",
                "__delattr__",
            )
            and type(value) is _SystemProtocolFunction
        ),
    )
    for kind, fields in (
        (
            OwnershipSystemQueryCause,
            (
                "book",
                "client_id",
                "before",
                "before_sequence",
                "before_economic_sequence",
                "after",
                "query_sequence",
                "query_row_hash",
            ),
        ),
        (
            _OwnershipHistory,
            (
                "sequence",
                "row_hash",
                "observations",
                "projections",
                "position_projections",
                "system_queries",
            ),
        ),
        (IntentRepository, ("owner", "journal", "_system_query_history_pending")),
    )
)
_NATIVE_SYSTEM_QUERY_HISTORY_CAPSULE = (
    _NATIVE_SYSTEM_QUERY_HISTORY_NAMESPACE,
    _NATIVE_SYSTEM_QUERY_HISTORY_FUNCTIONS,
    _NATIVE_SYSTEM_QUERY_HISTORY_DEFINITIONS,
)
_NATIVE_SYSTEM_QUERY_HISTORY_PENDING_ORIGINAL = IntentRepository._system_query_history_pending  # noqa: SLF001 -- Defining-module original, never first-use capture.
_NATIVE_SYSTEM_QUERY_HISTORY_PENDING_CODE = IntentRepository._system_query_history_pending.__code__  # noqa: SLF001 -- Defining-module original, never first-use capture.
_NATIVE_SYSTEM_QUERY_HISTORY_PENDING_GLOBALS = (
    IntentRepository._system_query_history_pending.__globals__  # noqa: SLF001 -- Defining-module original, never first-use capture.
)
_NATIVE_SYSTEM_QUERY_HISTORY_PROTOCOL_ORIGINAL = _native_system_query_history_protocol_pending
_NATIVE_SYSTEM_QUERY_HISTORY_PROTOCOL_CODE = _native_system_query_history_protocol_pending.__code__
