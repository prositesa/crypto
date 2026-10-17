"""Upgrade-phase attacks on the real WebSocketStreamTransport. One line per scenario."""

import asyncio
import gc
import socket
import struct
import time

import hk
from trader.adapters.base.transport.ws_transport import WebSocketStreamTransport
from trader_domain.clock import SystemClock
from trader_domain.stream_seam import StreamClosedError, StreamDeadlines, StreamFault, StreamRefusedError


async def scenario(name: str, handler, *, connect_ms: int = 1500, close_ms: int = 500, expect_s: float = 4.0):
    server = await hk.Raw(handler).start()
    transport = WebSocketStreamTransport(hk.settings_for(server.origin), SystemClock())
    ticker = hk.Ticker()
    ticker.start()
    t0 = time.perf_counter()
    outcome = "?"
    try:
        session = await transport.connect(hk.target(server.origin), StreamDeadlines(connect_ms, close_ms))
        outcome = "CONNECTED"
        await session.close()
    except StreamFault as fault:
        outcome = f"fault {fault.phase.name}/{fault.fault_class.name}/{fault.reason.name} http={fault.http_status} detail={fault.detail!r}"
    except (StreamRefusedError, StreamClosedError) as err:
        outcome = f"{type(err).__name__} {err}"
    except BaseException as err:  # noqa: BLE001
        outcome = f"!!! {type(err).__name__}: {err}"
    took = time.perf_counter() - t0
    # does the server see the client socket end?
    ended = False
    if server.seen:
        try:
            await asyncio.wait_for(server.seen[0].done.wait(), expect_s)
            ended = True
        except TimeoutError:
            ended = False
    stall = await ticker.stop()
    live = transport.live_session_count
    await transport.aclose()
    await server.stop()
    print(f"{name:28s} took={took:5.2f}s server_saw_end={ended!s:5} stall={stall:6.1f}ms live={live} -> {outcome}")


async def never_answer(reader, writer, obs):
    await hk.read_request(reader)
    await hk.watch_eof(reader, obs)


async def slow_loris(reader, writer, obs):
    await hk.read_request(reader)
    writer.write(b"HTTP/1.1 101 Switching Protocols\r\n")
    for _ in range(100):
        writer.write(b"X-Pad: a\r\n"[:3])
        await writer.drain()
        await asyncio.sleep(0.2)
        if reader.at_eof():
            break
    await hk.watch_eof(reader, obs)


async def silent_accept(reader, writer, obs):
    await hk.watch_eof(reader, obs)


async def immediate_close(reader, writer, obs):
    writer.close()


async def rst_after_request(reader, writer, obs):
    await hk.read_request(reader)
    sock = writer.get_extra_info("socket")
    raw = sock._sock if hasattr(sock, "_sock") else sock
    raw.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
    writer.transport.abort()


async def giant_header_line(reader, writer, obs):
    await hk.read_request(reader)
    writer.write(b"HTTP/1.1 101 Switching Protocols\r\nX-Big: " + b"a" * 50_000_000)
    try:
        await writer.drain()
    except ConnectionError:
        pass
    await hk.watch_eof(reader, obs)


async def header_flood(reader, writer, obs):
    await hk.read_request(reader)
    writer.write(b"HTTP/1.1 101 Switching Protocols\r\n" + b"".join(b"X-%d: y\r\n" % i for i in range(50_000)) + b"\r\n")
    try:
        await writer.drain()
    except ConnectionError:
        pass
    await hk.watch_eof(reader, obs)


async def big_body_403(reader, writer, obs):
    await hk.read_request(reader)
    writer.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 1099511627776\r\n\r\n")
    for _ in range(200):
        writer.write(b"z" * 65536)
        try:
            await writer.drain()
        except ConnectionError:
            break
    await hk.watch_eof(reader, obs)


async def chunked_never_ends_403(reader, writer, obs):
    await hk.read_request(reader)
    writer.write(b"HTTP/1.1 403 Forbidden\r\nTransfer-Encoding: chunked\r\n\r\n")
    for _ in range(100):
        writer.write(b"5\r\nhello\r\n")
        try:
            await writer.drain()
        except ConnectionError:
            break
        await asyncio.sleep(0.1)
    await hk.watch_eof(reader, obs)


async def redirect_private(reader, writer, obs):
    await hk.read_request(reader)
    writer.write(b"HTTP/1.1 301 Moved Permanently\r\nLocation: wss://127.0.0.1:1/private/ws?listenKey=abc\r\nContent-Length: 0\r\n\r\n")
    await writer.drain()
    await hk.watch_eof(reader, obs)


async def subprotocol_unasked(reader, writer, obs):
    headers = await hk.read_request(reader)
    writer.write(hk.accept_response(headers, extra="Sec-WebSocket-Protocol: chat\r\n"))
    await writer.drain()
    await hk.watch_eof(reader, obs)


async def extension_unasked(reader, writer, obs):
    headers = await hk.read_request(reader)
    writer.write(hk.accept_response(headers, extra="Sec-WebSocket-Extensions: x-foo\r\n"))
    await writer.drain()
    await hk.watch_eof(reader, obs)


async def deflate_bad_params(reader, writer, obs):
    headers = await hk.read_request(reader)
    writer.write(hk.accept_response(headers, extra="Sec-WebSocket-Extensions: permessage-deflate; server_max_window_bits=99\r\n"))
    await writer.drain()
    await hk.watch_eof(reader, obs)


async def bad_accept(reader, writer, obs):
    await hk.read_request(reader)
    writer.write(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: AAAA\r\n\r\n")
    await writer.drain()
    await hk.watch_eof(reader, obs)


async def http_garbage(reader, writer, obs):
    await hk.read_request(reader)
    writer.write(b"\x00\x01\x02garbage\r\n\r\n")
    await writer.drain()
    await hk.watch_eof(reader, obs)


async def accept_then_data_before_upgrade_end(reader, writer, obs):
    # 101 then immediately 1000 frames in the same segment as the response
    headers = await hk.read_request(reader)
    writer.write(hk.accept_response(headers) + b"".join(hk.frame(1, b'{"x":1}') for _ in range(1000)))
    await writer.drain()
    await hk.watch_eof(reader, obs)


async def main() -> None:
    print("loop:", type(asyncio.get_running_loop()).__name__)
    await scenario("never answer upgrade", never_answer)
    await scenario("tcp accept, never speaks", silent_accept)
    await scenario("slow loris 101 headers", slow_loris)
    await scenario("accept then close", immediate_close)
    await scenario("RST after request", rst_after_request)
    await scenario("giant header line 50MB", giant_header_line)
    await scenario("50000 headers", header_flood)
    await scenario("403 + huge Content-Length", big_body_403)
    await scenario("403 chunked endless", chunked_never_ends_403)
    await scenario("301 to private ws", redirect_private)
    await scenario("subprotocol unasked", subprotocol_unasked)
    await scenario("extension unasked", extension_unasked)
    await scenario("deflate bad params", deflate_bad_params)
    await scenario("bad accept key", bad_accept)
    await scenario("http garbage", http_garbage)
    await scenario("1000 frames glued to 101", accept_then_data_before_upgrade_end)
    gc.collect()
    print("handles", hk.fd_count(), "rss", round(hk.rss_mb()), "MB")


if __name__ == "__main__":
    import sys

    sel = "selector" in sys.argv
    hk.run(main(), selector=sel)
