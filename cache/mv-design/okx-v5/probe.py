"""Six keyless public GETs to OKX v5 (2026-10-16), saved under ./live/ with headers and timing.

Run: python -I probe.py <outdir>
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

BASE = "https://openapi.okx.com"
CALLS = [
    ("time", "/api/v5/public/time"),
    ("instruments_swap", "/api/v5/public/instruments?instType=SWAP"),
    ("funding_any", "/api/v5/public/funding-rate?instId=ANY"),
    ("tiers_btc_iso", "/api/v5/public/position-tiers?instType=SWAP&tdMode=isolated&instFamily=BTC-USDT"),
    ("tickers_swap", "/api/v5/market/tickers?instType=SWAP"),
    ("pricelimit_btc", "/api/v5/public/price-limit?instId=BTC-USDT-SWAP"),
]


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    log = []
    for name, path in CALLS:
        req = urllib.request.Request(BASE + path, headers={"User-Agent": "trader-research/0.1 (keyless docs check)"})
        t0_local_ms = time.time() * 1000
        p0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=20) as r:
            body = r.read()
            hdr = dict(r.headers.items())
            status = r.status
        rtt_ms = (time.perf_counter() - p0) * 1000
        t1_local_ms = time.time() * 1000
        (out / f"{name}.json").write_bytes(body)
        rec = {"name": name, "url": BASE + path, "status": status, "rtt_ms": round(rtt_ms, 1),
               "bytes": len(body), "local_send_ms": round(t0_local_ms), "local_recv_ms": round(t1_local_ms),
               "headers": hdr}
        if name == "time":
            ts = int(json.loads(body)["data"][0]["ts"])
            mid = (t0_local_ms + t1_local_ms) / 2
            rec["server_ts"] = ts
            rec["offset_server_minus_local_ms"] = round(ts - mid, 1)
        log.append(rec)
        time.sleep(1.0)
    (out / "probe-log.json").write_text(json.dumps(log, indent=1), encoding="utf-8")
    for r in log:
        print(r["name"], r["status"], r["rtt_ms"], "ms", r["bytes"], "B", r.get("offset_server_minus_local_ms", ""))


if __name__ == "__main__":
    main()
