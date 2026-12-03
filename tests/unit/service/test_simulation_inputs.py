"""Actual same-SIM account collection feeds the existing Risk actor after entry."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.sim.op18_support import op18_case
from tests.sim.test_op18_manager_first_case import _managed_trade
from tests.unit.position.support import make_facts, reading
from tests.unit.service.test_simulation_account import _stop_flat
from trader.sys.service.simulation_account import SimulationAccountReader
from trader.sys.service.simulation_inputs import (
    SimulationInputsUnavailableError,
    SimulationManagementInputs,
)
from trader_domain.manage_eval import decide_manage, management_intent, start_state
from trader_domain.manage_vocab import EvidenceKind, ManageAction, Truth
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_verdict import VerdictDecision

if TYPE_CHECKING:
    from pathlib import Path

    from trader.adapters.sim.exchange import SimExchange
    from trader.execution.protection import ProtectionDesk
    from trader.sys.service.tool_simulation import ConfiguredSimulationJob
    from trader_domain.risk_inputs import AccountState
    from trader_domain.risk_intent import TradeIntent


def _close_intent(job: ConfiguredSimulationJob, entry: TradeIntent) -> TradeIntent:
    cover = job.protection.cover("trd_" + entry.intent_id.removeprefix("ti_"))
    trade = _managed_trade(job, entry, cover)
    state = start_state(trade.profile, fill_ns=trade.fill_ns)
    model = job.exchange.cores[cover.trade.key]
    assert model.frame is not None
    decision = decide_manage(
        trade.profile,
        state,
        make_facts(
            now_ns=job.clock.now_utc_ns(),
            mark=model.frame.mark_price,
            invalidation=(reading(Truth.TRUE, EvidenceKind.DATA),),
            entry_working=False,
        ),
        trade.filters,
    )
    step = next(step for step in decision.steps if step.action is ManageAction.CLOSE)
    return management_intent(
        entry,
        trade_ref=trade.trade_ref,
        entry_client_id=trade.entry_client_id,
        state=state,
        step=step,
        trigger_ref="op18:actual-source-close",
        now_ns=job.clock.now_utc_ns(),
    )


def test_actual_post_fill_account_reaches_same_risk_and_does_not_revert_after_flat(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        async with op18_case(tmp_path) as (job, entry, first, source, _caller):
            assert first.verdict is not None
            assert first.verdict.decision is VerdictDecision.APPROVED
            assert job.risk._source is source
            assert job.risk._repository is job.repository
            intent = _close_intent(job, entry)
            snapshot = job.repository.read(RiskBook.SIMULATION)
            assert snapshot is not None
            packet = await source.collect(intent, snapshot.stamp)
            account = packet.inputs.account(job.exchange.scope.venue_id)
            assert account is not None
            held = account.position(entry.instrument_key)
            assert held is not None
            assert held.trade_ref == intent.trade_ref
            assert held.quantity == abs(job.exchange.cores[held.key].quantity)
            assert account.pools == ()
            assert account.reconciled is False
            assert (packet.limits, packet.policy, packet.derived, packet.stage_a) == (None,) * 4
            answer = await job.risk.evaluate(intent)
            assert answer.verdict.decision is VerdictDecision.APPROVED
            cover = job.protection.cover(intent.trade_ref)
            await _stop_flat(job, cover)
            after = job.repository.read(RiskBook.SIMULATION)
            assert after is not None
            observed = await source.collect(intent, after.stamp)
            flat = observed.inputs.account(job.exchange.scope.venue_id)
            assert flat is not None
            assert flat.positions == ()
            assert flat.pools == ()
            assert flat.as_of_utc_ns == job.clock.now_utc_ns()
            assert observed.limits is None
            assert observed.policy is None

    asyncio.run(scenario())


class _ReadTrace(SimulationAccountReader):
    def __init__(self, exchange: SimExchange, protection: ProtectionDesk) -> None:
        super().__init__(exchange, protection)
        self.deadlines: list[int] = []

    async def capture(self, *, deadline_ns: int) -> AccountState | None:
        self.deadlines.append(deadline_ns)
        return await super().capture(deadline_ns=deadline_ns)


def test_registered_data_deadline_is_capped_by_original_caller_without_renewal(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        readers: list[_ReadTrace] = []

        def factory(exchange: SimExchange, protection: ProtectionDesk) -> SimulationAccountReader:
            reader = _ReadTrace(exchange, protection)
            readers.append(reader)
            return reader

        async with op18_case(tmp_path, account_factory=factory) as (
            job,
            entry,
            _first,
            source,
            caller,
        ):
            intent = _close_intent(job, entry)
            snapshot = job.repository.read(RiskBook.SIMULATION)
            assert snapshot is not None
            expected = min(caller, source._timeouts.read_deadline_ns())
            await source.collect(intent, snapshot.stamp)
            assert readers[0].deadlines == [expected]
            job.clock.advance_ns(caller - job.clock.monotonic_ns())
            after = job.repository.read(RiskBook.SIMULATION)
            assert after is not None
            packet = await source.collect(intent, after.stamp)
            assert readers[0].deadlines[-1] == caller
            assert packet.inputs.account(job.exchange.scope.venue_id) is None
            assert packet.limits is None
            assert packet.policy is None
            answer = await job.risk.evaluate(intent)
            assert answer.verdict.decision is VerdictDecision.REJECTED
            assert readers[0].deadlines[-1] == caller

    asyncio.run(scenario())


def test_bind_refuses_reconnection_and_actual_foreign_repository(tmp_path: Path) -> None:
    async def scenario() -> None:
        original_path, foreign_path = tmp_path / "original", tmp_path / "foreign"
        original_path.mkdir()
        foreign_path.mkdir()
        async with op18_case(original_path) as (job, entry, _first, source, _caller):
            assert source._bound is not None
            account, collector = source._bound
            with pytest.raises(SimulationInputsUnavailableError, match="already bound"):
                source.bind(account, collector)
            other = SimulationManagementInputs(
                job.repository,
                source._original,
                initial=entry,
                timeouts=source._timeouts,
                caller_deadline_ns=source._caller_deadline_ns,
            )
            async with op18_case(foreign_path) as (_foreign, _intent, _result, foreign, _bound):
                assert foreign._bound is not None
                foreign_account, foreign_collector = foreign._bound
                with pytest.raises(SimulationInputsUnavailableError, match="owner changed"):
                    other.bind(foreign_account, foreign_collector)
                assert other._bound is None
                assert source._bound == (account, collector)
                assert collector._repository is job.repository

    asyncio.run(scenario())
