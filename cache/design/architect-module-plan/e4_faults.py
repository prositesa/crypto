"""What a websockets 17.2 client sees for each loopback fault we want in the test-suite (no network)."""
import asyncio, struct, time, gc
from websockets.asyncio.server import serve
from websockets.asyncio.client import connect
from websockets.frames import Frame, Opcode
from websockets import exceptions as ex

def describe(e):
    if isinstance(e, ex.ConnectionClosed):
        return f"{type(e).__name__}(rcvd={e.rcvd and (e.rcvd.code, e.rcvd.reason)}, sent={e.sent and (e.sent.code, e.sent.reason)})"
    return f"{type(e).__name__}: {str(e)[:70]}"

async def scenario(name, handler, *, recv_n=5, **client_kwargs):
    t0 = time.perf_counter()
    async with serve(handler, "127.0.0.1", 0, ping_interval=None) as server:
        port = server.sockets[0].getsockname()[1]
        got = []
        err = None
        ws = await connect(f"ws://127.0.0.1:{port}", **{"ping_interval": None, **client_kwargs})
        try:
            for _ in range(recv_n):
                got.append(await asyncio.wait_for(ws.recv(), 5))
        except Exception as e:  # noqa
            err = e
        finally:
            await ws.close()
        dt = time.perf_counter() - t0
        print(f"{name:42s} got {len(got):2d} frames; {describe(err) if err else 'no error'}; closecode={ws.close_code}; {dt*1000:.0f} ms")

async def h_abort(ws):
    await ws.send("one"); await ws.send("two")
    ws.transport.abort()

async def h_midframe(ws):
    await ws.send("one")
    frame = Frame(Opcode.TEXT, b"x" * 1000).serialize(mask=False)
    ws.transport.write(frame[:300])      # a partial frame, then the TCP connection dies
    await asyncio.sleep(0.05)
    ws.transport.abort()

async def h_close_1001(ws):
    await ws.send("one"); await ws.close(1001, "going away")

async def h_close_1012(ws):
    await ws.send("one"); await ws.close(1012, "service restart")

async def h_bad_utf8(ws):
    await ws.send("one")
    ws.transport.write(Frame(Opcode.TEXT, b"\xff\xfe\xfa").serialize(mask=False))
    await asyncio.sleep(0.3)

async def h_too_big(ws):
    await ws.send("one")
    await ws.send("y" * 5000)
    await asyncio.sleep(0.3)

async def h_malformed_json_text(ws):
    await ws.send("one"); await ws.send("{not json"); await ws.send('{"ok":1}')
    await asyncio.sleep(0.3)

async def h_silent(ws):
    await ws.send("one")
    ws.transport.pause_reading()        # the server stops reading: pings are never answered
    await asyncio.sleep(3)

async def h_binary(ws):
    await ws.send(b"\x01\x02"); await ws.send("two"); await asyncio.sleep(0.3)

async def main():
    await scenario("abrupt TCP close, no close frame", h_abort)
    await scenario("TCP dies in the middle of a frame", h_midframe)
    await scenario("close frame 1001 going away", h_close_1001)
    await scenario("close frame 1012 service restart", h_close_1012)
    await scenario("invalid UTF-8 in a text frame", h_bad_utf8)
    await scenario("frame bigger than max_size", h_too_big, max_size=1024)
    await scenario("malformed JSON is still a text frame", h_malformed_json_text, recv_n=3)
    await scenario("binary frame from the server", h_binary, recv_n=2)
    await scenario("peer stops answering pings", h_silent, recv_n=3, ping_interval=0.2, ping_timeout=0.4)
    gc.collect()
asyncio.run(main())
