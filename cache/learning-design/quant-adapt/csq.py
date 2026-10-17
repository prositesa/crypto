"""Scratch (stdlib only): anytime-valid expectancy bounds on per-trade net R.

PrPl-EB confidence sequence, Waudby-Smith and Ramdas (arXiv 2010.09686 v7, Theorem 2, eq. 15), on
x = (clip(R, L, U) - L) / (U - L) in [0, 1]:
  lambda_t = min(sqrt(2 log(2/alpha) / (sigma2_{t-1} t log(1+t))), c)
  sigma2_t = (1/4 + sum (x_i - mu_i)^2) / (t + 1);  mu_t = (1/2 + sum x_i) / (t + 1)
  v_i = 4 (x_i - mu_{i-1})^2;  psi_E(l) = (-log(1 - l) - l) / 4
  CS_t = sum(l_i x_i)/sum(l_i) +/- (log(2/alpha) + sum v_i psi_E(l_i)) / sum(l_i), running intersection.
Reports the median number of trades until the lower bound > 0 (edge proven) or the upper bound < 0
(negative edge proven), on the bracket model of rmodel.py. Also the plain fixed-n t bound for comparison.
"""

import math
import os
import random
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rmodel import make_sampler  # noqa: E402

L, U = -6.0, 10.0
ALPHA = 0.10  # two-sided: 95% one-sided each side
C = 0.5


def first_cross(draw, rng, n_max, side):
    log2a = math.log(2 / ALPHA)
    s_x = 0.0
    s_dev = 0.0
    s_lam = 0.0
    s_lamx = 0.0
    s_vpsi = 0.0
    mu_prev = 0.5
    sig2_prev = 0.25
    lo_run, hi_run = -1e9, 1e9
    for t in range(1, n_max + 1):
        r = min(U, max(L, draw(rng)))
        x = (r - L) / (U - L)
        lam = min(math.sqrt(2 * log2a / (sig2_prev * t * math.log(1 + t))), C)
        v = 4 * (x - mu_prev) ** 2
        psi = (-math.log(1 - lam) - lam) / 4
        s_lam += lam
        s_lamx += lam * x
        s_vpsi += v * psi
        center = s_lamx / s_lam
        half = (log2a + s_vpsi) / s_lam
        lo_run = max(lo_run, center - half)
        hi_run = min(hi_run, center + half)
        # update predictable estimates for the next step
        s_x += x
        mu_t = (0.5 + s_x) / (t + 1)
        s_dev += (x - mu_t) ** 2
        sig2_prev = (0.25 + s_dev) / (t + 1)
        mu_prev = mu_t
        lo_r = lo_run * (U - L) + L
        hi_r = hi_run * (U - L) + L
        if side == "lcb" and lo_r > 0:
            return t
        if side == "ucb" and hi_r < 0:
            return t
    return None


def main() -> None:
    sims = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    rng = random.Random(20261018)
    print(f"PrPl-EB CS, alpha={ALPHA} two-sided, R clipped to [{L}, {U}], bracket b=2 cost 0.05")
    for mu, side in ((0.30, "lcb"), (0.20, "lcb"), (0.15, "lcb"), (0.10, "lcb"), (-0.10, "ucb"), (-0.20, "ucb"), (-0.30, "ucb"), (-0.50, "ucb")):
        draw, _ = make_sampler(mu, 2.0, 0.05) if mu > -0.45 else make_sampler(-0.45, 2.0, 0.05)
        ns = [first_cross(draw, rng, 6000, side) for _ in range(sims)]
        got = [n for n in ns if n is not None]
        med = statistics.median(got) if got else float("nan")
        p80 = sorted(got)[int(0.8 * len(got))] if len(got) >= 5 else float("nan")
        # fixed-n one-sided 95% z bound needs n = (1.645 sd / mu)^2 to cross at the true mean (50% power)
        print(f"mu={mu:+.2f} {side}: crossed in {len(got)/sims:.2f} of runs by 6000; median n {med:.0f}, 80th pct {p80}; fixed-n z (50% power) n={((1.645 * 1.33 / abs(mu)) ** 2):.0f}")


if __name__ == "__main__":
    main()
