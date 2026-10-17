"""Scratch: (a) PrPl-EB with a tighter a-priori range [-6, 5]; (b) the normal-mixture (Robbins) boundary
half-width w_n = sqrt(2 s^2 (s^2 + n tau^2) / (n^2 tau^2) * (log(1/a) + 0.5 log(1 + n tau^2 / s^2))),
one-sided level a; the trade count n at which w_n < |mu| (crossing at the true mean, about 50% power)."""
import math, os, sys, random, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import csq
from rmodel import make_sampler

def mix_width(n, s, tau, a):
    return math.sqrt(2 * s * s * (s * s + n * tau * tau) / (n * n * tau * tau) * (math.log(1 / a) + 0.5 * math.log(1 + n * tau * tau / (s * s))))

def n_cross(mu, s, tau, a):
    for n in range(2, 200000):
        if mix_width(n, s, tau, a) < abs(mu):
            return n
    return None

csq.L, csq.U = -6.0, 5.0
rng = random.Random(7)
print("PrPl-EB, range [-6, 5]:")
for mu, side in ((0.20, "lcb"), (0.15, "lcb"), (-0.20, "ucb"), (-0.30, "ucb")):
    d, _ = make_sampler(mu, 2.0, 0.05)
    ns = [csq.first_cross(d, rng, 6000, side) for _ in range(200)]
    got = [n for n in ns if n]
    print(f"  mu={mu:+.2f} {side}: median n {statistics.median(got):.0f}")
print("Normal-mixture boundary, s=1.33, one-sided a=0.05:")
for tau in (0.05, 0.10, 0.20):
    print(f"  tau={tau}: " + ", ".join(f"|mu|={m}: n={n_cross(m, 1.33, tau, 0.05)}" for m in (0.10, 0.15, 0.20, 0.30, 0.50)))
