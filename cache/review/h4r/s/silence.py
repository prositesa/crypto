"""MD-11 adaptive silence limit vs captured real-time book-top gaps (per-symbol <s>@bookTicker).

The hub's ActivityRate is an EWMA (tau = data.activity_window_s = 300 s) of APPLIED top changes;
a capture is 30-90 s long, so the EWMA is started warm at the capture's mean rate and then run over
the capture exactly like trader_domain.market_quality.ActivityRate. T_s = clamp(max(floor, k/rate),
floor, cap) with floor 2000 ms (REALTIME), k 12, cap 180 s. A silence beyond T_s needs a REST proof
taken AFTER the silence began (proofs come every 60 s), else the top is STALE (and the hysteresis
then holds STALE for data.clear_hold_s = 30 s after the next change).
"""
import collections, math, sys
sys.path.insert(0, ".")
from load import D, files, load

K, FLOOR, CAP, TAU = 12, 2000.0, 180_000.0, 300_000.0

def limit_ms(rate_per_s):
    eff = max(rate_per_s, 1 / (CAP / 1000))
    return min(max(math.ceil(K / eff * 1000), FLOOR), CAP)

seen = set()
out = []
for p in files():
    name = p.replace(D + "/", "")
    per = collections.defaultdict(list)
    for ts, stream, data in load(p):
        if isinstance(data, dict) and data.get("e") == "bookTicker" and stream and stream.endswith("@bookTicker") and stream != "!bookTicker":
            per[data["s"]].append((ts / 1e6, data["u"]))
    for sym, rows in per.items():
        rows.sort()
        # distinct changes only (the store drops duplicates by id)
        t = []; last = -1
        for ms, u in rows:
            if u > last:
                t.append(ms); last = u
        if len(t) < 20:
            continue
        span = t[-1] - t[0]
        mean_rate = (len(t) - 1) / (span / 1000)
        weight = mean_rate * TAU / 1000  # warm EWMA at the mean rate
        prev = t[0]
        episodes = []
        for ms in t[1:]:
            gap = ms - prev
            # rate at the start of the silence (just after observing prev), decays during the gap;
            # the limit is re-evaluated each pass, so the effective limit at silence s is computed on the decayed rate
            # find the first s where s > limit(rate * exp(-s/tau))
            s = FLOOR
            hit = None
            while s <= gap:
                r = weight * math.exp(-s / TAU) / (TAU / 1000)
                if s > limit_ms(r):
                    hit = s; break
                s += 100
            if hit is not None:
                episodes.append((gap, hit))
            weight = weight * math.exp(-gap / TAU) + 1
            prev = ms
        beyond = sum(g - h for g, h in episodes)
        lim0 = limit_ms(mean_rate)
        out.append((len(episodes), name[-34:], sym, len(t), span / 1000, mean_rate, lim0, max(b - a for a, b in zip(t, t[1:])), beyond / 1000))
print(f"{'episodes':>8} {'capture':34} {'symbol':14} {'changes':>7} {'span s':>6} {'rate/s':>7} {'T_s ms':>7} {'max gap ms':>10} {'s beyond':>8}")
for row in sorted(out, key=lambda r: (-r[0], -r[7])):
    print(f"{row[0]:8d} {row[1]:34} {row[2]:14} {row[3]:7d} {row[4]:6.0f} {row[5]:7.2f} {row[6]:7.0f} {row[7]:10.0f} {row[8]:8.1f}")
tot_ep = sum(r[0] for r in out); tot_span = sum(r[4] for r in out)
print(f"TOTAL episodes {tot_ep} over {tot_span/60:.1f} symbol-minutes of capture -> {tot_ep/(tot_span/3600):.1f} per symbol-hour")
