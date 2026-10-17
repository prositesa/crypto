"""Reproductions of the suspected findings. Run from the pristine copy."""

import sys
from decimal import Decimal

sys.path.insert(0, ".")

from tests.unit.domain.market_support import book_top, make_record, mark_tick
from tests.unit.domain.quality_support import (
    NOW,
    POLICY,
    MS,
    QUARTER_MS,
    S,
    bar_open_ms,
    lag_stats,
    make_global,
    proof,
    series_facts,
    top_facts,
    verdict,
)
from trader_domain.candles import Timeframe
from trader_domain.clock import ClockOffsetState, OffsetEstimate, OffsetReason
from trader_domain.market_quality import (
    Admission,
    BarLookup,
    DataState,
    InputKind,
    RestProof,
    RestRttWindow,
    SymbolRequirements,
    TopFacts,
    VerdictHysteresis,
    aggregate_global,
    aggregate_symbol,
    evaluate_book_top,
    evaluate_candles,
    evaluate_latency,
    evaluate_price,
    ntc_code_for,
    evaluate_rest_rtt,
    uncertainty_ms_of,
)

P = POLICY
rec = make_record()

print("== R1 held INVALID hides an immediate CROSSED (evaluate_price + hysteresis + aggregate) ==")
top = book_top(bid=Decimal("12000.0"), ask=Decimal("12000.0"), bid_qty=Decimal(1), ask_qty=Decimal(1))
tick = mark_tick(mark=Decimal("10000.0"), index=Decimal("10000.0"))
raw = evaluate_price(rec, top, tick, P)
print("raw price verdict:", raw.state.value, "hold_ms", raw.enter_hold_ms, [r.name for r in raw.reasons])
crossed_only = evaluate_price(
    rec,
    book_top(bid=Decimal("10000.1"), ask=Decimal("10000.0"), bid_qty=Decimal(1), ask_qty=Decimal(1)),
    tick,
    P,
)
print("crossed only (near mark):", crossed_only.state.value, "hold_ms", crossed_only.enter_hold_ms)
h = VerdictHysteresis(P)
gv = make_global()
others = {k: verdict(k, DataState.FRESH) for k in (InputKind.CONNECTION, InputKind.MARK, InputKind.BOOK_TOP)}
t = NOW
for second in range(0, 5):
    shown = h.apply("BTCUSDT", raw, t + second * S)
    inputs = [*others.values(), shown]
    sv = aggregate_symbol(rec, Admission.SCORED, inputs, SymbolRequirements(book=False, candles=False), gv, t + second * S)
    print(f"  t+{second}s price shown {shown.state.value:9s} reasons={[r.name for r in shown.reasons][:3]} -> symbol {sv.state.value} gate_open={sv.gate_open} codes={[c.name for c in sv.ntc_codes]}")

print("== R2 overdue bar, look-up never completed (NOT_ASKED): how old may the bar be? ==")
for days in (0, 1, 3, 30):
    exchange_now = bar_open_ms(0) + QUARTER_MS + days * 86_400_000
    s15 = series_facts(timeframe=Timeframe.M15, latest_closed_open_ms=bar_open_ms(0), lookup=BarLookup.NOT_ASKED)
    v = evaluate_candles([s15], exchange_now, P, NOW, critical=[Timeframe.M15])
    print(f"  newest bar {days} days behind, NOT_ASKED -> {v.state.value} {[r.name for r in v.reasons]}")
# full: critical frames
frames = []
for tf in (Timeframe.M15, Timeframe.H1, Timeframe.H4):
    step = tf.milliseconds
    latest = (1_791_619_200_000 // step) * step - step
    frames.append(series_facts(timeframe=tf, latest_closed_open_ms=latest - 100 * step, lookup=BarLookup.NOT_ASKED))
now_ms = 1_791_619_200_000 + 1000
v = evaluate_candles(frames, now_ms, P, NOW)
sv = aggregate_symbol(
    rec,
    Admission.SCORED,
    [verdict(InputKind.CONNECTION), verdict(InputKind.MARK), verdict(InputKind.BOOK_TOP), verdict(InputKind.PRICE), v],
    SymbolRequirements(book=False, candles=True),
    make_global(),
    NOW,
)
print("  all three decision frames 100 bars behind, NOT_ASKED ->", v.state.value, "symbol gate_open =", sv.gate_open)

print("== R3 unusable clock: UNKNOWN latency raises which NTC code? (D13: never ABNORMAL_LATENCY) ==")
v = evaluate_latency(lag_stats(), None, P)
print("  latency verdict:", v.state.value, [r.name for r in v.reasons], "code:", ntc_code_for(v.kind, v.state))
gv = make_global(v)
print("  global:", gv.state.value, [c.name for c in gv.ntc_codes], "symbol_floor", gv.symbol_floor.value)
sv = aggregate_symbol(
    rec,
    Admission.SCORED,
    [verdict(k) for k in (InputKind.CONNECTION, InputKind.MARK, InputKind.BOOK_TOP, InputKind.PRICE)],
    SymbolRequirements(book=False, candles=False),
    gv,
    NOW,
)
print("  symbol:", sv.state.value, "gate_open", sv.gate_open, [c.name for c in sv.ntc_codes], [r.name for r in sv.reasons])
est = OffsetEstimate(state=ClockOffsetState.NO_TRADE, reasons=(OffsetReason.NO_SAMPLE,), offset_ns=None, uncertainty_ns=None, rtt_ns=None, sample_age_ns=None, samples_usable=0, samples_held=0)
print("  uncertainty_ms_of(unusable) =", uncertainty_ms_of(est))
v2 = evaluate_latency(lag_stats(n=2), 100.0, P)
print("  usable clock but 2 samples:", v2.state.value, [r.name for r in v2.reasons], "code:", ntc_code_for(v2.kind, v2.state))

print("== R4 a proof that says top_matches=False but whose id is below the local id ==")
pr = RestProof(verified_at_mono_ns=NOW - 30 * S, rest_update_id=999, top_matches=False)
facts = top_facts(last_change_mono_ns=NOW - 100 * S, rate_per_s=10.0, proofs=(pr,))
v = evaluate_book_top(facts, connection=DataState.FRESH, heartbeat_ok=True, policy=P, now_mono_ns=NOW)
print("  ->", v.state.value, [r.name for r in v.reasons])

print("== R5 absolute latency with a grossly negative lag ==")
for p95 in (-100.0, -1000.0, -5000.0, -60000.0):
    v = evaluate_latency(lag_stats(p95=p95, p50=p95, p99=p95, excess_p50=0.0), 147.0, P)
    print(f"  p95={p95} unc=147 ->", v.state.value)

print("== R6 held FAIL needs continuous time (alternating 1 s above the FAIL line / 1 s in the WARN band) ==")
h = VerdictHysteresis(P)
states = []
for second in range(0, 60):
    above = second % 2 == 0
    v = evaluate_latency(lag_stats(p95=3200.0 if above else 2900.0, p50=100.0, p99=3200.0, excess_p50=0.0), 0.0, P)
    shown = h.apply("global", v, NOW + second * S)
    states.append(shown.state.value)
print("  shown states over 60 s:", sorted(set(states)), "FAIL ever shown:", "STALE" in states)

print("== R7 empty critical list is FRESH ==")
v = evaluate_candles([], 1_791_619_200_000, P, NOW, critical=())
print("  ->", v.state.value, v.evidence)

print("== R8 non-ASCII 'alphanumeric' REST host ==")
w = RestRttWindow()
try:
    w.add("中", NOW, 100.0)
    print("  add accepted")
    for i in range(8):
        w.add("中", NOW + i, 100.0)
    evaluate_rest_rtt(w, P, NOW + 10)
except Exception as exc:  # noqa: BLE001
    print("  ->", type(exc).__name__, exc)
