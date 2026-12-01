"""Atomic durable acknowledgement transitions; no sender or effect execution."""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from threading import get_ident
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
from trader.store.repos.models import FillRow, OrderEventRow, OrderRow
from trader.store.repos.order_machine import OrderMachineRepository
from trader.store.repos.primary_recovery import record_recovered_batch, recovered_from_audit
from trader.store.repos.reservations import keep_pending, last_snapshot, ledger_from_data
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import loads_strict
from trader_domain.exchange_models import PositionDirection, Side
from trader_domain.exec_ids import ClientIdRole, DispatchKey, DispatchPurpose, Ownership
from trader_domain.exec_journal import DispatchRecord, note_payload
from trader_domain.exec_machine import (
    TERMINAL,
    EffectKind,
    EvidenceSource,
    LocalEvidence,
    OrderEffect,
    OrderEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.exec_publication import (
    NEVER_SENT_ACTIONS,
    FillDisposition,
    FillPublicationData,
    OrderOutcomeData,
    OrderOutcomeKind,
    OutcomeDisposition,
    PreparedFill,
    PreparedOrderOutcome,
    PreparedReconPublication,
    ReconLifecycleData,
    ReconOrderData,
    ReconPublicationData,
    _issue_prepared_fill,
    _issue_prepared_order_outcome,
    _issue_prepared_recon,
)
from trader_domain.outcomes import OutcomeClass
from trader_domain.recon_model import (
    ClientBinding,
    ReadSet,
    ReconLocalState,
    ReconPolicy,
    ReconVerdicts,
)
from trader_domain.recovered_primary import RecoveredPrimary, recover_account, recover_primary
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import AuditWriteError
from trader_domain.risk_records import content_hash, plain, plain_object
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationItem,
    ReservationLedger,
    confirm_terminal,
    mark_unknown,
)
from trader_domain.risk_reservations import apply_fill as apply_reservation_fill
from trader_domain.user_events import OrderEvent
from trader_domain.venue_models import VenueFill, VenueResult, VenueScope

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import WriterConnection
    from trader_domain.venues import InstrumentKey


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
class OrderOutcomeTransition:
    """Committed native terminal/UNKNOWN state and obligations, never execution truth."""

    order: OrderRecord
    effects: tuple[OrderEffect, ...]
    ledger: ReservationLedger
    reservation_id: str
    duplicate: bool = False

    def __post_init__(self) -> None:
        if type(self.order) is not OrderRecord or type(self.ledger) is not ReservationLedger:
            raise TypeError("native order and reservation ledger required")
        if any(type(effect) is not OrderEffect for effect in self.effects):
            raise TypeError("native order effects required")
        if type(self.duplicate) is not bool:
            raise TypeError("native duplicate marker required")
        if type(self.reservation_id) is not str or not self.reservation_id:
            raise ValueError("native reservation identity required")


@dataclass(frozen=True, slots=True)
class _FillRequest:
    key: DispatchKey
    order: OrderRecord
    updated: OrderRecord
    evidence: OrderEvidence
    effects: tuple[OrderEffect, ...]


type _ReservationContext = tuple[ReservationLedger, ReservationItem, str]


@dataclass(frozen=True, slots=True)
class _ReconExecutions:
    fills: tuple[VenueFill, ...]
    recovered: tuple[RecoveredPrimary, ...]


class OMS:
    """Write acknowledgements and exact native fills through the Store's single writer."""

    def __init__(self, journal: DbJournal) -> None:
        if type(journal) is not DbJournal or type(journal.owner) is not WriterThread:
            raise TypeError("an actual DbJournal and its single writer are required")
        budget = journal.timeout_ms
        if type(budget) is not int or budget <= 0:
            raise ValueError("native positive read wait required")
        self._journal = journal
        self._owner = journal.owner
        self._read_timeout_ms = budget
        self._machine: OrderMachineRepository | None = journal._machine  # noqa: SLF001 -- Construction DATA; PRIMARY checks the retained writer marker.
        self._original_machine: OrderMachineRepository | None = self._machine

    def bind_order_machine(self, machine: OrderMachineRepository) -> None:
        """One native PRIMARY snapshot owner, retained for the OMS lifetime."""
        if (
            type(machine) is not OrderMachineRepository
            or machine.owner is not self._owner
            or machine.clock is not self._owner.clock
            or self._machine is not self._original_machine
            or (self._machine is not None and self._machine is not machine)
        ):
            raise OmsConflictError("OMS_NATIVE_MACHINE_BINDING_REFUSED")
        self._journal.bind_order_machine(machine)
        self._machine = self._original_machine = machine

    def _machine_owner(self) -> OrderMachineRepository | None:
        machine = self._machine
        if (
            machine is not self._original_machine
            or self._journal._machine_owner() is not machine  # noqa: SLF001 -- SAME actual native journal binding.
            or (
                machine is not None
                and (
                    type(machine) is not OrderMachineRepository
                    or machine.owner is not self._owner
                    or machine.clock is not self._owner.clock
                )
            )
        ):
            raise OmsConflictError("OMS_NATIVE_MACHINE_BINDING_CHANGED")
        return machine

    def _bound_oms(self, writer: WriterThread, key: DispatchKey, book: RiskBook) -> OMS:
        bound = OMS(DbJournal(writer, timeout_ms=self._journal.timeout_ms))
        machine = (
            self._machine_owner()
            if key.purpose is DispatchPurpose.PRIMARY and book is RiskBook.LIVE
            else None
        )
        if machine is not None:
            bound.bind_order_machine(machine)
        return bound

    def _advance_machine(
        self,
        writer: WriterConnection,
        key: DispatchKey,
        before: OrderRecord,
        evidence: OrderEvidence | LocalEvidence,
    ) -> None:
        machine = (
            self._machine_owner()
            if key.purpose is DispatchPurpose.PRIMARY and before.scope.book is RiskBook.LIVE
            else None
        )
        if machine is not None:
            machine._advance_pending(writer, key, before, evidence)  # noqa: SLF001 -- Same original OMS/financial transaction.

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
                    self._advance_machine(writer, key, order, evidence)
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
                self._advance_machine(writer, key, order, evidence)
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
        if request.updated.state is OrderState.FILLED:
            self._journal.close_pending(
                writer,
                request.key,
                state="OUTCOME",
                outcome_class=None,
                exchange_id=request.updated.order_id,
            )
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

    def verify_native_owner(self, *, wait_timeout_ms: int | None = None) -> None:
        if (
            type(self) is not OMS
            or set(vars(self))
            != {"_owner", "_journal", "_machine", "_original_machine", "_read_timeout_ms"}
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
        if wait_timeout_ms is not None and (
            type(wait_timeout_ms) is not int or wait_timeout_ms <= 0
        ):
            raise ValueError("native positive read wait required")
        if wait_timeout_ms is not None and wait_timeout_ms > self._read_budget():
            raise OmsConflictError("OMS_READ_WAIT_CHANGED")
        wait = None if get_ident() == self._owner._owner else wait_timeout_ms  # noqa: SLF001 -- Actual native writer-thread identity.
        if wait is None:
            operation(require_full)
        else:
            operation(require_full, wait_timeout_ms=wait)

    def _read_budget(self) -> int:
        captured = self._read_timeout_ms
        current = self._journal.timeout_ms if type(self._journal) is DbJournal else None
        if (
            type(captured) is not int
            or captured <= 0
            or type(current) is not int
            or current != captured
        ):
            raise OmsConflictError("OMS_READ_WAIT_CHANGED")
        return captured

    def prepare_fill(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence
    ) -> PreparedFill:
        """Read original audited rows and native fill facts; publish no effect or authority."""
        timeout = self._read_budget()
        self.verify_native_owner(wait_timeout_ms=timeout)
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

        wait = None if get_ident() == original_writer._owner else timeout  # noqa: SLF001 -- Actual native writer-thread identity.
        if wait is None:
            data = original_writer.call(read)
        else:
            data = original_writer.call(read, wait_timeout_ms=wait)
        if self._owner is not original_writer or self._journal.owner is not original_writer:
            raise OmsConflictError("OMS_NATIVE_ORIGINAL_WRITER_CHANGED")
        return _issue_prepared_fill(original_writer, data)

    def publish_financial_fill(
        self,
        original_writer: object,
        before: str,
        candidates: tuple[bytes, ...],
        prepared: PreparedFill,
    ) -> FillTransition:
        """Commit original OMS effects and full financial checkpoints in one FULL transaction."""
        if type(original_writer) is not WriterThread or self._owner is not original_writer:
            raise OmsConflictError("OMS_NATIVE_ORIGINAL_WRITER_CHANGED")
        self.verify_native_owner()
        prepared.check(original_writer)
        data = prepared.data
        bound = self._bound_oms(original_writer, data.key, data.before.scope.book)
        operation = original_writer.call

        def write(writer: WriterConnection) -> FillTransition:
            require_full(writer)
            with writer.transaction():
                if self._owner is not original_writer or self._journal.owner is not original_writer:
                    raise OmsConflictError("OMS_NATIVE_ORIGINAL_WRITER_CHANGED")
                financial = RiskPublicationRepository(original_writer)
                current = financial._read(writer)  # noqa: SLF001 - same native writer/publication boundary
                if current is None or current.sha256 != before:
                    raise AuditWriteError("DB_FINANCIAL_OMS_CAS_LOST")
                previous = bound._current(writer, data.key, data.before)  # noqa: SLF001 -- Actual same-writer bound OMS transaction.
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
                result = bound._fill_pending(writer, request)  # noqa: SLF001 -- Actual same-writer bound OMS transaction.
                if (
                    result.order != data.after
                    or result.effects != data.effects
                    or result.ledger != data.ledger_after
                    or result.reservation_id != data.reservation_id
                    or result.duplicate is not (data.disposition is FillDisposition.RETAINED)
                ):
                    raise OmsConflictError("OMS_NATIVE_PREPARED_OUTCOME_CHANGED")
                financial.complete_fill_pending(writer, before, candidates, data)
                bound._advance_machine(writer, data.key, data.before, data.evidence)  # noqa: SLF001 -- Actual same-writer bound OMS transaction.
                return result

        # Native financial publication waits for actual commit, like the existing
        # financial Store. The legacy journal caller wait budget remains unchanged.
        return operation(write)

    def prepare_reconciliation(
        self,
        local: ReconLocalState,
        read: ReadSet,
        policy: ReconPolicy,
        verdicts: ReconVerdicts,
        fills: tuple[VenueFill, ...],
        financial_before: str,
        recovered: tuple[RecoveredPrimary, ...] = (),
    ) -> PreparedReconPublication:
        """Prepare actual query executions on the existing FULL financial owner.

        The service supplies the original captured pass. This read grants no
        sender, absence, readiness or financial authority of its own.
        """
        timeout = self._read_budget()
        self.verify_native_owner(wait_timeout_ms=timeout)
        data = self._owner.call(
            lambda writer: self._prepare_reconciliation_pending(
                writer,
                local,
                read,
                policy,
                verdicts,
                _ReconExecutions(fills, recovered),
                financial_before,
            ),
            wait_timeout_ms=timeout,
        )
        return _issue_prepared_recon(self._owner, data)

    def _prepare_reconciliation_pending(  # noqa: C901, PLR0912, PLR0915 -- One native order/fill/lifecycle preparation on the same Writer.
        self,
        writer: WriterConnection,
        local: ReconLocalState,
        read: ReadSet,
        policy: ReconPolicy,
        verdicts: ReconVerdicts,
        executions: _ReconExecutions,
        financial_before: str,
    ) -> ReconPublicationData:
        fills, recovered = executions.fills, executions.recovered
        current = RiskPublicationRepository(self._owner)._read(writer)  # noqa: SLF001 -- Existing atomic native Writer/history operation.
        if current is None or current.sha256 != financial_before:
            raise OmsConflictError("OMS_RECON_FINANCIAL_PREDECESSOR_CHANGED")
        snapshot = last_snapshot(writer, read.book)
        if snapshot is None:
            raise OmsConflictError("OMS_RECON_LEDGER_REQUIRED")
        initial = ledger_from_data(snapshot.get("ledger"))
        ledger = initial
        if len({(fill.scope, fill.key, fill.trade_id) for fill in fills}) != len(fills):
            raise OmsConflictError("OMS_RECON_DUPLICATE_FILL_ID")
        updates: list[ReconOrderData] = []
        fresh: list[VenueFill] = []
        lifecycle: list[ReconLifecycleData] = []
        previous_by_cid = {order.client_id: order for order in local.orders}
        recovered_fills: dict[tuple[VenueScope, InstrumentKey, str], VenueFill] = {}
        durable_recovered = (
            recovered_from_audit(AuditLog(writer, self._owner.clock)) if recovered else ()
        )
        for exposure in recovered:
            client = exposure.order.client_id
            same_scope_orders = tuple(
                row
                for row in local.orders
                if (row.scope, row.key, row.client_id)
                == (exposure.order.scope, exposure.order.key, client)
            )
            ambiguous_order = any(
                row.order_id is None
                or row.order_id == exposure.order.order_id
                or row.state not in TERMINAL
                for row in same_scope_orders
            )
            dispatch_collision = False
            if client is not None:
                for row in writer.query(
                    "SELECT record_json FROM dispatch WHERE client_id=?", (client,)
                ):
                    if type(row[0]) is not str:
                        raise OmsConflictError("OMS_RECON_ORIGINAL_DISPATCH_REQUIRED")
                    dispatch = DispatchRecord.from_body(loads_strict(row[0].encode("ascii")))
                    if (dispatch.scope, dispatch.instrument) == (
                        exposure.order.scope,
                        exposure.order.key,
                    ) and (not same_scope_orders or ambiguous_order):
                        dispatch_collision = True
            prior = next(
                (
                    row
                    for row in durable_recovered
                    if (row.order.scope, row.order.key, row.order.order_id)
                    == (exposure.order.scope, exposure.order.key, exposure.order.order_id)
                ),
                None,
            )
            joined = (
                recover_account(read, exposure.order.key, exposure.order.order_id, prior)
                if exposure.origin == "RECOVERED_ACCOUNT"
                else recover_primary(
                    read, exposure.order.key, client, exposure.original_response, prior
                )
                if client is not None and exposure.original_response is not None
                else None
            )
            if (
                ambiguous_order
                or dispatch_collision
                or joined != replace(exposure, working_stop=None)
                or (exposure.working_stop is not None and not exposure.working_stop.observed(read))
            ):
                raise OmsConflictError("OMS_LOST_PRIMARY_PREDECESSOR_CHANGED")
            for original in exposure.fills:
                identity = original.scope, original.key, original.trade_id
                if original not in fills and prior is not None and original in prior.fills:
                    continue
                if identity in recovered_fills or original not in fills:
                    raise OmsConflictError("OMS_LOST_PRIMARY_RECEIVED_EXECUTIONS_REQUIRED")
                recovered_fills[identity] = original
        joined_orders = {
            (order.scope, order.key, order.client_id) for order in verdicts.order_updates
        }
        for fill in fills:
            if recovered_fills.get((fill.scope, fill.key, fill.trade_id)) == fill:
                fresh.append(fill)
                continue
            if not _primary_fill_requires_join(writer, fill):
                # Foreign/exchange and actual reducing/system executions keep
                # their existing Recon classification and consumers.
                continue
            existing = load_row(
                writer,
                FillRow,
                (fill.scope.venue_id.value, fill.key.segment.value, fill.key.symbol, fill.trade_id),
                self._owner.clock,
            )
            if existing is not None:
                if not _same_native_fill(existing, fill):
                    raise OmsConflictError("OMS_RECON_FILL_ID_CONFLICT")
                continue  # An exact persisted duplicate already has financial truth.
            if (fill.scope, fill.key, fill.client_id) not in joined_orders:
                # Raising here keeps the original FULL cursor in Recon._run.
                # Never discard an own PRIMARY execution merely because its
                # query is temporarily missing/UNKNOWN or cannot yet join.
                raise OmsConflictError("OMS_RECON_UNJOINED_PRIMARY_FILL_REQUIRED")
        for after in verdicts.order_updates:
            before = previous_by_cid.get(after.client_id)
            if before is None:
                raise OmsConflictError("OMS_RECON_ORIGINAL_ORDER_REQUIRED")
            rows = writer.query(
                "SELECT record_json FROM dispatch WHERE client_id=?", (after.client_id,)
            )
            if len(rows) != 1 or type(rows[0][0]) is not str:
                raise OmsConflictError("OMS_RECON_ORIGINAL_DISPATCH_REQUIRED")
            record = DispatchRecord.from_body(loads_strict(rows[0][0].encode("ascii")))
            old = self._recon_current(writer, record.key, before)
            evidence = _recon_query(before, after, read)
            updates.append(ReconOrderData(record.key, before, after, evidence))
            bound, item, reservation_id = _reservation(writer, record.key, before, old)
            if bound != initial or item.binding is None:
                raise OmsConflictError("OMS_RECON_RESERVATION_PREDECESSOR_CHANGED")
            owned = tuple(
                fill
                for fill in fills
                if fill.scope == after.scope
                and fill.key == after.key
                and fill.client_id == after.client_id
            )
            new_quantity = Fraction(0)
            for fill in owned:
                proposed = _query_fill_row(
                    old, after, fill, now(self._owner.clock), item.spec.original.trade_ref
                )
                existing = _existing_fill(writer, self._owner, old, fill.trade_id)
                if existing is not None:
                    if not _same_fill(existing, proposed):
                        raise OmsConflictError("OMS_RECON_FILL_ID_CONFLICT")
                    continue
                fresh.append(fill)
                new_quantity += Fraction(fill.quantity)
                body = plain_object(fill)
                event = ReservationEvent(
                    ReservationEventKind.FILL,
                    content_hash({"dk": key_text(record.key), "fill": body}),
                    item.binding,
                    Fraction(fill.quantity),
                    content_hash(body),
                )
                step = apply_reservation_fill(ledger, reservation_id, event)
                if step.duplicate or step.faults or not step.changed:
                    raise OmsConflictError("OMS_RECON_FILL_RESERVATION_REFUSED")
                ledger = step.ledger
                lifecycle.append(ReconLifecycleData(reservation_id, event))
            if new_quantity != Fraction(after.cumulative_quantity) - Fraction(
                before.cumulative_quantity
            ):
                raise OmsConflictError("OMS_RECON_COMPLETE_JOINED_FILL_DELTAS_REQUIRED")
            kind = None
            if after.state in {
                OrderState.FILLED,
                OrderState.CANCELED,
                OrderState.EXPIRED,
                OrderState.REJECTED,
            }:
                if before.state not in {
                    OrderState.FILLED,
                    OrderState.CANCELED,
                    OrderState.EXPIRED,
                    OrderState.REJECTED,
                }:
                    kind = ReservationEventKind.TERMINAL
            elif after.state is OrderState.UNKNOWN and before.state is not OrderState.UNKNOWN:
                kind = ReservationEventKind.UNKNOWN
            if kind is not None:
                encoded = loads_strict(note_payload(record.key, evidence))
                event = ReservationEvent(
                    kind,
                    content_hash({"dk": key_text(record.key), "outcome": encoded}),
                    item.binding,
                    Fraction(after.cumulative_quantity)
                    if kind is ReservationEventKind.TERMINAL
                    else None,
                    content_hash(encoded),
                )
                step = (
                    confirm_terminal if kind is ReservationEventKind.TERMINAL else mark_unknown
                )(ledger, reservation_id, event)
                if step.duplicate or step.faults or not step.changed:
                    raise OmsConflictError("OMS_RECON_TERMINAL_RESERVATION_REFUSED")
                ledger = step.ledger
                lifecycle.append(ReconLifecycleData(reservation_id, event))
        return ReconPublicationData(
            financial_before,
            local,
            read,
            policy,
            verdicts,
            tuple(updates),
            tuple(fresh),
            initial,
            ledger,
            tuple(lifecycle),
            recovered,
        )

    def _recon_current(
        self, writer: WriterConnection, key: DispatchKey, before: OrderRecord
    ) -> OrderRow:
        machine = self._machine_owner()
        if machine is None:
            raise OmsConflictError("OMS_RECON_NATIVE_HISTORY_REQUIRED")
        _row, _baseline, current = machine._stored_history(writer, key)  # noqa: SLF001 -- Existing atomic native Writer/history operation.
        if current != before:
            raise OmsConflictError("OMS_RECON_ORDER_PREDECESSOR_CHANGED")
        row = load_row(writer, OrderRow, (before.client_id,), self._owner.clock)
        if row is None or not _matches(row, before, key):
            raise OmsConflictError("OMS_RECON_ORDER_PREDECESSOR_CHANGED")
        return row

    def publish_financial_reconciliation(
        self,
        original_writer: object,
        before: str,
        candidates: tuple[bytes, ...],
        prepared: PreparedReconPublication,
        *,
        before_mutation: Callable[[], None],
        received_fills: tuple[tuple[VenueFill, int], ...],
        receive_boot_id: str,
    ) -> None:
        """Publish joined native QUERY/fills and reservations in one original FULL.

        The original captured-pass owner performs the fresh deadline check on
        the physical writer before effects. No QUERY is converted into STREAM.
        """
        if original_writer is not self._owner:
            raise OmsConflictError("OMS_RECON_WRITER_CHANGED")
        self.verify_native_owner()
        prepared.check(original_writer)
        data = prepared.data
        machine = self._machine_owner()
        if machine is None:
            raise OmsConflictError("OMS_RECON_NATIVE_HISTORY_REQUIRED")

        def write(writer: WriterConnection) -> None:
            require_full(writer)
            with writer.transaction():
                before_mutation()
                checked = self._prepare_reconciliation_pending(
                    writer,
                    data.local,
                    data.read,
                    data.policy,
                    data.verdicts,
                    _ReconExecutions(data.fills, data.recovered),
                    before,
                )
                if checked != data:
                    raise OmsConflictError("OMS_RECON_PREPARATION_CHANGED")
                financial = RiskPublicationRepository(self._owner)
                record_recovered_batch(
                    writer, self._owner.clock, data.recovered, receive_boot_id, received_fills
                )
                for update in data.orders:
                    previous = self._recon_current(writer, update.key, update.before)
                    emitted = self._journal.note_pending(writer, update.key, update.evidence)
                    if emitted and update.before != update.after:
                        raise OmsConflictError("OMS_RECON_EVENT_PREDECESSOR_CHANGED")
                    context = AuditContext(
                        previous.origin, "execution.oms.reconcile", previous.book
                    )
                    fills = tuple(
                        fill
                        for fill in data.fills
                        if fill.scope == update.after.scope
                        and fill.key == update.after.key
                        and fill.client_id == previous.client_id
                    )
                    _ledger, reservation, _reservation_id = _reservation(
                        writer, update.key, update.before, previous
                    )
                    for fill in fills:
                        fill_row = _query_fill_row(
                            previous,
                            update.after,
                            fill,
                            now(self._owner.clock),
                            reservation.spec.original.trade_ref,
                        )
                        received = tuple(
                            observed for original, observed in received_fills if original == fill
                        )
                        if not received:
                            raise OmsConflictError("OMS_RECON_ORIGINAL_FILL_RECEPTION_REQUIRED")
                        payload = {
                            **_fill_payload(fill_row),
                            "dispatch_key": key_text(update.key),
                            "query": loads_strict(note_payload(update.key, update.evidence)),
                            "received_mono_ns": min(received),
                            "received_boot_id": receive_boot_id,
                        }
                        seq = (
                            AuditLog(writer, self._owner.clock)
                            .append_pending("OMS_FILL_RECORDED", payload, context)
                            .sequence
                        )
                        insert_pending(writer, fill_row, seq)
                        outbox_pending(
                            writer,
                            self._owner.clock,
                            context,
                            "ORDER_FILL_RECONCILED",
                            payload,
                            seq,
                        )
                    order_row = _updated_row(previous, update.after, now(self._owner.clock))
                    snapshot = (
                        update.evidence.result.snapshot
                        if update.evidence.result is not None
                        else None
                    )
                    if snapshot is not None:
                        order_row = OrderRow.model_validate(
                            {
                                **order_row.model_dump(mode="python"),
                                "avg_price": previous.avg_price
                                if snapshot.average_price is None
                                else snapshot.average_price,
                                "terminal_unfilled_qty": update.after.quantity
                                - update.after.cumulative_quantity
                                if update.after.state
                                in {
                                    OrderState.FILLED,
                                    OrderState.CANCELED,
                                    OrderState.EXPIRED,
                                    OrderState.REJECTED,
                                }
                                else previous.terminal_unfilled_qty,
                            },
                            strict=True,
                        )
                    replace_pending(
                        writer,
                        order_row,
                        previous,
                        self._owner.clock,
                        context,
                        "OMS_ORDER_RECONCILED",
                    )
                    if update.after.state in {
                        OrderState.FILLED,
                        OrderState.CANCELED,
                        OrderState.EXPIRED,
                        OrderState.REJECTED,
                    }:
                        self._journal.close_pending(
                            writer,
                            update.key,
                            state="OUTCOME",
                            outcome_class=None,
                            exchange_id=update.after.order_id,
                        )
                financial.complete_reconciliation_pending(writer, before, candidates, data)
                for update in data.orders:
                    machine._advance_reconciliation_pending(writer, update, data)  # noqa: SLF001 -- Existing atomic native Writer/history operation.

        self._owner.call(write)

    def prepare_order_outcome(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence
    ) -> PreparedOrderOutcome:
        """Read native terminal/UNKNOWN facts; unseen fills need their actual producer.

        A LocalEvidence NOT_SENT or RESTART_NO_TX2 on a CREATED order is O2: the order ends
        REJECTED(NOT_SENT), its dispatch row closes NOT_SENT and the whole reservation is
        released in the same FULL financial transaction.
        """
        timeout = self._read_budget()
        self.verify_native_owner(wait_timeout_ms=timeout)
        if (
            type(key) is not DispatchKey
            or type(order) is not OrderRecord
            or type(evidence) not in {OrderEvidence, LocalEvidence}
        ):
            raise TypeError("native dispatch, order and evidence values required")
        if type(evidence) is LocalEvidence and (
            evidence.action not in NEVER_SENT_ACTIONS or order.state is not OrderState.CREATED
        ):
            raise OmsEffectError(())
        updated, effects = apply_evidence(order, evidence)
        kind = _order_outcome_kind(updated, effects)
        encoded = note_payload(key, evidence)
        cause = content_hash({"dk": key_text(key), "evidence": loads_strict(encoded)})
        original_writer = self._owner

        def read(writer: WriterConnection) -> OrderOutcomeData:
            previous = self._current(writer, key, order)
            ledger, item, reservation_id = _reservation(writer, key, order, previous)
            existing = load_row(writer, OrderEventRow, (cause,), original_writer.clock)
            if existing is not None:
                if (
                    existing.dispatch_key != key_text(key)
                    or existing.evidence_json != encoded.decode("ascii")
                    or not _matches(previous, updated, key)
                ):
                    raise OmsConflictError("OMS_ORDER_OUTCOME_CAUSE_CHANGED")
                retained = _durable_order_outcome_effects(writer, key, cause, previous, kind)
                return OrderOutcomeData(
                    key,
                    order,
                    updated,
                    evidence,
                    retained,
                    ledger,
                    ledger,
                    reservation_id,
                    effect_hash(previous),
                    cause,
                    kind,
                    OutcomeDisposition.RETAINED,
                    None,
                )
            if not _matches(previous, order, key):
                raise OmsConflictError("OMS_STALE_OR_FOREIGN_ORDER")
            if item.conflicts or Fraction(updated.cumulative_quantity) != item.known_filled_units:
                raise OmsConflictError("OMS_ORDER_OUTCOME_REQUIRES_UNIQUE_NATIVE_FILLS")
            binding = OrderBinding(
                order.scope.book, order.key, item.spec.original.trade_ref, order.client_id
            )
            event = ReservationEvent(
                ReservationEventKind.UNKNOWN
                if kind is OrderOutcomeKind.UNKNOWN
                else ReservationEventKind.TERMINAL,
                cause,
                binding,
                None if kind is OrderOutcomeKind.UNKNOWN else Fraction(updated.cumulative_quantity),
                content_hash(loads_strict(encoded)),
            )
            step = (
                mark_unknown(ledger, reservation_id, event)
                if kind is OrderOutcomeKind.UNKNOWN
                else confirm_terminal(ledger, reservation_id, event)
            )
            if step.duplicate or step.faults or not step.changed:
                raise OmsConflictError("OMS_ORDER_OUTCOME_LIFECYCLE_REFUSED")
            return OrderOutcomeData(
                key,
                order,
                updated,
                evidence,
                effects,
                ledger,
                step.ledger,
                reservation_id,
                effect_hash(previous),
                cause,
                kind,
                OutcomeDisposition.FRESH,
                event,
            )

        wait = None if get_ident() == original_writer._owner else timeout  # noqa: SLF001 -- Actual native writer-thread identity.
        if wait is None:
            data = original_writer.call(read)
        else:
            data = original_writer.call(read, wait_timeout_ms=wait)
        if self._owner is not original_writer or self._journal.owner is not original_writer:
            raise OmsConflictError("OMS_NATIVE_ORIGINAL_WRITER_CHANGED")
        return _issue_prepared_order_outcome(original_writer, data)

    def _order_outcome_pending(
        self, writer: WriterConnection, data: OrderOutcomeData
    ) -> OrderOutcomeTransition:
        encoded = note_payload(data.key, data.evidence)
        cause = content_hash({"dk": key_text(data.key), "evidence": loads_strict(encoded)})
        if cause != data.cause_event_id:
            raise OmsConflictError("OMS_PREPARED_ORDER_OUTCOME_CAUSAL_BYTES_CHANGED")
        previous = self._current(writer, data.key, data.before)
        ledger, item, reservation_id = _reservation(writer, data.key, data.before, previous)
        if effect_hash(previous) != data.order_sha256 or ledger != data.ledger_before:
            raise OmsConflictError("OMS_PREPARED_ORDER_OUTCOME_CHANGED")
        updated, effects = apply_evidence(data.before, data.evidence)
        if updated != data.after or _order_outcome_kind(updated, effects) is not data.kind:
            raise OmsConflictError("OMS_PREPARED_ORDER_OUTCOME_STATE_CHANGED")
        if data.disposition is OutcomeDisposition.RETAINED:
            existing = load_row(writer, OrderEventRow, (data.cause_event_id,), self._owner.clock)
            if (
                existing is None
                or existing.evidence_json != note_payload(data.key, data.evidence).decode("ascii")
                or not _matches(previous, updated, data.key)
            ):
                raise OmsConflictError("OMS_RETAINED_ORDER_OUTCOME_CAUSE_CHANGED")
            retained = _durable_order_outcome_effects(
                writer, data.key, data.cause_event_id, previous, data.kind
            )
            if retained != data.effects or ledger != data.ledger_after:
                raise OmsConflictError("OMS_RETAINED_ORDER_OUTCOME_EFFECTS_CHANGED")
            return OrderOutcomeTransition(updated, retained, ledger, reservation_id, duplicate=True)
        if (
            effects != data.effects
            or item.conflicts
            or Fraction(updated.cumulative_quantity) != item.known_filled_units
            or not _matches(previous, data.before, data.key)
        ):
            raise OmsConflictError("OMS_PREPARED_ORDER_OUTCOME_FACTS_CHANGED")
        event = data.lifecycle
        if event is None or event.event_id != data.cause_event_id:
            raise OmsConflictError("OMS_PREPARED_ORDER_OUTCOME_EVENT_CHANGED")
        step = (
            mark_unknown(ledger, reservation_id, event)
            if data.kind is OrderOutcomeKind.UNKNOWN
            else confirm_terminal(ledger, reservation_id, event)
        )
        if step.duplicate or step.faults or not step.changed or step.ledger != data.ledger_after:
            raise OmsConflictError("OMS_PREPARED_ORDER_OUTCOME_LEDGER_CHANGED")
        if self._journal.note_pending(writer, data.key, data.evidence):
            raise OmsConflictError("OMS_DUPLICATE_ORDER_OUTCOME_MISSING_OR_CHANGED")
        row = _updated_row(previous, updated, now(self._owner.clock))
        if data.kind is not OrderOutcomeKind.UNKNOWN:
            row = OrderRow.model_validate(
                {
                    **vars(row),
                    "terminal_unfilled_qty": updated.quantity - updated.cumulative_quantity,
                },
                strict=True,
            )
        context = AuditContext(previous.origin, "execution.oms.outcome", previous.book)
        replace_pending(
            writer, row, previous, self._owner.clock, context, "OMS_ORDER_OUTCOME_STATE"
        )
        _close_dispatch(self._journal, writer, data.key, data.evidence, updated, data.kind)
        keep_pending(writer, self._owner, step.ledger, ledger.revision)
        payload = {
            "dispatch_key": key_text(data.key),
            "cause_event_id": data.cause_event_id,
            "kind": data.kind.value,
            "effects": _effects_data(effects),
            "order": _state_payload(row, previous),
        }
        audit = AuditLog(writer, self._owner.clock).append_pending(
            "OMS_ORDER_OUTCOME_RECORDED", payload, context, input_ref=data.cause_event_id
        )
        outbox_pending(writer, self._owner.clock, context, data.kind.value, payload, audit.sequence)
        return OrderOutcomeTransition(updated, effects, step.ledger, reservation_id)

    def publish_financial_order_outcome(
        self,
        original_writer: object,
        before: str,
        candidates: tuple[bytes, ...],
        prepared: PreparedOrderOutcome,
    ) -> OrderOutcomeTransition:
        """Fixed same-writer one-FULL outcome publisher, never an injected callback."""
        if type(original_writer) is not WriterThread or self._owner is not original_writer:
            raise OmsConflictError("OMS_NATIVE_ORIGINAL_WRITER_CHANGED")
        self.verify_native_owner()
        prepared.check(original_writer)
        data = prepared.data
        bound = self._bound_oms(original_writer, data.key, data.before.scope.book)

        def write(writer: WriterConnection) -> OrderOutcomeTransition:
            require_full(writer)
            with writer.transaction():
                if self._owner is not original_writer or self._journal.owner is not original_writer:
                    raise OmsConflictError("OMS_NATIVE_ORIGINAL_WRITER_CHANGED")
                financial = RiskPublicationRepository(original_writer)
                current = financial._read(writer)  # noqa: SLF001 - same native writer/publication boundary
                if current is None or current.sha256 != before:
                    raise AuditWriteError("DB_FINANCIAL_OMS_ORDER_OUTCOME_CAS_LOST")
                result = bound._order_outcome_pending(writer, data)  # noqa: SLF001 -- Actual same-writer bound OMS transaction.
                if (
                    result.order != data.after
                    or result.effects != data.effects
                    or result.ledger != data.ledger_after
                    or result.duplicate is not (data.disposition is OutcomeDisposition.RETAINED)
                ):
                    raise OmsConflictError("OMS_NATIVE_PREPARED_ORDER_OUTCOME_CHANGED")
                financial.complete_order_outcome_pending(writer, before, candidates, data)
                bound._advance_machine(writer, data.key, data.before, data.evidence)  # noqa: SLF001 -- Actual same-writer bound OMS transaction.
                return result

        return original_writer.call(write)

    def _current(self, writer: WriterConnection, key: DispatchKey, order: OrderRecord) -> OrderRow:
        machine = (
            self._machine_owner()
            if key.purpose is DispatchPurpose.PRIMARY and order.scope.book is RiskBook.LIVE
            else None
        )
        if machine is not None:
            machine.current_pending(writer, key)
        row = load_row(writer, OrderRow, (order.client_id,), self._owner.clock)
        if row is None or not _identity(row, order, key):
            raise OmsConflictError("OMS_ORDER_NOT_FOUND_OR_FOREIGN")
        return row


def _close_dispatch(
    journal: DbJournal,
    writer: WriterConnection,
    key: DispatchKey,
    evidence: OrderEvidence | LocalEvidence,
    order: OrderRecord,
    kind: OrderOutcomeKind,
) -> None:
    """Close the dispatch row with its order's terminal outcome; UNKNOWN keeps it SENT."""
    if kind is OrderOutcomeKind.UNKNOWN:
        return
    if type(evidence) is LocalEvidence:
        journal.close_pending(
            writer,
            key,
            state="NOT_SENT",
            outcome_class=OutcomeClass.NOT_SENT.value,
            exchange_id=None,
        )
        return
    result = evidence.result if type(evidence) is OrderEvidence else None
    journal.close_pending(
        writer,
        key,
        state="OUTCOME",
        outcome_class=None if result is None else result.outcome.outcome_class.value,
        exchange_id=order.order_id,
    )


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


def _order_outcome_kind(order: OrderRecord, effects: tuple[OrderEffect, ...]) -> OrderOutcomeKind:
    if order.state is None:
        raise OmsEffectError(effects)
    kind = {
        OrderState.CANCELED: OrderOutcomeKind.CANCELED,
        OrderState.REJECTED: OrderOutcomeKind.REJECTED,
        OrderState.EXPIRED: OrderOutcomeKind.EXPIRED,
        OrderState.UNKNOWN: OrderOutcomeKind.UNKNOWN,
    }.get(order.state)
    if kind is None:
        raise OmsEffectError(effects)
    return kind


def _outcome_effects_from_data(raw: object) -> tuple[OrderEffect, ...]:
    if type(raw) is not list:
        raise OmsConflictError("OMS_DURABLE_ORDER_OUTCOME_EFFECTS_CHANGED")
    effects = []
    allowed = {
        EffectKind.RELEASE_RESERVATION,
        EffectKind.RELEASE_UNFILLED,
        EffectKind.KEEP_RESERVATION,
        EffectKind.FREEZE_ENTRY,
        EffectKind.VERIFY_ORDER,
        EffectKind.INTENT_FAILED,
        EffectKind.CLOCK_RESYNC,
        EffectKind.INCIDENT,
    }
    for item in raw:
        if (
            type(item) is not dict
            or set(item) != {"kind", "quantity"}
            or type(item["kind"]) is not str
        ):
            raise OmsConflictError("OMS_DURABLE_ORDER_OUTCOME_EFFECTS_CHANGED")
        try:
            kind = EffectKind(item["kind"])
        except ValueError as exc:
            raise OmsConflictError("OMS_DURABLE_ORDER_OUTCOME_EFFECTS_CHANGED") from exc
        quantity = item["quantity"]
        if kind not in allowed or (quantity is not None and type(quantity) is not str):
            raise OmsConflictError("OMS_DURABLE_ORDER_OUTCOME_EFFECTS_CHANGED")
        value = None if quantity is None else Decimal(quantity)
        if value is not None and (not value.is_finite() or value < 0):
            raise OmsConflictError("OMS_DURABLE_ORDER_OUTCOME_EFFECTS_CHANGED")
        effects.append(OrderEffect(kind, value))
    result = tuple(effects)
    if _effects_data(result) != raw:
        raise OmsConflictError("OMS_DURABLE_ORDER_OUTCOME_EFFECTS_CHANGED")
    return result


def _durable_order_outcome_effects(
    writer: WriterConnection,
    key: DispatchKey,
    cause: str,
    current: OrderRow,
    kind: OrderOutcomeKind,
) -> tuple[OrderEffect, ...]:
    rows = writer.query(
        "SELECT e.seq FROM event_outbox e JOIN audit_log a ON e.audit_seq=a.seq "
        "WHERE a.action='OMS_ORDER_OUTCOME_RECORDED' AND a.input_ref=?",
        (cause,),
    )
    if len(rows) != 1 or type(rows[0][0]) is not int:
        raise OmsConflictError("OMS_DURABLE_ORDER_OUTCOME_MISSING")
    events = read_events(writer, after=rows[0][0] - 1, limit=1)
    if len(events) != 1 or events[0].sequence != rows[0][0] or events[0].kind != kind.value:
        raise OmsConflictError("OMS_DURABLE_ORDER_OUTCOME_MISSING")
    payload = events[0].payload
    state = payload.get("order")
    if (
        set(payload) != {"dispatch_key", "cause_event_id", "kind", "effects", "order"}
        or type(state) is not dict
        or set(state) != {"table", "key", "after", "effect_hash", "before_hash"}
    ):
        raise OmsConflictError("OMS_DURABLE_ORDER_OUTCOME_CHANGED")
    if (
        payload["dispatch_key"] != key_text(key)
        or payload["cause_event_id"] != cause
        or payload["kind"] != kind.value
        or state["table"] != "order"
        or state["key"] != [current.client_id]
        or state["after"] != plain_object(current)
        or state["effect_hash"] != effect_hash(current)
    ):
        raise OmsConflictError("OMS_DURABLE_ORDER_OUTCOME_CHANGED")
    return _outcome_effects_from_data(payload["effects"])


def _recon_query(before: OrderRecord, after: OrderRecord, read: ReadSet) -> OrderEvidence:
    for packet in read.segments:
        if packet.scope != before.scope:
            continue
        choices = [
            item.result
            for item in packet.by_id
            if item.client_id == before.client_id and item.key == before.key
        ]
        for captured in (packet.orders, packet.all_orders):
            if captured is not None and captured.complete and captured.result.snapshot is not None:
                choices.extend(
                    VenueResult(captured.result.outcome, row)
                    for row in captured.result.snapshot
                    if row.client_id == before.client_id and row.key == before.key
                )
        for result in choices:
            evidence = OrderEvidence(
                EvidenceSource.QUERY,
                before.scope,
                before.key,
                before.family,
                before.client_id,
                read.observed_mono_ns,
                result=result,
            )
            if result.outcome.data_trustworthy and apply_evidence(before, evidence)[0] == after:
                return evidence
    raise OmsConflictError("OMS_RECON_COMPLETED_QUERY_REQUIRED")


def _query_fill_row(
    previous: OrderRow, after: OrderRecord, fill: VenueFill, timestamp: int, trade_ref: str | None
) -> FillRow:
    if (fill.scope, fill.key, fill.client_id, fill.order_id, fill.side.value, fill.ownership) != (
        after.scope,
        after.key,
        after.client_id,
        after.order_id,
        previous.side,
        Ownership.OWN,
    ):
        raise OmsConflictError("OMS_RECON_JOINED_NATIVE_FILL_REQUIRED")
    return FillRow(
        book=fill.scope.book,
        venue_id=fill.scope.venue_id,
        venue=fill.key.segment,
        symbol=fill.key.symbol,
        trade_id=fill.trade_id,
        order_id=fill.order_id,
        client_id=after.client_id,
        trade_ref=trade_ref,
        side=fill.side.value,
        qty=fill.quantity,
        price=fill.price,
        commission=fill.commission,
        commission_asset=fill.commission_asset,
        realized_pnl=fill.realized_pnl,
        event_time_ms=fill.event_time_ms,
        ownership=fill.ownership.value,
        ts_utc_ns=timestamp,
    )


def _primary_fill_requires_join(writer: WriterConnection, fill: VenueFill) -> bool:
    if fill.ownership is not Ownership.OWN:
        return False
    rows = writer.query("SELECT record_json FROM dispatch WHERE client_id=?", (fill.client_id,))
    if rows:
        if len(rows) != 1 or type(rows[0][0]) is not str:
            raise OmsConflictError("OMS_RECON_ORIGINAL_DISPATCH_REQUIRED")
        record = DispatchRecord.from_body(loads_strict(rows[0][0].encode("ascii")))
        if (record.scope, record.instrument, record.client_id) != (
            fill.scope,
            fill.key,
            fill.client_id,
        ):
            raise OmsConflictError("OMS_RECON_FILL_DISPATCH_SCOPE_CHANGED")
        return (
            record.key.purpose is DispatchPurpose.PRIMARY
            and not record.reduce_only
            and not record.safety_exit
        )
    if fill.client_id is None:
        return False
    # Existing entry-role grammar is only a reason to retain missing history,
    # never authority to adopt it or generate a replacement dispatch.
    role = ClientBinding(fill.scope, fill.key, fill.client_id).role
    return role in {ClientIdRole.ENT, ClientIdRole.ADD, ClientIdRole.RPL, ClientIdRole.MAN}


def _same_native_fill(existing: FillRow, fill: VenueFill) -> bool:
    return (
        existing.book,
        existing.venue_id,
        existing.venue,
        existing.symbol,
        existing.trade_id,
        existing.order_id,
        existing.client_id,
        existing.side,
        existing.qty,
        existing.price,
        existing.commission,
        existing.commission_asset,
        existing.realized_pnl,
        existing.event_time_ms,
        existing.ownership,
    ) == (
        fill.scope.book,
        fill.scope.venue_id,
        fill.key.segment,
        fill.key.symbol,
        fill.trade_id,
        fill.order_id,
        fill.client_id,
        fill.side.value,
        fill.quantity,
        fill.price,
        fill.commission,
        fill.commission_asset,
        fill.realized_pnl,
        fill.event_time_ms,
        fill.ownership.value,
    )
