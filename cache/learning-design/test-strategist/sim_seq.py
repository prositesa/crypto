"""Scratch simulation (test strategist): raising evidence under continuous monitoring.

1. Type I error of an "up" decision (re-enable / raise / promote) checked after EVERY trade:
   naive LCB90 > 0 from n >= 50  versus  normal-mixture boundary (mSPRT, Robbins/Johari).
2. Champion/challenger power: paired outcomes, fixed-n one-sided z at alpha 0.05, and mSPRT.
3. Clustered trades: m simultaneous correlated trades counted as independent.
"""
import math
import random
import time

from sim_cusum import draw, model


def msprt_cross(s, n, sd, tau, alpha):
    # one-sided use of the two-sided normal-mixture boundary on S_n = sum(x - theta0)
    if s <= 0.0:
        return False
    v = sd * sd
    rhs = (2.0 * v * (v + n * tau * tau) / (tau * tau)) * (math.log(1.0 / alpha) + 0.5 * math.log(1.0 + n * tau * tau / v))
    return s * s >= rhs


def type1(seed, m, nmax, reps, sd_known, tau, alpha):
    rng = random.Random(seed)
    naive = 0
    mix = 0
    for _ in range(reps):
        s = 0.0
        s2 = 0.0
        hit_naive = False
        hit_mix = False
        for n in range(1, nmax + 1):
            x = draw(rng, m)
            s += x
            s2 += x * x
            if not hit_naive and n >= 50:
                mean = s / n
                var = (s2 - n * mean * mean) / (n - 1)
                if mean - 1.2816 * math.sqrt(var / n) > 0.0:
                    hit_naive = True
            if not hit_mix and msprt_cross(s, n, sd_known, tau, alpha):
                hit_mix = True
            if hit_naive and hit_mix:
                break
        naive += hit_naive
        mix += hit_mix
    return naive / reps, mix / reps


def paired_draw(rng, pc, ph, rho_mix, b=1.5, j=0.2):
    u = rng.random()
    xc = b if u < pc else -1.0
    if rng.random() < rho_mix:
        v = u
    else:
        v = rng.random()
    xh = b if v < ph else -1.0
    return xc + (2 * rng.random() - 1) * j, xh + (2 * rng.random() - 1) * j


def power(seed, pc, ph, rho_mix, ns, reps, tau, alpha):
    rng = random.Random(seed)
    nmax = max(ns)
    fixed_hits = {n: 0 for n in ns}
    mix_hits = {n: 0 for n in ns}
    corr_acc = [0.0, 0.0, 0.0, 0.0, 0.0, 0]
    for _ in range(reps):
        s = 0.0
        s2 = 0.0
        crossed_at = None
        for n in range(1, nmax + 1):
            xc, xh = paired_draw(rng, pc, ph, rho_mix)
            if corr_acc[5] < 200000:
                corr_acc[0] += xc; corr_acc[1] += xh; corr_acc[2] += xc * xc; corr_acc[3] += xh * xh; corr_acc[4] += xc * xh; corr_acc[5] += 1
            d = xh - xc
            s += d
            s2 += d * d
            if crossed_at is None and n >= 2:
                sd = math.sqrt(max((s2 - s * s / n) / (n - 1), 1e-9))
                sd = max(sd, 0.5)
                if msprt_cross(s, n, sd, tau, alpha):
                    crossed_at = n
            if n in fixed_hits:
                mean = s / n
                sd = math.sqrt((s2 - n * mean * mean) / (n - 1))
                if mean / (sd / math.sqrt(n)) > 1.6449:
                    fixed_hits[n] += 1
        for n in ns:
            if crossed_at is not None and crossed_at <= n:
                mix_hits[n] += 1
    a = corr_acc
    k = a[5]
    cov = a[4] / k - (a[0] / k) * (a[1] / k)
    r = cov / math.sqrt((a[2] / k - (a[0] / k) ** 2) * (a[3] / k - (a[1] / k) ** 2))
    return {n: fixed_hits[n] / reps for n in ns}, {n: mix_hits[n] / reps for n in ns}, r


def clustered(seed, m_size, rho_mix, n_episodes, reps, p=0.40):
    """Null world (mu = 0 at p = 0.40, b = 1.5). Episodes of m trades sharing a uniform with prob rho_mix."""
    rng = random.Random(seed)
    naive = 0
    episodic = 0
    for _ in range(reps):
        s = s2 = 0.0
        es = es2 = 0.0
        n = 0
        for _e in range(n_episodes):
            shared = rng.random() < rho_mix
            u0 = rng.random()
            tot = 0.0
            for _t in range(m_size):
                u = u0 if shared else rng.random()
                x = (1.5 if u < p else -1.0) + (2 * rng.random() - 1) * 0.2
                s += x
                s2 += x * x
                tot += x
                n += 1
            es += tot
            es2 += tot * tot
        mean = s / n
        sd = math.sqrt((s2 - n * mean * mean) / (n - 1))
        if mean / (sd / math.sqrt(n)) > 1.6449:
            naive += 1
        em = es / n_episodes
        esd = math.sqrt((es2 - n_episodes * em * em) / (n_episodes - 1))
        if em / (esd / math.sqrt(n_episodes)) > 1.6449:
            episodic += 1
    return naive / reps, episodic / reps


def main():
    t0 = time.perf_counter()
    m_null = model(0.40)       # mu = 0.0 net
    sd = m_null["sd"]
    print("null model mu", round(m_null["mu"], 4), "sd", round(sd, 4))
    for nmax in (500, 2000, 5000):
        tn, tm = type1(11 + nmax, m_null, nmax, 1000, sd, 0.10, 0.05)
        print(f"type I within {nmax} trades, checked every trade: naive LCB90>0 (n>=50) = {tn:.3f}; mSPRT alpha .05 tau .10 = {tm:.3f}")
    print("time", round(time.perf_counter() - t0, 1))

    t1 = time.perf_counter()
    ns = (250, 500, 1000, 2000, 4000)
    # champion p=0.45 (mu .125); challenger +0.10R needs p=0.49 ; +0.05R p=0.47 ; null p=0.45
    for label, ph in (("null", 0.45), ("+0.05R", 0.47), ("+0.10R", 0.49), ("+0.20R", 0.53)):
        for rho_mix in (0.0, 0.8):
            f, mx, r = power(100 + int(ph * 1000) + int(rho_mix * 10), 0.45, ph, rho_mix, ns, 400, 0.10, 0.05)
            print(f"C/C {label} mix={rho_mix} corr={r:.2f} fixed-n reject {f}  mSPRT reject-by-n {mx}")
    print("time", round(time.perf_counter() - t1, 1))

    t2 = time.perf_counter()
    for m_size, rho in ((1, 0.0), (6, 0.0), (6, 0.3), (6, 0.6)):
        nv, ep = clustered(500 + m_size + int(rho * 10), m_size, rho, 100, 2000)
        print(f"clusters m={m_size} rho_mix={rho}: type I at alpha .05 counting trades = {nv:.3f}; per episode = {ep:.3f}")
    print("time", round(time.perf_counter() - t2, 1))


if __name__ == "__main__":
    main()
