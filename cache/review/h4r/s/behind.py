"""How often a REST read would be ahead of the !bookTicker-fed local top after the grace.

For symbols captured on BOTH <s>@bookTicker (every change, real time) and !bookTicker (throttled) in
the same connection, the real-time stream stands in for REST (REST lastUpdateId == stream u, D12).
For a read at time r (every 100 ms over the capture), the model flags GAP at r+grace when the newest
!bookTicker id received by r+grace is below the newest real-time id received by r.
"""
import bisect, collections, sys
sys.path.insert(0, ".")
from load import D, files, load

for p in files():
    name = p.replace(D + "/", "")
    rt = collections.defaultdict(list)
    th = collections.defaultdict(list)
    for ts, stream, data in load(p):
        if not isinstance(data, dict) or data.get("e") != "bookTicker":
            continue
        ms = ts / 1e6
        if stream == "!bookTicker":
            th[data["s"]].append((ms, data["u"]))
        elif stream and stream.endswith("@bookTicker"):
            rt[data["s"]].append((ms, data["u"]))
    both = [s for s in rt if s in th and len(rt[s]) > 5]
    if not both:
        continue
    for sym in both:
        r_rows = sorted(rt[sym]); t_rows = sorted(th[sym])
        r_t = [a for a, _ in r_rows]; t_t = [a for a, _ in t_rows]
        r_max = []; m = -1
        for _, u in r_rows:
            m = max(m, u); r_max.append(m)
        t_max = []; m = -1
        for _, u in t_rows:
            m = max(m, u); t_max.append(m)
        def at(times, maxes, t):
            i = bisect.bisect_right(times, t) - 1
            return maxes[i] if i >= 0 else -1
        start = max(r_t[0], t_t[0]); end = min(r_t[-1], t_t[-1])
        res = {}
        for grace in (2000, 8000):
            n = flagged = 0
            longest = 0.0
            t = start
            while t + grace <= end:
                truth = at(r_t, r_max, t)
                local_later = at(t_t, t_max, t + grace)
                n += 1
                if local_later < truth:
                    flagged += 1
                t += 100
            res[grace] = (n, flagged)
        # longest stretch where throttled local is behind the realtime truth
        events = sorted([(a, 'r', u) for a, u in r_rows] + [(a, 't', u) for a, u in t_rows])
        tr = tl = -1; behind_since = None; longest = 0.0
        for a, k, u in events:
            if k == 'r': tr = max(tr, u)
            else: tl = max(tl, u)
            if tl < tr and behind_since is None: behind_since = a
            elif tl >= tr and behind_since is not None:
                longest = max(longest, a - behind_since); behind_since = None
        tail = (end - behind_since) if behind_since is not None else 0
        print(f"{name[-32:]:32s} {sym:14s} rt={len(r_rows):5d} th={len(t_rows):4d} "
              f"span={(end-start)/1000:5.0f}s  false-GAP share grace2s={res[2000][1]/max(1,res[2000][0]):6.1%} "
              f"grace8s={res[8000][1]/max(1,res[8000][0]):6.1%}  longest behind {longest/1000:5.1f}s (open at end {tail/1000:4.1f}s)")
