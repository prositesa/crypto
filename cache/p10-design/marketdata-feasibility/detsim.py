"""When would each stream have shown the 1% onset of the seven moves? Exchange-side delays only
(add about 0.13-0.15 s transit to every figure). kline: push on a trade if >= 250 ms since the last push,
else at last push + 250 ms with the latest price; aggTrade: E = T + 110..150 ms (LIVE); ticker array:
one frame per second at an unknown phase (averaged over 10 phases)."""
import json, glob, bisect, statistics
for p in sorted(glob.glob("rest/agg2/*.json")):
    rows = json.load(open(p))
    name = p.replace("\\", "/").split("/")[-1][:-5]
    t0 = int(name.split("_")[1])
    ts = [r["T"] for r in rows]; px = [float(r["p"]) for r in rows]
    i0 = bisect.bisect_left(ts, t0)
    base = statistics.median(px[max(0, i0 - 200):i0] or px[:50])
    win = range(i0, len(px))
    up = max(px[i] for i in win) / base - 1; dn = min(px[i] for i in win) / base - 1
    s = 1 if abs(up) >= abs(dn) else -1
    on = next(i for i in win if s * (px[i] / base - 1) >= 0.01)
    t_on = ts[on]
    # kline push simulation from a quiet start 2 s before onset
    last_push = -10**15; pushes = []
    j = bisect.bisect_left(ts, t_on - 2000)
    pending = None
    for k in range(j, len(ts)):
        t = ts[k]
        while pending is not None and pending <= t:
            # deferred push at pending time with latest price before it
            q = bisect.bisect_right(ts, pending) - 1
            pushes.append((pending, px[q])); last_push = pending; pending = None
        if t - last_push >= 250:
            pushes.append((t, px[k])); last_push = t
        elif pending is None:
            pending = last_push + 250
        if t > t_on + 5000:
            break
    kl = next((t for t, x in pushes if t >= t_on and s * (x / base - 1) >= 0.01), None)
    # array frames
    arr = []
    for ph in range(0, 1000, 100):
        f = ((t_on - ph) // 1000 + 1) * 1000 + ph
        while True:
            q = bisect.bisect_right(ts, f) - 1
            if s * (px[q] / base - 1) >= 0.01:
                arr.append(f - t_on); break
            f += 1000
    print(f"{name}: kline shows the 1% onset after {kl - t_on} ms; aggTrade after 110-150 ms; ticker array after {statistics.mean(arr):.0f} ms on average (range {min(arr)}-{max(arr)})")
