"""Scratch (stdlib only): group-sequential boundaries, fast break detector, shrinkage n0, design effect,
and days-to-decision at assumed trade rates. Illustrative arithmetic only."""
import math, random, statistics
from statistics import NormalDist
ND = NormalDist()

def siegmund(drift, h):
    b = h + 1.166
    return b * b if abs(drift) < 1e-12 else (math.exp(-2 * drift * b) + 2 * drift * b - 1) / (2 * drift * drift)

# 1. O'Brien-Fleming shape boundaries c/sqrt(k/K), one-sided alpha, K equal looks, by simulation of Brownian motion
def obf(K, alpha, sims=200000, seed=1):
    rng = random.Random(seed)
    maxes = []
    for _ in range(sims):
        s = 0.0; m = -1e9
        for k in range(1, K + 1):
            s += rng.gauss(0, 1)
            z = s / math.sqrt(k)
            m = max(m, z * math.sqrt(k / K))  # z_k >= c / sqrt(k/K)  <=>  z_k sqrt(k/K) >= c
        maxes.append(m)
    maxes.sort()
    c = maxes[int((1 - alpha) * sims)]
    return [c / math.sqrt(k / K) for k in range(1, K + 1)]
for K in (3, 4):
    for a in (0.05, 0.025):
        print(f"OBF K={K} one-sided alpha={a}: z boundaries " + ", ".join(f"{z:.3f}" for z in obf(K, a)))

# 2. Fast break detector: k for a drop from mu0 to mu_bad, h chosen for ARL0 about 300-600
s0 = 1.333
for mu0, mubad, h in ((0.10, -0.50, 6.0), (0.10, -0.50, 7.0), (0.10, -0.50, 8.0)):
    k = (mu0 - mubad) / (2 * s0)
    row = [f"ARL0 {siegmund(-k, h):.0f}"]
    for mu in (0.0, -0.20, -0.50, -1.0):
        row.append(f"mu={mu:+.2f}: {siegmund((mu0 - mu) / s0 - k, h):.0f}")
    print(f"fast CUSUM mu0={mu0} bad={mubad} k={k:.3f} h={h}: " + ", ".join(row))
# Slow detector (throttle h1, off h2) for completeness
k = 0.15 / (2 * s0)
for h in (12.0, 16.0):
    print(f"slow CUSUM k={k:.4f} h={h}: ARL0 {siegmund(-k, h):.0f}, mu=0: {siegmund(0.10/s0 - k, h):.0f}, mu=-0.05: {siegmund(0.15/s0 - k, h):.0f}, mu=-0.15: {siegmund(0.25/s0 - k, h):.0f}")

# 3. Shrinkage prior strength n0 = sigma^2 / tau_between^2
for tb in (0.05, 0.08, 0.10, 0.15):
    print(f"tau_between={tb}R -> n0 = {s0**2 / tb**2:.0f} trades (cell weight at n=100: {100/(100 + s0**2/tb**2):.2f})")

# 4. Design effect for clustered shadow samples: DEFF = 1 + (m - 1) icc
for m in (2, 5, 10):
    print("DEFF m=%d: " % m + ", ".join(f"icc {icc}: {1 + (m - 1) * icc:.1f}" for icc in (0.1, 0.3, 0.5)))

# 5. Days to decision. Effective per-rule samples per day (book, shadow-thinned).
need = {
    "break detect (+0.10 -> -0.50R), fast CUSUM h=7": 27,
    "throttle (+0.10 -> -0.05R), CUSUM h=12": 114,
    "off (+0.10 -> -0.05R), CUSUM h=16": 170,
    "recover: mixture LCB>0 at true +0.20R (a=0.10)": 360,
    "param tweak promote, paired NEAR, delta 0.10R (mSPRT median)": 312,
    "param tweak promote, paired NEAR, delta 0.20R (mSPRT median)": 108,
    "regime cell usable (n_eff 50 + shrinkage)": 50,
    "new rule forward gate, fixed n for 0.20R at a=0.05, power 0.8": 279,
}
rates = {"low (book 10/day, shadow 4 eff/rule/day)": (1.0, 4.0),
         "mid (book 30/day, shadow 12 eff/rule/day)": (3.0, 12.0),
         "high (book 100/day, shadow 40 eff/rule/day)": (10.0, 40.0)}
print()
print("Days per rule (10 active rules; book = own trades of the rule; shadow = thinned shadow samples)")
for name, n in need.items():
    cells = []
    for rn, (book, shadow) in rates.items():
        cells.append(f"{rn.split(' ')[0]}: book {n/book:6.1f} d, shadow {n/shadow:5.1f} d")
    print(f"{name:66s} n={n:4d} | " + " | ".join(cells))
