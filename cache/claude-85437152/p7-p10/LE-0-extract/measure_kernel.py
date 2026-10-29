"""LE1 per-update Decimal kernel cost (plan section 18: 'LE1 measurement'). Evidence helper."""

import sys
import time
from decimal import Decimal as D
from itertools import islice

from tests.unit.learn.support.worlds import gaussian, null_x
from trader_domain.learn_seq import CusumState, EbEProcess
from trader_domain.learn_stats import DecayedMoments, Observation

N = 20_000
values = tuple(islice(gaussian(1, trial="measure", mean=D("0.1"), sd=D("1.3")), N))
xs = tuple(islice(null_x(1, trial="measure"), N))

state = CusumState.register(mu_ref=D("0.1"), mu_bad=D("-0.05"), sigma_ref=D("1.3"), arl0=D(600))
start = time.perf_counter()
for value in values:
    state = state.update(value)
cusum = (time.perf_counter() - start) / N

eb = EbEProcess(alpha=D("0.05"))
start = time.perf_counter()
for x in xs:
    eb = eb.update(x)
eb_update = (time.perf_counter() - start) / N

start = time.perf_counter()
for _ in range(N):
    eb.crossed()
eb_crossed = (time.perf_counter() - start) / N

moments = DecayedMoments(half_life_ns=60 * 86_400_000_000_000, max_window_observations=N + 1)
start = time.perf_counter()
for index, value in enumerate(values[:5000]):
    moments.update(Observation(index * 60_000_000_000, f"s{index:06d}", value))
decayed = (time.perf_counter() - start) / 5000

start = time.perf_counter()
generated = tuple(islice(gaussian(2, trial="measure-gen"), N))
generation = (time.perf_counter() - start) / N

print(f"python {sys.version.split()[0]} platform {sys.platform}")
print(f"CusumState.update      {cusum * 1e6:8.1f} us")
print(f"EbEProcess.update      {eb_update * 1e6:8.1f} us")
print(f"EbEProcess.crossed     {eb_crossed * 1e6:8.1f} us")
print(f"DecayedMoments.update  {decayed * 1e6:8.1f} us")
print(f"worlds gaussian draw   {generation * 1e6:8.1f} us")
