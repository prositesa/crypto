"""Requirements probe (read-only, public, keyless): universe counts and 24h liquidity distribution.
4 GET requests: fapi exchangeInfo (w1), dapi exchangeInfo (w1), fapi ticker/24hr (w40), dapi ticker/24hr (w40)."""
import json, urllib.request, collections, time
def get(u):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "req-probe/1"}), timeout=30)
    return json.loads(r.read()), r.headers.get("X-MBX-USED-WEIGHT-1M")
t0 = time.time()
fx, w1 = get("https://fapi.binance.com/fapi/v1/exchangeInfo")
dx, w2 = get("https://dapi.binance.com/dapi/v1/exchangeInfo")
ft, w3 = get("https://fapi.binance.com/fapi/v1/ticker/24hr")
dt, w4 = get("https://dapi.binance.com/dapi/v1/ticker/24hr")
print("utc", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t0)), "weights", w1, w2, w3, w4)
def kind(s):
    ct = s.get("contractType"); und = s.get("underlyingType")
    return f"{ct}|{und}|{s.get('quoteAsset') or s.get('marginAsset')}"
fts = {r["symbol"]: r for r in ft}
dts = {r["symbol"]: r for r in dt}
trading_f = [s for s in fx["symbols"] if s.get("status") == "TRADING"]
trading_d = [s for s in dx["symbols"] if s.get("contractStatus") == "TRADING"]
print("fapi symbols", len(fx["symbols"]), "TRADING", len(trading_f), "| dapi symbols", len(dx["symbols"]), "TRADING", len(trading_d), "| total TRADING", len(trading_f)+len(trading_d))
c = collections.Counter(kind(s) for s in trading_f); print("fapi TRADING by contractType|underlyingType|quote:", dict(c.most_common()))
c = collections.Counter(s.get("contractType") for s in trading_d); print("dapi TRADING by contractType:", dict(c))
vols = []
for s in trading_f:
    r = fts.get(s["symbol"]); 
    if r: vols.append((float(r["quoteVolume"]), s["symbol"], s.get("contractType"), s.get("underlyingType"), float(r["priceChangePercent"])))
for s in trading_d:
    r = dts.get(s["symbol"])
    if r: vols.append((float(r["volume"]) * float(s.get("contractSize", 0)), s["symbol"], "COINM_" + str(s.get("contractType")), "COIN", float(r["priceChangePercent"])))
vols.sort(reverse=True)
for thr in (1e6, 5e6, 2e7, 1e8):
    print(f"24h quote volume >= {thr:,.0f} USD:", sum(1 for v in vols if v[0] >= thr), "of", len(vols))
qs = [v[0] for v in vols]
def pct(p): return qs[int(p * (len(qs) - 1))]
print("median 24h quote vol USD:", round(pct(0.5)), "p90:", round(pct(0.1)), "p10:", round(pct(0.9)))
print("abs 24h change >= 10%:", sum(1 for v in vols if abs(v[4]) >= 10), ">= 20%:", sum(1 for v in vols if abs(v[4]) >= 20))
now = time.time() * 1000
young = [s["symbol"] for s in trading_f if now - s.get("onboardDate", 0) < 72 * 3600e3]
print("fapi TRADING onboarded < 72 h:", len(young))
