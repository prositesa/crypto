"""P10 architect probe (public GETs only, no key): universe size, liquidity floors, trade rates, payload sizes.
Weight about 102 in 7 requests. Writes universe_probe.json next to this file."""
import json, time, urllib.request, statistics, decimal
from pathlib import Path
HERE = Path(__file__).resolve().parent
UA = {"User-Agent": "p10-architect-probe/1"}
def get(url):
    t0 = time.perf_counter()
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        body = r.read(); w = r.headers.get("X-MBX-USED-WEIGHT-1M") or r.headers.get("X-MBX-USED-WEIGHT-1m")
    return body, (time.perf_counter() - t0) * 1000, w
out = {"probe_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
raw = {}
for name, url in [
    ("fapi_info", "https://fapi.binance.com/fapi/v1/exchangeInfo"),
    ("dapi_info", "https://dapi.binance.com/dapi/v1/exchangeInfo"),
    ("fapi_24h", "https://fapi.binance.com/fapi/v1/ticker/24hr"),
    ("dapi_24h", "https://dapi.binance.com/dapi/v1/ticker/24hr"),
    ("fapi_book", "https://fapi.binance.com/fapi/v1/ticker/bookTicker"),
    ("dapi_book", "https://dapi.binance.com/dapi/v1/ticker/bookTicker"),
    ("fapi_prem", "https://fapi.binance.com/fapi/v1/premiumIndex"),
]:
    body, ms, w = get(url)
    raw[name] = body
    out.setdefault("requests", []).append({"name": name, "bytes": len(body), "ms": round(ms, 1), "used_weight_1m": w})
    time.sleep(0.5)
fi = json.loads(raw["fapi_info"]); di = json.loads(raw["dapi_info"])
def fam(s, venue):
    if venue == "dapi": return "COINM"
    if s.get("contractType") == "PERPETUAL":
        return "TRADFI_PERP" if s.get("underlyingType") not in ("COIN", None) else "USDM_PERP"
    return "USDM_QUARTERLY"
trad = {}
for venue, info in (("fapi", fi), ("dapi", di)):
    for s in info["symbols"]:
        st = s.get("status") or s.get("contractStatus")
        if st == "TRADING":
            trad[s["symbol"]] = (venue, fam(s, venue), s)
out["tradable_total"] = len(trad)
fams = {}
for v, f, s in trad.values(): fams[f] = fams.get(f, 0) + 1
out["tradable_by_family"] = fams
out["underlying_types_fapi"] = sorted({s.get("underlyingType") for v,f,s in trad.values() if v=="fapi"}, key=str)
t24 = {}
for venue, key in (("fapi","fapi_24h"),("dapi","dapi_24h")):
    for t in json.loads(raw[key]):
        t24[t["symbol"]] = t
book = {}
for key in ("fapi_book","dapi_book"):
    for b in json.loads(raw[key]): book[b["symbol"]] = b
D = decimal.Decimal
rows = []
for sym, (venue, f, s) in trad.items():
    t = t24.get(sym); b = book.get(sym)
    if not t: continue
    if venue == "dapi":
        # COIN-M: volume in contracts, baseVolume in coin; quote volume in USD approx = baseVolume * weightedAvgPrice
        qv = D(t.get("baseVolume","0")) * D(t.get("weightedAvgPrice","0") or "0")
    else:
        qv = D(t["quoteVolume"])
    spread = None
    if b:
        bid, ask = D(b["bidPrice"]), D(b["askPrice"])
        if bid > 0 and ask > 0: spread = float((ask - bid) / ((ask + bid) / 2) * 10000)
    rows.append({"s": sym, "fam": f, "qv": float(qv), "count": int(t.get("count") or 0), "spread_bps": spread,
                 "chg_pct": float(t.get("priceChangePercent") or 0)})
out["rows_with_ticker"] = len(rows)
def frac(pred): return sum(1 for r in rows if pred(r))
lim = {"USDM_PERP":15,"USDM_QUARTERLY":25,"TRADFI_PERP":30,"COINM":20}
out["pass_vol_5m"] = frac(lambda r: r["qv"] >= 5e6)
out["pass_vol_5m_by_family"] = {f: frac(lambda r, f=f: r["fam"]==f and r["qv"]>=5e6) for f in fams}
out["pass_spread"] = frac(lambda r: r["spread_bps"] is not None and r["spread_bps"] <= lim[r["fam"]])
out["pass_both"] = frac(lambda r: r["qv"] >= 5e6 and r["spread_bps"] is not None and r["spread_bps"] <= lim[r["fam"]])
qvs = sorted(r["qv"] for r in rows)
out["qv_quantiles_usd"] = {p: round(qvs[int(p/100*(len(qvs)-1))]) for p in (10,25,50,75,90,99)}
sp = sorted(r["spread_bps"] for r in rows if r["spread_bps"] is not None)
out["spread_quantiles_bps"] = {p: round(sp[int(p/100*(len(sp)-1))],2) for p in (10,25,50,75,90,99)}
cnt_um = sum(r["count"] for r in rows if r["fam"]!="COINM")
out["trades_per_s_usdm_avg_24h"] = round(cnt_um/86400, 1)
out["trades_per_s_coinm_avg_24h"] = round(sum(r["count"] for r in rows if r["fam"]=="COINM")/86400, 1)
top = sorted(rows, key=lambda r: -r["count"])[:10]
out["top10_trades_per_s"] = [(r["s"], round(r["count"]/86400,1)) for r in top]
out["share_trades_top20"] = round(sum(r["count"] for r in sorted(rows, key=lambda r:-r["count"])[:20]) / max(1, cnt_um + sum(r["count"] for r in rows if r["fam"]=="COINM")), 3)
out["abs_chg_24h_over_20pct"] = frac(lambda r: abs(r["chg_pct"]) >= 20)
out["min_notional_0_1pct_vol_quantiles"] = {p: round(qvs[int(p/100*(len(qvs)-1))]*0.001) for p in (25,50,75,90)}
# local decode cost of the premiumIndex payload as a proxy for one !markPrice@arr@1s frame
pb = raw["fapi_prem"]; n = 50; t0 = time.perf_counter()
for _ in range(n): json.loads(pb)
out["laptop_json_decode_ms_premiumIndex"] = round((time.perf_counter()-t0)*1000/n, 2)
p = json.loads(pb); t0 = time.perf_counter()
for _ in range(20):
    for e in p: D(e["markPrice"]); D(e["indexPrice"]); D(e["lastFundingRate"])
out["laptop_decimal_ms_per_premium_frame"] = round((time.perf_counter()-t0)*1000/20, 2)
out["premiumIndex_entries"] = len(p)
(HERE / "universe_probe.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(json.dumps(out, indent=1))
