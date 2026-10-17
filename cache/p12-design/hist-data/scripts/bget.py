"""Public Binance GETs (no key) for the Phase 12 data study, paced to <= 20 requests per minute.

Usage: python -I bget.py <out_dir> <name>=<url> [<name>=<url> ...]
Prints status, the used-weight header and the body size; saves each body as <out_dir>/<name>.json.
"""

import json
import sys
import time
import urllib.error
import urllib.request

MIN_GAP_S = 3.0


def main() -> None:
    out = sys.argv[1]
    last = 0.0
    for arg in sys.argv[2:]:
        name, url = arg.split("=", 1)
        gap = MIN_GAP_S - (time.monotonic() - last)
        if gap > 0:
            time.sleep(gap)
        last = time.monotonic()
        req = urllib.request.Request(url, headers={"User-Agent": "p12-data-study/1"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310
                body = r.read()
                used = r.headers.get("X-MBX-USED-WEIGHT-1M") or r.headers.get("X-MBX-USED-WEIGHT-1m")
                status = r.status
        except urllib.error.HTTPError as exc:
            print(f"{name}: HTTP {exc.code} {exc.read()[:200]!r}")
            if exc.code in (418, 429):
                print("rate limited: stopping")
                return
            continue
        with open(f"{out}/{name}.json", "wb") as f:
            f.write(body)
        print(f"{name}: {status} used-weight-1m={used} bytes={len(body)}")


if __name__ == "__main__":
    main()
