"""Read-only public Binance GET probe for the microstructure review (about 8 requests, weight ~27)."""
import json
import time
import urllib.request
import urllib.error

F = "https://fapi.binance.com"
D = "https://dapi.binance.com"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "research-probe"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            w = r.headers.get("X-MBX-USED-WEIGHT-1M")
            return r.status, w, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, None, e.read().decode()[:300]


now = int(time.time() * 1000)
out = {}

s, w, ei = get(F + "/fapi/v1/exchangeInfo")
out["fapi_quarterlies"] = sorted(
    (x["symbol"], x["contractType"], x["status"]) for x in ei["symbols"]
    if x["contractType"] in ("CURRENT_QUARTER", "NEXT_QUARTER")
) if s == 200 else (s, ei)
out["w_after_ei"] = w

s, w, b = get(F + "/futures/data/basis?pair=BTCUSDT&contractType=CURRENT_QUARTER&period=1h&limit=2")
out["basis_cq"] = (s, b)

s, w, b = get(F + f"/futures/data/basis?pair=BTCUSDT&contractType=CURRENT_QUARTER&period=1h&limit=1&startTime={now - 40*86400000}&endTime={now - 39*86400000}")
out["basis_40d_ago"] = (s, b)

s, w, t = get(F + "/futures/data/takerlongshortRatio?symbol=BTCUSDT&period=5m&limit=2")
out["taker_ratio"] = (s, t)

s, w, oi = get(F + f"/futures/data/openInterestHist?symbol=BTCUSDT&period=5m&limit=1&startTime={now - 40*86400000}&endTime={now - 39*86400000}")
out["oihist_40d_ago"] = (s, oi)

s, w, oi = get(F + f"/futures/data/openInterestHist?symbol=BTCUSDT&period=5m&limit=1&startTime={now - 25*86400000}&endTime={now - 24*86400000}")
out["oihist_25d_ago"] = (s, oi)

s, w, ag = get(F + f"/fapi/v1/aggTrades?symbol=BTCUSDT&limit=2&startTime={now - 72*3600000}&endTime={now - 72*3600000 + 600000}")
out["aggtrades_72h_ago"] = (s, w, ag)

s, w, dei = get(D + "/dapi/v1/exchangeInfo")
out["dapi_quarterlies"] = sorted(
    x["symbol"] for x in dei["symbols"]
    if x["contractType"] in ("CURRENT_QUARTER", "NEXT_QUARTER")
) if s == 200 else (s, dei)
out["w_after_dei"] = w

print(json.dumps(out, indent=1, default=str)[:6000])
