"""E4 actual FULL DbJournal; JournalSink metadata never grants dispatch authority.

reserve/mark_sent each commit one write-ahead transaction through the one owner.
The generic JournalSink has no risk approval payload: IntentRepository.tx1 adds
its existing intent/reservation CAS in the SAME transaction before an executor
may use its receipt. No exchange call, signing, token or paper LIVE row is made.
"""

from __future__ import annotations

import sqlite3
from decimal import Decimal
from types import MethodType
from typing import TYPE_CHECKING, cast

from trader.store.audit_db import AuditContext, now
from trader.store.audit_db import AuditLog as Audit
from trader.store.errors import StoreError
from trader.store.migrate import MigrationError, require_full
from trader.store.repos.base import (
    effect_hash,
    insert_pending,
    load_row,
    native,
    outbox_pending,
    sql_values,
)
from trader.store.repos.models import DispatchRow, OrderEventRow, OrderRow
from trader.store.repos.order_machine import (
    OrderMachineRepository,
    peek_machine,
    registered_machine,
)
from trader.store.repos.system_orders import (
    _SYSTEM_OBSERVATION_IDENTITY,
    _SYSTEM_OBSERVATION_RETURN,
    _SYSTEM_ORDER_METADATA_CHECK,
    _SYSTEM_ORIGIN_FINISH,
    _SYSTEM_ORIGIN_OBSERVE_RETURN,
    _SYSTEM_ORIGIN_REJECT,
    _SYSTEM_ORIGIN_RETAIN,
    _SYSTEM_ORIGIN_RETAIN_O2,
    _SYSTEM_ORIGIN_RETIRE_OBSERVED,
    _SYSTEM_ORIGIN_START,
    _SYSTEM_RECOVERY_RECORD,
    SystemOrderSnapshots,
    _OriginStage,
    _RecoveredSystemRecord,
    _SystemObservationKind,
    _SystemObservationRead,
    _SystemPhysicalOrigin,
    _SystemRecoveryRead,
)
from trader.store.writer_thread import WriterClosedError, WriterThread
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import (
    DispatchRecord,
    JournalConflictError,
    JournalEvidence,
    JournalSource,
    SinkFailureError,
    note_payload,
)
from trader_domain.exec_machine import EvidenceSource, LocalEvidence, TimerEvidence
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import canonical_json, content_hash, plain_object

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import WriterConnection


def key_text(key: DispatchKey) -> str:
    if (
        type(key) is not DispatchKey
        or type(key.intent_id) is not str
        or type(key.purpose) is not DispatchPurpose
    ):
        raise JournalConflictError("DB_INVALID_KEY")
    checked = DispatchKey(key.intent_id, key.purpose, key.attempt, key.slice)
    return canonical_json(
        {
            "intent_id": checked.intent_id,
            "purpose": checked.purpose.value,
            "attempt": checked.attempt,
            "slice": checked.slice,
        }
    )


def _record(row: DispatchRow) -> DispatchRecord:
    record = DispatchRecord.from_body(loads_strict(row.record_json.encode("ascii")))
    if key_text(record.key) != row.dk or record.client_id != row.client_id:
        raise JournalConflictError("DB_DISPATCH_BINDING_CHANGED")
    return record


class DbJournal:
    name: JournalSource = "DB"

    def __init__(self, owner: WriterThread, *, timeout_ms: int) -> None:
        if owner.schema.database_name != "core.db":
            raise ValueError("DbJournal owns the core dispatch metadata ledger")
        if type(timeout_ms) is not int or timeout_ms <= 0:
            raise ValueError("DbJournal requires an explicit positive caller wait budget")
        self.owner, self.clock, self.timeout_ms = owner, owner.clock, timeout_ms
        self._machine: OrderMachineRepository | None = peek_machine(owner)
        self._original_machine: OrderMachineRepository | None = self._machine
        self._system_orders: SystemOrderSnapshots | None = None
        self._original_system_orders: SystemOrderSnapshots | None = None

    def bind_system_orders(self, snapshots: SystemOrderSnapshots) -> None:
        """Bind once to this journal's already registered native reader metadata."""
        if (
            type(snapshots) is not SystemOrderSnapshots
            or snapshots.owner is not self.owner
            or snapshots.clock is not self.clock
            or snapshots.machine is not self._machine_owner()
            or self._system_orders is not self._original_system_orders
            or (self._system_orders is not None and self._system_orders is not snapshots)
        ):
            raise JournalConflictError("DB_SYSTEM_SNAPSHOT_BINDING_REFUSED")
        _SYSTEM_ORDER_METADATA_CHECK(snapshots)
        snapshots.bind_journal(self)
        self._system_orders = self._original_system_orders = snapshots

    def system_orders(self) -> SystemOrderSnapshots | None:
        """Actual captured supplier; absence never means an empty SYSTEM inventory."""
        snapshots = self._system_orders
        if snapshots is not self._original_system_orders or (
            snapshots is not None
            and (
                type(snapshots) is not SystemOrderSnapshots
                or snapshots.owner is not self.owner
                or snapshots.clock is not self.clock
                or snapshots.machine is not self._machine_owner()
            )
        ):
            raise JournalConflictError("DB_SYSTEM_SNAPSHOT_OWNER_CHANGED")
        if snapshots is not None:
            _SYSTEM_ORDER_METADATA_CHECK(snapshots)
        return snapshots

    def bind_order_machine(self, machine: OrderMachineRepository) -> None:
        """Bind one actual PRIMARY snapshot owner for this journal's lifetime."""
        if (
            type(machine) is not OrderMachineRepository
            or machine.owner is not self.owner
            or machine.clock is not self.clock
            or registered_machine(self.owner) is not machine
            or self._machine is not self._original_machine
            or (self._machine is not None and self._machine is not machine)
        ):
            raise JournalConflictError("DB_NATIVE_MACHINE_BINDING_REFUSED")
        self._machine = self._original_machine = machine

    def _machine_owner(self) -> OrderMachineRepository | None:
        machine = self._machine
        if (
            machine is not registered_machine(self.owner)
            or machine is not self._original_machine
            or (
                machine is not None
                and (
                    type(machine) is not OrderMachineRepository
                    or machine.owner is not self.owner
                    or machine.clock is not self.clock
                )
            )
        ):
            raise JournalConflictError("DB_NATIVE_MACHINE_BINDING_CHANGED")
        return machine

    def _io[T](
        self,
        operation: Callable[[WriterConnection], T],
        *,
        origin: _SystemPhysicalOrigin | None = None,
    ) -> T:
        try:
            if origin is not None:
                bound = (
                    object.__getattribute__(self.owner, "call")
                    if WriterThread.__dict__.get("call") is _SYSTEM_ORIGIN_WRITER_CALL
                    else None
                )
                if (
                    type(cast("object", bound)) is not MethodType
                    or getattr(bound, "__func__", None) is not _SYSTEM_ORIGIN_WRITER_CALL
                    or getattr(bound, "__self__", None) is not self.owner
                ):
                    error = JournalConflictError("DB_ORIGINAL_SYSTEM_WRITER_CHANGED")
                    _SYSTEM_ORIGIN_REJECT(origin.snapshots, origin, error)
                    raise error
                try:
                    value: T = _SYSTEM_ORIGIN_WRITER_CALL(
                        self.owner, operation, wait_timeout_ms=self.timeout_ms
                    )
                except WriterClosedError as error:
                    if not origin.started.is_set():
                        _SYSTEM_ORIGIN_REJECT(origin.snapshots, origin, error)
                    raise
                else:
                    if type(origin.issued) is not _RecoveredSystemRecord:
                        _SYSTEM_ORIGIN_OBSERVE_RETURN(origin.snapshots, origin)
                    return value
            return self.owner.call(operation, wait_timeout_ms=self.timeout_ms)
        except sqlite3.IntegrityError as error:
            code = getattr(error, "sqlite_errorcode", None)
            if code in {sqlite3.SQLITE_CONSTRAINT_UNIQUE, sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY}:
                raise JournalConflictError("DB_UNIQUE_CONFLICT") from None
            raise SinkFailureError("DB_CONSTRAINT_FAILED") from None
        except (
            sqlite3.Error,
            StoreError,
            MigrationError,
            WriterClosedError,
            OSError,
            TimeoutError,
        ):
            raise SinkFailureError("DB_WRITE_FAILED") from None

    def _with_system_origin[T](
        self, operation: Callable[[WriterConnection], T], origin: _SystemPhysicalOrigin | None
    ) -> Callable[[WriterConnection], T]:
        if origin is None:
            return operation

        def owned(writer: WriterConnection) -> T:
            try:
                _SYSTEM_ORIGIN_START(origin.snapshots, writer, origin)
                value = operation(writer)
            except BaseException as error:
                try:
                    _SYSTEM_ORIGIN_FINISH(origin.snapshots, writer, origin, error)
                except BaseException as finalization:  # noqa: BLE001 -- Preserve the same primary exception and retain the actual accounting debt.
                    origin.finalization_error = finalization
                raise
            _SYSTEM_ORIGIN_FINISH(origin.snapshots, writer, origin, None)
            return value

        return owned

    def _row(self, record: DispatchRecord) -> DispatchRow:
        timestamp = now(self.clock)
        return DispatchRow(
            dk=key_text(record.key),
            client_id=record.client_id,
            intent_id=record.key.intent_id,
            purpose=record.key.purpose.value,
            attempt=record.key.attempt,
            slice=record.key.slice,
            book=record.scope.book,
            venue_id=record.scope.venue_id,
            venue=record.scope.segment,
            symbol=record.instrument.symbol,
            family=record.family,
            kind=None if record.kind is None else record.kind.value,
            side=None if record.side is None else record.side.value,
            qty=record.quantity,
            reduce_only=record.reduce_only,
            origin=record.origin.value,
            trade_id=record.trade_id,
            safety_exit=record.safety_exit,
            canonical_request=record.canonical_request.decode("ascii"),
            request_hash=record.request_hash,
            sign_ts_ms=record.sign_ts_ms,
            sign_ts=record.sign_ts_ms,
            recv_window_ms=record.recv_window_ms,
            horizon_local_ns=record.horizon_local_ns,
            state="CREATED",
            outcome_class=None,
            exchange_id=None,
            journal_source=record.journal_source,
            gate_request_sha256=record.gate_request_sha256,
            tx2_boot_id=record.tx2_boot_id,
            record_json=canonical_json(record.body()),
            reserved_utc_ns=timestamp,
            sent_utc_ns=None,
            revision=1,
            ts_utc_ns=timestamp,
        )

    def reserve_pending(
        self,
        writer: WriterConnection,
        record: DispatchRecord,
        *,
        initial_order: OrderRow | None = None,
        native_origin: _SystemPhysicalOrigin | None = None,
    ) -> None:
        """Part of the caller's tx1; no independent commit or authority token."""
        checked = DispatchRecord.from_body(record.body())
        key = key_text(checked.key)
        old = load_row(writer, DispatchRow, (key,), self.clock)
        if old is not None:
            if _record(old) != checked:
                raise JournalConflictError("DB_KEY_CONTENT_CONFLICT")
            return
        if checked.client_id is not None and writer.query(
            "SELECT dk FROM dispatch WHERE client_id=?", (checked.client_id,)
        ):
            raise JournalConflictError("DB_CLIENT_CONTENT_CONFLICT")
        row = self._row(checked)
        context = AuditContext(checked.origin.value, "execution.db_journal", checked.scope.book)
        payload = {
            "table": "dispatch",
            "key": key,
            "phase": "TX1_RESERVED",
            "exchange_outcome": None,
            "after": plain_object(row),
            "effect_hash": effect_hash(row),
        }
        audit = Audit(writer, self.clock).append_pending(
            "DISPATCH_RESERVE", payload, context, input_ref=checked.request_hash
        )
        insert_pending(writer, row, audit.sequence)
        outbox_pending(writer, self.clock, context, "ORDER_SUBMITTED", payload, audit.sequence)
        if (
            checked.client_id is not None
            and checked.kind is not None
            and checked.scope.book is RiskBook.LIVE
        ):
            order = self.initial_order(checked) if initial_order is None else native(initial_order)
            if (
                order.client_id,
                order.intent_id,
                order.book,
                order.venue_id,
                order.venue,
                order.symbol,
            ) != (
                checked.client_id,
                checked.key.intent_id,
                checked.scope.book,
                checked.scope.venue_id,
                checked.scope.segment,
                checked.instrument.symbol,
            ):
                raise JournalConflictError("DB_ORDER_BINDING_CONFLICT")
            order_payload = {
                "table": "order",
                "effect_hash": effect_hash(order),
                "after": plain_object(order),
            }
            order_audit = Audit(writer, self.clock).append_pending(
                "ORDER_CREATED", order_payload, context
            )
            insert_pending(writer, order, order_audit.sequence)
        snapshots = self._original_system_orders
        if snapshots is not None and native_origin is not None:
            snapshots.create_pending(writer, checked, native_origin)

    def initial_order(self, record: DispatchRecord) -> OrderRow:
        if (
            record.client_id is None
            or record.kind is None
            or record.scope.book is not RiskBook.LIVE
        ):
            raise JournalConflictError("DB_NO_LIVE_ORDER_CONTEXT")
        request = loads_strict(record.canonical_request)
        params = request.get("params", {}) if type(request) is dict else {}
        close = params.get("closePosition") if type(params) is dict else None
        close_position = (
            close
            if type(close) is bool
            else ({"true": True, "false": False}.get(close) if type(close) is str else None)
        )
        return OrderRow(
            client_id=str(record.client_id),
            intent_id=record.key.intent_id,
            kind=record.kind.value,
            side=None if record.side is None else record.side.value,
            qty=record.quantity,
            reduce_only=record.reduce_only,
            close_position=close_position,
            state="CREATED",
            pending_op="NONE",
            cum_qty=Decimal(0),
            origin=record.origin.value,
            purpose=record.key.purpose.value,
            attempt=record.key.attempt,
            book=record.scope.book,
            venue_id=record.scope.venue_id,
            venue=record.scope.segment,
            symbol=record.instrument.symbol,
            family=record.family,
            journal_source=record.journal_source,
            revision=1,
            ts_utc_ns=now(self.clock),
        )

    def reserve(self, record: DispatchRecord) -> None:
        snapshots = self._original_system_orders
        origin = (
            None
            if snapshots is None
            else _SYSTEM_ORIGIN_RETAIN(snapshots, record, _OriginStage.TX1)
        )
        checked = DispatchRecord.from_body(record.body())

        def apply(writer: WriterConnection) -> None:
            require_full(writer)
            with writer.transaction():
                self.reserve_pending(writer, checked, native_origin=origin)

        self._io(self._with_system_origin(apply, origin), origin=origin)
        if origin is not None:
            _SYSTEM_ORIGIN_RETIRE_OBSERVED(origin.snapshots, origin)

    def _replace_pending(
        self,
        writer: WriterConnection,
        row: DispatchRow,
        previous: DispatchRow,
        action: str,
        *,
        announce: bool = True,
    ) -> None:
        context = AuditContext(row.origin, "execution.db_journal", row.book)
        payload = {
            "table": "dispatch",
            "key": row.dk,
            "after": plain_object(row),
            "effect_hash": effect_hash(row),
            "exchange_outcome": None,
        }
        audit = Audit(writer, self.clock).append_pending(action, payload, context)
        values = sql_values(row)
        values.pop("dk")
        values["audit_seq"] = audit.sequence
        result = writer.execute(
            "UPDATE dispatch SET "  # noqa: S608 - identifiers are fixed source constants; values are bound
            + ",".join('"' + name + '"=?' for name in values)
            + " WHERE dk=? AND revision=?",
            (*values.values(), row.dk, previous.revision),
        )
        if result.rowcount != 1:
            raise JournalConflictError("DB_DISPATCH_CAS_LOST")
        if announce:
            outbox_pending(writer, self.clock, context, "ORDER_SUBMITTED", payload, audit.sequence)

    def mark_sent_pending(
        self,
        writer: WriterConnection,
        key: DispatchKey,
        *,
        native_origin: _SystemPhysicalOrigin | None = None,
    ) -> None:
        """Apply only the existing tx2 metadata stage in the caller's FULL transaction.

        Recovery reuses this after auditing an original EJ DISPATCH. No send,
        signing, ACK or exchange state is manufactured by either caller.
        """
        text = key_text(key)
        old = load_row(writer, DispatchRow, (text,), self.clock)
        if old is None:
            raise JournalConflictError("DB_UNRESERVED_KEY")
        machine = (
            self._machine_owner()
            if key.purpose is DispatchPurpose.PRIMARY and old.book is RiskBook.LIVE
            else None
        )
        if (
            machine is not None and machine._claiming is not self  # noqa: SLF001 -- Only the closed audited transition owns this cell.
        ):
            raise JournalConflictError("DB_NATIVE_MACHINE_CLAIM_REQUIRED")
        if old.state == "SENT":
            return
        if old.state != "CREATED":
            raise JournalConflictError("DB_NOT_SENDABLE")
        row = DispatchRow.model_validate(
            {
                **vars(old),
                "state": "SENT",
                "sent_utc_ns": now(self.clock),
                "revision": old.revision + 1,
                "ts_utc_ns": now(self.clock),
            },
            strict=True,
        )
        self._replace_pending(writer, row, old, "TX2_HANDED_TO_GATE")
        if old.client_id is not None and old.book is RiskBook.LIVE:
            order = load_row(writer, OrderRow, (old.client_id,), self.clock)
            if order is not None:
                updated = OrderRow.model_validate(
                    {
                        **vars(order),
                        "state": "SENT",
                        "revision": order.revision + 1,
                        "ts_utc_ns": now(self.clock),
                    },
                    strict=True,
                )
                context = AuditContext(old.origin, "execution.db_journal", old.book)
                payload = {
                    "table": "order",
                    "effect_hash": effect_hash(updated),
                    "after": plain_object(updated),
                }
                head = Audit(writer, self.clock).append_pending(
                    "ORDER_SENT_TO_GATE", payload, context
                )
                values = sql_values(updated)
                values.pop("client_id")
                values["audit_seq"] = head.sequence
                result = writer.execute(
                    'UPDATE "order" SET '  # noqa: S608 - identifiers are fixed source constants; values are bound
                    + ",".join('"' + name + '"=?' for name in values)
                    + " WHERE client_id=? AND revision=?",
                    (*values.values(), old.client_id, order.revision),
                )
                if result.rowcount != 1:
                    raise JournalConflictError("DB_ORDER_CAS_LOST")
        snapshots = self._original_system_orders
        if snapshots is not None and native_origin is not None:
            snapshots.claim_pending(writer, _record(old), native_origin)

    def close_pending(
        self,
        writer: WriterConnection,
        key: DispatchKey,
        *,
        state: str,
        outcome_class: str | None,
        exchange_id: str | None,
        native_origin: _SystemPhysicalOrigin | None = None,
    ) -> None:
        """Close the dispatch row inside the caller's OMS outcome transaction.

        NOT_SENT closes a CREATED row that never reached tx2 (O2). OUTCOME closes a SENT row
        whose order reached a terminal state. A row already in that closed state is kept as
        first written; every other state is refused. No send or exchange fact is created.
        """
        allowed = {"NOT_SENT": "CREATED", "OUTCOME": "SENT"}
        if state not in allowed:
            raise JournalConflictError("DB_DISPATCH_CLOSE_STATE_REFUSED")
        text = key_text(key)
        old = load_row(writer, DispatchRow, (text,), self.clock)
        if old is None:
            raise JournalConflictError("DB_UNRESERVED_KEY")
        if old.state == state:
            return
        if old.state != allowed[state]:
            raise JournalConflictError("DB_DISPATCH_CLOSE_FROM_STATE_REFUSED")
        row = DispatchRow.model_validate(
            {
                **vars(old),
                "state": state,
                "outcome_class": outcome_class,
                "exchange_id": exchange_id,
                "revision": old.revision + 1,
                "ts_utc_ns": now(self.clock),
            },
            strict=True,
        )
        action = "DISPATCH_NOT_SENT" if state == "NOT_SENT" else "DISPATCH_OUTCOME"
        self._replace_pending(writer, row, old, action, announce=False)
        snapshots = self._original_system_orders
        if snapshots is not None and native_origin is not None and state == "NOT_SENT":
            snapshots.never_sent_pending(writer, _record(old), native_origin)

    def never_sent(
        self,
        key: DispatchKey,
        *,
        _recovery_origin: _SystemPhysicalOrigin | None = None,
        _observation: _SystemObservationRead | None = None,
    ) -> None:
        """O2 of a system row (P5 E12 SystemLedger): settle a CREATED dispatch row NOT_SENT.

        Only a row that never committed TX2 (no byte of it can have left) may be settled; a
        SENT row is refused (DB_DISPATCH_CLOSE_FROM_STATE_REFUSED) and an already NOT_SENT row
        is kept as first written. A LIVE placement's order row is not touched here: the OMS
        outcome path settles orders. No send authority or exchange fact is created.
        """
        key_text(key)
        checked = DispatchKey(key.intent_id, key.purpose, key.attempt, key.slice)
        snapshots = self._original_system_orders
        if _observation is not None:
            if (
                type(_observation) is not _SystemObservationRead
                or _observation.snapshots is not snapshots
            ):
                raise JournalConflictError("DB_ORIGINAL_SYSTEM_OBSERVATION_REQUIRED")
            observed = _SYSTEM_OBSERVATION_IDENTITY(_observation.snapshots, _observation)
            if (
                observed.kind is not _SystemObservationKind.NEVER_SENT
                or observed.key != checked
                or observed.writer is not self.owner
                or observed.clock is not self.clock
            ):
                raise JournalConflictError("DB_ORIGINAL_SYSTEM_OBSERVATION_REQUIRED")
        origin = (
            _recovery_origin
            if _recovery_origin is not None
            else None
            if snapshots is None
            else _SYSTEM_ORIGIN_RETAIN_O2(snapshots, checked)
        )
        if _recovery_origin is not None and (
            snapshots is not _recovery_origin.snapshots
            or _recovery_origin.record.key != checked
            or type(_recovery_origin.issued) is not _RecoveredSystemRecord
        ):
            raise JournalConflictError("DB_ORIGINAL_RECOVERY_O2_REQUIRED")

        def apply(writer: WriterConnection) -> None:
            require_full(writer)
            with writer.transaction():
                self.close_pending(
                    writer,
                    checked,
                    state="NOT_SENT",
                    outcome_class="NOT_SENT",
                    exchange_id=None,
                    native_origin=origin,
                )
            if _observation is not None:
                if _observation.snapshots is not snapshots:
                    raise JournalConflictError("DB_ORIGINAL_SYSTEM_OBSERVATION_REQUIRED")
                _SYSTEM_OBSERVATION_RETURN(
                    _observation.snapshots, writer, _observation, _SystemObservationKind.NEVER_SENT
                )

        self._io(self._with_system_origin(apply, origin), origin=origin)
        if origin is not None and type(origin.issued) is not _RecoveredSystemRecord:
            _SYSTEM_ORIGIN_RETIRE_OBSERVED(origin.snapshots, origin)

    def mark_sent(self, key: DispatchKey) -> None:
        # Validate before submitting even when the writer queue is delayed.
        key_text(key)
        checked = DispatchKey(key.intent_id, key.purpose, key.attempt, key.slice)

        def apply(writer: WriterConnection) -> None:
            with writer.transaction():
                self.mark_sent_pending(writer, checked)

        self._io(apply)

    def claim_sent(self, record: DispatchRecord) -> bool:
        """Exclusive native TX2: only the actual committed CREATED row may hand off.

        mark_sent remains the existing idempotent replay operation. This separate
        CAS is the live dispatcher primitive: multiple owner facades/concurrent
        callers share the same FULL transaction and at most one returns True.
        """
        snapshots = self._original_system_orders
        origin = (
            None
            if snapshots is None
            else _SYSTEM_ORIGIN_RETAIN(snapshots, record, _OriginStage.TX2)
        )
        result = self._io(
            self._with_system_origin(self._claim_operation(record, native_origin=origin), origin),
            origin=origin,
        )
        if origin is not None:
            _SYSTEM_ORIGIN_RETIRE_OBSERVED(origin.snapshots, origin)
        return result

    def _claim_sent_owned(self, token: object, record: DispatchRecord) -> bool:
        """Wait for the whole native claim only under the actual retained owner."""
        machine = self._machine_owner()
        if (
            machine is None
            or token is not machine._reader_token  # noqa: SLF001 -- SAME native owner capability; no caller flag.
            or token is None
            or type(record) is not DispatchRecord
            or record.key.purpose is not DispatchPurpose.PRIMARY
            or record.scope.book is not RiskBook.LIVE
        ):
            raise JournalConflictError("DB_ACTUAL_RETAINED_CLAIM_REQUIRED")
        return self.owner.call(self._claim_operation(record))

    def _claim_operation(
        self, record: DispatchRecord, *, native_origin: _SystemPhysicalOrigin | None = None
    ) -> Callable[[WriterConnection], bool]:
        checked = DispatchRecord.from_body(record.body())
        text = key_text(checked.key)

        def claim(writer: WriterConnection) -> bool:
            require_full(writer)
            machine = (
                self._machine_owner()
                if checked.key.purpose is DispatchPurpose.PRIMARY
                and checked.scope.book is RiskBook.LIVE
                else None
            )
            if machine is not None:
                machine.before_primary_pending(writer, checked.key)
            with writer.transaction():
                if machine is not None:
                    return machine.claim_pending(writer, self, checked)
                old = load_row(writer, DispatchRow, (text,), self.clock)
                if old is None:
                    raise JournalConflictError("DB_UNRESERVED_KEY")
                expected = self._row(checked)
                mutable = {
                    "state",
                    "outcome_class",
                    "exchange_id",
                    "reserved_utc_ns",
                    "sent_utc_ns",
                    "revision",
                    "ts_utc_ns",
                }
                if _record(old) != checked or any(
                    getattr(old, name) != value
                    for name, value in vars(expected).items()
                    if name not in mutable
                ):
                    raise JournalConflictError("DB_DISPATCH_ORIGINAL_CHANGED")
                if old.state != "CREATED":
                    return False
                self.mark_sent_pending(writer, checked.key, native_origin=native_origin)
                return True

        return claim

    def handed(self, key: DispatchKey) -> bool:
        """Whether the committed dispatch row already left CREATED (handed or settled)."""
        text = key_text(key)

        def read(writer: WriterConnection) -> bool:
            row = load_row(writer, DispatchRow, (text,), self.clock)
            return row is not None and row.state != "CREATED"

        return self._io(read)

    def dispatch_state(
        self, key: DispatchKey, *, _observation: _SystemObservationRead | None = None
    ) -> str | None:
        """The committed dispatch row state of one key, or None when TX1 never committed it.

        DATA for an idempotent caller only: an existing row of any state is never a reason
        to build, store or hand a second request for the same key.
        """
        text = key_text(key)
        if _observation is not None:
            if (
                type(_observation) is not _SystemObservationRead
                or _observation.snapshots is not self._original_system_orders
            ):
                raise JournalConflictError("DB_ORIGINAL_SYSTEM_OBSERVATION_REQUIRED")
            observed = _SYSTEM_OBSERVATION_IDENTITY(_observation.snapshots, _observation)
            if (
                observed.kind is not _SystemObservationKind.STATE
                or observed.key != key
                or observed.writer is not self.owner
                or observed.clock is not self.clock
            ):
                raise JournalConflictError("DB_ORIGINAL_SYSTEM_OBSERVATION_REQUIRED")

        def read(writer: WriterConnection) -> str | None:
            row = load_row(writer, DispatchRow, (text,), self.clock)
            if _observation is not None:
                if _observation.snapshots is not self._original_system_orders:
                    raise JournalConflictError("DB_ORIGINAL_SYSTEM_OBSERVATION_REQUIRED")
                _SYSTEM_OBSERVATION_RETURN(
                    _observation.snapshots, writer, _observation, _SystemObservationKind.STATE
                )
            return None if row is None else row.state

        return self._io(read)

    def record(
        self, key: DispatchKey, *, _recovery_read: _SystemRecoveryRead | None = None
    ) -> DispatchRecord | None:
        """The committed original DispatchRecord of one key, or None when TX1 never stored it.

        DATA for the ExecEngine's restart scan only; never a right to build or send again.
        """
        text = key_text(key)

        def read(writer: WriterConnection) -> DispatchRecord | None:
            row = load_row(writer, DispatchRow, (text,), self.clock)
            record = None if row is None else _record(row)
            if _recovery_read is not None:
                if _recovery_read.snapshots is not self._original_system_orders:
                    raise JournalConflictError("DB_ORIGINAL_RECOVERY_READ_REQUIRED")
                _SYSTEM_RECOVERY_RECORD(_recovery_read.snapshots, writer, _recovery_read, record)
            return record

        return self._io(read)

    def note_pending(
        self, writer: WriterConnection, key: DispatchKey, evidence: JournalEvidence
    ) -> bool:
        """Insert evidence in the caller's transaction; return whether it was already present."""
        text = key_text(key)
        encoded = note_payload(key, evidence)
        old = load_row(writer, DispatchRow, (text,), self.clock)
        if old is None:
            raise JournalConflictError("DB_UNRESERVED_KEY")
        event_hash = content_hash({"dk": text, "evidence": loads_strict(encoded)})
        if writer.query("SELECT event_id FROM order_event WHERE event_id=?", (event_hash,)):
            return True
        source = getattr(evidence, "source", None)
        label = source.value if type(source) is EvidenceSource else None
        if type(evidence) is LocalEvidence:
            label = EvidenceSource.LOCAL.value
        elif type(evidence) is TimerEvidence:
            label = EvidenceSource.TIMER.value
        row = OrderEventRow(
            event_id=event_hash,
            dispatch_key=text,
            client_id=old.client_id,
            book=old.book,
            venue_id=old.venue_id,
            venue=old.venue,
            symbol=old.symbol,
            source=label,
            event_kind=type(evidence).__name__,
            exchange_T=None,
            evidence_json=encoded.decode("ascii"),
            evidence_hash=content_hash(loads_strict(encoded)),
            ts_utc_ns=now(self.clock),
        )
        context = AuditContext(old.origin, "execution.db_journal", old.book)
        payload = {
            "table": "order_event",
            "effect_hash": effect_hash(row),
            "after": plain_object(row),
        }
        head = Audit(writer, self.clock).append_pending("DISPATCH_EVIDENCE", payload, context)
        insert_pending(writer, row, head.sequence)
        return False

    def note(self, key: DispatchKey, evidence: JournalEvidence) -> None:
        key_text(key)
        note_payload(key, evidence)

        def apply(writer: WriterConnection) -> None:
            with writer.transaction():
                self.note_pending(writer, key, evidence)

        self._io(apply)

    def load_keys(
        self, *, _observation: _SystemObservationRead | None = None
    ) -> tuple[DispatchKey, ...]:
        if _observation is not None:
            if (
                type(_observation) is not _SystemObservationRead
                or _observation.snapshots is not self._original_system_orders
            ):
                raise JournalConflictError("DB_ORIGINAL_SYSTEM_OBSERVATION_REQUIRED")
            observed = _SYSTEM_OBSERVATION_IDENTITY(_observation.snapshots, _observation)
            if (
                observed.kind is not _SystemObservationKind.KEYS
                or observed.key is not None
                or observed.writer is not self.owner
                or observed.clock is not self.clock
            ):
                raise JournalConflictError("DB_ORIGINAL_SYSTEM_OBSERVATION_REQUIRED")

        def read(writer: WriterConnection) -> tuple[DispatchKey, ...]:
            rows = writer.query("SELECT dk FROM dispatch ORDER BY dk")
            result = []
            for key in rows:
                row = load_row(writer, DispatchRow, (key[0],), self.clock)
                if row is None:
                    raise JournalConflictError("DB_DISPATCH_DISAPPEARED")
                result.append(_record(row).key)
            if _observation is not None:
                if _observation.snapshots is not self._original_system_orders:
                    raise JournalConflictError("DB_ORIGINAL_SYSTEM_OBSERVATION_REQUIRED")
                _SYSTEM_OBSERVATION_RETURN(
                    _observation.snapshots, writer, _observation, _SystemObservationKind.KEYS
                )
            return tuple(result)

        return self._io(read)


_SYSTEM_ORDER_JOURNAL_ORIGINAL_METHODS = (
    ("bind_system_orders", DbJournal.bind_system_orders),
    ("system_orders", DbJournal.system_orders),
    ("reserve_pending", DbJournal.reserve_pending),
    ("mark_sent_pending", DbJournal.mark_sent_pending),
    ("close_pending", DbJournal.close_pending),
    ("reserve", DbJournal.reserve),
    ("claim_sent", DbJournal.claim_sent),
    ("never_sent", DbJournal.never_sent),
    ("_claim_operation", DbJournal._claim_operation),  # noqa: SLF001 -- Defining originals.
    ("_io", DbJournal._io),  # noqa: SLF001
    ("_with_system_origin", DbJournal._with_system_origin),  # noqa: SLF001
)
_SYSTEM_ORDER_GETTER = DbJournal.system_orders
_SYSTEM_ORIGIN_WRITER_CALL = WriterThread.call


def check_system_journal_originals(journal: object) -> None:
    """No getter/callback invocation while authenticating the fixed producer."""
    if type(journal) is not DbJournal:
        raise JournalConflictError("DB_ACTUAL_SYSTEM_JOURNAL_REQUIRED")
    for name, original in _SYSTEM_ORDER_JOURNAL_ORIGINAL_METHODS:
        if DbJournal.__dict__.get(name) is not original:
            raise JournalConflictError("DB_ORIGINAL_SYSTEM_SNAPSHOT_OPERATION_CHANGED")
        bound = object.__getattribute__(journal, name)
        if (
            type(bound) is not MethodType
            or bound.__self__ is not journal
            or bound.__func__ is not original
        ):
            raise JournalConflictError("DB_ORIGINAL_SYSTEM_SNAPSHOT_OPERATION_CHANGED")


def system_orders_for(journal: DbJournal) -> SystemOrderSnapshots | None:
    """Check defining originals before invoking any native snapshot supplier."""
    check_system_journal_originals(journal)
    return _SYSTEM_ORDER_GETTER(journal)
