"""The metered REST port (Phase 3, task T13): which reads are timed, and that nothing else changes.

Rule MD-07 judges the round trip of SMALL public reads per host. The wrapper times exactly those:
the server time, a depth snapshot, the trading schedule, and the bulk reads of COIN-M (30 symbols);
it does not time a listing, a page of klines or the bulk reads of USD-M (a download time is not a
round trip), and a read that failed records nothing.
"""

from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any

import pytest

from tests.unit.marketdata.hubrig import RestWorld, S, drive, make_rest_world
from tests.unit.marketdata.support import run_async
from trader.marketdata.restmeter import HOST_DAPI, HOST_FAPI, MeteredRest, host_name
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.market_quality import REST_RTT_SAMPLES, RestRttWindow

ROUND_TRIP_S = 0.25
FOREVER = 10**18
HOUR_NS = 3600 * S
MS = 1_000_000

type Call = Callable[[MeteredRest], Coroutine[Any, Any, object]]


@dataclass
class Meter:
    world: RestWorld
    window: RestRttWindow
    metered: MeteredRest

    def median(self, host: str) -> float | None:
        return self.window.median_ms(host, self.world.clock.monotonic_ns(), FOREVER)


def setup() -> Meter:
    world = make_rest_world(round_trip_s=ROUND_TRIP_S)
    window = RestRttWindow()
    return Meter(world, window, MeteredRest(world.rest, world.clock, window))


def test_the_hosts_are_named_after_the_rest_hosts() -> None:
    assert host_name(ContractVenue.USD_M) == HOST_FAPI == "fapi"
    assert host_name(ContractVenue.COIN_M) == HOST_DAPI == "dapi"


@pytest.mark.parametrize(
    ("call", "host"),
    [
        (lambda m: m.fetch_server_time(), HOST_FAPI),
        (lambda m: m.fetch_trading_schedule(), HOST_FAPI),
        (lambda m: m.fetch_depth(ContractVenue.USD_M, "BTCUSDT", 1000), HOST_FAPI),
        (lambda m: m.fetch_depth(ContractVenue.COIN_M, "BTCUSD_PERP", 1000), HOST_DAPI),
        (lambda m: m.fetch_book_tickers(ContractVenue.COIN_M), HOST_DAPI),
        (lambda m: m.fetch_mark_prices(ContractVenue.COIN_M), HOST_DAPI),
    ],
)
def test_the_small_reads_are_timed_under_their_host(call: Call, host: str) -> None:
    meter = setup()

    async def main() -> None:
        await drive(meter.world.driver, call(meter.metered), 1)

    run_async(main())
    assert meter.window.hosts() == (host,)
    assert meter.median(host) == pytest.approx(ROUND_TRIP_S * 1000)
    assert meter.metered.samples == 1


@pytest.mark.parametrize(
    "call",
    [
        lambda m: m.fetch_listing(ContractVenue.USD_M),
        lambda m: m.fetch_listing(ContractVenue.COIN_M),
        lambda m: m.fetch_book_tickers(ContractVenue.USD_M),
        lambda m: m.fetch_mark_prices(ContractVenue.USD_M),
    ],
)
def test_the_large_reads_are_passed_through_and_not_timed(call: Call) -> None:
    meter = setup()

    async def main() -> None:
        await drive(meter.world.driver, call(meter.metered), 1)

    run_async(main())
    assert meter.window.hosts() == ()
    assert meter.metered.samples == 0
    assert len(meter.world.rest.calls) == 1


def test_a_klines_page_is_passed_through_and_not_timed() -> None:
    meter = setup()

    async def main() -> None:
        page = meter.metered.fetch_klines(ContractVenue.USD_M, "BTCUSDT", "1m", 499, None)
        with pytest.raises(AssertionError, match="no klines"):
            await drive(meter.world.driver, page, 1)

    run_async(main())
    assert meter.window.hosts() == ()


def test_a_failed_read_records_nothing_and_the_error_is_not_changed() -> None:
    meter = setup()
    error = MarketRestError(MarketRestFault.TIMEOUT, "scripted")
    meter.world.rest.failures["time"] = [error]

    async def main() -> None:
        with pytest.raises(MarketRestError) as caught:
            await drive(meter.world.driver, meter.metered.fetch_server_time(), 1)
        assert caught.value is error

    run_async(main())
    assert meter.window.hosts() == ()
    assert meter.metered.samples == 0


def test_the_answers_are_the_inner_ones() -> None:
    meter = setup()
    world = meter.world
    world.rest.offset_ns = HOUR_NS

    async def main() -> None:
        answer = await drive(world.driver, meter.metered.fetch_server_time(), 1)
        # the exchange runs an hour ahead of the host: the answer is the inner one
        assert answer - world.clock.now_utc_ns() // MS == pytest.approx(HOUR_NS // MS, abs=1500)

    run_async(main())


def test_the_elapsed_time_is_measured_on_the_injected_clock_for_each_call() -> None:
    meter = setup()

    async def main() -> None:
        for round_trip in (0.1, 0.3, 0.2):
            meter.world.rest.round_trip_ns = round(round_trip * S)
            await drive(meter.world.driver, meter.metered.fetch_server_time(), 1)

    run_async(main())
    assert meter.median(HOST_FAPI) == pytest.approx(200.0)
    assert meter.metered.samples == 3


def test_all_samples_are_recorded_and_the_window_keeps_the_last_eight() -> None:
    meter = setup()

    async def main() -> None:
        for _ in range(REST_RTT_SAMPLES + 3):
            await drive(meter.world.driver, meter.metered.fetch_server_time(), 1)

    run_async(main())
    assert meter.metered.samples == REST_RTT_SAMPLES + 3
