"""Reviewer scratch: hostile response variants against both transports and the adapter."""
import asyncio, socket, threading, sys
from trader.adapters.base.transport import *
from trader.adapters.binance import BinanceAdapter, BinanceReadSettings
from trader_domain.clock import SystemClock

def serve(payload_for_request):
    srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(8)
    port = srv.getsockname()[1]
    def run():
        while True:
            try: c, _ = srv.accept()
            except OSError: return
            try:
                c.settimeout(3)
                data = b""
                while b"\r\n\r\n" not in data:
                    chunk = c.recv(65536)
                    if not chunk: break
                    data += chunk
                c.sendall(payload_for_request(data))
            except Exception: pass
            finally:
                try: c.shutdown(socket.SHUT_RDWR)
                except OSError: pass
                c.close()
    threading.Thread(target=run, daemon=True).start()
    return port, srv

def resp(status_line, headers, body):
    h = "".join(f"{k}: {v}\r\n" for k, v in headers)
    return status_line.encode() + b"\r\n" + h.encode("latin-1") + b"\r\n" + body

CASES = {
 "huge_digit_header_name": lambda d: resp("HTTP/1.1 200 OK", [("Content-Length","28"), ("X-MBX-USED-WEIGHT-"+"9"*5000+"M","1")], b'{"serverTime":1700000000000}'.ljust(28)),
 "huge_digit_header_value": lambda d: resp("HTTP/1.1 200 OK", [("Content-Length","28"), ("X-MBX-USED-WEIGHT-1M","9"*5000)], b'{"serverTime":1700000000000}'.ljust(28)),
 "redirect_with_evil_location": lambda d: resp("HTTP/1.1 302 Found", [("Location","http://evil.example/steal"), ("Content-Length","0")], b""),
 "418_with_bad_retry": lambda d: resp("HTTP/1.1 418 I'm a teapot", [("Retry-After","9"*5000), ("Content-Length","2")], b"{}"),
 "code_huge_int": lambda d: resp("HTTP/1.1 400 Bad", [("Content-Length", str(len(b'{"code":-'+b'9'*4000+b',"msg":"x"}')))], b'{"code":-'+b'9'*4000+b',"msg":"x"}'),
 "200_empty": lambda d: resp("HTTP/1.1 200 OK", [("Content-Length","0")], b""),
 "bad_utf8": lambda d: resp("HTTP/1.1 200 OK", [("Content-Length","4")], b'\xff\xfe{}'),
 "gzip": lambda d: resp("HTTP/1.1 200 OK", [("Content-Length","2"),("Content-Encoding","gzip")], b'{}'),
 "dup_cl": lambda d: resp("HTTP/1.1 200 OK", [("Content-Length","2"),("Content-Length","3")], b'{}x'),
}

async def one(kind, name, fn):
    port, srv = serve(fn)
    origin = f"http://127.0.0.1:{port}"
    s = BinanceReadSettings(futures_origin=origin, sync_clock_on_connect=False, connect_ms=3000, read_ms=3000, total_ms=6000)
    ts = s.transport_settings(allow_plaintext_loopback=True)
    tr = create_transport(kind, ts, SystemClock(), None)
    ad = BinanceAdapter(s, tr, SystemClock())
    try:
        v = await ad.server_time_ms()
        print(f"{kind.value:7} {name:28} -> OK {v}")
    except Exception as e:
        print(f"{kind.value:7} {name:28} -> {type(e).__module__}.{type(e).__name__}: {str(e)[:110]!r}")
    finally:
        await ad.close(); srv.close()

async def main():
    for name, fn in CASES.items():
        for kind in (TransportKind.HTTPX2, TransportKind.STDLIB):
            await one(kind, name, fn)
asyncio.run(main())
