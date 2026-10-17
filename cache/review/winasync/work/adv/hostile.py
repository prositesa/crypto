import asyncio
import gc
import struct
import sys
import time
import tracemalloc

from adv.common import *  # noqa: F403

CAP = 1_000_000


def mk_transport(origin: str, **options):
    clock = ManualClock(1_791_619_681_137_000_000, start_monotonic_ns=5_000_000_000)
    return WebSocketStreamTransport(settings_for(origin, **options), clock), clock


async def connect_raw(raw: AdvRaw, deadlines=LOOPBACK_DEADLINES, **options):
    transport, clock = mk_transport(raw.origin, **options)
    session = await transport.connect(StreamTarget(raw.origin, StreamRoute.PUBLIC), deadlines)
    return transport, clock, session


async def fault_or_frame(session, limit: float = 5.0):
    try:
        async with asyncio.timeout(limit):
            frame = await session.receive()
        return f"frame:{frame.text[:20]!r}"
    except StreamFault as exc:
        return f"fault:{exc.fault_class.name}/{exc.reason.name}/code={exc.close_code}"
    except StreamClosedError:
        return "StreamClosedError"
    except TimeoutError:
        return "TIMEOUT(waiting)"
    except BaseException as exc:  # noqa: BLE001
        return f"LEAKED-EXC:{type(exc).__module__}.{type(exc).__name__}: {str(exc)[:80]}"


# --- scenarios -----------------------------------------------------------------------------------


async def s_close_codes():
    results = {}
    for code, reason in [
        (1000, b""), (1001, b""), (1002, b""), (1003, b""), (1005, b""), (1006, b""), (1007, b""), (1008, b""), (1009, b""),
        (1011, b""), (1012, b""), (1013, b""), (1014, b""), (1015, b""), (999, b""), (2999, b""), (3000, b""), (4999, b""),
        (5000, b""), (0, b""), (1000, b"\xff\xfe"), (1008, b"x" * 123), (1011, "ok".encode()),
    ]:
        raw = AdvRaw(lambda c, s, code=code, reason=reason: (c.sendall(close_frame(code, reason)), s.stop.wait(1.0)))
        transport, clock, session = await connect_raw(raw)
        results[(code, len(reason))] = await fault_or_frame(session)
        await transport.aclose()
        raw.join()
    # odd payloads
    for name, payload in [("1-byte", b"\x03"), ("empty", b""), ("125", b"\x03\xe8" + b"x" * 123), ("126(too long)", b"\x03\xe8" + b"x" * 124)]:
        raw = AdvRaw(lambda c, s, p=payload: (c.sendall(raw_frame(OP_CLOSE, p) if len(p) < 126 else b"\x88\x7e" + struct.pack("!H", len(p)) + p), s.stop.wait(1.0)))
        transport, clock, session = await connect_raw(raw)
        results[name] = await fault_or_frame(session)
        await transport.aclose()
        raw.join()
    return results


async def s_close_then_tcp_open():
    """Server sends Close(1001), reads the client's echo, then keeps TCP open for 8 s."""
    seen = {}

    def script(c, s):
        c.sendall(close_frame(1001))
        t0 = time.monotonic()
        try:
            data = c.recv(4096)
            seen["echo"] = data[:4]
            seen["echo_after_ms"] = int((time.monotonic() - t0) * 1000)
        except OSError as e:
            seen["echo_err"] = repr(e)
        t1 = time.monotonic()
        # keep the TCP connection open until the client closes it or 8 s pass
        c.settimeout(8)
        try:
            more = c.recv(4096)
            seen["end_after_s"] = round(time.monotonic() - t1, 2)
            seen["more"] = more
        except TimeoutError:
            seen["end_after_s"] = ">8"

    raw = AdvRaw(script)
    transport, clock, session = await connect_raw(raw, deadlines=StreamDeadlines(connect_ms=5000, close_ms=1500))
    t0 = time.monotonic()
    res = await fault_or_frame(session, limit=12)
    waited = round(time.monotonic() - t0, 2)
    await transport.aclose()
    raw.join()
    return {"receive": res, "after_s": waited, "server_saw": {k: v for k, v in seen.items()}}


async def s_fragments_endless_small(cap: int = CAP):
    """Never-ending 1-byte fragments: memory and loop lag before the cap is reached."""
    done = threading.Event()

    def script(c, s):
        chunk = raw_frame(OP_TEXT, b"x", fin=False) + raw_frame(OP_CONT, b"x", fin=False) * 20000
        cont = raw_frame(OP_CONT, b"x", fin=False) * 20000
        c.sendall(chunk)
        try:
            for _ in range(cap // 20000 + 40):
                c.sendall(cont)
        except OSError:
            pass
        s.stop.wait(2)

    raw = AdvRaw(script)
    transport, clock, session = await connect_raw(raw, max_frame_bytes=cap, compression=False)
    lag = {"max": 0.0}
    stop = False

    async def ticker():
        last = time.perf_counter()
        while not stop:
            await asyncio.sleep(0.005)
            now = time.perf_counter()
            lag["max"] = max(lag["max"], now - last - 0.005)
            last = now

    tk = asyncio.create_task(ticker())
    tracemalloc.start()
    t0 = time.perf_counter()
    res = await fault_or_frame(session, limit=60)
    elapsed = time.perf_counter() - t0
    cur, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    stop = True
    await tk
    await transport.aclose()
    raw.join()
    return {"cap": cap, "receive": res, "elapsed_s": round(elapsed, 2), "peak_MiB": round(peak / 2**20, 1), "max_loop_lag_ms": round(lag["max"] * 1000)}


async def s_fragments_hang_then_close():
    """One non-final fragment and silence: receive waits; close() ends within close_ms."""
    raw = AdvRaw(lambda c, s: (c.sendall(raw_frame(OP_TEXT, b"abc", fin=False)), s.stop.wait(6)))
    transport, clock, session = await connect_raw(raw, deadlines=StreamDeadlines(connect_ms=5000, close_ms=500))
    res = await fault_or_frame(session, limit=0.3)
    t0 = time.monotonic()
    info = await session.close()
    el = round(time.monotonic() - t0, 2)
    await transport.aclose()
    raw.join()
    return {"receive": res, "close_s": el, "info": repr(info)}


async def s_ping_flood(n: int = 200_000):
    seen = {}

    def script(c, s):
        blob = raw_frame(OP_PING, b"") * 20000
        t0 = time.monotonic()
        try:
            for _ in range(n // 20000):
                c.sendall(blob)
            c.sendall(raw_frame(OP_TEXT, b"after-flood"))
        except OSError as e:
            seen["send_err"] = repr(e)
        seen["send_s"] = round(time.monotonic() - t0, 2)
        s.stop.wait(1)

    raw = AdvRaw(script)
    transport, clock, session = await connect_raw(raw)
    lag = {"max": 0.0}
    stop = False

    async def ticker():
        last = time.perf_counter()
        while not stop:
            await asyncio.sleep(0.005)
            now = time.perf_counter()
            lag["max"] = max(lag["max"], now - last - 0.005)
            last = now

    tk = asyncio.create_task(ticker())
    tracemalloc.start()
    t0 = time.perf_counter()
    res = await fault_or_frame(session, limit=60)
    elapsed = time.perf_counter() - t0
    wbuf = session._connection.transport.get_write_buffer_size()
    cur, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    stop = True
    await tk
    await transport.aclose()
    raw.join()
    return {"pings": n, "receive": res, "elapsed_s": round(elapsed, 2), "write_buffer_bytes": wbuf, "peak_MiB": round(peak / 2**20, 1), "max_loop_lag_ms": round(lag["max"] * 1000), "server": seen}


async def s_utf8_variants():
    out = {}
    cases = {
        "split-valid-char-across-fragments": [(OP_TEXT, "é".encode()[:1], False), (OP_CONT, "é".encode()[1:], True)],
        "invalid-2nd-fragment": [(OP_TEXT, b"ok", False), (OP_CONT, b"\xff", True)],
        "truncated-sequence": [(OP_TEXT, b"abc\xe2\x82", True)],
        "overlong": [(OP_TEXT, b"\xc0\xaf", True)],
        "surrogate": [(OP_TEXT, b"\xed\xa0\x80", True)],
        "nul-and-bom": [(OP_TEXT, b"\x00\xef\xbb\xbfx", True)],
        "fragmented-binary": [(OP_BINARY, b"ab", False), (OP_CONT, b"cd", True)],
        "empty-text": [(OP_TEXT, b"", True)],
    }
    for name, frames in cases.items():
        raw = AdvRaw(lambda c, s, fr=frames: (c.sendall(b"".join(raw_frame(op, p, fin=f) for op, p, f in fr)), s.stop.wait(1)))
        transport, clock, session = await connect_raw(raw)
        out[name] = await fault_or_frame(session, limit=3)
        await transport.aclose()
        raw.join()
    return out


async def s_masked_and_bad_headers():
    out = {}
    masked = bytes([0x81, 0x80 | 3]) + b"\x01\x02\x03\x04" + bytes(b ^ m for b, m in zip(b"abc", b"\x01\x02\x03\x04" * 1))
    cases = {
        "masked-server-frame": masked,
        "len-2**63": raw_frame(OP_TEXT, b"", length_override=2**63),
        "len-2**64-1": b"\x81\x7f" + (2**64 - 1).to_bytes(8, "big"),
        "len-126-nonminimal": b"\x81\x7e\x00\x05abcde",
        "rsv2": raw_frame(OP_TEXT, b"x", rsv=2),
        "ping-with-payload": raw_frame(OP_PING, b"p") + raw_frame(OP_TEXT, b"after"),
        "pong-unsolicited": raw_frame(0xA, b"p") + raw_frame(OP_TEXT, b"after"),
    }
    for name, data in cases.items():
        raw = AdvRaw(lambda c, s, d=data: (c.sendall(d), s.stop.wait(1)))
        transport, clock, session = await connect_raw(raw)
        out[name] = await fault_or_frame(session, limit=3)
        await transport.aclose()
        raw.join()
    return out


async def s_size_boundary():
    out = {}
    for compression in (False, True):
        for delta in (-1, 0, 1):
            cap = 100_000
            text = "z" * (cap + delta)
            server = ScriptedWsServer(compression=compression, max_size=None)
            await server.start()
            transport, clock = mk_transport(server.origin, max_frame_bytes=cap, compression=compression)
            session = await transport.connect(StreamTarget(server.origin, StreamRoute.PUBLIC), LOOPBACK_DEADLINES)
            await server.latest.send_text(text)
            out[(compression, delta)] = await fault_or_frame(session, limit=3)
            await transport.aclose()
            await server.stop()
    return out


async def s_multibyte_boundary():
    # size is measured in bytes: cap/3 three-byte characters exactly at the cap, plus one
    out = {}
    cap = 99_999
    for n_chars in (cap // 3, cap // 3 + 1):
        text = "€" * n_chars  # 3 bytes each
        server = ScriptedWsServer(max_size=None)
        await server.start()
        transport, clock = mk_transport(server.origin, max_frame_bytes=cap, compression=False)
        session = await transport.connect(StreamTarget(server.origin, StreamRoute.PUBLIC), LOOPBACK_DEADLINES)
        await server.latest.send_text(text)
        out[n_chars * 3] = await fault_or_frame(session, limit=3)
        await transport.aclose()
        await server.stop()
    return out


async def s_rst_during_handshake():
    out = {}

    def rst_now(c, s):
        rst_close(c)

    raw = AdvRaw(rst_now, handshake=False)
    transport, clock = mk_transport(raw.origin)
    try:
        await transport.connect(StreamTarget(raw.origin, StreamRoute.PUBLIC), LOOPBACK_DEADLINES)
        out["rst-after-request"] = "connected?!"
    except StreamFault as exc:
        out["rst-after-request"] = f"{exc.phase.name}/{exc.fault_class.name}/{exc.reason.name}"
    await transport.aclose()
    raw.join()
    # RST after the 101, before any frame
    raw = AdvRaw(lambda c, s: rst_close(c))
    transport, clock, session = await connect_raw(raw)
    out["rst-after-101"] = await fault_or_frame(session, limit=3)
    await transport.aclose()
    raw.join()
    return out


async def s_upgrade_fuzz():
    out = {}
    answers = {
        "200-ok": b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok",
        "101-no-upgrade": b"HTTP/1.1 101 Switching Protocols\r\n\r\n",
        "101-chunked-junk": b"HTTP/1.1 101 Switching Protocols\r\nTransfer-Encoding: chunked\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n",
        "http-0.9": b"hello\r\n\r\n",
        "huge-header-line": b"HTTP/1.1 400 Bad\r\nX: " + b"a" * 20000 + b"\r\n\r\n",
        "many-headers": b"HTTP/1.1 400 Bad\r\n" + b"".join(b"H%d: v\r\n" % i for i in range(500)) + b"\r\n",
        "status-999": b"HTTP/1.1 999 Odd\r\nContent-Length: 0\r\n\r\n",
        "status-199": b"HTTP/1.1 199 Odd\r\nContent-Length: 0\r\n\r\n",
        "100-continue": b"HTTP/1.1 100 Continue\r\n\r\n",
        "300-multi": b"HTTP/1.1 300 Multiple\r\nLocation: wss://evil.example/x\r\nContent-Length: 0\r\n\r\n",
        "307-loc": b"HTTP/1.1 307 Temporary\r\nLocation: wss://evil.example/x\r\nContent-Length: 0\r\n\r\n",
        "retry-after-huge": b"HTTP/1.1 429 Too\r\nRetry-After: 99999999999999999999999\r\nContent-Length: 0\r\n\r\n",
        "retry-after-unicode": "HTTP/1.1 429 Too\r\nRetry-After: ١٢٣\r\nContent-Length: 0\r\n\r\n".encode(),
        "nul-bytes": b"HTTP/1.1 101 \x00\x00\r\n\r\n",
        "bad-accept-header-dup": b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: AAAA\r\nSec-WebSocket-Accept: BBBB\r\n\r\n",
    }
    for name, answer in answers.items():
        raw = AdvRaw(lambda c, s: s.stop.wait(0.5), raw_answer=answer)
        transport, clock = mk_transport(raw.origin)
        try:
            session = await transport.connect(StreamTarget(raw.origin, StreamRoute.PUBLIC), StreamDeadlines(connect_ms=2000, close_ms=500))
            out[name] = "connected?!"
            session.abort()
        except StreamFault as exc:
            out[name] = f"{exc.phase.name}/{exc.fault_class.name}/{exc.reason.name} http={exc.http_status} ra={exc.retry_after_s}"
        except BaseException as exc:  # noqa: BLE001
            out[name] = f"LEAKED-EXC:{type(exc).__module__}.{type(exc).__name__}: {str(exc)[:80]}"
        await transport.aclose()
        raw.join()
    return out


async def s_slow_reader_send():
    """Server never reads: how many 50-param control frames until send_control blocks?"""
    def script(c, s):
        s.stop.wait(25)

    raw = AdvRaw(script)
    transport, clock, session = await connect_raw(raw, deadlines=StreamDeadlines(connect_ms=5000, close_ms=500))
    params = tuple(f"{'s' * 100}{i:03d}usdt@depth@100ms" for i in range(50))
    sent = 0
    blocked_at = None
    t0 = time.monotonic()
    for n in range(1, 2000):
        clock.advance_ns(2 * NS_PER_S) if False else None
        # keep the limiter happy by moving the injected clock
        from trader_domain.clock import NS_PER_S as _S
        clock.advance_ns(2 * _S)
        from trader_domain.stream_seam import ControlMethod, StreamControl
        try:
            async with asyncio.timeout(1.0):
                await session.send_control(StreamControl(ControlMethod.SUBSCRIBE, params, n))
            sent += 1
        except TimeoutError:
            blocked_at = n
            break
    wbuf = session._connection.transport.get_write_buffer_size()
    res = {"sent_before_block": sent, "blocked_at": blocked_at, "write_buffer": wbuf, "wire_bytes_each": len(encode_control_len(params))}
    t1 = time.monotonic()
    info = await session.close()
    res["close_s"] = round(time.monotonic() - t1, 2)
    res["close_info"] = repr(info)
    res["live_after_close"] = transport.live_session_count
    await transport.aclose()
    raw.join()
    return res


def encode_control_len(params):
    from trader_domain.stream_seam import ControlMethod, StreamControl, encode_control
    return encode_control(StreamControl(ControlMethod.SUBSCRIBE, params, 1))


async def s_accept_silent_then_close():
    raw = AdvRaw(lambda c, s: s.stop.wait(4))
    transport, clock, session = await connect_raw(raw, deadlines=StreamDeadlines(connect_ms=5000, close_ms=500))
    res = await fault_or_frame(session, limit=0.5)
    t0 = time.monotonic()
    info = await session.close()
    el = round(time.monotonic() - t0, 2)
    await transport.aclose()
    raw.join()
    return {"receive": res, "close_s": el, "info": repr(info)}


async def s_concurrent_receive():
    server = ScriptedWsServer()
    await server.start()
    transport, clock = mk_transport(server.origin)
    session = await transport.connect(StreamTarget(server.origin, StreamRoute.PUBLIC), LOOPBACK_DEADLINES)
    a = asyncio.create_task(session.receive())
    await asyncio.sleep(0.02)
    b = asyncio.create_task(session.receive())
    await asyncio.sleep(0.02)
    res = {}
    if b.done():
        try:
            b.result()
        except BaseException as exc:  # noqa: BLE001
            res["second_receive_raises"] = f"{type(exc).__module__}.{type(exc).__name__}"
    await server.latest.send_text("x")
    await asyncio.sleep(0.05)
    res["first"] = repr(a.result().text) if a.done() and not a.cancelled() and a.exception() is None else "pending/err"
    if not b.done():
        b.cancel()
    await transport.aclose()
    await server.stop()
    return res


SCENARIOS = {k[2:]: v for k, v in globals().items() if k.startswith("s_")}


def main() -> None:
    names = sys.argv[1:] or list(SCENARIOS)
    run_isolated(lambda: s_size_boundary(), name="warm")
    for name in names:
        fn = SCENARIOS[name]
        t0 = time.monotonic()
        out = run_isolated(fn, name=name)
        print(f"== {name} ({time.monotonic()-t0:.1f}s)")
        res = out.get("result")
        if isinstance(res, dict):
            for k, v in res.items():
                print("   ", k, "->", v)
        else:
            print("   result:", res)
        extras = {x: out[x] for x in ("exc", "warnings", "unraisables", "tasks_left", "logs", "open_transports") if out.get(x)}
        if out.get("handles_delta", 0) > 0 or out.get("socks_delta", 0) > 0:
            extras["handles/socks"] = (out["handles_delta"], out["socks_delta"])
        if extras:
            print("    !!", str(extras)[:600])




async def s_slow_drip():
    out = {}
    # (1) handshake answer trickled 1 byte / 5 ms; then a text frame trickled 1 byte / 5 ms
    def script(c, s):
        pass
    raw_state = {}

    def drip_script(conn, s):
        # handshake already done by AdvRaw (full 101 in one write); trickle frames
        payload = raw_frame(OP_TEXT, b"x" * 300)
        for i in range(len(payload)):
            conn.sendall(payload[i : i + 1])
            time.sleep(0.003)
        s.stop.wait(1)

    raw = AdvRaw(drip_script)
    transport, clock, session = await connect_raw(raw)
    t0 = time.monotonic()
    out["frame-drip"] = await fault_or_frame(session, limit=10)
    out["frame-drip-s"] = round(time.monotonic() - t0, 2)
    await transport.aclose()
    raw.join()
    # (2) slowloris on the upgrade answer: 1 byte / 100 ms for ~ 3 s with connect deadline 1 s
    def slowloris(conn, s):
        pass
    raw2 = AdvRaw(lambda c, s: s.stop.wait(3), handshake=False, raw_answer=None)
    # custom: answer trickled -> need own thread; emulate by raw_answer sent at once is not a drip, so use a stalled server
    t0 = time.monotonic()
    transport, clock = mk_transport(raw2.origin)
    try:
        await transport.connect(StreamTarget(raw2.origin, StreamRoute.PUBLIC), StreamDeadlines(connect_ms=1000, close_ms=500))
        out["silent-upgrade"] = "connected?!"
    except StreamFault as exc:
        out["silent-upgrade"] = f"{exc.phase.name}/{exc.fault_class.name}/{exc.reason.name}"
    out["silent-upgrade-s"] = round(time.monotonic() - t0, 2)
    await transport.aclose()
    raw2.join()
    return out

SCENARIOS["slow_drip"] = s_slow_drip


if __name__ == "__main__":
    main()
