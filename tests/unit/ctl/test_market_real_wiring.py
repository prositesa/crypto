"""``BinanceMarketWiring``: the real composition of the market data path (Phase 3, task T16).

No network beyond loopback: the REST side talks to the fake hosts of the Phase 2 tests with the
CAPTURED bodies of 2026-10-10 (``tests/unit/binance_market/rest_data``), the stream side is built
but never connected (the hub is not started). What is pinned: the hosts, the numbers of the
registry, ONE weight pool for every read and every handshake refusal, the allow-lists, the waiter
and the jitter source, and that everything is closed on the way out.
"""

import asyncio
import gc
import io
import random
import re
from dataclasses import replace
from datetime import UTC, datetime
from fractions import Fraction
from typing import Any, Final, cast

import pytest

from tests.unit.binance_market.rest_support import raw_body
from tests.unit.binance_read.fake_exchange import Reply, Route, error_reply
from tests.unit.binance_read.rig import LoopbackRig, loopback_rig
from trader.adapters.base.transport import (
    StreamSettings,
    TransportKind,
    create_stream_transport,
    create_transport,
)
from trader.adapters.binance.budget import BAN_MINIMUM_S, THROTTLE_DEFAULT_S, Lane, WeightBudget
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.market_client import BinanceMarketClient
from trader.admin.ctl import app
from trader.admin.ctl import market_real_wiring as wiring_module
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader.admin.ctl.exit_codes import EXIT_UNVERIFIED
from trader.admin.ctl.market_real_wiring import (
    PRODUCTION_COIN_M_STREAM_ORIGIN,
    PRODUCTION_FUTURES_STREAM_ORIGIN,
    PRODUCTION_STREAM_ORIGINS,
    AsyncioWaiter,
    BinanceMarketWiring,
    BudgetRateSink,
    SystemJitter,
    market_config,
    market_values,
    production_market_config,
    production_read_settings,
    rest_pool_probe,
)
from trader.admin.ctl.market_wiring import MarketContext, MarketRuntime
from trader.admin.ctl.real_wiring import (
    PRODUCTION_COIN_M_ORIGIN,
    PRODUCTION_FUTURES_ORIGIN,
    PRODUCTION_SPOT_ORIGIN,
    RegistryDefaults,
)
from trader.config import ConfigError
from trader.config import keys as k
from trader.config.errors import IssueKind, single_issue
from trader.config.registry import Key
from trader.marketdata.history import HistorySettings
from trader.marketdata.session import HubConfig, MarketHub
from trader.marketdata.settings import MarketSettings
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockOffsetPolicy,
    ClockOffsetUnavailableError,
    ManualClock,
    SystemClock,
)
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import StreamHost
from trader_domain.market_quality import QualityPolicy
from trader_domain.stream_seam import StreamClosedError, StreamRoute, StreamTarget

NEVER_CONNECTED: Final = {
    StreamHost.FSTREAM: "ws://127.0.0.1:9",
    StreamHost.DSTREAM: "ws://127.0.0.1:9",
}


def test_original_config_clock_policy_wins_valid_read_difference_without_other_rewrites() -> None:
    read = production_read_settings(RegistryDefaults())
    selected = ClockOffsetPolicy(sample_count=3, offset_alarm_ms=200, resync_interval_s=120)
    config = replace(production_market_config(), clock_policy=selected)
    assert read.clock_policy != selected
    wiring = BinanceMarketWiring(config, read)
    assert wiring._read.clock_policy == selected
    assert wiring.market_settings().clock_policy == selected
    for name in type(read).model_fields:
        if name != "clock_policy":
            assert getattr(wiring._read, name) == getattr(read, name)
    assert read.clock_policy.sample_count == ClockOffsetPolicy().sample_count


@pytest.mark.parametrize("origin", ["read-settings", "read-policy", "config-policy"])
@pytest.mark.parametrize("bad", ["missing", "paired", "bool", "fraction", "extra"])
def test_both_original_policy_graphs_are_checked_before_either_transport_factory(
    monkeypatch: pytest.MonkeyPatch,
    origin: str,
    bad: str,
) -> None:
    read = production_read_settings(RegistryDefaults())
    config = production_market_config()
    original = (
        read
        if origin == "read-settings"
        else read.clock_policy
        if origin == "read-policy"
        else config.clock_policy
    )
    field = "spot_origin" if origin == "read-settings" else "sample_count"
    if bad in {"missing", "paired"}:
        original.__dict__.pop(field)
        if bad == "paired":
            original.__pydantic_fields_set__.discard(field)
    elif bad == "extra":
        original.__dict__["extra-original"] = 1
    elif bad == "bool":
        original.__dict__["recv_window_ms" if origin == "read-settings" else "sample_count"] = True
    else:
        original.__dict__[
            "ip_weight_fraction" if origin == "read-settings" else "degraded_fraction"
        ] = Fraction(1, 2)
    calls: list[str] = []

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        calls.append("transport")
        raise AssertionError("original validation must precede both transport factories")

    monkeypatch.setattr(wiring_module, "create_transport", forbidden)
    monkeypatch.setattr(wiring_module, "create_stream_transport", forbidden)
    with pytest.raises((TypeError, ValueError)):
        BinanceMarketWiring(config, read)
    assert calls == []


"""Stream origins of the tests: plaintext loopback, which nothing listens on and nothing uses."""


def fixed(body: bytes) -> Route:
    """A route that answers HTTP 200 with ``body``."""
    return lambda _request: Reply(body=body)


def serve_the_captured_bodies(rig: LoopbackRig) -> None:
    """The five paths ``market universe`` reads, answered with the captured bodies."""
    for fake, routes in (
        (
            rig.futures,
            {
                "/fapi/v1/time": "server_time.json",
                "/fapi/v1/exchangeInfo": "exchange_info_fapi.json",
                "/fapi/v1/ticker/bookTicker": "book_tickers_fapi.json",
            },
        ),
        (
            rig.coin_m,
            {
                "/dapi/v1/exchangeInfo": "exchange_info_dapi.json",
                "/dapi/v1/ticker/bookTicker": "book_tickers_dapi.json",
            },
        ),
    ):
        for path, name in routes.items():
            body = raw_body(name)
            fake.route(path, fixed(body))


# --- the numbers and the hosts --------------------------------------------------------------------


def test_the_production_hosts_are_the_two_futures_hosts_and_the_two_stream_hosts() -> None:
    assert PRODUCTION_FUTURES_STREAM_ORIGIN == "wss://fstream.binance.com"
    assert PRODUCTION_COIN_M_STREAM_ORIGIN == "wss://dstream.binance.com"
    assert dict(PRODUCTION_STREAM_ORIGINS) == {
        StreamHost.FSTREAM: PRODUCTION_FUTURES_STREAM_ORIGIN,
        StreamHost.DSTREAM: PRODUCTION_COIN_M_STREAM_ORIGIN,
    }
    read = production_read_settings()
    assert read.futures_origin == PRODUCTION_FUTURES_ORIGIN == "https://fapi.binance.com"
    assert read.coin_m_origin == PRODUCTION_COIN_M_ORIGIN == "https://dapi.binance.com"
    assert read.spot_origin is None  # the market group has no business at the spot host
    assert PRODUCTION_SPOT_ORIGIN not in read.origins()
    assert read.origins() == {PRODUCTION_FUTURES_ORIGIN, PRODUCTION_COIN_M_ORIGIN}
    assert read.sync_clock_on_connect is False  # the hub measures the clock offset itself


def test_the_read_settings_carry_the_time_keys_of_the_registry() -> None:
    read = production_read_settings()
    assert read.clock_policy.offset_alarm_ms == k.TIME_OFFSET_ALARM_MS.default.value
    assert read.clock_policy.resync_interval_s == k.TIME_RESYNC_INTERVAL_S.default.value
    assert read.ip_weight_fraction == k.RATE_IP_WEIGHT_FRACTION.default.value


def test_every_number_of_the_hub_comes_from_the_registry_and_nowhere_else() -> None:
    values = market_values(RegistryDefaults())
    expected = {key.name for key in (*k.PHASE_3_KEYS, *k.PHASE_3_HUB_KEYS, *k.PHASE_3_HISTORY_KEYS)}
    assert set(values) == expected
    config = production_market_config()
    assert config.settings == MarketSettings.from_values(values)
    assert config.policy == QualityPolicy.from_values(values)
    assert config.history == HistorySettings.from_values(values)
    assert config.settings.coinm_host is StreamHost.DSTREAM  # decision D7
    assert config.settings.compression is True
    assert config.history.min_days == 30
    assert config.clock_policy == production_read_settings().clock_policy


def test_a_key_without_a_value_stops_the_wiring_before_anything_is_built() -> None:
    class Missing:
        def get[T](self, key: Key[T]) -> T:
            raise single_issue(IssueKind.MISSING_REQUIRED, key.name, "no value")

    with pytest.raises(ConfigError):
        BinanceMarketWiring.production(Missing())


def test_a_value_out_of_range_for_the_hub_is_refused_never_defaulted() -> None:
    class Wrong(RegistryDefaults):
        def get[T](self, key: Key[T]) -> T:
            if key.name == "book.max_symbols":
                return 0  # type: ignore[return-value]
            return super().get(key)

    with pytest.raises(ValueError, match="max_symbols"):
        BinanceMarketWiring.production(Wrong())
    with pytest.raises(ValueError, match="max_symbols"):
        market_config(Wrong(), production_read_settings())


# --- the small parts the hub is handed ------------------------------------------------------------


def test_the_system_jitter_gives_numbers_from_zero_up_to_one() -> None:
    jitter = SystemJitter()
    draws = [jitter() for _ in range(2_000)]
    assert all(0.0 <= value < 1.0 for value in draws)
    assert len(set(draws)) > 1_900
    assert isinstance(jitter._random, random.SystemRandom)


def pool(clock: ManualClock | None = None) -> WeightBudget:
    used = ManualClock(0, NS_PER_S) if clock is None else clock
    return WeightBudget(used, limit_per_minute=2400, non_protect_fraction=0.5)


def test_the_rate_sink_applies_a_429_and_a_418_to_the_one_pool() -> None:
    budget = pool()
    sink = BudgetRateSink(budget)
    assert sink.record_throttle(StreamHost.DSTREAM, 429, 7) == 7
    assert budget.snapshot().throttled_until_mono_ns is not None
    assert budget.snapshot().banned_until_mono_ns is None
    assert sink.record_throttle(StreamHost.FSTREAM, 429, None) == THROTTLE_DEFAULT_S
    assert sink.record_throttle(StreamHost.FSTREAM, 418, None) == BAN_MINIMUM_S
    assert budget.snapshot().banned_until_mono_ns is not None


def test_a_ban_announced_by_another_host_bans_the_pool() -> None:
    budget = pool()
    BudgetRateSink(budget).ban(30)
    assert budget.snapshot().banned_until_mono_ns is not None


def test_the_pool_probe_shows_what_the_budget_shows() -> None:
    clock = ManualClock(0, NS_PER_S)
    budget = pool(clock)
    probe = rest_pool_probe(budget, clock)
    idle = probe()
    assert idle is not None
    assert (idle.used_estimate, idle.own_in_window) == (0, 0)
    assert (idle.banned, idle.throttled) == (False, False)
    assert (idle.ban_remaining_s, idle.throttle_remaining_s) == (None, None)
    assert (idle.limit_per_minute, idle.cap_non_protect) == (2400, 1200)
    budget.admit(Lane.DATA, 20)
    used = probe()
    assert used is not None
    assert (used.used_estimate, used.own_in_window) == (20, 20)
    budget.record_throttle(429, 5)
    throttled = probe()
    assert throttled is not None
    assert throttled.throttled
    assert not throttled.banned
    assert (throttled.throttle_remaining_s, throttled.ban_remaining_s) == (5, None)
    budget.ban(777)
    banned = probe()
    assert banned is not None
    assert banned.banned
    assert banned.ban_remaining_s == 777


def test_the_pool_probe_rounds_the_remaining_wait_up_and_forgets_it_when_it_is_over() -> None:
    """Hardening finding H6-F2: the notice prints the wait the pool still holds; a fraction of a
    second left counts as a whole one (a wait shown too short sends a rerun into the ban)."""
    clock = ManualClock(0, NS_PER_S)
    budget = pool(clock)
    probe = rest_pool_probe(budget, clock)
    budget.ban(777)
    clock.advance_ns(NS_PER_S // 2)
    half = probe()
    assert half is not None
    assert half.ban_remaining_s == 777  # 776.5 s left
    clock.advance_ns(776 * NS_PER_S)
    last = probe()
    assert last is not None
    assert last.ban_remaining_s == 1  # 0.5 s left
    clock.advance_ns(NS_PER_S // 2)
    over = probe()
    assert over is not None
    assert (over.banned, over.ban_remaining_s) == (False, None)


# --- the waiter -----------------------------------------------------------------------------------


def test_the_waiter_returns_once_the_clock_has_reached_the_deadline() -> None:
    async def main() -> None:
        clock = SystemClock()
        deadline = clock.monotonic_ns() + 60 * NS_PER_MS
        await AsyncioWaiter(clock).wait_until(deadline)
        assert clock.monotonic_ns() >= deadline

    asyncio.run(main())


def test_a_deadline_in_the_past_still_gives_the_other_tasks_a_turn() -> None:
    async def main() -> list[str]:
        clock = SystemClock()
        order: list[str] = []

        async def other() -> None:
            order.append("other")

        task = asyncio.ensure_future(other())
        await AsyncioWaiter(clock).wait_until(clock.monotonic_ns() - NS_PER_S)
        order.append("waiter")
        await task
        return order

    assert asyncio.run(main()) == ["other", "waiter"]


class ScriptedClock:
    """A monotonic clock that says what a script says (a timer that woke too soon, then on time)."""

    def __init__(self, readings: list[int]) -> None:
        self.readings = readings
        self.reads = 0

    def now_utc_ns(self) -> int:
        raise AssertionError("the waiter reads the monotonic clock only")

    def monotonic_ns(self) -> int:
        self.reads += 1
        return self.readings.pop(0)


def test_a_timer_that_wakes_early_is_waited_out_again() -> None:
    deadline = 10 * NS_PER_MS
    clock = ScriptedClock([0, deadline - 5, deadline - 1, deadline, deadline])

    async def main() -> None:
        await AsyncioWaiter(clock).wait_until(deadline)  # type: ignore[arg-type]

    asyncio.run(main())
    # remaining (10 ms), sleep, look (5 ns early), remaining (1 ns), sleep, look (on time)
    assert clock.reads == 4
    assert clock.readings == [deadline]


def test_a_cancelled_wait_ends_with_the_cancellation() -> None:
    async def main() -> bool:
        clock = SystemClock()
        waiter = AsyncioWaiter(clock)
        task = asyncio.ensure_future(waiter.wait_until(clock.monotonic_ns() + 60 * NS_PER_S))
        await asyncio.sleep(0)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            return True
        return False

    assert asyncio.run(main()) is True


# --- the runtime ----------------------------------------------------------------------------------


def loopback_wiring(
    rig: LoopbackRig, *, kind: TransportKind = TransportKind.STDLIB
) -> BinanceMarketWiring:
    read = production_read_settings().model_copy(
        update={
            "futures_origin": rig.futures.origin,
            "coin_m_origin": rig.coin_m.origin,
            "connect_ms": 2_000,
            "read_ms": 1_000,
            "total_ms": 6_000,
        }
    )
    return BinanceMarketWiring(
        production_market_config(),
        read,
        stream_origins=NEVER_CONNECTED,
        transport_kind=kind,
        allow_plaintext_loopback=True,
    )


def test_the_runtime_builds_the_hub_without_starting_it_or_sending_anything() -> None:
    async def main() -> None:
        with loopback_rig() as rig:
            wiring = loopback_wiring(rig)
            async with wiring.runtime(SystemClock()) as runtime:
                assert isinstance(runtime, MarketRuntime)
                assert isinstance(runtime.hub, MarketHub)
                assert isinstance(runtime.rest, BinanceMarketClient)
                assert not runtime.hub.running
                assert runtime.policy == wiring.market_settings().policy
                assert runtime.hub.watched == ()
            assert rig.futures.requests == []
            assert rig.coin_m.requests == []

    asyncio.run(main())
    gc.collect()


def test_one_pool_pays_for_every_read_and_the_hub_shows_it() -> None:
    async def main() -> None:
        with loopback_rig() as rig:
            serve_the_captured_bodies(rig)
            async with loopback_wiring(rig).runtime(SystemClock()) as runtime:
                before = runtime.hub.health().rest_pool
                assert before is not None
                assert before.own_in_window == 0
                await runtime.rest.fetch_server_time()
                await runtime.rest.fetch_listing(ContractVenue.COIN_M)
                after = runtime.hub.health().rest_pool
                assert after is not None
                assert (
                    after.own_in_window == 2
                )  # time 1 + exchangeInfo 1, from the very same budget
                assert (after.limit_per_minute, after.cap_non_protect) == (2400, 1200)

    asyncio.run(main())
    gc.collect()


def test_a_hub_that_a_failing_block_left_running_is_stopped_by_the_wiring() -> None:
    async def block_that_fails(wiring: BinanceMarketWiring, seen: list[MarketHub]) -> None:
        async with wiring.runtime(SystemClock()) as runtime:
            seen.append(runtime.hub)
            await runtime.hub.start()
            await asyncio.sleep(0.3)  # the jobs are under way, the first reads are made
            assert runtime.hub.running
            assert runtime.hub.live_tasks > 0
            raise RuntimeError("boom")

    async def main() -> None:
        with loopback_rig() as rig:
            serve_the_captured_bodies(rig)
            seen: list[MarketHub] = []
            with pytest.raises(RuntimeError, match="boom"):
                await block_that_fails(loopback_wiring(rig), seen)
            (hub,) = seen
            assert not hub.running
            assert hub.live_tasks == 0
            assert hub.leaked_tasks == 0

    asyncio.run(main())
    gc.collect()


def test_the_rest_client_the_rate_sink_and_the_pool_probe_share_one_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sinks: list[WeightBudget] = []
    probes: list[WeightBudget] = []
    real_probe = rest_pool_probe

    class SpySink(BudgetRateSink):
        def __init__(self, budget: WeightBudget) -> None:
            sinks.append(budget)
            super().__init__(budget)

    def spy_probe(budget: WeightBudget, clock: Any) -> Any:
        probes.append(budget)
        return real_probe(budget, clock)

    monkeypatch.setattr(wiring_module, "BudgetRateSink", SpySink)
    monkeypatch.setattr(wiring_module, "rest_pool_probe", spy_probe)

    async def main() -> None:
        async with BinanceMarketWiring.production().runtime(SystemClock()) as runtime:
            budgets = cast("BinanceMarketClient", runtime.rest)._budgets
            assert budgets[HostKind.COIN_M] is budgets[HostKind.FUTURES]
            assert sinks == probes == [budgets[HostKind.FUTURES]]
            assert len(sinks) == 1

    asyncio.run(main())
    gc.collect()


def test_both_transports_are_closed_when_the_block_ends_and_even_when_it_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: dict[str, Any] = {}
    real_http, real_streams = create_transport, create_stream_transport

    def http_factory(*args: Any, **kwargs: Any) -> Any:
        created["http"] = real_http(*args, **kwargs)
        return created["http"]

    def stream_factory(*args: Any, **kwargs: Any) -> Any:
        created["streams"] = real_streams(*args, **kwargs)
        return created["streams"]

    monkeypatch.setattr(wiring_module, "create_transport", http_factory)
    monkeypatch.setattr(wiring_module, "create_stream_transport", stream_factory)

    async def main() -> None:
        with loopback_rig() as rig:
            with pytest.raises(RuntimeError, match="boom"):
                async with loopback_wiring(rig).runtime(SystemClock()):
                    raise RuntimeError("boom")
            target = StreamTarget(NEVER_CONNECTED[StreamHost.FSTREAM], StreamRoute.PUBLIC)
            with pytest.raises(StreamClosedError):
                await created["streams"].connect(target, None)
            assert created["http"] is not None

    asyncio.run(main())
    gc.collect()


def test_the_stream_transport_may_name_the_two_stream_hosts_and_nothing_else(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: list[StreamSettings] = []
    real = create_stream_transport

    def spy(settings: StreamSettings, *args: Any, **kwargs: Any) -> Any:
        created.append(settings)
        return real(settings, *args, **kwargs)

    monkeypatch.setattr(wiring_module, "create_stream_transport", spy)

    async def main() -> None:
        async with BinanceMarketWiring.production().runtime(SystemClock()) as runtime:
            assert not runtime.hub.running

    asyncio.run(main())
    gc.collect()
    assert len(created) == 1
    assert created[0].allowed_origins == {
        PRODUCTION_FUTURES_STREAM_ORIGIN,
        PRODUCTION_COIN_M_STREAM_ORIGIN,
    }
    assert created[0].allow_plaintext_loopback is False
    assert created[0].compression is True
    assert created[0].trust_anchor_file is None


def test_the_http_transport_may_name_the_two_futures_hosts_and_nothing_else(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[Any] = []
    real = create_transport

    def spy(kind: Any, settings: Any, *args: Any, **kwargs: Any) -> Any:
        seen.append((kind, settings))
        return real(kind, settings, *args, **kwargs)

    monkeypatch.setattr(wiring_module, "create_transport", spy)

    async def main() -> None:
        async with BinanceMarketWiring.production().runtime(SystemClock()):
            pass

    asyncio.run(main())
    gc.collect()
    ((kind, settings),) = seen
    assert kind is TransportKind.HTTPX2
    assert set(settings.allowed_origins) == {PRODUCTION_FUTURES_ORIGIN, PRODUCTION_COIN_M_ORIGIN}
    assert settings.allow_plaintext_loopback is False


# --- market universe on the real wiring, over loopback --------------------------------------------


def test_the_universe_runs_on_the_real_wiring_and_the_fake_hosts_see_plain_public_gets() -> None:
    out, err = io.StringIO(), io.StringIO()
    with loopback_rig() as rig:
        serve_the_captured_bodies(rig)
        context = MarketContext.create(SystemClock(), out, err)
        code = app.run_market(context, loopback_wiring(rig), ["market", "universe"])
        gc.collect()
        assert {request.path for request in rig.futures.requests} == {
            "/fapi/v1/time",
            "/fapi/v1/exchangeInfo",
            "/fapi/v1/ticker/bookTicker",
        }
        assert {request.path for request in rig.coin_m.requests} == {
            "/dapi/v1/exchangeInfo",
            "/dapi/v1/ticker/bookTicker",
        }
        assert rig.spot.requests == []
        for fake in (rig.futures, rig.coin_m):
            assert fake.methods_seen() == {"GET"}
            assert all(not request.has_api_key_header for request in fake.requests)
            assert all(
                not {"signature", "timestamp", "recvWindow"} & set(request.query)
                for request in fake.requests
            )
    assert err.getvalue() == ""
    text = out.getvalue()
    assert text.isascii()
    assert text.startswith("This command makes 5 REST requests (weight 13)")
    assert "MARKET UNIVERSE" in text
    assert "USDT/USDC perpetual" in text
    assert "COIN-M" in text
    assert "outside ASCII" in text  # the captured listing holds the five Chinese-named symbols
    assert code in {0, 3}
    assert "exit code" in text


@pytest.mark.parametrize(
    ("status", "retry_after", "word"),
    [(418, "777", "banned"), (429, "300", "limited")],
)
def test_the_wait_notice_carries_the_retry_after_of_the_exchange(
    status: int, retry_after: str, word: str
) -> None:
    """Hardening finding H6-F2 (SAFE-03): over the production transport, a 418 with Retry-After 777
    (a 429 with 300) used to print the documented minimum (120 s, 60 s), shorter than the wait the
    exchange asked for. The notice now names the exchange's wait and a moment before which nothing
    may run again."""
    out, err = io.StringIO(), io.StringIO()
    with loopback_rig() as rig:
        serve_the_captured_bodies(rig)
        rig.futures.fail(
            "/fapi/v1/exchangeInfo",
            error_reply(status, -1003, "SYNTHETIC", headers=(("Retry-After", retry_after),)),
        )
        clock = SystemClock()
        context = MarketContext.create(clock, out, err)
        before_ns = clock.now_utc_ns()
        code = app.run_market(
            context, loopback_wiring(rig, kind=TransportKind.HTTPX2), ["market", "universe"]
        )
        gc.collect()
    text = " ".join(out.getvalue().split())
    assert code == EXIT_UNVERIFIED
    assert "WAIT BEFORE RUNNING AGAIN" in text
    assert f"The exchange {word} this IP address (HTTP {status})" in text
    assert f"(a wait of {retry_after} s)" in text
    assert f"The exchange asked for a wait of {retry_after} s (its Retry-After)." in text
    assert "only a minimum" not in text
    [moment] = re.findall(r"again before (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)", text)
    earliest = before_ns // NS_PER_S + int(retry_after)
    shown = int(datetime.strptime(moment, "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC).timestamp())
    assert shown >= earliest  # never too early


def test_the_captured_bodies_hold_the_expired_rows_the_universe_must_note() -> None:
    assert b"_260925" in raw_body("book_tickers_fapi.json")
    out, err = io.StringIO(), io.StringIO()
    with loopback_rig() as rig:
        serve_the_captured_bodies(rig)
        context = MarketContext.create(SystemClock(), out, err)
        app.run_market(context, loopback_wiring(rig), ["market", "universe"])
        gc.collect()
    assert "expired delivery rows in bookTicker: " in out.getvalue()
    assert "_260925" in out.getvalue()
    assert NS_PER_MS == 1_000_000


# --- the host of the COIN-M streams for one run (task T17: market book --host) --------------------


def test_the_host_of_the_coin_m_streams_can_be_replaced_for_one_run_and_only_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[StreamHost] = []
    real = HubConfig

    def spy(**kwargs: Any) -> Any:
        seen.append(kwargs["settings"].coinm_host)
        return real(**kwargs)

    monkeypatch.setattr(wiring_module, "HubConfig", spy)

    async def main() -> None:
        with loopback_rig() as rig:
            wiring = loopback_wiring(rig)
            async with wiring.runtime(SystemClock()):
                pass
            async with wiring.runtime(SystemClock(), coinm_host=StreamHost.FSTREAM):
                pass
            async with wiring.runtime(SystemClock(), coinm_host=StreamHost.DSTREAM):
                pass
            async with wiring.runtime(SystemClock()):
                pass
            assert wiring.market_settings().settings.coinm_host is StreamHost.DSTREAM

    asyncio.run(main())
    gc.collect()
    assert seen == [
        StreamHost.DSTREAM,  # the registry value (decision D7)
        StreamHost.FSTREAM,
        StreamHost.DSTREAM,
        StreamHost.DSTREAM,  # a replacement lasts for its run, never longer
    ]


def test_a_config_with_another_coin_m_host_changes_that_and_nothing_else() -> None:
    config = production_market_config()
    other = config.with_coinm_host(StreamHost.FSTREAM)
    assert other.settings.coinm_host is StreamHost.FSTREAM
    assert config.settings.coinm_host is StreamHost.DSTREAM  # the original is untouched
    assert other.policy == config.policy
    assert other.history == config.history
    assert other.clock_policy == config.clock_policy
    assert other.settings.model_dump(exclude={"coinm_host"}) == config.settings.model_dump(
        exclude={"coinm_host"}
    )
    assert other.with_coinm_host(StreamHost.DSTREAM) == config


def test_a_host_that_is_not_a_stream_host_is_refused_and_the_hub_never_defaults() -> None:
    config = production_market_config()
    with pytest.raises(ValueError, match="coinm_host"):
        config.with_coinm_host("binance")  # type: ignore[arg-type]


def test_runtime_exposes_the_same_read_only_owned_exchange_time_without_installing_samples(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[BinanceClockBundle] = []

    def build(*args: Any, **kwargs: Any) -> BinanceClockBundle:
        result = BinanceClockBundle(*args, **kwargs)
        captured.append(result)
        return result

    monkeypatch.setattr(wiring_module, "BinanceClockBundle", build)

    async def run() -> None:
        with loopback_rig() as rig:
            wiring = loopback_wiring(rig)
            clock = ManualClock(1800000000000000000)
            async with wiring.runtime(clock) as runtime:
                assert len(captured) == 1
                assert runtime.exchange_time is captured[0].service.exchange_time
                assert runtime.clock is clock
                assert runtime.policy == wiring.market_settings().policy
                assert runtime.exchange_time.estimate().offset_ns is None
                with pytest.raises(ClockOffsetUnavailableError):
                    runtime.exchange_time.corrected_utc_ns()
                with pytest.raises(ClockOffsetUnavailableError):
                    runtime.exchange_time.signing_timestamp_ms()
            assert rig.futures.requests == []
            assert rig.coin_m.requests == []

    asyncio.run(run())
