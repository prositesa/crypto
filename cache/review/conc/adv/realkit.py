"""A supervisor over the REAL websockets transport and two ScriptedWsServers (loopback).

Time: ManualClock + VirtualWaiter (virtual), socket I/O in real time. `RealDriver.settle` sleeps a
little in real time so that the sockets and tasks can run. Replies and canary frames are produced by
`Responder` tasks of the test (the ScriptedWsServer never answers control messages itself).
"""

import asyncio
import json
from dataclasses import dataclass, field

import common  # noqa: F401
import trader.marketdata.link as link_module
from tests.contract.stream.loopback_kit import settings_for
from tests.contract.stream.scripted_server import ScriptedPeer, ScriptedWsServer
from tests.unit.domain.market_support import FETCHED_UTC_NS, captured_listing
from tests.unit.marketdata.hubkit import (
    Driver,
    FixedJitter,
    RecordingHook,
    RecordingListener,
    RecordingSink,
    VirtualWaiter,
    book_ticker_text,
    depth_text,
    mark_array_text,
    mark_single_text,
)
from tests.unit.marketdata.support import NOW, estimate, make_policy, make_settings
from trader.adapters.base.transport.ws_transport import WebSocketStreamTransport
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.marketdata.loopmon import LagMonitor
from trader.marketdata.state import MarketStateStore, MarketViewImpl
from trader.marketdata.subscriptions import SubscriptionManager
from trader.marketdata.supervisor import ConnectionSupervisor, SupervisorConfig, SupervisorParts
from trader.marketdata.universe import UniverseTracker
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.market_models import StreamHost
from trader_domain.stream_seam import StreamRoute


class RealDriver(Driver):
    """A driver whose settle gives real time to the sockets."""

    def __init__(self, clock, waiter, real_s: float = 0.012, rounds: int = 3) -> None:
        super().__init__(clock, waiter)
        self.real_s = real_s
        self.rounds = rounds

    async def settle(self) -> None:
        for _ in range(self.rounds):
            await asyncio.sleep(self.real_s)


@dataclass
class Responder:
    """Answers the control messages of every peer of a server and can push canary frames."""

    server: ScriptedWsServer
    host: StreamHost
    clock: ManualClock
    answer: bool = True
    errors_for: set = field(default_factory=set)
    seen: dict = field(default_factory=dict)
    subs: dict = field(default_factory=dict)
    task: asyncio.Task | None = None
    beat_n: int = 0

    def start(self) -> None:
        self.task = asyncio.create_task(self._run(), name=f"responder {self.host.value}")

    async def stop(self) -> None:
        if self.task is not None:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass

    async def _run(self) -> None:
        while True:
            for peer in list(self.server.peers):
                await self._serve(peer)
            await asyncio.sleep(0.004)

    async def _serve(self, peer: ScriptedPeer) -> None:
        done = self.seen.get(id(peer), 0)
        subs = self.subs.setdefault(id(peer), [])
        while done < len(peer.received):
            message = peer.received[done]
            done += 1
            self.seen[id(peer)] = done
            if not self.answer or not isinstance(message, str):
                continue
            doc = json.loads(message)
            method, rid = doc["method"], doc["id"]
            if method == "SUBSCRIBE":
                subs.extend(n for n in doc["params"] if n not in subs)
                reply = {"result": None, "id": rid}
            elif method == "UNSUBSCRIBE":
                subs[:] = [n for n in subs if n not in doc["params"]]
                reply = {"result": None, "id": rid}
            else:
                reply = {"result": list(subs), "id": rid}
            try:
                await peer.send_text(json.dumps(reply, separators=(",", ":")))
            except Exception:  # noqa: BLE001 - peer gone
                return

    def canary(self, peer: ScriptedPeer) -> str:
        self.beat_n += 1
        ms = self.clock.now_utc_ns() // NS_PER_MS
        n = 10_000 + self.beat_n
        route = "market" if "/market/" in peer.request.path else "public"
        if self.host is StreamHost.FSTREAM:
            if route == "public":
                return book_ticker_text("BTCUSDT", n, ms, stream="!bookTicker")
            return mark_array_text(ms, [("BTCUSDT", 1)], stream="!markPrice@arr@1s")
        if route == "public":
            return depth_text(
                "BTCUSD_PERP", ms, first_id=n, last_id=n, prev_id=n - 1,
                stream="btcusd_perp@depth@100ms",
            )
        return mark_single_text("BTCUSD_PERP", ms, stream="btcusd_perp@markPrice@1s", venue_tag=2)

    async def beat(self) -> None:
        for peer in list(self.server.peers):
            if peer.finished.is_set():
                continue
            try:
                await peer.send_text(self.canary(peer))
            except Exception:  # noqa: BLE001
                pass


@dataclass
class RealWorld:
    clock: ManualClock
    waiter: VirtualWaiter
    driver: RealDriver
    transport: WebSocketStreamTransport
    servers: dict
    responders: dict
    store: MarketStateStore
    tracker: UniverseTracker
    manager: SubscriptionManager
    supervisor: ConnectionSupervisor
    listener: RecordingListener
    sink: RecordingSink
    hook: RecordingHook
    events: list
    settings: object
    policy: object

    def carry(self, watched):
        self.tracker.unwatch(self.tracker.watched)
        self.tracker.watch(watched)
        plan_set = self.manager.build(self.tracker, tuple(self.tracker.watched), self.tracker.reference_symbols())
        self.supervisor.set_plans(plan_set)
        return plan_set

    async def beat(self) -> None:
        for r in self.responders.values():
            await r.beat()

    async def hold(self, seconds: float, step_s: float = 1.0) -> None:
        remaining = round(seconds * NS_PER_S)
        step = round(step_s * NS_PER_S)
        while remaining > 0:
            await self.beat()
            await self.driver.advance(min(step, remaining))
            remaining -= step

    def peers_open(self) -> int:
        return sum(1 for s in self.servers.values() for p in s.peers if not p.finished.is_set())

    async def close(self) -> None:
        await self.supervisor.stop()
        await self.transport.aclose()
        for r in self.responders.values():
            await r.stop()
        for s in self.servers.values():
            await s.stop()


async def make_real_world(*, fast_rotation: bool = False, compression: bool = False,
                          settings_overrides: dict | None = None, **transport_options) -> RealWorld:
    fsrv, dsrv = ScriptedWsServer(compression=compression), ScriptedWsServer(compression=compression)
    await fsrv.start()
    await dsrv.start()
    clock = ManualClock(FETCHED_UTC_NS, NOW)
    waiter = VirtualWaiter(clock)
    transport = WebSocketStreamTransport(
        settings_for(fsrv.origin, dsrv.origin, **transport_options), clock
    )
    overrides = dict(settings_overrides or {})
    saved = link_module.HOUR_NS
    if fast_rotation:
        link_module.HOUR_NS = 10 * NS_PER_S
    try:
        settings = make_settings(**overrides)
        policy = make_policy()
        lag = LagMonitor(policy)
        lag.set_estimate(estimate())
        store = MarketStateStore(clock, policy, lag)
        tracker = UniverseTracker(settings, max_watched=25)
        for label in ("fapi", "dapi"):
            listing = captured_listing(label)
            store.set_listing(listing)
            tracker.update(listing, clock.monotonic_ns())
        events: list = []
        sink, listener = RecordingSink(), RecordingListener()
        hook = RecordingHook(events, ready=True)
        catalog = BinanceStreamCatalog()
        origins = {StreamHost.FSTREAM: fsrv.origin, StreamHost.DSTREAM: dsrv.origin}
        parts = SupervisorParts(
            transport=transport, catalog=catalog, decoder=BinanceStreamDecoder(), store=store,
            clock=clock, waiter=waiter, jitter=FixedJitter(1.0), rate_sink=sink,
            listener=listener, generations=hook,
        )
        supervisor = ConnectionSupervisor(parts, SupervisorConfig(settings=settings, policy=policy, origins=origins))
    finally:
        link_module.HOUR_NS = saved
    responders = {
        StreamHost.FSTREAM: Responder(fsrv, StreamHost.FSTREAM, clock),
        StreamHost.DSTREAM: Responder(dsrv, StreamHost.DSTREAM, clock),
    }
    for r in responders.values():
        r.start()
    return RealWorld(
        clock=clock, waiter=waiter, driver=RealDriver(clock, waiter), transport=transport,
        servers={StreamHost.FSTREAM: fsrv, StreamHost.DSTREAM: dsrv}, responders=responders,
        store=store, tracker=tracker, manager=SubscriptionManager(catalog, settings),
        supervisor=supervisor, listener=listener, sink=sink, hook=hook, events=events,
        settings=settings, policy=policy,
    )
