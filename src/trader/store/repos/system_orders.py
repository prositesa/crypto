"""Original SYSTEM order snapshots in the existing audited FULL transaction.

No PRIMARY machine row, reservation, transaction, clock conversion or retrofit is
created here. Historical journal rows without this original history stay held.
"""

# ruff: noqa: SLF001 -- Same original registered native Writer/reader metadata.
from __future__ import annotations

from dataclasses import replace
from threading import get_ident
from types import MethodType
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader.store.audit_db import AuditContext, AuditLog, now
from trader.store.migrate import require_full
from trader.store.repos.base import load_row, outbox_pending, replace_pending
from trader.store.repos.models import DispatchRow, OrderRow
from trader.store.repos.order_machine import (
    OrderMachineRepository,
    copy_order,
    decode_order,
    order_json,
    registered_machine,
)
from trader_domain.canonical_json import loads_strict
from trader_domain.contract_family import decimal_text
from trader_domain.exchange_models import OrderKind
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord, JournalConflictError
from trader_domain.exec_machine import (
    LocalAction,
    LocalEvidence,
    OrderEffect,
    OrderEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.guard_wire import GateEffect, GateOrigin, WriteRequest, decode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import canonical_json

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection

_ACTION = "SYSTEM_ORDER_SNAPSHOT"
_FORMAT = "trader.native-system-order.v1"
_EVIDENCE: TypeAdapter[LocalEvidence | OrderEvidence] = TypeAdapter(LocalEvidence | OrderEvidence)
_EFFECTS: TypeAdapter[tuple[OrderEffect, ...]] = TypeAdapter(tuple[OrderEffect, ...])


class SystemOrderSnapshots:
    """One journal's original registered native machine metadata, not its FSM."""

    def __init__(self, machine: OrderMachineRepository) -> None:
        if (
            type(machine) is not OrderMachineRepository
            or registered_machine(machine.owner) is not machine
            or machine._reader_token is None
            or machine._reader is None
        ):
            raise JournalConflictError("SYSTEM_ORDER_NATIVE_READER_REQUIRED")
        self.owner, self.clock, self.machine = machine.owner, machine.clock, machine
        self._reader, self._token = machine._reader, machine._reader_token
        self.boot_id, self.settle_window_ns = machine.boot_id, machine._settle_window_ns

    def check_metadata(self) -> None:
        if (
            type(self) is not SystemOrderSnapshots
            or registered_machine(self.owner) is not self.machine
            or self.machine.owner is not self.owner
            or self.owner.clock is not self.clock
            or self.machine.clock is not self.clock
            or self.machine._reader is not self._reader
            or self.machine._reader_token is not self._token
            or self.machine.boot_id != self.boot_id
            or self.machine._settle_window_ns != self.settle_window_ns
        ):
            raise JournalConflictError("SYSTEM_ORDER_NATIVE_OWNER_CHANGED")
        for name, original in _SYSTEM_ORDER_ORIGINAL_METHODS:
            bound = getattr(self, name)
            if (
                type(bound) is not MethodType
                or bound.__self__ is not self
                or bound.__func__ is not original
            ):
                raise JournalConflictError("SYSTEM_ORDER_ORIGINAL_METHOD_CHANGED")
        for static_name, static_original in _SYSTEM_ORDER_ORIGINAL_STATIC_METHODS:
            if getattr(self, static_name) is not static_original:
                raise JournalConflictError("SYSTEM_ORDER_ORIGINAL_KIND_CHANGED")

    def check(self, writer: WriterConnection) -> None:
        self.check_metadata()
        if get_ident() != self.owner._owner or self.owner._writer is not writer:
            raise JournalConflictError("SYSTEM_ORDER_ACTUAL_WRITER_REQUIRED")
        require_full(writer)

    @staticmethod
    def eligible(record: DispatchRecord) -> bool:
        # Quantity-less closePosition cannot donate a quantity to the E2 model.
        # Its legal original dispatch remains unchanged; QUERY stays held.
        return (
            record.scope.book is RiskBook.LIVE
            and record.origin.value == "SYSTEM"
            and record.key.purpose is not DispatchPurpose.PRIMARY
            and record.kind is OrderKind.ORDER
            and record.reduce_only
            and record.client_id is not None
            and record.quantity is not None
            and record.quantity > 0
            and record.side is not None
            and record.trade_id is not None
        )

    def current_pending(  # noqa: C901, PLR0912 -- Replay complete original history before returning any snapshot.
        self, writer: WriterConnection, record: DispatchRecord
    ) -> OrderRecord:
        from trader.store.journal_db import key_text  # noqa: PLC0415 -- Original fixed journal codec, no replacement caller key.

        self.check(writer)
        if not self.eligible(record) or record.tx2_boot_id != self.boot_id:
            raise JournalConflictError("SYSTEM_ORDER_ORIGINAL_DISPATCH_REQUIRED")
        dispatch = load_row(writer, DispatchRow, (key_text(record.key),), self.clock)
        if dispatch is None or dispatch.record_json != canonical_json(record.body()):
            raise JournalConflictError("SYSTEM_ORDER_PHYSICAL_DISPATCH_CHANGED")
        audit = AuditLog(writer, self.clock)
        audit.verify_new()
        current: OrderRecord | None = None
        for (sequence,) in writer.query(
            "SELECT seq FROM audit_log WHERE action=? AND input_ref=? ORDER BY seq",
            (_ACTION, record.request_hash),
        ):
            if type(sequence) is not int:
                raise JournalConflictError("SYSTEM_ORDER_AUDIT_REFERENCE_CHANGED")
            body = audit.payload(sequence)
            if set(body) != {
                "format",
                "dispatch",
                "before",
                "after",
                "stage",
                "evidence",
                "effects",
            }:
                raise JournalConflictError("SYSTEM_ORDER_SNAPSHOT_FIELDS_CHANGED")
            if body["dispatch"] != canonical_json(record.body()):
                raise JournalConflictError("SYSTEM_ORDER_AUDIT_DISPATCH_CHANGED")
            if body["format"] != _FORMAT or type(body["after"]) is not str:
                raise JournalConflictError("SYSTEM_ORDER_SNAPSHOT_FORMAT_CHANGED")
            expected = None if current is None else order_json(current)
            if body["before"] != expected:
                raise JournalConflictError("SYSTEM_ORDER_HISTORY_LINK_CHANGED")
            after = decode_order(body["after"])
            self._identity(record, after)
            if current is None and (body["stage"] != "CREATED" or after != self._baseline(record)):
                raise JournalConflictError("SYSTEM_ORDER_ORIGINAL_BASELINE_CHANGED")
            if current is not None:
                effects: tuple[OrderEffect, ...] = ()
                stage, encoded = body["stage"], body["evidence"]
                if stage == "CLAIMED" and encoded is None:
                    expected_after = self._claimed(record, current, after.sent_mono_ns)
                elif stage in {"QUERY", "NOT_SENT"} and type(encoded) is str:
                    evidence = _EVIDENCE.validate_json(encoded, strict=True)
                    if (
                        (stage == "QUERY" and type(evidence) is not OrderEvidence)
                        or (
                            stage == "NOT_SENT"
                            and (
                                type(evidence) is not LocalEvidence
                                or evidence.action is not LocalAction.NOT_SENT
                            )
                        )
                        or self._evidence_json(evidence) != encoded
                    ):
                        raise JournalConflictError("SYSTEM_ORDER_HISTORY_EVIDENCE_CHANGED")
                    expected_after, effects = apply_evidence(current, evidence)
                else:
                    raise JournalConflictError("SYSTEM_ORDER_HISTORY_STAGE_CHANGED")
                if after != expected_after:
                    raise JournalConflictError("SYSTEM_ORDER_HISTORY_REDUCER_CHANGED")
                if body["effects"] != loads_strict(_EFFECTS.dump_json(effects, warnings="error")):
                    raise JournalConflictError("SYSTEM_ORDER_HISTORY_EFFECTS_CHANGED")
            elif body["evidence"] is not None:
                raise JournalConflictError("SYSTEM_ORDER_BASELINE_EVIDENCE_CHANGED")
            elif body["effects"] != []:
                raise JournalConflictError("SYSTEM_ORDER_BASELINE_EFFECTS_CHANGED")
            current = after
        if current is None:
            raise JournalConflictError("SYSTEM_ORDER_ORIGINAL_SNAPSHOT_MISSING")
        return copy_order(current)

    def _identity(self, record: DispatchRecord, order: OrderRecord) -> None:
        wire = decode(WriteRequest, record.canonical_request)
        if (
            record.quantity is None
            or order.scope != record.scope
            or order.key != record.instrument
            or order.family != record.family
            or order.client_id != record.client_id
            or order.quantity != record.quantity
            or order.settle_window_ns != self.settle_window_ns
            or record.side is None
            or wire.params.get("side") != record.side.value
            or wire.params.get("quantity") != decimal_text(record.quantity)
            or wire.params.get("reduceOnly") != "true"
            or wire.envelope is None
            or wire.envelope.origin is not GateOrigin.SYSTEM
            or wire.envelope.effect is not GateEffect.RISK_REDUCING
        ):
            raise JournalConflictError("SYSTEM_ORDER_DISPATCH_IDENTITY_CHANGED")

    def _baseline(self, record: DispatchRecord) -> OrderRecord:
        if record.client_id is None or record.quantity is None:
            raise JournalConflictError("SYSTEM_ORDER_QUANTITY_REQUIRED")
        return OrderRecord(
            scope=record.scope,
            key=record.instrument,
            family=record.family,
            client_id=str(record.client_id),
            quantity=record.quantity,
            settle_window_ns=self.settle_window_ns,
            fills_cursor=None,
            pre_dispatch_position=None,
            state=OrderState.CREATED,
        )

    def _append(
        self,
        writer: WriterConnection,
        record: DispatchRecord,
        before: OrderRecord | None,
        after: OrderRecord,
        stage: str,
        evidence: LocalEvidence | OrderEvidence | None = None,
    ) -> None:
        self.check(writer)
        if not writer.transaction_active:
            raise JournalConflictError("SYSTEM_ORDER_EXISTING_FULL_REQUIRED")
        self._identity(record, after)
        effects = () if evidence is None or before is None else apply_evidence(before, evidence)[1]
        payload = {
            "format": _FORMAT,
            "dispatch": canonical_json(record.body()),
            "before": None if before is None else order_json(before),
            "after": order_json(after),
            "stage": stage,
            "evidence": None if evidence is None else self._evidence_json(evidence),
            "effects": loads_strict(_EFFECTS.dump_json(effects, warnings="error")),
        }
        context = AuditContext(record.origin.value, "execution.system_orders", record.scope.book)
        head = AuditLog(writer, self.clock).append_pending(
            _ACTION,
            payload,
            context,
            input_ref=record.request_hash,
        )
        # Effects are retained as original DATA for the genuine SYSTEM/Cover
        # consumer; a RELEASE_RESERVATION effect never borrows an entry ledger.
        outbox_pending(writer, self.clock, context, _ACTION, payload, head.sequence)

    def create_pending(self, writer: WriterConnection, record: DispatchRecord) -> None:
        self.check(writer)
        if self.eligible(record):
            if record.tx2_boot_id != self.boot_id:
                raise JournalConflictError("SYSTEM_ORDER_ORIGINAL_BOOT_CHANGED")
            self._append(writer, record, None, self._baseline(record), "CREATED")

    def claim_pending(self, writer: WriterConnection, record: DispatchRecord) -> None:
        if not self.eligible(record):
            return
        before = self.current_pending(writer, record)
        after = self._claimed(record, before, self.clock.monotonic_ns())
        self._append(writer, record, before, after, "CLAIMED")

    @staticmethod
    def _evidence_json(evidence: LocalEvidence | OrderEvidence) -> str:
        return canonical_json(loads_strict(_EVIDENCE.dump_json(evidence, warnings="error")))

    @staticmethod
    def _claimed(record: DispatchRecord, before: OrderRecord, mono: int | None) -> OrderRecord:
        if (
            before.state is not OrderState.CREATED
            or type(mono) is not int
            or mono < 0
            or mono > record.horizon_local_ns
        ):
            raise JournalConflictError("SYSTEM_ORDER_ORIGINAL_HANDOFF_REFUSED")
        # Like the original native PRIMARY handoff, actual signed exchange time
        # is unavailable here. No signed timestamp or ACK is manufactured.
        return replace(
            before,
            state=OrderState.SENT,
            sent_mono_ns=mono,
            acceptance_horizon_mono_ns=record.horizon_local_ns,
        )

    def never_sent_pending(self, writer: WriterConnection, record: DispatchRecord) -> None:
        if not self.eligible(record):
            return
        before = self.current_pending(writer, record)
        evidence = LocalEvidence(LocalAction.NOT_SENT, self.clock.monotonic_ns())
        after, _effects = apply_evidence(before, evidence)
        if before.state is None or after.state is None or record.side is None:
            raise JournalConflictError("SYSTEM_ORDER_ORIGINAL_O2_STATE_REQUIRED")
        row = load_row(writer, OrderRow, (before.client_id,), self.clock)
        if (
            row is None
            or row.state != before.state.value
            or row.reservation_id is not None
            or row.purpose != record.key.purpose.value
            or row.intent_id != record.key.intent_id
            or row.book is not record.scope.book
            or row.venue_id is not record.scope.venue_id
            or row.venue is not record.scope.segment
            or row.symbol != record.instrument.symbol
            or row.qty != record.quantity
            or row.side != record.side.value
        ):
            raise JournalConflictError("SYSTEM_ORDER_ORIGINAL_O2_ROW_CHANGED")
        updated = OrderRow.model_validate(
            {
                **vars(row),
                "state": after.state.value,
                "revision": row.revision + 1,
                "ts_utc_ns": now(self.clock),
            },
            strict=True,
        )
        replace_pending(
            writer,
            updated,
            row,
            self.clock,
            AuditContext(record.origin.value, "execution.system_orders", record.scope.book),
            "SYSTEM_ORDER_NOT_SENT",
        )
        self._append(writer, record, before, after, "NOT_SENT", evidence)

    def query_pending(
        self,
        writer: WriterConnection,
        record: DispatchRecord,
        before: OrderRecord,
        evidence: OrderEvidence,
    ) -> OrderRecord:
        if self.current_pending(writer, record) != before:
            raise JournalConflictError("SYSTEM_ORDER_QUERY_PREDECESSOR_CHANGED")
        after, _effects = apply_evidence(before, evidence)
        self._append(writer, record, before, after, "QUERY", evidence)
        return after


_SYSTEM_ORDER_METADATA_CHECK = SystemOrderSnapshots.check_metadata
_SYSTEM_ORDER_ORIGINAL_STATIC_METHODS = (
    ("eligible", SystemOrderSnapshots.eligible),
    ("_claimed", SystemOrderSnapshots._claimed),
    ("_evidence_json", SystemOrderSnapshots._evidence_json),
)
_SYSTEM_ORDER_ORIGINAL_METHODS = (
    ("check_metadata", SystemOrderSnapshots.check_metadata),
    ("check", SystemOrderSnapshots.check),
    ("current_pending", SystemOrderSnapshots.current_pending),
    ("create_pending", SystemOrderSnapshots.create_pending),
    ("claim_pending", SystemOrderSnapshots.claim_pending),
    ("never_sent_pending", SystemOrderSnapshots.never_sent_pending),
    ("query_pending", SystemOrderSnapshots.query_pending),
    ("_identity", SystemOrderSnapshots._identity),
    ("_baseline", SystemOrderSnapshots._baseline),
    ("_append", SystemOrderSnapshots._append),
)
