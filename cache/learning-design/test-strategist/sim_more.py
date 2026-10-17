"""Scratch: recovery speed variants and multiplicity across many null cells."""
import math
import random
import time

from sim_adapt import LEVELS, SD, mix_cross, outcome, p_for


class RefV:
    """Reference adapter with options: tau for the up test; restore path (one up-step may
    return to the level held before the last decay when the evidence since the decay crosses)."""

    def __init__(self, tau=0.10, restore=False, start=3, h=18.8, alpha=0.05):
        self.lv = start
        self.tau = tau
        self.restore = restore
        self.h = h
        self.alpha = alpha
        self.pre_decay = start
        self.cusum = 0.0
        self.s = 0.0
        self.n = 0
        self.wait = 0
        self.ups = 0

    def step(self, x):
        self.n += 1
        self.s += x
        self.cusum = max(0.0, self.cusum + (0.0 - x) / SD)
        if self.wait > 0:
            self.wait -= 1
            return
        if self.cusum > self.h and self.lv > 0:
            if self.lv == self.pre_decay or self.lv > self.pre_decay:
                self.pre_decay = self.lv
            self.lv -= 1
            self.cusum = 0.0
            # evidence for recovery accumulates from the decay onward (not reset on further downs)
            if self.restore and self.lv + 1 == self.pre_decay:
                self.s = 0.0
                self.n = 0
            elif not self.restore:
                self.s = 0.0
                self.n = 0
            self.wait = 25
        elif self.lv < 3 and mix_cross(self.s, self.n, tau=self.tau, alpha=self.alpha):
            if self.restore:
                self.lv = max(self.lv + 1, self.pre_decay)
            else:
                self.lv += 1
            self.ups += 1
            self.pre_decay = self.lv
            self.cusum = 0.0
            self.s = 0.0
            self.n = 0
            self.wait = 100


def recovery(seed, reps, **kw):
    rng = random.Random(seed)
    d_down, d_up = [], []
    for _ in range(reps):
        a = RefV(**kw)
        for _t in range(1500):
            a.step(outcome(rng, p_for(0.15)))
        before = a.lv
        d = None
        for t in range(1, 1501):
            a.step(outcome(rng, p_for(-0.15)))
            if d is None and a.lv < before:
                d = t
        d_down.append(d or 1501)
        u = None
        for t in range(1, 3001):
            a.step(outcome(rng, p_for(0.15)))
            if u is None and a.lv >= 2:
                u = t
        d_up.append(u or 3001)
    d_down.sort()
    d_up.sort()
    r = reps
    return d_down[r // 2], d_down[int(0.9 * r)], d_up[r // 2], d_up[int(0.9 * r)]


def null_ups(seed, reps, cells, n, **kw):
    rng = random.Random(seed)
    any_up = 0
    total = 0
    for _ in range(reps):
        k = 0
        for _c in range(cells):
            a = RefV(start=0, **kw)
            for _t in range(n):
                a.step(outcome(rng, p_for(0.0)))
            k += a.ups
        total += k
        any_up += k > 0
    return any_up / reps, total / reps


def main():
    t0 = time.perf_counter()
    for kw in ({"tau": 0.10}, {"tau": 0.20}, {"tau": 0.10, "restore": True}, {"tau": 0.20, "restore": True}):
        print("recovery", kw, "(down med, down p90, up-to-0.5 med, p90) =", recovery(21, 200, **kw))
    print("seconds", round(time.perf_counter() - t0, 1))
    t1 = time.perf_counter()
    for alpha in (0.05, 0.05 / 200):
        fw, mean = null_ups(31, 20, 200, 1000, alpha=alpha, tau=0.10)
        print(f"200 null cells x 1000 trades, per-cell alpha {alpha:.5f}: P(any false up) = {fw:.2f}, mean false ups = {mean:.2f}")
    print("seconds", round(time.perf_counter() - t1, 1))


if __name__ == "__main__":
    main()
