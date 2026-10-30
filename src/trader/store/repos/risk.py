"""E4 durable P4 AuditSink/RiskStore, with explicit per-venue/aggregate state identity.

These are history and restart inputs, never AuthorityState. P4 records keep their
original seals in their own chain; SQL audit separately chains every field/effect.
The deprecated book-only load refuses ambiguous multiple venue slots instead of
silently returning another venue. No saved state restores LIVE authorization.
"""

from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast
from weakref import WeakKeyDictionary

from pydantic import TypeAdapter

from trader.store.audit_db import AuditContext
from trader.store.audit_db import AuditLog as Audit
from trader.store.connection import WriterConnection
from trader.store.errors import StoreError
from trader.store.migrate import require_full
from trader.store.repos.base import (
    RepositoryConflictError,
    effect_hash,
    insert_pending,
    load_row,
    sql_values,
)
from trader.store.repos.models import (
    ROW_TABLES,
    Record,
    RiskCheckRow,
    RiskEventRow,
    RiskLimitSetRow,
    RiskStateRow,
    ScenarioSetRow,
)
from trader.store.repos.native import model_copy
from trader.store.writer_thread import WriterClosedError
from trader_domain.canonical_json import loads_strict
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import AuditWriteError, RiskStoreError
from trader_domain.risk_records import (
    GENESIS_HASH,
    ChainedRecord,
    JsonObject,
    RecordKind,
    RiskCheckRecord,
    RiskEventRecord,
    RiskLimitSetRecord,
    RiskStateRecord,
    ScenarioSetRecord,
    canonical_json,
    plain_object,
    verify_chain,
)
from trader_domain.risk_state import RiskState
from trader_domain.risk_verdict import RiskVerdict
from trader_domain.venues import VenueId, venue_of

if TYPE_CHECKING:
    from trader.store.writer_thread import WriterThread

_TYPES = {
    RecordKind.RISK_CHECK: RiskCheckRecord,
    RecordKind.RISK_LIMIT_SET: RiskLimitSetRecord,
    RecordKind.RISK_EVENT: RiskEventRecord,
    RecordKind.RISK_STATE: RiskStateRecord,
    RecordKind.SCENARIO_SET: ScenarioSetRecord,
}
type RiskRecord = (
    RiskCheckRecord | RiskLimitSetRecord | RiskEventRecord | RiskStateRecord | ScenarioSetRecord
)
_ADAPTER: TypeAdapter[RiskRecord] = TypeAdapter(
    RiskCheckRecord | RiskLimitSetRecord | RiskEventRecord | RiskStateRecord | ScenarioSetRecord
)


def checked_record(value: ChainedRecord) -> ChainedRecord:
    if type(value) not in _TYPES.values():
        raise AuditWriteError("DB_RISK_RECORD_KIND")
    result = model_copy(type(value), value)
    result.verify()
    return result


def _head(writer: WriterConnection) -> str:
    rows = writer.query(
        "SELECT risk_record_hash FROM audit_log WHERE risk_record_hash IS "
        "NOT NULL ORDER BY seq DESC LIMIT 1"
    )
    if not rows:
        return GENESIS_HASH
    if type(rows[0][0]) is not str:
        raise AuditWriteError("DB_RISK_HEAD_INVALID")
    return rows[0][0]


def _optional_text(value: object) -> str | None:
    return value if type(value) is str else None


def _optional_version(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _scenario_row(record: ScenarioSetRecord) -> ScenarioSetRow:
    return ScenarioSetRow(
        scenario_set_hash=record.scenario_set_hash,
        version=_optional_version(record.scenario_set.get("v")),
        scenarios_json=canonical_json(record.scenario_set),
        record_hash=record.record_hash,
        record_json=record.to_json(),
        ts_utc_ns=record.at_utc_ns,
    )


def _projection(record: ChainedRecord) -> Record | None:
    if type(record) is ScenarioSetRecord:
        return _scenario_row(record)
    if type(record) is RiskLimitSetRecord:
        carried = record.limit_set
        return RiskLimitSetRow(
            limit_set_hash=record.limit_set_hash,
            version=_optional_version(carried.get("v")),
            status=_optional_text(carried.get("status")),
            label=_optional_text(carried.get("label")),
            object_hash=str(carried["object_hash"]),
            limits_json=canonical_json(carried.get("limits")),
            record_hash=record.record_hash,
            record_json=record.to_json(),
            ts_utc_ns=record.at_utc_ns,
        )
    if type(record) is RiskEventRecord:
        event = plain_object(record.event)
        book_text = event.get("book")
        venue_text = event.get("venue_id")
        book = RiskBook(book_text) if isinstance(book_text, str) else None
        return RiskEventRow(
            event_id=record.record_hash,
            book=book,
            venue_id=VenueId(venue_text) if isinstance(venue_text, str) else None,
            kind=str(event["event_kind"]),
            event_json=canonical_json(event),
            record_hash=record.record_hash,
            record_json=record.to_json(),
            ts_utc_ns=record.at_utc_ns,
        )
    if type(record) is RiskCheckRecord:
        verdict: RiskVerdict | None
        try:
            verdict = RiskVerdict.from_record(record.verdict)
            if verdict.intent_id != record.intent_id or verdict.book is not record.book:
                verdict = None
        except ValueError:
            verdict = None
        return RiskCheckRow(
            check_id=record.record_hash,
            verdict_id=None if verdict is None else verdict.verdict_hash,
            intent_id=record.intent_id,
            book=record.book,
            venue_id=None if verdict is None else venue_of(verdict.venue),
            venue=None if verdict is None else verdict.venue,
            symbol=_optional_text(record.intent.get("symbol")),
            decision=None if verdict is None else verdict.decision.value,
            effect=None if verdict is None else verdict.effect.value,
            inputs_hash=None if verdict is None else verdict.inputs_hash,
            limit_set_hash=None if verdict is None else verdict.limit_set_hash,
            limit_set_version=None
            if verdict is None
            else _optional_version(getattr(verdict, "limit_set_version", None)),
            reservation_id=None if verdict is None else verdict.reservation_id,
            valid_until_utc_ns=None if verdict is None else verdict.valid_until_utc_ns,
            intent_json=canonical_json(record.intent),
            verdict_json=canonical_json(record.verdict),
            record_hash=record.record_hash,
            record_json=record.to_json(),
            ts_utc_ns=record.at_utc_ns,
        )
    return None


def append_pending(
    writer: WriterConnection,
    owner: WriterThread,
    record: ChainedRecord,
    *,
    effect: Record | None = None,
) -> int:
    record = checked_record(record)
    existing = writer.query(
        "SELECT seq,payload_json FROM audit_log WHERE risk_record_hash=?", (record.record_hash,)
    )
    if existing:
        body = plain_object(loads_strict(str(existing[0][1]).encode("ascii")))
        if body.get("record") != plain_object(record):
            raise AuditWriteError("DB_RISK_HASH_CONTENT_CONFLICT")
        return cast("int", existing[0][0])
    if record.prev_hash != _head(writer):
        raise AuditWriteError("DB_RISK_CHAIN_CONFLICT")
    projected = _projection(record) if effect is None else effect
    table = None
    if projected is not None:
        table, primary, _ = ROW_TABLES[type(projected)]
        values = sql_values(projected)
        prior = load_row(
            writer, type(projected), tuple(values[name] for name in primary), owner.clock
        )
        if prior is not None:
            if (
                type(projected) is ScenarioSetRow
                and type(prior) is ScenarioSetRow
                and prior.scenarios_json == projected.scenarios_json
            ):
                projected = None
            elif type(projected) is not RiskStateRow:
                raise AuditWriteError("DB_RISK_IDENTITY_CONFLICT")
    book = getattr(record, "book", None)
    context = AuditContext("SYSTEM", "risk.repository", book)
    payload: dict[str, object] = {"record": plain_object(record)}
    if projected is not None:
        payload.update(
            table=table, effect_hash=effect_hash(projected), after=plain_object(projected)
        )
    head = Audit(writer, owner.clock).append_pending(
        "RISK_RECORD", payload, context, risk_record_hash=record.record_hash
    )
    if projected is not None and type(projected) is not RiskStateRow:
        insert_pending(writer, projected, head.sequence)
    return head.sequence


class RiskAuditSink:
    def __init__(self, owner: WriterThread) -> None:
        self.owner = owner

    def head_hash(self) -> str:
        try:
            return self.owner.call(_head)
        except (StoreError, sqlite3.Error, OSError, ValueError, TypeError, WriterClosedError):
            raise AuditWriteError("DB_RISK_HEAD_UNAVAILABLE") from None

    def append(self, record: ChainedRecord) -> None:
        checked = checked_record(record)

        def write(writer: WriterConnection) -> None:
            with writer.transaction():
                append_pending(writer, self.owner, checked)

        try:
            self.owner.call(write)
        except (StoreError, sqlite3.Error, OSError, ValueError, TypeError, WriterClosedError):
            raise AuditWriteError("DB_RISK_APPEND_FAILED") from None

    def records(self) -> tuple[ChainedRecord, ...]:
        def read(writer: WriterConnection) -> tuple[ChainedRecord, ...]:
            result: list[ChainedRecord] = []
            for row in writer.query(
                "SELECT payload_json FROM audit_log WHERE risk_record_hash IS NOT NULL ORDER BY seq"
            ):
                payload = plain_object(loads_strict(str(row[0]).encode("ascii")))
                record = _ADAPTER.validate_json(canonical_json(payload["record"]), strict=True)
                record.verify()
                result.append(record)
            verify_chain(result)
            return tuple(result)

        return self.owner.call(read)


@dataclass(frozen=True, slots=True)
class _StateIndex:
    """The latest sealed R8 state record per (book, scope), as of one verified risk record."""

    sequence: int
    record_hash: str
    latest: dict[tuple[RiskBook, str], RiskStateRecord]


# Per single-writer connection (this process only): a work bound for SqlRiskStore.save, never
# authority. The entry is removed before it is advanced; a changed last record re-reads all.
_STATE_INDEX: Final[WeakKeyDictionary[WriterConnection, _StateIndex]] = WeakKeyDictionary()


def _state_index(writer: WriterConnection) -> _StateIndex:
    cacheable = type(writer) is WriterConnection
    index = _STATE_INDEX.pop(writer, None) if cacheable else None
    if (
        index is not None
        and index.sequence
        and writer.query("SELECT risk_record_hash FROM audit_log WHERE seq=?", (index.sequence,))
        != [(index.record_hash,)]
    ):
        index = None
    if index is None:
        index = _StateIndex(0, GENESIS_HASH, {})
    added: list[ChainedRecord] = []
    sequence = index.sequence
    for row in writer.query(
        "SELECT seq,payload_json FROM audit_log WHERE risk_record_hash IS NOT NULL AND seq>? "
        "ORDER BY seq",
        (index.sequence,),
    ):
        payload = plain_object(loads_strict(str(row[1]).encode("ascii")))
        record = _ADAPTER.validate_json(canonical_json(payload["record"]), strict=True)
        record.verify()
        added.append(record)
        sequence = cast("int", row[0])
    verify_chain(added, start=index.record_hash)
    latest = index.latest
    for item in added:
        if type(item) is RiskStateRecord:
            latest[(item.book, canonical_json(item.state.get("scope")))] = item
    result = _StateIndex(sequence, added[-1].record_hash if added else index.record_hash, latest)
    if cacheable:
        _STATE_INDEX[writer] = result
    return result


def scope_key(scope: RiskScope) -> str:
    return scope.kind.value + ("" if scope.venue is None else ":" + scope.venue.value)


def state_row(state: RiskState, record: RiskStateRecord, revision: int) -> RiskStateRow:
    ledger = state.ledger
    return RiskStateRow(
        book=state.book,
        scope_key=scope_key(state.scope),
        scope_kind=state.scope.kind.value,
        venue_id=state.scope.venue,
        durable=state.durable,
        status=state.status.value,
        equity=ledger.equity,
        reference_capital=ledger.reference_capital,
        nav_num=str(ledger.nav.numerator),
        nav_den=str(ledger.nav.denominator),
        hwm_nav_num=str(ledger.hwm_nav.numerator),
        hwm_nav_den=str(ledger.hwm_nav.denominator),
        hwm_closed_num=str(ledger.hwm_closed_nav.numerator),
        hwm_closed_den=str(ledger.hwm_closed_nav.denominator),
        day_latched=state.day.latched,
        day_key=state.day.day_key,
        risk_per_trade=state.working.risk_per_trade,
        daily_loss=state.working.daily_loss,
        drawdown=state.working.drawdown,
        fast=state.working.fast,
        f_cert=state.working.fast,
        trips_json=canonical_json(state.trips),
        consecutive_losses=state.consecutive_losses,
        state_json=canonical_json(record.state),
        state_hash=hashlib.sha256(canonical_json(record.state).encode("ascii")).hexdigest(),
        record_hash=record.record_hash,
        record_json=record.to_json(),
        revision=revision,
        ts_utc_ns=record.at_utc_ns,
    )


class SqlRiskStore:
    def __init__(self, owner: WriterThread) -> None:
        self.owner = owner

    def is_durable(self) -> bool:

        self.owner.call(require_full)
        return True

    def load_scope(self, book: RiskBook, scope: RiskScope) -> JsonObject | None:
        if type(book) is not RiskBook or type(scope) is not RiskScope:
            raise RiskStoreError("DB_RISK_SCOPE_REFUSED")

        def read(writer: WriterConnection) -> JsonObject | None:
            row = load_row(writer, RiskStateRow, (book.value, scope_key(scope)), self.owner.clock)
            if row is None:
                return None
            record = RiskStateRecord.from_json(row.record_json)
            if (
                record.book is not book
                or hashlib.sha256(canonical_json(record.state).encode("ascii")).hexdigest()
                != row.state_hash
            ):
                raise RiskStoreError("DB_RISK_STATE_CHANGED")
            return plain_object(record.state)

        try:
            return self.owner.call(read)
        except (StoreError, sqlite3.Error, OSError, ValueError, TypeError, WriterClosedError):
            raise RiskStoreError("DB_RISK_STATE_UNREADABLE") from None

    def load(self, book: RiskBook) -> JsonObject | None:
        if type(book) is not RiskBook:
            raise RiskStoreError("DB_RISK_BOOK_REFUSED")
        keys = self.owner.call(
            lambda writer: writer.query(
                "SELECT scope_key FROM risk_state WHERE book=? ORDER BY scope_key", (book.value,)
            )
        )
        aggregate = scope_key(RiskScope.aggregate())
        if any(row[0] == aggregate for row in keys):
            return self.load_scope(book, RiskScope.aggregate())
        if not keys:
            return None
        if len(keys) != 1:
            raise RiskStoreError("DB_RISK_EXPLICIT_SCOPE_REQUIRED")
        text = str(keys[0][0])

        return self.load_scope(book, RiskScope.of_venue(VenueId(text.split(":", 1)[1])))

    def save(self, book: RiskBook, state: JsonObject) -> None:
        if type(book) is not RiskBook:
            raise RiskStoreError("DB_RISK_BOOK_REFUSED")
        data = plain_object(state)

        def write(writer: WriterConnection) -> None:
            with writer.transaction():
                # Only rows after this writer's verified head (finding E4-3 hot path); the
                # writer verified the whole chain at open and a changed head re-verifies it.
                Audit(writer, self.owner.clock).verify_new()
                # R8 owns state construction. SQL only materializes its latest
                # actual sealed/audited state of this exact book/scope verbatim. The index
                # reads, seals and chains only the risk records after its own verified one.
                latest = _state_index(writer).latest
                record = latest.get((book, canonical_json(data.get("scope"))))
                if record is None or canonical_json(record.state) != canonical_json(data):
                    raise RiskStoreError("DB_RISK_AUDITED_STATE_REQUIRED")
                parsed = RiskState.model_validate(data)
                if parsed.book is not book or canonical_json(parsed) != canonical_json(data):
                    raise RiskStoreError("DB_RISK_VERBATIM_STATE_REQUIRED")
                old = load_row(
                    writer, RiskStateRow, (book.value, scope_key(parsed.scope)), self.owner.clock
                )
                if (
                    old is not None
                    and old.state_json == canonical_json(data)
                    and old.record_hash == record.record_hash
                ):
                    return
                row = state_row(parsed, record, 1 if old is None else old.revision + 1)
                # A separate SQL effect row preserves the ORIGINAL R8 record and
                # its risk-chain head. Do not append another R8 state or restore status.
                sequence = (
                    Audit(writer, self.owner.clock)
                    .append_pending(
                        "RISK_STATE_MATERIALIZED",
                        {
                            "table": "risk_state",
                            "effect_hash": effect_hash(row),
                            "after": plain_object(row),
                            "source_record_hash": record.record_hash,
                        },
                        AuditContext("SYSTEM", "risk.repository.materialize", book),
                        input_ref=record.record_hash,
                    )
                    .sequence
                )
                if old is None:
                    insert_pending(writer, row, sequence)
                else:
                    values = sql_values(row)
                    values.pop("book")
                    values.pop("scope_key")
                    values["audit_seq"] = sequence
                    result = writer.execute(
                        "UPDATE risk_state SET "  # noqa: S608 - identifiers are fixed source constants; values are bound
                        + ",".join('"' + name + '"=?' for name in values)
                        + " WHERE book=? AND scope_key=? AND revision=?",
                        (*values.values(), book.value, row.scope_key, old.revision),
                    )
                    if result.rowcount != 1:
                        raise RepositoryConflictError("DB_RISK_STATE_CAS_LOST")

        try:
            self.owner.call(write)
        except (StoreError, sqlite3.Error, OSError, ValueError, TypeError, WriterClosedError):
            raise RiskStoreError("DB_RISK_SAVE_FAILED") from None

    def scenario_set(self, scenario_set_hash: str) -> ScenarioSetRecord | None:
        try:
            row = self.owner.call(
                lambda writer: load_row(
                    writer, ScenarioSetRow, (scenario_set_hash,), self.owner.clock
                )
            )
            return None if row is None else ScenarioSetRecord.from_json(row.record_json)
        except (StoreError, sqlite3.Error, OSError, ValueError, TypeError, WriterClosedError):
            raise RiskStoreError("DB_SCENARIO_UNREADABLE") from None

    def keep_scenario_set(self, record: ScenarioSetRecord) -> None:
        checked = cast("ScenarioSetRecord", checked_record(record))
        if type(checked) is not ScenarioSetRecord:
            raise RiskStoreError("DB_SCENARIO_KIND_REFUSED")

        def write(writer: WriterConnection) -> None:
            with writer.transaction():
                row = _scenario_row(checked)
                prior = load_row(
                    writer, ScenarioSetRow, (checked.scenario_set_hash,), self.owner.clock
                )
                if prior is not None:
                    if prior.scenarios_json != row.scenarios_json:
                        raise RepositoryConflictError("DB_SCENARIO_CONTENT_CONFLICT")
                    return
                context = AuditContext("SYSTEM", "risk.scenario")
                payload = {
                    "table": "scenario_set",
                    "effect_hash": effect_hash(row),
                    "after": plain_object(row),
                }
                head = Audit(writer, self.owner.clock).append_pending(
                    "SCENARIO_SET_KEEP", payload, context
                )
                insert_pending(writer, row, head.sequence)

        try:
            self.owner.call(write)
        except (StoreError, sqlite3.Error, OSError, ValueError, TypeError, WriterClosedError):
            raise RiskStoreError("DB_SCENARIO_SAVE_FAILED") from None
