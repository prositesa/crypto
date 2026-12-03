"""One explicitly configured, ephemeral E10 simulation book, using the E11 engine.

The owner supplies the real RiskEngine/R11 source, its memory repository and a
FULL job-local core.db. No default book, credential, provider or PAPER adapter is
created. Script advancement belongs to the job owner, never to intent.submit.
Dispatch rows survive failures; a SENT/unknown row and its money remain held.
"""

from __future__ import annotations

import asyncio
import hashlib
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from functools import partial
from typing import TYPE_CHECKING

from trader.adapters.sim.exchange import SimExchange
from trader.execution.engine import ExecEngine, ExecStatus, ExecutionReport
from trader.execution.intake import IntentIntake, OccupiedInstruments
from trader.execution.oms import OrderOutcomeTransition, OrderTransition
from trader.execution.protection import (
    ProtectionDesk,
    ProtectionKeys,
    ProtectionStatus,
    TradeBinding,
)
from trader.risk.engine import RiskEngine, _moved, _Reading
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import (
    AdmissionStamp,
    InvalidCommit,
    LifecycleApplied,
    MemoryRiskRepository,
)
from trader.risk.reservations import Dispatch, Fill, Terminal
from trader.store.journal_db import DbJournal
from trader.store.migrate import require_full
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.exchange_models import OrderKind as JournalOrderKind
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import (
    TERMINAL,
    EvidenceSource,
    LocalAction,
    LocalEvidence,
    OrderEvidence,
    OrderRecord,
    OrderState,
    TradeRecord,
    TradeState,
    apply_evidence,
)
from trader_domain.guard_wire import GateEffect
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import NEW_TRADE_ACTIONS, IntentOrigin, RiskBook
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    reservation_views,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable

    from trader.execution.engine import ClockUncertainty, ExecTiming, PlanInputs
    from trader.store.connection import WriterConnection
    from trader.sys.service.tool_intake import ToolSubmission
    from trader_domain.clock import Clock
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.exec_plan import PlanFacts, RemainderPolicy
    from trader_domain.risk_inputs import InstrumentRiskSpec
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.risk_verdict import ApprovedOrderIntent
    from trader_domain.venue_core import CoreTrade, MarketFrame
    from trader_domain.venue_models import OrderRequest
    from trader_domain.venue_write_binding import WriteRow
    from trader_domain.venues import InstrumentKey


class SimulationRequestRefusedError(ValueError):
    """A schema-valid request outside this configured job's closed entry contract."""


class SimulationProtectionHeldError(ValueError):
    """A real fill exists, but its genuine E12 protection has not completed."""


# Compatibility names for the original Core-local exception API.
SimulationRequestRefused = SimulationRequestRefusedError
SimulationProtectionHeld = SimulationProtectionHeldError


@dataclass(slots=True)
class _Admitted:
    owner: ConfiguredSimulationJob
    approval: ApprovedOrderIntent | None
    refusal: RiskCode | None
    task: asyncio.Task[object] | None
    expected: AdmissionStamp | None
    attempted: bool = False

    def commit(self, record: DispatchRecord) -> RiskCode | None:
        owner, approved = self.owner, self.approval
        if self.task is None or asyncio.current_task() is not self.task or self.attempted:
            raise InvalidCommit("SIM_ADMISSION_CLOSED_OR_ALREADY_COMMITTED")
        self.attempted = True
        now_utc_ns = owner.decision_clock.now_utc_ns()
        if now_utc_ns is None:
            return RiskCode.CLOCK_SKEW
        if (
            approved is None
            or record.scope != owner.exchange.scope
            or record.key.intent_id != approved.intent_id
            or record.instrument != approved.key
            or record.quantity != approved.quantity
            or record.client_id is None
            or approved.reservation_id is None
            or now_utc_ns >= approved.valid_until_utc_ns
        ):
            return RiskCode.CALC_FAILURE
        snapshot = owner.repository.read(RiskBook.SIMULATION)
        if snapshot is None:
            return RiskCode.STATE_NOT_RESTORED
        if snapshot.stamp != self.expected:
            return RiskCode.CALC_FAILURE
        original = next(
            (
                item
                for item in reservation_views(snapshot.ledger).views
                if item.reservation_id == approved.reservation_id
            ),
            None,
        )
        if (
            original is None
            or original.dispatched
            or original.intent_id != approved.intent_id
            or original.book is not RiskBook.SIMULATION
            or original.key != record.instrument
            or original.quantity != approved.quantity
            or original.valid_until_utc_ns != approved.valid_until_utc_ns
        ):
            return RiskCode.CALC_FAILURE
        # FULL before possible TX2. A later failed in-memory publication cannot
        # send: CREATED and the whole approved reservation remain recoverable.
        owner.journal.reserve(record)
        order = OrderRecord(
            scope=record.scope,
            key=record.instrument,
            family=record.family,
            client_id=record.client_id,
            quantity=approved.quantity,
            settle_window_ns=owner.settle_window_ns,
            fills_cursor=None,
            pre_dispatch_position=None,
        )
        owner._orders[record.key] = apply_evidence(  # noqa: SLF001 -- Same configured job owns this physical order/admission state.
            order, LocalEvidence(LocalAction.TX1_COMMITTED, owner.clock.monotonic_ns())
        )[0]
        owner._reservation_ids[record.key] = approved.reservation_id  # noqa: SLF001 -- Same configured job owns this physical order/admission state.
        owner._approvals[record.key] = approved  # noqa: SLF001 -- Same configured job owns this physical order/admission state.
        owner._lifecycle(record, ReservationEventKind.DISPATCH, None, record.request_hash)  # noqa: SLF001 -- Same configured job owns this physical order/admission state.
        return None


class _Journal(DbJournal):
    """The existing FULL journal, observing its own successful TX2 once."""

    job: ConfiguredSimulationJob

    def claim_sent(self, record: DispatchRecord) -> bool:
        claimed = super().claim_sent(record)
        if claimed and record.key in self.job._orders:  # noqa: SLF001 -- Same configured job owns this physical order/admission state.
            job = self.job
            original = job._orders[record.key]  # noqa: SLF001 -- Same configured job owns this physical order/admission state.
            job._orders[record.key] = apply_evidence(  # noqa: SLF001 -- Same configured job owns this physical order/admission state.
                original,
                LocalEvidence(
                    LocalAction.TX2_COMMITTED,
                    job.clock.monotonic_ns(),
                    sent_exchange_ms=job.clock.now_utc_ns() // NS_PER_MS,
                    acceptance_horizon_mono_ns=record.horizon_local_ns,
                ),
            )[0]
        return claimed


class _Plans:
    def __init__(self, job: ConfiguredSimulationJob, plans: PlanInputs) -> None:
        self.job, self.plans = job, plans

    async def inputs(
        self,
        approved: ApprovedOrderIntent,
        key: DispatchKey,
        *,
        deadline_ns: int,
    ) -> tuple[InstrumentRiskSpec, PlanFacts] | None:
        return await self.plans.inputs(approved, key, deadline_ns=deadline_ns)

    def retain_dispatch(
        self,
        engine: ExecEngine,
        approved: ApprovedOrderIntent,
        spec: InstrumentRiskSpec,
        facts: PlanFacts,
        request: OrderRequest,
        record: DispatchRecord,
    ) -> None:
        del approved
        if engine is not self.job.engine:
            raise ValueError("SIMULATION_PLAN_ENGINE_CHANGED")
        self.job._specs[record.key] = spec  # noqa: SLF001 -- Same configured job owns this physical order/admission state.
        self.job._requests[record.key] = request  # noqa: SLF001 -- Same configured job owns this physical order/admission state.
        self.job._remainder[record.key] = facts.remainder_policy  # noqa: SLF001 -- Same configured job owns this physical order/admission state.


class ConfiguredSimulationJob:
    """Exclusive owner of one configured model, Risk graph and FULL job journal.

    The configuration/driver constructs the existing SimSettings, ManualClock,
    FaultScript, R11 inputs and policy. It serializes script changes through
    ``ownership`` too. Tool JSON supplies none of these dependencies.
    """

    def __init__(  # noqa: PLR0913 -- Explicit model/Risk/FULL/planning/protection owners; no guessed defaults.
        self,
        *,
        exchange: SimExchange,
        risk: RiskEngine,
        repository: MemoryRiskRepository,
        journal: DbJournal,
        plans: PlanInputs,
        uncertainty: ClockUncertainty,
        rows: tuple[WriteRow, ...],
        timing: ExecTiming,
        physical_clock: Clock,
        settle_window_ns: int,
        boot_id: str,
        protection_keys: ProtectionKeys,
    ) -> None:
        if (
            type(exchange) is not SimExchange
            or type(exchange.clock) is not ManualClock
            or type(risk) is not RiskEngine
            or type(repository) is not MemoryRiskRepository
            or risk._repository is not repository  # noqa: SLF001 -- Actual book owner, no caller approval.
            or journal.clock is not exchange.clock
            or exchange.scope.book is not RiskBook.SIMULATION
            or repository.read(RiskBook.SIMULATION) is None
            or type(settle_window_ns) is not int
            or settle_window_ns <= 0
        ):
            raise ValueError("CONFIGURED_SIMULATION_OWNERS_REQUIRED")
        self.exchange, self.risk, self.repository = exchange, risk, repository
        self.clock, self.physical_clock = exchange.clock, physical_clock
        self.decision_clock = RepositoryClock(repository)
        self.settle_window_ns = settle_window_ns
        self.journal = _Journal(journal.owner, timeout_ms=journal.timeout_ms)
        self.journal.job = self
        self.intake = IntentIntake(risk)
        self.ownership = asyncio.Lock()
        self._orders: dict[DispatchKey, OrderRecord] = {}
        self._reservation_ids: dict[DispatchKey, str] = {}
        self._approvals: dict[DispatchKey, ApprovedOrderIntent] = {}
        self._specs: dict[DispatchKey, InstrumentRiskSpec] = {}
        self._requests: dict[DispatchKey, OrderRequest] = {}
        self._remainder: dict[DispatchKey, RemainderPolicy] = {}
        self._origin_utc_ns = self.clock.now_utc_ns()
        self._origin_mono_ns = self.clock.monotonic_ns()
        self._tasks: set[asyncio.Task[ToolSubmission]] = set()
        self._drivers: set[asyncio.Task[None]] = set()
        self._errors: list[BaseException] = []
        self._actor: asyncio.Task[object] | None = None
        self._closed = False
        self._writer_retired = False
        self._close: asyncio.Task[None] | None = None
        self.engine = ExecEngine(
            clock=self.clock,
            journal=self.journal,
            writes=exchange,
            rows=rows,
            admission=self,
            plans=_Plans(self, plans),
            uncertainty=uncertainty,
            orders=self,
            oms=self,
            outcomes=self,
            occupancy=self,
            intake=self.intake,
            timing=timing,
            boot_id=boot_id,
            settlement=self,
            system=self.journal,
        )
        self.protection = ProtectionDesk(
            clock=self.clock,
            writer=self.engine,
            reads=self.exchange,
            keys=protection_keys,
        )
        self._protection_keys = protection_keys

    @property
    def retired(self) -> bool:
        # Operation outcomes are not physical borrowers. Only a successful real
        # task drain and WriterThread join/close establishes this observation.
        return self._writer_retired and not self._tasks and not self._drivers

    @property
    def operation_errors(self) -> tuple[BaseException, ...]:
        """Original outcome failures, retained independently of resource retirement."""
        return tuple(self._errors)

    async def submit(self, intent: TradeIntent, *, deadline_ns: int) -> ToolSubmission:
        if self._closed:
            raise ValueError("SIMULATION_JOB_CLOSED")
        if (
            intent.book is not RiskBook.SIMULATION
            or intent.origin is not IntentOrigin.AI
            or intent.action not in NEW_TRADE_ACTIONS
        ):
            raise SimulationRequestRefusedError("SIMULATION_AI_ENTRY_REQUIRED")
        task = asyncio.create_task(self._submit(intent, deadline_ns))
        self._tasks.add(task)
        task.add_done_callback(self._completed)
        # The set is physical work custody, not issued DATA membership. A
        # canceled socket cannot discard a writer/model operation in flight.
        return await asyncio.shield(task)

    async def _submit(self, intent: TradeIntent, deadline_ns: int) -> ToolSubmission:
        from trader.sys.service.tool_intake import ToolSubmission  # noqa: PLC0415 -- Return DTO after ToolIntake completes this composition import cycle.

        async with self.ownership:
            remaining = deadline_ns - self.physical_clock.monotonic_ns()
            if remaining <= 0:
                raise TimeoutError("SIMULATION_HANDOFF_EXPIRED")
            async with asyncio.timeout(remaining / 1_000_000_000):
                model_deadline = self.clock.monotonic_ns() + remaining
                await self.intake.evaluate(intent, self.occupied(intent))
                report = await self.engine.submit(intent, deadline_ns=model_deadline)
                if report.status is ExecStatus.UNKNOWN_OUTCOME:
                    # A lost initial response can follow a real execution. Use
                    # the original stored target and SAME handoff budget for one
                    # actual QUERY before draining protection; never retry TX2.
                    key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
                    record = self.journal.record(key)
                    if record is not None and self.journal.dispatch_state(key) == "SENT":
                        state = await self._query(record, deadline_ns=model_deadline)
                        if state not in (
                            None,
                            OrderState.CREATED,
                            OrderState.SENT,
                            OrderState.UNKNOWN,
                        ):
                            report = ExecutionReport(
                                intent.intent_id,
                                ExecStatus.RECORDED,
                                client_id=record.client_id,
                                order_state=state,
                            )
                await self._protect_fills(deadline_ns=model_deadline)
                result = self.intake.latest(intent)
                return ToolSubmission(
                    None if result is None or result.answer is None else result.answer.verdict,
                    report,
                )

    def _completed(self, task: asyncio.Task[ToolSubmission]) -> None:
        self._tasks.discard(task)
        if task.cancelled():
            self._errors.append(asyncio.CancelledError("SIMULATION_WORK_CANCELLED"))
        else:
            error = task.exception()
            if error is not None:
                self._errors.append(error)

    def occupied(self, intent: TradeIntent) -> OccupiedInstruments:
        del intent
        return OccupiedInstruments(
            {
                order.key: IntentOrigin.AI
                for order in self._orders.values()
                if order.state not in TERMINAL or self.exchange.cores[order.key].quantity != 0
            }
        )

    @asynccontextmanager
    async def admit(self, intent: TradeIntent) -> AsyncIterator[_Admitted]:
        async with self.repository.admission(RiskBook.SIMULATION):
            result = self.intake.latest(intent)
            answer = None if result is None else result.answer
            approval = None if answer is None else answer.approval
            reasons = () if answer is None else answer.verdict.reason_codes
            expected: AdmissionStamp | None = None
            refusal = (
                None if approval is not None else (reasons[0] if reasons else RiskCode.CALC_FAILURE)
            )
            if approval is not None and answer is not None:
                # Reuse the RiskEngine's actual retained receipt, original R11
                # collection/binding and governing-input comparison under the
                # real book lease. Clock/market Root identity is not compared.
                found = self.risk._prior(intent, answer)  # noqa: SLF001
                if found is not None:
                    known, under = found
                    read = await self.risk._reread(intent, under)  # noqa: SLF001
                    current = self.repository.read(RiskBook.SIMULATION)
                    if (
                        isinstance(read, _Reading)
                        and current is not None
                        and known.after == read.snapshot.stamp == current.stamp
                        and not self.risk._due(read.snapshot.ledger, under)  # noqa: SLF001
                        and not _moved(
                            intent, known, read.packet, read.snapshot, read.root.receipts
                        )
                    ):
                        expected = current.stamp
                if expected is None:
                    approval, refusal = None, RiskCode.CALC_FAILURE
            admitted = _Admitted(self, approval, refusal, asyncio.current_task(), expected)
            try:
                yield admitted
            finally:
                admitted.task = None

    def order(self, key: DispatchKey) -> OrderRecord | None:
        return self._orders.get(key)

    def check_available(self) -> None:
        if (
            self._closed
            and asyncio.current_task() not in self._tasks
            and asyncio.current_task() not in self._drivers
        ):
            raise ValueError("SIMULATION_JOB_CLOSED")

    def enter_primary(self, engine: ExecEngine) -> None:
        self.check_available()
        if engine is not self.engine or self._actor is not None:
            raise ValueError("SIMULATION_ENGINE_ALREADY_ACTIVE")
        self._actor = asyncio.current_task()

    def enter_system(self, engine: ExecEngine) -> None:
        self.enter_primary(engine)

    def leave(self, engine: ExecEngine) -> None:
        if engine is not self.engine or self._actor is not asyncio.current_task():
            raise ValueError("SIMULATION_ENGINE_OWNER_CHANGED")
        self._actor = None

    def _lifecycle(
        self,
        record: DispatchRecord,
        kind: ReservationEventKind,
        units: Fraction | None,
        digest: str,
    ) -> None:
        snapshot = self.repository.read(RiskBook.SIMULATION)
        reservation = self._reservation_ids[record.key]
        if snapshot is None or record.client_id is None:
            raise InvalidCommit("SIMULATION_CURRENT_LEDGER_REQUIRED")
        event = ReservationEvent(
            kind,
            f"sim:{kind.value}:{digest}",
            OrderBinding(RiskBook.SIMULATION, record.instrument, record.trade_id, record.client_id),
            units,
            digest,
        )
        change = (
            Dispatch(reservation, event)
            if kind is ReservationEventKind.DISPATCH
            else Fill(reservation, event)
            if kind is ReservationEventKind.FILL
            else Terminal(reservation, event)
        )
        applied = self.repository.apply_lifecycle(RiskBook.SIMULATION, snapshot.stamp, change)
        if not isinstance(applied, LifecycleApplied) or applied.faults:
            raise InvalidCommit("SIMULATION_LIFECYCLE_NOT_PUBLISHED")

    def _complete(
        self,
        record: DispatchRecord,
        evidence: OrderEvidence | LocalEvidence,
    ) -> tuple[OrderRecord, tuple[object, ...]]:
        original = self._orders[record.key]
        updated, effects = apply_evidence(original, evidence)
        digest = hashlib.sha256(repr(evidence).encode("utf-8")).hexdigest()
        terminal = updated.state
        if terminal is not None and terminal in TERMINAL:

            def close(writer: WriterConnection) -> None:
                require_full(writer)
                with writer.transaction():
                    self.journal.close_pending(
                        writer,
                        record.key,
                        state="OUTCOME",
                        outcome_class=terminal.value,
                        exchange_id=updated.order_id,
                    )

            self.journal.owner.call(close, wait_timeout_ms=self.journal.timeout_ms)
            self._lifecycle(
                record, ReservationEventKind.TERMINAL, Fraction(updated.cumulative_quantity), digest
            )
        elif updated.cumulative_quantity > original.cumulative_quantity:
            self._lifecycle(
                record,
                ReservationEventKind.FILL,
                Fraction(updated.cumulative_quantity - original.cumulative_quantity),
                digest,
            )
        self._orders[record.key] = updated
        return updated, effects

    async def never_sent(self, record: DispatchRecord, observed_ns: int) -> OrderState:
        # Only DbJournal's actual CREATED -> NOT_SENT path can release this entry.
        self.journal.never_sent(record.key)
        original = self._orders[record.key]
        updated, _effects = apply_evidence(
            original, LocalEvidence(LocalAction.NOT_SENT, observed_ns)
        )
        digest = hashlib.sha256(f"{record.request_hash}:NOT_SENT".encode("ascii")).hexdigest()
        self._lifecycle(record, ReservationEventKind.TERMINAL, Fraction(0), digest)
        self._orders[record.key] = updated
        return OrderState.REJECTED

    async def observed(self, record: DispatchRecord, evidence: OrderEvidence) -> OrderState | None:
        if evidence.client_id != record.client_id or record.client_id is None:
            raise ValueError("SIMULATION_OBSERVATION_TARGET_CHANGED")
        return await self._query(record, deadline_ns=record.horizon_local_ns)

    async def _query(self, record: DispatchRecord, *, deadline_ns: int) -> OrderState | None:
        if record.client_id is None:
            raise ValueError("SIMULATION_QUERY_TARGET_REQUIRED")
        # A real public query, no model advance or assumed terminal outcome.
        result = await self.exchange.order_by_client_id(
            record.instrument, record.client_id, deadline_ns=deadline_ns
        )
        current = OrderEvidence(
            source=EvidenceSource.QUERY,
            scope=record.scope,
            key=record.instrument,
            family=record.family,
            client_id=record.client_id,
            observed_mono_ns=self.clock.monotonic_ns(),
            result=result,
        )
        return self._complete(record, current)[0].state

    async def _protect_fills(self, *, deadline_ns: int) -> None:
        """Consume the actual model fills through the existing E12 protection desk.

        Called after ExecEngine released its original per-instrument lock. The
        same engine's SYSTEM path places/verifies reduce-only protection, with
        the original first-fill deadline. No no-op effect acknowledgements.
        """
        timers_progressed = False
        for key, order in tuple(self._orders.items()):
            if order.cumulative_quantity == 0:
                continue
            record = self.journal.record(key)
            if record is None:
                raise ValueError("SIMULATION_FILLED_DISPATCH_MISSING")
            result = await self.exchange.fills_since(
                order.key,
                self._origin_utc_ns // NS_PER_MS,
                until_ms=None,
                deadline_ns=deadline_ns,
            )
            if result.snapshot is None:
                raise ValueError("SIMULATION_FILL_QUERY_UNAVAILABLE")
            fills = tuple(fill for fill in result.snapshot if fill.client_id == order.client_id)
            quantity = sum((fill.quantity for fill in fills), Decimal(0))
            if not fills or quantity != order.cumulative_quantity:
                raise ValueError("SIMULATION_ACTUAL_FILL_JOIN_REQUIRED")
            trade_id = "trd_" + key.intent_id.removeprefix("ti_")
            existing = next(
                (cover for cover in self.protection.covers() if cover.trade.trade_id == trade_id),
                None,
            )
            if existing is not None:
                own_reducing_ids = {
                    own.client_id
                    for dispatch in self.journal.load_keys()
                    if (own := self.journal.record(dispatch)) is not None
                    and own.trade_id == trade_id
                    and own.scope == order.scope
                    and own.instrument == order.key
                    and (
                        own.reduce_only
                        # A stored whole-position conditional has no quantity
                        # or reduceOnly flag; its real triggered child reduces.
                        or (own.kind is JournalOrderKind.ALGO and own.quantity is None)
                    )
                    and own.client_id is not None
                }
                owned = tuple(
                    fill
                    for fill in result.snapshot
                    if fill.client_id == order.client_id or fill.client_id in own_reducing_ids
                )
                status = await self.protection.on_fills(trade_id, owned)
                if status not in (ProtectionStatus.VERIFIED, ProtectionStatus.FLAT):
                    # Identical fills do not emit PROTECT_FILL. Progress the
                    # existing desk's owned read/timer lifecycle once, using
                    # its ORIGINAL first-fill deadline and retry/close rules.
                    if not timers_progressed:
                        await self.protection.tick()
                        timers_progressed = True
                    status = existing.status
                if status not in (ProtectionStatus.VERIFIED, ProtectionStatus.FLAT):
                    raise SimulationProtectionHeldError("SIMULATION_ACTUAL_PROTECTION_PENDING")
                continue
            approved, request = self._approvals[key], self._requests[key]
            if request.envelope is None:
                raise ValueError("SIMULATION_ORIGINAL_ENTRY_ENVELOPE_REQUIRED")
            # Event time is millisecond-rounded downward; the known job origin
            # bounds its lower end. Neither a later QUERY nor its receipt renews
            # the first-fill budget.
            first_ns = max(
                self._origin_mono_ns,
                self._origin_mono_ns
                + min(fill.event_time_ms for fill in fills) * NS_PER_MS
                - self._origin_utc_ns,
            )
            trade = TradeRecord(
                trade_id=trade_id,
                scope=order.scope,
                key=order.key,
                family=order.family,
                state=TradeState.OPENING,
                entry_client_id=order.client_id,
                entry_client_ids=(order.client_id,),
                entry_side=approved.side,
                reference_price=fills[0].price,
                stop=approved.stop,
                filled_quantity=quantity,
                fill_ids=tuple((f.order_id, f.trade_id) for f in fills),
                first_fill_mono_ns=first_ns,
                protection_deadline_mono_ns=first_ns
                + self._protection_keys.verify_deadline_ms * NS_PER_MS,
                protection_verified_mono_ns=None,
                last_reconcile_mono_ns=None,
                closing_client_id=None,
                closing_order_id=None,
                entry_to_stop_window_ns=None,
                slippage_bps=None,
                verification_latency_ns=None,
            )
            status = await self.protection.protect(
                TradeBinding(
                    trade=trade,
                    intent_id=key.intent_id,
                    spec=self._specs[key],
                    capabilities=self.exchange.capabilities(order.key),
                    envelope=replace(request.envelope, effect=GateEffect.RISK_REDUCING),
                    remainder_policy=self._remainder[key],
                ),
                fills,
            )
            if status not in (ProtectionStatus.VERIFIED, ProtectionStatus.FLAT):
                raise SimulationProtectionHeldError("SIMULATION_ACTUAL_PROTECTION_PENDING")

    async def advance_to(self, utc_ns: int, *, deadline_ns: int) -> None:
        """Configured script owner only; no Tool verb advances the model or clock."""
        await self._drive(utc_ns, deadline_ns=deadline_ns)

    async def observe_frame(
        self,
        key: InstrumentKey,
        frame: MarketFrame,
        *,
        book_sequence: int | None = None,
        deadline_ns: int,
    ) -> None:
        """Original book observation plus query/protection under the same ownership."""
        await self._drive(
            frame.utc_ns,
            deadline_ns=deadline_ns,
            observe=partial(self.exchange.observe, key, frame, book_sequence=book_sequence),
        )

    async def observe_trade(
        self,
        key: InstrumentKey,
        trade: CoreTrade,
        *,
        available_ns: int,
        deadline_ns: int,
    ) -> None:
        """Keep original event UTC, native sequence and availability separate."""
        await self._drive(
            available_ns,
            deadline_ns=deadline_ns,
            observe=partial(self.exchange.observe_trade, key, trade, available_ns=available_ns),
        )

    async def _drive(
        self,
        utc_ns: int,
        *,
        deadline_ns: int,
        observe: Callable[[], None] | None = None,
    ) -> None:
        if self._closed:
            raise ValueError("SIMULATION_JOB_CLOSED")
        task = asyncio.create_task(
            self._advance_to(utc_ns, deadline_ns=deadline_ns, observe=observe)
        )
        self._drivers.add(task)
        task.add_done_callback(self._driver_completed)
        await asyncio.shield(task)

    def _driver_completed(self, task: asyncio.Task[None]) -> None:
        self._drivers.discard(task)
        if task.cancelled():
            self._errors.append(asyncio.CancelledError("SIMULATION_DRIVER_CANCELLED"))
        else:
            error = task.exception()
            if error is not None:
                self._errors.append(error)

    async def _advance_to(
        self,
        utc_ns: int,
        *,
        deadline_ns: int,
        observe: Callable[[], None] | None = None,
    ) -> None:
        async with self.ownership:
            remaining = deadline_ns - self.physical_clock.monotonic_ns()
            if remaining <= 0:
                raise TimeoutError("SIMULATION_DRIVER_BUDGET_EXPIRED")
            async with asyncio.timeout(remaining / 1_000_000_000):
                if observe is None:
                    self.exchange.advance_to(utc_ns)
                else:
                    observe()
                read_deadline = self.clock.monotonic_ns() + remaining
                for key, order in tuple(self._orders.items()):
                    record = self.journal.record(key)
                    if record is not None and order.state not in TERMINAL:
                        await self._query(record, deadline_ns=read_deadline)
                await self._protect_fills(deadline_ns=read_deadline)

    def acknowledge(
        self,
        key: DispatchKey,
        order: OrderRecord,
        evidence: OrderEvidence,
    ) -> OrderTransition:
        if self._orders.get(key) != order:
            raise ValueError("SIMULATION_ORDER_CHANGED")
        record = self.journal.record(key)
        if record is None:
            raise ValueError("SIMULATION_DISPATCH_MISSING")
        updated, _effects = self._complete(record, evidence)
        return OrderTransition(updated, ())

    def outcome(
        self,
        key: DispatchKey,
        order: OrderRecord,
        evidence: OrderEvidence | LocalEvidence,
    ) -> OrderOutcomeTransition:
        if self._orders.get(key) != order:
            raise ValueError("SIMULATION_ORDER_CHANGED")
        record = self.journal.record(key)
        if record is None:
            raise ValueError("SIMULATION_DISPATCH_MISSING")
        updated, _effects = self._complete(record, evidence)
        snapshot = self.repository.read(RiskBook.SIMULATION)
        if snapshot is None:
            raise ValueError("SIMULATION_LEDGER_MISSING")
        return OrderOutcomeTransition(updated, (), snapshot.ledger, self._reservation_ids[key])

    async def _retire(self) -> None:
        pending = (*self._tasks, *self._drivers)
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        # No cancellation or release of SENT/unknown reservations is invented.
        await asyncio.to_thread(self.journal.owner.close)
        self._writer_retired = True  # Only after the original physical close returns.
        unexpected = tuple(
            error
            for error in self._errors
            if not isinstance(error, (TimeoutError, SimulationProtectionHeldError))
        )
        if unexpected:
            raise BaseExceptionGroup("SIMULATION_JOB_FAILED", unexpected)

    async def close(self) -> None:
        self._closed = True
        if self._close is None:
            self._close = asyncio.create_task(self._retire())
        await asyncio.shield(self._close)
