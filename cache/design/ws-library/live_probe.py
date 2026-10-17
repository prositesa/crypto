"""Read-only public WebSocket probes against Binance (market data only, control frames SUBSCRIBE/UNSUBSCRIBE/LIST_SUBSCRIPTIONS and pings).

usage: live_probe.py <scenario>
  l1  fstream /public/stream?streams=btcusdt@bookTicker, compression offered, keepalive off, 3 manual pings, LIST_SUBSCRIPTIONS, clean close
  l2  fstream /public/stream, SUBSCRIBE 3 streams, compression off, library keepalive 10/10 for ~55 s, UNSUBSCRIBE, LIST_SUBSCRIPTIONS
  l3  fstream /market/stream, SUBSCRIBE !markPrice@arr, ~25 s (message size of an all-symbol array)
  l4  dstream probe (path chosen by argv[2])
One connection per run, at most 90 seconds, no private path, no listenKey.
"""
import asyncio
import collections
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from trader.adapters.base.transport.tls import build_tls_context
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed
from websockets.frames import BINARY, CLOSE, CONT, PING, PONG, TEXT, Frame

HARD_LIMIT_S = 85.0


class Stamped(ClientConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.stamps = collections.deque()
        self.ctrl = []
        self._rx = 0
        self.t_close_rcvd = None
        self.t_lost = None

    def connection_lost(self, exc):
        self.t_lost = time.monotonic()
        super().connection_lost(exc)

    def data_received(self, data):
        self._rx = time.monotonic_ns()
        super().data_received(data)

    def process_event(self, event):
        super().process_event(event)
        if isinstance(event, Frame):
            if event.opcode in (TEXT, BINARY, CONT) and event.fin:
                self.stamps.append(self._rx)
            elif event.opcode is CLOSE:
                self.t_close_rcvd = time.monotonic()
            elif event.opcode in (PING, PONG):
                self.ctrl.append((self._rx / 1e9, event.opcode.name, bytes(event.data)[:20]))


def pct(v, p):
    return common.pct(v, p)


async def run(scenario, dpath=None):
    ctx = build_tls_context(None)    # the project's TLS policy: Windows ROOT+CA stores, TLS >= 1.2, strict X.509
    if scenario == "l1":
        uri = "wss://fstream.binance.com/public/stream?streams=btcusdt@bookTicker"
        kw = dict(compression="deflate", ping_interval=None, ping_timeout=None)
    elif scenario == "l2":
        uri = "wss://fstream.binance.com/public/stream"
        kw = dict(compression=None, ping_interval=10, ping_timeout=10)
    elif scenario == "l6":
        uri = "wss://fstream.binance.com/public/stream?streams=btcusdt@bookTicker"
        kw = dict(compression=None, ping_interval=None, ping_timeout=None)
    elif scenario == "l5":
        uri = "wss://fstream.binance.com/public/stream"
        kw = dict(compression=None, ping_interval=None, ping_timeout=None)
    elif scenario == "l3q":
        uri = "wss://fstream.binance.com/public/stream?streams=btcusdt@bookTicker"
        kw = dict(compression=None, ping_interval=None, ping_timeout=None)
    elif scenario == "l3":
        uri = "wss://fstream.binance.com/market/stream"
        kw = dict(compression=None, ping_interval=None, ping_timeout=None)
    elif scenario == "l4":
        uri = f"wss://dstream.binance.com{dpath}"
        kw = dict(compression=None, ping_interval=None, ping_timeout=None)
    else:
        raise SystemExit("unknown scenario")
    ua = os.environ.get("PROBE_UA", "trader-desktop")
    out = {"scenario": scenario, "uri": uri, "loop": type(asyncio.get_running_loop()).__name__, "user_agent": ua,
           "settings": {k: v for k, v in kw.items()}}
    t_begin = time.monotonic()
    t0 = time.monotonic()
    try:
        ws = await connect(uri, ssl=ctx, proxy=None, create_connection=Stamped, user_agent_header=ua, open_timeout=10,
                           close_timeout=(12 if scenario == "l3q" else (2 if scenario in ("l5", "l6") else 5)), max_size=8 * 2**20, happy_eyeballs_delay=0.25, proto=6, **kw)
    except BaseException as e:  # noqa: BLE001
        out["connect_failed"] = {"type": type(e).__name__, "msg": str(e)[:300], "after_s": round(time.monotonic() - t0, 3)}
        resp = getattr(e, "response", None)
        if resp is not None:
            out["connect_failed"]["status"] = resp.status_code
            out["connect_failed"]["headers"] = {k: v[:120] for k, v in resp.headers.items()}
            out["connect_failed"]["body"] = bytes(resp.body or b"")[:300].decode("utf-8", "replace")
        return out
    out["connect_total_s"] = round(time.monotonic() - t0, 3)
    t_open = time.monotonic()
    t_open_ns = t_open
    resp = ws.response
    out["handshake"] = {"status": resp.status_code, "reason": resp.reason_phrase,
                        "headers": {k: v[:150] for k, v in resp.headers.items() if k.lower() not in ("sec-websocket-accept", "set-cookie")}}
    out["negotiated_extensions"] = [str(e) for e in ws.protocol.extensions]
    so = ws.transport.get_extra_info("ssl_object")
    cert = so.getpeercert()
    out["tls"] = {"version": so.version(), "cipher": so.cipher()[0], "alpn": so.selected_alpn_protocol(),
                  "subject": dict(x[0] for x in cert["subject"]), "issuer": dict(x[0] for x in cert["issuer"]),
                  "not_after": cert["notAfter"], "san_count": len(cert.get("subjectAltName", ()))}
    out["remote_address"] = ws.remote_address
    sock = ws.transport.get_extra_info("socket")
    out["tcp_nodelay"] = sock.getsockopt(6, 1)  # IPPROTO_TCP, TCP_NODELAY
    msgs, sizes, dr_to_recv, inter = 0, [], [], []
    samples = []
    ctrl_replies = []
    last_rx = None
    ping_lat = []
    control_sent = 0

    async def send_ctrl(obj):
        nonlocal control_sent
        control_sent += 1
        await ws.send(json.dumps(obj))

    async def driver():
        nonlocal control_sent
        try:
            if scenario == "l1":
                await asyncio.sleep(2.0)
                for _ in range(3):
                    fut = await ws.ping()
                    ping_lat.append(round(await asyncio.wait_for(fut, 5) * 1000, 1))
                    await asyncio.sleep(1.5)
                await send_ctrl({"method": "LIST_SUBSCRIPTIONS", "id": 11})
                await asyncio.sleep(4.0)
            elif scenario == "l2":
                await send_ctrl({"method": "SUBSCRIBE", "params": ["btcusdt@bookTicker", "ethusdt@bookTicker", "btcusdt@depth@100ms"], "id": 21})
                await asyncio.sleep(25.0)
                fut = await ws.ping()
                ping_lat.append(round(await asyncio.wait_for(fut, 5) * 1000, 1))
                await send_ctrl({"method": "UNSUBSCRIBE", "params": ["btcusdt@depth@100ms"], "id": 22})
                await asyncio.sleep(1.0)
                await send_ctrl({"method": "LIST_SUBSCRIPTIONS", "id": 23})
                await asyncio.sleep(25.0)
                out["library_latency_s_at_end"] = round(ws.latency, 4)
            elif scenario == "l6":
                await asyncio.sleep(6.0)
            elif scenario == "l5":
                await send_ctrl({"method": "SUBSCRIBE", "params": ["btcusdt@bookTicker"], "id": 41})
                await asyncio.sleep(0.4)
                await send_ctrl({"method": "SUBSCRIBE", "params": ["zzzzusdt@bookTicker"], "id": 42})
                await asyncio.sleep(0.4)
                await send_ctrl({"method": "SUBSCRIBE", "params": ["btcusdt@bogusStream"], "id": 43})
                await asyncio.sleep(0.4)
                await send_ctrl({"method": "LIST_SUBSCRIPTIONS", "id": 44})
                await asyncio.sleep(10.0)
            elif scenario == "l3q":
                await asyncio.sleep(66.0)
            elif scenario == "l3":
                await send_ctrl({"method": "SUBSCRIBE", "params": ["!markPrice@arr"], "id": 31})
                await asyncio.sleep(16.0)
                await send_ctrl({"method": "LIST_SUBSCRIPTIONS", "id": 32})
                await asyncio.sleep(2.0)
            elif scenario == "l4":
                await asyncio.sleep(8.0)
                fut = await ws.ping()
                ping_lat.append(round(await asyncio.wait_for(fut, 5) * 1000, 1))
                await asyncio.sleep(2.0)
        except ConnectionClosed:
            pass
        tc = time.monotonic()
        out["_tc"] = tc
        await ws.close()
        out["close_handshake_s"] = round(time.monotonic() - tc, 3)

    drv = asyncio.create_task(driver())
    try:
      async with asyncio.timeout(HARD_LIMIT_S - (time.monotonic() - t_begin)):
        while True:
            m = await ws.recv(decode=False)
            t_recv = time.monotonic_ns()
            t_dr = ws.stamps.popleft()
            dr_to_recv.append(t_recv - t_dr)
            msgs += 1
            sizes.append(len(m))
            if last_rx is not None:
                inter.append(t_dr - last_rx)
            last_rx = t_dr
            if len(samples) < 3 and not m.startswith(b'{"result"'):
                samples.append(bytes(m[:420]).decode("utf-8", "replace"))
            if m.startswith(b'{"result"') or b'"error"' in m[:80] or b'"code"' in m[:40]:
                ctrl_replies.append(bytes(m[:600]).decode("utf-8", "replace"))
    except ConnectionClosed as e:
        out["closed"] = {"type": type(e).__name__, "rcvd": str(e.rcvd), "sent": str(e.sent), "close_code": ws.close_code}
    except BaseException as e:  # noqa: BLE001
        out["recv_ended_with"] = f"{type(e).__name__}: {e}"
    if "closed" in out:
        try:
            await asyncio.wait_for(drv, 3)
        except BaseException:  # noqa: BLE001
            pass
    if not drv.done():
        drv.cancel()
    t_close0 = time.monotonic()
    try:
        await asyncio.wait_for(ws.close(), 8)
    except BaseException as e:  # noqa: BLE001
        out["close_exc"] = f"{type(e).__name__}: {e}"
        ws.transport.abort()
    out["close_time_s"] = round(time.monotonic() - t_close0, 3)
    if "closed" not in out:
        out["final_state"] = {"state": ws.state.name, "close_code": ws.close_code, "close_reason": ws.close_reason, "recv_exc": repr(ws.recv_exc)}
    out["open_duration_s"] = round(time.monotonic() - t_open, 1)
    out["messages"] = msgs
    out["data_message_bytes"] = {"n": len(sizes), "min": min(sizes) if sizes else None, "p50": pct(sizes, 50), "p99": pct(sizes, 99), "max": max(sizes) if sizes else None}
    out["library_queue_wake_latency_us"] = common.summ_us(dr_to_recv) if dr_to_recv else None
    if inter:
        out["inter_arrival_ms"] = {"p50": round(pct(inter, 50) / 1e6, 1), "p90": round(pct(inter, 90) / 1e6, 1), "p99": round(pct(inter, 99) / 1e6, 1), "max": round(max(inter) / 1e6, 1)}
    out["sample_messages"] = samples
    out["control_replies"] = ctrl_replies
    out["control_frames_sent"] = control_sent
    out["manual_ping_latency_ms"] = ping_lat
    out["server_control_frames_seen_rel_s"] = [(round(t - t_open_ns, 2), n) for t, n, _ in ws.ctrl]
    tc = out.pop("_tc", None)
    if tc is not None:
        out["close_timing_s"] = {"close_sent_to_close_frame_rcvd": round(ws.t_close_rcvd - tc, 3) if ws.t_close_rcvd else None,
                                 "close_frame_rcvd_to_tcp_lost": round(ws.t_lost - ws.t_close_rcvd, 3) if ws.t_lost and ws.t_close_rcvd else None,
                                 "close_sent_to_tcp_lost": round(ws.t_lost - tc, 3) if ws.t_lost else None}
    return out


async def main():
    scenario = sys.argv[1]
    dpath = sys.argv[2] if len(sys.argv) > 2 else None
    res = await run(scenario, dpath)
    res["wall_clock_utc"] = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
    print(json.dumps(res, indent=1, default=str))


common.run(main, os.environ.get("PROBE_LOOP", "proactor"))
