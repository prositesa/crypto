"""Planning tables for the Phase 12-13 validation design (stdlib only, seeded, no network).

1. Deflated-Sharpe hurdle: SR0 and the per-episode mean net R needed for DSR >= 0.95, by trials N and n_eff T.
2. Monte Carlo max drawdown in R (iid shuffle versus stationary bootstrap of a regime-switching series).
3. Anytime-valid paper stage: stopping time of the one-sided EB e-process of learning plan 5.5 (alpha 0.05).
4. Exact combinatorics: CPCV splits and paths, CSCV combinations.
"""

import math
import random
import statistics
from math import comb

EULER = 0.5772156649015329


def ncdf(x):
    return 0.5 * math.erfc(-x / math.sqrt(2))


def ninv(p):
    lo, hi = -12.0, 12.0
    for _ in range(200):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if ncdf(mid) < p else (lo, mid)
    return (lo + hi) / 2


def emax(n):
    return (1 - EULER) * ninv(1 - 1 / n) + EULER * ninv(1 - 1 / (n * math.e))


def sr_needed(n_trials, t, sk=0.0, ku=3.0, target=0.95):
    sr0 = math.sqrt(1 / t) * emax(n_trials)  # sampling-variance V[SR] = 1/T (null, iid)
    lo, hi = sr0, sr0 + 5
    for _ in range(200):
        mid = (lo + hi) / 2
        den = 1 - sk * mid + (ku - 1) / 4 * mid * mid
        p = ncdf((mid - sr0) * math.sqrt(t - 1) / math.sqrt(den))
        lo, hi = (mid, hi) if p < target else (lo, mid)
    return sr0, (lo + hi) / 2


def table1():
    print("1. DSR hurdle (V[SR] = 1/T, normal returns; mean_R = SR x 1.3R sd)")
    print("   N trials | T=n_eff | E[max z] | SR0 | SR needed | mean net R needed at sd 1.3R")
    for n in (10, 100, 1000, 10000, 100000):
        for t in (200, 500, 1000, 2000, 5000):
            sr0, need = sr_needed(n, t)
            print(f"   {n:>6} | {t:>5} | {emax(n):.3f} | {sr0:.4f} | {need:.4f} | {need * 1.3:.3f}")
    # fat tails: skew -1, kurtosis 8 at T=1000, N=1000
    sr0, need = sr_needed(1000, 1000, -1.0, 8.0)
    print(f"   N=1000 T=1000 skew -1 kurt 8: SR0 {sr0:.4f} needed {need:.4f} ({need * 1.3:.3f} R)")


def maxdd(path):
    peak, dd, eq = 0.0, 0.0, 0.0
    for x in path:
        eq += x
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return dd


def stationary_bootstrap(x, b, rng):
    n = len(x)
    out = []
    i = rng.randrange(n)
    while len(out) < n:
        out.append(x[i])
        if rng.random() < 1 / b:
            i = rng.randrange(n)
        else:
            i = (i + 1) % n
    return out


def table2():
    print("2. Monte Carlo max drawdown in R over one year of trades (sd 1.3R)")
    rng = random.Random(12)
    for mu in (0.10, 0.20):
        for n in (500, 2000):
            # a realised series with regime persistence: mean alternates +2mu / -0 in blocks of 50
            base = []
            k = 0
            while len(base) < n:
                m = 1.0 if k % 2 == 0 else -1.0  # alternating regimes, blocks of 50
                base += [rng.gauss(m * 0.3, 1.3) for _ in range(50)]
                k += 1
            base = base[:n]
            bm, bs = statistics.fmean(base), statistics.pstdev(base)
            base = [mu + (x - bm) * 1.3 / bs for x in base]  # exact mean mu, sd 1.3
            iid, sb = [], []
            for _ in range(1000):
                p = base[:]
                rng.shuffle(p)
                iid.append(maxdd(p))
                sb.append(maxdd(stationary_bootstrap(base, 50, rng)))
            iid.sort()
            sb.sort()
            print(f"   mu {mu} R, n {n}: shuffle p50 {iid[500]:.1f} p95 {iid[950]:.1f} | stationary bootstrap b=50 p50 {sb[500]:.1f} p95 {sb[950]:.1f} R")


def eprocess_stop(mu, sd, alpha, nmax, rng, clip=3.0):
    s_lam = 0.0
    log_e = 0.0
    sx = 0.0
    sv = 0.25
    mu_hat = 0.5
    for t in range(1, nmax + 1):
        sig2 = sv / t
        lam = min(math.sqrt(2 * math.log(2 / alpha) / (sig2 * t * math.log(1 + t))), 0.75)
        r = max(-clip, min(clip, rng.gauss(mu, sd)))
        x = (r + clip) / (2 * clip)
        v = 4 * (x - mu_hat) ** 2
        psi = (-math.log(1 - lam) - lam) / 4
        log_e += lam * (x - 0.5) - v * psi
        sx += x
        sv += (x - mu_hat) ** 2
        mu_hat = (0.5 + sx) / (t + 1)
        if log_e >= math.log(1 / alpha):
            return t
    return None


def table3():
    print("3. Paper stage: observations until the one-sided EB e-process rejects 'mean <= 0' at alpha 0.05 (sd 1.3R, clip 3R)")
    rng = random.Random(7)
    for mu in (0.0, 0.10, 0.20, 0.30):
        stops = [eprocess_stop(mu, 1.3, 0.05, 6000, rng) for _ in range(300)]
        hit = sorted(s for s in stops if s is not None)
        frac = len(hit) / len(stops)
        if hit:
            med = hit[len(hit) // 2] if frac >= 0.5 else None
            p90 = hit[int(0.9 * len(stops))] if frac >= 0.9 else None
        else:
            med = p90 = None
        print(f"   mu {mu:.2f}: rejected within 6000 in {frac:.3f}; median stop {med}; 90th pct {p90}")


def table4():
    print("4. Combinatorics")
    for n, k in ((10, 2), (6, 2), (8, 2)):
        print(f"   CPCV N={n} k={k}: splits {comb(n, k)}, paths {k * comb(n, k) // n}, each group tested {comb(n - 1, k - 1)} times")
    for s in (8, 10, 12, 16):
        print(f"   CSCV S={s}: combinations {comb(s, s // 2)}")


if __name__ == "__main__":
    import sys
    if "dd" in sys.argv:
        table2()
    else:
        table1()
        table4()
        table2()
        table3()
