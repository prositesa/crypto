"""Scratch (stdlib only): champion vs challenger sequential tests on paired per-signal differences.

d_i = R_challenger_i - R_champion_i on the same signal (shadow pairing). Two pairing regimes:
  NEAR: challenger = a parameter neighbour; 60% of signals give identical trades (d = 0).
  FAR : a different rule; d is the difference of two independent bracket outcomes.
Monitoring after every observation up to n_max. Compared:
  naive : one-sided t-test (z) looked at every 20 observations, reject if z > 1.645
  msprt : one-sided normal-mixture SPRT (Robbins 1970; Johari et al.), reject when Lambda >= 1/alpha
          and mean > 0; sigma is the running sd (plug-in, after a 30-observation burn-in)
  bayes : N(0, tau^2) prior, stop when P(delta > 0 | data) > 0.95, checked every observation
  fixed : one look at n_fixed (power 0.80 at the design effect)
Illustrative only.
"""

import math
import random
import statistics
import sys

SEED = 20261017
ALPHA = 0.05
Z05 = 1.6449


def phi(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def draw_bracket(rng: random.Random, mu: float) -> float:
    # zero-cost-normalised bracket: +2 / -1 / time exit, mean shifted to mu (b=2, cost 0.05 as in rmodel)
    p_time, p_gap = 0.2, 0.02
    e_sl = (1 - p_gap) * -1.0 + p_gap * -2.0
    p_tp = (mu + 0.05 - p_time * 0.1 - (1 - p_time) * e_sl) / (2.0 - e_sl)
    u = rng.random()
    if u < p_tp:
        r = 2.0
    elif u < 1 - p_time:
        r = rng.uniform(-2.5, -1.5) if rng.random() < p_gap else -1.0
    else:
        r = min(2.0, max(-1.0, rng.gauss(0.1, 0.4)))
    return r - 0.05


def draw_d(rng: random.Random, regime: str, delta: float) -> float:
    if regime == "NEAR":
        if rng.random() < 0.6:
            return 0.0
        # the 40% that differ carry the whole effect: mean delta / 0.4, sd 1.0 R
        return delta / 0.4 + rng.gauss(0.0, 1.0)
    return draw_bracket(rng, 0.10 + delta) - draw_bracket(rng, 0.10)


def log_lambda(n: int, mean: float, sd: float, tau: float) -> float:
    # normal mixture N(0, tau^2) over the effect, known variance sd^2 (closed form of the Gaussian integral)
    s2 = sd * sd
    v = s2 + n * tau * tau
    return 0.5 * math.log(s2 / v) + (n * n * tau * tau * mean * mean) / (2 * s2 * v)


def run_one(rng, regime, delta, n_max, n_fixed, tau_m, tau_b):
    s = 0.0
    ss = 0.0
    res = {"naive": None, "msprt": None, "bayes": None, "fixed": None}
    thr = math.log(1 / ALPHA)
    for n in range(1, n_max + 1):
        x = draw_d(rng, regime, delta)
        s += x
        ss += x * x
        mean = s / n
        if n >= 2:
            var = max((ss - n * mean * mean) / (n - 1), 1e-9)
            sd = math.sqrt(var)
        else:
            continue
        if res["naive"] is None and n % 20 == 0 and mean / (sd / math.sqrt(n)) > Z05:
            res["naive"] = n
        if n >= 30:
            if res["msprt"] is None and mean > 0 and log_lambda(n, mean, sd, tau_m) >= thr:
                res["msprt"] = n
            if res["bayes"] is None:
                s2 = var
                post_var = s2 * tau_b * tau_b / (s2 + n * tau_b * tau_b)
                post_mean = n * mean * tau_b * tau_b / (s2 + n * tau_b * tau_b)
                if 1 - phi(-post_mean / math.sqrt(post_var)) > 0.95:
                    res["bayes"] = n
        if n == n_fixed and mean / (sd / math.sqrt(n)) > Z05:
            res["fixed"] = n
    return res


def sigma_d(regime: str, rng: random.Random) -> float:
    xs = [draw_d(rng, regime, 0.0) for _ in range(200_000)]
    return statistics.pstdev(xs)


def main() -> None:
    sims = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    n_max = 2000
    rng = random.Random(SEED)
    for regime in ("NEAR", "FAR"):
        sd = sigma_d(regime, rng)
        print(f"== regime {regime}: sd of paired difference = {sd:.3f} R ==")
        for delta in (0.0, 0.05, 0.10, 0.20):
            n_fixed = int(((Z05 + 0.8416) * sd / 0.10) ** 2) + 1  # sized for a 0.10 R effect
            n_fixed = min(n_fixed, n_max)
            tau_m = 0.10
            tau_b = 0.10
            hits = {k: [] for k in ("naive", "msprt", "bayes", "fixed")}
            for _ in range(sims):
                r = run_one(rng, regime, delta, n_max, n_fixed, tau_m, tau_b)
                for k, v in r.items():
                    hits[k].append(v)
            cells = []
            for k in ("naive", "msprt", "bayes", "fixed"):
                stops = [v for v in hits[k] if v is not None]
                rate = len(stops) / sims
                med = statistics.median(stops) if stops else float("nan")
                cells.append(f"{k}: reject {rate:5.3f} median n {med:6.0f}")
            label = "TYPE I" if delta == 0 else "power "
            print(f"  delta={delta:+.2f} ({label}) n_fixed={n_fixed} | " + " | ".join(cells))


if __name__ == "__main__":
    main()
