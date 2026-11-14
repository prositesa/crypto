"""The ``ExchangeAdapter`` read-side Protocol, its capabilities and the synthetic fake.

The fake (``support.FakeReadAdapter``) is SYNTHETIC. These tests pin the Protocol to the methods
EXECUTION 10 names for the read side, and show that a conforming adapter works end to end through
the read-only view and the clock-offset estimator.
"""

import asyncio
import inspect
import typing

import pytest
from pydantic import ValidationError

from tests.unit.exchange_core.support import (
    FakeReadAdapter,
    make_algo,
    make_order,
)
from trader.adapters.base.capabilities import AdapterAccess, AdapterCapabilities
from trader.adapters.base.interface import READ_METHODS, ExchangeAdapter
from trader.adapters.base.readonly import ReadOnlyAdapterView
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockOffsetEstimator,
    ClockOffsetState,
    FakeProbe,
    FakeTimeSource,
    ManualClock,
)
from trader_domain.exchange_models import OrderKind, WorkingOrders
from trader_domain.outcomes import ExchangeReadError, OutcomeClass

START_NS = 1_791_504_000 * NS_PER_S


def make_adapter(true_offset_ns: int = 0) -> FakeReadAdapter:
    clock = ManualClock(START_NS, start_monotonic_ns=NS_PER_S)
    probe = FakeProbe(uplink_ns=5 * NS_PER_MS, downlink_ns=5 * NS_PER_MS)
    return FakeReadAdapter(
        clock, FakeTimeSource(clock, true_offset_ns=true_offset_ns, probes=(probe,))
    )


def test_the_protocol_has_exactly_the_documented_read_members() -> None:
    assert typing.get_protocol_members(ExchangeAdapter) == set(READ_METHODS) | {"capabilities"}


def test_every_read_method_is_a_coroutine_function() -> None:
    for name in READ_METHODS:
        assert inspect.iscoroutinefunction(getattr(ExchangeAdapter, name)), name


def test_the_methods_cover_the_read_list_of_the_task() -> None:
    expected = {
        "server_time_ms",  # server time (raw feed of the estimator)
        "server_time_offset",  # EXECUTION 10 session group
        "exchange_info",
        "book_tickers",  # the live side of the listing cross-check
        "account_snapshot",
        "balances",
        "positions",
        "open_orders",
        "account_config",
        "symbol_config",
        "api_permissions",
        "api_trading_status",  # BX-DC-13: the lock of the exchange (BX-ACC-10)
    }
    assert expected <= set(READ_METHODS)
    assert {"connect", "close"} <= set(READ_METHODS)


def test_a_conforming_adapter_is_recognised_and_a_partial_one_is_not() -> None:
    adapter: ExchangeAdapter = make_adapter()
    assert isinstance(adapter, ExchangeAdapter)
    assert not isinstance(object(), ExchangeAdapter)

    class Partial:
        capabilities = None

        async def connect(self) -> None: ...

    assert not isinstance(Partial(), ExchangeAdapter)


def test_every_read_returns_data_end_to_end() -> None:
    adapter = make_adapter()

    async def run() -> None:
        await adapter.connect()
        assert adapter.connected
        info = await adapter.exchange_info()
        assert info.spec("BTCUSDT") is not None
        assert [row.symbol for row in (await adapter.book_tickers()).rows] == ["BTCUSDT"]
        snapshot = await adapter.account_snapshot()
        assert snapshot.balances[0].asset == "USDT"
        assert (await adapter.balances())[0].asset == "USDT"
        assert (await adapter.positions())[0].symbol == "ETHUSDT"
        assert (await adapter.account_config()).is_one_way
        assert (await adapter.symbol_config("BTCUSDT"))[0].leverage == 3
        assert (await adapter.symbol_config("NOPEUSDT")) == ()
        assert (await adapter.api_permissions()).withdrawal_disabled
        assert not (await adapter.api_trading_status()).blocking()
        await adapter.close()
        assert not adapter.connected

    asyncio.run(run())
    assert adapter.calls == [
        "connect",
        "exchange_info",
        "book_tickers",
        "account_snapshot",
        "balances",
        "positions",
        "account_config",
        "symbol_config",
        "symbol_config",
        "api_permissions",
        "api_trading_status",
        "close",
    ]


def test_open_orders_return_both_stores_tagged_by_kind() -> None:
    adapter = make_adapter()
    working = asyncio.run(adapter.open_orders())
    assert [order.kind for order in working.normal] == [OrderKind.ORDER]
    assert [algo.kind for algo in working.algo] == [OrderKind.ALGO]
    assert working.total == 2


def test_open_orders_narrowed_to_a_symbol_keeps_both_stores() -> None:
    adapter = make_adapter()
    adapter.working = WorkingOrders(
        normal=(make_order(), make_order(order_id=2, symbol="ETHUSDT")),
        algo=(make_algo(), make_algo(algo_id=9, symbol="ETHUSDT")),
        as_of_utc_ns=adapter.working.as_of_utc_ns,
    )
    working = asyncio.run(adapter.open_orders("ETHUSDT"))
    assert working.symbol_scope == "ETHUSDT"
    assert [order.order_id for order in working.normal] == [2]
    assert [algo.algo_id for algo in working.algo] == [9]


def test_a_failed_read_raises_and_never_returns_an_empty_result() -> None:
    adapter = make_adapter()
    adapter.fail["open_orders"] = OutcomeClass.INDETERMINATE
    with pytest.raises(ExchangeReadError) as raised:
        asyncio.run(adapter.open_orders())
    assert raised.value.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert raised.value.operation == "open_orders"
    # the injected failure is consumed: the next read succeeds
    assert asyncio.run(adapter.open_orders()).total == 2


def test_the_adapter_feeds_the_estimator_as_an_async_time_source() -> None:
    adapter = make_adapter(true_offset_ns=2_000_000_000)
    estimator = ClockOffsetEstimator(adapter._clock)
    report = asyncio.run(estimator.measure_round_async(adapter))
    assert report.accepted == 8
    assert report.estimate.state is ClockOffsetState.NO_TRADE  # 2 s of skew blocks entries
    assert report.estimate.usable_for_signing


def test_server_time_offset_returns_the_estimate_of_a_measured_round() -> None:
    adapter = make_adapter(true_offset_ns=3 * NS_PER_MS)
    estimate = asyncio.run(adapter.server_time_offset())
    assert estimate.state is ClockOffsetState.OK
    assert estimate.offset_ns is not None
    assert abs(estimate.offset_ns - 3 * NS_PER_MS) <= NS_PER_MS
    assert estimate.samples_usable == 8


def test_the_read_only_view_is_itself_an_exchange_adapter_and_delegates() -> None:
    adapter = make_adapter()
    view: ExchangeAdapter = ReadOnlyAdapterView(adapter)
    assert isinstance(view, ExchangeAdapter)

    async def run() -> None:
        await view.connect()
        assert (await view.positions())[0].symbol == "ETHUSDT"
        assert (await view.open_orders("BTCUSDT")).symbol_scope == "BTCUSDT"
        assert (await view.exchange_info()).spec("BTCUSDT") is not None
        assert (await view.account_snapshot()).balances
        assert (await view.balances())[0].asset == "USDT"
        assert (await view.account_config()).is_single_asset
        assert (await view.symbol_config())[0].symbol == "BTCUSDT"
        assert (await view.api_permissions()).trading_scope_clean
        assert (await view.api_trading_status("ETHUSDT")).indicators[0].scope == "ETHUSDT"
        assert (await view.server_time_offset()).samples_usable == 8
        assert isinstance(await view.server_time_ms(), int)
        await view.close()

    asyncio.run(run())
    assert view.capabilities.venue == "SYNTHETIC"
    assert adapter.calls.count("positions") == 1
    assert not adapter.connected


# --- capabilities -----------------------------------------------------------------------------


def test_capabilities_are_read_only_frozen_and_strict() -> None:
    capabilities = make_adapter().capabilities
    assert capabilities.access is AdapterAccess.READ_ONLY
    assert capabilities.separate_conditional_store
    with pytest.raises(ValidationError):
        capabilities.algo_orders = False  # type: ignore[misc]
    with pytest.raises(ValidationError):
        AdapterCapabilities(
            venue="X",
            algo_orders=1,  # type: ignore[arg-type]
            separate_conditional_store=True,
            permission_read=True,
        )
    with pytest.raises(ValidationError):
        AdapterCapabilities(
            venue="X",
            algo_orders=True,
            separate_conditional_store=True,
            permission_read=True,
            preplaced_stop="PROVEN_DEMO",  # type: ignore[call-arg]  # a trade-face flag: not here
        )


def test_capabilities_cannot_claim_write_access() -> None:
    with pytest.raises(ValidationError):
        AdapterCapabilities(
            venue="X",
            access="READ_WRITE",  # type: ignore[arg-type]
            algo_orders=True,
            separate_conditional_store=True,
            permission_read=True,
        )
