"""Default owner: PAPER starts independently while an unrestored LIVE root stays held."""

import asyncio
from dataclasses import replace
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.execution.test_reservations_handoff import clock_config, live_world
from tests.unit.marketdata.support import run_async
from tests.unit.service import test_default_paper_full_path as paper_cases
from tests.unit.service import test_native_paper_inputs as input_cases
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader.sys.service.runtime_inputs import RuntimeInputsPendingError
from trader_domain.clock import SystemClock
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import empty_ledger
from trader_domain.risk_state import RiskState


def test_default_paper_starts_while_existing_live_root_is_uncomposed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Synthetic UNRESTORED LIVE genesis is not a connected account or authorization."""

    async def scenario() -> None:
        with loopback_rig() as rig, peer.LoopbackStreams() as streams:
            assert isinstance(rig.clock, SystemClock)
            peer.serve_rest(rig)
            async with input_cases._offloop_actual_core(
                tmp_path, rig.clock, production_defaults=True
            ) as (settings, store, writer):
                world = live_world()
                state = RiskState.start(
                    book=RiskBook.LIVE,
                    scope=world.state.scope,
                    equity=world.state.ledger.equity,
                    durable=True,
                    now_ns=rig.clock.now_utc_ns(),
                )

                def publish(_writer: object) -> DurableRiskPublication:
                    return DurableRiskPublication(
                        writer,
                        states=(state,),
                        ledgers=(empty_ledger(RiskBook.LIVE),),
                        clock_config=replace(clock_config(world), clock=rig.clock),
                    )

                await asyncio.to_thread(
                    writer.call, publish, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                )
                initial = (rig, streams, settings, store)
                with paper_cases._one_listed_contract(rig):
                    async with paper_cases._default_runtime(initial, monkeypatch) as (
                        owner,
                        _public,
                    ):
                        assert owner.inputs is not None
                        assert owner.metadata_publication() is owner.inputs.financial
                        with paper_cases._startup_primary_peer(owner, initial):
                            paper = await owner.start_paper()
                            assert paper is not None
                            assert paper.require_started_repository() is not None
                            with pytest.raises(
                                RuntimeInputsPendingError,
                                match="NATIVE_ACCOUNT_READ_GUARD_REGISTRY_BINDINGS_REQUIRED",
                            ):
                                owner.open_inputs(settings, store)
                            assert owner.paper_service_for_admin() is not None
                            assert paper.require_started_repository() is not None

    run_async(scenario())
