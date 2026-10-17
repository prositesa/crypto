"""1m burst first look on the liquid majors already on disk (.cache/research/klines/*-120d.json; no network).

Rows are [open_ms, open, close, volume] (no high/low). Event at minute t: |ln(C_t/C_t-1)| >= k x sigma, sigma the
std of the previous 1440 one-minute returns, and base volume_t >= m x median of the previous 1440 minutes; one hour
declustering. Continuation measured from the CLOSE of minute t (late proxy) and from the close of t+1 (one more minute
of delay) to h minutes later, in bps gross. Research only.
"""

import json
import math
import statistics
from pathlib import Path

K = Path(__file__).resolve().parents[2] / "research" / "klines"
SYMS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT")
LOOK = 1440
HOLDS = (1, 5, 15, 60)


def main() -> None:
    for k, m in ((6, 3), (8, 5)):
        pooled = {h: [] for h in HOLDS}
        pooled_d = {h: [] for h in HOLDS}
        days = 0.0
        for s in SYMS:
            p = K / f"{s}-120d.json"
            if not p.exists():
                continue
            rows = json.loads(p.read_text())
            c = [r[2] for r in rows]
            v = [r[3] for r in rows]
            r = [0.0] + [math.log(c[i] / c[i - 1]) for i in range(1, len(c))]
            days += (len(c) - LOOK) / 1440
            last = -10**9
            # running stats over the previous LOOK returns
            for t in range(LOOK + 1, len(c) - max(HOLDS) - 1):
                if t - last <= 60:
                    continue
                if abs(r[t]) < 0.003 and k * 0.0003 > abs(r[t]):
                    continue  # cheap pre-filter: below any plausible threshold
                win = r[t - LOOK:t]
                sd = statistics.pstdev(win)
                if sd <= 0 or abs(r[t]) < k * sd:
                    continue
                if v[t] < m * statistics.median(v[t - LOOK:t]):
                    continue
                last = t
                sg = 1 if r[t] > 0 else -1
                for h in HOLDS:
                    pooled[h].append(sg * math.log(c[t + h] / c[t]) * 1e4)
                    pooled_d[h].append(sg * math.log(c[t + 1 + h] / c[t + 1]) * 1e4)
        n = len(pooled[HOLDS[0]])
        if not n:
            print(f"k={k} m={m}: no events")
            continue
        def fmt(d):
            out = []
            for h in HOLDS:
                xs = d[h]
                sd = statistics.stdev(xs) if len(xs) > 2 else 0
                t = statistics.fmean(xs) / (sd / math.sqrt(len(xs))) if sd else 0
                out.append(f"{h}m {statistics.fmean(xs):+6.1f} (t {t:+.1f})")
            return " | ".join(out)
        print(f"k={k} m={m}: n={n} ({n / days:.2f}/symbol-day) from close t: {fmt(pooled)}")
        print(f"            from close t+1: {fmt(pooled_d)}")


if __name__ == "__main__":
    main()
