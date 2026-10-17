import asyncio, sys
exec(open('.cache/review-safety/e2_hostile.py', encoding='utf-8').read().split("CASES = {")[0])
from trader.adapters.base.transport import HttpRequest, Deadlines, HttpMethod
seen = []
def handler(d):
    seen.append(d.split(b"\r\n", 1)[0])
    return resp("HTTP/1.1 200 OK", [("Content-Length", "2")], b"{}")

async def main():
    port, srv = serve(handler)
    origin = f"http://127.0.0.1:{port}"
    s = BinanceReadSettings(futures_origin=origin, sync_clock_on_connect=False)
    ts = s.transport_settings(allow_plaintext_loopback=True)
    for kind in (TransportKind.HTTPX2, TransportKind.STDLIB):
        tr = create_transport(kind, ts, SystemClock(), None)
        # forge: bypass validation and pretend the method is POST / DELETE
        for forged in ("POST", "DELETE", "PUT"):
            req = HttpRequest.model_construct(origin=origin, path="/fapi/v1/order", query=(), headers=(), method=forged, max_response_bytes=None)
            try:
                await tr.send(req, Deadlines(connect_ms=2000, write_ms=2000, read_ms=2000, total_ms=4000))
            except Exception as e:
                print(kind.value, forged, "raised", type(e).__name__, str(e)[:80])
        await tr.aclose()
    print("request lines the server saw:", seen)
    srv.close()
asyncio.run(main())
