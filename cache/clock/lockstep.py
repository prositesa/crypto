import sys
sys.path.insert(0, sys.argv[1])
from trader_domain.clock import *
NS = NS_PER_MS
clock = ManualClock(1_791_504_000*NS_PER_S, start_monotonic_ns=1000*NS_PER_S)
e = ClockOffsetEstimator(clock)
src = FakeTimeSource(clock, true_offset_ns=0, probes=(FakeProbe(uplink_ns=10*NS, downlink_ns=10*NS),))
e.measure_round(src)
before = e.estimate()
# VM restore / clock-source restart: BOTH clocks jump back 100 s together
clock._utc_ns -= 100*NS_PER_S
clock._monotonic_ns -= 100*NS_PER_S
after = e.estimate()
print(sys.argv[1].split("\\")[-2] if "\\" in sys.argv[1] else sys.argv[1], "| before:", before.state.value, "| after lockstep rewind:", after.state.value, [r.value for r in after.reasons], "age_ns", after.sample_age_ns, "unc_ms", after.uncertainty_ns/1e6 if after.uncertainty_ns else None)
