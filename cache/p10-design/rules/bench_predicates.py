"""Micro-benchmark of the trigger-engine hot path on THIS machine (x86 laptop, CPython 3.14), no network.

It times, per market event: the ring-buffer update of a time-indexed price series, a windowed return
(bisect on exchange time), a z-score against a cached sigma, a level-cross edge check and a 3-predicate ALL.
Decimal is used for the level comparison (the plan's prices are decimal strings); floats for statistics,
as in the Phase 4 laws. ARM64 Cortex-A72 numbers are NOT measured here (UNVERIFIED; expect several times slower).
"""

import bisect
import math
import statistics
import time
from collections import deque
from decimal import Decimal


class Series:
    def __init__(self, horizon_ms: int) -> None:
        self.t: deque[int] = deque()
        self.p: deque[float] = deque()
        self.h = horizon_ms

    def push(self, t: int, p: float) -> None:
        self.t.append(t)
        self.p.append(p)
        while self.t and self.t[0] < t - self.h:
            self.t.popleft()
            self.p.popleft()

    def ret(self, now: int, window_ms: int) -> float | None:
        ts = self.t
        i = bisect.bisect_right(ts, now - window_ms) - 1
        if i < 0:
            return None
        return math.log(self.p[-1] / self.p[i])


def main() -> None:
    n = 200_000
    s = Series(120_000)
    sigma = 0.002
    level = Decimal("101.50")
    last_side = -1
    fired = 0
    t0 = time.perf_counter_ns()
    price = 100.0
    for k in range(n):
        now = 1_700_000_000_000 + k * 50
        price *= 1 + (0.0004 if k % 97 == 0 else -0.00001)
        s.push(now, price)
        r = s.ret(now, 60_000)
        z = (r / sigma) if r is not None else None
        side = 1 if Decimal(repr(price)) > level else -1
        cross = side == 1 and last_side == -1
        last_side = side
        cond = (z is not None and z >= 6.0) and cross and True
        fired += cond
    dt = (time.perf_counter_ns() - t0) / n
    print(f"events {n}: {dt / 1000:.2f} us per event (update + 60 s return + z + Decimal level cross + ALL); fired {fired}")
    # Percentile over a 168-sample window recomputed at a bar close (SL-C1 sigma), cost per call
    xs = [math.sin(i) * 0.001 for i in range(168)]
    t1 = time.perf_counter_ns()
    for _ in range(20_000):
        statistics.pstdev(xs)
    print(f"pstdev over 168 samples: {(time.perf_counter_ns() - t1) / 20_000 / 1000:.1f} us per call")
    # 800 symbols x one miniTicker row per second: per-second CPU share
    print(f"all-market miniTicker at 800 rows/s: about {800 * dt / 1e6:.2f} ms CPU per second on this machine")


if __name__ == "__main__":
    main()
