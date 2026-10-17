"""Scratch simulation (test strategist): does a rule-level adapter converge on a known edge
and refuse to chase noise? A REFERENCE adapter (CUSUM down, normal-mixture up, cooldowns,
shadow evidence while off) is compared with a NAIVE adapter (30-trade mean, step either way).
Outcomes: win +1.5R / loss -1R with jitter +-0.2R; p chosen for the target expectancy mu.
"""
import math
import random
import time

LEVELS = (0.0, 0.25, 0.5, 1.0)
SD = 1.23


def p_for(mu):
    return (mu + 1.0) / 2.5


def outcome(rng, p):
    return (1.5 if rng.random() < p else -1.0) + (2 * rng.random() - 1) * 0.2


def mix_cross(s, n, sd=SD, tau=0.10, alpha=0.05):
    if s <= 0.0:
        return False
    v = sd * sd
    rhs = (2.0 * v * (v + n * tau * tau) / (tau * tau)) * (math.log(1.0 / alpha) + 0.5 * math.log(1.0 + n * tau * tau / v))
    return s * s >= rhs


class Ref:
    def __init__(self, start=2, h=18.8, cool_down=25, cool_up=100):
        self.lv = start
        self.h = h
        self.cd = cool_down
        self.cu = cool_up
        self.reset()
        self.ups = 0
        self.downs = 0
        self.flips = 0
        self.last = 0

    def reset(self):
        self.cusum = 0.0
        self.s = 0.0
        self.n = 0
        self.wait = 0

    def step(self, x):
        self.n += 1
        self.s += x
        self.cusum = max(0.0, self.cusum + (0.0 - x) / SD)
        if self.wait > 0:
            self.wait -= 1
            return
        if self.cusum > self.h and self.lv > 0:
            self.lv -= 1
            self.downs += 1
            if self.last == +1:
                self.flips += 1
            self.last = -1
            self.reset()
            self.wait = self.cd
        elif self.lv < 3 and mix_cross(self.s, self.n):
            self.lv += 1
            self.ups += 1
            if self.last == -1:
                self.flips += 1
            self.last = +1
            self.reset()
            self.wait = self.cu


class Naive:
    def __init__(self, start=2, window=30):
        self.lv = start
        self.w = window
        self.buf = []
        self.ups = self.downs = self.flips = 0
        self.last = 0

    def step(self, x):
        self.buf.append(x)
        if len(self.buf) < self.w:
            return
        mean = sum(self.buf) / self.w
        self.buf = []
        if mean < 0 and self.lv > 0:
            self.lv -= 1
            self.downs += 1
            self.flips += self.last == +1
            self.last = -1
        elif mean > 0 and self.lv < 3:
            self.lv += 1
            self.ups += 1
            self.flips += self.last == -1
            self.last = +1


def world(seed, mus, n, cls, reps, checkpoints):
    rng = random.Random(seed)
    lv_at = {c: [0.0] * len(mus) for c in checkpoints}
    ups = [0] * len(mus)
    flips = [0] * len(mus)
    for _ in range(reps):
        for i, mu in enumerate(mus):
            a = cls()
            p = p_for(mu)
            for t in range(1, n + 1):
                a.step(outcome(rng, p))
                if t in lv_at:
                    lv_at[t][i] += LEVELS[a.lv]
            ups[i] += a.ups
            flips[i] += a.flips
    return ({c: [v / reps for v in lv_at[c]] for c in checkpoints},
            [u / reps for u in ups], [f / reps for f in flips])


def alloc_quality(levels, mus):
    tot = sum(levels)
    return sum(l * m for l, m in zip(levels, mus)) / tot if tot > 0 else 0.0


def switch(seed, cls, reps, n1=1500, n2=1500, n3=1500, mu_a=0.15, mu_b=-0.15):
    rng = random.Random(seed)
    delays_down = []
    delays_up = []
    for _ in range(reps):
        a = cls()
        for _t in range(n1):
            a.step(outcome(rng, p_for(mu_a)))
        lv_before = a.lv
        d = None
        for t in range(1, n2 + 1):
            a.step(outcome(rng, p_for(mu_b)))
            if d is None and a.lv < lv_before:
                d = t
        delays_down.append(d if d is not None else n2 + 1)
        u = None
        for t in range(1, n3 + 1):
            a.step(outcome(rng, p_for(mu_a)))
            if u is None and a.lv >= 2:
                u = t
        delays_up.append(u if u is not None else n3 + 1)
    delays_down.sort()
    delays_up.sort()
    r = len(delays_down)
    return (delays_down[r // 2], delays_down[int(r * 0.9)], delays_up[r // 2], delays_up[int(r * 0.9)])


def main():
    t0 = time.perf_counter()
    mus = (0.20, 0.15, 0.10, 0.0, 0.0, 0.0, 0.0, -0.10, -0.15, -0.20)
    cps = (250, 500, 1000, 2000, 3000)
    for name, cls in (("REF", Ref), ("NAIVE", Naive)):
        lv, ups, flips = world(7, mus, 3000, cls, 200, cps)
        print(f"\n{name} known-edge world, mean level per rule (mu = {mus})")
        for c in cps:
            print(f"  after {c:5d} trades/rule: {[round(v, 2) for v in lv[c]]}  alloc-weighted mu = {alloc_quality(lv[c], mus):+.4f} (uniform {sum(mus) / len(mus):+.4f})")
        print(f"  up-steps/rule over 3000: {[round(u, 2) for u in ups]}")
        print(f"  flip-flops/rule over 3000: {[round(f, 2) for f in flips]}")
    for name, cls in (("REF", Ref), ("NAIVE", Naive)):
        lv, ups, flips = world(8, (0.0,) * 10, 3000, cls, 100, (3000,))
        print(f"\n{name} null world mu=0: up-steps per 1000 trades = {sum(ups) / 10 / 3:.3f}, flip-flops per 1000 = {sum(flips) / 10 / 3:.3f}, mean level end = {sum(lv[3000]) / 10:.2f}")
        lv, ups, flips = world(9, (-0.05,) * 10, 3000, cls, 100, (3000,))
        print(f"{name} negative world mu=-0.05: up-steps per 1000 = {sum(ups) / 10 / 3:.3f}, mean level end = {sum(lv[3000]) / 10:.2f}")
    for name, cls in (("REF", Ref), ("NAIVE", Naive)):
        print(f"\n{name} regime switch +0.15 -> -0.15 -> +0.15 (median, p90): down delay, recovery-to-0.5 delay =", switch(10, cls, 300))
    print("\nseconds", round(time.perf_counter() - t0, 1))


if __name__ == "__main__":
    main()
