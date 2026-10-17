"""Reproductions for the test-gap survivors and the coupling observations (pristine copy)."""

import sys
from collections import deque

sys.path.insert(0, ".")

import trader_domain.market_quality as mq
from tests.unit.domain.market_support import make_record
from tests.unit.domain.quality_support import NOW, POLICY, S, make_global, verdict
from trader_domain.market_quality import (
    Admission,
    DataState,
    InputKind,
    LatencyTracker,
    RestRttWindow,
    SymbolRequirements,
    aggregate_symbol,
    evaluate_latency,
    evaluate_rest_rtt,
)

P = POLICY
MS_STEP = S // 100  # 100 messages per second


def drive(tracker_cls, label):
    t = tracker_cls(P.lag_window_s * S, P.lag_baseline_s * S)
    now = 0
    for _ in range(700 * 100):  # 700 s at 100 msg/s, lag 100 ms
        now += MS_STEP
        t.add(now, 100.0)
    for _ in range(40 * 100):  # 40 s at 100 msg/s, lag 1000 ms
        now += MS_STEP
        t.add(now, 1000.0)
    st = t.stats(now)
    v = evaluate_latency(st, 0.0, P)
    print(f"  {label}: p50 {st.p50} trailing_min {st.trailing_min} excess {st.excess_p50} -> {v.state.value} {[r.name for r in v.reasons]}")


class NoStep(LatencyTracker):
    """Mutant L17: a baseline point for every sample (no once-per-second step)."""

    def add(self, recv_mono_ns, lag_ms):
        kept = self._window.add(recv_mono_ns, lag_ms)
        if kept:
            current = self._window.stats(recv_mono_ns)
            if current.n >= mq.MIN_LAG_SAMPLES and current.p50 is not None:
                self._points.append((recv_mono_ns, current.p50))
        return kept


print("== L17 the once-per-second baseline step (a 100 msg/s stream, lag 100 ms for 700 s, then 1000 ms) ==")
drive(LatencyTracker, "real")
drive(NoStep, "mutant without the step (survives all 972 tests)")

print("== L16 an old baseline point (sparse samples) ==")
for label, cls in (("real", LatencyTracker),):
    t = cls(P.lag_window_s * S, P.lag_baseline_s * S)
    for i in range(5):
        t.add(i * S, 100.0)  # a burst of 5 samples at lag 100 ms, then silence for an hour
    base = 3600 * S
    for i in range(5):
        t.add(base + i * S, 2000.0)
    st = t.stats(base + 5 * S)
    print(f"  {label}: trailing_min {st.trailing_min} excess {st.excess_p50} (the 100 ms point is 3600 s old, the baseline span is 600 s)")

print("== REST round trip is one verdict for both hosts: a dapi (COIN-M) outage closes the USD-M gates ==")
w = RestRttWindow()
for i in range(8):
    w.add("fapi", NOW - i * S, 300.0)
    w.add("dapi", NOW - 1000 * S - i * S, 190.0)  # the dapi samples are 1000 s old: dapi stopped answering
v = evaluate_rest_rtt(w, P, NOW)
print("  rest verdict:", v.state.value, [r.name for r in v.reasons])
gv = make_global(v)
sv = aggregate_symbol(
    make_record(),
    Admission.SCORED,
    [verdict(k) for k in (InputKind.CONNECTION, InputKind.MARK, InputKind.BOOK_TOP, InputKind.PRICE)],
    SymbolRequirements(book=False, candles=False),
    gv,
    NOW,
)
print("  global", gv.state.value, [c.name for c in gv.ntc_codes], "| BTCUSDT (USD-M) gate_open", sv.gate_open, [c.name for c in sv.ntc_codes])

print("== a symbol without a required book: gate_open says nothing about depth ==")
sv = aggregate_symbol(
    make_record(),
    Admission.SCORED,
    [verdict(k) for k in (InputKind.CONNECTION, InputKind.MARK, InputKind.BOOK_TOP, InputKind.PRICE)],
    SymbolRequirements(book=False, candles=False),
    make_global(),
    NOW,
)
print("  gate_open", sv.gate_open, "| inputs shown:", [i.kind.name for i in sv.inputs], "| reasons", sv.reasons, "| codes", sv.ntc_codes)
