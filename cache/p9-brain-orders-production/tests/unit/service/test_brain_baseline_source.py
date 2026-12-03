"""Actual Hub/clock borrower and strict scalar calendar DATA, without native acceptance."""

from pathlib import Path

import pytest

from tests.unit.brain import pack_builders
from tests.unit.marketdata.hubrig import make_hub
from tests.unit.marketdata.support import run_async
from trader.agent.brain.pack import PackBuild
from trader.sys.service.brain_baselines import HubBaselineSource
from trader.sys.service.brain_packs import PackStore
from trader_domain.brain_baseline_state import BaselineScheduleV1
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_records import ExchangeTimingV1
from trader_domain.clock import NS_PER_MS
from trader_domain.clock_service import ObservedExchangeTime
from trader_domain.contract_family import SessionGroup
from trader_domain.market_models import SessionState, SessionType, TradingSchedule


def test_actual_hub_without_original_publication_keeps_one_valid_pack_unknown(
    tmp_path: Path,
) -> None:
    rig = make_hub(history=None)
    directory = tmp_path / "packs"
    directory.mkdir(mode=0o700)

    async def scenario() -> None:
        try:
            await rig.boot()
            exchange = rig.owned_clock.service.exchange_time
            assert isinstance(exchange, ObservedExchangeTime)
            with PackStore(directory) as packs:
                source = HubBaselineSource(rig.hub, packs, exchange)
                builds: list[int] = []

                def build(cut: int, _symbols: tuple[str, ...]) -> PackBuild:
                    builds.append(cut)
                    # Declared pack DATA: this test grants no Hub quality/readiness.
                    pack = EvidencePack.seal(
                        as_of_exch_ms=cut,
                        symbols=(pack_builders.symbol_facts("BTCUSDT", bars=0),),
                    )
                    packs.put(pack)
                    return PackBuild(pack, ())

                before = tuple(rig.rest.calls)
                captured = source.capture(
                    ("BTCUSDT",),
                    build_pack=build,
                    observe=lambda: ExchangeTimingV1.from_owned(exchange.observe()),
                    exchange_ms=lambda: exchange.corrected_utc_ns() // NS_PER_MS,
                )
                assert captured.build.pack is not None
                assert builds == [captured.as_of_exch_ms]
                assert captured.witnesses == {}
                assert rig.hub.candles is None
                assert tuple(rig.rest.calls) == before
                assert packs.get(captured.build.pack.content_sha256()) == captured.build.pack
        finally:
            await rig.hub.stop()
            assert rig.hub.live_tasks == rig.hub.leaked_tasks == 0
            assert rig.transport.live_sessions == ()

    run_async(scenario())


@pytest.mark.parametrize("case", ["complete", "gap", "overlap", "missing"])
def test_calendar_projection_requires_full_unambiguous_original_range(case: str) -> None:
    start, middle, end = 60000, 120000, 180000
    rows = (
        ()
        if case == "missing"
        else (
            SessionState(
                group=SessionGroup.EQUITY,
                session_type=SessionType.REGULAR,
                start_ms=start,
                end_ms=middle,
            ),
            SessionState(
                group=SessionGroup.EQUITY,
                session_type=SessionType.REGULAR,
                start_ms=middle + (1 if case == "gap" else -1 if case == "overlap" else 0),
                end_ms=end,
            ),
        )
    )
    original = TradingSchedule(sessions=rows, fetched_utc_ns=0, update_ms=None)
    payload = BaselineScheduleV1.of(original, SessionGroup.EQUITY, start, end)
    assert payload.to_schedule() == original
    spans = payload.spans(SessionGroup.EQUITY, start, end)
    assert (spans is not None) is (case == "complete")
