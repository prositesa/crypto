"""Does Ctrl+C (SIGINT) wake the Windows Proactor loop while it waits on a socket, and do finally-blocks run?"""
import asyncio, signal, threading, time, sys
from websockets.asyncio.server import serve
from websockets.asyncio.client import connect

events = []
async def main():
    async def handler(ws):
        await ws.send("hello")
        await asyncio.sleep(100)
    async with serve(handler, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        async with connect(f"ws://127.0.0.1:{port}", ping_interval=None) as ws:
            try:
                await ws.recv()
                events.append("got hello; now waiting for a frame that never comes")
                await ws.recv()
            except asyncio.CancelledError:
                events.append("CancelledError inside recv (cleanup runs)")
                raise
            finally:
                events.append("finally of the reader task")

t0 = time.perf_counter()
threading.Timer(0.6, lambda: signal.raise_signal(signal.SIGINT)).start()
try:
    asyncio.run(main())
except KeyboardInterrupt:
    events.append(f"KeyboardInterrupt reached the caller after {time.perf_counter()-t0:.2f}s")
print("\n".join(events))
print("loop:", type(asyncio.new_event_loop()).__name__)
