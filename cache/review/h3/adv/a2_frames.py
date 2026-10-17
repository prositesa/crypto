"""Data-phase attacks on the real transport: giant frames, bombs, pings, close storms, violations."""

import asyncio
import gc
import socket
import struct
import sys
import time
import tracemalloc
import zlib

import hk
from trader.adapters.base.transport.ws_transport import WebSocketStreamTransport
from trader_domain.clock import SystemClock
from trader_domain.stream_seam import StreamClosedError, StreamDeadlines, StreamFault, StreamRefusedError

MIB = 1024 * 1024


async def scenario(name, script, *, deflate=False, receive_n=3, consumer_delay=0.0, expect_s=3.0, max_frame=None):
    async def handler(reader, writer, obs):
        headers = await hk.read_request(reader)
        writer.write(hk.accept_response(headers, deflate=deflate and "permessage-deflate" in headers.get("sec-websocket-extensions", "")))
        await writer.drain()
        reader_task = asyncio.ensure_future(hk.watch_eof(reader, obs))
        try:
            await script(writer, obs)
        except (ConnectionError, OSError):
            pass
        await asyncio.wait({reader_task}, timeout=expect_s)
        reader_task.cancel()

    server = await hk.Raw(handler).start()
    opts = {} if max_frame is None else {"max_frame_bytes": max_frame}
    transport = WebSocketStreamTransport(hk.settings_for(server.origin, compression=deflate, **opts), SystemClock())
    ticker = hk.Ticker()
    tracemalloc.start()
    ticker.start()
    t0 = time.perf_counter()
    got = 0
    outcome = "no fault"
    session = None
    try:
        session = await transport.connect(hk.target(server.origin), StreamDeadlines(3000, 500))
        for _ in range(receive_n):
            await asyncio.wait_for(session.receive(), 120)
            got += 1
            if consumer_delay:
                await asyncio.sleep(consumer_delay)
    except StreamFault as f:
        outcome = f"fault {f.phase.name}/{f.fault_class.name}/{f.reason.name} close={f.close_code}"
    except TimeoutError:
        outcome = "receive TIMEOUT (120 s)"
    except (StreamRefusedError, StreamClosedError) as e:
        outcome = f"{type(e).__name__} {e}"
    took = time.perf_counter() - t0
    ended = False
    try:
        await asyncio.wait_for(server.seen[0].done.wait(), expect_s)
        ended = True
    except TimeoutError:
        pass
    # second receive after the fault: sticky?
    sticky = ""
    if session is not None and "fault" in outcome:
        try:
            await asyncio.wait_for(session.receive(), 1)
            sticky = "SECOND RECEIVE RETURNED"
        except StreamFault as f2:
            sticky = f"sticky:{f2.reason.name}"
        except (TimeoutError, StreamClosedError) as e2:
            sticky = f"second:{type(e2).__name__}"
    cur, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    stall = await ticker.stop()
    live = transport.live_session_count
    await transport.aclose()
    await server.stop()
    print(f"{name:34s} {took:5.2f}s server_saw_end={ended!s:5} stall={stall:7.1f}ms peak={peak/MIB:6.1f}MiB live={live} got={got} {sticky} -> {outcome}")


async def s_giant_len(w, o):
    w.write(hk.header_only(1, 2**63 - 1))
    await w.drain()
    await asyncio.sleep(0.5)


async def s_cap_plus_one_header_only(w, o):
    w.write(hk.header_only(1, MIB + 1))
    await w.drain()
    await asyncio.sleep(0.5)


async def s_cap_exact_but_slow(w, o):
    # a legal 1 MiB message sent very slowly: no fault expected, no memory beyond cap
    w.write(hk.header_only(1, MIB))
    for _ in range(16):
        w.write(b"a" * (MIB // 16))
        await w.drain()
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.2)


async def s_deflate_bomb_single(w, o):
    w.write(hk.frame(1, hk.deflate_raw(b"\x00" * (50 * MIB)), rsv=4))
    await w.drain()
    await asyncio.sleep(0.5)


async def s_deflate_bomb_fragmented(w, o):
    # one message of 2000 fragments, each decompressing to ~64 KiB, from ONE deflate stream
    comp = zlib.compressobj(wbits=-15)
    first = True
    chunks = []
    for _ in range(2000):
        chunks.append(comp.compress(b"\x00" * (64 * 1024)) + comp.flush(zlib.Z_SYNC_FLUSH))
    for i, chunk in enumerate(chunks):
        last = i == len(chunks) - 1
        data = chunk[:-4] if last else chunk
        opcode = 1 if first else 0
        w.write(hk.frame(opcode, data, fin=last, rsv=4 if first else 0))
        first = False
    await w.drain()
    await asyncio.sleep(0.5)


async def s_fragments_1byte(w, o):
    # 1-byte continuation frames: 3 MiB of them (cap is 1 MiB)
    w.write(hk.frame(1, b"a", fin=False))
    for _ in range(3 * MIB):
        w.write(hk.frame(0, b"a", fin=False))
        if _ % 50000 == 0:
            await w.drain()
    await w.drain()
    await asyncio.sleep(0.5)


async def s_ping_flood(w, o):
    chunk = b"\x89\x00" * 100_000
    for _ in range(5):
        w.write(chunk)
        await w.drain()
    w.write(hk.frame(1, b'{"after":"pings"}'))
    await w.drain()
    await asyncio.sleep(0.5)


async def s_ping_flood_with_payload(w, o):
    chunk = hk.frame(9, b"p" * 125) * 20_000
    for _ in range(5):
        w.write(chunk)
        await w.drain()
    w.write(hk.frame(1, b'{"after":"pings"}'))
    await w.drain()
    await asyncio.sleep(0.5)


async def s_close_then_data(w, o):
    w.write(hk.frame(8, struct.pack("!H", 1000)))
    for _ in range(20000):
        w.write(hk.frame(1, b'{"late":1}'))
    await w.drain()
    await asyncio.sleep(0.5)


async def s_close_storm(w, o):
    for _ in range(10000):
        w.write(hk.frame(8, struct.pack("!H", 1000)))
    await w.drain()
    await asyncio.sleep(0.5)


async def s_close_then_keep_open(w, o):
    w.write(hk.frame(8, struct.pack("!H", 1001)))
    await w.drain()
    await asyncio.sleep(12)


async def s_close_bad_code(w, o):
    w.write(hk.frame(8, struct.pack("!H", 1005)))
    await w.drain()
    await asyncio.sleep(0.5)


async def s_close_one_byte(w, o):
    w.write(hk.frame(8, b"\x03"))
    await w.drain()
    await asyncio.sleep(0.5)


async def s_close_big_reason(w, o):
    w.write(hk.frame(8, struct.pack("!H", 1000) + b"r" * 123))
    await w.drain()
    await asyncio.sleep(0.5)


async def s_reserved_bits(w, o):
    w.write(hk.frame(1, b"{}", rsv=2))
    await w.drain()
    await asyncio.sleep(0.5)


async def s_bad_opcode(w, o):
    w.write(bytes([0x83, 0]))
    await w.drain()
    await asyncio.sleep(0.5)


async def s_fragmented_ping(w, o):
    w.write(hk.frame(9, b"x", fin=False))
    await w.drain()
    await asyncio.sleep(0.5)


async def s_masked_server_frame(w, o):
    w.write(bytes([0x81, 0x82, 1, 2, 3, 4, 0x7A ^ 1, 0x7B ^ 2]))
    await w.drain()
    await asyncio.sleep(0.5)


async def s_invalid_utf8(w, o):
    w.write(hk.frame(1, b"\xff\xfe\xfa"))
    await w.drain()
    await asyncio.sleep(0.5)


async def s_binary_flood(w, o):
    for _ in range(200000):
        w.write(hk.frame(2, b"b" * 8))
    await w.drain()
    await asyncio.sleep(0.5)


async def s_text_flood_slow_consumer(w, o):
    # 200k small text frames at once; consumer reads one per 5 ms
    for _ in range(200000):
        w.write(hk.frame(1, b'{"stream":"x","data":{"k":1}}'))
        if _ % 10000 == 0:
            await w.drain()
    await w.drain()
    await asyncio.sleep(1.0)


async def s_empty_text(w, o):
    w.write(hk.frame(1, b""))
    w.write(hk.frame(1, b"{}"))
    await w.drain()
    await asyncio.sleep(0.3)


async def s_rst(w, o):
    w.write(hk.frame(1, b'{"a":1}'))
    await w.drain()
    sock = w.get_extra_info("socket")
    raw = sock._sock if hasattr(sock, "_sock") else sock
    raw.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
    w.transport.abort()


async def s_fin_midframe(w, o):
    w.write(hk.header_only(1, 100) + b"half")
    await w.drain()
    w.close()
    await asyncio.sleep(0.3)


async def main() -> None:
    print("loop:", type(asyncio.get_running_loop()).__name__)
    await scenario("giant length 2^63-1", s_giant_len)
    await scenario("length cap+1, no payload", s_cap_plus_one_header_only)
    await scenario("exact-cap frame trickled", s_cap_exact_but_slow, receive_n=1)
    await scenario("deflate bomb 50MiB single", s_deflate_bomb_single, deflate=True)
    await scenario("deflate bomb 2000 fragments", s_deflate_bomb_fragmented, deflate=True)
    await scenario("1-byte continuation 3MiB", s_fragments_1byte)
    await scenario("ping flood 500k empty", s_ping_flood, receive_n=1)
    await scenario("ping flood 100k x125B", s_ping_flood_with_payload, receive_n=1)
    await scenario("close, then 20k data frames", s_close_then_data)
    await scenario("10000 close frames", s_close_storm)
    await scenario("close 1001, TCP kept open 12s", s_close_then_keep_open, expect_s=14)
    await scenario("close code 1005 on wire", s_close_bad_code)
    await scenario("close payload 1 byte", s_close_one_byte)
    await scenario("close reason 123 bytes", s_close_big_reason)
    await scenario("reserved bit set", s_reserved_bits)
    await scenario("bad opcode 3", s_bad_opcode)
    await scenario("fragmented ping", s_fragmented_ping)
    await scenario("masked server frame", s_masked_server_frame)
    await scenario("invalid utf8 text", s_invalid_utf8)
    await scenario("binary flood 200k", s_binary_flood, receive_n=1)
    await scenario("text flood 200k slow consumer", s_text_flood_slow_consumer, receive_n=200, consumer_delay=0.005)
    await scenario("empty text frame", s_empty_text, receive_n=2)
    await scenario("RST after one frame", s_rst, receive_n=2)
    await scenario("FIN in mid frame", s_fin_midframe, receive_n=1)
    gc.collect()


if __name__ == "__main__":
    hk.run(main(), selector="selector" in sys.argv)
