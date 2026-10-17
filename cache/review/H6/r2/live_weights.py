"""H6 r2 live probe: request weights read from X-MBX-USED-WEIGHT-1M. Public GET only, REST only.

Run: python -I -X utf8 live_weights.py
Laws: at most 60 requests in total (hard stop), at most 600 weight in any minute (each minute of
this plan is below 80), stop at once on 418 or 429, no key, no signature, no WebSocket.

Each minute starts at second 1 of a new UTC minute, so the FIRST call of the minute is a clean
first-call-of-the-minute reading (header == its own weight, unless another client on this IP
already spent weight in that minute; that case is printed as POLLUTED). The other calls are read
as deltas of the shared counter; a `time` call (weight 1) after an endpoint whose header is
documented as unreliable (bookTicker) shows whether the counter included it.
"""

import time
import urllib.error
import urllib.request

FAPI = "https://fapi.binance.com"
DAPI = "https://dapi.binance.com"
UA = "trader-desktop-h6-audit/1.0"
HEADER = "x-mbx-used-weight-1m"
MAX_REQUESTS = 60
GAP_S = 0.35

T = ("fapi time", FAPI, "/fapi/v1/time", {}, 1)


def kl(base: str, prefix: str, symbol: str, limit: int, expected: int, interval: str = "1m") -> tuple:
    return (
        f"{'fapi' if base == FAPI else 'dapi'} klines {symbol} {interval} limit={limit}",
        base,
        f"/{prefix}/v1/klines",
        {"symbol": symbol, "interval": interval, "limit": str(limit)},
        expected,
    )


def dp(base: str, prefix: str, symbol: str, limit: int, expected: int) -> tuple:
    return (
        f"{'fapi' if base == FAPI else 'dapi'} depth {symbol} limit={limit}",
        base,
        f"/{prefix}/v1/depth",
        {"symbol": symbol, "limit": str(limit)},
        expected,
    )


# expected = the weight the CODE charges (market_endpoints.py / candles.kline_weight)
MINUTES = [
    [  # minute 1: fapi, first call klines 499
        kl(FAPI, "fapi", "BTCUSDT", 499, 2),
        T,
        kl(FAPI, "fapi", "BTCUSDT", 99, 1),
        kl(FAPI, "fapi", "BTCUSDT", 100, 2),
        kl(FAPI, "fapi", "BTCUSDT", 500, 5),
        kl(FAPI, "fapi", "BTCUSDT", 1000, 5),
        dp(FAPI, "fapi", "BTCUSDT", 5, 2),
        dp(FAPI, "fapi", "BTCUSDT", 100, 5),
        dp(FAPI, "fapi", "BTCUSDT", 500, 10),
        dp(FAPI, "fapi", "BTCUSDT", 1000, 20),
        T,
    ],
    [  # minute 2: dapi, first call klines 499
        kl(DAPI, "dapi", "BTCUSD_PERP", 499, 2),
        T,
        kl(DAPI, "dapi", "BTCUSD_PERP", 100, 2),
        dp(DAPI, "dapi", "BTCUSD_PERP", 5, 2),
        dp(DAPI, "dapi", "BTCUSD_PERP", 100, 5),
        dp(DAPI, "dapi", "BTCUSD_PERP", 500, 10),
        dp(DAPI, "dapi", "BTCUSD_PERP", 1000, 20),
        T,
    ],
    [  # minute 3: first call fapi depth 1000
        dp(FAPI, "fapi", "BTCUSDT", 1000, 20),
        ("fapi premiumIndex (all)", FAPI, "/fapi/v1/premiumIndex", {}, 10),
        ("fapi bookTicker (all)", FAPI, "/fapi/v1/ticker/bookTicker", {}, 5),
        T,
        ("fapi tradingSchedule", FAPI, "/fapi/v1/tradingSchedule", {}, 5),
        ("fapi exchangeInfo", FAPI, "/fapi/v1/exchangeInfo", {}, 1),
        T,
    ],
    [  # minute 4: first call dapi depth 1000
        dp(DAPI, "dapi", "BTCUSD_PERP", 1000, 20),
        ("dapi premiumIndex (all)", DAPI, "/dapi/v1/premiumIndex", {}, 10),
        ("dapi bookTicker (all)", DAPI, "/dapi/v1/ticker/bookTicker", {}, 5),
        T,
        ("dapi exchangeInfo", DAPI, "/dapi/v1/exchangeInfo", {}, 1),
        T,
    ],
    [  # minute 5: first call fapi premiumIndex
        ("fapi premiumIndex (all)", FAPI, "/fapi/v1/premiumIndex", {}, 10),
        kl(FAPI, "fapi", "XAUUSDT", 499, 2, "15m"),
        T,
    ],
    [  # minute 6: first call dapi premiumIndex
        ("dapi premiumIndex (all)", DAPI, "/dapi/v1/premiumIndex", {}, 10),
        kl(DAPI, "dapi", "BTCUSD_PERP", 499, 2, "1h"),
        T,
    ],
    [  # minute 7: first call fapi bookTicker (header documented as inaccurate)
        ("fapi bookTicker (all)", FAPI, "/fapi/v1/ticker/bookTicker", {}, 5),
        T,
        ("dapi bookTicker (all)", DAPI, "/dapi/v1/ticker/bookTicker", {}, 5),
        T,
    ],
]

sent = 0


def get(base: str, path: str, params: dict[str, str]) -> tuple[int, dict[str, str], int, float]:
    global sent
    if sent >= MAX_REQUESTS:
        raise SystemExit("request budget of this probe exhausted")
    sent += 1
    query = "&".join(f"{k}={v}" for k, v in params.items())
    url = f"{base}{path}" + (f"?{query}" if query else "")
    request = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=15) as response:  # noqa: S310
            body = response.read()
            headers = {k.lower(): v for k, v in response.headers.items()}
            return response.status, headers, len(body), time.monotonic() - started
    except urllib.error.HTTPError as error:
        body = error.read()
        headers = {k.lower(): v for k, v in error.headers.items()}
        return error.code, headers, len(body), time.monotonic() - started


def wait_next_minute() -> None:
    now = time.time()
    time.sleep(60 - (now % 60) + 1.0)


def main() -> None:
    total = sum(len(m) for m in MINUTES)
    print(f"plan: {len(MINUTES)} minutes, {total} requests, "
          f"max weight in one minute {max(sum(c[4] for c in m) for m in MINUTES)}", flush=True)
    assert total <= MAX_REQUESTS
    for index, plan in enumerate(MINUTES, 1):
        wait_next_minute()
        minute = int(time.time() // 60)
        previous: int | None = None
        print(f"--- minute {index} ({time.strftime('%H:%M', time.gmtime())}Z)", flush=True)
        for position, (label, base, path, params, expected) in enumerate(plan):
            if int(time.time() // 60) != minute:
                print("MINUTE ROLLED OVER: later deltas are not comparable", flush=True)
                minute, previous = int(time.time() // 60), None
            status, headers, size, rtt = get(base, path, params)
            raw = headers.get(HEADER)
            used = int(raw) if raw is not None and raw.isdigit() else None
            if position == 0:
                reading = used
                tag = "FIRST" if used == expected else "FIRST-POLLUTED?"
            else:
                reading = None if used is None or previous is None else used - previous
                tag = "delta"
            verdict = "ok" if reading == expected else "DIFF"
            print(
                f"{time.strftime('%H:%M:%S', time.gmtime())}Z {status} header={used} {tag}={reading} "
                f"code_charges={expected} {verdict} bytes={size} rtt={rtt:.3f}s  {label}",
                flush=True,
            )
            if status in (418, 429):
                print("STOP: rate limit answer", status, headers.get("retry-after"), flush=True)
                return
            if used is not None and used > 400:
                print("STOP: the counter of this IP is high (another client is busy)", flush=True)
                return
            if used is not None:
                previous = used
            time.sleep(GAP_S)
    print(f"requests sent: {sent}", flush=True)


main()
