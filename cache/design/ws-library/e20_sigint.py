"""SIGINT (as delivered to Python's handler) while a websocket is open and the loop is idle, on both loops.
Console Ctrl+C itself cannot be sent safely from this tool shell; signal.raise_signal(SIGINT) exercises the same Python handler."""
import asyncio
import os
import signal
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import ts
from websockets.asyncio.client import connect


async def main():
    async def h(ws):
        await asyncio.sleep(60)

    s, port = await ts.start(h)
    state = {"cleanup_ran": False}
    t0 = time.monotonic()
    threading.Timer(0.5, lambda: signal.raise_signal(signal.SIGINT)).start()      # from another thread, like a console event would be
    try:
        async with connect(f"ws://127.0.0.1:{port}/", compression=None, ping_interval=None, proxy=None) as ws:
            try:
                await ws.recv()
            finally:
                state["cleanup_ran"] = True
    finally:
        s.close()


t = time.monotonic()
try:
    common.run(main, sys.argv[1])
except KeyboardInterrupt:
    print(sys.argv[1], "-> KeyboardInterrupt raised from asyncio.run after", round(time.monotonic() - t, 2), "s; exited cleanly")
