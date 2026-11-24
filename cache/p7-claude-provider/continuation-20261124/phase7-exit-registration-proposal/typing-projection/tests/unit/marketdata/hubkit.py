"""Helpers of the supervisor tests (Phase 3, task T11): virtual time, a world, frames, recorders.

``VirtualWaiter`` and ``Driver`` give the hub a time that moves only when a test says so: a task
that waits for a deadline is parked, and ``Driver.advance`` moves the ``ManualClock`` from deadline
to deadline, letting every task run in between, so a supervisor that waits 25 minutes on its backoff
is tested in milliseconds and in a fixed order. ``Rig`` is the whole hub over the fake stream
transport: the state store, the real Binance catalog and decoder, a recorder for the listener, the
rate limit sink and the generation hook, and the supervisor. Frames are built here from the shapes
of the captured frames (tests/unit/binance_market/data); their prices are SYNTHETIC, their
structure is not, and every event time is the clock of the test.
"""

import asyncio
import heapq
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from tests.contract.stream.fakes import (
    FakeEndpoint,
    FakePeer,
    FakeStreamSession,
    FakeStreamTransport,
)
from tests.unit.domain.market_support import FETCHED_UTC_NS, captured_listing
from tests.unit.marketdata.support import (
    NOW,
    RecordingMarketSourceWriter,
    estimate,
    make_policy,
    make_settings,
)
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.marketdata.link import LinkFailure
from trader.marketdata.loopmon import LagMonitor
from trader.marketdata.settings import MarketSettings
from trader.marketdata.state import MarketStateStore, MarketViewImpl
from trader.marketdata.subscriptions import (
    ConnectionKey,
    PlanSet,
    SubscriptionManager,
)
from trader.marketdata.supervisor import (
    ConnectionSupervisor,
    SupervisorConfig,
    SupervisorParts,
)
from trader.marketdata.universe import ReferenceSymbols, UniverseTracker
from trader_domain.clock import NS_PER_MS, NS_PER_S, Clock, ManualClock
from trader_domain.market_models import StreamHost
from trader_domain.market_ports import StreamDecoder
from trader_domain.market_quality import ConnectionFacts, QualityPolicy
from trader_domain.stream_seam import (
    CloseInfo,
    StreamControl,
    StreamDeadlines,
    StreamFrame,
    StreamRoute,
    StreamTarget,
)

MAX_WATCHED: Final = 25
"""The watch limit of the rig (``book.max_symbols`` of task T12 has this default)."""
SETTLE_ROUNDS: Final = 40
"""Turns of the event loop that ``Driver.settle`` gives the tasks after every change of time."""
ORIGINS: Final = {
    StreamHost.FSTREAM: "wss://fstream.test",
    StreamHost.DSTREAM: "wss://dstream.test",
}
FSTREAM_PUBLIC: Final = ConnectionKey(StreamHost.FSTREAM, StreamRoute.PUBLIC)
FSTREAM_MARKET: Final = ConnectionKey(StreamHost.FSTREAM, StreamRoute.MARKET)
DSTREAM_PUBLIC: Final = ConnectionKey(StreamHost.DSTREAM, StreamRoute.PUBLIC)
DSTREAM_MARKET: Final = ConnectionKey(StreamHost.DSTREAM, StreamRoute.MARKET)
ALL_KEYS: Final = (FSTREAM_PUBLIC, FSTREAM_MARKET, DSTREAM_PUBLIC, DSTREAM_MARKET)
S: Final = NS_PER_S
MS: Final = NS_PER_MS


# ---------------------------------------------------------------------------------------------
# Virtual time
# ---------------------------------------------------------------------------------------------


class VirtualWaiter:
    """A ``Waiter`` on virtual time: a task parks until a ``Driver`` reaches its deadline."""

    def __init__(self, clock: ManualClock) -> None:
        self._clock = clock
        self._heap: list[tuple[int, int, asyncio.Future[None]]] = []
        self._counter = 0
        self.waits = 0
        """How many waits were asked for (a wait for a deadline in the past counts too)."""
        self.deadlines: list[int] = []

    async def wait_until(self, deadline_mono_ns: int) -> None:
        self.waits += 1
        self.deadlines.append(deadline_mono_ns)
        if deadline_mono_ns <= self._clock.monotonic_ns():
            await asyncio.sleep(0)
            return
        future: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self._counter += 1
        heapq.heappush(self._heap, (deadline_mono_ns, self._counter, future))
        await future

    def next_deadline(self) -> int | None:
        """The earliest deadline somebody still waits for, or None."""
        while self._heap and self._heap[0][2].done():
            heapq.heappop(self._heap)
        return self._heap[0][0] if self._heap else None

    def release_due(self) -> None:
        """Wake every task whose deadline has been reached."""
        now = self._clock.monotonic_ns()
        while self._heap and self._heap[0][0] <= now:
            _, _, future = heapq.heappop(self._heap)
            if not future.done():
                future.set_result(None)

    @property
    def parked(self) -> int:
        """How many tasks are parked on a deadline."""
        return sum(1 for _, _, future in self._heap if not future.done())


class Driver:
    """Moves a ``ManualClock`` through the deadlines of a ``VirtualWaiter`` and runs the tasks."""

    def __init__(self, clock: ManualClock, waiter: VirtualWaiter) -> None:
        self.clock = clock
        self.waiter = waiter

    async def settle(self) -> None:
        """Give every ready task its turns (time stands still)."""
        for _ in range(SETTLE_ROUNDS):
            await asyncio.sleep(0)

    async def advance(self, delta_ns: int) -> None:
        """Move time forward by ``delta_ns``, waking each waiter at its own deadline in order."""
        target = self.clock.monotonic_ns() + delta_ns
        await self.settle()
        while True:
            upcoming = self.waiter.next_deadline()
            if upcoming is None or upcoming > target:
                break
            now = self.clock.monotonic_ns()
            if upcoming > now:
                self.clock.advance_ns(upcoming - now)
            self.waiter.release_due()
            await self.settle()
        now = self.clock.monotonic_ns()
        if target > now:
            self.clock.advance_ns(target - now)
        await self.settle()

    async def seconds(self, seconds: float) -> None:
        """``advance`` by a number of seconds."""
        await self.advance(round(seconds * S))

    async def stall(self, delta_ns: int) -> None:
        """Move both clocks by ``delta_ns`` while no task runs: a blocked loop, a sleeping PC.

        Every task that was parked wakes up late, all at once, and sees the time that passed.
        """
        await self.settle()
        self.clock.advance_ns(delta_ns)
        self.waiter.release_due()
        await self.settle()


# ---------------------------------------------------------------------------------------------
# Recorders
# ---------------------------------------------------------------------------------------------


class FixedJitter:
    """A jitter source that returns the same number every time (1.0: no reduction)."""

    def __init__(self, value: float = 1.0) -> None:
        self.value = value
        self.calls = 0

    def __call__(self) -> float:
        self.calls += 1
        return self.value


class RecordingSink:
    """A ``RateLimitSink`` that remembers what it was told and applies the wait it is given."""

    def __init__(self, default_s: int = 30) -> None:
        self.throttles: list[tuple[StreamHost, int, int | None]] = []
        self.bans: list[int | None] = []
        self._default_s = default_s

    def record_throttle(
        self, host_kind: StreamHost, http_status: int, retry_after_s: int | None
    ) -> int:
        self.throttles.append((host_kind, http_status, retry_after_s))
        return retry_after_s or self._default_s

    def ban(self, retry_after_s: int | None) -> None:
        self.bans.append(retry_after_s)


class RecordingListener:
    """A ``LinkListener`` that records its calls."""

    def __init__(self) -> None:
        self.live: list[tuple[str, int]] = []
        self.lost: list[tuple[str, int, LinkFailure]] = []
        self.stopped: list[str] = []

    def link_live(self, link: str, generation: int) -> None:
        self.live.append((link, generation))

    def link_lost(self, link: str, generation: int, failure: LinkFailure) -> None:
        self.lost.append((link, generation, failure))

    def link_stopped(self, link: str) -> None:
        self.stopped.append(link)


class RecordingHook:
    """A ``GenerationHook`` that records its calls into a shared event log."""

    def __init__(self, events: list[str], *, ready: bool = True) -> None:
        self._events = events
        self.ready = ready
        self.calls: list[tuple[str, str, int]] = []

    async def prepare(self, link: str, generation: int) -> bool:
        self.calls.append(("prepare", link, generation))
        self._events.append(f"prepare {link} g{generation}")
        return self.ready

    def commit(self, link: str, generation: int) -> None:
        self.calls.append(("commit", link, generation))
        self._events.append(f"commit {link} g{generation}")

    def discard(self, link: str, generation: int) -> None:
        self.calls.append(("discard", link, generation))
        self._events.append(f"discard {link} g{generation}")


class LoggedSession:
    """A session that forwards to a ``FakeStreamSession`` and logs close, abort and controls."""

    def __init__(
        self, inner: FakeStreamSession, label: str, events: list[str], clock: Clock
    ) -> None:
        self.inner = inner
        self.label = label
        self._events = events
        self._clock = clock
        self.control_times: list[tuple[int, StreamControl]] = []
        self.send_delay: Callable[[], Any] | None = None

    @property
    def frames_received(self) -> int:
        return self.inner.frames_received

    @property
    def bytes_received(self) -> int:
        return self.inner.bytes_received

    @property
    def negotiated_compression(self) -> bool:
        return self.inner.negotiated_compression

    async def receive(self) -> StreamFrame:
        return await self.inner.receive()

    async def send_control(self, control: StreamControl) -> None:
        if self.send_delay is not None:
            await self.send_delay()
        await self.inner.send_control(control)
        self.control_times.append((self._clock.monotonic_ns(), control))

    async def close(self) -> CloseInfo:
        self._events.append(f"close {self.label}")
        return await self.inner.close()

    def abort(self) -> None:
        self._events.append(f"abort {self.label}")
        self.inner.abort()


class LoggingTransport(FakeStreamTransport):
    """A fake transport that logs every connect and wraps each session in a ``LoggedSession``."""

    def __init__(
        self, clock: ManualClock, events: list[str], *, control_rate_per_second: int | None = None
    ) -> None:
        if control_rate_per_second is None:
            super().__init__(clock)
        else:
            super().__init__(clock, control_rate_per_second=control_rate_per_second)
        self.events = events
        self.connect_times: list[tuple[int, StreamTarget]] = []
        self.logged: list[LoggedSession] = []
        self.send_delay: Callable[[], Any] | None = None
        """A coroutine function that every new session awaits before each send (to block it)."""
        self._counts: dict[str, int] = {}

    async def connect(  # type: ignore[override]
        self, target: StreamTarget, deadlines: StreamDeadlines
    ) -> LoggedSession:
        self.connect_times.append((self.clock.monotonic_ns(), target))
        inner = await super().connect(target, deadlines)
        base = f"{target.url.split('//', 1)[1]}"
        self._counts[base] = self._counts.get(base, 0) + 1
        label = f"{base}#{self._counts[base]}"
        session = LoggedSession(inner, label, self.events, self.clock)
        session.send_delay = self.send_delay
        self.events.append(f"connect {label}")
        self.logged.append(session)
        return session

    def attempts(self, key: ConnectionKey) -> list[int]:
        """The monotonic times of the connect attempts to one connection, in order."""
        wanted = target_of(key)
        return [stamp for stamp, target in self.connect_times if target == wanted]


def target_of(key: ConnectionKey) -> StreamTarget:
    """The seam target of a connection key."""
    return StreamTarget(ORIGINS[key.host], key.route)


# ---------------------------------------------------------------------------------------------
# Frames
# ---------------------------------------------------------------------------------------------


def dumps(document: Any) -> str:
    """Compact JSON text, non-ASCII kept (the form of a wire frame)."""
    return json.dumps(document, ensure_ascii=False, separators=(",", ":"))


def book_ticker_text(
    symbol: str, update_id: int, event_ms: int, *, stream: str | None = None, venue_tag: int = 1
) -> str:
    """A ``bookTicker`` frame (the shape of the captured frames); ``!bookTicker`` by ``stream``."""
    return dumps(
        {
            "stream": stream or f"{symbol.lower()}@bookTicker",
            "data": {
                "e": "bookTicker",
                "u": update_id,
                "s": symbol,
                "ps": symbol,
                "b": "82784.30",
                "B": "6.401",
                "a": "82784.40",
                "A": "5.654",
                "T": event_ms,
                "E": event_ms,
                "st": venue_tag,
            },
        }
    )


def mark_row(symbol: str, event_ms: int, venue_tag: int = 1) -> dict[str, Any]:
    """One element of a mark price frame."""
    return {
        "e": "markPriceUpdate",
        "E": event_ms,
        "s": symbol,
        "p": "82786.24767391",
        "ap": "82786.24767391",
        "P": "82779.56350145",
        "i": "82830.84630435",
        "r": "-0.00000500",
        "T": event_ms + 8 * 3600 * 1000,
        "st": venue_tag,
    }


def mark_array_text(event_ms: int, symbols: Sequence[tuple[str, int]], *, stream: str) -> str:
    """A ``!markPrice@arr`` frame holding one row per ``(symbol, venue tag)``."""
    return dumps(
        {"stream": stream, "data": [mark_row(symbol, event_ms, tag) for symbol, tag in symbols]}
    )


def mark_single_text(symbol: str, event_ms: int, *, stream: str, venue_tag: int = 1) -> str:
    """A single ``markPriceUpdate`` frame."""
    return dumps({"stream": stream, "data": mark_row(symbol, event_ms, venue_tag)})


def depth_text(
    symbol: str, event_ms: int, *, first_id: int, last_id: int, prev_id: int, stream: str
) -> str:
    """A diff depth frame (one bid, one ask)."""
    return dumps(
        {
            "stream": stream,
            "data": {
                "e": "depthUpdate",
                "E": event_ms,
                "T": event_ms,
                "s": symbol,
                "ps": symbol.split("_", maxsplit=1)[0],
                "U": first_id,
                "u": last_id,
                "pu": prev_id,
                "b": [["82784.3", "1"]],
                "a": [["82784.4", "2"]],
                "st": 2,
            },
        }
    )


def session_text(event_ms: int) -> str:
    """A ``tradingSession`` frame."""
    return dumps(
        {
            "stream": "tradingSession",
            "data": {
                "e": "EquityUpdate",
                "E": event_ms,
                "t": event_ms - 3_600_000,
                "T": event_ms + 3_600_000,
                "S": "NO_TRADING",
            },
        }
    )


def kline_text(symbol: str, event_ms: int, *, closed: bool = False) -> str:
    """A ``kline_1m`` frame."""
    open_ms = event_ms - event_ms % 60_000
    return dumps(
        {
            "stream": f"{symbol.lower()}@kline_1m",
            "data": {
                "e": "kline",
                "E": event_ms,
                "s": symbol,
                "k": {
                    "t": open_ms,
                    "T": open_ms + 59_999,
                    "s": symbol,
                    "i": "1m",
                    "f": 1,
                    "L": 2,
                    "o": "1.0",
                    "c": "1.1",
                    "h": "1.2",
                    "l": "0.9",
                    "v": "10",
                    "n": 5,
                    "x": closed,
                    "q": "11",
                    "V": "5",
                    "Q": "5.5",
                    "B": "0",
                },
            },
        }
    )


def reply_text(request_id: int | None, result: list[str] | None = None) -> str:
    """A control reply: ``{"result": null, "id": n}`` or a listing."""
    return dumps({"result": result, "id": request_id})


def error_text(code: int, message: str, request_id: int | None) -> str:
    """An error reply."""
    return dumps({"error": {"code": code, "msg": message}, "id": request_id})


# ---------------------------------------------------------------------------------------------
# The rig
# ---------------------------------------------------------------------------------------------


@dataclass
class Rig:
    """The hub over the fake transport: store, view, supervisor, recorders and a driver."""

    clock: ManualClock
    waiter: VirtualWaiter
    driver: Driver
    transport: LoggingTransport
    events: list[str]
    store: MarketStateStore
    view: MarketViewImpl
    lag: LagMonitor
    policy: QualityPolicy
    settings: MarketSettings
    tracker: UniverseTracker
    manager: SubscriptionManager
    sink: RecordingSink
    listener: RecordingListener
    hook: RecordingHook
    jitter: FixedJitter
    supervisor: ConnectionSupervisor
    parts: SupervisorParts
    config: SupervisorConfig
    catalog: BinanceStreamCatalog
    decoder: BinanceStreamDecoder
    depth_events: list[Any] = field(default_factory=list)
    beat_counter: int = 0
    canary_symbol: str = "BTCUSDT"
    """The symbol whose rows serve as the canary frames of the two fstream connections."""

    @property
    def now_ms(self) -> int:
        """The wall clock of the test in milliseconds (the event time of a fresh frame)."""
        return self.clock.now_utc_ns() // NS_PER_MS

    def endpoint(self, key: ConnectionKey) -> FakeEndpoint:
        """The scripted endpoint of a connection key."""
        return self.transport.endpoint(target_of(key))

    def peer(self, key: ConnectionKey) -> FakePeer:
        """The newest accepted connection of a key (the server side)."""
        return self.endpoint(key).latest

    def reference(self) -> ReferenceSymbols:
        """The reference symbols of the loaded listings."""
        return self.tracker.reference_symbols()

    def plans(self, watched: Sequence[str]) -> PlanSet:
        """The plans for ``watched`` (the symbols must be watchable)."""
        return self.manager.build(self.tracker, watched, self.reference())

    def carry(self, watched: Sequence[str] = ()) -> PlanSet:
        """Watch ``watched`` and give the supervisor the plans for them."""
        self.tracker.unwatch(self.tracker.watched)
        self.tracker.watch(watched)
        plan_set = self.plans(tuple(self.tracker.watched))
        self.supervisor.set_plans(plan_set)
        return plan_set

    def canary_text(self, key: ConnectionKey) -> str:
        """A fresh frame of the canary stream of a connection (event time: now)."""
        self.beat_counter += 1
        ms, n = self.now_ms, 10_000 + self.beat_counter
        if key == FSTREAM_PUBLIC:
            return book_ticker_text(self.canary_symbol, n, ms, stream="!bookTicker")
        if key == FSTREAM_MARKET:
            return mark_array_text(ms, [(self.canary_symbol, 1)], stream="!markPrice@arr@1s")
        if key == DSTREAM_PUBLIC:
            return depth_text(
                "BTCUSD_PERP",
                ms,
                first_id=n,
                last_id=n,
                prev_id=n - 1,
                stream="btcusd_perp@depth@100ms",
            )
        return mark_single_text("BTCUSD_PERP", ms, stream="btcusd_perp@markPrice@1s", venue_tag=2)

    def push_canary(self, *keys: ConnectionKey) -> None:
        """Push a fresh canary frame on the newest connection of each key (default: all)."""
        for key in keys or ALL_KEYS:
            for peer in self.endpoint(key).peers:
                if not peer.closed:
                    peer.push_text(self.canary_text(key))

    async def beat(
        self, seconds: int, *, step_s: int = 1, keys: Sequence[ConnectionKey] = ()
    ) -> None:
        """For ``seconds`` seconds push a canary frame every ``step_s`` seconds."""
        for _ in range(0, seconds, step_s):
            self.push_canary(*keys)
            await self.driver.seconds(step_s)

    async def hold(
        self, seconds: float, *, step_s: float = 5, keys: Sequence[ConnectionKey] = ()
    ) -> None:
        """Let ``seconds`` pass while canary frames keep the given links (default: all) alive.

        A frame is pushed every ``step_s`` seconds (less than the 15 s after which a silent canary
        stream is aborted); the last step is shorter so that exactly ``seconds`` pass.
        """
        remaining = round(seconds * S)
        step = round(step_s * S)
        while remaining > 0:
            self.push_canary(*keys)
            await self.driver.advance(min(step, remaining))
            remaining -= step

    def open_sessions(self) -> int:
        """How many sessions of the transport have not ended."""
        return len(self.transport.live_sessions)

    def facts(self, key: ConnectionKey) -> ConnectionFacts:
        """What the verdicts read for one link."""
        return self.supervisor.link_facts()[key.name]

    def status(self, key: ConnectionKey) -> Any:
        """The status of one link."""
        return next(item for item in self.supervisor.statuses() if item.connection_id == key.name)


def make_rig(
    *,
    settings_overrides: dict[str, Any] | None = None,
    policy_overrides: dict[str, Any] | None = None,
    jitter: float = 1.0,
    prepare_ready: bool = True,
    hook_class: type[RecordingHook] = RecordingHook,
    decoder: StreamDecoder | None = None,
    control_rate_per_second: int | None = None,
) -> Rig:
    """A hub over the fake transport with the captured listings loaded (35 USD-M, 30 COIN-M)."""
    clock = ManualClock(FETCHED_UTC_NS, NOW)
    waiter = VirtualWaiter(clock)
    settings = make_settings(**(settings_overrides or {}))
    policy = make_policy(**(policy_overrides or {}))
    lag = LagMonitor(policy)
    lag.set_estimate(estimate())
    store = MarketStateStore(clock, policy, lag, source_writer=RecordingMarketSourceWriter())
    tracker = UniverseTracker(settings, max_watched=MAX_WATCHED)
    for label in ("fapi", "dapi"):
        listing = captured_listing(label)
        store.set_listing(listing)
        tracker.update(listing, clock.monotonic_ns())
    events: list[str] = []
    transport = LoggingTransport(clock, events, control_rate_per_second=control_rate_per_second)
    for key in ALL_KEYS:
        transport.endpoint(target_of(key))
    sink, listener = RecordingSink(), RecordingListener()
    hook = hook_class(events, ready=prepare_ready)
    fixed = FixedJitter(jitter)
    catalog = BinanceStreamCatalog()
    real_decoder = BinanceStreamDecoder()
    rig_depth: list[Any] = []
    parts = SupervisorParts(
        transport=transport,
        catalog=catalog,
        decoder=decoder or real_decoder,
        store=store,
        clock=clock,
        waiter=waiter,
        jitter=fixed,
        rate_sink=sink,
        listener=listener,
        generations=hook,
        depth_sink=lambda event, receipt, source: rig_depth.append((event, receipt, source)),
    )
    config = SupervisorConfig(settings=settings, policy=policy, origins=ORIGINS)
    supervisor = ConnectionSupervisor(parts, config)
    return Rig(
        clock=clock,
        waiter=waiter,
        driver=Driver(clock, waiter),
        transport=transport,
        events=events,
        store=store,
        view=MarketViewImpl(store, clock),
        lag=lag,
        policy=policy,
        settings=settings,
        tracker=tracker,
        manager=SubscriptionManager(catalog, settings),
        sink=sink,
        listener=listener,
        hook=hook,
        jitter=fixed,
        supervisor=supervisor,
        parts=parts,
        config=config,
        catalog=catalog,
        decoder=real_decoder,
        depth_events=rig_depth,
    )
