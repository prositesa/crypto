"""Scratch: two-sided change detection adapter. Down = lower CUSUM (k=0, h_down), up = upper CUSUM
(k_up, h_up) that restarts by construction, so evidence from a bad period cannot block recovery.
Measures ARL0_up on null and negative worlds, recovery delays, and the known-edge convergence."""
import math
import random
import time

from sim_adapt import LEVELS, SD, outcome, p_for, alloc_quality


def siegmund(delta, h):
    b = h + 1.166
    if abs(delta) < 1e-12:
        return b * b
    return (math.exp(-2 * delta * b) + 2 * delta * b - 1) / (2 * delta * delta)


def solve_h(drift_in_control, target):
    lo, hi = 0.0, 400.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if siegmund(drift_in_control, mid) < target:
            lo = mid
        else:
            hi = mid
    return hi


class Two:
    def __init__(self, start=3, h_down=18.8, k_up=0.075, h_up=41.0, cool_down=25, cool_up=100):
        self.lv = start
        self.hd = h_down
        self.ku = k_up
        self.hu = h_up
        self.cd = cool_down
        self.cu = cool_up
        self.lo = 0.0
        self.hi = 0.0
        self.wait = 0
        self.ups = 0
        self.downs = 0

    def step(self, x):
        self.lo = max(0.0, self.lo + (0.0 - x) / SD)
        self.hi = max(0.0, self.hi + (x - self.ku) / SD)
        if self.wait > 0:
            self.wait -= 1
            return
        if self.lo > self.hd and self.lv > 0:
            self.lv -= 1
            self.downs += 1
            self.lo = 0.0
            self.hi = 0.0
            self.wait = self.cd
        elif self.hi > self.hu and self.lv < 3:
            self.lv += 1
            self.ups += 1
            self.lo = 0.0
            self.hi = 0.0
            self.wait = self.cu


def arl_up(seed, mu, h_up, reps, cap):
    rng = random.Random(seed)
    p = p_for(mu)
    out = []
    for _ in range(reps):
        s = 0.0
        n = 0
        while n < cap:
            n += 1
            s = max(0.0, s + (outcome(rng, p) - 0.075) / SD)
            if s > h_up:
                break
        out.append(n)
    out.sort()
    return sum(out) / reps, out[reps // 2], sum(1 for v in out if v >= cap)


def recovery(seed, reps, **kw):
    rng = random.Random(seed)
    dd, du = [], []
    for _ in range(reps):
        a = Two(**kw)
        for _t in range(1500):
            a.step(outcome(rng, p_for(0.15)))
        before = a.lv
        d = None
        for t in range(1, 1501):
            a.step(outcome(rng, p_for(-0.15)))
            if d is None and a.lv < before:
                d = t
        dd.append(d or 1501)
        u = None
        for t in range(1, 3001):
            a.step(outcome(rng, p_for(0.15)))
            if u is None and a.lv >= 2:
                u = t
        du.append(u or 3001)
    dd.sort()
    du.sort()
    return dd[reps // 2], dd[int(0.9 * reps)], du[reps // 2], du[int(0.9 * reps)]


def known(seed, reps, **kw):
    rng = random.Random(seed)
    mus = (0.20, 0.15, 0.10, 0.0, 0.0, 0.0, 0.0, -0.10, -0.15, -0.20)
    cps = (250, 500, 1000, 2000, 3000)
    acc = {c: [0.0] * 10 for c in cps}
    ups_null = 0
    for _ in range(reps):
        for i, mu in enumerate(mus):
            a = Two(start=2, **kw)
            for t in range(1, 3001):
                a.step(outcome(rng, p_for(mu)))
                if t in acc:
                    acc[t][i] += LEVELS[a.lv]
            if mu <= 0:
                ups_null += a.ups
    for c in cps:
        lv = [v / reps for v in acc[c]]
        print(f"  after {c:5d}: {[round(v, 2) for v in lv]} alloc-weighted mu {alloc_quality(lv, mus):+.4f}")
    print(f"  up-steps on rules with mu<=0, per 1000 trades: {ups_null / reps / 7 / 3:.4f}")


def main():
    t0 = time.perf_counter()
    d0 = -(0.075 - 0.0) / SD
    for target in (2000, 20000, 100000):
        h = solve_h(d0, target)
        d1 = (0.15 - 0.075) / SD
        d2 = (0.10 - 0.075) / SD
        print(f"up detector k=0.075: ARL0(mu=0) {target} -> h_up {h:.1f}; Siegmund ARL1 mu=+0.15 {siegmund(d1, h):.0f}, mu=+0.10 {siegmund(d2, h):.0f}")
    h2000 = solve_h(d0, 2000)
    mean, med, cens = arl_up(41, 0.0, h2000, 400, 200000)
    print(f"  check sim ARL0_up at design 2000 (mu=0): mean {mean:.0f} median {med} censored {cens}")
    mean, med, cens = arl_up(42, -0.05, h2000, 200, 200000)
    print(f"  sim ARL_up at mu=-0.05 with that h: mean {mean:.0f} censored {cens}; Siegmund {siegmund(-(0.125) / SD, h2000):.0f}")
    print("seconds", round(time.perf_counter() - t0, 1))
    t1 = time.perf_counter()
    h20k = solve_h(d0, 20000)
    print(f"\nrecovery with h_up {h20k:.1f} (ARL0_up 20000):", recovery(51, 200, h_up=h20k))
    print("known-edge world, Two adapter, h_up for ARL0 20000:")
    known(52, 100, h_up=h20k)
    print("seconds", round(time.perf_counter() - t1, 1))


if __name__ == "__main__":
    main()
