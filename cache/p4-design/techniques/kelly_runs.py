"""Scratch: Kelly estimation error and losing-run probabilities (stdlib, seeded, deterministic)."""

import math
import random
import statistics as st

T90 = {30: 1.311, 50: 1.299, 100: 1.290, 200: 1.286, 400: 1.284}  # one-sided t 0.90


def trades(rng, n, p, b):
    # R-multiples net: win +b, loss -1, plus small cost noise (fees/slippage) of -0.05R +- 0.05
    return [(b if rng.random() < p else -1.0) - 0.05 + rng.uniform(-0.05, 0.05) for _ in range(n)]


def kelly_naive(rs):
    wins = [r for r in rs if r > 0]
    losses = [-r for r in rs if r <= 0]
    if not wins or not losses:
        return float("nan")
    p = len(wins) / len(rs)
    b = st.fmean(wins) / st.fmean(losses)
    return p - (1 - p) / b


def kelly_lcb(rs, kappa=0.25):
    n = len(rs)
    mu = st.fmean(rs)
    s = st.stdev(rs)
    mu_lb = mu - T90[n] * s / math.sqrt(n)
    f = max(0.0, mu_lb) / (s * s + mu * mu)
    return kappa * f


def growth(f, p, b, cost=0.05):
    # expected log growth per trade when risking f of equity per 1R
    return p * math.log(1 + f * (b - cost)) + (1 - p) * math.log(1 - f * (1 + cost))


def main():
    rng = random.Random(20261015)
    for p, b in ((0.45, 1.5), (0.55, 1.0), (0.40, 1.5)):
        mu_true = p * (b - 0.05) - (1 - p) * 1.05
        f_star = max(0.0, (p * (b - 0.05) - (1 - p) * 1.05) / ((b - 0.05) * 1.05))
        # numerical true Kelly
        fs = [i / 10000 for i in range(0, 5000)]
        g = [growth(f, p, b) for f in fs]
        f_true = fs[max(range(len(fs)), key=lambda i: g[i])]
        print(f"\np={p} b={b}: true E[R]={mu_true:+.3f}R, true Kelly risk fraction={f_true:.3f}")
        for n in (30, 50, 100, 200, 400):
            naive, lcb = [], []
            for _ in range(4000):
                rs = trades(rng, n, p, b)
                k = kelly_naive(rs)
                if not math.isnan(k):
                    naive.append(k)
                lcb.append(kelly_lcb(rs))
            over2 = sum(1 for k in naive if k > 2 * f_true) / len(naive) if f_true > 0 else sum(1 for k in naive if k > 0.02) / len(naive)
            q = sorted(lcb)
            print(f"  n={n:3d}: naive full-Kelly median={st.median(naive):+.3f} P(naive>2x true)={over2:.2f} | "
                  f"quarter-Kelly-on-LCB median={st.median(lcb):.4f} p90={q[int(0.9*len(q))]:.4f} P(=0)={sum(1 for x in lcb if x==0)/len(lcb):.2f}")

    print("\n== probability of at least one losing run >= k in n trades ==")

    def p_run(n, q, k):
        # DP over current run length
        dist = [0.0] * k
        dist[0] = 1.0
        hit = 0.0
        for _ in range(n):
            new = [0.0] * k
            for r, pr in enumerate(dist):
                if pr == 0:
                    continue
                new[0] += pr * (1 - q)
                if r + 1 >= k:
                    hit += pr * q
                else:
                    new[r + 1] += pr * q
            dist = new
        return hit

    for q in (0.50, 0.55, 0.60, 0.65):
        print(f"loss prob {q:.2f}: " + " ".join(f"k={k}:{p_run(100, q, k):.2f}" for k in (5, 6, 7, 8, 9, 10, 12)) + "  (n=100 trades)")


if __name__ == "__main__":
    main()
