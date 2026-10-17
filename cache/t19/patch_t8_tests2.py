from pathlib import Path

p = Path("tests/unit/binance_market/test_market_client_failures.py")
s = p.read_text(encoding="utf-8")

old = '''def test_a_host_that_is_not_configured_is_rejected_before_anything_is_sent() -> None:'''
new = '''def test_a_closed_transport_is_not_charged_because_nothing_left_the_machine() -> None:
    """T8 review F1: the weight stayed reserved when the transport was closed."""
    rig = scripted_market()

    def closed(_request: object) -> Any:
        raise TransportClosedError("the transport was closed")

    rig.scripted.on(BOOK, closed)
    assert failure_of(book_call(rig, ContractVenue.USD_M)).fault is MarketRestFault.UNREACHABLE
    assert rig.used() == 0
    assert rig.scripted.requests == []


# --- the closed set of endpoints is a runtime fact (T8 review F2) -------------------------------


def stray_row(path: str, name: str = "stray") -> Any:
    """A row that is not in the market table (a planted or copied one)."""
    return replace(PREMIUM_INDEX, name=name, path=path)


@pytest.mark.parametrize(
    "path",
    [
        "/fapi/v1/historicalTrades",
        "/fapi/v1/aggTrades",
        "/fapi/v1/" + "histor" + "icalTrades",
        "/futures/data/topLongShortAccountRatio",
        "/fapi/v1/ticker/24hr",
    ],
)
def test_a_row_that_is_not_in_the_table_is_refused_before_the_budget_is_touched(
    path: str,
) -> None:
    rig = scripted_market()
    error = failure_of(lambda: rig.client._get(stray_row(path)))
    assert error.fault is MarketRestFault.REJECTED
    assert RULE_NOT_IN_TABLE in str(error)
    assert rig.scripted.requests == []
    assert rig.used() == 0


def test_an_equal_copy_of_a_table_row_is_not_the_row() -> None:
    """The check is by identity: a copy with the same values is a different object."""
    rig = scripted_market()
    copy_of_premium = replace(PREMIUM_INDEX)
    assert copy_of_premium == PREMIUM_INDEX
    assert copy_of_premium is not PREMIUM_INDEX
    error = failure_of(lambda: rig.client._get(copy_of_premium))
    assert error.fault is MarketRestFault.REJECTED
    assert rig.scripted.requests == []


def test_every_row_of_the_table_passes_the_check() -> None:
    rig = scripted_market()
    for row in MARKET_ENDPOINTS.values():
        rig.scripted.on(row.path, response({}, status=500))
    for row in MARKET_ENDPOINTS.values():
        error = failure_of(lambda row=row: rig.client._get(row))  # type: ignore[misc]
        assert RULE_NOT_IN_TABLE not in str(error), row.name


# --- one pool, one set of budget objects (T8 review F5) -----------------------------------------


def test_a_market_client_with_other_budget_objects_than_its_read_client_is_refused() -> None:
    rig = scripted_market()
    other = default_budgets(rig.settings, rig.clock)
    read_client = ReadClient(
        settings=rig.settings,
        transport=rig.scripted,
        budgets=rig.budgets,
        signer=None,
        on_clock_refused=lambda: None,
    )
    assert read_client.budgets is rig.budgets
    with pytest.raises(ValueError, match="budget objects of the read client"):
        BinanceMarketClient(
            read_client, budgets=other, clock=rig.clock, exchange_now=lambda: ExchangeNow(1, 1)
        )


def test_a_market_client_with_one_host_missing_from_its_budgets_is_refused() -> None:
    rig = scripted_market()
    read_client = ReadClient(
        settings=rig.settings,
        transport=rig.scripted,
        budgets=rig.budgets,
        signer=None,
        on_clock_refused=lambda: None,
    )
    fewer = {HostKind.FUTURES: rig.budgets[HostKind.FUTURES]}
    with pytest.raises(ValueError, match="budget objects of the read client"):
        BinanceMarketClient(
            read_client, budgets=fewer, clock=rig.clock, exchange_now=lambda: ExchangeNow(1, 1)
        )


def test_the_same_budget_objects_in_another_mapping_are_accepted() -> None:
    rig = scripted_market()
    read_client = ReadClient(
        settings=rig.settings,
        transport=rig.scripted,
        budgets=rig.budgets,
        signer=None,
        on_clock_refused=lambda: None,
    )
    copy_of_mapping = dict(rig.budgets)
    client = BinanceMarketClient(
        read_client, budgets=copy_of_mapping, clock=rig.clock, exchange_now=lambda: ExchangeNow(1, 1)
    )
    assert client.diagnostics().faults == {}


def test_a_host_that_is_not_configured_is_rejected_before_anything_is_sent() -> None:'''
assert s.count(old) == 1
s = s.replace(old, new, 1)

old = '''import asyncio
from collections.abc import Awaitable, Callable
from typing import Any
'''
new = '''import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import Any
'''
assert s.count(old) == 1
s = s.replace(old, new, 1)
old = '''from trader.adapters.binance.budget import BAN_MINIMUM_S, THROTTLE_DEFAULT_S, Lane
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.market_client import ExchangeNow
from trader.adapters.binance.market_endpoints import depth_endpoint
'''
new = '''from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.budget import BAN_MINIMUM_S, THROTTLE_DEFAULT_S, Lane
from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.market_client import RULE_NOT_IN_TABLE, BinanceMarketClient, ExchangeNow
from trader.adapters.binance.market_endpoints import (
    MARKET_ENDPOINTS,
    PREMIUM_INDEX,
    depth_endpoint,
)
'''
assert s.count(old) == 1
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8", newline="\n")
