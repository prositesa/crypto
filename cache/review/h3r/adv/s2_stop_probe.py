"""H3-S1: ten-minute loopback soak of the REAL composition root (hub, websockets, httpx2, waiter).

Streams: two ScriptedWsServer hosts (deflate on, like production) in a thread of their own, pushing
synthetic frames of the captured shapes at about production rates (!bookTicker 100/s, mark array
1/s with every listed symbol, depth 10/s, per-symbol bookTicker 20/s, kline 1/s), acknowledging
every control message like the exchange. REST: the loopback fake hosts with the captured bodies.
Faults, one every FAULT_EVERY_S, in a cycle: server abort (FIN), close 1001, close 1008, an error
reply, 20 s of silence on one connection (> stream.silence_abort_s), a burst of 1000 pings.
Samples every SAMPLE_S: working set, private bytes, handle count, gc objects, asyncio tasks, hub
tasks, transport sessions, server connections, threads, link phases and reconnect counts.
"""

import asyncio
import ctypes
import ctypes.wintypes as wt
import gc
import json
import pathlib
import sys
import threading
import time

_WORK = pathlib.Path(__file__).resolve().parents[1] / "work"
sys.path[:0] = [str(_WORK / "src"), str(_WORK)]

from tests.contract.stream.scripted_server import ScriptedPeer, ScriptedWsServer  # noqa: E402
from tests.unit.binance_market.rest_support import raw_body  # noqa: E402
from tests.unit.binance_read.rig import loopback_rig  # noqa: E402
from tests.unit.ctl.test_market_loopback_hub import serve_rest  # noqa: E402
from trader.admin.ctl.market_real_wiring import (  # noqa: E402
    BinanceMarketWiring,
    production_market_config,
    production_read_settings,
)
from trader_domain.clock import SystemClock  # noqa: E402
from trader_domain.market_models import StreamHost  # noqa: E402
from websockets.exceptions import ConnectionClosed  # noqa: E402

DURATION_S = float(sys.argv[1]) if len(sys.argv) > 1 else 600.0
SAMPLE_S = 30.0
FAULT_EVERY_S = float(sys.argv[2]) if len(sys.argv) > 2 else 45.0
TICK_S = 0.05
HOUR_MS = 3_600_000

LISTING = [
    row["symbol"]
    for row in json.loads(raw_body("exchange_info_fapi.json"))["symbols"]
    if row.get("status") == "TRADING"
]
DEPTH = json.loads(raw_body("depth_btcusdt_l100.json"))
DEPTH_CM = json.loads(raw_body("depth_btcusd_perp_l5.json"))


class _PMC(ctypes.Structure):
    _fields_ = [
        ("cb", wt.DWORD),
        ("PageFaultCount", wt.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
        ("PrivateUsage", ctypes.c_size_t),
    ]


def proc_stats() -> tuple[int, int, int]:
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    k32.GetCurrentProcess.restype = wt.HANDLE
    k32.GetProcessHandleCount.argtypes = [wt.HANDLE, ctypes.POINTER(wt.DWORD)]
    psapi.GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(_PMC), wt.DWORD]
    handle = k32.GetCurrentProcess()
    counters = _PMC()
    counters.cb = ctypes.sizeof(_PMC)
    psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb)
    count = wt.DWORD()
    k32.GetProcessHandleCount(handle, ctypes.byref(count))
    return counters.WorkingSetSize, counters.PrivateUsage, count.value


def frame(name: str, now_ms: int, counter: int, state: dict) -> list[str]:
    out: list[object] = []
    if name == "!bookTicker":
        for k in range(5):
            sym = LISTING[(counter * 5 + k) % len(LISTING)]
            out.append({"e": "bookTicker", "u": 10_000 + counter * 5 + k, "s": sym, "ps": sym,
                        "b": "100.10", "B": "6.401", "a": "100.20", "A": "5.654",
                        "T": now_ms, "E": now_ms, "st": 1})
    elif name == "!markPrice@arr@1s":
        if counter % 20 == 0:
            out.append([{"e": "markPriceUpdate", "E": now_ms, "s": sym, "p": "100.15",
                         "ap": "100.15", "P": "100.10", "i": "100.12", "r": "-0.00000500",
                         "T": now_ms + HOUR_MS, "st": 1} for sym in LISTING])
    elif name == "tradingSession":
        if counter % 20 == 0:
            out.append({"e": "EquityUpdate", "E": now_ms, "t": now_ms - HOUR_MS,
                        "T": now_ms + HOUR_MS, "S": "NO_TRADING"})
    elif name in ("btcusdt@depth@100ms", "btcusd_perp@depth@100ms"):
        if counter % 2 == 0:
            body = DEPTH if name.startswith("btcusdt") else DEPTH_CM
            last = state.get(name)
            big = body["lastUpdateId"]
            if last is None:
                first, u, pu = big - 3, big + 2, big - 4
            else:
                first, u, pu = last + 1, last + 4, last
            state[name] = u
            sym = "BTCUSDT" if name.startswith("btcusdt") else "BTCUSD_PERP"
            out.append({"e": "depthUpdate", "E": now_ms, "T": now_ms, "s": sym, "ps": sym,
                        "U": first, "u": u, "pu": pu, "b": [], "a": [],
                        "st": 1 if sym == "BTCUSDT" else 2})
    elif name in ("btcusdt@bookTicker", "btcusd_perp@bookTicker"):
        body = DEPTH if name.startswith("btcusdt") else DEPTH_CM
        sym = "BTCUSDT" if name.startswith("btcusdt") else "BTCUSD_PERP"
        u = state.get(name.replace("bookTicker", "depth@100ms"), body["lastUpdateId"])
        (b, bq), (a, aq) = body["bids"][0], body["asks"][0]
        out.append({"e": "bookTicker", "u": u, "s": sym, "ps": sym, "b": b, "B": bq, "a": a,
                    "A": aq, "T": now_ms, "E": now_ms, "st": 1 if sym == "BTCUSDT" else 2})
    elif name in ("btcusd_perp@markPrice@1s", "btcusdt@markPrice@1s"):
        if counter % 20 == 0:
            sym = "BTCUSD_PERP" if name.startswith("btcusd_") else "BTCUSDT"
            out.append({"e": "markPriceUpdate", "E": now_ms, "s": sym, "p": "82786.2",
                        "ap": "82786.2", "P": "82779.5", "i": "82830.8", "r": "0.00010000",
                        "T": now_ms + HOUR_MS, "st": 2})
    elif name.endswith("@kline_1m"):
        if counter % 20 == 0:
            sym = name.split("@")[0].upper()
            start = now_ms - now_ms % 60_000
            out.append({"e": "kline", "E": now_ms, "s": sym, "k": {
                "t": start, "T": start + 59_999, "s": sym, "i": "1m", "f": 1, "L": 2,
                "o": "100", "c": "100", "h": "100", "l": "100", "v": "1", "n": 2, "x": False,
                "q": "100", "V": "0.5", "Q": "50", "B": "0"}})
    return [json.dumps({"stream": name, "data": item}) for item in out]


class Feed:
    def __init__(self) -> None:
        self.silenced: set[ScriptedPeer] = set()


async def serve_peer(peer: ScriptedPeer, clock: SystemClock, feed: Feed) -> None:
    seen = 0
    names: list[str] = []
    counter = 0
    state: dict = {}
    try:
        while not peer.finished.is_set():
            while seen < len(peer.received):
                message = peer.received[seen]
                seen += 1
                control = json.loads(message)
                if control["method"] == "SUBSCRIBE":
                    names += control["params"]
                    reply: dict[str, object] = {"result": None, "id": control["id"]}
                elif control["method"] == "UNSUBSCRIBE":
                    names = [n for n in names if n not in control["params"]]
                    reply = {"result": None, "id": control["id"]}
                else:
                    reply = {"result": list(names), "id": control["id"]}
                await peer.send_text(json.dumps(reply))
            if peer not in feed.silenced:
                now_ms = clock.now_utc_ns() // 1_000_000
                counter += 1
                for name in list(names):
                    for text in frame(name, now_ms, counter, state):
                        await peer.send_text(text)
            await asyncio.sleep(TICK_S)
    except ConnectionClosed:
        return


FAULTS = ("abort", "close1001", "close1008", "error_reply", "silence", "pings")


class Streams:
    def __init__(self) -> None:
        self.servers: dict[StreamHost, ScriptedWsServer] = {}
        self.origins: dict[StreamHost, str] = {}
        self.error: BaseException | None = None
        self.faults_done: list[str] = []
        self._ready = threading.Event()
        self._stop: asyncio.Event | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread = threading.Thread(target=self._run, name="soak-streams")

    def __enter__(self) -> "Streams":
        self._thread.start()
        assert self._ready.wait(30)
        assert self.error is None, self.error
        return self

    def __exit__(self, *exc: object) -> None:
        if self._loop is not None and self._stop is not None:
            self._loop.call_soon_threadsafe(self._stop.set)
        self._thread.join(60)
        assert not self._thread.is_alive()

    def open_connections(self) -> int:
        return sum(server.open_connections for server in self.servers.values())

    def peers(self) -> int:
        return sum(len(server.peers) for server in self.servers.values())

    def _run(self) -> None:
        try:
            asyncio.run(self._main())
        except BaseException as error:  # noqa: BLE001
            self.error = error
            self._ready.set()

    async def _main(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._stop = asyncio.Event()
        for host in (StreamHost.FSTREAM, StreamHost.DSTREAM):
            server = ScriptedWsServer(compression=True)
            await server.start()
            self.servers[host] = server
            self.origins[host] = server.origin
        clock = SystemClock()
        feed = Feed()
        tasks: list[asyncio.Task[None]] = []

        async def watch(server: ScriptedWsServer) -> None:
            started = 0
            while True:
                while started < len(server.peers):
                    tasks.append(asyncio.ensure_future(serve_peer(server.peers[started], clock, feed)))
                    started += 1
                await asyncio.sleep(0.05)

        async def faults() -> None:
            k = 0
            while True:
                await asyncio.sleep(FAULT_EVERY_S)
                live = [p for s in self.servers.values() for p in s.peers if not p.finished.is_set()]
                if not live:
                    continue
                kind = FAULTS[k % len(FAULTS)]
                peer = live[k % len(live)]
                k += 1
                self.faults_done.append(f"{kind}:{peer.request.path}")
                try:
                    if kind == "abort":
                        peer.abort()
                    elif kind == "close1001":
                        await peer.close(1001)
                    elif kind == "close1008":
                        await peer.close(1008)
                    elif kind == "error_reply":
                        await peer.send_text(json.dumps({"error": {"code": 2, "msg": "x"}, "id": 77}))
                    elif kind == "silence":
                        feed.silenced.add(peer)
                        await asyncio.sleep(20)
                        feed.silenced.discard(peer)
                    elif kind == "pings":
                        for _ in range(1000):
                            await peer.connection.ping()
                except (ConnectionClosed, TimeoutError) as exc:
                    self.faults_done.append(f"  fault error {type(exc).__name__}")

        helpers = [asyncio.ensure_future(watch(s)) for s in self.servers.values()]
        helpers.append(asyncio.ensure_future(faults()))
        self._ready.set()
        try:
            await self._stop.wait()
        finally:
            for task in [*helpers, *tasks]:
                task.cancel()
            await asyncio.gather(*helpers, *tasks, return_exceptions=True)
            for server in self.servers.values():
                await server.stop()


def line(*parts: object) -> None:
    print(*parts, flush=True)


async def soak(streams: Streams, rig) -> None:  # type: ignore[no-untyped-def]
    read = production_read_settings().model_copy(
        update={"futures_origin": rig.futures.origin, "coin_m_origin": rig.coin_m.origin}
    )
    wiring = BinanceMarketWiring(
        production_market_config(), read, stream_origins=streams.origins,
        allow_plaintext_loopback=True,
    )
    clock = SystemClock()
    async with wiring.runtime(clock) as runtime:
        hub = runtime.hub
        transport = hub._supervisor._parts.transport
        await hub.start()
        ready = await hub.wait_until_ready(30)
        line("ready:", ready)
        started = time.perf_counter()
        next_sample = 0.0
        while True:
            elapsed = time.perf_counter() - started
            if elapsed >= next_sample:
                gc.collect()
                ws, private, handles = proc_stats()
                statuses = hub._supervisor.statuses()
                phases = " ".join(f"{s.connection_id}={s.phase.value}/r{s.reconnects_1h}/g{s.generation}"
                                  for s in statuses)
                health = hub.health()
                line(
                    f"t={elapsed:6.0f}s ws={ws/2**20:7.1f}MiB priv={private/2**20:7.1f}MiB "
                    f"handles={handles} gcobj={len(gc.get_objects())} "
                    f"aio_tasks={len(asyncio.all_tasks())} hub_tasks={hub.live_tasks} "
                    f"leaked={hub.leaked_tasks} sessions={transport.live_session_count} "
                    f"tracked={len(transport._sessions)} srv_open={streams.open_connections()} "
                    f"srv_peers={streams.peers()} threads={threading.active_count()} "
                    f"crashes={hub._supervisor.crashes.count}/{hub._session.crashes.count}"
                )
                line("   ", phases)
                line("    loop lag:", getattr(health, "loop_lag", None))
                next_sample += SAMPLE_S
            if elapsed >= DURATION_S:
                break
            await asyncio.sleep(1.0)
        t0 = time.perf_counter()
        stopper = asyncio.ensure_future(hub.stop())
        await asyncio.wait({stopper}, timeout=3.0)
        if not stopper.done():
            line("STOP NOT DONE AFTER 3 s; pending tasks:")
            for task in asyncio.all_tasks():
                if task is asyncio.current_task() or task is stopper:
                    continue
                frames = task.get_stack(limit=12)
                where = " <- ".join(f"{f.f_code.co_name}:{f.f_lineno}" for f in reversed(frames))
                line(f"   {task.get_name()} cancelling={task.cancelling()} :: {where}")
        await stopper
        line(f"stop took {time.perf_counter() - t0:.2f}s hub_tasks={hub.live_tasks} "
             f"leaked={hub.leaked_tasks} sessions={transport.live_session_count} "
             f"aio_tasks={len(asyncio.all_tasks())}")
        line("supervisor crashes:", hub._supervisor.crashes.count, hub._supervisor.crashes)
        line("session crashes:", hub._session.crashes.count, hub._session.crashes)
    await asyncio.sleep(1.0)
    line(f"after runtime exit: srv_open={streams.open_connections()} aio_tasks={len(asyncio.all_tasks())}")


def main() -> int:
    baseline_threads = threading.active_count()
    with Streams() as streams, loopback_rig() as rig:
        serve_rest(rig)
        asyncio.run(soak(streams, rig))
        gc.collect()
        line("faults:", streams.faults_done)
        line(f"server open after: {streams.open_connections()}")
    line(f"threads after: {threading.active_count()} (baseline {baseline_threads})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

