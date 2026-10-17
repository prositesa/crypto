"""Book-top silence: simulate the adaptive timeout T_s of MD-11 over captured per-symbol bookTicker."""

import collections
import math
import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h4/an")
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h4/clean/src")
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h4/clean")
from load import D, files, load

from tests.unit.domain.quality_support import POLICY as P
from trader_domain.market_quality import silence_limit_ms

USE_E = len(sys.argv) > 1 and sys.argv[1] == "E"
TAU = P.activity_window_s
FLOOR_RT = P.max_age_book_top_ms


def series(path, throttled_stream):
    per = collections.defaultdict(list)
    for ts, stream, data in load(path):
        if not isinstance(data, dict) or data.get("e") != "bookTicker":
            continue
        is_all = stream == "!bookTicker"
        if is_all != throttled_stream:
            continue
        per[data["s"]].append((data["E"] if USE_E else ts / 1e6, data.get("u")))
    return per


def simulate(times_ms, throttled):
    """times in ms (arrival), dedup by id handled by caller. Returns stats."""
    n = len(times_ms)
    span = (times_ms[-1] - times_ms[0]) / 1000.0
    if n < 30 or span < 20:
        return None
    mean_rate = (n - 1) / span
    # EWMA warm-started at the long-run mean
    w = mean_rate * TAU
    last = times_ms[0]
    worst_ratio = 0.0
    false_to = 0
    worst = None
    for t in times_ms[1:]:
        gap = (t - last) / 1000.0
        rate0 = w / TAU
        # within the gap: silence s, rate(s) = rate0*exp(-s/TAU); T_s(s) = silence_limit_ms(rate(s))
        if gap * 1000 > FLOOR_RT * 0.5:
            s = 0.0
            hit = None
            while s < gap:
                lim = silence_limit_ms(rate0 * math.exp(-s / TAU), throttled=throttled, policy=P) / 1000.0
                if s > lim:
                    hit = (s, lim)
                    break
                s += 0.01
            lim_end = silence_limit_ms(rate0 * math.exp(-gap / TAU), throttled=throttled, policy=P) / 1000.0
            ratio = gap / lim_end
            if ratio > worst_ratio:
                worst_ratio = ratio
                worst = (gap, lim_end, rate0)
            if hit is not None:
                false_to += 1
        w = w * math.exp(-gap / TAU) + 1
        last = t
    return n, span, mean_rate, worst_ratio, false_to, worst


rows = []
for p in files():
    name = p.replace(D + "/", "")
    for throttled_stream in (False, True):
        per = series(p, throttled_stream)
        for sym, v in per.items():
            seen = set()
            ts = []
            for t, u in v:
                if u in seen:
                    continue
                seen.add(u)
                ts.append(t)
            ts.sort()
            r = simulate(ts, throttled_stream)
            if r is not None:
                rows.append((name, sym, throttled_stream, *r))

print(f"{'file':40s} {'symbol':18s} {'thr':3s} {'n':>6s} {'span':>5s} {'rate/s':>8s} {'maxgap':>7s} {'T_s':>7s} {'gap/T_s':>7s} {'falseTO':>7s}")
for name, sym, thr, n, span, rate, ratio, fto, worst in sorted(rows, key=lambda r: -r[6]):
    if worst is None:
        continue
    print(
        f"{name[-40:]:40s} {sym[:18]:18s} {'T' if thr else 'R':3s} {n:6d} {span:5.0f} {rate:8.2f} "
        f"{worst[0]:7.2f} {worst[1]:7.2f} {ratio:7.2f} {fto:7d}"
    )
