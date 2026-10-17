import json, statistics
from pathlib import Path
rows = [json.loads(l) for l in Path("cap/f_market.jsonl").read_text(encoding="utf-8").splitlines()]
pub = [json.loads(l) for l in Path("cap/f_public.jsonl").read_text(encoding="utf-8").splitlines()]
agg = []; kl = []
for r in rows:
    if "m" not in r: continue
    d = json.loads(r["m"]); s = d.get("stream")
    if s == "btcusdt@aggTrade": agg.append((d["data"]["f"], d["data"]["l"], r["rt"], d["data"]["p"]))
    elif s == "btcusdt@kline_1m": kl.append((d["data"]["k"]["L"], r["rt"], d["data"]["k"]["c"]))
diffs = []
for L, rt, c in kl:
    for f, l, art, p in agg:
        if f <= L <= l:
            diffs.append(art - rt); break
print("matched", len(diffs), "aggTrade receive minus kline receive (same trade) ms p10/p50/p90", 
      round(sorted(diffs)[len(diffs)//10]), round(statistics.median(diffs)), round(sorted(diffs)[9*len(diffs)//10]))
# bookTicker vs aggTrade: for each aggTrade, first bookTicker receive at which bid/ask has moved through the trade price? simpler: compare E-T
bt = []
for r in pub:
    if "m" not in r: continue
    d = json.loads(r["m"])
    if d.get("stream") == "btcusdt@bookTicker": bt.append(d["data"]["E"] - d["data"]["T"])
print("bookTicker E-T ms p50/max", statistics.median(bt), max(bt))
