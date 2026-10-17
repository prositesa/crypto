import json, collections
D = ".cache/design/dq-rules/"
recs = [json.loads(l) for l in open(D+"ws_c4.jsonl", encoding="utf-8")]
msgs = [r for r in recs if r["kind"]=="msg"]
bk = [m for m in msgs if m["st"]=="!bookTicker"]
syms = collections.Counter(m["s"] for m in bk)
print("dstream !bookTicker distinct symbols", len(syms), "sample", list(syms)[:5], "UM-looking (no underscore):", sum(1 for s in syms if "_" not in s), "COIN-M-looking:", sum(1 for s in syms if "_" in s))
arr = [m for m in msgs if m["st"]=="!markPrice@arr@1s"]
print("dstream markPrice arr sizes", collections.Counter(m["arr"] for m in arr), "sz", arr[0]["sz"], "E0 residues", collections.Counter(m["E0"]%1000 for m in arr).most_common(4))
rows=[r for m in arr for r in m.get("rows",[])]
print("rows sample", rows[:2])
ev = [m for m in msgs if m["st"]=="btcusd_perp@depth@100ms"]
print("COIN-M depth chain breaks:", sum(1 for a,b in zip(ev,ev[1:]) if b["pu"]!=a["u"]), "n", len(ev))
kl = [m for m in msgs if "kline" in m["st"]]
for m in kl[:4]: print({k:m[k] for k in ("st","E","t","T","x","n","o","c","v")})
tr = [m for m in msgs if m["st"].endswith("aggTrade")]
for m in tr[:2]: print({k:m.get(k) for k in ("st","a","p","q","f","l","T","E")})
sub = [r for r in recs if r["kind"]=="ctl"]
print(sub[:3])
