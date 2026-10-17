"""Measure when the newest 5m row of /futures/data endpoints appears (publication lag), weight 0.

Polls openInterestHist, takerlongshortRatio and basis (BTCUSDT, 5m, limit 1) every POLL_S seconds
for DURATION_S, logs (local_ms, server Date header, newest timestamp) per endpoint, and prints,
for each new row, the first local time it was seen minus (timestamp + 300 s).
At most 3 requests per poll; 3 * (360/20) = 54 requests in 6 minutes (9 per minute).
Local clock offset to Binance is measured with /fapi/v1/time at start and end.
"""

import email.utils
import json
import sys
import time
import urllib.request

F = "https://fapi.binance.com"
EPS = {
    "oi": "/futures/data/openInterestHist?symbol=BTCUSDT&period=5m&limit=1",
    "taker": "/futures/data/takerlongshortRatio?symbol=BTCUSDT&period=5m&limit=1",
    "basis": "/futures/data/basis?pair=BTCUSDT&contractType=PERPETUAL&period=5m&limit=1",
}
POLL_S = 20.0
DURATION_S = float(sys.argv[2]) if len(sys.argv) > 2 else 420.0


def get(path: str) -> tuple[object, str]:
    req = urllib.request.Request(F + path, headers={"User-Agent": "p12-data-study/1"})
    with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310
        return json.loads(r.read()), r.headers.get("Date", "")


def offset_ms() -> float:
    t0 = time.time() * 1000
    body, _ = get("/fapi/v1/time")
    t1 = time.time() * 1000
    return body["serverTime"] - (t0 + t1) / 2  # server minus local


def main() -> None:
    out = sys.argv[1]
    log = []
    off0 = offset_ms()
    first_seen: dict[tuple[str, int], float] = {}
    end = time.monotonic() + DURATION_S
    while time.monotonic() < end:
        for name, path in EPS.items():
            body, date = get(path)
            local = time.time() * 1000 + off0  # in server time
            ts = int(body[-1]["timestamp"]) if isinstance(body, list) and body else -1
            log.append({"ep": name, "t_server_est": local, "date": date, "newest": ts})
            first_seen.setdefault((name, ts), local)
        time.sleep(POLL_S)
    off1 = offset_ms()
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"offset_start_ms": off0, "offset_end_ms": off1, "log": log}, f)
    print(f"clock offset server-local: start {off0:.0f} ms, end {off1:.0f} ms")
    for (name, ts), seen in sorted(first_seen.items()):
        print(f"{name}: row {ts} first seen at timestamp+{(seen - ts) / 1000:.1f} s "
              f"(= period end + {(seen - ts - 300000) / 1000:.1f} s)")
    _ = email.utils


if __name__ == "__main__":
    main()
