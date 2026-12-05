"""The request plan of the ``market`` commands: the sentence printed before anything is sent.

The numbers are checked three ways: by hand from the weight tables (the listing 1, the
``bookTicker`` 5, the time 1, the schedule 5, a 1000-level depth snapshot 20, a page of 499 bars 2),
against what the hub really asks for on the fake exchange, and for the edges of the window.
"""

import collections

import pytest

from tests.unit.ctl.market_support import make_wiring, run_market_ctl
from tests.unit.marketdata.candlekit import make_history_settings
from tests.unit.marketdata.support import make_policy, make_settings
from trader.admin.ctl.market_plan import (
    ALWAYS_ON_CONNECTIONS,
    COIN_M_CONNECTIONS,
    RequestPlan,
    check_plan,
    reference_roles,
    universe_plan,
)
from trader.admin.ctl.market_wiring import MarketConfig
from trader.marketdata.universe import ReferenceRole
from trader_domain.clock import ClockOffsetPolicy
from trader_domain.contract_family import ContractFamily
from trader_domain.market_models import StreamHost

PERP = frozenset({ContractFamily.CRYPTO_PERPETUAL})
QUARTERLY = frozenset({ContractFamily.QUARTERLY_DELIVERY})
TRADFI = frozenset({ContractFamily.TRADIFI_PERPETUAL})
COIN_M = frozenset({ContractFamily.COIN_M_PERPETUAL, ContractFamily.COIN_M_DELIVERY})
PAGES_PER_SYMBOL = 14
"""The watch tier: 1m, 3m, 5m, 30m and 1d one page each, 15m six pages, 1h two, 4h one."""
EARLY_SPACING_S = 10
"""The reconciler may read a host this often when a silent real-time top asks for an early proof
(hardening finding H4-F1); the plan counts it, an upper estimate."""
VERIFY_INTERVAL_S = 60


def passes(seconds: int, interval_s: int) -> int:
    """Runs at the start and every ``interval_s`` in a window of ``seconds``."""
    return 1 + (seconds - 1) // interval_s


def unused_early_reads(seconds: int) -> int:
    """The book reads of both hosts the plan counts for early proofs beyond the regular ones."""
    return 2 * (passes(seconds, EARLY_SPACING_S) - passes(seconds, VERIFY_INTERVAL_S))


def config(**settings: object) -> MarketConfig:
    """The registry defaults as a ``MarketConfig`` (any hub setting replaced by keyword)."""
    return MarketConfig(
        settings=make_settings(**settings),
        policy=make_policy(),
        history=make_history_settings(),
        clock_policy=ClockOffsetPolicy(),
    )


# --- the sentence --------------------------------------------------------------------------------


def test_the_universe_makes_five_reads_of_weight_thirteen_and_opens_no_stream() -> None:
    plan = universe_plan()
    assert (plan.requests, plan.weight) == (5, 13)  # 2 listings, 2 books, the exchange time
    assert (plan.connections_least, plan.connections_most, plan.seconds) == (0, 0, 0)
    assert plan.sentence() == (
        "This command makes 5 REST requests (weight 13) and opens no WebSocket connection. "
        "No key. No order."
    )


def test_the_check_says_what_it_will_ask_before_it_asks() -> None:
    plan = check_plan(config(), seconds=60)
    assert plan.sentence() == (
        "This command makes about 116 REST requests (weight 374) and opens 4 read-only public "
        "WebSocket connections for 60 seconds. No key. No order."
    )


def test_the_numbers_of_the_default_run_add_up_by_hand() -> None:
    plan = check_plan(config(), seconds=60)
    watched = len(reference_roles(frozenset()))
    assert watched == 6  # BTCUSDT, ETHUSDT, XAUUSDT, the BTCUSDT quarter, BTCUSD_PERP, BTCUSDC
    listings = 2 * 1
    # the check reads both books once; the reconciler at the start and, for early proofs, up to
    # every 10 s: six passes in 60 s
    books = 2 * 5 + 2 * 6 * 5
    time = 1 + 8  # the check's own read and one round of eight probes
    schedule = 1 * 5
    snapshots = watched * 20
    history = watched * PAGES_PER_SYMBOL * 2
    assert plan.weight == listings + books + time + schedule + snapshots + history == 374
    requests = 2 + 2 * (1 + 6) + time + 1 + watched * (1 + PAGES_PER_SYMBOL)
    assert plan.requests == requests == 116


def test_a_longer_window_asks_again_and_a_shorter_one_does_not() -> None:
    one = check_plan(config(), seconds=1)
    ten = check_plan(config(), seconds=10)
    sixty = check_plan(config(), seconds=60)
    assert one.requests == ten.requests  # an early proof comes 10 s after a read at the soonest
    assert check_plan(config(), seconds=11).requests == ten.requests + 2  # both books once more
    assert check_plan(config(), seconds=61).requests == sixty.requests + 2 + 1  # + books, 1 probe
    assert check_plan(config(), seconds=301).requests > check_plan(config(), seconds=300).requests
    long = check_plan(config(), seconds=3600)
    assert long.requests > sixty.requests
    assert long.weight > sixty.weight


def test_the_plan_grows_with_the_snapshot_depth_of_the_books() -> None:
    deep = check_plan(config(book_snapshot_limit=1000), seconds=60)
    shallow = check_plan(config(book_snapshot_limit=100), seconds=60)
    assert deep.weight - shallow.weight == 6 * (20 - 5)
    assert deep.requests == shallow.requests


# --- who is watched, how many connections ---------------------------------------------------------


def test_the_reference_roles_follow_the_families_asked_for() -> None:
    assert len(reference_roles(frozenset())) == len(ReferenceRole)
    assert reference_roles(COIN_M) == (ReferenceRole.COIN_M_BTC_PERPETUAL,)
    assert reference_roles(QUARTERLY) == (ReferenceRole.BTC_CURRENT_QUARTER,)
    assert reference_roles(TRADFI) == (ReferenceRole.GOLD_TRADIFI,)
    assert set(reference_roles(PERP)) == {
        ReferenceRole.BTC_PERPETUAL,
        ReferenceRole.ETH_PERPETUAL,
        ReferenceRole.BTC_USDC_PERPETUAL,
    }


def test_a_hub_without_a_coin_m_symbol_opens_only_the_two_streams_every_hub_has() -> None:
    plan = check_plan(config(), seconds=60, families=PERP | QUARTERLY | TRADFI)
    assert (plan.connections_least, plan.connections_most) == (ALWAYS_ON_CONNECTIONS,) * 2
    assert plan.sentence().count("2 read-only public WebSocket connections") == 1


def test_the_default_set_and_a_coin_m_family_open_the_dstream_links_too() -> None:
    expected = ALWAYS_ON_CONNECTIONS + COIN_M_CONNECTIONS
    for families in (frozenset(), COIN_M):
        plan = check_plan(config(), seconds=60, families=families)
        assert (plan.connections_least, plan.connections_most) == (expected, expected)


def test_a_symbol_the_user_names_may_or_may_not_be_coin_m_so_the_count_is_a_range() -> None:
    plan = check_plan(config(), seconds=30, symbols=("BTCUSDT", "XAUUSDT"))
    assert (plan.connections_least, plan.connections_most) == (2, 4)
    assert "opens 2 to 4 read-only public WebSocket connections for 30 seconds" in plan.sentence()


def test_the_symbols_named_set_the_number_of_snapshots_and_histories() -> None:
    two = check_plan(config(), seconds=60, symbols=("BTCUSDT", "ETHUSDT"))
    one = check_plan(config(), seconds=60, symbols=("BTCUSDT",))
    assert two.requests - one.requests == 1 + PAGES_PER_SYMBOL
    assert two.weight - one.weight == 20 + 2 * PAGES_PER_SYMBOL


def test_with_coin_m_streams_on_fstream_the_dstream_links_never_exist() -> None:
    fstream = config(coinm_host=StreamHost.FSTREAM)
    assert check_plan(fstream, seconds=60).connections_most == ALWAYS_ON_CONNECTIONS
    assert check_plan(fstream, seconds=60, symbols=("BTCUSD_PERP",)).connections_most == 2


# --- against the hub on the fake exchange ---------------------------------------------------------


@pytest.mark.parametrize("seconds", [20, 60])
def test_the_plan_equals_what_the_hub_reads_on_the_fake_exchange(seconds: int) -> None:
    wiring = make_wiring()
    result = run_market_ctl(
        ["market", "check", "--seconds", str(seconds), "--symbols", "BTCUSDT,BTCUSD_PERP"], wiring
    )
    plan = check_plan(wiring.market_settings(), seconds=seconds, symbols=("BTCUSDT", "BTCUSD_PERP"))
    assert result.stdout.startswith("\n".join(plan.lines()) + "\n")
    calls = collections.Counter(call.name for call in wiring.rig.rest.calls)
    # the quiet fake never asks for an early proof: the plan counts them as an upper estimate
    assert sum(calls.values()) == plan.requests - unused_early_reads(seconds)
    assert wiring.exchange is not None
    weight = (
        calls["listing"] * 1
        + calls["time"] * 1
        + calls["schedule"] * 5
        + calls["book_tickers"] * 5
        + calls["depth"] * 20
        + sum(call.weight for call in wiring.exchange.calls)
    )
    assert weight == plan.weight - 5 * unused_early_reads(seconds)


def test_a_longer_run_stays_within_a_few_calls_of_the_plan() -> None:
    wiring = make_wiring()
    run_market_ctl(
        ["market", "check", "--seconds", "90", "--symbols", "BTCUSDT,BTCUSD_PERP"], wiring
    )
    plan = check_plan(wiring.market_settings(), seconds=90, symbols=("BTCUSDT", "BTCUSD_PERP"))
    actual = len(wiring.rig.rest.calls)
    regular = plan.requests - unused_early_reads(90)  # no early proof was asked on the quiet fake
    assert regular <= actual <= regular + 5  # the fake sends no kline frames: re-reads


# --- the value ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "fields",
    [
        {"requests": -1},
        {"weight": -1},
        {"connections_least": -1},
        {"seconds": -1},
        {"connections_least": 3, "connections_most": 2},
        {"connections_least": 2, "connections_most": 2, "seconds": 0},
    ],
)
def test_a_plan_refuses_numbers_no_plan_could_have(fields: dict[str, int]) -> None:
    values = {
        "requests": 1,
        "weight": 1,
        "connections_least": 0,
        "connections_most": 0,
        "seconds": 1,
    }
    values.update(fields)
    with pytest.raises(ValueError, match=r"plan|connections"):
        RequestPlan(**values)


def test_a_window_is_at_least_one_second() -> None:
    with pytest.raises(ValueError, match="window"):
        check_plan(config(), seconds=0)


def test_one_connection_is_written_in_the_singular() -> None:
    plan = RequestPlan(requests=1, weight=1, connections_least=1, connections_most=1, seconds=5)
    assert "opens 1 read-only public WebSocket connection for 5 seconds" in plan.sentence()
