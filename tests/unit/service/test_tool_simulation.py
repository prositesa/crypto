"""Configured SIM uses real Risk, FULL DbJournal, ExecEngine and the surviving model."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, contextmanager
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.e11_support import TIMING, Uncertainty
from tests.unit.execution.e12_support import KEYS
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.risk.test_engine_evaluate import RELEASE, Source, _world
from tests.unit.risk.test_engine_rules import protective
from tests.unit.service.test_paper_brain_authority import published_authorities
from tests.unit.service.test_tool_sock import frame as tool_frame
from tests.unit.sim import frame, profile
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.sim.exchange import SimExchange
from trader.adapters.sim.scripts import Fault, FaultKind, FaultScript
from trader.adapters.sim.settings import SimCapital, SimSettings
from trader.execution import engine as original_engine
from trader.execution.engine import ExecStatus
from trader.execution.protection import ProtectionStatus
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.engine import RiskEngine
from trader.risk.memory_store import (
    EvaluationRequest,
    MemoryRiskRepository,
    PreparedStateEvents,
    StateEventsCommitted,
)
from trader.store import core_database_settings
from trader.store.journal_db import DbJournal
from trader.store.writer_thread import WriterThread
from trader.sys.service import tool_simulation as original_simulation
from trader.sys.service.tool_intake import ToolIntake
from trader.sys.service.tool_simulation import (
    ConfiguredSimulationJob,
    SimulationProtectionHeldError,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ClockOffsetPolicy, ManualClock
from trader_domain.exec_ids import ClientIdRole
from trader_domain.exec_machine import OrderState
from trader_domain.exec_plan import PlanFacts, RemainderPolicy
from trader_domain.guard_wire import GuardFacts
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import plain_object
from trader_domain.risk_reservations import empty_ledger, reservation_views
from trader_domain.risk_state import (
    RiskObservation,
    RiskPolicy,
    TripKind,
    evaluate_trips,
    transition_records,
)
from trader_domain.tool_wire import ToolErrorCode
from trader_domain.tool_wire import decode_request as decode_tool_request
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
    from pathlib import Path
    from typing import Any

    from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.risk_inputs import InstrumentRiskSpec
    from trader_domain.risk_verdict import ApprovedOrderIntent


class ExchangeTime:
    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock

    async def server_time_ms(self) -> int:
        return self.clock.now_utc_ns() // NS_PER_MS


class Plans:
    def __init__(
        self,
        exchange: SimExchange,
        repository: MemoryRiskRepository,
        intent: TradeIntent,
        spec: InstrumentRiskSpec,
        *,
        planning_hook: Callable[[], Awaitable[None]] | None = None,
        remainder_policy: RemainderPolicy = RemainderPolicy.CANCEL_AFTER_FIRST_FILL,
    ) -> None:
        self.exchange, self.repository, self.intent, self.spec = exchange, repository, intent, spec
        self.planning_hook = planning_hook
        self.remainder_policy = remainder_policy

    async def inputs(
        self, approved: ApprovedOrderIntent, key: DispatchKey, *, deadline_ns: int
    ) -> tuple[InstrumentRiskSpec, PlanFacts] | None:
        if self.exchange.clock.monotonic_ns() >= deadline_ns:
            return None
        current = self.exchange.cores[approved.key].frame
        known = self.repository.lookup(EvaluationRequest(self.intent))
        if current is None or known is None or not current.asks:
            return None
        if self.planning_hook is not None:
            hook, self.planning_hook = self.planning_hook, None
            await hook()
        return self.spec, PlanFacts(
            scope=self.exchange.scope,
            capabilities=self.exchange.capabilities(approved.key),
            dispatch_key=key,
            role=ClientIdRole.ENT,
            revision=0,
            reference_price=current.mark_price,
            mark_price=current.mark_price,
            liquidation_price=known.answer.verdict.liq_price_estimate,
            best_opposite=current.asks[0].price,
            max_slippage_bps=Decimal(15),
            now_utc_ns=self.exchange.clock.now_utc_ns(),
            now_mono_ns=self.exchange.clock.monotonic_ns(),
            gtd_s=300,
            gtx_ttl_s=300,
            resting_allowed=True,
            remainder_policy=self.remainder_policy,
            protection_deadline_mono_ns=deadline_ns,
        )


@contextmanager
def _original_simulation_return_observation(job: ConfiguredSimulationJob) -> Iterator[None]:
    # NEVERMERGE: one selected original failure; no task, clock or source reads.

    rows: list[str] = []

    def note(stage: str, value: object) -> None:
        if len(rows) < 16:
            code = (
                value.value if isinstance(value, original_engine.RiskCode) else type(value).__name__
            )
            rows.append(stage + ":" + code)

    stored = original_engine.ExecEngine._stored
    admit = original_simulation.ConfiguredSimulationJob.admit
    commit = original_simulation._Admitted.commit
    builder = original_engine.build_write_request

    async def observed_stored(engine: Any, *args: Any, **kwargs: Any) -> Any:
        result = await stored(engine, *args, **kwargs)
        if engine is job.engine:
            note("stored.return", result)
        return result

    @asynccontextmanager
    async def observed_admit(owner: Any, *args: Any, **kwargs: Any) -> AsyncIterator[Any]:
        async with admit(owner, *args, **kwargs) as actual:
            if owner is job:
                note("admit.approval", actual.approval)
                note("admit.refusal", actual.refusal)
            yield actual

    def observed_commit(actual: Any, *args: Any, **kwargs: Any) -> Any:
        result = commit(actual, *args, **kwargs)
        if actual.owner is job:
            note("commit.return", result)
        return result

    def observed_builder(*args: Any, **kwargs: Any) -> Any:
        try:
            return builder(*args, **kwargs)
        except original_engine.WriteBuildError as error:
            # All original builder codes are fixed local literals. Preserve
            # the same exception and record only its existing bounded code.
            code = error.args[0] if error.args else None
            rows.append(
                "builder.error:"
                + (code if type(code) is str and len(code) <= 128 else type(error).__name__)
            ) if len(rows) < 16 else None
            raise

    with pytest.MonkeyPatch.context() as observation:
        observation.setattr(original_engine.ExecEngine, "_stored", observed_stored)
        observation.setattr(original_simulation.ConfiguredSimulationJob, "admit", observed_admit)
        observation.setattr(original_simulation._Admitted, "commit", observed_commit)
        observation.setattr(original_engine, "build_write_request", observed_builder)
        try:
            yield
        except BaseException as original:
            original.add_note("E18-SIM-ORIGINAL-RETURN " + " | ".join(rows))
            raise


@asynccontextmanager
async def simulation_case(
    tmp_path: Path,
    *,
    lost_response: bool = False,
    first_cross: bool = False,
    initial_depth: str = "10",
    risk_fraction: str = "0.001",
    planning_hook: Callable[[], Awaitable[None]] | None = None,
    remainder_policy: RemainderPolicy = RemainderPolicy.CANCEL_AFTER_FIRST_FILL,
) -> AsyncIterator[tuple[ConfiguredSimulationJob, TradeIntent, Source]]:
    world = _world(on_book(entry_case(), RiskBook.SIMULATION))
    clock = ManualClock(world.inputs.now_utc_ns, 10_000_000_000)
    with published_authorities(tmp_path / "brain", clock, RiskBook.SIMULATION) as (
        authorities,
        decision_id,
    ):
        assert decision_id is not None
        registered = authorities.for_book(RiskBook.SIMULATION).registered_authorities()
        grant = registered[decision_id]
        guard = world.policy.guard
        assert isinstance(
            guard, GuardFacts
        )  # entry_case supplies the explicit virtual guard dataclass.
        world = replace(
            world,
            policy=replace(
                world.policy,
                guard=replace(guard, registered_authorities=registered),
            ),
        )
        document = plain_object(world.intents[0])
        document.update(
            origin="AI",
            decision_id=decision_id,
            authority_ref=decision_id,
            authority_kind="PLAN",
            authority_valid_until_utc_ns=grant.valid_until_utc_ns,
            authority_scope={
                "symbols": ["BTCUSDT"],
                "clusters": [],
                "families": [],
                "excluded_symbols": [],
                "sides": ["LONG"],
            },
            sizing={"basis": "RISK_FRACTION", "value": risk_fraction},
            time_in_force="GTC",
        )
        intent = TradeIntent.model_validate_json(canonical_bytes(document), strict=True)
        world = replace(world, intents=(intent,))
        repository = MemoryRiskRepository(
            states=(world.state,),
            ledgers=(empty_ledger(RiskBook.SIMULATION),),
            clock_config=OwnedClockConfig(
                source=VenueId.BINANCE,
                policy=ClockOffsetPolicy(sample_count=1),
                clock=clock,
                time_source=ExchangeTime(clock),
            ),
        )
        await repository.clock_source().probe_once()
        source = Source(world, repository)
        risk = RiskEngine(repository, source, release_sha256=RELEASE)
        p = profile()
        exchange = SimExchange(
            SimSettings(
                scope=p.capabilities.scope,
                profiles=(p,),
                capital=(
                    SimCapital(
                        key=p.key,
                        wallet=Decimal(10_000),
                        isolated_collateral=Decimal(10_000),
                        leverage=2,
                    ),
                ),
                dual_side_position=False,
                multi_assets_margin=False,
                closed_client_id_reusable=False,
            ),
            clock,
            FaultScript(
                (Fault(FaultKind.DROP_RESPONSE, "submit_order", 0, None),) if lost_response else ()
            ),
        )
        price = intent.entry_price
        assert price is not None
        exchange.observe(
            p.key,
            frame(
                now=clock.now_utc_ns(),
                mark=str(price),
                contract=str(price),
                bids=((str(price - 1), "10"),),
                asks=((str(price if lost_response or first_cross else price + 1), initial_depth),),
            ),
        )
        data = tmp_path / "job"
        data.mkdir(mode=0o700)
        writer = WriterThread(
            core_database_settings(data, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
        )
        job = ConfiguredSimulationJob(
            exchange=exchange,
            risk=risk,
            repository=repository,
            journal=DbJournal(writer, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            plans=Plans(
                exchange,
                repository,
                intent,
                world.inputs.instruments[0],
                planning_hook=planning_hook,
                remainder_policy=remainder_policy,
            ),
            uncertainty=Uncertainty(),
            rows=WRITE_TABLE,
            timing=TIMING,
            physical_clock=clock,
            settle_window_ns=KEYS.settle_window_ms * NS_PER_MS,
            boot_id="configured-simulation",
            protection_keys=KEYS,
        )
        try:
            with _original_simulation_return_observation(job):
                yield job, intent, source
        finally:
            await job.close()


@pytest.mark.parametrize("lost_response", [False, True])
def test_configured_ai_sim_order_full_idempotence_and_later_real_fill_protection(
    tmp_path: Path,
    lost_response: bool,
) -> None:
    async def scenario() -> None:
        async with simulation_case(tmp_path, lost_response=lost_response) as (job, intent, _source):
            clock, exchange = job.clock, job.exchange
            repository, writer = job.repository, job.journal.owner
            p = profile()
            price = intent.entry_price
            assert price is not None
            deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            first = await job.submit(intent, deadline_ns=deadline)
            assert first.verdict is not None
            assert first.report.status is ExecStatus.RECORDED
            assert first.report.code is None
            assert first.report.order_state is (
                OrderState.FILLED if lost_response else OrderState.ACKED
            )
            all_saved = tuple(job.journal.load_keys())
            saved = tuple(key for key in all_saved if key.purpose.value == "PRIMARY")
            assert len(saved) == 1
            assert job.journal.dispatch_state(saved[0]) == ("OUTCOME" if lost_response else "SENT")
            assert sum(row.operation == "submit_order" for row in exchange.log) == 1
            if lost_response:
                assert (
                    job.protection.cover("trd_" + intent.intent_id.removeprefix("ti_")).status
                    is ProtectionStatus.VERIFIED
                )
            duplicate = await job.submit(intent, deadline_ns=deadline)
            assert duplicate.report.status is ExecStatus.DUPLICATE
            assert tuple(job.journal.load_keys()) == all_saved
            assert sum(row.operation == "submit_order" for row in exchange.log) == 1
            # Real script/frame movement fills the original resting order.
            # The job then queries it and runs the same E12 desk/SYSTEM engine.
            exchange.observe(
                p.key,
                frame(
                    sequence=2,
                    now=clock.now_utc_ns(),
                    mark=str(price),
                    contract=str(price),
                    bids=((str(price - 1), "10"),),
                    asks=((str(price), "10"),),
                ),
            )
            await job.advance_to(clock.now_utc_ns(), deadline_ns=deadline)
            actual = job.order(saved[0])
            assert actual is not None
            assert actual.state is OrderState.FILLED
            assert job.journal.dispatch_state(saved[0]) == "OUTCOME"
            cover = job.protection.cover("trd_" + intent.intent_id.removeprefix("ti_"))
            assert cover.status is ProtectionStatus.VERIFIED
            current = repository.read(RiskBook.SIMULATION)
            assert current is not None
            views = reservation_views(current.ledger).views
            assert views
            assert all(item.dispatched for item in views)
            assert all(item.quantity > 0 for item in views)  # filled money remains held
            assert writer.call(lambda db: db.query('SELECT count(*) FROM "order"')) == [(0,)]
            assert not job.retired
        assert job.retired

    asyncio.run(scenario())


@pytest.mark.parametrize("publication", ["state_trip", "clock_only"])
def test_real_publication_during_plan_await_is_rechecked_before_sim_tx1(
    tmp_path: Path,
    publication: str,
) -> None:
    async def scenario() -> None:
        entered, release = asyncio.Event(), asyncio.Event()

        async def pause_plan() -> None:
            entered.set()
            await release.wait()

        async with simulation_case(tmp_path, planning_hook=pause_plan) as (job, intent, _source):
            deadline = job.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            observer = asyncio.create_task(job.submit(intent, deadline_ns=deadline))
            try:
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await entered.wait()
                before = job.repository.read(RiskBook.SIMULATION)
                assert before is not None
                if publication == "state_trip":
                    async with job.repository.admission(RiskBook.SIMULATION):
                        state = before.states[0]
                        stopped = evaluate_trips(
                            state,
                            RiskObservation(
                                now_ns=job.clock.now_utc_ns(),
                                equity=state.ledger.equity,
                                active_conditions=(TripKind.ENGINE_FAULT,),
                            ),
                            RiskPolicy(),
                        )
                        records = transition_records(
                            stopped,
                            at_utc_ns=job.clock.now_utc_ns(),
                            prev_hash=before.stamp.audit_head,
                        )
                        actual = job.repository.commit_state_events(
                            PreparedStateEvents(
                                before.stamp,
                                (stopped.state,),
                                records,
                            )
                        )
                        assert isinstance(actual, StateEventsCommitted)
                else:
                    await job.repository.clock_source().probe_once()
                after = job.repository.read(RiskBook.SIMULATION)
                assert after is not None
                assert after.ledger == before.ledger  # real reservation survives either publication
                assert (after.stamp != before.stamp) == (publication == "state_trip")
            finally:
                release.set()
            result = await observer
            if publication == "state_trip":
                assert result.report.status is ExecStatus.REFUSED
                assert tuple(job.journal.load_keys()) == ()
                assert not any(row.operation == "submit_order" for row in job.exchange.log)
            else:
                assert result.report.status is ExecStatus.RECORDED
                assert result.report.order_state is OrderState.ACKED
                assert sum(row.operation == "submit_order" for row in job.exchange.log) == 1

    asyncio.run(scenario())


def test_later_unique_partial_and_reducing_fills_advance_same_actual_cover(tmp_path: Path) -> None:
    async def scenario() -> None:
        async with simulation_case(
            tmp_path,
            first_cross=True,
            initial_depth="0.001",
            risk_fraction="0.002",
            remainder_policy=RemainderPolicy.KEEP_UNTIL_EXPIRY,
        ) as (job, intent, _source):
            clock, exchange = job.clock, job.exchange
            price = intent.entry_price
            assert price is not None
            deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            first = await job.submit(intent, deadline_ns=deadline)
            assert first.report.order_state is OrderState.PARTIALLY_FILLED
            trade_id = "trd_" + intent.intent_id.removeprefix("ti_")
            cover = job.protection.cover(trade_id)
            first_quantity, first_deadline = cover.trade.filled_quantity, cover.deadline_mono_ns
            assert first_quantity == Decimal("0.001")
            assert cover.status is ProtectionStatus.VERIFIED
            await job.advance_to(clock.now_utc_ns() + NS_PER_MS, deadline_ns=deadline)
            exchange.observe(
                profile().key,
                frame(
                    sequence=2,
                    now=clock.now_utc_ns(),
                    mark=str(price),
                    contract=str(price),
                    bids=((str(price - 1), "10"),),
                    asks=((str(price), "10"),),
                ),
            )
            await job.advance_to(clock.now_utc_ns(), deadline_ns=deadline)
            assert job.protection.cover(trade_id) is cover
            assert cover.trade.filled_quantity > first_quantity
            assert len(cover.trade.fill_ids) >= 2
            assert cover.deadline_mono_ns == first_deadline
            assert cover.status is ProtectionStatus.VERIFIED
            await job.advance_to(clock.now_utc_ns() + NS_PER_MS, deadline_ns=deadline)
            stop = cover.trade.stop.trigger_price
            exchange.observe(
                profile().key,
                frame(
                    sequence=3,
                    now=clock.now_utc_ns(),
                    mark=str(stop - 10),
                    contract=str(stop - 10),
                    bids=((str(stop - 11), "10"),),
                    asks=((str(stop - 9), "10"),),
                ),
            )
            await job.advance_to(clock.now_utc_ns(), deadline_ns=deadline)
            assert exchange.cores[profile().key].quantity == 0
            assert cover.trade.reduced_quantity == cover.trade.filled_quantity
            assert cover.trade.open_quantity == 0
            assert cover.deadline_mono_ns == first_deadline

    asyncio.run(scenario())


class JobBackend:
    def __init__(self, job: ConfiguredSimulationJob, *, expire_handoff: bool = False) -> None:
        self.job, self.expire_handoff = job, expire_handoff

    async def submit_tool(self, intent: TradeIntent, *, deadline_ns: int) -> object:
        if self.expire_handoff:
            self.job.clock.advance_ns(deadline_ns - self.job.clock.monotonic_ns())
        return await self.job.submit(intent, deadline_ns=deadline_ns)


def test_handled_actual_handoff_timeout_does_not_claim_live_physical_borrowers(
    tmp_path: Path,
) -> None:

    async def scenario() -> None:
        async with simulation_case(tmp_path) as (job, intent, _source):
            backend = JobBackend(job, expire_handoff=True)
            intake = ToolIntake(
                cast("ProductionExecutionBootstrap", backend),
                job.clock,
                maximum_per_minute=10,
                report_wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            reply = await intake.handle(decode_tool_request(tool_frame(intent)))
            assert reply.error is ToolErrorCode.UNAVAILABLE
            assert any(isinstance(error, TimeoutError) for error in job.operation_errors)
            assert not job.retired
            assert not job.journal.owner.closed
        # Async context exit mutates the actual owner; re-read its current facts
        # rather than retaining the pre-close observations narrowed above.
        closed_job = job
        assert closed_job.retired
        assert closed_job.journal.owner.closed
        assert any(isinstance(error, TimeoutError) for error in closed_job.operation_errors)

    asyncio.run(scenario())


def test_valid_unsupported_sim_action_is_structured_and_creates_no_work(tmp_path: Path) -> None:

    async def scenario() -> None:
        async with simulation_case(tmp_path) as (job, _intent, _source):
            intake = ToolIntake(
                cast("ProductionExecutionBootstrap", JobBackend(job)),
                job.clock,
                maximum_per_minute=10,
                report_wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            request = protective("REDUCE", book="SIMULATION", origin="AI")
            reply = await intake.handle(decode_tool_request(tool_frame(request)))
            assert reply.error is ToolErrorCode.ACTION_REFUSED
            assert reply.execution is None
            assert reply.risk is None
            assert tuple(job.journal.load_keys()) == ()
            assert not job.exchange.log
            assert not job.operation_errors
        assert job.retired

    asyncio.run(scenario())


def test_real_writer_close_failure_keeps_retirement_unconfirmed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    failure = OSError("controlled writer close failure")

    async def scenario() -> None:
        # The context's final close observes the SAME failed physical close task.
        # The original writer is explicitly reaped below as test-owned cleanup.
        async def failed_lifetime() -> None:
            async with simulation_case(tmp_path) as (job, _intent, _source):
                writer = job.journal.owner
                original_close = writer.close

                def close_failure() -> None:
                    raise failure

                try:
                    with monkeypatch.context() as changed:
                        changed.setattr(writer, "close", close_failure)
                        with pytest.raises(
                            OSError, match="controlled writer close failure"
                        ) as observed:
                            await job.close()
                        assert observed.value is failure
                        assert not job.retired
                        assert not writer.closed
                finally:
                    await asyncio.to_thread(original_close)
                    assert writer.closed

        with pytest.raises(OSError, match="controlled writer close failure") as final:
            await failed_lifetime()
        assert final.value is failure

    asyncio.run(scenario())


def test_transient_first_cover_read_failure_recovers_with_same_fills_and_deadline(
    tmp_path: Path,
) -> None:

    async def scenario() -> None:
        async with simulation_case(tmp_path, first_cross=True) as (job, intent, _source):
            clock, exchange = job.clock, job.exchange
            # Actual first stop placement succeeds; only its real algo-store
            # verification read fails. No healthy/status value is injected.
            exchange.faults = FaultScript((Fault(FaultKind.REFUSE_503, "working_algos", 0, None),))
            deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            with pytest.raises(SimulationProtectionHeldError):
                await job.submit(intent, deadline_ns=deadline)
            trade_id = "trd_" + intent.intent_id.removeprefix("ti_")
            cover = job.protection.cover(trade_id)
            assert cover.status is ProtectionStatus.UNKNOWN
            assert cover.algo is not None
            original_deadline = cover.deadline_mono_ns
            original_first_fill = cover.trade.first_fill_mono_ns
            original_fills = cover.trade.fill_ids
            original_quantity = cover.trade.filled_quantity
            assert original_quantity > 0
            assert sum(row.operation == "submit_algo" for row in exchange.log) == 1
            # The one real REFUSE_503 has been consumed. No further fill, new
            # frame, new stop or request is needed for the recovered read.
            await job.advance_to(clock.now_utc_ns() + NS_PER_MS, deadline_ns=deadline)
            recovered = job.protection.cover(trade_id)
            assert recovered is cover
            assert recovered.status is ProtectionStatus.VERIFIED
            assert recovered.trade.fill_ids == original_fills
            assert cover.trade.filled_quantity == original_quantity
            assert cover.trade.first_fill_mono_ns == original_first_fill
            assert cover.deadline_mono_ns == original_deadline
            assert cover.trade.protection_deadline_mono_ns == original_deadline
            assert sum(row.operation == "submit_algo" for row in exchange.log) == 1
            assert sum(row.operation == "submit_order" for row in exchange.log) == 1
        assert job.retired

    asyncio.run(scenario())
