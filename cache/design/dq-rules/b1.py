import json, collections, statistics, sys
D = ".cache/design/dq-rules/"
label = sys.argv[1]; OFFSET_MS = int(sys.argv[2]) if len(sys.argv) > 2 else -129   # exchange minus PC (ms)
recs = [json.loads(l) for l in open(D+f"ws_{label}.jsonl", encoding="utf-8")]
print("open:", recs[0])
print("send:", [r["frame"] for r in recs if r["kind"]=="send"][:3], "...")
print("ctl:", [r["j"] for r in recs if r["kind"]=="ctl"][:12])
msgs = [r for r in recs if r["kind"]=="msg"]
t0 = msgs[0]["rw"]; t1 = msgs[-1]["rw"]; dur = (t1-t0)/1e9
by = collections.defaultdict(list)
for m in msgs: by[m["st"]].append(m)
def q(v, qs=(0.5,0.9,0.99,1.0)):
    v = sorted(v); 
    return [round(v[min(len(v)-1, int(x*(len(v)-1)+0.5))],1) for x in qs] if v else None
print("duration", round(dur,1), "total msgs", len(msgs), "rate/s", round(len(msgs)/dur,1))
print(f"{'stream':38s} {'n':>5s} {'rate/s':>7s} {'gap_max_s':>9s} {'gap_p50_s':>9s} | lag raw ms (recv - E) p50 p90 p99 max | lag corrected (exch-time) p50 p99")
for st, ms in sorted(by.items(), key=lambda kv: -len(kv[1])):
    ts = [m["rw"] for m in ms]
    gaps = [(b-a)/1e9 for a,b in zip(ts, ts[1:])]
    lag = []
    for m in ms:
        E = m.get("E") if m.get("E") is not None else m.get("E0")
        if E: lag.append(m["rw"]/1e6 - E)
    corr = [l + OFFSET_MS for l in lag]  # PC ahead by 129 => exchange-time lag = raw - 129 ; offset = exch - PC = -129 => lag_true = raw + offset
    print(f"{st[:38]:38s} {len(ms):5d} {len(ms)/dur:7.2f} {max(gaps) if gaps else 0:9.2f} {statistics.median(gaps) if gaps else 0:9.2f} | {q(lag)} | {q(corr, (0.5,0.99))}")
json.dump({st: len(ms) for st, ms in by.items()}, open(D+f"counts_{label}.json","w"))
