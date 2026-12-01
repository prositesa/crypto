"""Actual Hub/one MeteredRest reads over declared public synthetic market DATA.

The existing rig uses its original Binance read/parser/clock bundle; only its
HTTP seam is scripted. This proves no native Source publication, historical
session coverage, label availability or trading authority. The new API is a
test-local typed contract, called directly on the actual Hub.
"""

from typing import Protocol, cast

from tests.unit.marketdata.candlekit import DAY_START_MS, KlineExchange, minute_bar
from tests.unit.marketdata.hubrig import drive, make_hub
from tests.unit.marketdata.support import run_async
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import KlinePage, TradingSchedule


class LabelMarketReads(Protocol):
    async def label_klines_snapshot(
        self, symbol: str, *, end_ms: int, limit: int
    ) -> tuple[KlinePage, int]: ...

    def label_schedule_snapshot(self) -> tuple[TradingSchedule, int] | None: ...


def test_actual_label_read_reuses_original_rest_page_and_clock() -> None:
    rig = make_hub(history=None)
    exchange = KlineExchange(rig.clock)
    rig.rest.klines = exchange.fetch_klines

    async def scenario() -> None:
        try:
            await rig.boot()
            listing = rig.hub.listing(ContractVenue.USD_M)
            assert listing is not None
            record = listing.get("BTCUSDT")
            assert record is not None
            assert record.is_trading
            assert rig.hub.candles is None
            assert not rig.rest.calls_of("klines")
            # The original end is an explicit exchange bar fact, not host UTC
            # converted into exchange time or a fresh caller timeout.
            end_ms = minute_bar(DAY_START_MS).close_time_ms
            limit = 3
            original = await drive(
                rig.driver,
                rig.parts.rest.fetch_klines(record.venue, record.symbol, "1m", limit, end_ms),
            )
            assert original.venue is record.venue
            assert (
                original.symbol,
                original.interval,
                original.requested_limit,
                original.end_ms,
            ) == (
                record.symbol,
                "1m",
                limit,
                end_ms,
            )
            assert len(original.bars) == limit
            assert original.bars[-1].close_time_ms == end_ms
            assert len(rig.rest.calls_of("klines")) == len(exchange.calls) == 1

            reads = cast("LabelMarketReads", rig.hub)
            page, completed_mono_ns = await drive(
                rig.driver,
                reads.label_klines_snapshot(record.symbol, end_ms=end_ms, limit=limit),
            )
            assert (page.venue, page.symbol, page.interval, page.requested_limit, page.end_ms) == (
                record.venue,
                record.symbol,
                "1m",
                limit,
                end_ms,
            )
            assert page.bars == original.bars
            calls = rig.rest.calls_of("klines")
            assert len(calls) == len(exchange.calls) == 2
            assert calls[-1].argument == (record.venue, record.symbol, "1m", limit, end_ms)
            assert (
                calls[-1].at_mono_ns + rig.rest.round_trip_ns
                <= completed_mono_ns
                <= rig.clock.monotonic_ns()
            )
            assert rig.hub.candles is None
            schedule_calls = len(rig.rest.calls_of("schedule"))
            expected_schedule = rig.hub._schedule._source_schedule
            expected_mono_ns = rig.hub._schedule._source_schedule_mono
            assert expected_schedule is not None
            assert expected_mono_ns is not None
            assert reads.label_schedule_snapshot() == (expected_schedule, expected_mono_ns)
            assert len(rig.rest.calls_of("schedule")) == schedule_calls
        finally:
            await rig.hub.stop()
            assert not rig.hub.running
            assert rig.hub.live_tasks == rig.hub.leaked_tasks == 0
            assert rig.transport.live_sessions == ()

    run_async(scenario())
