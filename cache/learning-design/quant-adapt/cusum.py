"""Scratch (stdlib only): CUSUM threshold calibration on the bracket R model of rmodel.py.

Siegmund's approximation (normal increments): ARL ~ (exp(-2 D b) + 2 D b - 1) / (2 D^2), b = h + 1.166,
D = drift of the CUSUM increment (x - k) per step in sd units. Checked against Monte Carlo on the
non-normal bracket model.
"""

import math
import random
import statistics
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rmodel import make_sampler, moments, arl  # noqa: E402

SEED = 20261016


def siegmund(drift: float, h: float) -> float:
    b = h + 1.166
    if abs(drift) < 1e-12:
        return b * b
    return (math.exp(-2 * drift * b) + 2 * drift * b - 1) / (2 * drift * drift)


def calibrate(mu0: float, mu1: float, b_tp: float, cost: float, hs, mus, runs: int) -> None:
    rng = random.Random(SEED)
    d0, _ = make_sampler(mu0, b_tp, cost)
    m0, s0, _, _ = moments(d0, 200_000, rng)
    k = (mu0 - mu1) / (2 * s0)
    print(f"-- reference mu0={mu0:+.2f}, design bad level mu1={mu1:+.2f}, sd0={s0:.3f}, k={k:.4f} (b={b_tp}, cost={cost})")
    for h in hs:
        cells = []
        for mu in mus:
            d, _ = make_sampler(mu, b_tp, cost)
            drift = (mu0 - mu) / s0 - k
            cap = 6000
            a_mean, a_med, capped = arl(d, mu0, s0, k, h, runs, cap, SEED + int(h * 7) + int((mu + 1) * 1000))
            cells.append(f"mu={mu:+.2f}: MC {a_mean:6.0f} (med {a_med:5.0f}{', capped ' + str(capped) if capped else ''}) Sieg {siegmund(drift, h):6.0f}")
        print(f"  h={h:5.1f} | " + " | ".join(cells))


if __name__ == "__main__":
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 600
    mus = (0.10, 0.05, 0.0, -0.05, -0.15)
    # Detector D1 (throttle): reference = the edge accepted at the last gate, bad level = net zero minus a margin.
    calibrate(0.10, -0.05, 2.0, 0.05, (8.0, 12.0, 16.0), mus, runs)
    # Detector D1 with a larger designed shift (faster for big drops, slower for small ones).
    calibrate(0.10, -0.20, 2.0, 0.05, (6.0, 9.0, 12.0), mus, runs)
    # Reference at a smaller accepted edge.
    calibrate(0.05, -0.10, 2.0, 0.05, (8.0, 12.0, 16.0), (0.05, 0.0, -0.05, -0.10, -0.20), runs)
