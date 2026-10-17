"""Scratch (stdlib only): per-trade net R model, sample sizes, MinTRL, CUSUM calibration.

Illustrative arithmetic for the learning design. NOT a performance claim about any strategy.
Bracket-trade model: stop at -1R, take-profit at +b R, a share of time exits, a small gap tail on
stops, and a round-trip cost in R subtracted from every trade.
"""

import math
import random
import statistics
import sys

SEED = 20261015
Z = {0.10: 1.2816, 0.05: 1.6449, 0.025: 1.9600}
Z_POW80 = 0.8416


def make_sampler(mu_net: float, b: float, cost_r: float, p_time: float = 0.2, p_gap: float = 0.02):
    """Return (sampler, p_tp) so that E[R_net] = mu_net.

    Outcomes: TP +b; SL -1 (with prob p_gap a gap loss uniform in [-2.5, -1.5]); time exit
    N(0.1, 0.4) clipped to [-1, b]. cost_r subtracted from every trade.
    """
    e_sl = (1 - p_gap) * -1.0 + p_gap * -2.0
    # mean of clipped N(0.1, 0.4) on [-1, b] is about 0.1 for b >= 1.5
    e_time = 0.1
    # E = p_tp*b + p_sl*e_sl + p_time*e_time - cost, with p_tp + p_sl = 1 - p_time
    gross_target = mu_net + cost_r
    p_tp = (gross_target - p_time * e_time - (1 - p_time) * e_sl) / (b - e_sl)
    if not 0 < p_tp < 1 - p_time:
        raise ValueError("infeasible")

    def draw(rng: random.Random) -> float:
        u = rng.random()
        if u < p_tp:
            r = b
        elif u < 1 - p_time:
            r = rng.uniform(-2.5, -1.5) if rng.random() < p_gap else -1.0
        else:
            r = min(b, max(-1.0, rng.gauss(0.1, 0.4)))
        return r - cost_r

    return draw, p_tp


def moments(draw, n: int, rng: random.Random):
    xs = [draw(rng) for _ in range(n)]
    m = statistics.fmean(xs)
    s = statistics.pstdev(xs)
    g3 = statistics.fmean([((x - m) / s) ** 3 for x in xs])
    g4 = statistics.fmean([((x - m) / s) ** 4 for x in xs])
    return m, s, g3, g4


def n_fixed(mu: float, sd: float, alpha: float) -> float:
    return ((Z[alpha] + Z_POW80) * sd / mu) ** 2


def min_trl(sr: float, g3: float, g4: float, alpha: float, sr_star: float = 0.0) -> float:
    # Bailey and Lopez de Prado 2012 (J. Risk 15(2)): MinTRL = 1 + [1 - g3 SR + (g4-1)/4 SR^2] (z/(SR-SR*))^2
    return 1 + (1 - g3 * sr + (g4 - 1) / 4 * sr * sr) * (Z[alpha] / (sr - sr_star)) ** 2


def cusum_run(draw, mu0: float, sd0: float, k: float, h: float, rng: random.Random, cap: int) -> int:
    s = 0.0
    for t in range(1, cap + 1):
        x = (mu0 - draw(rng)) / sd0  # positive when R falls below the reference
        s = max(0.0, s + x - k)
        if s > h:
            return t
    return cap


def arl(draw, mu0, sd0, k, h, runs, cap, seed):
    rng = random.Random(seed)
    ts = [cusum_run(draw, mu0, sd0, k, h, rng, cap) for _ in range(runs)]
    capped = sum(1 for t in ts if t >= cap)
    return statistics.fmean(ts), statistics.median(ts), capped


def main() -> None:
    rng = random.Random(SEED)
    print("== 1. Per-trade net R moments (bracket model, 400k draws) ==")
    table = {}
    for b in (1.5, 2.0):
        for cost in (0.05, 0.10):
            for mu in (0.05, 0.10, 0.20, 0.30):
                draw, p_tp = make_sampler(mu, b, cost)
                m, s, g3, g4 = moments(draw, 400_000, rng)
                table[(b, cost, mu)] = (m, s, g3, g4, p_tp)
                print(f"b={b} cost={cost:.2f} mu_target={mu:.2f}: mean={m:+.3f} sd={s:.3f} skew={g3:+.2f} kurt={g4:.2f} p_tp={p_tp:.3f} winrate~{p_tp:.2f}")

    print()
    print("== 2. Trades needed to show mean > 0 (fixed n, power 0.80) and MinTRL ==")
    print("b  cost  mu    sd    n(a=0.10) n(a=0.05) MinTRL(0.10) MinTRL(0.05)")
    for (b, cost, mu), (m, s, g3, g4, _) in table.items():
        sr = m / s
        print(f"{b:<3} {cost:.2f} {mu:.2f} {s:.3f} {n_fixed(m, s, 0.10):9.0f} {n_fixed(m, s, 0.05):9.0f} {min_trl(sr, g3, g4, 0.10):12.0f} {min_trl(sr, g3, g4, 0.05):12.0f}")

    print()
    print("== 3. CUSUM on net R: reference mu0, bad level mu1, k=(mu0-mu1)/(2 sd) ==")
    b, cost = 2.0, 0.05
    mu0, mu1 = 0.10, -0.05
    draw0, _ = make_sampler(mu0, b, cost)
    m0, s0, _, _ = moments(draw0, 200_000, rng)
    k = (mu0 - mu1) / (2 * s0)
    print(f"in-control mu0={mu0} sd0={s0:.3f} -> k={k:.4f}")
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
    for h in (2.5, 3.5, 4.5, 5.5):
        rows = []
        for mu_true in (0.10, 0.05, 0.0, -0.05, -0.15):
            d, _ = make_sampler(mu_true, b, cost)
            a_mean, a_med, capped = arl(d, mu0, s0, k, h, runs, 20000, SEED + int(h * 10) + int((mu_true + 1) * 100))
            rows.append(f"mu={mu_true:+.2f}: ARL {a_mean:7.0f} (median {a_med:6.0f}, capped {capped})")
        print(f"h={h}: " + " | ".join(rows))


if __name__ == "__main__":
    main()
