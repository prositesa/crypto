"""Public, keyless Binance GET probes for the risk-portfolio review (2026-10-15).

At most ~14 requests, total weight well under 100. Prints the used-weight header
and a short summary of each response. No key, no signed endpoint.
"""
import json
import time
import urllib.error
import urllib.request

FAPI = "https://fapi.binance.com"
DAPI = "https://dapi.binance.com"


def get(base, path):
    url = base + path
    req = urllib.request.Request(url, headers={"User-Agent": "risk-review-probe"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            w = r.headers.get("X-MBX-USED-WEIGHT-1M")
            body = json.loads(r.read().decode("utf-8"))
            return r.status, w, body
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("X-MBX-USED-WEIGHT-1M"), e.read().decode("utf-8")[:300]


def ms(y, m, d):
    import calendar
    return calendar.timegm((y, m, d, 0, 0, 0)) * 1000


def iso(t):
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(t / 1000))


def show(label, base, path, summarise):
    st, w, body = get(base, path)
    print(f"--- {label}\n    GET {path}\n    status={st} used-weight-1m={w}")
    if st == 200:
        print("    " + summarise(body))
    else:
        print("    body:", body)
    time.sleep(0.4)


def kl_sum(b):
    if not b:
        return "empty"
    lo = min(float(x[3]) for x in b)
    hi = max(float(x[2]) for x in b)
    first, last = b[0], b[-1]
    worst = min((float(x[3]) / float(x[1]) - 1) for x in b)
    return (f"n={len(b)} first={iso(first[0])} last={iso(last[0])} "
            f"low={lo} high={hi} worst open-to-low={worst:.3f}")


now = int(time.time() * 1000)

# 1. Earliest BTCUSDT perpetual daily kline (weight 1 at limit<100).
show("earliest BTCUSDT 1d kline", FAPI, "/fapi/v1/klines?symbol=BTCUSDT&interval=1d&startTime=0&limit=3", kl_sum)
# 2. March 2020 crash window, 1d bars (weight 1).
show("BTCUSDT 1d 2020-03-08..2020-03-17", FAPI,
     f"/fapi/v1/klines?symbol=BTCUSDT&interval=1d&startTime={ms(2020,3,8)}&limit=10", kl_sum)
# 3. 12 March 2020 at 1m: weight at limit 1000 (expected 5).
show("BTCUSDT 1m 2020-03-12 (limit 1000)", FAPI,
     f"/fapi/v1/klines?symbol=BTCUSDT&interval=1m&startTime={ms(2020,3,12)}&limit=1000", kl_sum)
# 4. Mark price klines on 19 May 2021 (liquidations trigger on mark), 1h, weight 1.
show("BTCUSDT markPriceKlines 1h 2021-05-19", FAPI,
     f"/fapi/v1/markPriceKlines?symbol=BTCUSDT&interval=1h&startTime={ms(2021,5,19)}&limit=24", kl_sum)
# 5. Earliest markPriceKlines.
show("earliest BTCUSDT markPriceKlines 1d", FAPI,
     "/fapi/v1/markPriceKlines?symbol=BTCUSDT&interval=1d&startTime=0&limit=2", kl_sum)
# 6. Funding history depth.
show("earliest BTCUSDT fundingRate", FAPI, "/fapi/v1/fundingRate?symbol=BTCUSDT&startTime=0&limit=2",
     lambda b: f"n={len(b)} first={iso(b[0]['fundingTime'])} rate={b[0]['fundingRate']}" if b else "empty")
# 7. openInterestHist older than 30 days (expect empty or error).
show("openInterestHist 60 days back", FAPI,
     f"/futures/data/openInterestHist?symbol=BTCUSDT&period=1d&startTime={now-60*86400000}&endTime={now-45*86400000}&limit=30",
     lambda b: f"n={len(b)}" + (f" first={iso(b[0]['timestamp'])}" if b else ""))
# 8. openInterestHist default (latest).
show("openInterestHist 1d latest 500", FAPI,
     "/futures/data/openInterestHist?symbol=BTCUSDT&period=1d&limit=500",
     lambda b: f"n={len(b)} first={iso(b[0]['timestamp'])} last={iso(b[-1]['timestamp'])}" if b else "empty")
# 9. Basis perpetual vs current quarter (latest 30 days).
show("basis BTCUSDT CURRENT_QUARTER 1d", FAPI,
     "/futures/data/basis?pair=BTCUSDT&contractType=CURRENT_QUARTER&period=1d&limit=500",
     lambda b: f"n={len(b)} first={iso(b[0]['timestamp'])} last={iso(b[-1]['timestamp'])} keys={sorted(b[0].keys())}" if b else "empty")
# 10. aggTrades from 3 days ago (doc: only past 48 h).
show("aggTrades 72 h back", FAPI,
     f"/fapi/v1/aggTrades?symbol=BTCUSDT&startTime={now-72*3600000}&endTime={now-72*3600000+60000}&limit=5",
     lambda b: f"n={len(b)}" + (f" first={iso(b[0]['T'])}" if b else ""))
# 11. COIN-M earliest BTCUSD_PERP daily.
show("earliest BTCUSD_PERP 1d (dapi)", DAPI, "/dapi/v1/klines?symbol=BTCUSD_PERP&interval=1d&startTime=0&limit=2", kl_sum)
# 12. XAUUSDT earliest daily (TradFi history depth).
show("earliest XAUUSDT 1d", FAPI, "/fapi/v1/klines?symbol=XAUUSDT&interval=1d&startTime=0&limit=2", kl_sum)
