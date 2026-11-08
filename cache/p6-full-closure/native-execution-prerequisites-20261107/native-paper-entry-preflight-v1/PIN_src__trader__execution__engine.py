"""P5 E11 ExecEngine: approved entry -> E2 plan -> stored request -> TX1 -> one dispatch -> OMS.

The engine only orders the steps. Every capability is an injected port that the service
composes (trader.sys.service): the risk admission with its native TX1 publication, the plan's
market facts, the clock-uncertainty reading, the actual journal (TX2 CAS), the keyless trade face
as VenueWrites, the OMS acknowledgement and the native O2/outcome publisher. It does no risk
arithmetic (the RiskGate is reached only through the admission port), no HTTP, signing or
credential work, and it persists nothing outside the Store/journal ports (P5 E11 "Must not").

One submit (P5 section 2 steps 3-7):
1. the per-instrument execution lock; an intent whose PRIMARY dispatch row already exists is a
   DUPLICATE and never reaches risk or the venue again (20 identical intents give 1 dispatch);
   then the preconditions under that lock, each refusal ending with no row: the manual symbol
   lock and one-way netting over the current ownership facts (intake.ownership_refusal:
   RISK.SYMBOL_LOCKED_MANUAL, RISK.POSITION_CONFLICT; facts that cannot be established give
   RISK.STATE_NOT_RESTORED), and the RiskGate recheck (H5-02): an intent the intake already
   answered is judged again through IntentIntake.recheck, and the RiskGate itself decides
   whether valid_until passed or the limit hash, kill state or position moved (it returns the
   identical prior when nothing moved). Only that rechecked approval may be dispatched. An
   intent the intake never answered is refused RISK.STATE_NOT_RESTORED before the admission:
   the engine never evaluates risk outside the intake (P5 E11 "Must not");
2. admission (risk prepare); a refusal ends with no row;
3. the E2 plan; its request is built ONCE by trader_domain.binance_write, the same builder the
   trade face uses, and its canonical bytes and SHA-256 become the row's stored request and
   gate_request_sha256 (PR20 review M1). The stored horizon is chosen so the dispatcher's send
   cutoff is exactly the caller's handoff deadline (P5 section 6 and AMENDMENT 5):
   horizon = deadline + exec.gate.write_timeout_ms + exec.recv_window_write_ms
   + the clock uncertainty cap + exec.acceptance_margin_ms;
4. native TX1 through the admission (risk publication, dispatch row and order row, one FULL
   transaction); the admission lease ends before any venue I/O;
5. dispatch(): the exclusive TX2 CAS, then one token-first write;
6. the outcome: NOT_SENT, or a refusal before TX2 on a row that is still CREATED, goes to the
   never-sent O2 publisher (REJECTED, reservation released); a SENT row that sent no byte, or an
   answer the E2 machine cannot settle, stays SENT for reconciliation (UNKNOWN_OUTCOME with the
   cid); a REST answer that the E2 machine settles is committed by the OMS (ACKED) or by the
   native outcome publisher (REJECTED/CANCELED/EXPIRED/UNKNOWN). Nothing is retried here.

TWAP (P5 E14, books in exec.twap.books only, composed through the optional ``twap`` port,
trader.execution.tools.TwapRunner): inside the admission, step 3 asks the port for a schedule
of the planned entry. With slices, the stored request is slice 0's (the same key, an
exec_plan.slice_request of the planned request) and the admission's TX1 commits it: the
admission reserves the whole approval once and slice 0's row is committed under it. The port's
SliceReservation then opens the schedule on the native risk ledger before slice 0 leaves (a
refused open sends nothing: slice 0 is settled never-sent) and commits every later slice row
under that SAME reservation, never above the approval; when the run ends (or raises) its END
releases the unsent remainder. Each later slice runs through ``dispatch_slice``: the SAME
stored-request helper, per-instrument lock, dispatcher, O2 and OMS steps and the SAME in-flight
flag that refuses ``resume``. A stored slice-0 row makes the intent a DUPLICATE, so a restart
never re-slices; ``resume`` hands the TWAP port its restart step (``TwapPort.restart``).
"""

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from functools import partial
from types import MethodType
from typing import Final, Protocol, cast, runtime_checkable

from trader.execution.dispatch import (
    AcceptanceBounds,
    AsyncDispatchClaim,
    DispatchBindingError,
    DispatchClaimHeldError,
    DispatchClaimPendingError,
    DispatchJournal,
    DispatchObservation,
    DispatchStage,
    dispatch,
    send_window,
)
from trader.execution.intake import (
    IntakeResult,
    IntentIntake,
    OccupiedInstruments,
    ownership_refusal,
)
from trader.execution.oms import OrderOutcomeTransition, OrderTransition
from trader.execution.system import (
    AsyncSystemLedger,
    SystemLedger,
    SystemReport,
    SystemStatus,
    SystemWrite,
)
from trader.store.repos.system_orders import _SYSTEM_DISPATCH_ISSUE, SystemDispatchEmitter
from trader_domain.binance_write import WriteBuildError, build_write_request, frame_sha256
from trader_domain.clock import NS_PER_MS, Clock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import OrderKind as JournalOrderKind
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord, JournalConflictError
from trader_domain.exec_machine import (
    EvidenceSource,
    LocalAction,
    LocalEvidence,
    OrderEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.exec_plan import PlanFacts, Refusal, TwapSlice, plan_dispatch
from trader_domain.guard_wire import GateEffect, GateEnvelope, GateOrigin, encode
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import NEW_TRADE_ACTIONS, TradeIntent
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.venue_models import (
    AlgoRequest,
    CancelRequest,
    OrderRequest,
    OrderStore,
    SettingRequest,
    VenueOrder,
    VenueResult,
)
from trader_domain.venue_ports import VenueWrites
from trader_domain.venue_write_binding import WriteOperation, WriteRow
from trader_domain.venues import InstrumentKey

_OUTCOME_STATES: Final = frozenset(
    {OrderState.REJECTED, OrderState.CANCELED, OrderState.EXPIRED, OrderState.UNKNOWN}
)


class ExecEngineError(ValueError):
    """A composition or native-data fault; never a venue outcome or an authority."""


@dataclass(frozen=True, slots=True)
class ExecTiming:
    """The service's explicit values, no defaults: exec.recv_window_write_ms (3000),
    exec.acceptance_margin_ms (1000), exec.gate.write_timeout_ms (6000) and the clock gate's
    uncertainty cap (proposed key time.max_uncertainty_ms, trader_domain.clock).

    The cap, not the momentary reading, enters the AcceptanceBounds: it bounds every
    uncertainty_at_sign the clock gate admits, so ONE bounds value serves the dispatcher and the
    face's durable-context reader for every dispatch (P5 section 6; PR20 review minor).
    """

    recv_window_write_ms: int
    acceptance_margin_ms: int
    gate_write_timeout_ms: int
    max_clock_uncertainty_ms: int

    def __post_init__(self) -> None:
        values = (
            self.recv_window_write_ms,
            self.acceptance_margin_ms,
            self.gate_write_timeout_ms,
            self.max_clock_uncertainty_ms,
        )
        if any(type(value) is not int or value < 0 for value in values):
            raise ExecEngineError("EXEC_TIMING_REFUSED")
        if self.recv_window_write_ms == 0 or self.gate_write_timeout_ms == 0:
            raise ExecEngineError("EXEC_TIMING_REFUSED")


def acceptance_bounds(timing: ExecTiming) -> AcceptanceBounds:
    """The dispatcher's and the context reader's ONE AcceptanceBounds."""
    if type(timing) is not ExecTiming:
        raise ExecEngineError("EXEC_TIMING_REFUSED")
    return AcceptanceBounds(
        clock_uncertainty_ns=timing.max_clock_uncertainty_ms * NS_PER_MS,
        acceptance_margin_ns=timing.acceptance_margin_ms * NS_PER_MS,
        gate_timeout_ns=timing.gate_write_timeout_ms * NS_PER_MS,
    )


def stored_horizon_ns(
    handoff_deadline_ns: int, timing: ExecTiming, bounds: AcceptanceBounds
) -> int:
    """The horizon whose send_window cutoff is exactly ``handoff_deadline_ns``."""
    if type(handoff_deadline_ns) is not int or handoff_deadline_ns < 0:
        raise ExecEngineError("EXEC_DEADLINE_REFUSED")
    return (
        handoff_deadline_ns
        + bounds.gate_timeout_ns
        + timing.recv_window_write_ms * NS_PER_MS
        + bounds.clock_uncertainty_ns
        + bounds.acceptance_margin_ns
    )


def request_id(key: DispatchKey) -> str:
    """The deterministic gate request id of one dispatch key (no randomness in execution)."""
    return f"{key.intent_id}.{key.purpose.value}.{key.attempt}.{key.slice}"


class ExecStatus(StrEnum):
    REFUSED = "REFUSED"
    DUPLICATE = "DUPLICATE"
    NOT_SENT = "NOT_SENT"
    UNKNOWN_OUTCOME = "UNKNOWN_OUTCOME"
    RECORDED = "RECORDED"


@dataclass(frozen=True, slots=True)
class ExecutionReport:
    """Verified state only: ``order_state`` is the committed OMS state, None when unknown.

    ``code`` is a RiskCode, never raw venue text or an HTTP status. UNKNOWN_OUTCOME carries
    the client id reconciliation will look up.
    """

    intent_id: str
    status: ExecStatus
    client_id: str | None = None
    order_state: OrderState | None = None
    code: RiskCode | None = None


class AdmittedEntry(Protocol):
    """One held risk admission: the sealed approval or the refusal, and its native TX1."""

    @property
    def approval(self) -> ApprovedOrderIntent | None: ...

    @property
    def refusal(self) -> RiskCode | None: ...

    def commit(self, record: DispatchRecord) -> RiskCode | None:
        """Native TX1 of this approval with its dispatch row; None once committed."""
        ...


class EntryAdmission(Protocol):
    def admit(self, intent: TradeIntent) -> AbstractAsyncContextManager[AdmittedEntry]: ...


class PlanInputs(Protocol):
    async def inputs(
        self, approved: ApprovedOrderIntent, key: DispatchKey, *, deadline_ns: int
    ) -> tuple[InstrumentRiskSpec, PlanFacts] | None:
        """Current instrument spec and market facts, or None when they are not fresh."""
        ...


@runtime_checkable
class PlanOriginObserver(Protocol):
    """Optional final-plan observation; it grants no admission or write authority."""

    def retain_dispatch(
        self,
        engine: "ExecEngine",
        approved: ApprovedOrderIntent,
        spec: InstrumentRiskSpec,
        facts: PlanFacts,
        request: OrderRequest,
        record: DispatchRecord,
    ) -> None: ...


class ClockUncertainty(Protocol):
    def uncertainty_ns(self) -> int | None:
        """The exchange-clock uncertainty now, or None when the clock is not trusted."""
        ...


class ExecJournal(DispatchJournal, Protocol):
    def dispatch_state(self, key: DispatchKey) -> str | None: ...

    def load_keys(self) -> tuple[DispatchKey, ...]: ...

    def record(self, key: DispatchKey) -> DispatchRecord | None: ...


class Occupancy(Protocol):
    def occupied(self, intent: TradeIntent) -> OccupiedInstruments:
        """Current native ownership facts; raises ValueError when they cannot be established."""
        ...


class OrderRecords(Protocol):
    def order(self, key: DispatchKey) -> OrderRecord | None: ...


class NativeOrderMachinePort(OrderRecords, AsyncDispatchClaim, Protocol):
    """Explicit service-owned TX1 DATA path; no admission or effect authority."""

    def commit(self, admitted: AdmittedEntry, record: DispatchRecord) -> RiskCode | None: ...
    def begin_recovery(self, engine: "ExecEngine") -> None: ...
    def end_recovery(self, engine: "ExecEngine") -> None: ...
    def owns_recovery(self, engine: "ExecEngine", record: DispatchRecord) -> bool: ...


@runtime_checkable
class AsyncNativeOrderMachinePort(NativeOrderMachinePort, Protocol):
    """An optional actual native TX1; shape alone grants no publication authority.

    The receiver binds the final record/origin to this admission's original Task,
    retains its physical job, and returns None only for a current owned FULL receipt.
    Before returning success it consumes that exact one-use receipt through its
    native commit guard on the same original Task. The engine never commits twice.
    """

    async def commit_async(
        self, admitted: AdmittedEntry, record: DispatchRecord, *, deadline_ns: int
    ) -> RiskCode | None: ...

    async def finish_recovery_async(self, engine: "ExecEngine") -> None:
        """Retire only this actor's original unsent schedules after its O2 scan.

        SENT and unknown work stay held. The receiver retains physical cleanup;
        returning or leaving the logical recovery lease never clears that debt.
        """
        ...


class OrderAcknowledger(Protocol):
    def acknowledge(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence
    ) -> OrderTransition: ...


class OutcomePublisher(Protocol):
    def outcome(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence
    ) -> OrderOutcomeTransition: ...


class AsyncSettlement(Protocol):
    """Explicit service-owned asynchronous native settlement, never dispatch authority."""

    def check_available(self) -> None: ...
    def enter_primary(self, engine: "ExecEngine") -> None: ...
    def enter_system(self, engine: "ExecEngine") -> None: ...
    def leave(self, engine: "ExecEngine") -> None: ...

    async def never_sent(self, record: DispatchRecord, observed_ns: int) -> OrderState: ...

    async def observed(
        self, record: DispatchRecord, evidence: OrderEvidence
    ) -> OrderState | None: ...


class NativeSystemRecovery(Protocol):
    """Explicit native journal primitives; legacy settlement supplies no recovery proof."""

    async def system_load_keys(self, engine: "ExecEngine") -> tuple[DispatchKey, ...]: ...

    async def system_record(
        self, engine: "ExecEngine", key: DispatchKey
    ) -> DispatchRecord | None: ...

    async def system_dispatch_state(
        self, engine: "ExecEngine", record: DispatchRecord
    ) -> str | None: ...

    async def system_never_sent(self, engine: "ExecEngine", record: DispatchRecord) -> None: ...


type _NativeSystemCalls = tuple[
    Callable[["ExecEngine"], Awaitable[tuple[DispatchKey, ...]]],
    Callable[["ExecEngine", DispatchKey], Awaitable[DispatchRecord | None]],
    Callable[["ExecEngine", DispatchRecord], Awaitable[str | None]],
    Callable[["ExecEngine", DispatchRecord], Awaitable[None]],
]


_SYSTEM_PURPOSES: Final = frozenset(
    {
        DispatchPurpose.PROTECT_STOP,
        DispatchPurpose.PROTECT_TP,
        DispatchPurpose.PROTECT_TRAIL,
        DispatchPurpose.CANCEL_ENTRY,
        DispatchPurpose.CLEANUP,
        DispatchPurpose.SETTING_MARGIN,
        DispatchPurpose.SETTING_LEVERAGE,
        DispatchPurpose.EMERGENCY,
        DispatchPurpose.OUTAGE_CLOSE,
        DispatchPurpose.KILL_FLATTEN,
        DispatchPurpose.LIQ_REDUCE,
        # P5 E13, N12 (RC-O11): reconciliation's reduce-only close of exactly an excess, role xsc.
        DispatchPurpose.EXCESS_CLOSE,
    }
)
_SETTING_PURPOSES: Final = {
    WriteOperation.LEVERAGE: DispatchPurpose.SETTING_LEVERAGE,
    WriteOperation.MARGIN_TYPE: DispatchPurpose.SETTING_MARGIN,
}


def _system_operation(request: SystemWrite) -> WriteOperation:
    """The one native verb of a system write; an entry (PRIMARY) never takes this path."""
    if type(request) is OrderRequest:
        operation = WriteOperation.ORDER_NEW
    elif type(request) is AlgoRequest:
        operation = WriteOperation.ALGO_NEW
    elif type(request) is CancelRequest:
        operation = (
            WriteOperation.ALGO_CANCEL
            if request.store is OrderStore.ALGO
            else WriteOperation.ORDER_CANCEL
        )
    elif type(request) is SettingRequest:
        operation = (
            WriteOperation.LEVERAGE if request.leverage is not None else WriteOperation.MARGIN_TYPE
        )
    else:
        raise ExecEngineError("EXEC_SYSTEM_WRITE_REQUIRED")
    purpose = request.dispatch_key.purpose
    if purpose is DispatchPurpose.PRIMARY:
        raise ExecEngineError("EXEC_SYSTEM_PRIMARY_REFUSED")
    if purpose not in _SYSTEM_PURPOSES:
        raise ExecEngineError("EXEC_SYSTEM_PURPOSE_REFUSED")
    setting = _SETTING_PURPOSES.get(operation)
    if (setting is not None) != (purpose in _SETTING_PURPOSES.values()) or (
        setting is not None and purpose is not setting
    ):
        raise ExecEngineError("EXEC_SYSTEM_PURPOSE_REFUSED")
    return operation


def _system_envelope(
    request: SystemWrite, envelope: GateEnvelope | None, origin: GateOrigin
) -> None:
    """A system placement only reduces; a setting declares SETTING; a cancel declares nothing."""
    if type(origin) is not GateOrigin:
        raise ExecEngineError("EXEC_SYSTEM_ORIGIN_REFUSED")
    if isinstance(request, OrderRequest | AlgoRequest):
        reducing = request.reduce_only or (
            isinstance(request, AlgoRequest) and request.close_position
        )
        if (
            not reducing
            or envelope is None
            or envelope != request.envelope
            or envelope.effect is not GateEffect.RISK_REDUCING
            or envelope.origin is not origin
        ):
            raise ExecEngineError("EXEC_SYSTEM_RISK_INCREASE_REFUSED")
    elif isinstance(request, SettingRequest):
        if envelope is None or envelope.effect is not GateEffect.SETTING:
            raise ExecEngineError("EXEC_SYSTEM_SETTING_ENVELOPE_REFUSED")
        if envelope.origin is not origin:
            raise ExecEngineError("EXEC_SYSTEM_ORIGIN_REFUSED")
    elif envelope is not None:
        raise ExecEngineError("EXEC_SYSTEM_CANCEL_ENVELOPE_REFUSED")


@dataclass(frozen=True, slots=True)
class _SystemBinding:
    family: ContractFamily
    envelope: GateEnvelope | None
    origin: GateOrigin
    trade_id: str | None
    safety_exit: bool


class SliceAdmission(Protocol):
    """One admitted schedule's hold on the native risk ledger (tools.SliceReservation)."""

    def open(self) -> RiskCode | None:
        """Slice 0's share under the admission's reservation, before slice 0 leaves."""
        ...

    def commit(self, record: DispatchRecord) -> RiskCode | None:
        """TX1 of one later slice row under its intent's reservation; None once committed."""
        ...

    def release(self, record: DispatchRecord, filled: Decimal) -> RiskCode | None:
        """The TERMINAL of one settled slice order of this schedule."""
        ...

    def end(self) -> RiskCode | None:
        """The schedule's END: its unsent remainder is released."""
        ...


@runtime_checkable
class AsyncSliceAdmission(SliceAdmission, Protocol):
    """Same schedule, original validation and physical native owner.

    Release/END are no-send bookkeeping. Their receiver captures the original
    registered report-wait budget once, not a renewed handoff deadline.
    """

    async def open_async(self, *, deadline_ns: int) -> RiskCode | None: ...

    async def commit_async(
        self, record: DispatchRecord, *, deadline_ns: int
    ) -> RiskCode | None: ...

    async def release_async(self, record: DispatchRecord, filled: Decimal) -> RiskCode | None: ...

    async def end_async(self) -> RiskCode | None: ...


class SliceSender(Protocol):
    async def dispatch_slice(
        self,
        approved: ApprovedOrderIntent,
        key: DispatchKey,
        quantity: Decimal,
        *,
        deadline_ns: int,
    ) -> ExecutionReport: ...


class TwapResult(Protocol):
    @property
    def report(self) -> ExecutionReport:
        """The whole schedule's verified report (the intent's answer to the caller)."""
        ...


class TwapPort(Protocol):
    """P5 E14 TWAP (trader.execution.tools.TwapRunner); the engine branches to it inside its
    admission and sends every slice itself."""

    def applies(self, approved: ApprovedOrderIntent) -> bool:
        """True only for a book in exec.twap.books (never LIVE)."""
        ...

    async def schedule(
        self,
        approved: ApprovedOrderIntent,
        spec: InstrumentRiskSpec,
        facts: PlanFacts,
        *,
        deadline_ns: int,
    ) -> tuple[TwapSlice, ...] | Refusal | None:
        """The slices of this approval, None when it is sent whole, or the refusal."""
        ...

    def shape(
        self,
        approved: ApprovedOrderIntent,
        planned: OrderRequest,
        quantity: Decimal,
        spec: InstrumentRiskSpec,
        facts: PlanFacts,
    ) -> OrderRequest | Refusal:
        """One slice of a planned request, capped and never above the planned quantity."""
        ...

    def reservation(self, approved: ApprovedOrderIntent, first: DispatchRecord) -> SliceAdmission:
        """The later slices' TX1 under the reservation the admission made with ``first``."""
        ...

    def restart(self) -> tuple[str, ...]:
        """The restart scan's TWAP step: release the NOT_SENT slices' shares, END every
        schedule no run holds; the intent ids ended."""
        ...

    async def run(
        self,
        sender: SliceSender,
        approved: ApprovedOrderIntent,
        slices: tuple[TwapSlice, ...],
        *,
        first: ExecutionReport,
        handoff_ns: int,
        reservation: SliceAdmission,
    ) -> TwapResult:
        """Settle slice 0 (``first``) and send the rest through ``sender``."""
        ...


_Shaped = tuple[OrderRequest, tuple[TwapSlice, ...]] | RiskCode
_Shape = Callable[[OrderRequest, InstrumentRiskSpec, PlanFacts], Awaitable[_Shaped]]


@dataclass(frozen=True, slots=True)
class _Stored:
    request: OrderRequest
    record: DispatchRecord
    bounds: AcceptanceBounds
    slices: tuple[TwapSlice, ...] = ()


@dataclass(frozen=True, slots=True)
class _DeferredUnsent:
    record: DispatchRecord
    code: RiskCode


class ExecEngine:
    """The one LIVE entry path: approved intent -> plan -> TX1 -> dispatch -> OMS."""

    def __init__(  # noqa: PLR0913 - every production port is an explicit composition input
        self,
        *,
        clock: Clock,
        journal: ExecJournal,
        writes: VenueWrites,
        rows: tuple[WriteRow, ...],
        admission: EntryAdmission,
        plans: PlanInputs,
        uncertainty: ClockUncertainty,
        orders: OrderRecords,
        oms: OrderAcknowledger,
        outcomes: OutcomePublisher,
        occupancy: Occupancy,
        intake: IntentIntake,
        timing: ExecTiming,
        boot_id: str,
        system: SystemLedger | None = None,
        twap: TwapPort | None = None,
        settlement: AsyncSettlement | None = None,
    ) -> None:
        if (
            type(intake) is not IntentIntake
            or type(rows) is not tuple
            or any(type(row) is not WriteRow for row in rows)
            or type(timing) is not ExecTiming
            or type(boot_id) is not str
            or not boot_id
        ):
            raise ExecEngineError("EXEC_COMPOSITION_REFUSED")
        self._clock = clock
        self._journal = journal
        self._writes = writes
        self._rows = rows
        self._admission = admission
        self._plans = plans
        self._uncertainty = uncertainty
        self._orders = orders
        self._oms = oms
        self._outcomes = outcomes
        self._settlement = settlement
        self._system_recovery: NativeSystemRecovery | None = None
        self._system_recovery_calls: _NativeSystemCalls | None = None
        self._machine_port: NativeOrderMachinePort | None = None
        self._occupancy = occupancy
        self._intake = intake
        self._timing = timing
        self._bounds = acceptance_bounds(timing)
        self._boot_id = boot_id
        if (
            system is not None
            and any(
                getattr(system, name, None) is not None
                for name in ("reserve_async", "never_sent_async", "claim_sent_async")
            )
            and not isinstance(system, AsyncSystemLedger)
        ):
            raise ExecEngineError("EXEC_COMPLETE_ASYNC_SYSTEM_LEDGER_REQUIRED")
        self._system = system
        self._native_system_emitter: SystemDispatchEmitter | None = None
        # This process instance has begun a submit: from then on a row may be in flight, so
        # resume() is refused. The kernel boot id cannot tell this (a supervisor restart of
        # core keeps it), so it never decides which rows resume may settle.
        self._submitted = False
        self._locks: dict[InstrumentKey, asyncio.Lock] = {}
        self._twap = twap
        # The SliceAdmission of each schedule this instance admitted, while its run lasts.
        self._reservations: dict[str, SliceAdmission] = {}

    def _check_settlement(self) -> None:
        if self._settlement is not None:
            self._settlement.check_available()

    def bind_order_machine(self, port: NativeOrderMachinePort) -> None:
        """Pre-use named native composition; legacy synchronous oracles stay intact."""
        if self._submitted or self._machine_port is not None or self._orders is not port:
            raise ExecEngineError("EXEC_NATIVE_MACHINE_BINDING_REFUSED")
        if (
            getattr(port, "commit_async", None) is not None
            or getattr(port, "finish_recovery_async", None) is not None
        ) and not isinstance(port, AsyncNativeOrderMachinePort):
            raise ExecEngineError("EXEC_COMPLETE_ASYNC_NATIVE_MACHINE_REQUIRED")
        if isinstance(port, AsyncNativeOrderMachinePort) and self._settlement is None:
            raise ExecEngineError("EXEC_ASYNC_NATIVE_SETTLEMENT_REQUIRED")
        self._machine_port = port

    def bind_async_settlement(
        self,
        settlement: AsyncSettlement,
        *,
        system_recovery: NativeSystemRecovery | None = None,
    ) -> None:
        """Service composition only, before any submit/restart activity."""
        if self._submitted or self._locks or self._settlement is not None:
            raise ExecEngineError("EXEC_SETTLEMENT_ALREADY_ACTIVE")
        self._settlement = settlement
        self._system_recovery = system_recovery
        # Freeze the actual bound functions now. A later class replacement
        # must never donate an empty scan before the genuine owner executes.
        self._system_recovery_calls = (
            None
            if system_recovery is None
            else (
                system_recovery.system_load_keys,
                system_recovery.system_record,
                system_recovery.system_dispatch_state,
                system_recovery.system_never_sent,
            )
        )

    @property
    def bounds(self) -> AcceptanceBounds:
        """The ONE AcceptanceBounds the service also gives the face's context reader."""
        return self._bounds

    def _now(self) -> int:
        value = self._clock.monotonic_ns()
        if type(value) is not int or value < 0:
            raise ExecEngineError("EXEC_CLOCK_REFUSED")
        return value

    def _row(self, operation: WriteOperation, segment: ContractVenue) -> WriteRow:
        rows = [row for row in self._rows if row.operation is operation and row.segment is segment]
        if len(rows) != 1:
            raise ExecEngineError("EXEC_ROW_AMBIGUOUS_OR_MISSING")
        return rows[0]

    async def submit(self, intent: TradeIntent, *, deadline_ns: int) -> ExecutionReport:
        """Run the original operation in this Task, with actual borrowed-resource ownership."""
        settlement = self._settlement
        if settlement is not None:
            settlement.enter_primary(self)
        try:
            return await self._submit(intent, deadline_ns=deadline_ns)
        finally:
            if settlement is not None:
                settlement.leave(self)

    async def _submit(  # noqa: PLR0911 - each refusal ends the submit at its own step
        self, intent: TradeIntent, *, deadline_ns: int
    ) -> ExecutionReport:
        """Run one entry intent once; ``deadline_ns`` is the last monotonic handoff time."""
        self._check_settlement()
        self._submitted = True
        if type(intent) is not TradeIntent or intent.action not in NEW_TRADE_ACTIONS:
            raise ExecEngineError("EXEC_ENTRY_INTENT_REQUIRED")
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ExecEngineError("EXEC_DEADLINE_REFUSED")
        handoff_ns = deadline_ns - self._now()
        key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
        lock = self._locks.setdefault(InstrumentKey(intent.venue, intent.symbol), asyncio.Lock())
        async with lock:
            if self._journal.dispatch_state(key) is not None:
                # A stored slice-0 row included: a TWAP is never re-sliced after a restart.
                return ExecutionReport(
                    key.intent_id, ExecStatus.DUPLICATE, code=RiskCode.DUPLICATE_INTENT
                )
            rechecked = await self._preconditions(intent)
            if isinstance(rechecked, RiskCode):
                return ExecutionReport(key.intent_id, ExecStatus.REFUSED, code=rechecked)
            # All plan/source/TWAP awaits precede the native prepared root pin.
            # Admission then revalidates the retained approval before synchronous TX1.
            stored = await self._stored(
                GateOrigin(intent.origin.value),
                rechecked,
                key,
                deadline_ns,
                partial(self._entry_request, rechecked, deadline_ns),
            )
            if isinstance(stored, RiskCode):
                return ExecutionReport(key.intent_id, ExecStatus.REFUSED, code=stored)
            async with self._admission.admit(intent) as admitted:
                approved = admitted.approval
                if approved is None:
                    refusal = admitted.refusal
                    return ExecutionReport(
                        key.intent_id,
                        ExecStatus.REFUSED,
                        code=RiskCode.CALC_FAILURE if refusal is None else refusal,
                    )
                if (
                    type(approved) is not ApprovedOrderIntent
                    or approved.intent_id != key.intent_id
                    or approved.provenance is None
                    or approved.provenance.origin is not intent.origin
                ):
                    # The envelope's declared origin must be the intent's own origin.
                    raise ExecEngineError("EXEC_APPROVAL_BINDING_REFUSED")
                if approved.approval_hash != rechecked.approval_hash:
                    # Only the approval the RiskGate recheck answered may reach TX1.
                    return ExecutionReport(
                        key.intent_id, ExecStatus.REFUSED, code=RiskCode.CALC_FAILURE
                    )
                # Planning and native source collection may have awaited a new clock sample.
                # Keep K3 current at the TX1 boundary, with the SAME original cap.
                uncertainty = self._uncertainty.uncertainty_ns()
                if (
                    type(uncertainty) is not int
                    or uncertainty < 0
                    or uncertainty > stored.bounds.clock_uncertainty_ns
                ):
                    return ExecutionReport(
                        key.intent_id, ExecStatus.REFUSED, code=RiskCode.CLOCK_SKEW
                    )
                refused = await self._commit(admitted, approved, stored, deadline_ns=deadline_ns)
            # The native receiver owns any publication wait under its actual lease.
            # The admission always ends before venue I/O.
            if refused is not None:
                return await self._finish_commit(refused)
            first = await self._handoff_committed(stored)
        if not stored.slices:
            return first
        return await self._schedule(approved, stored.slices, first, handoff_ns)

    def _current_clock_refused(self, bounds: AcceptanceBounds) -> bool:
        current = self._uncertainty.uncertainty_ns()
        return type(current) is not int or current < 0 or current > bounds.clock_uncertainty_ns

    async def _handoff_committed(self, stored: _Stored) -> ExecutionReport:
        """Recheck the original predicate after TX1 or slice waits, with the same bounds."""
        if self._current_clock_refused(stored.bounds):
            return await self._finish_commit(_DeferredUnsent(stored.record, RiskCode.CLOCK_SKEW))
        return await self._handoff(stored)

    async def _finish_commit(self, result: ExecutionReport | _DeferredUnsent) -> ExecutionReport:
        if isinstance(result, ExecutionReport):
            return result
        unsent = await self._settle_never_sent(result.record)
        return ExecutionReport(
            result.record.key.intent_id,
            ExecStatus.NOT_SENT,
            client_id=unsent.client_id,
            order_state=unsent.order_state,
            code=result.code,
        )

    async def _commit(
        self,
        admitted: AdmittedEntry,
        approved: ApprovedOrderIntent,
        stored: _Stored,
        *,
        deadline_ns: int,
    ) -> ExecutionReport | _DeferredUnsent | None:
        """TX1 under the admission, and a TWAP schedule's opening on the ledger; the report
        that ends the submit, or None when the stored row may be handed off."""
        record = stored.record
        port = self._machine_port
        if isinstance(port, AsyncNativeOrderMachinePort):
            code = await port.commit_async(admitted, record, deadline_ns=deadline_ns)
        else:
            code = admitted.commit(record) if port is None else port.commit(admitted, record)
        if code is not None:
            return ExecutionReport(record.key.intent_id, ExecStatus.REFUSED, code=code)
        if not stored.slices:
            return None
        # The admission reserved the whole approval with slice 0's row; the schedule opens
        # under that reservation before slice 0 can leave, and every later slice row is
        # committed under it, never above it.
        reservation = self._twap_port().reservation(approved, record)
        code = (
            await reservation.open_async(deadline_ns=deadline_ns)
            if isinstance(reservation, AsyncSliceAdmission)
            else reservation.open()
        )
        if code is None:
            self._reservations[record.key.intent_id] = reservation
            return None
        # No schedule on the ledger: slice 0 is never sent (O2 releases its reservation).
        if self._settlement is not None:
            return _DeferredUnsent(record, code)
        unsent = self._never_sent(record)
        return ExecutionReport(
            record.key.intent_id,
            ExecStatus.NOT_SENT,
            client_id=unsent.client_id,
            order_state=unsent.order_state,
            code=code,
        )

    def _twap_port(self) -> TwapPort:
        twap = self._twap
        if twap is None:
            raise ExecEngineError("EXEC_TWAP_NOT_COMPOSED")
        return twap

    async def _schedule(
        self,
        approved: ApprovedOrderIntent,
        slices: tuple[TwapSlice, ...],
        first: ExecutionReport,
        handoff_ns: int,
    ) -> ExecutionReport:
        """The admitted schedule's later slices, each through ``dispatch_slice``; slice 0 is
        ``first``. The reservation ends with the run: no slice is committed after it, and its
        END releases the unsent remainder (a refused END keeps the whole approval held until
        the restart step ends it). A process death ends nothing here: the restart does."""
        reservation = self._reservations[approved.intent_id]
        try:
            result = await self._twap_port().run(
                self,
                approved,
                slices,
                first=first,
                handoff_ns=max(handoff_ns, 1),
                reservation=reservation,
            )
        except (Exception, asyncio.CancelledError) as original:
            # A run that raised or was cancelled stopped: its unsent remainder is released.
            if isinstance(reservation, AsyncSliceAdmission):
                # The actual owner retains physical cleanup even if observation
                # is cancelled again. Preserve the original caller exception.
                try:
                    await reservation.end_async()
                except (Exception, asyncio.CancelledError) as cleanup:
                    original.add_note(
                        "Native TWAP END observation remains unresolved: " + type(cleanup).__name__
                    )
                    raise original from cleanup
            else:
                reservation.end()
            raise
        finally:
            self._reservations.pop(approved.intent_id, None)
        if isinstance(reservation, AsyncSliceAdmission):
            await reservation.end_async()
        else:
            reservation.end()
        report = result.report
        if type(report) is not ExecutionReport or report.intent_id != approved.intent_id:
            raise ExecEngineError("EXEC_TWAP_REPORT_REFUSED")
        return report

    async def dispatch_slice(
        self,
        approved: ApprovedOrderIntent,
        key: DispatchKey,
        quantity: Decimal,
        *,
        deadline_ns: int,
    ) -> ExecutionReport:
        """Run the original operation in this Task, with actual borrowed-resource ownership."""
        settlement = self._settlement
        if settlement is not None:
            settlement.enter_primary(self)
        try:
            return await self._dispatch_slice(approved, key, quantity, deadline_ns=deadline_ns)
        finally:
            if settlement is not None:
                settlement.leave(self)

    async def _dispatch_slice(
        self,
        approved: ApprovedOrderIntent,
        key: DispatchKey,
        quantity: Decimal,
        *,
        deadline_ns: int,
    ) -> ExecutionReport:
        """One later slice of a schedule this instance admitted (the TwapPort's SliceSender).

        The same steps as ``submit`` after its admission: the per-instrument lock, the duplicate
        check, the stored request (the slice of a fresh plan), TX1 under the admitted
        reservation, one dispatch and the OMS outcome. It sets the in-flight flag, so
        ``resume`` is refused while a slice may be in flight. Nothing is retried.
        """
        self._check_settlement()
        self._submitted = True
        twap = self._twap
        if (
            twap is None
            or type(approved) is not ApprovedOrderIntent
            or type(key) is not DispatchKey
            or key.intent_id != approved.intent_id
            or key.purpose is not DispatchPurpose.PRIMARY
            or key.attempt != 0
            or key.slice < 1
            or approved.provenance is None
            or not twap.applies(approved)
        ):
            raise ExecEngineError("EXEC_SLICE_BINDING_REFUSED")
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ExecEngineError("EXEC_DEADLINE_REFUSED")
        origin = GateOrigin(approved.provenance.origin.value)
        lock = self._locks.setdefault(
            InstrumentKey(approved.venue, approved.symbol), asyncio.Lock()
        )
        async with lock:
            if self._journal.dispatch_state(key) is not None:
                return ExecutionReport(
                    key.intent_id, ExecStatus.DUPLICATE, code=RiskCode.DUPLICATE_INTENT
                )
            reservation = self._reservations.get(key.intent_id)
            if reservation is None:
                # Only a run this instance admitted sends a slice: a restart never re-slices.
                raise ExecEngineError("EXEC_SLICE_NOT_ADMITTED")
            stored = await self._stored(
                origin, approved, key, deadline_ns, partial(self._slice, twap, approved, quantity)
            )
            if isinstance(stored, RiskCode):
                return ExecutionReport(key.intent_id, ExecStatus.REFUSED, code=stored)
            code = (
                await reservation.commit_async(stored.record, deadline_ns=deadline_ns)
                if isinstance(reservation, AsyncSliceAdmission)
                else reservation.commit(stored.record)
            )
            if code is not None:
                return ExecutionReport(key.intent_id, ExecStatus.REFUSED, code=code)
            return await self._handoff_committed(stored)

    async def _preconditions(self, intent: TradeIntent) -> ApprovedOrderIntent | RiskCode:
        """Manual lock, one-way netting and the H5-02 recheck: the rechecked approval, or the
        code that ends the submit before the admission."""
        try:
            occupancy = self._occupancy.occupied(intent)
        except ValueError:
            return RiskCode.STATE_NOT_RESTORED
        if type(occupancy) is not OccupiedInstruments:
            raise ExecEngineError("EXEC_OCCUPANCY_REFUSED")
        refusal = ownership_refusal(intent, occupancy)
        if refusal is not None:
            return refusal
        prior = self._intake.latest(intent)
        if prior is None:
            # The intake never answered this intent (or its answer did not survive a restart).
            # The admission would then decide risk itself, an evaluate outside the intake.
            return RiskCode.STATE_NOT_RESTORED
        if prior.answer is not None:
            prior = await self._intake.recheck(prior, occupancy)
        return _answered(prior)

    async def _entry_request(
        self,
        approved: ApprovedOrderIntent,
        deadline_ns: int,
        planned: OrderRequest,
        spec: InstrumentRiskSpec,
        facts: PlanFacts,
    ) -> _Shaped:
        """The whole entry's request (identity), or slice 0 of the TWAP port's schedule."""
        twap = self._twap
        if twap is None or not twap.applies(approved):
            return planned, ()
        slices = await twap.schedule(approved, spec, facts, deadline_ns=deadline_ns)
        if slices is None:
            return planned, ()
        if isinstance(slices, Refusal):
            return slices.code
        if (
            type(slices) is not tuple
            or not slices
            or any(type(item) is not TwapSlice for item in slices)
            or slices[0].key != planned.dispatch_key
        ):
            raise ExecEngineError("EXEC_TWAP_SCHEDULE_REFUSED")
        shaped = twap.shape(approved, planned, slices[0].quantity, spec, facts)
        if isinstance(shaped, Refusal):
            return shaped.code
        return shaped, slices

    async def _slice(
        self,
        twap: TwapPort,
        approved: ApprovedOrderIntent,
        quantity: Decimal,
        planned: OrderRequest,
        spec: InstrumentRiskSpec,
        facts: PlanFacts,
    ) -> _Shaped:
        shaped = twap.shape(approved, planned, quantity, spec, facts)
        return shaped.code if isinstance(shaped, Refusal) else (shaped, ())

    async def _stored(
        self,
        origin: GateOrigin,
        approved: ApprovedOrderIntent,
        key: DispatchKey,
        deadline_ns: int,
        shape: _Shape,
    ) -> _Stored | RiskCode:
        """The ONE stored-request step of a whole entry and of every TWAP slice: K3, the fresh
        plan of ``key``, the request ``shape`` gives (identity, or a slice), its wire build and
        its dispatch row."""
        bounds = self._bounds
        uncertainty = self._uncertainty.uncertainty_ns()
        # K3: no entry is stored while the clock is untrusted or beyond the bounded cap.
        if (
            type(uncertainty) is not int
            or uncertainty < 0
            or uncertainty > bounds.clock_uncertainty_ns
        ):
            return RiskCode.CLOCK_SKEW
        plans = self._plans
        inputs = await plans.inputs(approved, key, deadline_ns=deadline_ns)
        if inputs is None:
            return RiskCode.STALE_MARKET_DATA
        spec, facts = inputs
        if type(facts) is not PlanFacts or facts.dispatch_key != key:
            raise ExecEngineError("EXEC_PLAN_KEY_REFUSED")
        planned = plan_dispatch(approved, spec, facts)
        if isinstance(planned, Refusal):
            return planned.code
        shaped = await shape(planned.request, spec, facts)
        if isinstance(shaped, RiskCode):
            return shaped
        request, slices = shaped
        if type(request) is not OrderRequest or request.dispatch_key != key:
            raise ExecEngineError("EXEC_SHAPE_KEY_REFUSED")
        row = self._row(WriteOperation.ORDER_NEW, request.scope.segment)
        try:
            wire = build_write_request(
                WriteOperation.ORDER_NEW,
                request,
                endpoint_id=row.endpoint_id,
                request_id=request_id(key),
                client_id=request.client_id,
                envelope=request.envelope,
            )
        except WriteBuildError:
            # A shape the gate refuses categorically is never stored or sent.
            return RiskCode.CALC_FAILURE
        digest = frame_sha256(wire)
        record = DispatchRecord(
            key=key,
            scope=request.scope,
            instrument=request.key,
            family=approved.family,
            kind=JournalOrderKind.ORDER,
            client_id=request.client_id,
            canonical_request=encode(wire),
            request_hash=digest,
            side=request.side,
            quantity=request.quantity,
            reduce_only=request.reduce_only,
            origin=origin,
            trade_id=None,
            safety_exit=False,
            journal_source="DB",
            recv_window_ms=self._timing.recv_window_write_ms,
            horizon_local_ns=stored_horizon_ns(deadline_ns, self._timing, bounds),
            gate_request_sha256=digest,
            tx2_boot_id=self._boot_id,
            sign_ts_ms=None,
        )
        if self._plans is not plans:
            raise ExecEngineError("EXEC_PLAN_OWNER_CHANGED")
        observed_plans: object = plans
        if isinstance(observed_plans, PlanOriginObserver):
            observed_plans.retain_dispatch(self, approved, spec, facts, request, record)
        return _Stored(request, record, bounds, slices)

    async def _handoff(self, stored: _Stored) -> ExecutionReport:  # noqa: PLR0911 -- Pending native claim cannot run the legacy synchronous writer query.
        record = stored.record
        # The reply deadline is the last signing time; the frame-write cutoff (= the caller's
        # handoff deadline) reaches the face through its durable context (send_by_ns).
        _, latest_sign = send_window(record, stored.bounds)
        try:
            observation = await dispatch(
                self._journal,
                self._writes,
                WriteOperation.ORDER_NEW,
                self._row(WriteOperation.ORDER_NEW, record.scope.segment),
                stored.request,
                record,
                self._clock,
                boot_id=self._boot_id,
                deadline_ns=latest_sign,
                bounds=stored.bounds,
                claim_owner=self._machine_port,
                uncertainty=self._uncertainty if self._machine_port is not None else None,
            )
        except (DispatchClaimPendingError, DispatchClaimHeldError):
            # A claim may still be owned or refused by held DATA. Neither is a
            # reason to query the writer on-loop or reinterpret it as no-send.
            return self._unknown(record)
        except DispatchBindingError:
            # Refused before the venue. O2 applies only while the row never left CREATED.
            if self._journal.dispatch_state(record.key) == "CREATED":
                return await self._settle_never_sent(record)
            return self._unknown(record)
        if observation.stage is DispatchStage.NOT_SENT:
            return await self._settle_never_sent(record)
        if observation.stage is DispatchStage.ALREADY_HANDED:
            return ExecutionReport(
                record.key.intent_id, ExecStatus.DUPLICATE, code=RiskCode.DUPLICATE_INTENT
            )
        if observation.stage is DispatchStage.CLAIMED_NOT_SENT:
            return self._unknown(record)
        return await self._settle_observed(record, observation)

    async def resume(self) -> tuple[ExecutionReport, ...]:
        """Run the original operation in this Task, with actual borrowed-resource ownership."""
        if self._submitted:
            raise ExecEngineError("EXEC_RESUME_AFTER_SUBMIT")
        settlement = self._settlement
        if settlement is not None:
            settlement.enter_primary(self)
        try:
            port = self._machine_port
            if port is None:
                return await self._resume()
            port.begin_recovery(self)
            try:
                reports = await self._resume()
                if isinstance(port, AsyncNativeOrderMachinePort):
                    await port.finish_recovery_async(self)
                return reports
            finally:
                port.end_recovery(self)
        finally:
            if settlement is not None:
                settlement.leave(self)

    async def _resume(self) -> tuple[ExecutionReport, ...]:
        """Restart scan of the PRIMARY entry rows earlier engine instances left (P5 S3; O2
        "restart finds no tx2"). It runs at start, before this instance's first submit, and is
        refused (EXEC_RESUME_AFTER_SUBMIT) once a submit or a TWAP slice began, because a row of
        THIS instance may then be in flight.

        Before the first submit no row is in flight: the instance that stored it is gone (the
        Store has one writer process), whether the kernel boot changed (a host reboot) or not
        (a supervisor restart of core). tx2_boot_id is the KERNEL boot id (P5 plan, the signing
        gate's write path, step 2), so it never tells one instance from the next and decides
        nothing here.

        A CREATED row never committed TX2, so no byte of it can have left (TX2 is write-ahead of
        every venue write): the never-sent O2 outcome publishes REJECTED and releases its
        reservation. A SENT row stays for reconciliation (UNKNOWN_OUTCOME with its cid): nothing
        is sent, resent or released here. A settled row, a reduce-only row (the Guard's) and
        every other purpose, kind or sink is never touched. Repeating the scan before the first
        submit is idempotent (an O2 row is settled, a SENT row is reported again). Then the TWAP
        port's restart step releases the shares of the slice rows settled NOT_SENT and ENDs every
        schedule (no run of this instance holds one, and a schedule is never re-sliced).
        """
        if self._submitted:
            raise ExecEngineError("EXEC_RESUME_AFTER_SUBMIT")
        reports: list[ExecutionReport] = []
        for key in self._journal.load_keys():
            if key.purpose is not DispatchPurpose.PRIMARY:
                continue
            record = self._journal.record(key)
            if (
                type(record) is not DispatchRecord
                or record.key != key
                or record.kind is not JournalOrderKind.ORDER
                or record.reduce_only
                or record.safety_exit
                or record.journal_source != "DB"
            ):
                continue
            port = self._machine_port
            if port is not None and not port.owns_recovery(self, record):
                continue
            lock = self._locks.setdefault(record.instrument, asyncio.Lock())
            async with lock:
                state = self._journal.dispatch_state(key)
                if state == "CREATED":
                    reports.append(await self._settle_never_sent(record))
                elif state == "SENT":
                    reports.append(self._unknown(record))
        if self._twap is not None and self._machine_port is None:
            # The legacy restart is global. A scoped native actor must not end
            # another lane's durable schedules; these remain held for its owner.
            self._twap.restart()
        return tuple(reports)

    async def resume_system(self) -> tuple[SystemReport, ...]:
        """Retain existing system operation resources, without a financial-busy gate."""
        settlement = self._settlement
        if settlement is not None:
            settlement.enter_system(self)
        try:
            return await self._resume_system()
        finally:
            if settlement is not None:
                settlement.leave(self)

    async def _resume_system(self) -> tuple[SystemReport, ...]:
        """Restart scan of the system rows (P5 E12) earlier instances left, before this
        instance's first write (refused EXEC_RESUME_AFTER_SUBMIT afterwards, as resume()).

        A CREATED system row never committed TX2, so no byte of it can have left: the ledger
        settles it never-sent and the Guard decides again (a stop is re-placed under a new
        attempt). A SENT row is reported UNKNOWN_OUTCOME with its client id for the Guard's
        query and for reconciliation; nothing is sent or resent here.
        """
        if self._submitted:
            raise ExecEngineError("EXEC_RESUME_AFTER_SUBMIT")
        if self._system is None:
            raise ExecEngineError("EXEC_SYSTEM_LEDGER_MISSING")
        system_recovery, calls = self._system_recovery, self._system_recovery_calls
        if (system_recovery is None) != (calls is None):
            raise ExecEngineError("EXEC_NATIVE_SYSTEM_PORT_CHANGED")
        reports: list[SystemReport] = []
        keys = self._journal.load_keys() if calls is None else await calls[0](self)
        for key in keys:
            if key.purpose not in _SYSTEM_PURPOSES:
                continue
            record = self._journal.record(key) if calls is None else await calls[1](self, key)
            if type(record) is not DispatchRecord or record.key != key:
                continue
            port = self._machine_port
            if port is not None and not port.owns_recovery(self, record):
                continue
            lock = self._locks.setdefault(record.instrument, asyncio.Lock())
            async with lock:
                state = (
                    self._journal.dispatch_state(key)
                    if calls is None
                    else await calls[2](self, record)
                )
                if state == "CREATED":
                    if calls is not None:
                        await calls[3](self, record)
                    elif isinstance(self._system, AsyncSystemLedger):
                        await self._system.never_sent_async(key)
                    else:
                        self._system.never_sent(key)
                    reports.append(SystemReport(key, SystemStatus.NOT_SENT, record.client_id))
                elif state == "SENT":
                    reports.append(
                        SystemReport(key, SystemStatus.UNKNOWN_OUTCOME, record.client_id)
                    )
        return tuple(reports)

    async def submit_system(
        self,
        request: SystemWrite,
        *,
        family: ContractFamily,
        envelope: GateEnvelope | None,
        origin: GateOrigin,
        trade_id: str | None,
        safety_exit: bool,
        deadline_ns: int,
    ) -> SystemReport:
        """Retain existing system operation resources, without a financial-busy gate."""
        settlement = self._settlement
        if settlement is not None:
            settlement.enter_system(self)
        try:
            return await self._submit_system(
                request,
                family=family,
                envelope=envelope,
                origin=origin,
                trade_id=trade_id,
                safety_exit=safety_exit,
                deadline_ns=deadline_ns,
            )
        finally:
            if settlement is not None:
                settlement.leave(self)

    def _bind_native_system_origin(self, emitter: SystemDispatchEmitter) -> None:
        """Once-only original concrete service binding; never an injected callback."""
        if (
            type(self) is not ExecEngine
            or type(emitter) is not SystemDispatchEmitter
            or self._native_system_emitter is not None
            or self._submitted
            or self._locks
            or emitter.engine is not self
            or emitter.runtime is not self._settlement
            or emitter.snapshots._journal is not self._journal  # noqa: SLF001 -- Exact borrowed native owner, not a DTO.
            or cast("object", self._system) is not self._journal
            or emitter.snapshots.clock is not self._clock
            or emitter.snapshots.boot_id != self._boot_id
            or emitter.snapshots._reader is not self._orders  # noqa: SLF001
            or emitter.scope != self._writes.scope
        ):
            raise ExecEngineError("EXEC_ACTUAL_NATIVE_SYSTEM_ORIGIN_REQUIRED")
        _check_system_origin_engine(self)
        self._native_system_emitter = emitter
        emitter.check_binding()

    async def _submit_system(
        self,
        request: SystemWrite,
        *,
        family: ContractFamily,
        envelope: GateEnvelope | None,
        origin: GateOrigin,
        trade_id: str | None,
        safety_exit: bool,
        deadline_ns: int,
    ) -> SystemReport:
        """One protective, closing, cancel or setting write (P5 E12), never an entry.

        The Guard and the settings writer build the native request; the engine stores it once
        (TX1 through the SystemLedger, with the same canonical builder as an entry), claims TX2
        and hands exactly one write to the venue under the per-instrument lock. A key that
        already has a row is a DUPLICATE and nothing is sent again. No risk is evaluated here:
        a system placement only reduces (reduce-only or whole-position), and a setting carries
        its SETTING envelope. Nothing is retried; the caller's machine reads the result.
        """
        if self._system is None:
            raise ExecEngineError("EXEC_SYSTEM_LEDGER_MISSING")
        operation = _system_operation(request)
        _system_envelope(request, envelope, origin)
        if (type(family), type(safety_exit)) != (ContractFamily, bool) or not (
            family.is_known and (trade_id is None or type(trade_id) is str)
        ):
            raise ExecEngineError("EXEC_SYSTEM_BINDING_REFUSED")
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ExecEngineError("EXEC_DEADLINE_REFUSED")
        self._submitted = True
        key = request.dispatch_key
        lock = self._locks.setdefault(request.key, asyncio.Lock())
        async with lock:
            state = self._journal.dispatch_state(key)
            if state is not None:
                # The row's own state tells the caller whether its NEXT attempt may decide
                # again (NOT_SENT) or the write may be in flight (CREATED, SENT, OUTCOME).
                return SystemReport(
                    key, SystemStatus.DUPLICATE, code=RiskCode.DUPLICATE_INTENT, row_state=state
                )
            uncertainty = self._uncertainty.uncertainty_ns()
            if (
                type(uncertainty) is not int
                or uncertainty < 0
                or uncertainty > self._bounds.clock_uncertainty_ns
            ):
                return SystemReport(key, SystemStatus.REFUSED, code=RiskCode.CLOCK_SKEW)
            if self._native_system_emitter is not None:
                _check_system_origin_engine(self)
            record = self._system_record(
                operation,
                request,
                _SystemBinding(family, envelope, origin, trade_id, safety_exit),
                deadline_ns,
            )
            if record is None:
                return SystemReport(key, SystemStatus.REFUSED, code=RiskCode.CALC_FAILURE)
            if self._native_system_emitter is not None:
                _SYSTEM_DISPATCH_ISSUE(self._native_system_emitter, record)
            try:
                if isinstance(self._system, AsyncSystemLedger):
                    await self._system.reserve_async(record, deadline_ns=deadline_ns)
                else:
                    self._system.reserve(record)
            except JournalConflictError:
                # The key or the placement id already has a row: nothing is sent again.
                return SystemReport(
                    key,
                    SystemStatus.DUPLICATE,
                    code=RiskCode.DUPLICATE_INTENT,
                    row_state=self._journal.dispatch_state(key),
                )
            if isinstance(self._system, AsyncSystemLedger) and self._current_clock_refused(
                self._bounds
            ):
                await self._system.never_sent_async(key)
                return SystemReport(
                    key, SystemStatus.NOT_SENT, client_id=record.client_id, code=RiskCode.CLOCK_SKEW
                )
            return await self._system_handoff(operation, request, record)

    def _system_record(
        self,
        operation: WriteOperation,
        request: SystemWrite,
        binding: _SystemBinding,
        deadline_ns: int,
    ) -> DispatchRecord | None:
        key = request.dispatch_key
        envelope = binding.envelope
        placement: OrderRequest | AlgoRequest | None = (
            request if isinstance(request, OrderRequest | AlgoRequest) else None
        )
        if isinstance(request, OrderRequest | AlgoRequest | CancelRequest):
            wire_client: str | None = request.client_id
        else:
            wire_client = request_id(key)
        if wire_client is None:
            return None
        try:
            wire = build_write_request(
                operation,
                request,
                endpoint_id=self._row(operation, request.scope.segment).endpoint_id,
                request_id=request_id(key),
                client_id=wire_client,
                envelope=envelope,
            )
        except WriteBuildError:
            # A shape the gate refuses categorically is never stored or sent.
            return None
        digest = frame_sha256(wire)
        kind: JournalOrderKind | None = None
        if isinstance(placement, OrderRequest):
            kind = JournalOrderKind.ORDER
        elif isinstance(placement, AlgoRequest):
            kind = JournalOrderKind.ALGO
        return DispatchRecord(
            key=key,
            scope=request.scope,
            instrument=request.key,
            family=binding.family,
            kind=kind,
            client_id=None if placement is None else placement.client_id,
            canonical_request=encode(wire),
            request_hash=digest,
            side=None if placement is None else placement.side,
            quantity=None if placement is None else placement.quantity,
            reduce_only=False if placement is None else placement.reduce_only,
            origin=binding.origin,
            trade_id=binding.trade_id,
            safety_exit=binding.safety_exit,
            journal_source="DB",
            recv_window_ms=self._timing.recv_window_write_ms,
            horizon_local_ns=stored_horizon_ns(deadline_ns, self._timing, self._bounds),
            gate_request_sha256=digest,
            tx2_boot_id=self._boot_id,
            sign_ts_ms=None,
        )

    async def _system_handoff(
        self, operation: WriteOperation, request: SystemWrite, record: DispatchRecord
    ) -> SystemReport:
        key = record.key
        system = self._system
        if system is None:
            raise ExecEngineError("EXEC_SYSTEM_LEDGER_MISSING")
        _, latest_sign = send_window(record, self._bounds)
        try:
            observation = await dispatch(
                self._journal,
                self._writes,
                operation,
                self._row(operation, record.scope.segment),
                request,
                record,
                self._clock,
                boot_id=self._boot_id,
                deadline_ns=latest_sign,
                bounds=self._bounds,
                claim_owner=system if isinstance(system, AsyncSystemLedger) else None,
                uncertainty=self._uncertainty if isinstance(system, AsyncSystemLedger) else None,
            )
        except (DispatchClaimPendingError, DispatchClaimHeldError, DispatchBindingError) as error:
            if (
                isinstance(error, DispatchBindingError)
                and self._journal.dispatch_state(key) == "CREATED"
            ):
                if isinstance(system, AsyncSystemLedger):
                    await system.never_sent_async(key)
                else:
                    system.never_sent(key)
                return SystemReport(key, SystemStatus.NOT_SENT, client_id=record.client_id)
            return SystemReport(key, SystemStatus.UNKNOWN_OUTCOME, client_id=record.client_id)
        if observation.stage is DispatchStage.NOT_SENT:
            if isinstance(system, AsyncSystemLedger):
                await system.never_sent_async(key)
            else:
                system.never_sent(key)
            return SystemReport(
                key, SystemStatus.NOT_SENT, client_id=record.client_id, result=observation.result
            )
        if observation.stage is DispatchStage.ALREADY_HANDED:
            return SystemReport(
                key, SystemStatus.DUPLICATE, code=RiskCode.DUPLICATE_INTENT, row_state="SENT"
            )
        if observation.stage is DispatchStage.CLAIMED_NOT_SENT or observation.result is None:
            return SystemReport(key, SystemStatus.UNKNOWN_OUTCOME, client_id=record.client_id)
        return SystemReport(
            key, SystemStatus.RECORDED, client_id=record.client_id, result=observation.result
        )

    def _unknown(self, record: DispatchRecord) -> ExecutionReport:
        return ExecutionReport(
            record.key.intent_id, ExecStatus.UNKNOWN_OUTCOME, client_id=record.client_id
        )

    async def _settle_never_sent(self, record: DispatchRecord) -> ExecutionReport:
        settlement = self._settlement
        if settlement is None:
            return self._never_sent(record)
        state = await settlement.never_sent(record, self._now())
        if type(state) is not OrderState:
            raise ExecEngineError("EXEC_NATIVE_SETTLEMENT_UNAVAILABLE")
        return ExecutionReport(
            record.key.intent_id, ExecStatus.NOT_SENT, client_id=record.client_id, order_state=state
        )

    async def _settle_observed(
        self, record: DispatchRecord, observation: DispatchObservation
    ) -> ExecutionReport:
        settlement = self._settlement
        if settlement is None:
            return self._observed(record, observation)
        result = observation.result
        if result is None or record.client_id is None:
            return self._unknown(record)
        if result.snapshot is not None and type(result.snapshot) is not VenueOrder:
            return self._unknown(record)
        evidence = OrderEvidence(
            source=EvidenceSource.REST,
            scope=record.scope,
            key=record.instrument,
            family=record.family,
            client_id=record.client_id,
            observed_mono_ns=self._now(),
            result=VenueResult(result.outcome, result.snapshot),
        )
        state = await settlement.observed(record, evidence)
        if state is None or state is OrderState.UNKNOWN:
            return self._unknown(record)
        return ExecutionReport(
            record.key.intent_id, ExecStatus.RECORDED, client_id=record.client_id, order_state=state
        )

    def _never_sent(self, record: DispatchRecord) -> ExecutionReport:
        order = self._orders.order(record.key)
        if type(order) is not OrderRecord or order.state is not OrderState.CREATED:
            raise ExecEngineError("EXEC_CREATED_ORDER_REQUIRED")
        transition = self._outcomes.outcome(
            record.key, order, LocalEvidence(LocalAction.NOT_SENT, self._now())
        )
        return ExecutionReport(
            record.key.intent_id,
            ExecStatus.NOT_SENT,
            client_id=record.client_id,
            order_state=transition.order.state,
        )

    def _observed(
        self, record: DispatchRecord, observation: DispatchObservation
    ) -> ExecutionReport:
        result = observation.result
        order = self._orders.order(record.key)
        if result is None or type(order) is not OrderRecord or record.client_id is None:
            return self._unknown(record)
        snapshot = result.snapshot
        if snapshot is not None and type(snapshot) is not VenueOrder:
            return self._unknown(record)
        evidence = OrderEvidence(
            source=EvidenceSource.REST,
            scope=record.scope,
            key=record.instrument,
            family=record.family,
            client_id=record.client_id,
            observed_mono_ns=self._now(),
            result=VenueResult(result.outcome, snapshot),
        )
        try:
            updated, effects = apply_evidence(order, evidence)
        except ValueError:
            # The E2 machine cannot settle this answer: the SENT row stays for reconciliation.
            return self._unknown(record)
        if updated.state is OrderState.ACKED and not effects:
            state = self._oms.acknowledge(record.key, order, evidence).order.state
        elif updated.state in _OUTCOME_STATES:
            state = self._outcomes.outcome(record.key, order, evidence).order.state
        else:
            return self._unknown(record)
        if state is OrderState.UNKNOWN or state is None:
            return self._unknown(record)
        return ExecutionReport(
            record.key.intent_id, ExecStatus.RECORDED, client_id=record.client_id, order_state=state
        )


def _answered(result: IntakeResult) -> ApprovedOrderIntent | RiskCode:
    """The executable approval of one intake answer, or the code that refuses it."""
    if result.refusal is not None:
        return result.refusal
    answer = result.answer
    if answer is None or answer.approval is None:
        codes = () if answer is None else answer.verdict.reason_codes
        return codes[0] if codes else RiskCode.CALC_FAILURE
    return answer.approval


_SYSTEM_ORIGIN_ENGINE_METHODS = (
    ("_bind_native_system_origin", ExecEngine._bind_native_system_origin),  # noqa: SLF001 -- Defining-module originals.
    ("_submit_system", ExecEngine._submit_system),  # noqa: SLF001
    ("_system_record", ExecEngine._system_record),  # noqa: SLF001
)


def _check_system_origin_engine(engine: ExecEngine) -> None:
    if type(engine) is not ExecEngine:
        raise ExecEngineError("EXEC_ORIGINAL_SYSTEM_ENGINE_REQUIRED")
    for name, original in _SYSTEM_ORIGIN_ENGINE_METHODS:
        if ExecEngine.__dict__.get(name) is not original:
            raise ExecEngineError("EXEC_ORIGINAL_SYSTEM_PRODUCER_CHANGED")
        bound = object.__getattribute__(engine, name)
        if (
            type(bound) is not MethodType
            or bound.__self__ is not engine
            or bound.__func__ is not original
        ):
            raise ExecEngineError("EXEC_ORIGINAL_SYSTEM_PRODUCER_CHANGED")
