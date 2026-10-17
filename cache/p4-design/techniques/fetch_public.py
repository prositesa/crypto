"""Scratch (Phase 4 design, techniques investigator): public Binance GET reads, no key.

Paces at one request every 2.2 s (at most 28 per minute) and stops at 30 requests in total.
Weights (DOC): exchangeInfo 1, klines limit 100-499 = 2. Saves raw JSON next to this file.
"""

import json
import sys
import time
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent / "raw"
OUT.mkdir(exist_ok=True)
MAX_REQUESTS = 30
_count = 0
_weight_headers: list[str] = []


def get(url: str, name: str) -> object:
    global _count
    if _count >= MAX_REQUESTS:
        raise SystemExit("request budget reached")
    _count += 1
    req = urllib.request.Request(url, headers={"User-Agent": "p4-design-scratch"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = resp.read()
        used = resp.headers.get("X-MBX-USED-WEIGHT-1M") or resp.headers.get("x-mbx-used-weight-1m")
        _weight_headers.append(f"{name}: used-weight-1m={used}")
    (OUT / f"{name}.json").write_bytes(body)
    time.sleep(2.2)
    return json.loads(body)


def main() -> None:
    step = sys.argv[1]
    if step == "info":
        get("https://fapi.binance.com/fapi/v1/exchangeInfo", "fapi_exchangeInfo")
    elif step == "klines":
        jobs = [
            ("fapi", s, iv)
            for s in sys.argv[2].split(",")
            for iv in sys.argv[3].split(",")
        ]
        for host, sym, iv in jobs:
            base = "https://fapi.binance.com/fapi/v1/klines" if host == "fapi" else ""
            if sym.endswith("_PERP"):
                base = "https://dapi.binance.com/dapi/v1/klines"
            get(f"{base}?symbol={sym}&interval={iv}&limit=499", f"kl_{sym}_{iv}")
    print(f"requests={_count}")
    print("\n".join(_weight_headers))


if __name__ == "__main__":
    main()
