"""First OP18 producer on the existing configured SIM/Risk/Exec/FULL graph."""

from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import replace
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import valid_bootstrap
from tests.unit.risk.fakes import venue_sources_of
from tests.unit.risk.test_collector import _collector
from tests.unit.service.test_tool_simulation import simulation_case
from trader.config import build_settings
from trader.sys.service.gate_timeouts import GateTimeouts
from trader.sys.service.simulation_account import SimulationAccountReader
from trader.sys.service.simulation_inputs import SimulationManagementInputs
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable
    from pathlib import Path

    from tests.unit.risk.family_support import FamilyCase
    from tests.unit.risk.test_engine_evaluate import Source
    from trader.adapters.sim.exchange import SimExchange
    from trader.execution.protection import ProtectionDesk
    from trader.risk.engine import PreviewSource
    from trader.risk.memory_store import MemoryRiskRepository
    from trader.sys.service.tool_intake import ToolSubmission
    from trader.sys.service.tool_simulation import ConfiguredSimulationJob
    from trader_domain.risk_intent import TradeIntent


@asynccontextmanager
async def op18_case(
    tmp_path: Path,
    *,
    account_factory: Callable[[SimExchange, ProtectionDesk], SimulationAccountReader] = (
        SimulationAccountReader
    ),
) -> AsyncIterator[
    tuple[ConfiguredSimulationJob, TradeIntent, ToolSubmission, SimulationManagementInputs, int]
]:
    source: SimulationManagementInputs | None = None
    caller_bound = 0
    settings = build_settings(valid_bootstrap(), [])

    def factory(original: Source, repository: MemoryRiskRepository) -> PreviewSource:
        nonlocal source
        clock = repository.clock_source()._clock
        source = SimulationManagementInputs(
            repository,
            original,
            initial=original.world.intents[0],
            timeouts=GateTimeouts.from_settings(settings, clock),
            caller_deadline_ns=lambda: caller_bound,
        )
        return source

    async with simulation_case(tmp_path, first_cross=True, source_factory=factory) as (
        job,
        entry,
        original,
    ):
        assert source is not None
        # This is the caller/DB lifetime actually passed to the operation. The
        # DATA duration above comes separately from GateTimeouts/Settings.
        caller_bound = job.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        first = await job.submit(entry, deadline_ns=caller_bound)
        account = account_factory(job.exchange, job.protection)
        world = original.world
        case: FamilyCase = (
            entry,
            world.inputs,
            world.limits,
            world.state,
            world.derived,
            world.policy,
        )
        venue = job.exchange.scope.venue_id
        # Reuse the existing R11 composition and unchanged declared metadata.
        # Its account port alone is the actual same-model owner, not world.inputs.
        ports = replace(
            venue_sources_of(world.inputs, venue, world.policy.funding), account=account
        )
        collector = _collector(
            job.repository, case, venues={venue: ports}, clock=job.decision_clock
        )
        source.bind(account, collector)
        yield job, entry, first, source, caller_bound
