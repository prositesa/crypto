"""The request plan of ``market book``, ``candles`` and ``bootstrap`` (Phase 3, task T17).

The sentence a command prints before it sends anything. The numbers are checked by hand from the
weight tables (the listing 1, the ``bookTicker`` 5, the time 1, the schedule 5, a 1000-level depth
snapshot 20, a klines page of 499 bars 2, of fewer than 100 bars 1) and against what the hub really
asks for on the fake exchange.
"""

import pytest

from tests.unit.ctl.market_support import make_wiring, run_market_ctl
from tests.unit.marketdata.candlekit import make_history_settings
from tests.unit.marketdata.support import make_policy, make_settings
from trader.admin.ctl.market_plan import (
    ALWAYS_ON_CONNECTIONS,
    COIN_M_CONNECTIONS,
    VERIFY_MARGIN_BARS,
    book_plan,
    bootstrap_first_plan,
    candles_plan,
    check_plan,
    verify_limit,
)
from trader.admin.ctl.market_wiring import MarketConfig
from trader_domain.candles import PAGE_LIMIT, Timeframe, kline_weight
from trader_domain.clock import ClockOffsetPolicy
from trader_domain.market_models import StreamHost

OWN_REQUESTS = 3
"""The reads of the check itself: the exchange time and the two all-symbol book tickers."""
OWN_WEIGHT = 1 + 5 + 5


def config(**settings: object) -> MarketConfig:
    return MarketConfig(
        settings=make_settings(**settings),
        policy=make_policy(),
        history=make_history_settings(),
        clock_policy=ClockOffsetPolicy(),
    )


# --- the reads of the check itself ----------------------------------------------------------------


@pytest.mark.parametrize("seconds", [1, 30, 60, 61, 300, 900])
def test_the_own_reads_of_the_check_are_exactly_three_requests_of_weight_eleven(
    seconds: int,
) -> None:
    with_own = check_plan(config(), seconds=seconds, symbols=("BTCUSDT",))
    without = check_plan(config(), seconds=seconds, symbols=("BTCUSDT",), own_reads=False)
    assert with_own.requests - without.requests == OWN_REQUESTS
    assert with_own.weight - without.weight == OWN_WEIGHT


# --- market book ----------------------------------------------------------------------------------


def test_a_book_is_a_hub_of_one_symbol_and_reads_nothing_for_itself() -> None:
    plan = book_plan(config(), seconds=30, symbol="BTCUSDT")
    assert plan == check_plan(config(), seconds=30, symbols=("BTCUSDT",), own_reads=False)
    assert plan.seconds == 30
    assert "for 30 seconds" in plan.sentence()


def test_a_book_may_be_coin_m_so_its_connections_are_a_range() -> None:
    plan = book_plan(config(), seconds=30, symbol="BTCUSDT")
    assert (plan.connections_least, plan.connections_most) == (
        ALWAYS_ON_CONNECTIONS,
        ALWAYS_ON_CONNECTIONS + COIN_M_CONNECTIONS,
    )
    assert plan.connections_text == "2 to 4"


def test_the_coin_m_streams_on_fstream_leave_two_connections_and_no_range() -> None:
    chosen = config().with_coinm_host(StreamHost.FSTREAM)
    plan = book_plan(chosen, seconds=30, symbol="BTCUSD_PERP")
    assert (plan.connections_least, plan.connections_most) == (2, 2)
    assert plan.connections_text == "2"
    on_dstream = book_plan(config(), seconds=30, symbol="BTCUSD_PERP")
    assert on_dstream.connections_most == 4


def test_the_snapshot_limit_is_charged_once_for_the_watched_symbol() -> None:
    small = book_plan(config(book_snapshot_limit=100), seconds=30, symbol="BTCUSDT")
    large = book_plan(config(book_snapshot_limit=1_000), seconds=30, symbol="BTCUSDT")
    assert large.weight - small.weight == 20 - 5  # 1000 levels weigh 20, 100 levels weigh 5


# --- market candles -------------------------------------------------------------------------------


@pytest.mark.parametrize("limit", [1, 99, 100, 499])
def test_candles_without_verify_are_two_listings_and_one_page_with_no_connection(
    limit: int,
) -> None:
    plan = candles_plan(
        config(), symbol="BTCUSDT", limit=limit, timeframe=Timeframe.H1, verify_seconds=None
    )
    assert plan.requests == 3
    assert plan.weight == 2 + kline_weight(limit)
    assert (plan.connections_least, plan.connections_most, plan.seconds) == (0, 0, 0)
    assert plan.sentence().startswith("This command makes 3 REST requests")
    assert "opens no WebSocket connection" in plan.sentence()


def test_a_page_of_499_bars_weighs_two_and_a_page_below_a_hundred_one() -> None:
    assert kline_weight(PAGE_LIMIT) == 2
    assert kline_weight(99) == 1
    assert kline_weight(100) == 2


def test_candles_with_verify_add_the_hub_and_two_pages_of_their_own() -> None:
    hub = book_plan(config(), seconds=150, symbol="BTCUSDT")
    plan = candles_plan(
        config(), symbol="BTCUSDT", limit=100, timeframe=Timeframe.M1, verify_seconds=150
    )
    compare = kline_weight(verify_limit(150, Timeframe.M1))
    assert plan.requests == hub.requests + 2
    assert plan.weight == hub.weight + kline_weight(100) + compare
    assert plan.connections_text == "2 to 4"
    assert plan.seconds == 150


@pytest.mark.parametrize(
    ("seconds", "frame", "limit"),
    [
        (150, Timeframe.M1, 2 + VERIFY_MARGIN_BARS),
        (150, Timeframe.H1, VERIFY_MARGIN_BARS),
        (3_600, Timeframe.M1, 60 + VERIFY_MARGIN_BARS),
        (3_600, Timeframe.M15, 4 + VERIFY_MARGIN_BARS),
        (3_600, Timeframe.H1, 1 + VERIFY_MARGIN_BARS),
        (86_400, Timeframe.M1, PAGE_LIMIT),  # never more than one page
    ],
)
def test_the_verification_reads_the_bars_of_its_window_and_a_margin(
    seconds: int, frame: Timeframe, limit: int
) -> None:
    assert verify_limit(seconds, frame) == limit


# --- market bootstrap -----------------------------------------------------------------------------


def test_the_bootstrap_without_run_reads_only_the_two_listings() -> None:
    plan = bootstrap_first_plan(run=False)
    assert (plan.requests, plan.weight) == (2, 2)
    assert plan.sentence() == (
        "This command makes 2 REST requests (weight 2) and opens no WebSocket connection. "
        "No key. No order."
    )


def test_the_bootstrap_with_run_adds_the_exchange_time_before_the_pages() -> None:
    plan = bootstrap_first_plan(run=True)
    assert (plan.requests, plan.weight) == (3, 3)


# --- against the hub on the fake exchange ---------------------------------------------------------


def test_the_plan_of_a_book_is_an_upper_estimate_of_what_the_hub_asks_for() -> None:
    wiring = make_wiring(candles=False, sessions=True)
    run_market_ctl(["market", "book", "BTCUSDT", "--seconds", "30"], wiring)
    plan = book_plan(wiring.market_settings(), seconds=30, symbol="BTCUSDT")
    asked = len(wiring.rig.rest.calls)
    assert asked <= plan.requests
    assert plan.requests - asked < 40  # an estimate, not a wild one
