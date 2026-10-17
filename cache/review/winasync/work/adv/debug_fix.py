import asyncio, logging
from adv.common import *
from websockets.asyncio.client import connect
records = []
class H(logging.Handler):
    def emit(self, r): records.append(r.name)
root = logging.getLogger(); root.setLevel(logging.DEBUG); root.addHandler(H())
pinned = logging.getLogger("trader.ws_library"); pinned.setLevel(logging.INFO)
async def main():
    server = ScriptedWsServer(); await server.start()
    ws = await connect(server.origin + "/public/stream", proxy=None, logger=pinned)
    await ws.send("x"); await ws.close()
    await server.stop()
asyncio.run(main())
print("client-side records with pinned logger:", [n for n in records if n.startswith(("websockets.client", "trader.ws_library"))])
