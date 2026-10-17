"""Scratch: does a fresh-TLS-per-probe round make the offset alarm blind inside +-uncertainty?"""
from trader_domain.clock import (ManualClock, ClockOffsetEstimator, NS_PER_MS, NS_PER_S)

class HandshakeSource:
    """Exchange clock = host clock + TRUE_OFFSET. A probe costs H (connect+TLS) + RTT, and the
    exchange reads its clock after H + RTT/2."""
    def __init__(self, clock, true_offset_ns, handshake_ns, rtt_ns):
        self.clock, self.true_offset_ns, self.h, self.rtt = clock, true_offset_ns, handshake_ns, rtt_ns
    def server_time_ms(self):
        self.clock.advance_ns(self.h + self.rtt // 2)
        server_ms = (self.clock.now_utc_ns() + self.true_offset_ns) // NS_PER_MS
        self.clock.advance_ns(self.rtt - self.rtt // 2)
        return server_ms

for true_ms in (-420, -350, -300, +350, +420):
    clock = ManualClock(1_800_000_000 * NS_PER_S, 10 * NS_PER_S)
    est = ClockOffsetEstimator(clock)
    src = HandshakeSource(clock, true_ms * NS_PER_MS, 300 * NS_PER_MS, 150 * NS_PER_MS)
    est.measure_round(src)
    e = est.estimate()
    print(f"true offset {true_ms:+5d} ms -> estimated {e.offset_ns/1e6:+8.1f} ms +/- {e.uncertainty_ns/1e6:6.1f}  state={e.state.value} reasons={[r.value for r in e.reasons]}")

# What the user-visible check says for those estimates
from trader.sys.preflight.checks import check_clock
print()
for true_ms in (-420, -300, +420):
    clock = ManualClock(1_800_000_000 * NS_PER_S, 10 * NS_PER_S)
    est = ClockOffsetEstimator(clock)
    est.measure_round(HandshakeSource(clock, true_ms * NS_PER_MS, 300 * NS_PER_MS, 150 * NS_PER_MS))
    r = check_clock(est.estimate(), None)
    print(f"true {true_ms:+d} ms: DP-HC05 -> {r.status.value}")
