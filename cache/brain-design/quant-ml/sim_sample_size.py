"""Scratch simulation (stdlib only): how many labelled forecasts before a weight can move?

Illustrative arithmetic for the brain design, NOT a performance claim about any AI.
Setup: 15-minute cadence, 3-class direction target at horizon h (UP / FLAT / DOWN with a dead
zone theta = 0.43 sigma_h, about a third each under a normal law). Returns are Student-t(4) noise
plus a small persistent AR(1) signal. Forecaster A knows the signal, B knows a noisy copy, C is the
climatology. We measure the per-forecast Brier differences, their autocorrelation (overlapping
horizons), the Newey-West effective n, and the n needed to detect the skill at 90 % one-sided with
80 % power.
"""

import math
import random
import statistics

SEED = 20261015
STEPS_PER_DAY = 96


def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def t4_unit(rng: random.Random) -> float:
    # Student-t with 4 degrees of freedom, scaled to unit variance (var of t4 is 2).
    z = rng.gauss(0.0, 1.0)
    chi = sum(rng.gauss(0.0, 1.0) ** 2 for _ in range(4))
    return z / math.sqrt(chi / 4.0) / math.sqrt(2.0)


def probs(mean: float, sd: float, theta: float) -> tuple[float, float, float]:
    p_down = norm_cdf((-theta - mean) / sd)
    p_up = 1.0 - norm_cdf((theta - mean) / sd)
    p_flat = max(0.0, 1.0 - p_up - p_down)
    p = [min(0.98, max(0.01, v)) for v in (p_up, p_flat, p_down)]
    s = sum(p)
    return (p[0] / s, p[1] / s, p[2] / s)


def brier(p: tuple[float, float, float], k: int) -> float:
    return sum((p[i] - (1.0 if i == k else 0.0)) ** 2 for i in range(3))


def logloss(p: tuple[float, float, float], k: int) -> float:
    return -math.log(max(0.01, p[k]))


def newey_west_neff(d: list[float], lag: int) -> tuple[float, float]:
    n = len(d)
    m = statistics.fmean(d)
    c = [x - m for x in d]
    g0 = sum(x * x for x in c) / n
    s = g0
    for k in range(1, lag + 1):
        gk = sum(c[i] * c[i - k] for i in range(k, n)) / n
        s += 2.0 * (1.0 - k / (lag + 1)) * gk
    return n * g0 / s, math.sqrt(g0)


def run(h_steps: int, beta: float, noise_b: float, days: int) -> dict[str, float]:
    rng = random.Random(SEED + h_steps)
    n_steps = days * STEPS_PER_DAY + h_steps + 1
    rho = 0.9
    x = [0.0] * n_steps
    for t in range(1, n_steps):
        x[t] = rho * x[t - 1] + math.sqrt(1 - rho * rho) * rng.gauss(0.0, 1.0)
    r = [beta * x[t] + t4_unit(rng) for t in range(n_steps)]  # 15m returns in sigma_15 units
    sig_h = math.sqrt(h_steps * (1.0 + beta * beta))
    theta = 0.43 * sig_h
    xb = [x[t] + noise_b * rng.gauss(0.0, 1.0) for t in range(n_steps)]
    shrink_b = 1.0 / (1.0 + noise_b * noise_b)
    sd_cond = math.sqrt(h_steps)  # noise part of the h-step sum
    da, db, dab, outs, la, lc = [], [], [], [], [], []
    clim = probs(0.0, sig_h, theta)
    for t in range(days * STEPS_PER_DAY):
        # forecast made at the end of step t; outcome is the sum of the next h_steps returns
        out = sum(r[t + 1 : t + 1 + h_steps])
        k = 0 if out > theta else (2 if out < -theta else 1)
        geo = sum(rho ** (j + 1) for j in range(h_steps))
        mean_a = beta * x[t] * geo
        mean_b = beta * xb[t] * shrink_b * geo
        pa = probs(mean_a, math.sqrt(sd_cond**2 + (beta**2) * 0.0 + 1e-12), theta)
        pb = probs(mean_b, sd_cond, theta)
        da.append(brier(clim, k) - brier(pa, k))
        db.append(brier(clim, k) - brier(pb, k))
        dab.append(brier(pb, k) - brier(pa, k))
        la.append(logloss(pa, k))
        lc.append(logloss(clim, k))
        outs.append(k)
    lag = h_steps - 1
    res: dict[str, float] = {}
    for name, d in (("A_vs_clim", da), ("B_vs_clim", db), ("A_vs_B", dab)):
        neff, sd = newey_west_neff(d, max(lag, 0))
        mean = statistics.fmean(d)
        # n_eff needed for a one-sided 90 % test with 80 % power: ((1.2816 + 0.8416) * sd / mean)^2
        need = ((1.2816 + 0.8416) * sd / mean) ** 2 if mean > 0 else float("inf")
        res[name + "_mean_dBS"] = mean
        res[name + "_sd_dBS"] = sd
        res[name + "_neff_ratio"] = neff / len(d)
        res[name + "_need_neff"] = need
        res[name + "_need_raw"] = need * len(d) / neff
    res["BS_clim"] = statistics.fmean(brier(clim, k) for k in outs)
    res["BSS_A"] = statistics.fmean(da) / res["BS_clim"]
    res["BSS_B"] = statistics.fmean(db) / res["BS_clim"]
    res["LL_clim"] = statistics.fmean(lc)
    res["LL_A"] = statistics.fmean(la)
    res["class_freq"] = tuple(round(outs.count(i) / len(outs), 3) for i in range(3))  # type: ignore[assignment]
    return res


if __name__ == "__main__":
    for h_steps, label in ((4, "h=1h"), (16, "h=4h")):
        for beta in (0.10, 0.20):
            res = run(h_steps, beta, noise_b=1.0, days=120)
            print(f"--- {label} beta={beta} (120 days, 1 symbol)")
            for key, val in res.items():
                if isinstance(val, float):
                    print(f"  {key:22s} {val:10.4f}")
                else:
                    print(f"  {key:22s} {val}")
