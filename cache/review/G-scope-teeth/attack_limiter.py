"""Randomised check of ControlRateLimiter against a brute-force oracle."""

import random

from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.stream_seam import ControlRateLimiter

rng = random.Random(20261010)
violations = 0
over_restrictive = 0
checks = 0
for rate in (1, 2, 3, 4, 7, 10):
    for trial in range(300):
        clock = ManualClock(0, start_monotonic_ns=7 * NS_PER_S)
        limiter = ControlRateLimiter(clock, rate)
        grants: list[int] = []
        now = clock.monotonic_ns()
        for _ in range(200):
            step = rng.choice([0, 1, NS_PER_S // rate - 1, NS_PER_S // rate, NS_PER_S - 1, NS_PER_S, NS_PER_S + 1, rng.randrange(0, 2 * NS_PER_S)])
            clock.advance_ns(step)
            now = clock.monotonic_ns()
            window = [g for g in grants if now - g < NS_PER_S]  # a grant at t stops counting at exactly t + 1 s
            expected = len(window) < rate
            got = limiter.try_acquire()
            checks += 1
            if got:
                grants.append(now)
                if len([g for g in grants if now - g < NS_PER_S]) > rate:
                    violations += 1
            if got != expected:
                over_restrictive += 1
print(f"limiter: {checks} decisions, oracle disagreements {over_restrictive}, window violations {violations}")
