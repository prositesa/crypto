"""Separate-process server: blasts TOTAL messages of SIZE bytes as fast as the socket allows.
Prints one JSON line per event on stdout. argv: TOTAL SIZE PING_AT_S"""
import asyncio, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from websockets.asyncio.server import serve
import common
TLS = os.environ.get('TLS') == '1'

TOTAL, SIZE, PING_AT = int(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3])

def emit(**kw):
    print(json.dumps(kw), flush=True)

async def handler(ws):
    t0 = time.monotonic()
    state = {"sent": 0, "done": False}
    async def reporter():
        last = -1
        while not state["done"]:
            await asyncio.sleep(0.5)
            if state["sent"] != last:
                emit(ev="progress", wall=time.time(), t=round(time.monotonic() - t0, 2), sent=state["sent"], mb=round(state["sent"] * SIZE / 1e6, 1))
                last = state["sent"]
    async def pinger():
        await asyncio.sleep(PING_AT)
        try:
            fut = await ws.ping(b"srvping")
            t1 = time.monotonic()
            lat = await fut
            emit(ev="pong", sent_at=round(t1 - t0, 2), answered_at=round(time.monotonic() - t0, 2), latency_s=round(lat, 3))
        except Exception as e:
            emit(ev="ping_failed", exc=type(e).__name__, at=round(time.monotonic() - t0, 2))
    rt, pt = asyncio.create_task(reporter()), asyncio.create_task(pinger())
    body = b"y" * (SIZE - 20)
    try:
        for i in range(TOTAL):
            await ws.send(b"%019d " % i + body, text=True)
            state["sent"] = i + 1
        emit(ev="all_sent", t=round(time.monotonic() - t0, 2))
        await ws.close()
    except Exception as e:
        emit(ev="send_failed", exc=type(e).__name__, rcvd=str(getattr(e, "rcvd", None)), sent=state["sent"], at=round(time.monotonic() - t0, 2))
    finally:
        state["done"] = True
        rt.cancel(); pt.cancel()
        emit(ev="closed", close_code=ws.close_code, t=round(time.monotonic() - t0, 2))

async def main():
    async with serve(handler, "127.0.0.1", 0, compression=None, ping_interval=None, max_queue=16, max_size=None, ssl=(common.server_ctx() if TLS else None)) as server:
        emit(ev="port", port=server.sockets[0].getsockname()[1])
        await asyncio.sleep(120)

asyncio.run(main())
