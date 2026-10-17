import json, statistics, bisect
from pathlib import Path
rows = [json.loads(l) for l in Path("cap/f_market.jsonl").read_text(encoding="utf-8").splitlines()]
agg_T, kl = [], []
for r in rows:
    if "m" not in r: continue
    d = json.loads(r["m"])
    s = d.get("stream")
    if s == "btcusdt@aggTrade": agg_T.append(d["data"]["T"])
    elif s == "btcusdt@kline_1m": kl.append((d["data"]["E"], d["data"]["k"]["L"]))
agg_T.sort()
# for each kline update, age of the newest aggTrade it can contain
ages = []
for E, L in kl:
    i = bisect.bisect_right(agg_T, E) - 1
    if i >= 0: ages.append(E - agg_T[i])
print("kline updates", len(kl), "E minus newest trade time ms p50/p90/max", statistics.median(ages), sorted(ages)[int(0.9*len(ages))], max(ages))
Es = [E for E, _ in kl]
gaps = [b - a for a, b in zip(Es, Es[1:])]
print("kline E gaps ms min/p10/p50", min(gaps), sorted(gaps)[len(gaps)//10], statistics.median(gaps))
