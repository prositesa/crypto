"""Reviewer scratch: do signed URL / key leak into any log record (all loggers, DEBUG)?"""
import asyncio, io, logging, sys, threading, http.server, socketserver
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from trader.adapters.base.transport import *
from trader.adapters.base.transport.signing import Ed25519SigningKey
from trader_domain.clock import SystemClock

API_KEY = "APIKEYCANARY" + "A1b2C3d4E5f6G7h8I9j0" * 3  # 72 chars
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = b'{"ok":1}'
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *a): pass

srv = socketserver.TCPServer(("127.0.0.1", 0), H)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()

class TS:
    def signing_timestamp_ms(self): return 1_700_000_000_000

async def main(kind):
    buf = io.StringIO()
    h = logging.StreamHandler(buf)
    h.setLevel(logging.DEBUG)
    root = logging.getLogger()
    root.setLevel(1)
    root.addHandler(h)
    origin = f"http://127.0.0.1:{port}"
    settings = TransportSettings(allowed_origins=frozenset({origin}), max_response_bytes=1_000_000,
                                 max_concurrent_requests=2, allow_plaintext_loopback=True)
    scrubber = PatternScrubber(secrets=[API_KEY])
    tr = create_transport(kind, settings, SystemClock(), scrubber)
    signer = RequestSigner(Ed25519SigningKey(Ed25519PrivateKey.generate()), Secret(API_KEY), TS(), 5000)
    req = HttpRequest(origin=origin, path="/fapi/v3/account", query=(("symbol","BTCUSDT"),))
    signed = signer.sign(req)
    sig = [v for n,v in signed.query if n=="signature"][0].reveal()
    resp = await tr.send(signed, Deadlines(connect_ms=2000, write_ms=2000, read_ms=2000, total_ms=5000))
    await tr.aclose()
    root.removeHandler(h)
    out = buf.getvalue()
    print(kind, "status", resp.status, "log bytes", len(out))
    for needle, name in ((API_KEY, "api key"), (sig, "signature raw"), ("signature=", "signature=")):
        print("  contains", name, needle in out)
    from urllib.parse import quote
    print("  contains sig pct", quote(sig, safe="") in out)
    print(out[:1500])

for k in (TransportKind.HTTPX2, TransportKind.STDLIB):
    asyncio.run(main(k))
