"""Scratch (H7, M§13): are the REST bars of 3m/5m/15m/30m/4h/1d aligned to UTC epoch multiples?

Public GET only, no key. 3 symbols x 6 intervals = 18 requests of limit 5 (weight 1 each), paced
at one request per 0.5 s (about 120/min is NOT used: 2 per second would be 120, so 0.5 s gives 2/s...
the pacing below is 1.2 s per request = 50 a minute, under the 60 a minute limit).
"""

import json
import sys
import time
import urllib.request

HOSTS = {
    "fapi": "https://fapi.binance.com/fapi/v1/klines",
    "dapi": "https://dapi.binance.com/dapi/v1/klines",
}
CASES = (("fapi", "BTCUSDT"), ("fapi", "XAUUSDT"), ("dapi", "BTCUSD_PERP"))
INTERVALS = {"3m": 3, "5m": 5, "15m": 15, "30m": 30, "4h": 240, "1d": 1440}
MINUTE_MS = 60_000
PACE_S = 1.2

for host, symbol in CASES:
    for interval, minutes in INTERVALS.items():
        url = f"{HOSTS[host]}?symbol={symbol}&interval={interval}&limit=5"
        with urllib.request.urlopen(url, timeout=20) as answer:  # noqa: S310 - public GET
            rows = json.loads(answer.read())
        step = minutes * MINUTE_MS
        offsets = {row[0] % step for row in rows}
        spans = {row[6] - row[0] + 1 for row in rows}
        contiguous = all(rows[i + 1][0] - rows[i][0] == step for i in range(len(rows) - 1))
        print(
            f"{host} {symbol:12s} {interval:4s} bars {len(rows)} open%step {sorted(offsets)} "
            f"span_ms {sorted(spans)} contiguous {contiguous} first_open {rows[0][0]}"
        )
        sys.stdout.flush()
        time.sleep(PACE_S)
