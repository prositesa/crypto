"""H6 live probe: weights from X-MBX-USED-WEIGHT-1M deltas. Public GET only, REST only, no WebSocket.

Run as:  python -I -X utf8 live_raw.py <plan>   (plan: a, b or c)
Limits (standing laws): at most 60 requests and 600 weight in any minute; stop on 418/429.
The plan is aligned to the start of a UTC minute so the first call is the first of its minute.
"""

import json
import sys
import time
import urllib.error
import urllib.request

FAPI = "https://fapi.binance.com"
DAPI = "https://dapi.binance.com"
UA = "trader-desktop-h6-audit/1.0"
HEADER = "x-mbx-used-weight-1m"

PLANS = {
    "a": [
        ("fapi time", FAPI, "/fapi/v1/time", {}, 1),
        ("fapi klines BTCUSDT 1m limit=499", FAPI, "/fapi/v1/klines", {"symbol": "BTCUSDT", "interval": "1m", "limit": "499"}, 2),
        ("dapi klines BTCUSD_PERP 1m limit=499", DAPI, "/dapi/v1/klines", {"symbol": "BTCUSD_PERP", "interval": "1m", "limit": "499"}, 2),
        ("fapi klines limit=99", FAPI, "/fapi/v1/klines", {"symbol": "BTCUSDT", "interval": "1m", "limit": "99"}, 1),
        ("fapi klines limit=100", FAPI, "/fapi/v1/klines", {"symbol": "BTCUSDT", "interval": "1m", "limit": "100"}, 2),
        ("fapi klines limit=101", FAPI, "/fapi/v1/klines", {"symbol": "BTCUSDT", "interval": "1m", "limit": "101"}, 2),
        ("fapi time", FAPI, "/fapi/v1/time", {}, 1),
        ("fapi depth BTCUSDT limit=5", FAPI, "/fapi/v1/depth", {"symbol": "BTCUSDT", "limit": "5"}, 2),
        ("fapi depth BTCUSDT limit=100", FAPI, "/fapi/v1/depth", {"symbol": "BTCUSDT", "limit": "100"}, 5),
        ("fapi depth BTCUSDT limit=500", FAPI, "/fapi/v1/depth", {"symbol": "BTCUSDT", "limit": "500"}, 10),
        ("fapi depth BTCUSDT limit=1000", FAPI, "/fapi/v1/depth", {"symbol": "BTCUSDT", "limit": "1000"}, 20),
        ("fapi time", FAPI, "/fapi/v1/time", {}, 1),
    ],
    "b": [
        ("fapi time", FAPI, "/fapi/v1/time", {}, 1),
        ("dapi depth BTCUSD_PERP limit=5", DAPI, "/dapi/v1/depth", {"symbol": "BTCUSD_PERP", "limit": "5"}, 2),
        ("dapi depth BTCUSD_PERP limit=100", DAPI, "/dapi/v1/depth", {"symbol": "BTCUSD_PERP", "limit": "100"}, 5),
        ("dapi depth BTCUSD_PERP limit=1000", DAPI, "/dapi/v1/depth", {"symbol": "BTCUSD_PERP", "limit": "1000"}, 20),
        ("fapi time", FAPI, "/fapi/v1/time", {}, 1),
        ("fapi bookTicker (all)", FAPI, "/fapi/v1/ticker/bookTicker", {}, 5),
        ("fapi time (does the next reading include the bookTicker?)", FAPI, "/fapi/v1/time", {}, 1),
        ("dapi bookTicker (all)", DAPI, "/dapi/v1/ticker/bookTicker", {}, 5),
        ("fapi time (does the next reading include the dapi bookTicker?)", FAPI, "/fapi/v1/time", {}, 1),
        ("fapi premiumIndex (all)", FAPI, "/fapi/v1/premiumIndex", {}, 10),
        ("dapi premiumIndex (all)", DAPI, "/dapi/v1/premiumIndex", {}, 10),
        ("fapi tradingSchedule", FAPI, "/fapi/v1/tradingSchedule", {}, 5),
        ("fapi time", FAPI, "/fapi/v1/time", {}, 1),
    ],
    "c": [
        ("fapi time", FAPI, "/fapi/v1/time", {}, 1),
        ("fapi klines BTCUSDT 1h limit=499", FAPI, "/fapi/v1/klines", {"symbol": "BTCUSDT", "interval": "1h", "limit": "499"}, 2),
        ("dapi klines BTCUSD_PERP 1h limit=499", DAPI, "/dapi/v1/klines", {"symbol": "BTCUSD_PERP", "interval": "1h", "limit": "499"}, 2),
        ("fapi klines XAUUSDT 15m limit=499 endTime=past", FAPI, "/fapi/v1/klines", {"symbol": "XAUUSDT", "interval": "15m", "limit": "499", "endTime": "1791619199999"}, 2),
        ("fapi klines limit=499 (again)", FAPI, "/fapi/v1/klines", {"symbol": "BTCUSDT", "interval": "5m", "limit": "499"}, 2),
        ("fapi klines limit=500", FAPI, "/fapi/v1/klines", {"symbol": "BTCUSDT", "interval": "1m", "limit": "500"}, 5),
        ("fapi klines limit=1000", FAPI, "/fapi/v1/klines", {"symbol": "BTCUSDT", "interval": "1m", "limit": "1000"}, 5),
        ("fapi time", FAPI, "/fapi/v1/time", {}, 1),
        ("fapi exchangeInfo", FAPI, "/fapi/v1/exchangeInfo", {}, 1),
        ("dapi exchangeInfo", DAPI, "/dapi/v1/exchangeInfo", {}, 1),
        ("fapi time", FAPI, "/fapi/v1/time", {}, 1),
    ],
}


def get(base: str, path: str, params: dict[str, str]) -> tuple[int, dict[str, str], int, float]:
    query = "&".join(f"{k}={v}" for k, v in params.items())
    url = f"{base}{path}" + (f"?{query}" if query else "")
    request = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=15) as response:  # noqa: S310
            body = response.read()
            return response.status, {k.lower(): v for k, v in response.headers.items()}, len(body), time.monotonic() - started
    except urllib.error.HTTPError as error:
        body = error.read()
        return error.code, {k.lower(): v for k, v in error.headers.items()}, len(body), time.monotonic() - started


def main() -> None:
    plan = PLANS[sys.argv[1]]
    # align to second 2 of the next UTC minute
    now = time.time()
    wait = 60 - (now % 60) + 2
    print(f"waiting {wait:.1f}s for the next UTC minute", flush=True)
    time.sleep(wait)
    minute = int(time.time() // 60)
    previous: int | None = None
    total_expected = 0
    for label, base, path, params, expected in plan:
        if int(time.time() // 60) != minute:
            print("MINUTE ROLLED OVER: readings after this line are not comparable", flush=True)
            minute = int(time.time() // 60)
            previous = None
        status, headers, size, elapsed = get(base, path, params)
        reading = headers.get(HEADER)
        used = int(reading) if reading is not None and reading.isdigit() else None
        delta = None if used is None or previous is None else used - previous
        total_expected += expected
        stamp = time.strftime("%H:%M:%S", time.gmtime())
        print(
            f"{stamp}Z status={status} header={used} delta={delta} expected={expected} "
            f"bytes={size} rtt={elapsed:.3f}s retry-after={headers.get('retry-after')}  {label}",
            flush=True,
        )
        if status in (418, 429):
            print("STOP: rate limit answer", status, flush=True)
            return
        if used is not None:
            previous = used
        time.sleep(0.4)
    print(f"sum of expected weights in the plan: {total_expected}")


main()
