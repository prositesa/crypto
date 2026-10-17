"""H1r: the catch-up analysis of catchup.py on the LIVE weekday capture live_dev_ws.jsonl
(dstream /public/stream carried !bookTicker and 6 real-time bookTicker streams, 75 s)."""
import bisect, collections, json
rt = collections.defaultdict(list); thr = collections.defaultdict(list)
for line in open("live_dev_ws.jsonl", encoding="utf-8"):
    t_ns, text = json.loads(line)
    if '"bookTicker"' not in text or not text.startswith('{"stream"'): continue
    doc = json.loads(text); d = doc["data"]
    (thr if doc["stream"] == "!bookTicker" else rt)[d["s"]].append((t_ns / 1e6, d["u"], d["E"]))
tot = collections.Counter(); n_all = 0
for s in sorted(rt):
    rows, trows = rt[s], thr.get(s, [])
    if len(trows) < 2: continue
    rts = [r[0] for r in rows]; tts = [r[0] for r in trows]
    R = max(rows[0][0], trows[0][0]) + 6000; end = min(rows[-1][0], trows[-1][0]) - 10000
    c = collections.Counter(); n = 0; mx = 0
    while R < end:
        i = bisect.bisect_right(rts, R) - 1; u_rest = rows[i][1]
        k = bisect.bisect_right(tts, R) - 1
        u_local = max(r[1] for r in trows[: k + 1]) if k >= 0 else -1
        if u_rest > u_local:
            j = next((j for j in range(k + 1, len(trows)) if trows[j][1] >= u_rest), None)
            catch = trows[j][0] - R if j is not None else float("inf")
            for lim in (2000, 5000, 8000, 8500): c[lim] += catch > lim
            mx = max(mx, catch)
        n += 1; R += 100
    if n == 0: continue
    print(f"{s:20s} rt rows {len(rows):6d} thr rows {len(trows):3d} samples {n:4d}  >2 s {c[2000]/n:.3f}  >5 s {c[5000]/n:.3f}  >8 s {c[8000]/n:.4f}  >8.5 s {c[8500]/n:.4f}  max {mx:.0f} ms")
    n_all += n
    for l in c: tot[l] += c[l]
print("all: >2 s %.3f  >8 s %.4f  >8.5 s %.4f" % (tot[2000]/n_all, tot[8000]/n_all, tot[8500]/n_all))
