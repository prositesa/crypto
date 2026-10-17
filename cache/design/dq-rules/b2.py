import json, collections
D = ".cache/design/dq-rules/"
recs = [json.loads(l) for l in open(D+"ws_c1.jsonl", encoding="utf-8")]
msgs = [r for r in recs if r["kind"]=="msg"]
ts = [m for m in msgs if m["st"]=="tradingSession"]
print("tradingSession sample:", [ {k:m[k] for k in ("E","raw") if k in m} for m in ts[:8]])
print("tradingSession e values:", collections.Counter(json.loads(m["raw"])["e"] if "raw" in m else m.get("e") for m in ts))
# distinct sessions
seen = {}
for m in ts:
    d = json.loads(m["raw"]); seen[(d["e"], d.get("S"), d.get("t"), d.get("T"))] = d
for k,v in seen.items(): print(k, v)
arr = [m for m in msgs if m["st"]=="!markPrice@arr@1s"]
print("arr sizes", collections.Counter(m["arr"] for m in arr), "sz", arr[0]["sz"])
for m in arr[:6]: print({k:m.get(k) for k in ("rw","arr","E0","Emin","Emax","e")})
rows = [r for m in arr for r in m.get("rows", [])]
print("rows sample", rows[:3])
# which symbols appear in each arr message? check BTCUSDT counts per message
c = collections.Counter(len([r for r in m.get("rows",[]) if r["s"]=="BTCUSDT"]) for m in arr)
print("BTC per message", c)
# symbols present in arr with detail
sc = collections.Counter(r["s"] for r in rows)
print(sc)
# arr message E vs per-row T gaps
print([ (m["E0"]) for m in arr[:10]])
# contractInfo / forceOrder
for st in ("!contractInfo","!forceOrder@arr"):
    for m in [x for x in msgs if x["st"]==st][:2]:
        print(st, {k:v for k,v in m.items() if k not in ("rm",)})
