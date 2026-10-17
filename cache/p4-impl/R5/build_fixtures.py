"""Scratch (P4-R5): trim the techniques klines into the two test fixtures (deterministic gzip)."""
import gzip, io, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / ".cache/p4-design/techniques/raw"
OUT = ROOT / "tests/unit/risk/data"
SYMS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "AVAXUSDT", "XAUUSDT", "TSLAUSDT", "BTCUSD_PERP"]

for iv in ("1h", "1d"):
    doc = {
        "interval": iv,
        "captured_utc": "2026-10-15T05",
        "note": "the newest row of every symbol is the bar that was forming when it was fetched",
        "columns": ["open_ms", "open", "high", "low", "close"],
        "symbols": {},
    }
    for s in SYMS:
        rows = json.loads((RAW / f"kl_{s}_{iv}.json").read_text(encoding="utf-8"))
        doc["symbols"][s] = {
            "source": f".cache/p4-design/techniques/raw/kl_{s}_{iv}.json",
            "endpoint": "/dapi/v1/klines" if s.endswith("_PERP") else "/fapi/v1/klines",
            "rows": [[r[0], r[1], r[2], r[3], r[4]] for r in rows],
        }
    text = json.dumps(doc, separators=(",", ":"), sort_keys=True).encode("ascii")
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0, compresslevel=9) as g:
        g.write(text)
    (OUT / f"klines_{iv}.json.gz").write_bytes(buf.getvalue())
    print(iv, len(text), len(buf.getvalue()))
