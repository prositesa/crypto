"""Atomic durable acknowledgement transitions; no sender or effect execution."""

from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction
from types import MethodType
from typing import TYPE_CHECKING

from trader.store.audit_db import AuditContext, AuditLog, now
from trader.store.journal_db import DbJournal, key_text
from trader.store.migrate import require_full
from trader.store.repos.base import (
    effect_hash,
    insert_pending,
    load_row,
    outbox_pending,
    replace_pending,
)
from trader.store.repos.events import read_events
from trader.store.repos.models import FillRow, OrderRow
from trader.store.repos.reservations import keep_pending, last_snapshot, ledger_from_data
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import loads_strict
from trader_domain.exchange_models import PositionDirection, Side
from trader_domain.exec_ids import DispatchKey, Ownership
from trader_domain.exec_journal import note_payload
from trader_domain.exec_machine import (
    EffectKind,
    EvidenceSource,
    OrderEffect,
    OrderEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.exec_publication import (
    FillDisposition,
    FillPublicationData,
    PreparedFill,
    _issue_prepared_fill,
)
from trader_domain.risk_ports import AuditWriteError
from trader_domain.risk_records import content_hash, plain, plain_object
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationItem,
    ReservationLedger,
    confirm_terminal,
)
from trader_domain.risk_reservations import apply_fill as apply_reservation_fill
from trader_domain.user_events import OrderEvent

if TYPE_CHECKING:
    from decimal import Decimal

    from trader.store.connection import WriterConnection


class OmsConflictError(ValueError):
    """The requested order snapshot is stale, foreign or missing."""


class OmsEffectError(ValueError):
    """This bounded writer cannot perform the effects requested by a transition."""

    def __init__(self, effects: tuple[OrderEffect, ...]) -> None:
        self.effects = effects
        super().__init__("OMS_EFFECT_HANDLER_REQUIRED")


@dataclass(frozen=True, slots=True)
class OrderTransition:
    order: OrderRecord
    effects: tuple[OrderEffect, ...]
    duplicate: bool = False

    def __post_init__(self) -> None:
        if type(self.order) is not OrderRecord:
            raise TypeError("a native OrderRecord is required")
        if any(type(effect) is not OrderEffect for effect in self.effects):
            raise TypeError("native order effects are required")
        if type(self.duplicate) is not bool:
            raise TypeError("the duplicate marker must be boolean")


@dataclass(frozen=True, slots=True)
class FillTransition:
    order: OrderRecord
    effects: tuple[OrderEffect, ...]
    ledger: ReservationLedger
    reservation_id: str
    duplicate: bool = False

    def __post_init__(self) -> None:
        if type(self.order) is not OrderRecord:
            raise TypeError("a native OrderRecord is required")
        if any(type(effect) is not OrderEffect for effect in self.effects):
            raise TypeError("native order effects are required")
        if type(self.duplicate) is not bool:
            raise TypeError("the duplicate marker must be boolean")
        if type(self.ledger) is not ReservationLedger:
            raise TypeError("a native reservation ledger is required")
        if type(self.reservation_id) is not str or not self.reservation_id:
            raise ValueError("a reservation identity is required")


@dataclass(frozen=True, slots=True)
class _FillRequest:
    key: DispatchKey
    order: OrderRecord
    updated: OrderRecord
    evidence: OrderEvidence
    effects: tuple[OrderEffect, ...]


type _ReservationContext = tuple[ReservationLedger, ReservationItem, str]


class OMS:
    """Write acknowledgements and exact native fills through the Store's single writer."""

    def __init__(self, journal: DbJournal) -> None:
        if type(journal) is not DbJournal or type(journal.owner) is not WriterThread:
            raise TypeError("an actual DbJournal and its single writer are required")
        self._journal = journal
        self._owner = journal.owner

    def acknowledge(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence
    ) -> OrderTransition:
        """Commit an ACKED result and its evidence atomically, or replay it unchanged."""
        if (
            type(key) is not DispatchKey
            or type(order) is not OrderRecord
            or type(evidence) is not OrderEvidence
        ):
            raise TypeError("native dispatch, order and evidence values are required")
        updated, effects = apply_evidence(order, evidence)
        if updated.state is not OrderState.ACKED or effects:
            raise OmsEffectError(effects)

        def write(writer: WriterConnection) -> OrderTransition:
            with writer.transaction():
                previous = self._current(writer, key, order)
                if self._journal.note_pending(writer, key, evidence):
                    if not _matches(previous, updated, key):
                        raise OmsConflictError("OMS_DUPLICATE_STATE_CONFLICT")
                    return OrderTransition(updated, effects, duplicate=True)
                if not _matches(previous, order, key):
                    raise OmsConflictError("OMS_STALE_OR_FOREIGN_ORDER")
                row = _updated_row(previous, updated, self._owner.clock.now_utc_ns())
                context = AuditContext(previous.origin, "execution.oms.acknowledge", previous.book)
                payload = _state_payload(row, previous)
                sequence = replace_pending(
                    writer,
                    row,
                    previous,
                    self._owner.clock,
                    context,
                    "OMS_ORDER_ACKNOWLEDGED",
                )
                outbox_pending(
                    writer,
                    self._owner.clock,
                    context,
                    "ORDER_SUBMITTED",
                    payload,
                    sequence,
                )
                return OrderTransition(updated, effects)

        return self._owner.call(write, wait_timeout_ms=self._journal.timeout_ms)

    def fill(self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence) -> FillTransition:
        """Commit one exact native stream fill and its reservation outcome."""
        if (
            type(key) is not DispatchKey
            or type(order) is not OrderRecord
            or type(evidence) is not OrderEvidence
        ):
            raise TypeError("native dispatch, order and evidence values are required")
        updated, effects = apply_evidence(order, evidence)
        if evidence.source is not EvidenceSource.STREAM or type(evidence.event) is not OrderEvent:
            raise OmsEffectError(effects)
        delta = updated.cumulative_quantity - order.cumulative_quantity
        if delta > 0 and not _fill_effects(updated, effects, delta):
            raise OmsEffectError(effects)
        request = _FillRequest(key, order, updated, evidence, effects)
        return self._owner.call(
            lambda writer: self._fill_commit(writer, request),
            wait_timeout_ms=self._journal.timeout_ms,
        )

    def _fill_commit(self, writer: WriterConnection, request: _FillRequest) -> FillTransition:
        with writer.transaction():
            if writer.query("SELECT seq FROM risk_publication LIMIT 1"):
                raise OmsConflictError("OMS_NATIVE_FINANCIAL_PUBLISHER_REQUIRED")
            return self._fill_pending(writer, request)

    def _duplicate_fill(
        self,
        writer: WriterConnection,
        previous: OrderRow,
        reservation: _ReservationContext,
        request: _FillRequest,
        existing: FillRow,
    ) -> FillTransition:
        snapshot, item, reservation_id = reservation
        _, fill_row = _stream_fill(
            request, item, previous, now(self._owner.clock), recorded_quantity=existing.qty
        )
        if not _same_fill(existing, fill_row) or not _matches(
            previous, request.updated, request.key
        ):
            raise OmsConflictError("OMS_FILL_ID_CONFLICT")
        effects = _durable_fill_effects(writer, request, previous, existing)
        return FillTransition(request.updated, effects, snapshot, reservation_id, duplicate=True)

    def _commit_new_fill(
        self,
        writer: WriterConnection,
        previous: OrderRow,
        reservation: _ReservationContext,
        request: _FillRequest,
    ) -> FillTransition:
        snapshot, item, reservation_id = reservation
        if not _matches(previous, request.order, request.key):
            raise OmsConflictError("OMS_STALE_OR_FOREIGN_ORDER")
        reservation_event, fill_row = _stream_fill(request, item, previous, now(self._owner.clock))
        if _existing_fill(writer, self._owner, previous, fill_row.trade_id) is not None:
            raise OmsConflictError("OMS_FILL_ID_CONFLICT")
        ledger = self._reservation_outcome(reservation, request.updated, reservation_event)
        stream = request.evidence.event
        if type(stream) is not OrderEvent:
            raise OmsEffectError(request.effects)
        row = _updated_fill_row(previous, request.updated, stream, now(self._owner.clock))
        context = AuditContext(previous.origin, "execution.oms.fill", previous.book)
        payload = {
            **_fill_payload(fill_row),
            "dispatch_key": key_text(request.key),
            "effects": _effects_data(request.effects),
            "order": _state_payload(row, previous),
        }
        fill_sequence = (
            AuditLog(writer, self._owner.clock)
            .append_pending("OMS_FILL_RECORDED", payload, context)
            .sequence
        )
        insert_pending(writer, fill_row, fill_sequence)
        replace_pending(writer, row, previous, self._owner.clock, context, "OMS_ORDER_FILLED")
        keep_pending(writer, self._owner, ledger, snapshot.revision)
        outbox_pending(
            writer,
            self._owner.clock,
            context,
            "ORDER_PARTIAL_FILL"
            if request.updated.state is OrderState.PARTIALLY_FILLED
            else "ORDER_FILLED",
            payload,
            fill_sequence,
        )
        return FillTransition(request.updated, request.effects, ledger, reservation_id)

    def _reservation_outcome(
        self,
        reservation: _ReservationContext,
        updated: OrderRecord,
        event: ReservationEvent,
    ) -> ReservationLedger:
        snapshot, _, reservation_id = reservation
        transition = apply_reservation_fill(snapshot, reservation_id, event)
        if transition.duplicate or transition.faults:
            raise OmsConflictError("OMS_RESERVATION_FILL_REFUSED")
        ledger = transition.ledger
        if updated.state is OrderState.FILLED:
            terminal = replace(
                event,
                kind=ReservationEventKind.TERMINAL,
                units=Fraction(updated.cumulative_quantity),
            )
            confirmed = confirm_terminal(ledger, reservation_id, terminal)
            if confirmed.duplicate or confirmed.faults:
                raise OmsConflictError("OMS_RESERVATION_TERMINAL_REFUSED")
            ledger = confirmed.ledger
        if ledger.revision <= snapshot.revision:
            raise OmsConflictError("OMS_RESERVATION_DID_NOT_ADVANCE")
        return ledger

    def _fill_pending(self, writer: WriterConnection, request: _FillRequest) -> FillTransition:
        """The original exact fill body inside its native publisher's FULL transaction."""
        previous = self._current(writer, request.key, request.order)
        reservation = _reservation(writer, request.key, request.order, previous)
        event = request.evidence.event
        if type(event) is not OrderEvent or type(event.trade_id) is not str:
            raise OmsConflictError("OMS_FILL_FACTS_REFUSED")
        existing = _existing_fill(writer, self._owner, previous, event.trade_id)
        if existing is not None:
            return self._duplicate_fill(writer, previous, reservation, request, existing)
        delta = request.updated.cumulative_quantity - request.order.cumulative_quantity
        if not _fill_effects(request.updated, request.effects, delta):
            raise OmsEffectError(request.effects)
        if self._journal.note_pending(writer, request.key, request.evidence):
            raise OmsConflictError("OMS_DUPLICATE_FILL_MISSING_OR_CHANGED")
        return self._commit_new_fill(writer, previous, reservation, request)

    def verify_native_owner(self) -> None:
        if (
            type(self) is not OMS
            or set(vars(self)) != {"_owner", "_journal"}
            or type(self._journal) is not DbJournal
            or type(self._owner) is not WriterThread
            or self._journal.owner is not self._owner
            or self._owner.schema.database_name != "core.db"
        ):
            raise OmsConflictError("OMS_NATIVE_ORIGINAL_OWNER_REQUIRED")
        operation = self._owner.call
        if (
            type(operation) is not MethodType
            or operation.__self__ is not self._owner
            or operation.__func__ is not WriterThread.call
        ):
            raise OmsConflictError("OMS_NATIVE_ORIGINAL_WRITER_OPERATION_CHANGED")
        operation(require_full)

    def prepare_fill(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence
    ) -> PreparedFill:
        """Read original audited rows and native fill facts; publish no effect or authority."""
        self.verify_native_owner()
        if (
            type(key) is not DispatchKey
            or type(order) is not OrderRecord
            or type(evidence) is not OrderEvidence
        ):
            raise TypeError("native dispatch, order and evidence values are required")
        updated, effects = apply_evidence(order, evidence)
        if evidence.source is not EvidenceSource.STREAM or type(evidence.event) is not OrderEvent:
            raise OmsEffectError(effects)
        delta = updated.cumulative_quantity - order.cumulative_quantity
        if delta > 0 and not _fill_effects(updated, effects, delta):
            raise OmsEffectError(effects)
        request = _FillRequest(key, order, updated, evidence, effects)

        original_writer = self._owner

        def read(writer: WriterConnection) -> FillPublicationData:
            previous = self._current(writer, key, order)
            reservation = _reservation(writer, key, order, previous)
            stream = evidence.event
            if type(stream) is not OrderEvent or type(stream.trade_id) is not str:
                raise OmsConflictError("OMS_FILL_FACTS_REFUSED")
            existing = _existing_fill(writer, original_writer, previous, stream.trade_id)
            ledger, item, reservation_id = reservation
            if existing is not None:
                retained = self._duplicate_fill(writer, previous, reservation, request, existing)
                return FillPublicationData(
                    key,
                    order,
                    retained.order,
                    evidence,
                    retained.effects,
                    ledger,
                    retained.ledger,
                    reservation_id,
                    effect_hash(previous),
                    effect_hash(existing),
                    FillDisposition.RETAINED,
                    (),
                )
            if not _matches(previous, order, key):
                raise OmsConflictError("OMS_STALE_OR_FOREIGN_ORDER")
            delta = request.updated.cumulative_quantity - order.cumulative_quantity
            if not _fill_effects(request.updated, request.effects, delta):
                raise OmsEffectError(request.effects)
            event, _ = _stream_fill(request, item, previous, now(original_writer.clock))
            after = self._reservation_outcome(reservation, request.updated, event)
            events: tuple[ReservationEvent, ...] = (event,)
            if request.updated.state is OrderState.FILLED:
                events = (
                    *events,
                    replace(
                        event,
                        kind=ReservationEventKind.TERMINAL,
                        units=Fraction(request.updated.cumulative_quantity),
                    ),
                )
            return FillPublicationData(
                key,
                order,
                request.updated,
                evidence,
                request.effects,
                ledger,
                after,
                reservation_id,
                effect_hash(previous),
                None,
                FillDisposition.FRESH,
                events,
            )

        data = original_writer.call(read)
        if self._owner is not original_writer or self._journal.owner is not original_writer:
            raise OmsConflictError("OMS_NATIVE_ORIGINAL_WRITER_CHANGED")
        return _issue_prepared_fill(original_writer, data)

    def publish_financial_fill(
        self,
        original_writer: object,
        before: bytes,
        candidates: tuple[bytes, ...],
        prepared: PreparedFill,
    ) -> FillTransition:
        """Commit original OMS effects and full financial checkpoints in one FULL transaction."""
        if type(original_writer) is not WriterThread or self._owner is not original_writer:
            raise OmsConflictError("OMS_NATIVE_ORIGINAL_WRITER_CHANGED")
        self.verify_native_owner()
        prepared.check(original_writer)
        data = prepared.data
        bound = OMS(DbJournal(original_writer, timeout_ms=self._journal.timeout_ms))
        operation = original_writer.call

        def write(writer: WriterConnection) -> FillTransition:
            require_full(writer)
            with writer.transaction():
                if self._owner is not original_writer or self._journal.owner is not original_writer:
                    raise OmsConflictError("OMS_NATIVE_ORIGINAL_WRITER_CHANGED")
                financial = RiskPublicationRepository(original_writer)
                current = financial._read(writer)  # noqa: SLF001 - same native writer/publication boundary
                if current is None or current.snapshot != before:
                    raise AuditWriteError("DB_FINANCIAL_OMS_CAS_LOST")
                previous = bound._current(writer, data.key, data.before)
                if effect_hash(previous) != data.order_sha256:
                    raise OmsConflictError("OMS_NATIVE_PREPARED_ORDER_CHANGED")
                ledger, _, _ = _reservation(writer, data.key, data.before, previous)
                if ledger != data.ledger_before:
                    raise OmsConflictError("OMS_NATIVE_PREPARED_LEDGER_CHANGED")
                stream = data.evidence.event
                if type(stream) is not OrderEvent or type(stream.trade_id) is not str:
                    raise OmsConflictError("OMS_FILL_FACTS_REFUSED")
                existing = _existing_fill(writer, original_writer, previous, stream.trade_id)
                if data.disposition is FillDisposition.RETAINED:
                    if existing is None or effect_hash(existing) != data.fill_sha256:
                        raise OmsConflictError("OMS_NATIVE_PREPARED_FILL_CHANGED")
                elif existing is not None:
                    raise OmsConflictError("OMS_NATIVE_PREPARED_FILL_ALREADY_RECORDED")
                updated, effects = apply_evidence(data.before, data.evidence)
                request = _FillRequest(data.key, data.before, updated, data.evidence, effects)
                result = bound._fill_pending(writer, request)
                if (
                    result.order != data.after
                    or result.effects != data.effects
                    or result.ledger != data.ledger_after
                    or result.reservation_id != data.reservation_id
                    or result.duplicate is not (data.disposition is FillDisposition.RETAINED)
                ):
                    raise OmsConflictError("OMS_NATIVE_PREPARED_OUTCOME_CHANGED")
                financial.complete_fill_pending(writer, before, candidates, data)
                return result

        # Native financial publication waits for actual commit, like the existing
        # financial Store. The legacy journal caller wait budget remains unchanged.
        return operation(write)

    def _current(self, writer: WriterConnection, key: DispatchKey, order: OrderRecord) -> OrderRow:
        row = load_row(writer, OrderRow, (order.client_id,), self._owner.clock)
        if row is None or not _identity(row, order, key):
            raise OmsConflictError("OMS_ORDER_NOT_FOUND_OR_FOREIGN")
        return row


def _identity(row: OrderRow, order: OrderRecord, key: DispatchKey) -> bool:
    return (
        row.intent_id == key.intent_id
        and row.purpose == key.purpose.value
        and row.attempt == key.attempt
        and row.client_id == order.client_id
        and row.book is order.scope.book
        and row.venue_id is order.scope.venue_id
        and row.venue is order.key.segment
        and row.symbol == order.key.symbol
        and row.family is order.family
        and row.qty == order.quantity
    )


def _matches(row: OrderRow, order: OrderRecord, key: DispatchKey) -> bool:
    return (
        _identity(row, order, key)
        and order.state is not None
        and row.state == order.state.value
        and row.pending_op == order.pending_op.value
        and row.cum_qty == order.cumulative_quantity
        and row.order_id == order.order_id
        and row.last_source == (None if order.last_source is None else order.last_source.value)
        and row.last_exchange_T == order.last_exchange_ms
        and row.er == order.expiry_reason_raw
    )


def _updated_row(previous: OrderRow, order: OrderRecord, timestamp: int) -> OrderRow:
    return OrderRow.model_validate(
        {
            **vars(previous),
            "state": order.state.value if order.state is not None else None,
            "pending_op": order.pending_op.value,
            "cum_qty": order.cumulative_quantity,
            "order_id": order.order_id,
            "last_source": None if order.last_source is None else order.last_source.value,
            "last_exchange_T": order.last_exchange_ms,
            "er": order.expiry_reason_raw,
            "revision": previous.revision + 1,
            "ts_utc_ns": timestamp,
        },
        strict=True,
    )


def _state_payload(row: OrderRow, previous: OrderRow) -> dict[str, object]:
    return {
        "table": "order",
        "key": (row.client_id,),
        "after": plain_object(row),
        "effect_hash": effect_hash(row),
        "before_hash": effect_hash(previous),
    }


def _reservation(
    writer: WriterConnection,
    key: DispatchKey,
    order: OrderRecord,
    previous: OrderRow,
) -> _ReservationContext:
    reservation_id = previous.reservation_id
    snapshot = last_snapshot(writer, order.scope.book)
    if snapshot is None or reservation_id is None:
        raise OmsConflictError("OMS_RESERVATION_NOT_FOUND")
    ledger = ledger_from_data(snapshot.get("ledger"))
    if (
        type(ledger) is not ReservationLedger
        or ledger.book is not order.scope.book
        or snapshot.get("ledger_revision") != ledger.revision
    ):
        raise OmsConflictError("OMS_RESERVATION_SNAPSHOT_REFUSED")
    for item in ledger.items:
        original = item.spec.original
        if (
            original.reservation_id == reservation_id
            and original.intent_id == key.intent_id
            and original.key == order.key
            and original.quantity == order.quantity
            and item.binding is not None
            and item.binding.client_order_id == order.client_id
        ):
            return ledger, item, reservation_id
    raise OmsConflictError("OMS_RESERVATION_BINDING_REFUSED")


def _stream_fill(
    request: _FillRequest,
    item: ReservationItem,
    previous: OrderRow,
    timestamp: int,
    *,
    recorded_quantity: Decimal | None = None,
) -> tuple[ReservationEvent, FillRow]:
    key, order, updated, evidence = request.key, request.order, request.updated, request.evidence
    event = evidence.event
    if evidence.source is not EvidenceSource.STREAM or type(event) is not OrderEvent:
        raise OmsEffectError((OrderEffect(EffectKind.PROTECT_FILL),))
    delta = (
        updated.cumulative_quantity - order.cumulative_quantity
        if recorded_quantity is None
        else recorded_quantity
    )
    original = item.spec.original
    if (
        type(event.trade_id) is not str
        or not event.trade_id
        or event.last_quantity != delta
        or delta <= 0
        or event.last_price is None
        or event.order_trade_time_ms is None
        or updated.order_id is None
        or previous.side != event.side.value
        or (original.direction is PositionDirection.LONG and event.side is not Side.BUY)
        or (original.direction is PositionDirection.SHORT and event.side is not Side.SELL)
    ):
        raise OmsConflictError("OMS_FILL_FACTS_REFUSED")
    encoded = note_payload(key, evidence)
    evidence_hash = content_hash(loads_strict(encoded))
    event_id = content_hash({"dk": key_text(key), "evidence": loads_strict(encoded)})
    binding = OrderBinding(order.scope.book, order.key, original.trade_ref, order.client_id)
    reservation_event = ReservationEvent(
        ReservationEventKind.FILL, event_id, binding, Fraction(delta), evidence_hash
    )
    fill_row = FillRow(
        book=order.scope.book,
        venue_id=order.scope.venue_id,
        venue=order.key.segment,
        symbol=order.key.symbol,
        trade_id=event.trade_id,
        order_id=updated.order_id,
        client_id=order.client_id,
        trade_ref=original.trade_ref,
        side=event.side.value,
        qty=event.last_quantity,
        price=event.last_price,
        commission=event.commission,
        commission_asset=event.commission_asset,
        realized_pnl=event.realized_pnl,
        event_time_ms=event.order_trade_time_ms,
        ownership=Ownership.OWN.value,
        ts_utc_ns=timestamp,
    )
    return reservation_event, fill_row


def _existing_fill(
    writer: WriterConnection, owner: WriterThread, previous: OrderRow, trade_id: str
) -> FillRow | None:
    return load_row(
        writer,
        FillRow,
        (previous.venue_id.value, previous.venue.value, previous.symbol, trade_id),
        owner.clock,
    )


def _same_fill(existing: FillRow | None, proposed: FillRow) -> bool:
    if existing is None:
        return False
    names = (
        "book",
        "venue_id",
        "venue",
        "symbol",
        "trade_id",
        "order_id",
        "client_id",
        "trade_ref",
        "side",
        "qty",
        "price",
        "commission",
        "commission_asset",
        "realized_pnl",
        "event_time_ms",
        "ownership",
    )
    return all(getattr(existing, name) == getattr(proposed, name) for name in names)


def _updated_fill_row(
    previous: OrderRow, order: OrderRecord, evidence: OrderEvent, timestamp: int
) -> OrderRow:
    row = _updated_row(previous, order, timestamp)
    return OrderRow.model_validate(
        {
            **vars(row),
            "avg_price": (
                row.avg_price if evidence.average_price is None else evidence.average_price
            ),
            "terminal_unfilled_qty": (
                order.quantity - order.cumulative_quantity
                if order.state is OrderState.FILLED
                else row.terminal_unfilled_qty
            ),
        },
        strict=True,
    )


def _fill_payload(row: FillRow) -> dict[str, object]:
    return {
        "table": "fill",
        "key": (row.venue_id.value, row.venue.value, row.symbol, row.trade_id),
        "after": plain_object(row),
        "effect_hash": effect_hash(row),
    }


def _fill_effects(order: OrderRecord, effects: tuple[OrderEffect, ...], delta: Decimal) -> bool:
    return (
        delta > 0
        and order.state in {OrderState.PARTIALLY_FILLED, OrderState.FILLED}
        and effects
        == (OrderEffect(EffectKind.PROTECT_FILL, delta), OrderEffect(EffectKind.VERIFY_ORDER))
    )


def _effects_data(effects: tuple[OrderEffect, ...]) -> list[dict[str, object]]:
    return [{"kind": effect.kind.value, "quantity": plain(effect.quantity)} for effect in effects]


def _durable_fill_effects(
    writer: WriterConnection, request: _FillRequest, previous: OrderRow, row: FillRow
) -> tuple[OrderEffect, ...]:
    sequences = writer.query(
        "SELECT e.seq FROM event_outbox AS e JOIN fill AS f ON e.audit_seq=f.audit_seq "
        "WHERE f.venue_id=? AND f.venue=? AND f.symbol=? AND f.trade_id=?",
        (row.venue_id.value, row.venue.value, row.symbol, row.trade_id),
    )
    if len(sequences) != 1 or type(sequences[0][0]) is not int:
        raise OmsConflictError("OMS_DUPLICATE_DURABLE_EFFECTS_MISSING")
    sequence = sequences[0][0]
    events = read_events(writer, after=sequence - 1, limit=1)
    if len(events) != 1 or events[0].sequence != sequence:
        raise OmsConflictError("OMS_DUPLICATE_DURABLE_EFFECTS_MISSING")
    event = events[0]
    effects = (OrderEffect(EffectKind.PROTECT_FILL, row.qty), OrderEffect(EffectKind.VERIFY_ORDER))
    payload = event.payload
    state = payload.get("order")
    if type(state) is not dict or set(state) != {
        "table",
        "key",
        "after",
        "effect_hash",
        "before_hash",
    }:
        raise OmsConflictError("OMS_DUPLICATE_DURABLE_EFFECTS_CHANGED")
    after = state["after"]
    native = request.evidence.event
    if type(after) is not dict or type(native) is not OrderEvent:
        raise OmsConflictError("OMS_DUPLICATE_DURABLE_EFFECTS_CHANGED")
    expected = {
        **_fill_payload(row),
        "dispatch_key": key_text(request.key),
        "effects": _effects_data(effects),
        "order": state,
    }
    if (
        payload != plain_object(expected)
        or state["table"] != "order"
        or state["key"] != [previous.client_id]
        or state["effect_hash"] != content_hash(after)
        or after.get("client_id") != previous.client_id
        or after.get("intent_id") != previous.intent_id
        or after.get("book") != previous.book.value
        or after.get("venue_id") != previous.venue_id.value
        or after.get("venue") != previous.venue.value
        or after.get("symbol") != previous.symbol
        or after.get("cum_qty") != plain(native.cumulative_quantity)
        or event.kind
        != (
            "ORDER_FILLED"
            if after.get("state") == OrderState.FILLED.value
            else "ORDER_PARTIAL_FILL"
        )
    ):
        raise OmsConflictError("OMS_DUPLICATE_DURABLE_EFFECTS_CHANGED")
    return effects
