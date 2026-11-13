"""End-to-end reads against the loopback fake: real stdlib transport, real signer, real parsers.

The fake hosts enforce the documented signing rules (key header, signature last and valid over the
transmitted query, timestamp window), so a pass here means the request the adapter put on the wire
is one that the documented rules accept. It does NOT mean the real exchange accepts it: whether
``fapi`` REST accepts an Ed25519 signature is BX-SEC-03 / BX-PROBE-14, answered only by the user's
own signed read (the fake is a model of the documented rules, nothing more).
"""

from decimal import Decimal

import pytest

from tests.unit.binance_read import fixtures
from tests.unit.binance_read.fake_exchange import json_reply
from tests.unit.binance_read.rig import (
    API_KEY,
    FUTURES_SIGNED_PATHS,
    SPOT_SIGNED_PATH,
    LoopbackRig,
    run_loopback,
)
from trader.adapters.base import ExchangeAdapter
from trader.adapters.binance.endpoints import READ_ENDPOINTS, HostKind
from trader_domain.exchange_models import (
    AlgoStatus,
    MarginType,
    OrderKind,
    OrderStatus,
    PositionDirection,
    SymbolStatus,
)
from trader_domain.outcomes import ExchangeReadError, OutcomeClass


def test_the_adapter_satisfies_the_exchange_adapter_protocol() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        adapter = rig.adapter()
        assert isinstance(adapter, ExchangeAdapter)

    run_loopback(scenario)


def test_server_time_is_the_raw_exchange_reading_and_unsigned() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        adapter = rig.adapter()
        value = await adapter.server_time_ms()
        assert abs(value - rig.futures.server_time_ms()) < 5_000
        (request,) = rig.futures.requests_for("/fapi/v1/time")
        assert request.query == {}
        assert not request.has_api_key_header

    run_loopback(scenario)


def test_connect_measures_the_clock_offset_once_when_asked() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        adapter = rig.adapter(sync_clock_on_connect=True)
        await adapter.connect()
        probes = len(rig.futures.requests_for("/fapi/v1/time"))
        assert probes == 1 + 3  # one warm-up that is never a sample, then SAMPLES_PER_ROUND
        estimate = adapter.clock_estimate()
        assert estimate.usable_for_signing
        await adapter.connect()  # idempotent: no second round
        assert len(rig.futures.requests_for("/fapi/v1/time")) == probes

    run_loopback(scenario)


def test_exchange_info_is_parsed_without_a_key_and_adopts_the_live_weight_limit() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        rig.futures.respond("/fapi/v1/exchangeInfo", fixtures.exchange_info_body())
        adapter = rig.adapter(signed=False)
        info = await adapter.exchange_info()
        assert {spec.symbol for spec in info.symbols} == {"ABCUSDT", "XYZUSDT"}
        spec = info.spec("ABCUSDT")
        assert spec is not None
        assert spec.tick_size == Decimal("0.10")
        assert spec.min_notional == Decimal(5)
        assert spec.is_trading
        report = adapter.exchange_info_report()
        assert report is not None
        assert report.symbol_count == 2
        assert report.weight_limit_adopted == 2400
        (request,) = rig.futures.requests_for("/fapi/v1/exchangeInfo")
        assert not request.has_api_key_header

    run_loopback(scenario)


def test_the_captured_real_exchange_info_shape_parses() -> None:
    """CAPTURED probe 8: five of the real symbols, their real top-level keys."""

    async def scenario(rig: LoopbackRig) -> None:
        rig.futures.respond("/fapi/v1/exchangeInfo", fixtures.captured_exchange_info())
        info = await rig.adapter(signed=False).exchange_info()
        statuses = {spec.symbol: spec.status for spec in info.symbols}
        assert statuses["BTCUSDT"] is SymbolStatus.TRADING
        assert statuses["OMGUSDT"] is SymbolStatus.SETTLING
        assert statuses["GAIBUSDT"] is SymbolStatus.PENDING_TRADING
        assert len(info.symbols) == 5

    run_loopback(scenario)


def test_every_signed_read_carries_a_valid_signature_and_the_key_header() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        adapter = rig.adapter()
        await adapter.server_time_offset()
        await adapter.account_snapshot()
        await adapter.balances()
        await adapter.positions()
        await adapter.open_orders()
        await adapter.account_config()
        await adapter.symbol_config()
        await adapter.api_trading_status()
        await adapter.position_mode()
        await adapter.multi_assets_mode()
        await adapter.commission_rate("ABCUSDT")
        await adapter.api_permissions()
        for path in FUTURES_SIGNED_PATHS:
            requests = rig.futures.requests_for(path)
            assert requests, path
            for request in requests:
                assert request.headers["x-mbx-apikey"] == API_KEY
                names = list(request.query)
                assert names[-3:] == ["recvWindow", "timestamp", "signature"], path
        (restrictions,) = rig.spot.requests_for(SPOT_SIGNED_PATH)
        assert restrictions.headers["x-mbx-apikey"] == API_KEY
        # The fake answered 200 only because the signature verified with the PUBLIC key.
        assert rig.futures.methods_seen() == {"GET"}
        assert rig.spot.methods_seen() == {"GET"}

    run_loopback(scenario)


def test_the_balance_account_and_position_reads_return_decimal_models() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        adapter = rig.adapter()
        await adapter.server_time_offset()
        balances = await adapter.balances()
        assert {b.asset for b in balances} == {"USDT", "BNB"}
        assert balances[0].wallet_balance == Decimal("1000.50000000")
        snapshot = await adapter.account_snapshot()
        assert snapshot.total_wallet_balance == Decimal("1000.50000000")
        assert snapshot.total_unrealized_pnl == Decimal("-2.50000000")
        positions = await adapter.positions()
        by_symbol = {p.symbol: p for p in positions}
        assert by_symbol["ABCUSDT"].direction is PositionDirection.SHORT
        assert by_symbol["ABCUSDT"].liquidation_price == Decimal("150.30")
        assert by_symbol["XYZUSDT"].direction is PositionDirection.FLAT
        assert not by_symbol["XYZUSDT"].is_open

    run_loopback(scenario)


def test_open_orders_reads_both_stores_and_merges_them() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        adapter = rig.adapter()
        await adapter.server_time_offset()
        working = await adapter.open_orders()
        assert working.total == 2
        (order,) = working.normal
        (algo,) = working.algo
        assert order.kind is OrderKind.ORDER
        assert order.status is OrderStatus.PARTIALLY_FILLED
        assert algo.kind is OrderKind.ALGO
        assert algo.status is AlgoStatus.NEW
        assert algo.actual_order_id is None
        assert len(rig.futures.requests_for("/fapi/v1/openOrders")) == 1
        assert len(rig.futures.requests_for("/fapi/v1/openAlgoOrders")) == 1

    run_loopback(scenario)


def test_open_orders_for_a_symbol_sends_the_symbol_to_both_stores() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        adapter = rig.adapter()
        await adapter.server_time_offset()
        working = await adapter.open_orders("ABCUSDT")
        assert working.symbol_scope == "ABCUSDT"
        for path in ("/fapi/v1/openOrders", "/fapi/v1/openAlgoOrders"):
            (request,) = rig.futures.requests_for(path)
            assert request.query["symbol"] == "ABCUSDT"

    run_loopback(scenario)


def test_configuration_reads_return_the_documented_fields() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        adapter = rig.adapter()
        await adapter.server_time_offset()
        config = await adapter.account_config()
        assert config.is_one_way
        assert config.is_single_asset
        configs = await adapter.symbol_config()
        assert configs[0].margin_type is MarginType.ISOLATED
        assert configs[0].leverage == 3
        assert (await adapter.position_mode()).is_one_way
        assert (await adapter.multi_assets_mode()).is_single_asset
        rate = await adapter.commission_rate("ABCUSDT")
        assert rate.taker_commission_rate == Decimal("0.000500")

    run_loopback(scenario)


def test_api_permissions_is_read_from_the_spot_host_only() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        adapter = rig.adapter()
        await adapter.server_time_offset()
        restrictions = await adapter.api_permissions()
        assert restrictions.withdrawal_disabled
        assert restrictions.enable_reading is True
        assert rig.futures.requests_for(SPOT_SIGNED_PATH) == []
        assert len(rig.spot.requests_for(SPOT_SIGNED_PATH)) == 1
        assert rig.spot.requests_for("/fapi/v1/time") == []

    run_loopback(scenario)


def test_the_budget_tracks_the_weight_the_fake_counted() -> None:
    """The weights in the endpoint table agree with the documented ones the fake counts by."""

    async def scenario(rig: LoopbackRig) -> None:
        adapter = rig.adapter()
        await adapter.server_time_offset()  # warm-up + 3 x time
        await adapter.account_snapshot()  # 5
        await adapter.open_orders()  # 40 + 40
        await adapter.open_orders("ABCUSDT")  # 1 + 1
        await adapter.position_mode()  # 30
        snapshot = adapter.budget_snapshots()[HostKind.FUTURES]
        assert rig.futures.used_weight == (1 + 3) + 5 + 80 + 2 + 30
        assert snapshot.observed_used == rig.futures.used_weight
        assert snapshot.own_in_window == rig.futures.used_weight
        assert snapshot.missing_weight_headers == 0

    run_loopback(scenario)


@pytest.mark.parametrize("path", list(FUTURES_SIGNED_PATHS))
def test_a_signed_read_without_an_offset_sends_nothing(path: str) -> None:
    """BX-TIME-01 / BX-DC-10: no usable clock offset means no signed request (fail closed)."""
    endpoint = next(e for e in READ_ENDPOINTS.values() if e.path == path)
    method_name = {
        "account": "account_snapshot",
        "balance": "balances",
        "position_risk": "positions",
        "working_orders": "open_orders",
        "working_algo_orders": "open_orders",
        "account_config": "account_config",
        "symbol_config": "symbol_config",
        "api_trading_status": "api_trading_status",
        "position_mode": "position_mode",
        "multi_assets_mode": "multi_assets_mode",
        "commission_rate": "commission_rate",
    }[endpoint.name]

    async def scenario(rig: LoopbackRig) -> None:
        adapter = rig.adapter()
        method = getattr(adapter, method_name)
        arguments = ("ABCUSDT",) if method_name == "commission_rate" else ()
        with pytest.raises(ExchangeReadError) as raised:
            await method(*arguments)
        assert raised.value.outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK
        assert raised.value.outcome.rule == "local:signing_refused"
        assert rig.futures.requests == []

    run_loopback(scenario)


def test_a_public_adapter_refuses_signed_reads_and_sends_nothing() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        adapter = rig.adapter(signed=False)
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.balances()
        assert raised.value.outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK
        assert raised.value.outcome.rule == "local:no_signing_key"
        assert rig.futures.requests == []
        # The public reads still work on the same adapter.
        assert await adapter.server_time_ms() > 0

    run_loopback(scenario)


def test_a_wrong_api_key_is_answered_with_the_documented_code() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        rig.futures.api_key = "SOME-OTHER-KEY"
        adapter = rig.adapter()
        await adapter.server_time_offset()
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.account_config()
        outcome = raised.value.outcome
        assert outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK
        assert outcome.exchange_code == -2015

    run_loopback(scenario)


def test_an_unsigned_fake_route_is_not_given_the_key() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        rig.futures.route("/fapi/v1/time", lambda _: json_reply(fixtures.time_body(1)))
        adapter = rig.adapter()
        await adapter.server_time_ms()
        assert not rig.futures.requests_for("/fapi/v1/time")[0].has_api_key_header

    run_loopback(scenario)
