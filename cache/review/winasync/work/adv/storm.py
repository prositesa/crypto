import asyncio
import gc
import random
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

from adv.common import *  # noqa: F403

TLS = make_tls(Path(tempfile.mkdtemp(prefix="advtls-")))


async def storm(kind: str, n: int, compression: bool):
    rng = random.Random(1)
    if kind == "wss":
        server = ScriptedWsServer(tls=TLS, compression=compression)
        opts = {"trust_anchor_file": TLS.ca_file}
    else:
        server = ScriptedWsServer(compression=compression)
        opts = {}
    await server.start()
    clock = ManualClock(1_791_619_681_137_000_000, start_monotonic_ns=5_000_000_000)
    transport = WebSocketStreamTransport(settings_for(server.origin, compression=compression, max_sessions=4, **opts), clock)
    marks = {}
    ends = {"close": 0, "abort": 0, "peer_close": 0, "peer_fin": 0, "cancel_recv": 0, "drop": 0}
    gc.collect()
    tracemalloc.start()
    t0 = time.perf_counter()
    try:
        for i in range(n):
            if i == n // 3:
                gc.collect()
                marks["h1"] = handle_count()
                marks["m1"] = tracemalloc.get_traced_memory()[0]
                marks["tasks1"] = len(asyncio.all_tasks())
            session = await transport.connect(StreamTarget(server.origin, StreamRoute.PUBLIC if i % 2 else StreamRoute.MARKET), LOOPBACK_DEADLINES)
            peer = server.latest
            await session.send_control(subscribe(f"s{i}usdt@bookTicker", 1))
            for j in range(3):
                await peer.send_text(f"frame{j}")
            for j in range(3):
                await session.receive()
            how = rng.choice(list(ends))
            ends[how] += 1
            if how == "close":
                await session.close()
            elif how == "abort":
                session.abort()
            elif how == "peer_close":
                await peer.close(1001)
                try:
                    await session.receive()
                except StreamFault:
                    pass
            elif how == "peer_fin":
                peer.fin()
                try:
                    await session.receive()
                except StreamFault:
                    pass
            elif how == "cancel_recv":
                t = asyncio.create_task(session.receive())
                await asyncio.sleep(0)
                t.cancel()
                try:
                    await t
                except asyncio.CancelledError:
                    pass
                session.abort()
            else:  # drop: nobody closes it, the transport must still bound the count
                if len(transport._sessions) >= 3:
                    session.abort()
            if i % 50 == 0:
                gc.collect()
        gc.collect()
        marks["h2"] = handle_count()
        marks["m2"] = tracemalloc.get_traced_memory()[0]
        marks["tasks2"] = len(asyncio.all_tasks())
        from collections import Counter
        c = Counter()
        for o in gc.get_objects():
            try:
                n = type(o).__name__
            except Exception:
                continue
            if n in ("ClientConnection", "ServerConnection", "WebSocketStreamSession", "ScriptedPeer", "_ProactorSocketTransport", "Assembler", "ClientProtocol"):
                c[n] += 1
        marks["objects"] = dict(c)
        marks["sessions_list"] = len(transport._sessions)
        marks["live"] = transport.live_session_count
        marks["elapsed_s"] = round(time.perf_counter() - t0, 1)
    finally:
        await transport.aclose()
        await server.stop()
        tracemalloc.stop()
    marks["ends"] = ends
    return marks


def main() -> None:
    run_isolated(lambda: storm("plain", 10, False), name="warm")
    for kind, n, comp in (("plain", 300, False), ("plain", 300, True), ("wss", 60, True)):
        out = run_isolated(lambda: storm(kind, n, comp), name=kind)
        res = out.get("result", {})
        print(kind, n, "compression", comp, {k: v for k, v in res.items() if k != "ends"}, res.get("ends"))
        print("   objects alive:", res.get("objects"))
        print("   handles growth between 1/3 and end:", res.get("h2", 0) - res.get("h1", 0),
              " traced-mem growth KiB:", round((res.get("m2", 0) - res.get("m1", 0)) / 1024),
              " tasks:", res.get("tasks1"), "->", res.get("tasks2"))
        extras = {x: out[x] for x in ("exc", "warnings", "unraisables", "tasks_left", "logs", "open_transports") if out.get(x)}
        print("   at end: handles_delta", out.get("handles_delta"), "socks_delta", out.get("socks_delta"), extras)


main()
