"""Adapter behaviour that is not a parser or a class table: both stores, symbols, budget, settings.

Scripted answers (no socket) for the logic, loopback for the one case where bytes on the wire
matter (a non-ASCII symbol, BX-ENV-07).
"""

import asyncio
from typing import Any

import pytest

from tests.unit.binance_read import fixtures
from tests.unit.binance_read.rig import (
    SCRIPTED_ORIGIN,
    SCRIPTED_SPOT_ORIGIN,
    LoopbackRig,
    ScriptedRig,
    credentials_for,
    new_private_key,
    run_loopback,
    scripted_rig,
)
from tests.unit.binance_read.scripted import query_of, response
from trader.adapters.base.transport import Secret
from trader.adapters.binance import BinanceAdapter, BinanceReadSettings, ReadCredentials
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.settings import DEFAULT_EXCHANGE_INFO_MAX_BYTES
from trader_domain.exchange_models import OrderStatus
from trader_domain.outcomes import ExchangeReadError, OutcomeClass

OPEN_ORDERS = "/fapi/v1/openOrders"
OPEN_ALGO = "/fapi/v1/openAlgoOrders"
EXCHANGE_INFO = "/fapi/v1/exchangeInfo"
RESTRICTIONS = "/sapi/v1/account/apiRestrictions"


async def primed(rig: ScriptedRig, **overrides: Any) -> BinanceAdapter:
    """An adapter with a usable clock offset."""
    adapter = rig.adapter(**overrides)
    await adapter.server_time_offset()
    rig.transport.requests.clear()
    return adapter


# --- both stores or nothing ---------------------------------------------------------------------


def test_a_failing_algo_store_fails_the_whole_read_and_never_returns_the_normal_store_alone() -> (
    None
):
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(OPEN_ORDERS, response([fixtures.order_row()]))
        rig.transport.on(OPEN_ALGO, response(b"", status=500))
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.open_orders()
        assert raised.value.operation == "working_algo_orders"
        assert rig.transport.paths() == [OPEN_ORDERS, OPEN_ALGO]

    asyncio.run(scenario())


def test_a_failing_normal_store_stops_before_the_algo_store_is_asked() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(OPEN_ORDERS, response(fixtures.error_body(-1003), status=429))
        rig.transport.on(OPEN_ALGO, response([fixtures.algo_row()]))
        with pytest.raises(ExchangeReadError):
            await adapter.open_orders()
        assert rig.transport.paths() == [OPEN_ORDERS]

    asyncio.run(scenario())


def test_a_parse_failure_in_either_store_fails_the_whole_read() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(OPEN_ORDERS, response([fixtures.order_row()]))
        rig.transport.on(OPEN_ALGO, response({"orders": []}))  # not a plain array (RV shape)
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.open_orders()
        assert raised.value.outcome.outcome_class is OutcomeClass.INDETERMINATE
        assert raised.value.outcome.rule.startswith("parse:openAlgoOrders")

    asyncio.run(scenario())


def test_the_budget_can_stop_the_second_store_and_then_nothing_is_returned() -> None:
    """Two 40-weight reads against a cap of 50: the first goes, the second is refused locally."""

    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig, ip_weight_limit_per_minute=100, ip_weight_fraction=0.5)
        rig.transport.on(OPEN_ORDERS, response([]))
        rig.transport.on(OPEN_ALGO, response([]))
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.open_orders()
        assert raised.value.outcome.outcome_class is OutcomeClass.RATE_LIMITED
        assert raised.value.outcome.rule == "local:weight_cap"
        assert rig.transport.paths() == [OPEN_ORDERS]  # the second request was never sent

    asyncio.run(scenario())


def test_open_orders_per_symbol_costs_one_weight_per_store() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        before = adapter.budget_snapshots()[HostKind.FUTURES].own_in_window
        rig.transport.on(OPEN_ORDERS, response([]))
        rig.transport.on(OPEN_ALGO, response([]))
        working = await adapter.open_orders("ABCUSDT")
        assert working.total == 0
        assert adapter.budget_snapshots()[HostKind.FUTURES].own_in_window - before == 2
        await adapter.open_orders()
        assert adapter.budget_snapshots()[HostKind.FUTURES].own_in_window - before == 2 + 80

    asyncio.run(scenario())


def test_an_order_in_each_store_with_the_same_number_both_survive() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(OPEN_ORDERS, response([fixtures.order_row(order_id=500)]))
        rig.transport.on(OPEN_ALGO, response([fixtures.algo_row(algo_id=500)]))
        working = await adapter.open_orders()
        assert [o.order_id for o in working.normal] == [500]
        assert [a.algo_id for a in working.algo] == [500]
        assert working.normal[0].status is OrderStatus.PARTIALLY_FILLED

    asyncio.run(scenario())


# --- symbols ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "symbol", ["abcusdt", "ABC USDT", "AB&CUSDT=1", "", "A" * 65, "AB\x00CD", "AB\nCD"]
)
def test_a_bad_symbol_is_refused_before_anything_is_sent(symbol: str) -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        for call in (adapter.open_orders, adapter.symbol_config, adapter.commission_rate):
            with pytest.raises(ValueError, match="valid exchange symbol"):
                await call(symbol)
        assert rig.transport.requests == []

    asyncio.run(scenario())


def test_the_symbol_goes_into_the_query_unchanged_before_the_signature() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on("/fapi/v1/symbolConfig", response([fixtures.symbol_config_row("ETHUSDT")]))
        await adapter.symbol_config("ETHUSDT")
        request = rig.transport.requests[-1]
        assert [name for name, _ in request.query] == [
            "symbol",
            "recvWindow",
            "timestamp",
            "signature",
        ]
        assert query_of(request)["symbol"] == "ETHUSDT"

    asyncio.run(scenario())


def test_a_non_ascii_symbol_reaches_the_server_intact_and_the_signature_still_verifies() -> None:
    """BX-ENV-07: such symbols exist; they are percent-encoded as UTF-8 and signed as sent."""

    async def scenario(rig: LoopbackRig) -> None:
        rig.futures.respond(
            "/fapi/v1/symbolConfig", [fixtures.symbol_config_row("测试USDT")], signed=True
        )
        adapter = rig.adapter()
        await adapter.server_time_offset()
        (config,) = await adapter.symbol_config("测试USDT")
        assert config.symbol == "测试USDT"
        (request,) = rig.futures.requests_for("/fapi/v1/symbolConfig")
        assert request.query["symbol"] == "测试USDT"
        assert "%E6%B5%8B" in request.raw_query  # percent-encoded UTF-8 on the wire

    run_loopback(scenario)


# --- configuration of hosts ---------------------------------------------------------------------


def test_without_a_spot_host_the_permission_read_is_refused_locally() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig, spot_origin=None)
        assert not adapter.capabilities.permission_read
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.api_permissions()
        assert raised.value.outcome.rule == "local:spot_origin_not_configured"
        assert rig.transport.requests == []

    asyncio.run(scenario())


def test_permissions_are_asked_of_the_spot_origin_and_everything_else_of_the_futures_origin() -> (
    None
):
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(RESTRICTIONS, response(fixtures.restrictions_body()))
        rig.transport.on("/fapi/v1/accountConfig", response(fixtures.account_config_body()))
        await adapter.api_permissions()
        await adapter.account_config()
        origins = {request.path: request.origin for request in rig.transport.requests}
        assert origins[RESTRICTIONS] == SCRIPTED_SPOT_ORIGIN
        assert origins["/fapi/v1/accountConfig"] == SCRIPTED_ORIGIN

    asyncio.run(scenario())


def test_the_capabilities_describe_the_binance_futures_venue() -> None:
    capabilities = scripted_rig().adapter().capabilities
    assert capabilities.venue == "BINANCE_USDM"
    assert capabilities.algo_orders
    assert capabilities.separate_conditional_store
    assert capabilities.permission_read
    assert capabilities.client_id_rule == r"^[\.A-Z\:/a-z0-9_-]{1,36}$"


def test_the_spot_pool_is_unknown_so_it_has_no_cap_but_it_is_counted() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(RESTRICTIONS, response(fixtures.restrictions_body()))
        await adapter.api_permissions()
        snapshot = adapter.budget_snapshots()[HostKind.SPOT]
        assert snapshot.cap_non_protect is None
        assert snapshot.own_in_window == 1

    asyncio.run(scenario())


# --- exchange info report -----------------------------------------------------------------------


def test_the_live_weight_pool_becomes_the_budget_and_a_lower_one_shrinks_the_cap() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = rig.adapter(signed=False)
        body = fixtures.exchange_info_body()
        body["rateLimits"][0]["limit"] = 1000
        rig.transport.on(EXCHANGE_INFO, response(body))
        await adapter.exchange_info()
        snapshot = adapter.budget_snapshots()[HostKind.FUTURES]
        assert snapshot.limit_per_minute == 1000
        assert snapshot.cap_non_protect == 500
        report = adapter.exchange_info_report()
        assert report is not None
        assert report.weight_limit_adopted == 1000

    asyncio.run(scenario())


def test_an_answer_without_a_weight_limit_leaves_the_configured_pool() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = rig.adapter(signed=False)
        body = fixtures.exchange_info_body(rateLimits=[])
        rig.transport.on(EXCHANGE_INFO, response(body))
        await adapter.exchange_info()
        assert adapter.budget_snapshots()[HostKind.FUTURES].limit_per_minute == 2400
        report = adapter.exchange_info_report()
        assert report is not None
        assert report.weight_limit_adopted is None

    asyncio.run(scenario())


def test_skipped_symbols_and_unknown_values_reach_the_report() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = rig.adapter(signed=False)
        broken = fixtures.without_filter(
            fixtures.symbol_entry("OLDUSDT", status="SETTLING"), "MIN_NOTIONAL"
        )
        odd = fixtures.symbol_entry("NEWUSDT", status="HALF_OPEN")
        rig.transport.on(
            EXCHANGE_INFO,
            response(fixtures.exchange_info_body(fixtures.symbol_entry("ABCUSDT"), broken, odd)),
        )
        info = await adapter.exchange_info()
        report = adapter.exchange_info_report()
        assert report is not None
        assert report.symbol_count == 2 == len(info.symbols)
        assert [s.symbol for s in report.skipped] == ["OLDUSDT"]
        assert [(u.field, u.value) for u in report.unknown_values] == [
            ("symbols.status", "HALF_OPEN")
        ]
        assert adapter.read_diagnostics()["exchange_info"] == report.unknown_values

    asyncio.run(scenario())


def test_diagnostics_are_replaced_by_the_next_read_of_the_same_operation() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            "/fapi/v3/positionRisk", response([fixtures.position_row(positionSide="NET")])
        )
        await adapter.positions()
        assert [u.value for u in adapter.read_diagnostics()["positions"]] == ["NET"]
        rig.transport.on("/fapi/v3/positionRisk", response([fixtures.position_row()]))
        await adapter.positions()
        assert adapter.read_diagnostics()["positions"] == ()

    asyncio.run(scenario())


def test_a_failed_read_does_not_overwrite_the_last_good_diagnostics() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            "/fapi/v3/positionRisk", response([fixtures.position_row(positionSide="NET")])
        )
        await adapter.positions()
        rig.transport.on("/fapi/v3/positionRisk", response(b"", status=500))
        with pytest.raises(ExchangeReadError):
            await adapter.positions()
        assert [u.value for u in adapter.read_diagnostics()["positions"]] == ["NET"]

    asyncio.run(scenario())


def test_the_diagnostics_mapping_is_a_copy() -> None:
    adapter = scripted_rig().adapter()
    adapter.read_diagnostics()["x"] = ()  # type: ignore[index]
    assert "x" not in adapter.read_diagnostics()


# --- concurrency and lifecycle ------------------------------------------------------------------


def test_reads_may_run_concurrently_and_each_gets_its_own_answer() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on("/fapi/v3/balance", response(fixtures.balance_rows()))
        rig.transport.on("/fapi/v1/accountConfig", response(fixtures.account_config_body()))
        rig.transport.on("/fapi/v1/positionSide/dual", response({"dualSidePosition": True}))
        balances, config, mode = await asyncio.gather(
            adapter.balances(), adapter.account_config(), adapter.position_mode()
        )
        assert len(balances) == 2
        assert config.is_one_way
        assert not mode.is_one_way

    asyncio.run(scenario())


def test_close_is_idempotent_and_closes_the_transport_once_it_is_asked() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = rig.adapter()
        await adapter.close()
        await adapter.close()
        assert rig.transport.closed

    asyncio.run(scenario())


# --- settings and credentials -------------------------------------------------------------------


def test_settings_normalise_origins_and_reject_a_total_below_the_waits() -> None:
    settings = BinanceReadSettings(futures_origin="HTTPS://Example.INVALID:443/")
    assert settings.futures_origin == "https://example.invalid"
    assert settings.spot_origin is None
    with pytest.raises(ValueError, match="total_ms"):
        BinanceReadSettings(futures_origin=SCRIPTED_ORIGIN, connect_ms=5_000, total_ms=1_000)
    with pytest.raises(ValueError, match="scheme"):
        BinanceReadSettings(futures_origin="ftp://example.invalid")
    with pytest.raises(ValueError, match="forbidden character"):
        BinanceReadSettings(futures_origin="https://user:pw@example.invalid")


@pytest.mark.parametrize("fraction", [0, -0.5, 1.5])
def test_settings_reject_a_bad_weight_fraction(fraction: float) -> None:
    with pytest.raises(ValueError, match="ip_weight_fraction"):
        BinanceReadSettings(futures_origin=SCRIPTED_ORIGIN, ip_weight_fraction=fraction)


def test_settings_are_immutable_and_refuse_unknown_keys() -> None:
    settings = BinanceReadSettings(futures_origin=SCRIPTED_ORIGIN)
    with pytest.raises(ValueError, match="frozen"):
        settings.connect_ms = 1  # type: ignore[misc]
    with pytest.raises(ValueError, match="nonsense"):
        BinanceReadSettings(futures_origin=SCRIPTED_ORIGIN, nonsense=1)  # type: ignore[call-arg]


def test_the_transport_settings_allow_both_origins_and_the_largest_answer() -> None:
    settings = BinanceReadSettings(futures_origin=SCRIPTED_ORIGIN, spot_origin=SCRIPTED_SPOT_ORIGIN)
    transport = settings.transport_settings()
    assert transport.allowed_origins == {SCRIPTED_ORIGIN, SCRIPTED_SPOT_ORIGIN}
    assert transport.max_response_bytes >= DEFAULT_EXCHANGE_INFO_MAX_BYTES
    assert not transport.allow_plaintext_loopback


def test_plaintext_is_refused_unless_it_is_loopback_in_a_test() -> None:
    plain = BinanceReadSettings(futures_origin="http://example.invalid")
    with pytest.raises(ValueError, match="plaintext"):
        plain.transport_settings()
    local = BinanceReadSettings(futures_origin="http://127.0.0.1:9")
    with pytest.raises(ValueError, match="plaintext"):
        local.transport_settings()
    assert local.transport_settings(allow_plaintext_loopback=True).allow_plaintext_loopback


@pytest.mark.parametrize("bad", [0, -1, 60_001])
def test_a_recv_window_outside_one_to_sixty_thousand_is_refused(bad: int) -> None:
    """BX-TIME-01: the account endpoints list 60000 ms as the maximum."""
    with pytest.raises(ValueError, match="recv_window_ms"):
        BinanceReadSettings(futures_origin=SCRIPTED_ORIGIN, recv_window_ms=bad)
    ok = BinanceReadSettings(futures_origin=SCRIPTED_ORIGIN, recv_window_ms=60_000)
    assert ok.recv_window_ms == 60_000


def test_credentials_show_nothing() -> None:
    credentials = ReadCredentials(
        signing_key=credentials_for(new_private_key()).signing_key,
        api_key=Secret("CANARY-KEY-123456"),
    )
    for text in (repr(credentials), str(credentials), f"{credentials}", f"{credentials!r}"):
        assert text == "ReadCredentials(***)"


# --- what goes to the transport -----------------------------------------------------------------


def test_every_request_carries_the_configured_deadlines_and_its_own_size_cap() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(EXCHANGE_INFO, response(fixtures.exchange_info_body()))
        rig.transport.on("/fapi/v1/accountConfig", response(fixtures.account_config_body()))
        rig.transport.requests.clear()
        rig.transport.deadlines_seen.clear()
        await adapter.server_time_ms()
        await adapter.exchange_info()
        await adapter.account_config()
        caps = {request.path: request.max_response_bytes for request in rig.transport.requests}
        assert caps == {
            "/fapi/v1/time": 4 * 1024,
            EXCHANGE_INFO: 16 * 1024 * 1024,
            "/fapi/v1/accountConfig": 4 * 1024 * 1024,
        }
        expected = BinanceReadSettings(futures_origin=SCRIPTED_ORIGIN).deadlines()
        assert expected.write_ms == 10_000  # exec.http.write_timeout_ms (EXECUTION 13)
        assert set(map(repr, rig.transport.deadlines_seen)) == {repr(expected)}

    asyncio.run(scenario())


def test_a_task_cancelled_while_its_request_is_in_flight_is_cancelled_not_swallowed() -> None:
    """The request may have reached the exchange, so its weight stays charged (conservative)."""

    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on("/fapi/v1/accountConfig", response(fixtures.account_config_body()))
        rig.transport.hold = asyncio.Event()
        before = adapter.budget_snapshots()[HostKind.FUTURES].own_in_window
        task = asyncio.ensure_future(adapter.account_config())
        rig.transport.arrived.clear()
        await rig.transport.arrived.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert adapter.budget_snapshots()[HostKind.FUTURES].own_in_window - before == 5
        rig.transport.hold = None
        assert (await adapter.account_config()).fee_tier == 0  # the adapter is still usable

    asyncio.run(scenario())


def test_the_origin_and_path_of_every_public_read_are_the_configured_ones() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = rig.adapter(signed=False)
        rig.transport.on(EXCHANGE_INFO, response(fixtures.exchange_info_body()))
        await adapter.server_time_ms()
        await adapter.exchange_info()
        assert [(r.origin, r.path) for r in rig.transport.requests] == [
            (SCRIPTED_ORIGIN, "/fapi/v1/time"),
            (SCRIPTED_ORIGIN, EXCHANGE_INFO),
        ]
        assert all(r.query == () and r.headers == () for r in rig.transport.requests)

    asyncio.run(scenario())
