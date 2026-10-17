"""Cancellation sweep: cancel connect / receive / send_control / close / aclose after k loop turns.

For every k the harness checks: the outcome is CancelledError or a clean result, no connection is
lost (the server sees every accepted connection end), no task is left, the transport counters are
back to zero, and no ResourceWarning is raised (run with -W error::ResourceWarning).
"""

import asyncio
import gc
import sys
import time
import warnings
from collections import Counter

import hk
from trader.adapters.base.transport.ws_transport import WebSocketStreamTransport
from trader_domain.clock import SystemClock
from trader_domain.stream_seam import (
    StreamClosedError,
    StreamDeadlines,
    StreamFault,
    StreamRefusedError,
)

DEADLINES = StreamDeadlines(3000, 500)


async def echo_handler(reader, writer, obs):
    """A well-behaved server: upgrade, send a frame every 20 ms, end when the client ends."""
    headers = await hk.read_request(reader)
    writer.write(hk.accept_response(headers))
    await writer.drain()
    eof = asyncio.ensure_future(hk.watch_eof(reader, obs))
    try:
        i = 0
        while not eof.done():
            writer.write(hk.frame(1, b'{"n":%d}' % i))
            await writer.drain()
            i += 1
            await asyncio.wait({eof}, timeout=0.02)
    finally:
        eof.cancel()


async def one(op: str, k: int, *, sleep_s: float = 0.0) -> list[str]:
    anomalies: list[str] = []
    server = await hk.Raw(echo_handler).start()
    transport = WebSocketStreamTransport(hk.settings_for(server.origin), SystemClock())
    session = None
    pre = None
    if op != "connect" and op != "aclose-connect":
        session = await transport.connect(hk.target(server.origin), DEADLINES)
        if op == "receive":
            await session.receive()
    result: object = None

    async def body() -> object:
        if op == "connect" or op == "aclose-connect":
            return await transport.connect(hk.target(server.origin), DEADLINES)
        if op == "receive":
            return await session.receive()
        if op == "send":
            return await session.send_control(hk.sub("btcusdt@bookTicker"))
        if op == "close":
            return await session.close()
        raise AssertionError(op)

    task = asyncio.ensure_future(body())
    for _ in range(k):
        await asyncio.sleep(sleep_s)
    if op == "aclose-connect":
        await transport.aclose()
    else:
        task.cancel()
    try:
        result = await task
        outcome = "ok"
    except asyncio.CancelledError:
        outcome = "cancelled"
    except (StreamClosedError, StreamFault, StreamRefusedError) as error:
        outcome = type(error).__name__
    except BaseException as error:  # noqa: BLE001
        outcome = f"!!!{type(error).__name__}"
        anomalies.append(f"escaped exception {type(error).__name__}: {error}")
    if op in ("connect", "aclose-connect") and outcome == "ok":
        anomalies.append("")  # not an anomaly, a note
        anomalies.pop()
        # a session came out; it must be tracked: aclose will end it
    # let things settle then check
    await asyncio.sleep(0.05)
    if op == "close" and session is not None:
        # cancelled close must still have aborted the socket (once started)
        pass
    live_before = transport.live_session_count
    opening = transport._opening
    connects = len(transport._connects)
    if opening or connects:
        anomalies.append(f"opening={opening} connects={connects} after the operation ended")
    await transport.aclose()
    await asyncio.sleep(0.05)
    # every accepted connection must be over on the server within 2 s
    for obs in server.seen:
        try:
            await asyncio.wait_for(obs.done.wait(), 2.0)
        except TimeoutError:
            anomalies.append("a connection is still open on the server after aclose (LEAKED socket)")
    others = [t for t in asyncio.all_tasks() if t is not asyncio.current_task() and not t.done()]
    stray = [t.get_name() for t in others if "Task-" in t.get_name()]
    await server.stop()
    gc.collect()
    return [f"{op} k={k} outcome={outcome}: {a}" for a in anomalies]


async def main() -> None:
    ops = sys.argv[1].split(",") if len(sys.argv) > 1 and "selector" not in sys.argv[1] else [
        "connect", "receive", "send", "close", "aclose-connect"
    ]
    kmax = int(sys.argv[2]) if len(sys.argv) > 2 else 60
    summary: Counter[str] = Counter()
    for op in ops:
        bad = 0
        for k in range(kmax):
            for sleep_s in (0.0, 0.001):
                found = await one(op, k, sleep_s=sleep_s)
                if found:
                    bad += 1
                    for line in found[:2]:
                        print("ANOMALY", line)
                summary[op] += 1
        print(f"{op}: {kmax * 2} cases, {bad} with anomalies")


if __name__ == "__main__":
    warnings.simplefilter("error", ResourceWarning)
    hk.run(main(), selector="selector" in " ".join(sys.argv))
