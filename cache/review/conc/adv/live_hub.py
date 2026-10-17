"""LIVE run of the real hub (public data only) for at most ~80 s on BTCUSDT, XAUUSDT, BTCUSD_PERP.

Everything but three composition pieces is repository code: the stream transport (websockets), the
Binance catalog and decoder, the REST market client over the Phase 2 read pipeline and the shared
weight budget, the clock estimator and the whole MarketHub. The three pieces the repository does
not have yet (the future application supervisor / ctl composition root) are written here: the real
Waiter, the jitter source and the rate-limit sink (tied to the real WeightBudget).

Safety: public GET and read-only WebSocket only (SUBSCRIBE/UNSUBSCRIBE/LIST are all the hub can
send), nothing signed, no key, no private path. A REST wrapper counts requests and weight and stops
the run on any 418/429, on more than 45 requests in 60 s, or on more than 450 weight in 60 s.
"""

import asyncio
import json
import random
import sys
import time
from collections import Counter, deque

import common  # noqa: F401
from common import ROOT

from tests.unit.marketdata.support import REGISTRY_VALUES
from trader.adapters.base.transport import PatternScrubber, StreamSettings, TransportKind, create_transport
from trader.adapters.base.transport.factory import create_stream_transport
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.market_client import BinanceMarketClient, exchange_now_from_estimator
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.marketdata.events import MarketEventKind
from trader.marketdata.feeds import FeedPolicy
from trader.marketdata.session import HubConfig, HubParts, MarketHub
from trader.marketdata.settings import MarketSettings
from trader_domain.clock import NS_PER_MS, NS_PER_S, ClockOffsetEstimator, ClockOffsetPolicy, SystemClock
from trader_domain.market_models import StreamHost
from trader_domain.market_ports import MarketRestError
from trader_domain.market_quality import QualityPolicy, status_of

RUN_S = float(sys.argv[1]) if len(sys.argv) > 1 else 78.0
SYMBOLS = ("BTCUSDT", "XAUUSDT", "BTCUSD_PERP")
MAX_REQUESTS_PER_MIN = 45
MAX_WEIGHT_PER_MIN = 450


class RealWaiter:
    def __init__(self, clock) -> None:
        self._clock = clock

    async def wait_until(self, deadline_mono_ns: int) -> None:
        delay = (deadline_mono_ns - self._clock.monotonic_ns()) / NS_PER_S
        await asyncio.sleep(max(0.0, delay))


class BudgetSink:
    def __init__(self, budgets) -> None:
        self._budgets = budgets
        self.events: list[tuple] = []

    def record_throttle(self, host_kind, http_status, retry_after_s):
        self.events.append(("throttle", host_kind.value, http_status, retry_after_s))
        budget = self._budgets[HostKind.FUTURES]
        applied = budget.record_throttle(http_status, retry_after_s)
        return int(applied)

    def ban(self, retry_after_s):
        self.events.append(("ban", retry_after_s))


class CountingRest:
    """Wraps the market client: counts requests / weight, stops the run on 418/429."""

    def __init__(self, inner, clock, stop_event, weights) -> None:
        self._inner = inner
        self._clock = clock
        self._stop = stop_event
        self.calls: list[tuple[float, str, object]] = []
        self.faults: Counter = Counter()
        self.stop_reason: str | None = None
        self._weights = weights

    def _gate(self, name: str, arg: object) -> None:
        now = time.monotonic()
        self.calls.append((now, name, arg))
        recent = [c for c in self.calls if now - c[0] < 60]
        weight = sum(self._weights(c[1], c[2]) for c in recent)
        if len(recent) > MAX_REQUESTS_PER_MIN or weight > MAX_WEIGHT_PER_MIN:
            self.stop_reason = f"self-imposed limit hit: {len(recent)} requests / {weight} weight in 60 s"
            self._stop.set()
            raise RuntimeError(self.stop_reason)

    async def _call(self, name, arg, coro_fn, *args):
        self._gate(name, arg)
        try:
            return await coro_fn(*args)
        except MarketRestError as error:
            self.faults[error.fault.value] += 1
            if error.fault.value in ("THROTTLED", "BANNED"):
                self.stop_reason = f"REST {error.fault.value} on {name}: stop"
                self._stop.set()
            raise

    async def fetch_listing(self, venue):
        return await self._call("listing", venue, self._inner.fetch_listing, venue)

    async def fetch_depth(self, venue, symbol, limit):
        return await self._call("depth", (venue, symbol, limit), self._inner.fetch_depth, venue, symbol, limit)

    async def fetch_klines(self, venue, symbol, timeframe, limit, end_ms):
        return await self._call("klines", (venue, symbol, limit), self._inner.fetch_klines, venue, symbol, timeframe, limit, end_ms)

    async def fetch_book_tickers(self, venue):
        return await self._call("book_tickers", venue, self._inner.fetch_book_tickers, venue)

    async def fetch_mark_prices(self, venue):
        return await self._call("mark_prices", venue, self._inner.fetch_mark_prices, venue)

    async def fetch_trading_schedule(self):
        return await self._call("schedule", None, self._inner.fetch_trading_schedule)

    async def fetch_server_time(self):
        return await self._call("time", None, self._inner.fetch_server_time)


def weight_of(name: str, arg: object) -> int:
    if name == "depth":
        limit = arg[2]  # type: ignore[index]
        return {5: 2, 10: 2, 20: 2, 50: 2, 100: 5, 500: 10, 1000: 20}.get(limit, 20)
    return {"listing": 1, "book_tickers": 5, "mark_prices": 10, "schedule": 5, "time": 1, "klines": 5}.get(name, 5)


def row(label: str, value) -> None:
    print(f"  {label:<34} {value}")


def report(hub, rest, market, budgets, samples, elapsed_run):
    def guarded(title, fn):
        try:
            fn()
        except Exception as error:  # noqa: BLE001
            print(f'  [report section {title} failed: {type(error).__name__}: {error}]')
    h = hub.health()
    d = hub.diagnostics()
    rd = hub.readiness()
    def sec0():
        print("\n== readiness:", rd)
        print("\n== connections")
        for c in d.links:
            rate = c.frames / elapsed_run
            row(c.connection_id, f"{c.phase.value} gen={c.generation} streams={c.streams} frames={c.frames} "
                f"({rate:.1f}/s) bytes={c.bytes_received} ({c.bytes_received/elapsed_run/1024:.1f} KiB/s) "
                f"gaps={c.sequence_gaps} reconnects_1h={c.reconnects_1h} compression={c.compression} "
                f"last_failure={None if c.last_failure is None else (c.last_failure.kind.value, c.last_failure.detail)} "
                f"unknown={c.counters.unknown} malformed={c.counters.malformed}")
        print("\n== store counters")
        row("counters", h.counters)
        print("\n== lag / loop lag / rest pool")
        row("event-time lag (corrected)", h.lag)
        row("loop lag", h.loop_lag)
        row("clock estimate", d.clock_estimate)
        print("\n== books")
        for b in d.books:
            row(f"{b.symbol} g{b.generation}", f"{b.state.value} last_id={b.last_update_id} buffered={b.buffered_events} "
                f"verified_age_ms={b.verified_age_ms} top_matched={b.top_matched} top_mismatched={b.top_mismatched} "
                f"resyncs_in_window={b.resyncs_in_window} anomaly={b.last_anomaly}")
        row("sync counters", d.sync)
        row("scheduler", d.scheduler)
        print("\n== reconcile / clock / universe / schedule / fallback")
        row("reconcile", d.reconcile)
        row("clock sync", d.clock)
        row("universe", d.universe)
        row("schedule", d.schedule)
        row("fallback", d.fallback)
        print("\n== REST")
        by = Counter(c[1] for c in rest.calls)
        row("requests", dict(by))
        row("approx weight", sum(weight_of(c[1], c[2]) for c in rest.calls))
        row("faults", dict(rest.faults))
        row("market client diagnostics", market.diagnostics())
        row("budget snapshot", budgets[HostKind.FUTURES].snapshot())
        print("\n== verdicts now")
        for symbol in SYMBOLS:
            v = hub.view.verdict(symbol)
            row(symbol, f"{v.state.value} status={status_of(v.state).value} gate={v.gate_open} reasons={[str(r) for r in v.reasons]}")
            for item in v.inputs:
                if item.status.value != "PASS":
                    row("   input " + item.kind.value, f"{item.state.value} {[str(r) for r in item.reasons]} {item.evidence}")
        g = hub.view.global_verdict()
        row("GLOBAL", f"{g.state.value} floor={g.symbol_floor.value} reasons={[str(r) for r in g.reasons]} ntc={[c.value for c in g.ntc_codes]}")
        for item in g.inputs:
            row("   global input " + item.kind.value, f"{item.state.value} {[str(r) for r in item.reasons]} {item.evidence}")
        for conn in g.connections:
            row("   link verdict", conn)
        print("\n== flags / crashes:", sorted(f.value for f in hub.flags()), d.crash_count, d.crash_samples)
        for symbol in SYMBOLS:
            snap = hub.view.symbol(symbol)
            if snap is not None and snap.top is not None:
                row(f"{symbol} top", f"bid={snap.top.bid} ask={snap.top.ask} id={snap.top.update_id}")
            view = hub.view.book(symbol, 5)
            if view is not None:
                row(f"{symbol} book", f"levels {len(view.bids)}x{len(view.asks)} best {view.bids[:1]} {view.asks[:1]}")
        print("\n== timeline (every 5 s)")
        for s in samples:
            print("  ", s)
    guarded('sec0', sec0)


async def main() -> int:
    clock = SystemClock()
    waiter = RealWaiter(clock)
    stop = asyncio.Event()

    read_settings = BinanceReadSettings(
        futures_origin="https://fapi.binance.com", coin_m_origin="https://dapi.binance.com"
    )
    budgets = default_budgets(read_settings, clock)
    http = create_transport(
        TransportKind.HTTPX2, read_settings.transport_settings(), clock, PatternScrubber(secrets=())
    )
    read_client = ReadClient(
        settings=read_settings, transport=http, budgets=budgets, signer=None,
        on_clock_refused=lambda: None,
    )
    estimator = ClockOffsetEstimator(clock, ClockOffsetPolicy())
    market = BinanceMarketClient(
        read_client, budgets=budgets, clock=clock, exchange_now=exchange_now_from_estimator(clock, estimator)
    )
    rest = CountingRest(market, clock, stop, weight_of)

    streams = create_stream_transport(
        StreamSettings(allowed_origins=frozenset({"wss://fstream.binance.com", "wss://dstream.binance.com"})),
        clock,
    )
    settings = MarketSettings.model_validate(
        {**MarketSettings.from_values(REGISTRY_VALUES).model_dump(), "book_watch_symbols": SYMBOLS}
    )
    policy = QualityPolicy.from_values(REGISTRY_VALUES)
    sink = BudgetSink(budgets)
    parts = HubParts(
        transport=streams, catalog=BinanceStreamCatalog(), decoder=BinanceStreamDecoder(),
        rest=rest, estimator=estimator, clock=clock, waiter=waiter,
        jitter=random.SystemRandom().random, rate_sink=sink,
        rest_pool=lambda: None,
    )
    hub = MarketHub(
        parts,
        HubConfig(
            settings=settings, policy=policy,
            origins={StreamHost.FSTREAM: "wss://fstream.binance.com", StreamHost.DSTREAM: "wss://dstream.binance.com"},
        ),
    )
    if RUN_S <= 0:
        print("dry: hub built; nothing started", hub.running, "watch", settings.book_watch_symbols)
        await streams.aclose()
        return 0
    sub = hub.subscribe_events(
        {MarketEventKind.VERDICT, MarketEventKind.GLOBAL, MarketEventKind.UNIVERSE},
        None, 5000, FeedPolicy.DROP_OLDEST_COUNTED,
    )
    events_log: list[str] = []
    t0 = time.monotonic()

    async def drain_events() -> None:
        while True:
            ev = await sub.get()
            at = time.monotonic() - t0
            if ev.kind is MarketEventKind.VERDICT and ev.symbol in SYMBOLS:
                v = ev.verdict
                events_log.append(f"{at:6.1f}s VERDICT {ev.symbol:<12} {v.state.value:<12} gate={v.gate_open} "
                                  f"reasons={[str(r) for r in v.reasons][:3]} ntc={[c.value for c in v.ntc_codes]}")
            elif ev.kind is MarketEventKind.GLOBAL:
                g = ev.global_verdict
                events_log.append(f"{at:6.1f}s GLOBAL  state={g.state.value} floor={g.symbol_floor.value} "
                                  f"reasons={[str(r) for r in g.reasons][:3]} ntc={[c.value for c in g.ntc_codes]}")

    drainer = asyncio.create_task(drain_events())
    loop = asyncio.get_running_loop()
    samples: list[dict] = []
    print(f"LIVE run start; hub owns {len(asyncio.all_tasks())} tasks before start; budget {RUN_S}s")
    started = time.monotonic()
    await hub.start()
    next_sample = 0.0
    try:
        while time.monotonic() - started < RUN_S and not stop.is_set():
            await asyncio.sleep(0.25)
            el = time.monotonic() - started
            if el >= next_sample:
                next_sample += 5.0
                h = hub.health()
                d = hub.diagnostics()
                samples.append({
                    "t": round(el, 1),
                    "tasks": len(asyncio.all_tasks()),
                    "frames": {c.connection_id: c.frames for c in h.connections},
                    "state": {c.connection_id: c.state.value for c in h.connections},
                    "ready": hub.readiness().missing,
                    "loop_lag": None if h.loop_lag is None else (h.loop_lag.p95_ms if hasattr(h.loop_lag, "p95_ms") else str(h.loop_lag)),
                })
        elapsed_run = time.monotonic() - started
        print(f"running time {elapsed_run:.1f}s; stop reason: {rest.stop_reason}")
        report(hub, rest, market, budgets, samples, elapsed_run)
    finally:
        await hub.stop()
        drainer.cancel()
        try:
            await drainer
        except asyncio.CancelledError:
            pass
        await streams.aclose()
        total = time.monotonic() - started
    print("\n== verdict / global changes during the run")
    for line in events_log:
        print("  ", line)
    left = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
    print(f"\nstopped after {total:.1f}s total; live_tasks={hub.live_tasks} leaked={hub.leaked_tasks} "
          f"other asyncio tasks={[t.get_name() for t in left]}")
    print("sink events:", sink.events)
    return 0


if __name__ == "__main__":
    import gc
    try:
        code = asyncio.run(main())
    finally:
        gc.collect()
    sys.exit(code)
