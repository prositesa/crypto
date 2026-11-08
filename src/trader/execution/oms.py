"""Atomic durable acknowledgement transitions; no sender or effect execution."""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from threading import get_ident
from types import MethodType
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader.store.audit_db import AuditContext, AuditLog, now
from trader.store.journal_db import DbJournal, key_text, system_orders_for
from trader.store.migrate import require_full
from trader.store.repos.base import (
    effect_hash,
    insert_pending,
    load_row,
    outbox_pending,
    replace_pending,
)
from trader.store.repos.events import read_events
from trader.store.repos.models import DispatchRow, FillRow, OrderEventRow, OrderRow
from trader.store.repos.order_machine import OrderMachineRepository
from trader.store.repos.recon_runtime import NativeQueryFillReception
from trader.store.repos.reservations import keep_pending, last_snapshot, ledger_from_data
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import PositionDirection, Side
from trader_domain.exec_ids import DispatchKey, DispatchPurpose, Ownership
from trader_domain.exec_journal import DispatchRecord, note_payload
from trader_domain.exec_machine import (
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
from trader_domain.recon_model import ReadSet, ReconLocalState, ReconPolicy, ReconVerdicts, compare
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
from trader_domain.venue_models import VenueFill, VenueOrder

if TYPE_CHECKING:
    from collections.abc import Mapping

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

_QUERY_PREPARATION_SEAL = object()
_QUERY_SHA256_LEN = 64


@dataclass(frozen=True, slots=True)
class _QueryFill:
    fill: VenueFill
    reception: NativeQueryFillReception
    existing: FillRow | None


@dataclass(frozen=True, slots=True)
class _QueryPlan:
    change: ReconOrderData
    previous: OrderRow
    reservation_id: str
    item: ReservationItem
    fills: tuple[_QueryFill, ...]
    known_fills: tuple[FillRow, ...]
    effects: tuple[OrderEffect, ...]


@dataclass(frozen=True, slots=True)
class _SystemQueryPlan:
    change: ReconOrderData
    previous: OrderRow
    record: DispatchRecord
    fills: tuple[_QueryFill, ...]
    known_fills: tuple[FillRow, ...]
    effects: tuple[OrderEffect, ...]


@dataclass(frozen=True, slots=True, init=False)
class NativeReconPreparation:
    """Native read preparation; only the Source's real pass lease grants adoption.

    Postcommit checks retain identities and sealed bytes. They never demand the
    old SQL predecessor again after a genuine FULL transaction has committed.
    """

    _oms: OMS
    _writer: WriterThread
    _clock: object
    _prepared: PreparedReconPublication
    _plans: tuple[_QueryPlan | _SystemQueryPlan, ...]
    _receptions: tuple[NativeQueryFillReception, ...]
    _digest: str
    _seal: object

    def __init__(
        self,
        oms: OMS,
        prepared: PreparedReconPublication,
        plans: tuple[_QueryPlan | _SystemQueryPlan, ...],
        receptions: tuple[NativeQueryFillReception, ...],
        *,
        seal: object,
    ) -> None:
        if seal is not _QUERY_PREPARATION_SEAL or type(oms) is not OMS:
            raise OmsConflictError("OMS_QUERY_PREPARATION_ISSUER_REFUSED")
        prepared.check(oms._owner)  # noqa: SLF001 -- Exact native issuer, not a caller capability.
        object.__setattr__(self, "_oms", oms)
        object.__setattr__(self, "_writer", oms._owner)  # noqa: SLF001
        object.__setattr__(self, "_clock", oms._owner.clock)  # noqa: SLF001
        object.__setattr__(self, "_prepared", prepared)
        object.__setattr__(self, "_plans", plans)
        object.__setattr__(self, "_receptions", receptions)
        object.__setattr__(
            self, "_digest", _query_preparation_hash(prepared.data, plans, receptions)
        )
        object.__setattr__(self, "_seal", seal)

    def check(self, oms: OMS) -> None:
        if (
            type(self) is not NativeReconPreparation
            or self._seal is not _QUERY_PREPARATION_SEAL
            or self._oms is not oms
            or type(oms) is not OMS
            or oms._owner is not self._writer  # noqa: SLF001
            or oms._journal.owner is not self._writer  # noqa: SLF001
            or self._writer.clock is not self._clock
        ):
            raise OmsConflictError("OMS_QUERY_PREPARATION_OWNER_CHANGED")
        self._prepared.check(self._writer)
        if self._digest != _query_preparation_hash(
            self._prepared.data, self._plans, self._receptions
        ):
            raise OmsConflictError("OMS_QUERY_PREPARATION_DATA_CHANGED")

    @property
    def prepared(self) -> PreparedReconPublication:
        self.check(self._oms)
        return self._prepared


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
        query_effects = _durable_query_fill_effects(
            writer, self._owner, request, previous, existing
        )
        effects = (
            _durable_fill_effects(writer, request, previous, existing)
            if query_effects is None
            else query_effects
        )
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

    def prepare_reconciliation(
        self,
        financial_before: str,
        local: ReconLocalState,
        read: ReadSet,
        policy: ReconPolicy,
        verdicts: ReconVerdicts,
        orders: tuple[ReconOrderData, ...],
        receptions: tuple[NativeQueryFillReception, ...],
    ) -> NativeReconPreparation:
        """Prepare real reservation-bound normal QUERY effects, never a pass capability."""
        timeout = self._read_budget()
        self.verify_native_owner(wait_timeout_ms=timeout)
        original = self._owner

        def inspect(
            writer: WriterConnection,
        ) -> tuple[ReconPublicationData, tuple[_QueryPlan | _SystemQueryPlan, ...]]:
            return self._query_data_pending(
                writer, financial_before, local, read, policy, verdicts, orders, receptions
            )

        wait = None if get_ident() == original._owner else timeout  # noqa: SLF001 -- Actual retained Writer identity, not a supplied Task flag.
        data, plans = (
            original.call(inspect) if wait is None else original.call(inspect, wait_timeout_ms=wait)
        )
        self.verify_native_owner(wait_timeout_ms=timeout)
        if self._owner is not original:
            raise OmsConflictError("OMS_QUERY_ORIGINAL_WRITER_CHANGED")
        return NativeReconPreparation(
            self,
            _issue_prepared_recon(original, data),
            plans,
            receptions,
            seal=_QUERY_PREPARATION_SEAL,
        )

    def _query_data_pending(  # noqa: C901, PLR0912, PLR0913, PLR0915, PLR0917 -- Keep the complete native batch fence before any effect.
        self,
        writer: WriterConnection,
        financial_before: str,
        local: ReconLocalState,
        read: ReadSet,
        policy: ReconPolicy,
        verdicts: ReconVerdicts,
        orders: tuple[ReconOrderData, ...],
        receptions: tuple[NativeQueryFillReception, ...],
    ) -> tuple[ReconPublicationData, tuple[_QueryPlan | _SystemQueryPlan, ...]]:
        self._query_writer(writer)
        if (
            type(local) is not ReconLocalState
            or type(read) is not ReadSet
            or type(policy) is not ReconPolicy
            or type(verdicts) is not ReconVerdicts
            or type(orders) is not tuple
            or any(type(row) is not ReconOrderData for row in orders)
            or read.book is not RiskBook.LIVE
        ):
            raise OmsConflictError("OMS_QUERY_COMPLETE_NATIVE_DATA_REQUIRED")
        selected: list[tuple[OrderRecord, OrderRecord, OrderEvidence]] = []
        compared = compare(local, read, policy, order_evidence=selected)
        if compared != verdicts or tuple(selected) != tuple(
            (change.before, change.after, change.evidence) for change in orders
        ):
            raise OmsConflictError("OMS_SELECTED_QUERY_EVIDENCE_CHANGED")
        machine = self._machine_owner()
        if machine is None or machine.boot_id != read.boot_id:
            raise OmsConflictError("OMS_QUERY_NATIVE_MACHINE_REQUIRED")
        current = RiskPublicationRepository(self._owner)._verified(writer)  # noqa: SLF001 -- Original native financial verifier before any mutation.
        if current is None or current.row.sha256 != financial_before:
            raise OmsConflictError("OMS_QUERY_FINANCIAL_PARENT_CHANGED")
        ledger = current.head.ledger
        captured = _query_captured_fills(read, receptions)
        plans: list[_QueryPlan | _SystemQueryPlan] = []
        events: list[ReconLifecycleData] = []
        matched: set[tuple[object, ...]] = set()
        for change in orders:
            if change.key.purpose is not DispatchPurpose.PRIMARY:
                system = self._system_query_data_pending(writer, local, read, change, captured)
                plans.append(system)
                matched.update(_query_fill_key(item.fill) for item in system.fills)
                continue
            if (
                change.key.purpose is not DispatchPurpose.PRIMARY  # type: ignore[redundant-expr]  # Retain original PRIMARY guard.
                or change.before not in local.orders
                or change.evidence.observed_mono_ns != read.observed_mono_ns
                or machine.current_pending(writer, change.key) != change.before
            ):
                raise OmsConflictError("OMS_QUERY_NATIVE_PREDECESSOR_CHANGED")
            previous = self._current(writer, change.key, change.before)
            if not _matches(previous, change.before, change.key):
                raise OmsConflictError("OMS_QUERY_NATIVE_PREDECESSOR_CHANGED")
            physical, item, reservation_id = _reservation(
                writer, change.key, change.before, previous
            )
            if physical != current.head.ledger or item.conflicts:
                raise OmsConflictError("OMS_QUERY_NATIVE_RESERVATION_CHANGED")
            known = _query_known_fills(writer, self._owner, previous)
            if sum((Fraction(row.qty) for row in known), Fraction(0)) != Fraction(
                change.before.cumulative_quantity
            ) or item.known_filled_units != Fraction(change.before.cumulative_quantity):
                raise OmsConflictError("OMS_QUERY_NATIVE_FILL_HISTORY_REQUIRED")
            updated, effects = apply_evidence(change.before, change.evidence)
            if updated != change.after:
                raise OmsConflictError("OMS_QUERY_NATIVE_TRANSITION_CHANGED")
            fills: list[_QueryFill] = []
            for seen in captured:
                if seen.fill.client_id != change.before.client_id:
                    continue
                proposed = _query_fill_row(seen.fill, item, change, 0)
                existing = _existing_fill(writer, self._owner, previous, seen.fill.trade_id)
                if existing is not None and not _same_fill(existing, proposed):
                    raise OmsConflictError("OMS_QUERY_FILL_ID_CONFLICT")
                fills.append(_QueryFill(seen.fill, seen.reception, existing))
                matched.add(_query_fill_key(seen.fill))
            fresh = tuple(row for row in fills if row.existing is None)
            delta = Fraction(updated.cumulative_quantity) - Fraction(
                change.before.cumulative_quantity
            )
            if delta != sum((Fraction(row.fill.quantity) for row in fresh), Fraction(0)):
                raise OmsConflictError("OMS_QUERY_UNIQUE_NATIVE_FILLS_REQUIRED")
            ledger, steps = _query_lifecycle(ledger, item, reservation_id, change, fresh)
            events.extend(steps)
            plans.append(
                _QueryPlan(change, previous, reservation_id, item, tuple(fills), known, effects)
            )
        for seen in captured:
            if seen.fill.ownership is Ownership.OWN and _query_fill_key(seen.fill) not in matched:
                found = load_row(
                    writer,
                    FillRow,
                    (
                        seen.fill.scope.venue_id.value,
                        seen.fill.key.segment.value,
                        seen.fill.key.symbol,
                        seen.fill.trade_id,
                    ),
                    self._owner.clock,
                )
                if found is None or not _query_same_observation(found, seen.fill):
                    raise OmsConflictError("OMS_QUERY_FILL_ORDER_REQUIRED")
        data = ReconPublicationData(
            financial_before,
            local,
            read,
            policy,
            verdicts,
            orders,
            tuple(row.fill for row in captured),
            current.head.ledger,
            ledger,
            tuple(events),
        )
        return data, tuple(plans)

    def _system_query_data_pending(
        self,
        writer: WriterConnection,
        local: ReconLocalState,
        read: ReadSet,
        change: ReconOrderData,
        captured: tuple[_QueryFill, ...],
    ) -> _SystemQueryPlan:
        self._query_writer(writer)
        snapshots = system_orders_for(self._journal)
        dispatch = load_row(writer, DispatchRow, (key_text(change.key),), self._owner.clock)
        if snapshots is None or dispatch is None:
            raise OmsConflictError("OMS_SYSTEM_ORIGINAL_SNAPSHOT_REQUIRED")
        record = DispatchRecord.from_body(loads_strict(dispatch.record_json.encode("ascii")))
        if (
            record.key != change.key
            or record.tx2_boot_id != read.boot_id
            or change.before not in local.orders
            or change.evidence.observed_mono_ns != read.observed_mono_ns
            or snapshots.current_pending(writer, record) != change.before
        ):
            raise OmsConflictError("OMS_SYSTEM_NATIVE_PREDECESSOR_CHANGED")
        result = change.evidence.result
        observed = None if result is None else result.snapshot
        if observed is not None and (
            type(observed) is not VenueOrder
            or observed.side is not record.side
            or observed.quantity != record.quantity
            or observed.reduce_only is not True
        ):
            raise OmsConflictError("OMS_SYSTEM_QUERY_REDUCING_ORDER_CHANGED")
        previous = self._current(writer, change.key, change.before)
        if not _matches(previous, change.before, change.key) or previous.reservation_id is not None:
            raise OmsConflictError("OMS_SYSTEM_ORDER_IDENTITY_CHANGED")
        known = _query_known_fills(writer, self._owner, previous)
        if sum((Fraction(row.qty) for row in known), Fraction(0)) != Fraction(
            change.before.cumulative_quantity
        ):
            raise OmsConflictError("OMS_SYSTEM_FILL_HISTORY_REQUIRED")
        updated, effects = apply_evidence(change.before, change.evidence)
        if updated != change.after:
            raise OmsConflictError("OMS_SYSTEM_NATIVE_TRANSITION_CHANGED")
        fills: list[_QueryFill] = []
        for seen in captured:
            if seen.fill.client_id != change.before.client_id:
                continue
            proposed = _system_query_fill_row(seen.fill, record, change, 0)
            existing = _existing_fill(writer, self._owner, previous, seen.fill.trade_id)
            if existing is not None and not _same_fill(existing, proposed):
                raise OmsConflictError("OMS_SYSTEM_FILL_ID_CONFLICT")
            fills.append(_QueryFill(seen.fill, seen.reception, existing))
        fresh = tuple(row for row in fills if row.existing is None)
        delta = Fraction(updated.cumulative_quantity) - Fraction(change.before.cumulative_quantity)
        if delta != sum((Fraction(row.fill.quantity) for row in fresh), Fraction(0)):
            raise OmsConflictError("OMS_SYSTEM_UNIQUE_NATIVE_FILLS_REQUIRED")
        # No entry reservation is created, borrowed, filled or released here.
        return _SystemQueryPlan(change, previous, record, tuple(fills), known, effects)

    def _query_writer(self, writer: WriterConnection) -> None:
        if (
            type(self) is not OMS
            or type(self._owner) is not WriterThread
            or get_ident() != self._owner._owner  # noqa: SLF001 -- Original native Writer turn only.
            or self._owner._writer is not writer  # noqa: SLF001 -- No fake connection or caller transaction flag.
            or self._journal.owner is not self._owner
        ):
            raise OmsConflictError("OMS_QUERY_ACTUAL_WRITER_REQUIRED")
        require_full(writer)

    def reconciliation_pending(
        self,
        writer: WriterConnection,
        before: str,
        candidates: tuple[bytes, ...],
        prepared: NativeReconPreparation,
    ) -> None:
        """Apply native OMS SQL inside Source's SAME FULL; never open or commit a transaction.

        Source completes financial candidates, then calls the SAME original
        _advance_machine for each order before its final marker. No machine or
        financial verifier can observe the intermediate materialized ledger.
        """
        self._query_writer(writer)
        if not writer.transaction_active or type(prepared) is not NativeReconPreparation:
            raise OmsConflictError("OMS_QUERY_EXISTING_FULL_TRANSACTION_REQUIRED")
        prepared.check(self)
        data = prepared.prepared.data
        if (
            before != data.financial_before
            or type(candidates) is not tuple
            or any(type(raw) is not bytes for raw in candidates)
            or len(candidates) != len(data.lifecycle)
        ):
            raise OmsConflictError("OMS_QUERY_FINANCIAL_CHAIN_CHANGED")
        actual, plans = self._query_data_pending(
            writer,
            before,
            data.local,
            data.read,
            data.policy,
            data.verdicts,
            data.orders,
            prepared._receptions,  # noqa: SLF001 -- Same sealed native preparation, not reconstructed pass authority.
        )
        if _query_preparation_hash(actual, plans, prepared._receptions) != prepared._digest:  # noqa: SLF001
            raise OmsConflictError("OMS_QUERY_PREPARED_NATIVE_ROWS_CHANGED")
        # Every original native anchor was validated above, before any ledger
        # effect. The same single Writer cannot interleave another callback.
        for plan in plans:
            if isinstance(plan, _SystemQueryPlan):
                self._system_query_order_pending(writer, plan)
            else:
                self._query_order_pending(writer, plan)
        if data.ledger_after != data.ledger_before:
            keep_pending(writer, self._owner, data.ledger_after, data.ledger_before.revision)

    def _system_query_order_pending(self, writer: WriterConnection, plan: _SystemQueryPlan) -> None:
        change, previous = plan.change, plan.previous
        snapshots = system_orders_for(self._journal)
        if snapshots is None:
            raise OmsConflictError("OMS_SYSTEM_ORIGINAL_SNAPSHOT_REQUIRED")
        duplicate = self._journal.note_pending(writer, change.key, change.evidence)
        fresh = tuple(item for item in plan.fills if item.existing is None)
        if duplicate:
            if fresh or not _matches(previous, change.after, change.key):
                raise OmsConflictError("OMS_SYSTEM_DUPLICATE_STATE_CHANGED")
            return
        row = _query_order_row(previous, change, now(self._owner.clock))
        context = AuditContext(previous.origin, "execution.oms.system_query", previous.book)
        for item in fresh:
            fill_row = _system_query_fill_row(
                item.fill, plan.record, change, now(self._owner.clock)
            )
            payload = {
                **_fill_payload(fill_row),
                "dispatch_key": key_text(change.key),
                "effects": _effects_data(plan.effects),
                "order": _state_payload(row, previous),
                "query_event_id": _query_cause(change),
                "query_evidence_json": note_payload(change.key, change.evidence).decode("ascii"),
                "reception": _query_reception_payload(item.reception, item.fill),
            }
            sequence = (
                AuditLog(writer, self._owner.clock)
                .append_pending("OMS_SYSTEM_QUERY_FILL_RECORDED", payload, context)
                .sequence
            )
            insert_pending(writer, fill_row, sequence)
            outbox_pending(
                writer,
                self._owner.clock,
                context,
                "ORDER_FILLED" if change.after.state is OrderState.FILLED else "ORDER_PARTIAL_FILL",
                payload,
                sequence,
            )
        replace_pending(
            writer, row, previous, self._owner.clock, context, "OMS_SYSTEM_QUERY_ORDER_RECONCILED"
        )
        if (
            snapshots.query_pending(writer, plan.record, change.before, change.evidence)
            != change.after
        ):
            raise OmsConflictError("OMS_SYSTEM_QUERY_SNAPSHOT_CHANGED")
        # Retain every original reducer effect, including UNKNOWN/ADOPT/VERIFY,
        # for the actual Source/Cover consumer. No synthetic PROTECT_FILL pair.
        payload = {
            "dispatch_key": key_text(change.key),
            "cause_event_id": _query_cause(change),
            "effects": _effects_data(plan.effects),
            "order": _state_payload(row, previous),
        }
        sequence = (
            AuditLog(writer, self._owner.clock)
            .append_pending("OMS_SYSTEM_QUERY_EFFECTS", payload, context)
            .sequence
        )
        outbox_pending(
            writer, self._owner.clock, context, "SYSTEM_ORDER_EFFECTS", payload, sequence
        )
        if change.after.state is OrderState.FILLED:
            self._journal.close_pending(
                writer,
                change.key,
                state="OUTCOME",
                outcome_class=None,
                exchange_id=change.after.order_id,
            )
        elif change.after.state in {
            OrderState.CANCELED,
            OrderState.REJECTED,
            OrderState.EXPIRED,
            OrderState.UNKNOWN,
        }:
            kind = _order_outcome_kind(change.after, plan.effects)
            _close_dispatch(self._journal, writer, change.key, change.evidence, change.after, kind)

    def _query_order_pending(self, writer: WriterConnection, plan: _QueryPlan) -> None:
        change, previous = plan.change, plan.previous
        duplicate = self._journal.note_pending(writer, change.key, change.evidence)
        fresh = tuple(item for item in plan.fills if item.existing is None)
        if duplicate:
            if fresh or not _matches(previous, change.after, change.key):
                raise OmsConflictError("OMS_QUERY_DUPLICATE_STATE_CHANGED")
            return
        row = _query_order_row(previous, change, now(self._owner.clock))
        context = AuditContext(previous.origin, "execution.oms.query", previous.book)
        for item in fresh:
            fill_row = _query_fill_row_for_plan(item.fill, plan, now(self._owner.clock))
            effects = (
                OrderEffect(EffectKind.PROTECT_FILL, fill_row.qty),
                OrderEffect(EffectKind.VERIFY_ORDER),
            )
            payload = {
                **_fill_payload(fill_row),
                "dispatch_key": key_text(change.key),
                "effects": _effects_data(effects),
                "order": _state_payload(row, previous),
                "query_event_id": _query_cause(change),
                "query_evidence_json": note_payload(change.key, change.evidence).decode("ascii"),
                "reception": _query_reception_payload(item.reception, item.fill),
            }
            seq = (
                AuditLog(writer, self._owner.clock)
                .append_pending("OMS_QUERY_FILL_RECORDED", payload, context)
                .sequence
            )
            insert_pending(writer, fill_row, seq)
            outbox_pending(
                writer,
                self._owner.clock,
                context,
                "ORDER_FILLED" if change.after.state is OrderState.FILLED else "ORDER_PARTIAL_FILL",
                payload,
                seq,
            )
        action = (
            "OMS_ORDER_ACKNOWLEDGED"
            if change.after.state is OrderState.ACKED
            else "OMS_QUERY_ORDER_RECONCILED"
        )
        seq = replace_pending(writer, row, previous, self._owner.clock, context, action)
        if change.after.state is OrderState.ACKED:
            outbox_pending(
                writer,
                self._owner.clock,
                context,
                "ORDER_SUBMITTED",
                _state_payload(row, previous),
                seq,
            )
        if change.after.state is OrderState.FILLED:
            self._journal.close_pending(
                writer,
                change.key,
                state="OUTCOME",
                outcome_class=None,
                exchange_id=change.after.order_id,
            )
        elif change.after.state in {
            OrderState.CANCELED,
            OrderState.REJECTED,
            OrderState.EXPIRED,
            OrderState.UNKNOWN,
        }:
            kind = _order_outcome_kind(change.after, plan.effects)
            _close_dispatch(self._journal, writer, change.key, change.evidence, change.after, kind)
            payload = {
                "dispatch_key": key_text(change.key),
                "cause_event_id": _query_cause(change),
                "kind": kind.value,
                "effects": _effects_data(plan.effects),
                "order": _state_payload(row, previous),
            }
            seq = (
                AuditLog(writer, self._owner.clock)
                .append_pending("OMS_QUERY_OUTCOME_RECORDED", payload, context)
                .sequence
            )
            outbox_pending(writer, self._owner.clock, context, kind.value, payload, seq)


def _durable_query_fill_effects(
    writer: WriterConnection,
    owner: WriterThread,
    request: _FillRequest,
    previous: OrderRow,
    fill_row: FillRow,
) -> tuple[OrderEffect, ...] | None:
    """A later STREAM duplicate may retain a genuine QUERY fill, never new effects.

    The unchanged STREAM fact/identity checks run before this branch. Its audit,
    outbox, original QUERY note and separate fill reception must all agree.
    """
    references = writer.query(
        "SELECT audit_seq FROM fill WHERE venue_id=? AND venue=? AND symbol=? AND trade_id=?",
        (fill_row.venue_id.value, fill_row.venue.value, fill_row.symbol, fill_row.trade_id),
    )
    if len(references) != 1 or type(references[0][0]) is not int:
        raise OmsConflictError("OMS_QUERY_DUPLICATE_AUDIT_REFERENCE_CHANGED")
    audit_sequence = references[0][0]
    action = writer.query("SELECT action FROM audit_log WHERE seq=?", (audit_sequence,))
    if action != [("OMS_QUERY_FILL_RECORDED",)]:
        return None
    payload = AuditLog(writer, owner.clock).payload(audit_sequence)
    if set(payload) != {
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
    }:
        raise OmsConflictError("OMS_QUERY_DUPLICATE_CAUSAL_PAYLOAD_CHANGED")
    query = _query_recorded_evidence(writer, owner, request.key, payload)
    reception = payload["reception"]
    if type(reception) is not dict:
        raise OmsConflictError("OMS_QUERY_DUPLICATE_RECEPTION_CHANGED")
    observed = _query_recorded_reception(reception, query)
    if not _query_same_observation(fill_row, observed):
        raise OmsConflictError("OMS_QUERY_DUPLICATE_FILL_CHANGED")
    state = payload["order"]
    if type(state) is not dict or set(state) != {
        "table",
        "key",
        "after",
        "effect_hash",
        "before_hash",
    }:
        raise OmsConflictError("OMS_QUERY_DUPLICATE_STATE_CHANGED")
    after = state["after"]
    if type(after) is not dict or (
        state["table"] != "order"
        or state["key"] != [previous.client_id]
        or state["effect_hash"] != content_hash(after)
        or any(
            after.get(name) != plain(getattr(previous, name))
            for name in (
                "client_id",
                "intent_id",
                "book",
                "venue_id",
                "venue",
                "symbol",
                "family",
                "qty",
                "side",
            )
        )
    ):
        raise OmsConflictError("OMS_QUERY_DUPLICATE_STATE_CHANGED")
    effects = (
        OrderEffect(EffectKind.PROTECT_FILL, fill_row.qty),
        OrderEffect(EffectKind.VERIFY_ORDER),
    )
    expected = {
        **_fill_payload(fill_row),
        "dispatch_key": key_text(request.key),
        "effects": _effects_data(effects),
        "order": state,
        "query_event_id": payload["query_event_id"],
        "query_evidence_json": payload["query_evidence_json"],
        "reception": reception,
    }
    sequences = writer.query("SELECT seq FROM event_outbox WHERE audit_seq=?", (audit_sequence,))
    if payload != plain_object(expected) or len(sequences) != 1 or type(sequences[0][0]) is not int:
        raise OmsConflictError("OMS_QUERY_DUPLICATE_EFFECTS_CHANGED")
    sequence = sequences[0][0]
    events = read_events(writer, after=sequence - 1, limit=1)
    if (
        len(events) != 1
        or events[0].sequence != sequence
        or events[0].payload != payload
        or events[0].kind
        != (
            "ORDER_FILLED"
            if after.get("state") == OrderState.FILLED.value
            else "ORDER_PARTIAL_FILL"
        )
    ):
        raise OmsConflictError("OMS_QUERY_DUPLICATE_EFFECTS_CHANGED")
    return effects


def _query_recorded_evidence(
    writer: WriterConnection, owner: WriterThread, key: DispatchKey, payload: Mapping[str, object]
) -> OrderEvidence:
    encoded, cause = payload.get("query_evidence_json"), payload.get("query_event_id")
    if type(encoded) is not str or type(cause) is not str:
        raise OmsConflictError("OMS_QUERY_DUPLICATE_EVIDENCE_CHANGED")
    row = load_row(writer, OrderEventRow, (cause,), owner.clock)
    if (
        row is None
        or row.source != EvidenceSource.QUERY.value
        or row.evidence_json != encoded
        or row.event_kind != "OrderEvidence"
    ):
        raise OmsConflictError("OMS_QUERY_DUPLICATE_EVIDENCE_CHANGED")
    document = loads_strict(encoded.encode("ascii"))
    if type(document) is not dict or set(document) != {"key", "evidence"}:
        raise OmsConflictError("OMS_QUERY_DUPLICATE_EVIDENCE_CHANGED")
    evidence = TypeAdapter(OrderEvidence).validate_json(
        canonical_bytes(document["evidence"]), strict=True
    )
    if (
        evidence.source is not EvidenceSource.QUERY
        or note_payload(key, evidence) != encoded.encode("ascii")
        or content_hash({"dk": key_text(key), "evidence": document}) != cause
    ):
        raise OmsConflictError("OMS_QUERY_DUPLICATE_EVIDENCE_CHANGED")
    return evidence


def _query_recorded_reception(payload: Mapping[str, object], query: OrderEvidence) -> VenueFill:
    if set(payload) != {
        "format",
        "book",
        "venue_id",
        "segment",
        "boot_id",
        "received_mono_ns",
        "result_sha256",
        "fill_json",
    }:
        raise OmsConflictError("OMS_QUERY_DUPLICATE_RECEPTION_CHANGED")
    body, received, boot, digest = (
        payload["fill_json"],
        payload["received_mono_ns"],
        payload["boot_id"],
        payload["result_sha256"],
    )
    if (
        payload["format"] != "trader.native-query-fill-observation.v1"
        or type(body) is not str
        or type(received) is not int
        or not 0 <= received <= query.observed_mono_ns
        or type(boot) is not str
        or not boot
        or type(digest) is not str
        or len(digest) != _QUERY_SHA256_LEN
        or any(c not in "0123456789abcdef" for c in digest)
    ):
        raise OmsConflictError("OMS_QUERY_DUPLICATE_RECEPTION_CHANGED")
    fill = TypeAdapter(VenueFill).validate_json(body, strict=True)
    result = query.result
    if (
        canonical_bytes(loads_strict(TypeAdapter(VenueFill).dump_json(fill))).decode("ascii")
        != body
        or (payload["book"], payload["venue_id"], payload["segment"])
        != (fill.scope.book.value, fill.scope.venue_id.value, fill.scope.segment.value)
        or fill.scope != query.scope
        or fill.key != query.key
        or fill.client_id != query.client_id
        or result is None
        or result.snapshot is None
        or result.snapshot.order_id != fill.order_id
    ):
        raise OmsConflictError("OMS_QUERY_DUPLICATE_RECEPTION_CHANGED")
    return fill


def _query_preparation_hash(
    data: ReconPublicationData,
    plans: tuple[_QueryPlan | _SystemQueryPlan, ...],
    receptions: tuple[NativeQueryFillReception, ...],
) -> str:
    return content_hash(
        {
            "data": loads_strict(
                TypeAdapter(ReconPublicationData).dump_json(data, warnings="error")
            ),
            "receptions": loads_strict(
                TypeAdapter(tuple[NativeQueryFillReception, ...]).dump_json(
                    receptions, warnings="error"
                )
            ),
            "plans": loads_strict(
                TypeAdapter(tuple[_QueryPlan | _SystemQueryPlan, ...]).dump_json(
                    plans, warnings="error"
                )
            ),
        }
    )


def _query_fill_key(fill: VenueFill) -> tuple[object, ...]:
    return fill.scope, fill.key, fill.trade_id


def _query_captured_fills(  # noqa: C901 -- Keep original response identity, completeness and earliest reception together.
    read: ReadSet, receptions: tuple[NativeQueryFillReception, ...]
) -> tuple[_QueryFill, ...]:
    if type(receptions) is not tuple:
        raise OmsConflictError("OMS_QUERY_ORIGINAL_RECEPTIONS_REQUIRED")
    found: dict[tuple[object, ...], _QueryFill] = {}
    for receipt in receptions:
        if (
            type(receipt) is not NativeQueryFillReception
            or receipt.boot_id != read.boot_id
            or type(receipt.received_mono_ns) is not int
            or not 0 <= receipt.received_mono_ns <= read.observed_mono_ns
            or type(receipt.result_sha256) is not str
            or len(receipt.result_sha256) != _QUERY_SHA256_LEN
            or any(c not in "0123456789abcdef" for c in receipt.result_sha256)
            or type(receipt.fills) is not tuple
        ):
            raise OmsConflictError("OMS_QUERY_ORIGINAL_RECEPTION_CHANGED")
        packet = read.segment(receipt.scope)
        if (
            packet is None
            or packet.fills is None
            or not packet.fills.complete
            or not packet.fills.result.outcome.data_trustworthy
            or packet.fills.result.snapshot is None
        ):
            raise OmsConflictError("OMS_QUERY_COMPLETE_FILL_READ_REQUIRED")
        for fill in receipt.fills:
            if (
                type(fill) is not VenueFill
                or fill.scope != receipt.scope
                or fill not in packet.fills.result.snapshot
            ):
                raise OmsConflictError("OMS_QUERY_CAPTURED_FILL_CHANGED")
            checked = VenueFill.model_validate(fill, strict=True)
            identity = _query_fill_key(checked)
            prior = found.get(identity)
            if prior is not None and prior.fill != checked:
                raise OmsConflictError("OMS_QUERY_CAPTURED_FILL_ID_CONFLICT")
            if prior is None or receipt.received_mono_ns < prior.reception.received_mono_ns:
                found[identity] = _QueryFill(checked, receipt, None)
    for packet in read.segments:
        captured = packet.fills
        if captured is not None and captured.complete and captured.result.snapshot is not None:
            for fill in captured.result.snapshot:
                if type(fill) is not VenueFill or _query_fill_key(fill) not in found:
                    raise OmsConflictError("OMS_QUERY_FILL_RECEPTION_MISSING")
    return tuple(found.values())


def _query_known_fills(
    writer: WriterConnection, owner: WriterThread, previous: OrderRow
) -> tuple[FillRow, ...]:
    rows: list[FillRow] = []
    for (trade_id,) in writer.query(
        "SELECT trade_id FROM fill WHERE book=? AND venue_id=? AND venue=? "
        "AND symbol=? AND client_id=? ORDER BY trade_id",
        (
            previous.book.value,
            previous.venue_id.value,
            previous.venue.value,
            previous.symbol,
            previous.client_id,
        ),
    ):
        if type(trade_id) is not str:
            raise OmsConflictError("OMS_QUERY_NATIVE_FILL_HISTORY_CHANGED")
        row = _existing_fill(writer, owner, previous, trade_id)
        if row is None or row.book is not previous.book or row.client_id != previous.client_id:
            raise OmsConflictError("OMS_QUERY_NATIVE_FILL_HISTORY_CHANGED")
        rows.append(row)
    return tuple(rows)


def _system_query_fill_row(
    fill: VenueFill, record: DispatchRecord, change: ReconOrderData, timestamp: int
) -> FillRow:
    if (
        type(fill) is not VenueFill
        or fill.scope != record.scope
        or fill.key != record.instrument
        or fill.client_id != record.client_id
        or fill.order_id != change.after.order_id
        or fill.side is not record.side
        or fill.ownership is not Ownership.OWN
        or record.trade_id is None
        or not record.reduce_only
    ):
        raise OmsConflictError("OMS_SYSTEM_FILL_NATIVE_IDENTITY_CHANGED")
    return FillRow(
        book=record.scope.book,
        venue_id=record.scope.venue_id,
        venue=record.instrument.segment,
        symbol=record.instrument.symbol,
        trade_id=fill.trade_id,
        order_id=fill.order_id,
        client_id=fill.client_id,
        trade_ref=record.trade_id,
        side=fill.side.value,
        qty=fill.quantity,
        price=fill.price,
        commission=fill.commission,
        commission_asset=fill.commission_asset,
        realized_pnl=fill.realized_pnl,
        event_time_ms=fill.event_time_ms,
        ownership=Ownership.OWN.value,
        ts_utc_ns=timestamp,
    )


def _query_fill_row(
    fill: VenueFill, item: ReservationItem, change: ReconOrderData, timestamp: int
) -> FillRow:
    original = item.spec.original
    before, after = change.before, change.after
    side = Side.BUY if original.direction is PositionDirection.LONG else Side.SELL
    if (
        type(fill) is not VenueFill
        or fill.scope != before.scope
        or fill.key != before.key
        or fill.client_id != before.client_id
        or fill.order_id != after.order_id
        or fill.side is not side
        or fill.ownership is not Ownership.OWN
    ):
        raise OmsConflictError("OMS_QUERY_FILL_NATIVE_IDENTITY_CHANGED")
    return FillRow(
        book=before.scope.book,
        venue_id=before.scope.venue_id,
        venue=before.key.segment,
        symbol=before.key.symbol,
        trade_id=fill.trade_id,
        order_id=fill.order_id,
        client_id=before.client_id,
        trade_ref=original.trade_ref,
        side=fill.side.value,
        qty=fill.quantity,
        price=fill.price,
        commission=fill.commission,
        commission_asset=fill.commission_asset,
        realized_pnl=fill.realized_pnl,
        event_time_ms=fill.event_time_ms,
        ownership=Ownership.OWN.value,
        ts_utc_ns=timestamp,
    )


def _query_fill_row_for_plan(fill: VenueFill, plan: _QueryPlan, timestamp: int) -> FillRow:
    return _query_fill_row(fill, plan.item, plan.change, timestamp)


def _query_same_observation(row: FillRow, fill: VenueFill) -> bool:
    return (
        row.book is fill.scope.book
        and row.venue_id is fill.scope.venue_id
        and row.venue is fill.key.segment
        and row.symbol == fill.key.symbol
        and row.trade_id == fill.trade_id
        and row.client_id == fill.client_id
        and row.order_id == fill.order_id
        and row.side == fill.side.value
        and row.qty == fill.quantity
        and row.price == fill.price
        and row.commission == fill.commission
        and row.commission_asset == fill.commission_asset
        and row.realized_pnl == fill.realized_pnl
        and row.event_time_ms == fill.event_time_ms
        and row.ownership == fill.ownership.value
    )


def _query_cause(change: ReconOrderData) -> str:
    return content_hash(
        {
            "dk": key_text(change.key),
            "evidence": loads_strict(note_payload(change.key, change.evidence)),
        }
    )


def _query_lifecycle(
    ledger: ReservationLedger,
    item: ReservationItem,
    reservation_id: str,
    change: ReconOrderData,
    fills: tuple[_QueryFill, ...],
) -> tuple[ReservationLedger, tuple[ReconLifecycleData, ...]]:
    binding = OrderBinding(
        change.before.scope.book,
        change.before.key,
        item.spec.original.trade_ref,
        change.before.client_id,
    )
    evidence_hash = content_hash(loads_strict(note_payload(change.key, change.evidence)))
    current = ledger
    events: list[ReconLifecycleData] = []
    for seen in fills:
        identity = content_hash(
            {
                "query": _query_cause(change),
                "fill": loads_strict(TypeAdapter(VenueFill).dump_json(seen.fill)),
            }
        )
        event = ReservationEvent(
            ReservationEventKind.FILL,
            identity,
            binding,
            Fraction(seen.fill.quantity),
            evidence_hash,
        )
        step = apply_reservation_fill(current, reservation_id, event)
        if step.duplicate or step.faults or not step.changed:
            raise OmsConflictError("OMS_QUERY_NATIVE_FILL_LIFECYCLE_REFUSED")
        current = step.ledger
        events.append(ReconLifecycleData(reservation_id, event))
    if change.after.state in {
        OrderState.FILLED,
        OrderState.CANCELED,
        OrderState.EXPIRED,
        OrderState.REJECTED,
        OrderState.UNKNOWN,
    }:
        unknown = change.after.state is OrderState.UNKNOWN
        event = ReservationEvent(
            ReservationEventKind.UNKNOWN if unknown else ReservationEventKind.TERMINAL,
            _query_cause(change),
            binding,
            None if unknown else Fraction(change.after.cumulative_quantity),
            evidence_hash,
        )
        step = (
            mark_unknown(current, reservation_id, event)
            if unknown
            else confirm_terminal(current, reservation_id, event)
        )
        if step.faults or (not step.duplicate and not step.changed):
            raise OmsConflictError("OMS_QUERY_NATIVE_OUTCOME_LIFECYCLE_REFUSED")
        if not step.duplicate:
            events.append(ReconLifecycleData(reservation_id, event))
        current = step.ledger
    return current, tuple(events)


def _query_order_row(previous: OrderRow, change: ReconOrderData, timestamp: int) -> OrderRow:
    row = _updated_row(previous, change.after, timestamp)
    observed = change.evidence.result
    snapshot = None if observed is None else observed.snapshot
    if type(snapshot) is not VenueOrder:
        raise OmsConflictError("OMS_QUERY_NATIVE_ORDER_SNAPSHOT_REQUIRED")
    values = dict(vars(row))
    if snapshot.average_price is not None:
        values["avg_price"] = snapshot.average_price
    if change.after.state in {
        OrderState.FILLED,
        OrderState.CANCELED,
        OrderState.EXPIRED,
        OrderState.REJECTED,
    }:
        values["terminal_unfilled_qty"] = change.after.quantity - change.after.cumulative_quantity
    return OrderRow.model_validate(values, strict=True)


def _query_reception_payload(
    receipt: NativeQueryFillReception, fill: VenueFill
) -> dict[str, object]:
    return {
        "format": "trader.native-query-fill-observation.v1",
        "book": receipt.scope.book.value,
        "venue_id": receipt.scope.venue_id.value,
        "segment": receipt.scope.segment.value,
        "boot_id": receipt.boot_id,
        "received_mono_ns": receipt.received_mono_ns,
        "result_sha256": receipt.result_sha256,
        "fill_json": canonical_bytes(loads_strict(TypeAdapter(VenueFill).dump_json(fill))).decode(
            "ascii"
        ),
    }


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
