import json, collections
D = ".cache/design/dq-rules/"
recs = [json.loads(l) for l in open(D+"ws_c3.jsonl", encoding="utf-8")]
msgs = [r for r in recs if r["kind"]=="msg"]
t0 = msgs[0]["rw"]
sec = collections.Counter((m["rw"]-t0)//1_000_000_000 for m in msgs)
print("per-second counts first 12s:", [sec[i] for i in range(12)], "max sec", max(sec, key=sec.get), max(sec.values()))
lag = [(m["rw"]/1e6 - m["E"], (m["rw"]-t0)/1e9, m["st"]) for m in msgs if m.get("E")]
lag.sort(reverse=True)
print("largest raw lags (ms, t since first msg, stream):", [(round(a), round(b,1), c) for a,b,c in lag[:6]])
print("count lag>1000ms:", sum(1 for a,_,_ in lag if a>1000), " >500:", sum(1 for a,_,_ in lag if a>500), "of", len(lag))
snaps = [r for r in recs if r["kind"]=="snapshot"]
for s in snaps: print("snapshot", s["sym"], "REST t0..t1 (s since first msg):", round((s["rest"]["t0_wall_ns"]-t0)/1e9,2), round((s["rest"]["t1_wall_ns"]-t0)/1e9,2), "rtt", s["rest"]["rtt_ms"])
