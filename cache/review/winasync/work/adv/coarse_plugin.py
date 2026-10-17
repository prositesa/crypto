"""pytest plugin: quantise every asyncio wait to 15.625 ms *up* (worst case Windows tick) plus a jitter of one tick."""
import asyncio, math, os, random

Q = float(os.environ.get("ADV_Q", "0.015625"))
JIT = float(os.environ.get("ADV_JIT", "1"))
_orig_run = asyncio.run
_rng = random.Random(7)


def run(main, **kw):
    async def wrapper():
        loop = asyncio.get_running_loop()
        sel = loop._selector
        orig = sel.select

        def select(timeout=None):
            if timeout is not None and timeout > 0:
                timeout = math.ceil(timeout / Q) * Q + (_rng.random() * Q * JIT)
            return orig(timeout)

        sel.select = select
        return await main

    return _orig_run(wrapper(), **kw)


asyncio.run = run
