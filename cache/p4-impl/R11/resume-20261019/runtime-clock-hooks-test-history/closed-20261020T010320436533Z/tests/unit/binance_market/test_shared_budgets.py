"""One weight pool for every read of the program (Phase 3, task T8, decision D11).

``adapter.default_budgets`` builds the budgets once; the composition root hands the SAME objects to
the ``BinanceAdapter`` and to the ``ReadClient`` of the market client. These tests prove the sharing
from both sides: an admission on one lowers the headroom of the other, a 429 or a 418 seen by one is
seen by the other, the COIN-M host spends from the futures pool, and the used-weight header of an
endpoint the exchange calls inaccurate is never adopted. They also pin that the adapter keeps
building its own budgets when it is given none, and refuses budgets that break the one-pool rule.
"""

import asyncio
import inspect
from collections.abc import Awaitable, Callable
from types import MappingProxyType

import pytest

from tests.unit.binance_market.rest_support import (
    ScriptedMarket,
    raw_body,
    scripted_market,
    settings_for,
)
from tests.unit.binance_read import fixtures
from tests.unit.binance_read.scripted import response
from trader.adapters.base import public_surface
from trader.adapters.binance import BinanceAdapter
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.budget import Lane, WeightBudget
from trader.adapters.binance.endpoints import HostKind
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.outcomes import ExchangeReadError, OutcomeClass

TIME = "/fapi/v1/time"
FAPI_BOOK = "/fapi/v1/ticker/bookTicker"
DAPI_BOOK = "/dapi/v1/ticker/bookTicker"
WEIGHT_HEADER = "X-MBX-USED-WEIGHT-1M"


def run[T](call: Callable[[], Awaitable[T]]) -> T:
    """Run one call in a fresh event loop."""

    async def main() -> T:
        return await call()

    return asyncio.run(main())


def tiny_pool() -> ScriptedMarket:
    """A rig whose pool is 10 weight per minute and all of it open to the data lanes."""
    return scripted_market(ip_weight_limit_per_minute=10, ip_weight_fraction=1.0)


def serve_time(rig: ScriptedMarket) -> None:
    rig.scripted.on(TIME, response(fixtures.time_body(1_791_619_348_938)))


# --- the budgets ----------------------------------------------------------------------------------


def test_default_budgets_hold_one_pool_for_futures_and_coin_m_and_one_for_spot() -> None:
    clock = ManualClock(start_utc_ns=1, start_monotonic_ns=1)
    budgets = default_budgets(settings_for("https://f.example.invalid", None), clock)
    assert isinstance(budgets, MappingProxyType)
    assert set(budgets) == set(HostKind)
    assert budgets[HostKind.COIN_M] is budgets[HostKind.FUTURES]
    assert budgets[HostKind.SPOT] is not budgets[HostKind.FUTURES]
    assert budgets[HostKind.FUTURES].snapshot().limit_per_minute == 2400
    assert budgets[HostKind.FUTURES].snapshot().cap_non_protect == 1200  # rate.ip_weight_fraction


def test_each_call_of_default_budgets_makes_new_budgets() -> None:
    clock = ManualClock(start_utc_ns=1, start_monotonic_ns=1)
    settings = settings_for("https://f.example.invalid", None)
    assert (
        default_budgets(settings, clock)[HostKind.FUTURES]
        is not (default_budgets(settings, clock)[HostKind.FUTURES])
    )


def test_the_rig_hands_the_same_objects_to_the_adapter_and_the_market_client() -> None:
    rig = scripted_market()
    snapshots = rig.adapter.budget_snapshots()
    assert snapshots[HostKind.FUTURES] == snapshots[HostKind.COIN_M]
    for host in HostKind:
        assert rig.adapter._budgets[host] is rig.budgets[host]


# --- one pool, from both sides -------------------------------------------------------------------


def test_a_dapi_read_of_the_market_client_lowers_the_headroom_of_the_adapter() -> None:
    rig = tiny_pool()
    rig.scripted.on(DAPI_BOOK, response(raw_body("book_tickers_dapi.json")))
    rig.scripted.on(FAPI_BOOK, response(raw_body("book_tickers_fapi.json")))
    run(lambda: rig.client.fetch_book_tickers(ContractVenue.COIN_M))  # 5 of 10
    assert rig.adapter.budget_snapshots()[HostKind.FUTURES].used_estimate == 5
    run(rig.adapter.book_tickers)  # the adapter's own read, 5 of 10 more
    assert rig.adapter.budget_snapshots()[HostKind.FUTURES].used_estimate == 10
    # the pool is full: the next read of EITHER is refused locally and nothing is sent
    sent = len(rig.scripted.requests)
    with pytest.raises(ExchangeReadError) as adapter_refused:
        run(rig.adapter.book_tickers)
    assert adapter_refused.value.outcome.rule == "local:weight_cap"
    with pytest.raises(MarketRestError) as client_refused:
        run(lambda: rig.client.fetch_book_tickers(ContractVenue.USD_M))
    assert client_refused.value.fault is MarketRestFault.BUDGET_REFUSED
    assert len(rig.scripted.requests) == sent


def test_an_adapter_read_lowers_the_headroom_of_the_market_client() -> None:
    rig = tiny_pool()
    rig.scripted.on(FAPI_BOOK, response(fixtures.book_ticker_body("ABCUSDT")))
    run(rig.adapter.book_tickers)  # 5 of 10
    rig.scripted.on("/fapi/v1/premiumIndex", response(raw_body("premium_index_fapi.json")))
    with pytest.raises(MarketRestError) as refused:  # 10 more does not fit
        run(lambda: rig.client.fetch_mark_prices(ContractVenue.USD_M))
    assert refused.value.fault is MarketRestFault.BUDGET_REFUSED
    assert 0 < (refused.value.retry_after_ns or 0) <= 60 * NS_PER_S
    assert rig.used() == 5


def test_a_429_seen_by_the_market_client_throttles_the_adapter() -> None:
    rig = scripted_market()
    rig.scripted.on(DAPI_BOOK, response({}, status=429, headers=[("Retry-After", "20")]))
    with pytest.raises(MarketRestError):
        run(lambda: rig.client.fetch_book_tickers(ContractVenue.COIN_M))
    serve_time(rig)
    with pytest.raises(ExchangeReadError) as refused:
        run(rig.adapter.server_time_ms)
    assert refused.value.outcome.outcome_class is OutcomeClass.RATE_LIMITED
    assert refused.value.outcome.rule == "local:throttle_active"


def test_a_429_seen_by_the_adapter_throttles_the_market_client() -> None:
    rig = scripted_market()
    rig.scripted.on(FAPI_BOOK, response({}, status=429, headers=[("Retry-After", "20")]))
    with pytest.raises(ExchangeReadError):
        run(rig.adapter.book_tickers)
    sent = len(rig.scripted.requests)
    with pytest.raises(MarketRestError) as refused:
        run(lambda: rig.client.fetch_book_tickers(ContractVenue.COIN_M))
    assert refused.value.fault is MarketRestFault.THROTTLED
    assert refused.value.retry_after_ns == 20 * NS_PER_S
    assert len(rig.scripted.requests) == sent


def test_a_ban_seen_by_the_adapter_stops_the_market_client_too() -> None:
    rig = scripted_market()
    rig.scripted.on(TIME, response({}, status=418, headers=[("Retry-After", "600")]))
    with pytest.raises(ExchangeReadError):
        run(rig.adapter.server_time_ms)
    with pytest.raises(MarketRestError) as refused:
        run(lambda: rig.client.fetch_mark_prices(ContractVenue.COIN_M))
    assert refused.value.fault is MarketRestFault.BANNED
    assert refused.value.retry_after_ns == 600 * NS_PER_S


def test_the_data_lane_of_the_market_client_cannot_use_the_reserve_of_the_pool() -> None:
    """Lane DATA is capped at ``rate.ip_weight_fraction``; a protect read is not (EXECUTION 12)."""
    rig = scripted_market()
    budget = rig.budgets[HostKind.FUTURES]
    budget.admit(Lane.RECON, 1195)
    rig.scripted.on(FAPI_BOOK, response(raw_body("book_tickers_fapi.json")))
    with pytest.raises(MarketRestError) as refused:  # 1195 + 10 = 1205 is over the cap of 1200
        run(lambda: rig.client.fetch_mark_prices(ContractVenue.USD_M))
    assert refused.value.fault is MarketRestFault.BUDGET_REFUSED
    batch = run(lambda: rig.client.fetch_book_tickers(ContractVenue.USD_M))  # 1195 + 5 = 1200
    assert len(batch.tops) == 15
    assert rig.used() == 1200
    budget.admit(Lane.PROTECT, 1)  # a protection call still gets through (it is only counted)


# --- the used-weight header -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("venue", "path", "name"),
    [
        (ContractVenue.USD_M, FAPI_BOOK, "book_tickers_fapi.json"),
        (ContractVenue.COIN_M, DAPI_BOOK, "book_tickers_dapi.json"),
    ],
)
def test_the_used_weight_header_of_book_ticker_is_never_adopted(
    venue: ContractVenue, path: str, name: str
) -> None:
    rig = scripted_market()
    rig.scripted.on(path, response(raw_body(name), headers=[(WEIGHT_HEADER, "999")]))
    run(lambda: rig.client.fetch_book_tickers(venue))
    snapshot = rig.budgets[HostKind.FUTURES].snapshot()
    assert snapshot.observed_used is None
    assert snapshot.used_estimate == 5  # the budget's own estimate stands
    assert snapshot.missing_weight_headers == 0  # and it does not count the header as missing


def test_the_used_weight_header_of_a_reliable_read_is_adopted() -> None:
    rig = scripted_market()
    rig.scripted.on(
        "/dapi/v1/premiumIndex",
        response(raw_body("premium_index_dapi.json"), headers=[(WEIGHT_HEADER, "123")]),
    )
    run(lambda: rig.client.fetch_mark_prices(ContractVenue.COIN_M))
    snapshot = rig.budgets[HostKind.FUTURES].snapshot()
    assert snapshot.observed_used == 123
    assert snapshot.used_estimate == 123  # the exchange's counter includes other clients


def test_a_missing_used_weight_header_is_counted() -> None:
    rig = scripted_market()
    rig.scripted.on("/dapi/v1/premiumIndex", response(raw_body("premium_index_dapi.json")))
    run(lambda: rig.client.fetch_mark_prices(ContractVenue.COIN_M))
    assert rig.budgets[HostKind.FUTURES].snapshot().missing_weight_headers == 1


# --- the adapter's constructor -----------------------------------------------------------------


def test_explicit_native_default_budgets_form_an_independent_complete_pool() -> None:
    rig = scripted_market()
    bundle = BinanceClockBundle(
        settings=rig.settings,
        transport=rig.scripted,
        clock=rig.clock,
        budgets=default_budgets(rig.settings, rig.clock),
        states=(),
        ledgers=(),
    )
    alone = bundle.new_adapter(credentials=None)
    snapshots = alone.budget_snapshots()
    assert set(snapshots) == set(HostKind)
    serve_time(rig)
    run(alone.server_time_ms)
    assert alone.budget_snapshots()[HostKind.FUTURES].own_in_window == 1
    assert alone.budget_snapshots()[HostKind.COIN_M].own_in_window == 1  # one pool inside it
    assert rig.used() == 0  # and it is not the pool of the rig


def test_adapter_native_collaborators_are_required_keyword_only_and_factory_credentials_explicit() -> (
    None
):
    signature = inspect.signature(BinanceAdapter.__init__)
    for name in ("read_client", "clock_service"):
        parameter = signature.parameters[name]
        assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
        assert parameter.default is inspect.Parameter.empty
    assert "budgets" not in signature.parameters
    credentials = inspect.signature(BinanceClockBundle.new_adapter).parameters["credentials"]
    assert credentials.kind is inspect.Parameter.KEYWORD_ONLY
    assert credentials.default is inspect.Parameter.empty


def test_the_public_surface_of_the_adapter_did_not_grow() -> None:
    assert "budgets" not in public_surface(BinanceAdapter)
    assert not [name for name in public_surface(BinanceAdapter) if "default_budgets" in name]


def test_budgets_that_lack_a_host_are_refused() -> None:
    rig = scripted_market()
    full = default_budgets(rig.settings, rig.clock)
    for missing in HostKind:
        partial = {host: budget for host, budget in full.items() if host is not missing}
        with pytest.raises(ValueError, match="every host kind"):
            BinanceClockBundle(
                settings=rig.settings,
                transport=rig.scripted,
                clock=rig.clock,
                budgets=partial,
                states=(),
                ledgers=(),
            )
        assert rig.scripted.requests == []


def test_budgets_in_which_coin_m_has_a_pool_of_its_own_are_refused() -> None:
    """USD-M and COIN-M share ONE pool (binance.md fact 9, LIVE): two pools would double the cap."""
    rig = scripted_market()
    full = dict(default_budgets(rig.settings, rig.clock))
    full[HostKind.COIN_M] = WeightBudget(rig.clock, limit_per_minute=2400, non_protect_fraction=0.5)
    with pytest.raises(ValueError, match="one weight pool"):
        BinanceClockBundle(
            settings=rig.settings,
            transport=rig.scripted,
            clock=rig.clock,
            budgets=full,
            states=(),
            ledgers=(),
        )
    assert rig.scripted.requests == []


def test_the_adapter_keeps_the_budgets_it_was_given_even_if_the_caller_changes_the_mapping() -> (
    None
):
    rig = scripted_market()
    given = dict(default_budgets(rig.settings, rig.clock))
    bundle = BinanceClockBundle(
        settings=rig.settings,
        transport=rig.scripted,
        clock=rig.clock,
        budgets=given,
        states=(),
        ledgers=(),
    )
    adapter = bundle.new_adapter(credentials=None)
    given.clear()
    assert set(adapter.budget_snapshots()) == set(HostKind)
