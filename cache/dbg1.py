import asyncio, traceback
import httpx2
from tests.contract.transport.fake_server import LoopbackServer, respond
srv = LoopbackServer(respond()).start()
async def go():
    async with httpx2.AsyncClient(trust_env=False, follow_redirects=False) as c:
        req = c.build_request("GET", srv.origin + "/x", headers=[("User-Agent","a")], extensions={"trace": lambda n,i: print(n)})
        r = await c.send(req, stream=True, follow_redirects=False)
        print(r.status_code)
        async for ch in r.aiter_raw(): print(ch)
        await r.aclose()
try:
    asyncio.run(go())
except Exception:
    traceback.print_exc()
srv.stop()
