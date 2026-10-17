import json, collections, bisect, statistics, math
D = ".cache/design/dq-rules/"
def load(l): return [json.loads(x) for x in open(D+f"ws_{l}.jsonl", encoding="utf-8")]
def q(v, qs=(0.5,0.9,0.99,1.0)):
    v=sorted(v); return [round(v[min(len(v)-1,int(x*(len(v)-1)+0.5))],2) for x in qs] if v else None
recs = load("c1") + load("c6")
msgs = [r for r in recs if r["kind"]=="msg"]
print("trade price vs mark price (latest mark with E <= trade T), bps:")
for sym in ("btcusdt","ethusdt","pundixusdt","xauusdt","tslausdt","netusdt"):
    marks = sorted((m["E"], float(m["p"])) for m in msgs if m["st"]==f"{sym}@markPrice@1s")
    if not marks:   # use array rows
        marks = sorted((r["E"], float(r["p"])) for m in msgs if m["st"]=="!markPrice@arr@1s" for r in m.get("rows",[]) if r["s"]==sym.upper())
    es = [e for e,_ in marks]
    dev=[]
    for m in msgs:
        if m["st"]==f"{sym}@aggTrade":
            j = bisect.bisect_right(es, m["T"]) - 1
            if j>=0 and m["T"] - es[j] < 2500:
                p = float(m["p"]); mk = marks[j][1]
                dev.append(abs(p-mk)/mk*1e4)
    print(f"  {sym:12s} n={len(dev):4d} |trade-mark| bps p50/p90/p99/max = {q(dev)}")
# 1-second returns of mark price
print("1s mark-price log-return bps (|r|) p50/p99/max:")
for sym in ("btcusdt","pundixusdt","xauusdt","netusdt"):
    marks = sorted((m["E"], float(m["p"])) for m in msgs if m["st"]==f"{sym}@markPrice@1s")
    ret = [abs(math.log(b[1]/a[1]))*1e4 for a,b in zip(marks, marks[1:]) if 0.9e3 < b[0]-a[0] < 1.1e3]
    print(f"  {sym:12s} n={len(ret)} {q(ret)}")
