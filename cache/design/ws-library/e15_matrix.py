"""Run the prototype Link against the fault-injecting server under the virtual-time loop and check the state sequence."""
import asyncio
import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts
from proto_link import Link, LinkConfig, LoopClock, RefusedError, State
from vloop import VirtualTimeLoop

RESULTS = []


def states(link):
    return [(round(t.at_s, 1), t.state.value, t.reason) for t in link.transitions]


def seq(link):
    return [t.state.value for t in link.transitions]


async def run_case(name, handler, check, *, duration=120.0, cfg_overrides=None, process_request=None, on_message=None, server_kw=None):
    loop = asyncio.get_running_loop()
    clock = LoopClock(loop)
    server, port = await ts.start(handler, process_request=process_request, **(server_kw or {}))
    got = []

    async def sink(stamp, data):
        got.append(data)
        if on_message:
            await on_message(stamp, data)

    cfg = LinkConfig(uri=f"ws://127.0.0.1:{port}/", allow_plaintext_loopback=True, **(cfg_overrides or {}))
    link = Link(cfg, clock, sink, rng=random.Random(5))
    real0 = time.monotonic()
    link.start()
    await asyncio.sleep(duration)
    await link.aclose()
    server.close()
    await server.wait_closed()
    ok, why = check(link, got)
    RESULTS.append({"case": name, "ok": ok, "why": why, "real_s": round(time.monotonic() - real0, 2), "sessions": link.sessions, "messages": len(got),
                    "max_lag_ms": round(link.max_lag_ns / 1e6, 1), "transitions": states(link)[:14]})


def first_index(link, state, start=0, reason_contains=""):
    for i in range(start, len(link.transitions)):
        t = link.transitions[i]
        if t.state.value == state and reason_contains in t.reason:
            return i
    return -1


async def main():
    # S1 healthy
    async def healthy(ws):
        for i in range(10_000):
            await ws.send(f"m{i}")
            await asyncio.sleep(1.0)

    await run_case("S1 healthy stream 100 virtual s (pings every 30 s answered)", healthy,
                   lambda l, g: (seq(l)[:2] == ["CONNECTING", "LIVE"] and "STALLED" not in seq(l) and "RECONNECTING" not in seq(l) and len(g) >= 95, f"seq={seq(l)} msgs={len(g)}"), duration=100)

    # S1b a completely quiet stream that still answers pings: must stay LIVE for 5 virtual minutes
    async def quiet(ws):
        await asyncio.sleep(10_000)

    await run_case("S1b quiet stream (no data at all) with answered pings stays LIVE 300 virtual s", quiet,
                   lambda l, g: (seq(l)[:2] == ["CONNECTING", "LIVE"] and "STALLED" not in seq(l) and "RECONNECTING" not in seq(l), f"seq={seq(l)}"), duration=300)

    # S2 silent: 5 s of data, then nothing at all (no data, no pongs)
    async def go_silent(ws):
        ts.stop_answering_pings(ws)
        for i in range(5):
            await ws.send(f"m{i}")
            await asyncio.sleep(1.0)
        await asyncio.sleep(10_000)

    def check_s2(l, g):
        i_stalled = first_index(l, "STALLED")
        i_reconn = first_index(l, "RECONNECTING", i_stalled)
        t_stalled = l.transitions[i_stalled].at_s if i_stalled >= 0 else None
        t_reconn = l.transitions[i_reconn].at_s if i_reconn >= 0 else None
        ok = i_stalled > 0 and i_reconn > i_stalled and 39 <= t_stalled <= 42 and 64 <= t_reconn <= 67 and l.sessions >= 2
        return ok, f"STALLED at {t_stalled}s, RECONNECTING at {t_reconn}s, sessions={l.sessions}"

    await run_case("S2 silent server (no data, no pongs): LIVE -> STALLED -> RECONNECTING -> new session", go_silent, check_s2, duration=120)

    # S3 server never answers pings but streams data every second: must stay LIVE
    async def streams_no_pong(ws):
        ts.stop_answering_pings(ws)
        for i in range(10_000):
            await ws.send(f"m{i}")
            await asyncio.sleep(1.0)

    await run_case("S3 data flows, pings unanswered: stays LIVE (any frame is liveness)", streams_no_pong,
                   lambda l, g: (seq(l)[:2] == ["CONNECTING", "LIVE"] and "STALLED" not in seq(l) and "RECONNECTING" not in seq(l), f"seq={seq(l)}"), duration=100)

    # S4 TCP FIN without close frame
    async def fin(ws):
        await ws.send("hello")
        await asyncio.sleep(1.0)
        ts.fin_without_close_frame(ws)
        await asyncio.sleep(1.0)

    def check_s4(l, g):
        i = first_index(l, "RECONNECTING", reason_contains="EOF")
        return i > 0 and l.sessions >= 2, f"first reconnect reason={l.transitions[i].reason if i >= 0 else None}, sessions={l.sessions}"

    await run_case("S4 TCP FIN without Close frame", fin, check_s4, duration=30)

    # S5 close 1011
    async def close1011(ws):
        await ws.send("x")
        await asyncio.sleep(0.5)
        await ws.close(1011, "server error")

    await run_case("S5 server Close 1011", close1011,
                   lambda l, g: (first_index(l, "RECONNECTING", reason_contains="SERVER_CLOSE 1011") > 0 and l.sessions >= 2, f"{states(l)[:4]}"), duration=30)

    # S5b planned close 1001 (like the 24 h rotation)
    async def close1001(ws):
        await asyncio.sleep(2.0)
        await ws.close(1001, "going away")

    await run_case("S5b server Close 1001 (24 h style)", close1001,
                   lambda l, g: (first_index(l, "RECONNECTING", reason_contains="SERVER_CLOSE 1001") > 0 and l.sessions >= 2, f"{states(l)[:4]}"), duration=30)

    # S6 malformed frame
    async def malformed(ws):
        await ws.send("ok")
        ts.send_raw(ws, ts.raw_frame(0x3, b"x"))
        await asyncio.sleep(5)

    await run_case("S6 malformed frame (invalid opcode)", malformed,
                   lambda l, g: (first_index(l, "RECONNECTING", reason_contains="PROTOCOL ProtocolError") > 0, f"{states(l)[:4]}"), duration=20)

    # S7 handshake refusals
    async def noop(ws):
        pass

    def check_429(l, g):
        i = first_index(l, "RECONNECTING", reason_contains="HTTP 429")
        return i > 0 and "wait 7" in l.transitions[i].reason or "wait 8" in l.transitions[i].reason or "wait 9" in l.transitions[i].reason, f"{states(l)[:4]}"

    await run_case("S7a HTTP 429 Retry-After 7: waits >= 7 s", noop, check_429, duration=15, process_request=ts.refuse_with(429, Retry_After="7"))
    await run_case("S7b HTTP 418: waits >= 120 s", noop,
                   lambda l, g: (first_index(l, "RECONNECTING", reason_contains="HTTP 418") > 0 and float(l.transitions[first_index(l, "RECONNECTING")].reason.split("wait ")[1].rstrip("s)")) >= 120, f"{states(l)[:4]}"),
                   duration=15, process_request=ts.refuse_with(418))
    await run_case("S7c HTTP 403: refused backoff 300 s", noop,
                   lambda l, g: (first_index(l, "RECONNECTING", reason_contains="HTTP 403") > 0 and "wait 300" in l.transitions[first_index(l, "RECONNECTING")].reason, f"{states(l)[:4]}"),
                   duration=15, process_request=ts.refuse_with(403))

    # S8 handshake never completes: open_timeout 10 s
    await run_case("S8 handshake slower than open_timeout (10 s)", noop,
                   lambda l, g: (first_index(l, "RECONNECTING", reason_contains="open timeout") > 0 and abs(l.transitions[first_index(l, "RECONNECTING")].at_s - 10.0) < 0.5, f"{states(l)[:4]}"),
                   duration=30, process_request=ts.delay_handshake(300))

    # S9 slow consumer: server sends 100 msg/s, consumer needs 50 ms per message -> backlog -> CONSUMER_LAG (not STALLED)
    async def fast_sender(ws):
        for i in range(100_000):
            await ws.send(f"m{i}")
            await asyncio.sleep(0.01)

    async def slow(stamp, data):
        await asyncio.sleep(0.05)

    await run_case("S9 slow consumer -> CONSUMER_LAG fault (never STALLED)", fast_sender,
                   lambda l, g: (first_index(l, "RECONNECTING", reason_contains="CONSUMER_LAG") > 0 and first_index(l, "STALLED") < 0, f"{states(l)[:5]}"), duration=40, on_message=slow)

    # S10 subscribe: acked, then LIVE; unanswered ack -> ACK_TIMEOUT
    async def acks(ws):
        async for message in ws:
            req = json.loads(message)
            await ws.send(json.dumps({"result": None, "id": req["id"]}))
            await ws.send("data")
            await asyncio.sleep(0)

    sub = ({"method": "SUBSCRIBE", "params": ["btcusdt@bookTicker"], "id": 1}, {"method": "SUBSCRIBE", "params": ["ethusdt@bookTicker"], "id": 2})
    await run_case("S10a SUBSCRIBE acked -> LIVE", acks,
                   lambda l, g: (seq(l)[:3] == ["CONNECTING", "SUBSCRIBING", "LIVE"], f"{states(l)[:4]}"), duration=20, cfg_overrides={"subscribe_frames": sub})

    async def no_ack(ws):
        await asyncio.sleep(10_000)

    await run_case("S10b SUBSCRIBE never acked -> ACK_TIMEOUT", no_ack,
                   lambda l, g: (first_index(l, "RECONNECTING", reason_contains="ACK_TIMEOUT") > 0, f"{states(l)[:4]}"), duration=30, cfg_overrides={"subscribe_frames": sub})

    # S11 refusals before I/O
    errs = []
    for label, uri, overrides in (("ws:// to a non-loopback host", "ws://example.org/ws", {}), ("wss to a host not on the allow-list", "wss://evil.example/ws", {}),
                                  ("userinfo in uri", "wss://u:p@fstream.binance.com/public/stream", {}), ("private path", "wss://fstream.binance.com/private/ws/abc", {})):
        try:
            Link(LinkConfig(uri=uri, **overrides), LoopClock(asyncio.get_running_loop()), None)
            errs.append((label, "ACCEPTED (bad)"))
        except RefusedError as e:
            errs.append((label, f"refused: {e}"))
    RESULTS.append({"case": "S11 policy refusals before any I/O", "ok": all(e[1].startswith("refused") for e in errs), "why": errs})

    # S12 redirect is a refusal not a follow
    def pr(connection, request):
        from http import HTTPStatus
        resp = connection.respond(HTTPStatus.MOVED_PERMANENTLY, "moved\n")
        resp.headers["Location"] = "/elsewhere"
        return resp

    await run_case("S12 redirect is never followed (HTTP 301 treated as refusal)", noop,
                   lambda l, g: (first_index(l, "RECONNECTING", reason_contains="HTTP 301") > 0 and l.sessions == 0, f"{states(l)[:3]}"), duration=10, process_request=pr)

    # S14 PC sleep / long loop starvation simulated by jumping the virtual clock 40 s in one step
    async def jumper(ws):
        for i in range(10_000):
            await ws.send(f"m{i}")
            await asyncio.sleep(1.0)

    loop0 = asyncio.get_running_loop()

    async def jump_later():
        await asyncio.sleep(5.0)
        loop0.advance(40.0)

    jt = asyncio.get_running_loop().create_task(jump_later())
    await run_case("S14 clock/loop jump of 40 s (PC sleep, starvation) -> LOOP_STARVED_OR_RESUMED reconnect", jumper,
                   lambda l, g: (first_index(l, "RECONNECTING", reason_contains="LOOP_STARVED_OR_RESUMED") > 0, f"{states(l)[:5]}"), duration=60)
    jt.cancel()

    # S13 aclose() in every phase leaves no task behind
    async def slow_accept(ws):
        await asyncio.sleep(10_000)

    loop = asyncio.get_running_loop()
    before = len(asyncio.all_tasks())
    server, port = await ts.start(slow_accept)
    link = Link(LinkConfig(uri=f"ws://127.0.0.1:{port}/", allow_plaintext_loopback=True), LoopClock(loop), lambda s, d: None)
    link.start()
    await asyncio.sleep(3)
    await link.aclose()
    server.close()
    await server.wait_closed()
    await asyncio.sleep(0.1)
    leaked = [t.get_name() for t in asyncio.all_tasks() if t.get_name() in ("stream-link", "reader", "watchdog", "pinger")]
    RESULTS.append({"case": "S13 aclose() in LIVE leaves no link task", "ok": not leaked and link.state is State.CLOSED, "why": f"leaked={leaked} state={link.state.value}"})


loop = VirtualTimeLoop()
t0 = time.monotonic()
try:
    loop.run_until_complete(main())
finally:
    loop.close()
for r in RESULTS:
    print(("PASS" if r["ok"] else "FAIL"), "|", r["case"], "|", r["why"], "|", {k: r[k] for k in ("real_s", "sessions", "messages", "max_lag_ms") if k in r})
    if not r["ok"] and "transitions" in r:
        print("      ", r["transitions"])
print("total real s:", round(time.monotonic() - t0, 1), "| passed", sum(r["ok"] for r in RESULTS), "of", len(RESULTS))
