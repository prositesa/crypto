"""Size the staged download plan from the listings (metadata only)."""
import json, collections, datetime as dt
life = json.load(open("out/life_1m.json", encoding="utf-8"))
flat = {json.loads(l)["prefix"]: json.loads(l) for l in open("out/sizes_flat.jsonl", encoding="utf-8")}
sample = {json.loads(l)["prefix"]: json.loads(l) for l in open("out/sizes_sample.jsonl", encoding="utf-8")}
t24 = json.load(open("live/fapi_t24.json", encoding="utf-8"))
fx = json.load(open("live/fapi_exinfo.json", encoding="utf-8"))
info = {s["symbol"]: s for s in fx["symbols"]}
vol = {r["symbol"]: float(r["quoteVolume"]) for r in t24}
perp = [s for s, i in info.items() if i["status"] == "TRADING" and i["contractType"] == "PERPETUAL" and i.get("quoteAsset") in ("USDT", "USDC")]
rank = sorted(perp, key=lambda s: -vol.get(s, 0))
# --- aggTrades per symbol-month (UM)
agg = collections.defaultdict(dict)
for n, b, m in flat["data/futures/um/monthly/aggTrades/"]["files"]:
    if "-aggTrades-" not in n: continue
    sym, _, ym = n[:-4].rpartition("-aggTrades-")[0], None, n[:-4].rsplit("-", 2)
    sym = n.split("-aggTrades-")[0]; ym = n.split("-aggTrades-")[1][:-4]
    agg[sym][ym] = b
def months_back(k):
    out = []; y, m = 2026, 9
    for _ in range(k):
        out.append(f"{y:04d}-{m:02d}"); m -= 1
        if m == 0: y, m = y - 1, 12
    return out
for topn in (10, 30, 50, 100):
    for k in (6, 12, 24):
        ms = months_back(k)
        tot = sum(agg[s].get(ym, 0) for s in rank[:topn] for ym in ms)
        nfiles = sum(1 for s in rank[:topn] for ym in ms if ym in agg[s])
        print(f"aggTrades top{topn} last{k}m: {nfiles} files {tot/1e9:.1f} GB")
alltot = sum(sum(v.values()) for v in agg.values())
print(f"aggTrades ALL UM: {sum(len(v) for v in agg.values())} files {alltot/1e9:.1f} GB")
last12_all = sum(v.get(ym, 0) for v in agg.values() for ym in months_back(12))
print(f"aggTrades ALL UM last 12 months: {last12_all/1e9:.1f} GB")
# share of top 30 in the last 12 months
print("top30 symbols:", rank[:30])
# --- daily aggTrades BTCUSDT on crash days
d = sample["data/futures/um/daily/aggTrades/BTCUSDT/"]["files"]
dmap = {n.split("-aggTrades-")[1][:-4]: b for n, b, m in d}
crash = ["2020-03-12", "2020-03-13", "2021-05-19", "2022-06-13", "2022-11-09", "2023-08-17", "2024-08-05", "2025-10-10", "2025-10-11"]
print("BTCUSDT daily aggTrades MB on crash days:", {c: round(dmap.get(c, 0) / 1e6) for c in crash}, "median day MB", round(sorted(dmap.values())[len(dmap)//2] / 1e6))
# --- metrics and bookDepth symbol-days estimate from 1m lifetimes (um + cm)
def days_since(first_ym, last_ym, floor):
    a = max(first_ym, floor); 
    if a > last_ym: return 0
    y1, m1 = map(int, a.split("-")); y2, m2 = map(int, last_ym.split("-"))
    return ((y2 - y1) * 12 + (m2 - m1) + 1) * 30.44
sd_metrics = sum(days_since(l[3], l[4], "2021-12") for l in life if l[0] == "um" and "_" not in l[1] and l[2] != "SETTLING") \
    + sum(days_since(l[3], min(l[4], dt.datetime.fromtimestamp(info[l[1]]["deliveryDate"]/1000, dt.UTC).strftime("%Y-%m")), "2021-12") for l in life if l[0] == "um" and l[2] == "SETTLING")
sd_depth = sum(days_since(l[3], l[4], "2023-01") for l in life if l[0] == "um" and "_" not in l[1] and l[2] != "SETTLING") \
    + sum(days_since(l[3], min(l[4], dt.datetime.fromtimestamp(info[l[1]]["deliveryDate"]/1000, dt.UTC).strftime("%Y-%m")), "2023-01") for l in life if l[0] == "um" and l[2] == "SETTLING")
print(f"UM metrics symbol-days since 2021-12 (approx): {sd_metrics:,.0f} -> {sd_metrics*11.3e3/1e9:.1f} GB at 11.3 KB/day")
print(f"UM bookDepth symbol-days since 2023-01 (approx): {sd_depth:,.0f} -> {sd_depth*0.45e6/1e9:.0f} GB at 0.45 MB/day")
top30_depth = 30 * 1383 * 0.48e6
print(f"bookDepth top30 x 1383 days: {top30_depth/1e9:.1f} GB, files {30*1383}")
# --- REST equivalents for 1m klines (all UM symbol-months)
um_months = sum(l[5] for l in life if l[0] == "um")
bars = um_months * 43200
req = bars / 1500
print(f"REST 1m klines UM: {bars/1e9:.2f} G bars, {req:,.0f} requests of 1500, weight {req*10/1e6:.2f} M; at 1000 w/min {req*10/1000/60:.0f} h per kline type")
# --- 1m klines current month tail (daily files)
trading_um = [s for s, i in info.items() if i["status"] == "TRADING"]
print("UM TRADING symbols", len(trading_um), "-> daily 1m files for 2026-10-01..14:", len(trading_um) * 14)
