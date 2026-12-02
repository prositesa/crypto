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
from trader.adapters.base import DiagnosticsSource, ReadDiagnostics, UnknownValue
from trader.adapters.base.transport import HttpRequest, HttpResponse, RequestRefusedError, Secret
from trader.adapters.binance import BinanceAdapter, BinanceReadSettings, ReadCredentials
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.settings import DEFAULT_EXCHANGE_INFO_MAX_BYTES
from trader.config import default_registry
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import OrderStatus
from trader_domain.outcomes import ExchangeReadError, OutcomeClass

OPEN_ORDERS = "/fapi/v1/openOrders"
OPEN_ALGO = "/fapi/v1/openAlgoOrders"
NINE_HOURS_MS = 9 * 3_600_000
EXCHANGE_INFO = "/fapi/v1/exchangeInfo"
RESTRICTIONS = "/sapi/v1/account/apiRestrictions"


async def primed(rig: ScriptedRig, **overrides: Any) -> BinanceAdapter:
    """An adapter with a usable clock offset."""
    adapter = rig.adapter(**overrides)
    await adapter.server_time_offset()
    rig.transport.requests.clear()
    return adapter


# --- both stores or nothing ---------------------------------------------------------------------


def test_a_failing_normal_store_fails_the_whole_read_and_never_returns_the_algo_store_alone() -> (
    None
):
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(OPEN_ALGO, response([fixtures.algo_row()]))
        rig.transport.on(OPEN_ORDERS, response(b"", status=500))
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.open_orders()
        assert raised.value.operation == "working_orders"
        assert rig.transport.paths() == [OPEN_ALGO, OPEN_ORDERS]

    asyncio.run(scenario())


def test_a_failing_algo_store_stops_before_the_normal_store_is_asked() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(OPEN_ALGO, response(fixtures.error_body(-1003), status=429))
        rig.transport.on(OPEN_ORDERS, response([fixtures.order_row()]))
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.open_orders()
        assert raised.value.operation == "working_algo_orders"
        assert rig.transport.paths() == [OPEN_ALGO]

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
        assert rig.transport.paths() == [OPEN_ALGO]  # the second request was never sent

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


# --- a stop that triggers between the two reads is never in neither (F3) -------------------------


class StopLifecycle:
    """One protective stop that triggers after a chosen number of store reads.

    BX-ALG-10: a triggered conditional order becomes an ordinary order, so it leaves the algo
    store and enters the normal store. The stop here exists throughout; it triggers right after
    request number ``trigger_after`` (0: before any read, 1: between the two reads, 2: after both,
    None: never). The position is counted, not named, so the same script is fair to either order.
    """

    def __init__(self, trigger_after: int | None) -> None:
        self.trigger_after = trigger_after
        self.requests: list[str] = []

    @property
    def triggered(self) -> bool:
        return self.trigger_after is not None and len(self.requests) >= self.trigger_after

    def _answer(
        self, path: str, before: list[dict[str, Any]], after: list[dict[str, Any]]
    ) -> HttpResponse:
        body = after if self.triggered else before
        self.requests.append(path)
        return response(body)

    def algo(self, _: object) -> HttpResponse:
        return self._answer(OPEN_ALGO, [fixtures.algo_row(algo_id=2001)], [])

    def normal(self, _: object) -> HttpResponse:
        return self._answer(OPEN_ORDERS, [], [fixtures.order_row(order_id=9001)])


@pytest.mark.parametrize(
    ("trigger_after", "expected_algo", "expected_normal"),
    [
        (None, 1, 0),  # no trigger: the stop is still conditional
        (0, 0, 1),  # triggered before the first read: an ordinary order only
        (1, 1, 1),  # fires BETWEEN the reads: seen in both stores, never in neither
        (2, 1, 0),  # fires after the second read: seen once, as an algo order
    ],
    ids=["no-trigger", "before-the-reads", "between-the-reads", "after-both-reads"],
)
def test_a_stop_that_triggers_between_the_two_reads_is_seen_at_least_once(
    trigger_after: int | None, expected_algo: int, expected_normal: int
) -> None:
    async def scenario() -> tuple[int, int, list[str]]:
        rig = scripted_rig()
        adapter = await primed(rig)
        lifecycle = StopLifecycle(trigger_after)
        rig.transport.on(OPEN_ALGO, lifecycle.algo)
        rig.transport.on(OPEN_ORDERS, lifecycle.normal)
        working = await adapter.open_orders()
        return len(working.algo), len(working.normal), lifecycle.requests

    algo_seen, normal_seen, requests = asyncio.run(scenario())
    assert algo_seen + normal_seen >= 1  # the stop is NEVER in neither store
    assert (algo_seen, normal_seen) == (expected_algo, expected_normal)
    assert requests == [OPEN_ALGO, OPEN_ORDERS]  # the algo store is read first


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


def _info_with_limits(*limits: dict[str, Any]) -> dict[str, Any]:
    return fixtures.exchange_info_body(rateLimits=list(limits))


def _weight(interval: str, interval_num: int, limit: int) -> dict[str, Any]:
    return {
        "rateLimitType": "REQUEST_WEIGHT",
        "interval": interval,
        "intervalNum": interval_num,
        "limit": limit,
    }


@pytest.mark.parametrize(
    "limits",
    [
        [_weight("MINUTE", 5, 6000)],  # 6000 per FIVE minutes is not the per-minute pool
        [_weight("MINUTE", 2, 1000)],
        [_weight("SECOND", 1, 50)],
        [_weight("HOUR", 1, 99_999)],
        [{"rateLimitType": "ORDERS", "interval": "MINUTE", "intervalNum": 1, "limit": 1200}],
    ],
)
def test_only_a_request_weight_limit_per_one_minute_becomes_the_pool(
    limits: list[dict[str, Any]],
) -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = rig.adapter(signed=False)
        rig.transport.on(EXCHANGE_INFO, response(_info_with_limits(*limits)))
        await adapter.exchange_info()
        snapshot = adapter.budget_snapshots()[HostKind.FUTURES]
        assert snapshot.limit_per_minute == 2400  # the configured pool, unchanged
        report = adapter.exchange_info_report()
        assert report is not None
        assert report.weight_limit_adopted is None

    asyncio.run(scenario())


def test_the_per_minute_limit_is_found_among_limits_of_other_windows() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = rig.adapter(signed=False)
        body = _info_with_limits(
            _weight("MINUTE", 5, 6000),
            _weight("SECOND", 10, 300),
            _weight("MINUTE", 1, 1000),
        )
        rig.transport.on(EXCHANGE_INFO, response(body))
        await adapter.exchange_info()
        snapshot = adapter.budget_snapshots()[HostKind.FUTURES]
        assert snapshot.limit_per_minute == 1000
        assert snapshot.cap_non_protect == 500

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


def test_the_adapter_says_what_its_reads_noticed_through_the_protocol() -> None:
    """F5: the age of the listing, the skipped symbols and the unknown values leave the adapter."""

    async def scenario() -> tuple[ReadDiagnostics, ReadDiagnostics, ReadDiagnostics]:
        rig = scripted_rig(server_offset_ms=0)
        adapter = rig.adapter()
        assert isinstance(adapter, DiagnosticsSource)
        before = adapter.diagnostics()
        await adapter.server_time_offset()
        host_ms = rig.clock.now_utc_ns() // NS_PER_MS
        broken = fixtures.without_filter(
            fixtures.symbol_entry("OLDUSDT", status="SETTLING"), "MIN_NOTIONAL"
        )
        odd = fixtures.symbol_entry("NEWUSDT", status="HALF_OPEN")
        body = fixtures.exchange_info_body(
            fixtures.symbol_entry("ABCUSDT"), broken, odd, serverTime=host_ms - NINE_HOURS_MS
        )
        rig.transport.on(EXCHANGE_INFO, response(body))
        await adapter.exchange_info()
        listing = adapter.diagnostics()
        rig.transport.on(
            "/fapi/v3/positionRisk", response([fixtures.position_row(positionSide="NET")])
        )
        await adapter.positions()
        return before, listing, adapter.diagnostics()

    before, listing, after_positions = asyncio.run(scenario())
    assert before == ReadDiagnostics()  # nothing read, nothing noticed
    assert listing.info_lag_ms is not None
    assert abs(listing.info_lag_ms - NINE_HOURS_MS) < 1_000
    assert listing.skipped_symbols == ("OLDUSDT",)
    assert listing.unknown_values == (UnknownValue("exchange_info", "symbols.status", "HALF_OPEN"),)
    assert after_positions.unknown_values == (
        UnknownValue("exchange_info", "symbols.status", "HALF_OPEN"),
        UnknownValue("positions", "positionRisk.positionSide", "NET"),
    )  # sorted by operation; the listing facts stay


def test_a_clean_read_removes_its_unknown_values_from_the_diagnostics() -> None:
    async def scenario() -> ReadDiagnostics:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            "/fapi/v3/positionRisk", response([fixtures.position_row(positionSide="NET")])
        )
        await adapter.positions()
        assert adapter.diagnostics().unknown_values
        rig.transport.on("/fapi/v3/positionRisk", response([fixtures.position_row()]))
        await adapter.positions()
        return adapter.diagnostics()

    assert asyncio.run(scenario()).unknown_values == ()


def test_the_diagnostics_are_a_value_not_a_handle_on_the_adapter() -> None:
    adapter = scripted_rig().adapter()
    first = adapter.diagnostics()
    with pytest.raises(AttributeError):
        first.info_lag_ms = 1  # type: ignore[misc]
    assert adapter.diagnostics() == ReadDiagnostics()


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


# --- every configured value reaches the place that uses it -------------------------------------
# The expected numbers below are typed here, not read back from the settings object: a setting
# that is replaced by a literal in the adapter (a dead configuration key) must fail one of these.


def test_the_configured_recv_window_is_the_one_that_is_signed() -> None:
    """BX-CFG-02 ``exec.recv_window_ms``: the signed query carries the configured value."""

    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig, recv_window_ms=7_777)
        rig.transport.on("/fapi/v1/accountConfig", response(fixtures.account_config_body()))
        await adapter.account_config()
        assert query_of(rig.transport.requests[-1])["recvWindow"] == "7777"

    asyncio.run(scenario())


def test_the_default_recv_window_is_five_thousand_milliseconds() -> None:
    """BX-TIME-01: Binance recommends 5000 or less; that is the default."""

    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on("/fapi/v1/accountConfig", response(fixtures.account_config_body()))
        await adapter.account_config()
        assert query_of(rig.transport.requests[-1])["recvWindow"] == "5000"

    asyncio.run(scenario())


def test_the_adapter_defaults_are_the_registry_definitions_and_not_copies() -> None:
    """F9, GL 4.1: ``exec.recv_window_ms``, ``rate.ip_weight_fraction`` and the ``time.*``
    thresholds have one definition each; the settings of the adapter read it."""
    settings = BinanceReadSettings(futures_origin=SCRIPTED_ORIGIN)
    registry = default_registry()
    assert settings.recv_window_ms == registry.resolve("exec.recv_window_ms").default.value
    assert settings.ip_weight_fraction == registry.resolve("rate.ip_weight_fraction").default.value
    policy = settings.clock_policy
    assert policy.offset_alarm_ms == registry.resolve("time.offset_alarm_ms").default.value
    assert policy.resync_interval_s == registry.resolve("time.resync_interval_s").default.value


def test_the_configured_weight_fraction_sets_the_cap_of_both_hosts() -> None:
    """BX-CFG-14 ``rate.ip_weight_fraction``: 2400 x 0.25 on futures, 1000 x 0.25 on spot."""
    adapter = scripted_rig().adapter(ip_weight_fraction=0.25, spot_weight_limit_per_minute=1_000)
    snapshots = adapter.budget_snapshots()
    assert snapshots[HostKind.FUTURES].limit_per_minute == 2_400
    assert snapshots[HostKind.FUTURES].cap_non_protect == 600
    assert snapshots[HostKind.SPOT].limit_per_minute == 1_000
    assert snapshots[HostKind.SPOT].cap_non_protect == 250


def test_the_default_weight_fraction_is_one_half_of_the_pool() -> None:
    """BX-CFG-14: the non-PROTECT lanes together may use half of the 2400 pool."""
    snapshot = scripted_rig().adapter().budget_snapshots()[HostKind.FUTURES]
    assert snapshot.cap_non_protect == 1_200


def test_the_configured_pool_limit_is_the_budget_until_exchange_info_says_otherwise() -> None:
    adapter = scripted_rig().adapter(ip_weight_limit_per_minute=1_800)
    snapshot = adapter.budget_snapshots()[HostKind.FUTURES]
    assert (snapshot.limit_per_minute, snapshot.cap_non_protect) == (1_800, 900)


def test_each_configured_deadline_reaches_the_transport_in_its_own_field() -> None:
    """Four different numbers, so that a swapped or substituted field cannot go unseen."""

    async def scenario() -> None:
        rig = scripted_rig()
        adapter = rig.adapter(connect_ms=1_111, write_ms=2_222, read_ms=3_333, total_ms=4_444)
        rig.transport.on("/fapi/v1/accountConfig", response(fixtures.account_config_body()))
        await adapter.server_time_ms()  # a public read
        await adapter.server_time_offset()  # the clock round
        await adapter.account_config()  # and a signed one
        assert len(rig.transport.deadlines_seen) >= 3
        for seen in rig.transport.deadlines_seen:
            assert (seen.connect_ms, seen.write_ms, seen.read_ms, seen.total_ms) == (
                1_111,
                2_222,
                3_333,
                4_444,
            )

    asyncio.run(scenario())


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


def test_a_request_the_transport_refuses_locally_is_rejected_and_its_weight_is_given_back() -> None:
    """The seam refused before any I/O (``RequestRefusedError``): nothing was sent, so the
    reservation in the budget must not stay charged, and the refusal text is not passed on."""

    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)

        def refuse(_request: HttpRequest) -> HttpResponse:
            raise RequestRefusedError("origin https://elsewhere.invalid is not allowed")

        rig.transport.on("/fapi/v1/accountConfig", refuse)
        before = adapter.budget_snapshots()[HostKind.FUTURES].own_in_window
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.account_config()
        assert raised.value.operation == "account_config"
        assert raised.value.outcome.outcome_class is OutcomeClass.REJECTED
        assert raised.value.outcome.rule == "local:request_refused"
        assert "elsewhere" not in str(raised.value)
        assert rig.transport.paths() == ["/fapi/v1/accountConfig"]  # it did reach the seam once
        assert adapter.budget_snapshots()[HostKind.FUTURES].own_in_window == before  # refunded
        # and the adapter is still usable afterwards
        rig.transport.on("/fapi/v1/accountConfig", response(fixtures.account_config_body()))
        assert (await adapter.account_config()).fee_tier == 0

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
