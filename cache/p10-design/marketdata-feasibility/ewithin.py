import json, statistics
from pathlib import Path
cap = Path("cap/f_market.jsonl").read_text(encoding="utf-8").splitlines()
spread = {}
for line in cap:
    x = json.loads(line)
    if "m" not in x: continue
    d = json.loads(x["m"])
    if "stream" not in d: continue
    s, data = d["stream"], d["data"]
    if isinstance(data, list) and data and "E" in data[0]:
        es = [r["E"] for r in data]
        spread.setdefault(s, []).append((max(es)-min(es), x["rt"]-1029.5-max(es), x["rt"]-1029.5-min(es), len(set(es))))
for s, v in spread.items():
    print(s, "frames", len(v), "E spread within frame ms p50/max", statistics.median(a for a,_,_,_ in v), max(a for a,_,_,_ in v),
          "lag of newest row p50", round(statistics.median(b for _,b,_,_ in v)), "lag of oldest row p50", round(statistics.median(c for _,_,c,_ in v)), "distinct E p50", statistics.median(d for *_,d in v))
# compare forceOrder frames fstream vs dstream
def fo(p):
    out=[]
    for line in Path(p).read_text(encoding="utf-8").splitlines():
        x=json.loads(line)
        if "m" not in x: continue
        d=json.loads(x["m"])
        if d.get("stream")=="!forceOrder@arr":
            o=d["data"]["o"]; out.append((o["s"],o["T"],o["q"],o["p"]))
    return out
a=fo("cap/f_market.jsonl"); b=fo("cap/d_market.jsonl")
print("forceOrder f", len(a), "d", len(b), "identical", a==b, "symbols", sorted({s for s,*_ in a}))
print("sample", json.dumps(json.loads([l for l in Path("cap/f_market.jsonl").read_text(encoding="utf-8").splitlines() if "forceOrder" in l][0])["m"])[:400])
