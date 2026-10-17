import asyncio, sys
exec(open('.cache/review-safety/e2_hostile.py', encoding='utf-8').read().split("CASES = {")[0])
body418 = b'{"code":-1003,"msg":"banned","x":1e9999999999999999999999}'
hits = []
def handler(d):
    hits.append(1)
    return resp("HTTP/1.1 418 I'm a teapot", [("Retry-After","600"),("Content-Length",str(len(body418)))], body418)

async def main():
    port, srv = serve(handler)
    origin = f"http://127.0.0.1:{port}"
    s = BinanceReadSettings(futures_origin=origin, sync_clock_on_connect=False, connect_ms=3000, read_ms=3000, total_ms=6000)
    tr = create_transport(TransportKind.STDLIB, s.transport_settings(allow_plaintext_loopback=True), SystemClock(), None)
    ad = BinanceAdapter(s, tr, SystemClock())
    for i in range(3):
        try: await ad.server_time_ms()
        except Exception as e: print(i, "->", type(e).__module__ + "." + type(e).__name__, "|", str(e)[:80])
    print("requests that reached the server:", len(hits), "(a 418 with Retry-After 600 should stop all further requests after the first)")
    snap = ad.budget_snapshots()
    print("futures banned_until:", snap[list(snap)[0]].banned_until_mono_ns)
    await ad.close(); srv.close()
asyncio.run(main())

# control: same 418 without the hostile number
body418 = b'{"code":-1003,"msg":"banned"}'
hits.clear()
asyncio.run(main())
