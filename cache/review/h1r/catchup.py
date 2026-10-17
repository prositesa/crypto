"""H1r: catch-up time of the THROTTLED !bookTicker after a REST read at a random moment R.
REST at R carries the newest update id (the real-time stream's newest u at R, plan D12). A symbol
fed only by !bookTicker catches up when a throttled row with u >= that id arrives. Sampled every
100 ms over w1 (both streams on one connection, 9 symbols, 72 s)."""
import bisect, collections, gzip, json
D = "C:/Users/NSDAA/CRYPTO/.cache/design/ws-streams/w1_public_ctl.jsonl.gz"
rt = collections.defaultdict(list); thr = collections.defaultdict(list)
for line in gzip.open(D, "rt", encoding="utf-8"):
    o = json.loads(line); m = o["m"]
    if '"bookTicker"' not in m or not m.startswith('{"stream"'): continue
    doc = json.loads(m); d = doc["data"]
    (thr if doc["stream"] == "!bookTicker" else rt)[d["s"]].append((o["r"] / 1e6, d["u"]))
tot = collections.Counter(); n_all = 0; worst = {}
for s in sorted(rt):
    rows, trows = rt[s], thr.get(s, [])
    if len(trows) < 2: continue
    rts = [t for t, _ in rows]
    start, end = max(rows[0][0], trows[0][0]) + 6000, min(rows[-1][0], trows[-1][0]) - 10000
    held_thr_ts = [t for t, _ in trows]
    c = collections.Counter(); n = 0; mx = 0
    R = start
    while R < end:
        i = bisect.bisect_right(rts, R) - 1
        u_rest = rows[i][1]
        # local id (throttled) at R
        k = bisect.bisect_right(held_thr_ts, R) - 1
        u_local = max(u for _, u in trows[: k + 1]) if k >= 0 else -1
        if u_rest > u_local:
            j = next((j for j in range(k + 1, len(trows)) if trows[j][1] >= u_rest), None)
            catch = (trows[j][0] - R) if j is not None else float("inf")
            for lim in (2000, 2500, 5000, 8000, 8500):
                if catch > lim: c[lim] += 1
            mx = max(mx, catch)
        n += 1
        R += 100
    if n == 0: continue
    print(f"{s:16s} samples {n:5d}", " share catch-up > 2 s %.3f  > 2.5 s %.3f  > 5 s %.3f  > 8 s %.4f  > 8.5 s %.4f  max %.0f ms" % tuple([c[l] / n for l in (2000, 2500, 5000, 8000, 8500)] + [mx]))
    n_all += n
    for l in c: tot[l] += c[l]
print("all symbols: share of reconcile moments where the throttled-only state is still behind REST after 2 s %.3f, 8 s %.4f, 8.5 s %.4f" % (tot[2000] / n_all, tot[8000] / n_all, tot[8500] / n_all))
