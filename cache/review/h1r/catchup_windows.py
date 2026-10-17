"""H1r: the moments R (ms after the first w1 frame) at which a REST read leaves a throttled-only state
behind for more than LIMIT ms, per symbol."""
import bisect, collections, gzip, json, sys
LIMIT = float(sys.argv[1])
D = "C:/Users/NSDAA/CRYPTO/.cache/design/ws-streams/w1_public_ctl.jsonl.gz"
rt = collections.defaultdict(list); thr = collections.defaultdict(list); first = None
for line in gzip.open(D, "rt", encoding="utf-8"):
    o = json.loads(line); m = o["m"]
    first = first if first is not None else o["r"] / 1e6
    if '"bookTicker"' not in m or not m.startswith('{"stream"'): continue
    doc = json.loads(m); d = doc["data"]
    (thr if doc["stream"] == "!bookTicker" else rt)[d["s"]].append((o["r"] / 1e6, d["u"], d["E"]))
print("first frame ms", first)
for s in sorted(rt):
    rows, trows = rt[s], thr.get(s, [])
    if len(trows) < 2: continue
    rts = [t for t, _, _ in rows]; tts = [t for t, _, _ in trows]
    R = max(rows[0][0], trows[0][0]) + 6000; end = min(rows[-1][0], trows[-1][0]) - 10000
    spans = []
    while R < end:
        i = bisect.bisect_right(rts, R) - 1; u_rest = rows[i][1]
        k = bisect.bisect_right(tts, R) - 1
        u_local = max(u for _, u, _ in trows[: k + 1]) if k >= 0 else -1
        if u_rest > u_local:
            j = next((j for j in range(k + 1, len(trows)) if trows[j][1] >= u_rest), None)
            catch = trows[j][0] - R if j is not None else 1e9
            if catch > LIMIT:
                if spans and R - spans[-1][1] <= 100: spans[-1][1] = R
                else: spans.append([R, R])
        R += 50
    if spans:
        print(s, [(round(a - first), round(b - first)) for a, b in spans])
