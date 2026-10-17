import json, collections, statistics
D = ".cache/design/dq-rules/"
def load(l): return [json.loads(x) for x in open(D+f"ws_{l}.jsonl", encoding="utf-8")]
OFF = -129
for label in ("c1","c2","c3","c4","c6"):
    recs = load(label)
    opn = recs[0]; sends = [r for r in recs if r["kind"]=="send"]; msgs = [r for r in recs if r["kind"]=="msg"]
    t_open = opn["wall_ns"]; t_first_sub = sends[0]["wall_ns"]; t_last_sub = sends[-1]["wall_ns"]
    first_data = msgs[0]["rw"]
    first_by_stream = {}
    for m in msgs: first_by_stream.setdefault(m["st"], m["rw"])
    print(label, "handshake_ms", opn["handshake_ms"], "| first data after first SUBSCRIBE: %.0f ms" % ((first_data - t_first_sub)/1e6), "| after last SUBSCRIBE: %.0f ms" % ((first_data - t_last_sub)/1e6))
    # per-second msg counts
    sec = collections.Counter(m["rw"]//1_000_000_000 for m in msgs)
    cnts = sorted(sec.values())
    print("   msgs/s p50 %d p99 %d max %d | payload bytes/s avg %.0f KB, max %.0f KB" % (cnts[len(cnts)//2], cnts[int(0.99*(len(cnts)-1))], cnts[-1], sum(m["sz"] for m in msgs)/ ((msgs[-1]["rw"]-msgs[0]["rw"])/1e9)/1024, max(sum(m["sz"] for m in msgs if m["rw"]//1_000_000_000==s) for s in sec)/1024))
    # rolling 10 s windows of raw lag p95 for the busiest E-bearing stream
    best = max(collections.Counter(m["st"] for m in msgs if m.get("E")).items(), key=lambda kv: kv[1])[0]
    ms = [m for m in msgs if m["st"]==best]
    t0 = ms[0]["rw"]; wins = collections.defaultdict(list)
    for m in ms: wins[(m["rw"]-t0)//10_000_000_000].append(m["rw"]/1e6 - m["E"])
    p95 = [sorted(v)[int(0.95*(len(v)-1))] for v in wins.values() if len(v) >= 5]
    print(f"   busiest {best}: rolling-10s raw-lag p95 across windows: min {min(p95):.0f} median {statistics.median(p95):.0f} max {max(p95):.0f} ms; global min raw lag {min(m['rw']/1e6 - m['E'] for m in ms):.0f}")
    if label == "c1":
        arr = [m for m in msgs if m["st"]=="!markPrice@arr@1s"]
        print("   fstream array sizes (bytes):", sorted(set((m["arr"], m["sz"]//1000*1000) for m in arr))[:6])
