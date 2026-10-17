"""Prototype Link over real TLS (project TLS builder, pinned test CA) on the real Proactor / Selector loops, real time."""
import asyncio
import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import ts
from proto_link import Link, LinkConfig, State
from trader.adapters.base.transport.tls import build_tls_context


class RealClock:
    def monotonic_ns(self):
        return time.monotonic_ns()


async def main():
    out = {"loop": type(asyncio.get_running_loop()).__name__}
    sessions_served = []

    async def handler(ws):
        sessions_served.append(time.monotonic())
        for i in range(30):
            await ws.send(json.dumps({"i": i, "t": time.monotonic_ns()}))
            await asyncio.sleep(0.05)
        if len(sessions_served) == 1:
            await ws.close(1001, "going away")           # first session: planned close
        else:
            ts.reset_connection(ws)                       # second: abort (RST on Selector, FIN-ish on Proactor)
            await asyncio.sleep(0.2)

    server, port = await ts.start(handler, ssl=common.server_ctx())
    ctx = build_tls_context(common.HERE / "test-cert.pem")
    lags = []

    async def sink(stamp, data):
        lags.append(time.monotonic_ns() - stamp)

    cfg = LinkConfig(uri=f"wss://127.0.0.1:{port}/", allowed_hosts=frozenset({"127.0.0.1"}), ssl_context=ctx, backoff_base_s=0.2, backoff_cap_s=0.5,
                     tick_s=0.25, soft_stall_s=1.0, hard_stall_s=2.0, ping_period_s=0.5, pong_timeout_s=0.5, open_timeout_s=5)
    link = Link(cfg, RealClock(), sink, rng=random.Random(3))
    link.start()
    await asyncio.sleep(4.0)
    await link.aclose()
    server.close()
    await server.wait_closed()
    out["transitions"] = [(round(t.at_s, 2), t.state.value, t.reason) for t in link.transitions][:14]
    out["sessions"] = link.sessions
    out["messages"] = link.messages
    out["stamp_to_sink_us_p50_p99_max"] = [round(common.pct(lags, 50) / 1e3, 1), round(common.pct(lags, 99) / 1e3, 1), round(max(lags) / 1e3, 1)] if lags else None
    print(json.dumps(out, indent=1))


common.run(main, sys.argv[1])
