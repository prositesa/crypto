import asyncio, signal, threading, time, os, sys, faulthandler
def watchdog():
    time.sleep(12); print("WATCHDOG: hung -> dumping stacks", flush=True); faulthandler.dump_traceback(all_threads=True); os._exit(3)
threading.Thread(target=watchdog, daemon=True).start()
from websockets.asyncio.server import serve
from websockets.asyncio.client import connect
t0 = time.perf_counter()
def log(m): print(f"[{time.perf_counter()-t0:6.2f}s] {m}", flush=True)
variant = sys.argv[1]
async def main():
    async def handler(ws):
        await ws.send("hello")
        try:
            await ws.wait_closed()
        finally:
            log("server handler cleaned up")
    server = await serve(handler, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        ws = await connect(f"ws://127.0.0.1:{port}", ping_interval=None, close_timeout=2 if variant == "short_close_timeout" else 10)
        try:
            await ws.recv()
            log("got hello; waiting")
            await ws.recv()
        except asyncio.CancelledError:
            log("CancelledError in recv")
            raise
        finally:
            log("closing client")
            await ws.close()
            log("client closed")
    finally:
        server.close()
        log("server.close() called")
        await server.wait_closed()
        log("server closed")
threading.Timer(0.6, lambda: signal.raise_signal(signal.SIGINT)).start()
try:
    asyncio.run(main())
except KeyboardInterrupt:
    log("KeyboardInterrupt at caller")
