import asyncio
from adv.common import *
from websockets.asyncio.client import connect

async def main():
    raw = AdvRaw(lambda c, s: rst_close(c), handshake=False)
    try:
        await connect(raw.origin + "/x", proxy=None, open_timeout=3)
    except BaseException as exc:
        e = exc; depth = 0
        while e is not None and depth < 6:
            print("  " * depth, type(e).__module__ + "." + type(e).__name__, "|", str(e)[:100], "| cause:", type(e.__cause__).__name__, "| context:", type(e.__context__).__name__)
            e = e.__cause__ or e.__context__; depth += 1
    raw.join()
asyncio.run(main())
