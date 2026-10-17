"""H1r: how late does !bookTicker deliver an update id that the real-time bookTicker already sent?
w1 carries both streams for 9 symbols on one connection. For every real-time row (a top change),
find the first !bookTicker row of the same symbol with u >= that row's u: the delay between the
two arrivals is how long a REST row can be ahead of a symbol fed only by !bookTicker."""
import collections, gzip, json
D = "C:/Users/NSDAA/CRYPTO/.cache/design/ws-streams/w1_public_ctl.jsonl.gz"
rt = collections.defaultdict(list); thr = collections.defaultdict(list)
for line in gzip.open(D, "rt", encoding="utf-8"):
    o = json.loads(line); m = o["m"]
    if '"bookTicker"' not in m or not m.startswith('{"stream"'): continue
    doc = json.loads(m); d = doc["data"]
    (thr if doc["stream"] == "!bookTicker" else rt)[d["s"]].append((o["r"] / 1e6, d["u"]))
delays = collections.defaultdict(list)
for s, rows in rt.items():
    trows = thr.get(s, [])
    if not trows: continue
    t0 = trows[0][0]
    j = 0
    for t, u in rows:
        if t < t0: continue  # only after the throttled stream started
        while j < len(trows) and trows[j][1] < u: j += 1
        if j == len(trows): break
        delays[s].append(trows[j][0] - t)
allv = sorted(v for vals in delays.values() for v in vals)
for s, vals in sorted(delays.items()):
    vals.sort()
    print(f"{s:16s} n {len(vals):6d} median {vals[len(vals)//2]:7.0f} ms  p90 {vals[int(len(vals)*0.9)]:7.0f}  max {vals[-1]:7.0f}  share>2s {sum(v>2000 for v in vals)/len(vals):.2f}  share>2.5s {sum(v>2500 for v in vals)/len(vals):.2f}")
print("all: n", len(allv), "median", round(allv[len(allv)//2]), "p90", round(allv[int(len(allv)*.9)]), "max", round(allv[-1]), "share>2s", round(sum(v>2000 for v in allv)/len(allv),2))
