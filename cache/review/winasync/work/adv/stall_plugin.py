"""pytest plugin: block every asyncio.run() event loop for STALL s every PERIOD s (emulates a loaded PC)."""
import asyncio
import os
import time

STALL = float(os.environ.get("ADV_STALL", "0.12"))
PERIOD = float(os.environ.get("ADV_PERIOD", "0.02"))
_orig = asyncio.run


def run(main, **kw):
    async def wrapper():
        loop = asyncio.get_running_loop()

        def stall():
            time.sleep(STALL)
            loop.call_later(PERIOD, stall)

        loop.call_later(PERIOD, stall)
        return await main

    return _orig(wrapper(), **kw)


asyncio.run = run
