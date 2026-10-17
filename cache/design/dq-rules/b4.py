import json, collections
D = ".cache/design/dq-rules/"
recs = [json.loads(l) for l in open(D+"ws_c1.jsonl", encoding="utf-8")]
msgs = [r for r in recs if r["kind"]=="msg"]
for sym in ("btcusdt","ethusdt","xauusdt","pundixusdt","netusdt","tslausdt","btcusdt_261225"):
    ms = [m for m in msgs if m["st"]==f"{sym}@aggTrade"]
    gaps_a = sum(1 for x,y in zip(ms, ms[1:]) if y["a"] != x["a"]+1)
    gaps_f = sum(1 for x,y in zip(ms, ms[1:]) if y["f"] != x["l"]+1)
    nonmono_T = sum(1 for x,y in zip(ms, ms[1:]) if y["T"] < x["T"])
    # E - T (matching engine to event stamp)
    d = [m["E"]-m["T"] for m in ms]
    print(sym, "n", len(ms), "a-gaps", gaps_a, "f/l-gaps", gaps_f, "T non-monotone", nonmono_T, "E-T ms min/med/max", (min(d), sorted(d)[len(d)//2], max(d)) if d else None, "multi-fill aggs", sum(1 for m in ms if m["l"]>m["f"]))
    if ms: print("   example", {k:ms[0][k] for k in ("a","p","q","f","l","T","m","E")})
