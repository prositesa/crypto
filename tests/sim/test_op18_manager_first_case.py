"""First OP18 case: actual configured SIM fill, manager and original Risk boundary.

The existing actual SimExchange/Risk/Exec/Desk/FULL job is unchanged. The existing
Writer-backed Core fixture only journals the manager on that SAME Writer; it
supplies no approval, receipt or TradeRecord. The execution observer stops before
physical write rather than inventing a completion or an original authority cap.
The first assertion requires the original real Risk result to admit the actual
manager intent. Its result must be measured before any input-source repair.
"""

from __future__ import annotations

import asyncio
from contextlib import suppress
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.position.support import make_facts, make_profile, reading
from tests.unit.position.test_native_journal import _CoreOwner
from tests.unit.service.test_tool_simulation import simulation_case
from tests.unit.sim import frame
from trader.execution.protection import ProtectionStatus
from trader.positions.manager import (
    EventKind,
    ExecutionAvailability,
    ExecutionProgress,
    ManagedTrade,
    ManagementEvent,
    PositionManager,
)
from trader.positions.native_journal import NativeManagementJournal
from trader_domain.clock import NS_PER_MS
from trader_domain.manage_params import KEY_TRAIL_MIN_INTERVAL_S, MANAGE_FIXED_NUMBERS
from trader_domain.manage_vocab import EvidenceKind, ManageAction, ManageFilters, Truth
from trader_domain.risk_money import funding_model_of
from trader_domain.risk_verdict import VerdictDecision

if TYPE_CHECKING:
    from pathlib import Path

    from trader.execution.protection import Cover
    from trader.risk.engine import RiskEngine
    from trader.sys.service.tool_simulation import ConfiguredSimulationJob
    from trader_domain.management_command import ManagementRequest
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.risk_ports import GateAnswer
    from trader_domain.risk_verdict import FeasibilityAnswer


class _ActualRisk:
    def __init__(self, original: RiskEngine) -> None:
        self.original = original
        self.answers: list[tuple[TradeIntent, GateAnswer]] = []

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        answer = await self.original.evaluate(intent)
        self.answers.append((intent, answer))
        return answer

    async def dry_run(self, intent: TradeIntent) -> GateAnswer:
        return await self.original.dry_run(intent)

    async def recheck(self, intent: TradeIntent, prior: GateAnswer) -> GateAnswer:
        return await self.original.recheck(intent, prior)

    async def feasibility(self, intent: TradeIntent) -> FeasibilityAnswer:
        return await self.original.feasibility(intent)


class _ExchangeClock:
    """The same actual corrected repository read; unknown never means host UTC."""

    def __init__(self, job: ConfiguredSimulationJob) -> None:
        self.original = job.decision_clock

    def corrected_utc_ns(self) -> int:
        now = self.original.now_utc_ns()
        if now is None:
            raise RuntimeError("original exchange-corrected management clock unavailable")
        return now


class _BeforeSystemError(Exception):
    """Observed only; never an execution result or a send permission."""


class _PhysicalBoundary:
    def __init__(self) -> None:
        self.commands: list[tuple[ManagementRequest, GateAnswer]] = []

    async def submit(self, command: ManagementRequest, answer: GateAnswer) -> ExecutionProgress:
        self.commands.append((command, answer))
        raise _BeforeSystemError

    async def status(self, command: ManagementRequest) -> ExecutionProgress:
        raise _BeforeSystemError(command.intent.intent_id)


async def _finish_original(task: asyncio.Task[bytes | None]) -> None:
    cancellation: asyncio.CancelledError | None = None
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError as error:
            cancellation = error
        except BaseException:
            if not task.done():
                raise
    try:
        task.result()
    except BaseException as physical:
        if cancellation is not None:
            raise BaseExceptionGroup(
                "fixture journal cleanup and cancellation", [physical, cancellation]
            ) from None
        raise
    if cancellation is not None:
        raise cancellation


def _managed_trade(job: ConfiguredSimulationJob, entry: TradeIntent, cover: Cover) -> ManagedTrade:
    model = job.exchange.cores[cover.trade.key]
    original_order_ids = {fill.order_id for fill in cover.fills}
    native_fills = tuple(fill for fill in model.fills if fill.order_id in original_order_ids)
    assert native_fills
    assert sum(fill.quantity for fill in native_fills) == cover.trade.filled_quantity
    fill = cover.fills[0]
    frozen = make_profile(
        entry_price=fill.price,
        stop=cover.trade.stop.trigger_price,
        quantity=cover.trade.open_quantity,
        take_profits=(),
    )
    spec = cover.binding.spec
    assert spec.min_notional is not None
    return ManagedTrade(
        trade_ref=cover.trade.trade_id,
        entry=entry,
        profile=frozen,
        funding_model=funding_model_of(spec.margin_model),
        filters=ManageFilters(
            tick=spec.tick,
            step=spec.market_step,
            min_qty=spec.market_min_qty,
            min_notional=spec.min_notional,
            contract_size=spec.contract_size,
        ),
        fill_ns=min(fill.utc_ns for fill in native_fills),
        entry_client_id=cover.trade.entry_client_id,
    )


def test_first_sim_manager_intent_requires_current_r11_before_physical_move(tmp_path: Path) -> None:
    async def scenario() -> None:
        async with simulation_case(tmp_path, first_cross=True) as (job, entry, _source):
            clock = job.clock
            wait_ns = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            first = await job.submit(entry, deadline_ns=clock.monotonic_ns() + wait_ns)
            assert first.verdict is not None
            trade_id = "trd_" + entry.intent_id.removeprefix("ti_")
            cover = job.protection.cover(trade_id)
            assert cover.status is ProtectionStatus.VERIFIED
            assert cover.trade.open_quantity > 0
            assert cover.fills
            assert job.protection._writer is job.engine
            model = job.exchange.cores[cover.trade.key]
            instrument = model.profile
            trade = _managed_trade(job, entry, cover)
            frozen = trade.profile
            tick = trade.filters.tick
            # Explicit empty-TP policy DATA, fixed from the actual first fill.
            initial_d_stop = abs(frozen.entry_price - frozen.stop)
            assert model.frame is not None
            observed_mark = frozen.entry_price + 2 * initial_d_stop
            job.exchange.observe(
                instrument.key,
                frame(
                    sequence=model.frame.sequence + 1,
                    now=clock.now_utc_ns() + NS_PER_MS,
                    mark=str(observed_mark),
                    contract=str(observed_mark),
                    bids=((str(observed_mark - tick), "10"),),
                    asks=((str(observed_mark + tick), "10"),),
                ),
            )
            await job.advance_to(clock.now_utc_ns(), deadline_ns=clock.monotonic_ns() + wait_ns)
            actual = job.exchange.cores[instrument.key].frame
            assert actual is not None
            core = _CoreOwner(job.journal.owner, clock)
            boundary = _PhysicalBoundary()
            recorded = _ActualRisk(job.risk)
            corrected = _ExchangeClock(job)
            manager = PositionManager(
                clock=corrected,
                risk=recorded,
                execution=boundary,
                journal=NativeManagementJournal(core),
                stop_interval_ns=int(
                    MANAGE_FIXED_NUMBERS[KEY_TRAIL_MIN_INTERVAL_S] * 1_000_000_000
                ),
            )
            try:
                opened = await manager.open(
                    trade, journal_deadline_ns=clock.monotonic_ns() + wait_ns
                )
                now = corrected.corrected_utc_ns()
                event = ManagementEvent(
                    trade_ref=trade.trade_ref,
                    sequence=0,
                    event_ref="op18:first:actual-sim-tighten",
                    kind=EventKind.POSITION_UPDATED,
                    expected_state_ver=opened.state.state_ver,
                    facts=make_facts(
                        now_ns=now,
                        mark=actual.mark_price,
                        atr=tick,
                        bar_closed=False,
                        invalidation=(reading(Truth.TRUE, EvidenceKind.SAMPLE),),
                        entry_working=False,
                    ),
                    availability=ExecutionAvailability.ACTIVE,
                )
                # Only this declared observer boundary is caught. Actual
                # risk/journal/cleanup errors retain their original failure.
                with suppress(_BeforeSystemError):
                    await manager.handle(event, journal_deadline_ns=clock.monotonic_ns() + wait_ns)
                assert recorded.answers, (
                    "actual PositionManager never reached the original RiskEngine"
                )
                intent, answer = recorded.answers[-1]
                assert intent.trade_ref == cover.trade.trade_id
                assert answer.verdict.decision is VerdictDecision.APPROVED, (
                    answer.verdict.model_dump(mode="json")
                )
                assert len(boundary.commands) == 1
                command, original_answer = boundary.commands[0]
                assert original_answer is answer or original_answer == answer
                assert command.step.action is ManageAction.TIGHTEN_STOP
                assert frozen == trade.profile
                assert abs(trade.profile.entry_price - trade.profile.stop) == initial_d_stop
            finally:
                # The configured job alone closes its Writer. Join retained
                # physical work without calling the fixture's writer-close API.
                if core._job is not None:
                    await _finish_original(core._job)

    asyncio.run(scenario())
