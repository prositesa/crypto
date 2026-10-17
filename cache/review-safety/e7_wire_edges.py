import asyncio, sys
exec(open('.cache/review-safety/e2_hostile.py', encoding='utf-8').read().split("CASES = {")[0])
from trader.adapters.base.transport import HttpRequest, Deadlines

CASES = {
 "cl_5000_digits": lambda d: resp("HTTP/1.1 200 OK", [("Content-Length","9"*5000)], b"{}"),
 "cl_negative": lambda d: resp("HTTP/1.1 200 OK", [("Content-Length","-1")], b"{}"),
 "cl_plus": lambda d: resp("HTTP/1.1 200 OK", [("Content-Length","+2")], b"{}"),
 "cl_arabic_digit": lambda d: resp("HTTP/1.1 200 OK", [("Content-Length","٢")], b"{}"),
 "chunked_bad_size": lambda d: b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nZZZ\r\n{}\r\n0\r\n\r\n",
 "chunked_huge_size": lambda d: b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n" + b"F"*5000 + b"\r\n{}\r\n0\r\n\r\n",
 "te_chunked_plus_cl": lambda d: b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nContent-Length: 2\r\n\r\n2\r\n{}\r\n0\r\n\r\n",
 "te_gzip_chunked": lambda d: b"HTTP/1.1 200 OK\r\nTransfer-Encoding: gzip, chunked\r\n\r\n2\r\n{}\r\n0\r\n\r\n",
 "status_999": lambda d: resp("HTTP/1.1 999 Weird", [("Content-Length","2")], b"{}"),
 "status_099": lambda d: resp("HTTP/1.1 099 Weird", [("Content-Length","2")], b"{}"),
 "http09": lambda d: b'{"serverTime":1}',
 "http2_preface": lambda d: b"HTTP/2.0 200 OK\r\nContent-Length: 2\r\n\r\n{}",
 "100_continue_then_200": lambda d: b"HTTP/1.1 100 Continue\r\n\r\nHTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}",
 "extra_bytes_after_body": lambda d: resp("HTTP/1.1 200 OK", [("Content-Length","2")], b"{}" + b"X"*1000),
 "lf_only_lines": lambda d: b"HTTP/1.1 200 OK\nContent-Length: 2\n\n{}",
 "header_with_nul": lambda d: b"HTTP/1.1 200 OK\r\nX-A: a\x00b\r\nContent-Length: 2\r\n\r\n{}",
 "obs_fold": lambda d: b"HTTP/1.1 200 OK\r\nX-A: a\r\n  folded\r\nContent-Length: 2\r\n\r\n{}",
 "set_cookie_and_location": lambda d: resp("HTTP/1.1 200 OK", [("Set-Cookie","a=b"),("Location","http://evil/"),("Content-Length","2")], b"{}"),
}

async def one(kind, name, fn):
    port, srv = serve(fn)
    origin = f"http://127.0.0.1:{port}"
    ts = BinanceReadSettings(futures_origin=origin).transport_settings(allow_plaintext_loopback=True)
    tr = create_transport(kind, ts, SystemClock(), None)
    try:
        r = await tr.send(HttpRequest(origin=origin, path="/fapi/v1/time"), Deadlines(connect_ms=2000, write_ms=2000, read_ms=2000, total_ms=4000))
        return f"RESPONSE {r.status} body={r.body[:12]!r}"
    except Exception as e:
        return f"{type(e).__name__}: {str(e)[:90]}"
    finally:
        await tr.aclose(); srv.close()

async def main():
    for name, fn in CASES.items():
        a = await one(TransportKind.HTTPX2, name, fn)
        b = await one(TransportKind.STDLIB, name, fn)
        flag = "" if a.split(":")[0].split()[0] == b.split(":")[0].split()[0] else "   <-- DIFFER"
        print(f"{name:26} httpx2: {a}\n{'':26} stdlib: {b}{flag}")
asyncio.run(main())
