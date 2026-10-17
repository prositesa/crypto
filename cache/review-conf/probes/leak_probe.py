"""Independent leak probe: run status through the real adapter+transport (loopback) with ALL logging at DEBUG
and look for the API key id, any signature and the private key bytes in everything that was emitted."""
import io, logging, re, sys, base64, urllib.parse
from tests.unit.ctl.world import world
from trader.adapters.base.transport import TransportKind

buf = io.StringIO()
handler = logging.StreamHandler(buf)
handler.setFormatter(logging.Formatter("%(name)s %(levelname)s %(message)s"))
root = logging.getLogger()
root.setLevel(1)
root.addHandler(handler)
for noisy in ("asyncio",):
    logging.getLogger(noisy).setLevel(1)

for kind in (TransportKind.HTTPX2, TransportKind.STDLIB):
    buf.seek(0); buf.truncate()
    with world(kind=kind) as w:
        s = w.run("exchange", "status", "--symbols", "BTCUSDT")
        # secrets of this run
        api_id = w.api_key_id
        priv = w.vault.fetch("key_binance_read_private")
        raw = priv.reveal()
        forms = {api_id, urllib.parse.quote(api_id)}
        forms |= {base64.b64encode(raw).decode(), raw.hex()}
        everything = buf.getvalue() + s.stdout + s.stderr
        leaks = [f[:8] + "..." for f in forms if f in everything]
        sigs = re.findall(r"signature=([A-Za-z0-9%+/=_-]{20,})", everything)
        print(kind.value, "exit", s.code, "log bytes", len(buf.getvalue()), "| leaks of key id/private key:", leaks, "| signature strings in output/logs:", len(sigs))
        # show distinct logger names that emitted
        names = sorted({line.split(" ", 1)[0] for line in buf.getvalue().splitlines() if line})
        print("   loggers:", names[:12])
