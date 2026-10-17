"""Boundary flip of every threshold: value-1, value, value+1 (and float noise) through the evaluators.

Run from the pristine copy:  cd clean && PYTHONPATH=src python -X utf8 ../s/boundary.py
"""

import sys
from decimal import Decimal

sys.path.insert(0, ".")

from tests.unit.domain.market_support import book_top, make_record, mark_tick
from tests.unit.domain.quality_support import (
    NOW,
    POLICY,
    QUARTER_MS,
    MS,
    S,
    bar_open_ms,
    connection_facts,
    lag_stats,
    proof,
    series_facts,
    top_facts,
    verdict,
)
from trader_domain.candles import Timeframe
from trader_domain.market_quality import (
    REST_RTT_SAMPLES,
    BarLookup,
    DataState,
    InputKind,
    LinkPhase,
    MarkFacts,
    RestRttWindow,
    VerdictHysteresis,
    WindowStats,
    evaluate_admission,
    evaluate_book_top,
    evaluate_breadth,
    evaluate_candles,
    evaluate_connection,
    evaluate_latency,
    evaluate_loop_lag,
    evaluate_mark,
    evaluate_price,
    evaluate_reconnects,
    evaluate_rest_rtt,
    is_overage_message,
    silence_limit_ms,
    clock_step_detected,
)

P = POLICY
RESULTS: list[tuple[str, str, str, bool]] = []


def check(name: str, f, deltas, expected) -> None:
    got = [f(d) for d in deltas]
    ok = got == list(expected)
    RESULTS.append((name, str(list(expected)), str(got), ok))


# ---- 1 connection silence -----------------------------------------------------------------------
def conn(silence_ns: int) -> str:
    facts = connection_facts(last_frame_mono_ns=NOW - silence_ns)
    return evaluate_connection(facts, P, NOW).state.value


lim = P.conn_silence_ms * MS
check("data.conn_silence_ms ns -1/0/+1", conn, [lim - 1, lim, lim + 1], ["FRESH", "FRESH", "DISCONNECTED"])
check("data.conn_silence_ms ms -1/0/+1", conn, [lim - MS, lim, lim + MS], ["FRESH", "FRESH", "DISCONNECTED"])


def first(wait_ns: int):
    facts = connection_facts(phase=LinkPhase.LIVE, last_frame_mono_ns=None, acked_mono_ns=NOW - wait_ns)
    v = evaluate_connection(facts, P, NOW)
    return (v.state.value, v.reasons[0].name)


lim = P.first_msg_deadline_ms * MS
check(
    "data.first_msg_deadline_ms",
    first,
    [lim - 1, lim, lim + 1],
    [("UNKNOWN", "AWAITING_FIRST_FRAME"), ("UNKNOWN", "AWAITING_FIRST_FRAME"), ("UNKNOWN", "SUBSCRIPTION_SILENT")],
)


# ---- 2 mark -------------------------------------------------------------------------------------
def mark(age_ns: int, rest: bool = False) -> str:
    facts = MarkFacts(last_received_mono_ns=NOW - age_ns, from_rest=rest)
    return evaluate_mark(facts, DataState.FRESH, P, NOW).state.value


lim = P.max_age_mark_ms * MS
check("data.max_age_ms.mark", mark, [lim - 1, lim, lim + 1], ["FRESH", "FRESH", "STALE"])
lim = P.max_age_mark_rest_ms * MS
check("data.max_age_ms.mark_rest", lambda a: mark(a, True), [lim - 1, lim, lim + 1], ["LAGGING", "LAGGING", "STALE"])


# ---- 3 book top ---------------------------------------------------------------------------------
def topsil(silence_ns: int, *, throttled: bool = False, rate: float = 10.0) -> str:
    facts = top_facts(last_change_mono_ns=NOW - silence_ns, throttled=throttled, rate_per_s=rate)
    return evaluate_book_top(
        facts, connection=DataState.FRESH, heartbeat_ok=True, policy=P, now_mono_ns=NOW
    ).state.value


lim = silence_limit_ms(10.0, throttled=False, policy=P) * MS
check("data.max_age_ms.book_top (rate 10/s)", topsil, [lim - 1, lim, lim + 1], ["FRESH", "FRESH", "STALE"])
lim = silence_limit_ms(10.0, throttled=True, policy=P) * MS
check(
    "data.max_age_ms.book_top_throttled (rate 10/s)",
    lambda d: topsil(d, throttled=True),
    [lim - 1, lim, lim + 1],
    ["FRESH", "FRESH", "STALE"],
)
lim = silence_limit_ms(0.01, throttled=False, policy=P) * MS
check("data.silence_cap_s (rate .01/s)", lambda d: topsil(d, rate=0.01), [lim - 1, lim, lim + 1], ["FRESH", "FRESH", "STALE"])
check("silence_limit_ms rate 10", lambda _: silence_limit_ms(10.0, throttled=False, policy=P), [0], [2000])
check("silence_limit_ms rate 0 = cap", lambda _: silence_limit_ms(0.0, throttled=False, policy=P), [0], [180_000])
check("silence_limit_ms rate k/cap (12/180)", lambda _: silence_limit_ms(12 / 180, throttled=False, policy=P), [0], [180_000])
check("silence_limit_ms rate 1.0 -> 12000", lambda _: silence_limit_ms(1.0, throttled=False, policy=P), [0], [12_000])
check("silence_limit_ms rate 0.2 throttled max -> 60000", lambda _: silence_limit_ms(0.2, throttled=True, policy=P), [0], [60_000])

noise = []
for num in range(1, 800):
    rate = num / 100
    exact = -(-P.silence_k * 1000 * 100 // num)
    got = silence_limit_ms(rate, throttled=False, policy=P)
    expected = min(max(exact, 2000), 180_000)
    if got != expected:
        noise.append((rate, expected, got))
RESULTS.append(
    ("silence_limit_ms float noise vs exact ceil, rates 0.01..7.99", "no deviation", f"{len(noise)} deviations {noise[:4]}", not noise)
)


# proofs: age, grace
def proofage(age_ns: int) -> str:
    pr = proof(verified_at_mono_ns=NOW - age_ns, rest_update_id=1000)
    facts = top_facts(last_change_mono_ns=NOW - age_ns - 10 * S, rate_per_s=10.0, proofs=(pr,))
    return evaluate_book_top(
        facts, connection=DataState.FRESH, heartbeat_ok=True, policy=P, now_mono_ns=NOW
    ).state.value


lim = P.verify_max_age_s * S
check("data.verify_max_age_s (proof age)", proofage, [lim - 1, lim, lim + 1], ["QUIET", "QUIET", "STALE"])


def gracecase(age_ns: int, throttled: bool) -> str:
    pr = proof(verified_at_mono_ns=NOW - age_ns, rest_update_id=2000)
    facts = top_facts(last_change_mono_ns=NOW - 100 * S, throttled=throttled, rate_per_s=10.0, proofs=(pr,))
    return evaluate_book_top(
        facts, connection=DataState.FRESH, heartbeat_ok=True, policy=P, now_mono_ns=NOW
    ).state.value


lim = P.verify_grace_ms * MS
check("data.verify_grace_ms (REST ahead, silent)", lambda a: gracecase(a, False), [lim - 1, lim, lim + 1], ["STALE", "GAP", "GAP"])
lim = P.verify_grace_throttled_ms * MS
check("data.verify_grace_throttled_ms (REST ahead, silent)", lambda a: gracecase(a, True), [lim - 1, lim, lim + 1], ["STALE", "GAP", "GAP"])


# ---- 4 candles ----------------------------------------------------------------------------------
close_of_next = bar_open_ms(1) + QUARTER_MS - 1


def candle15(delta_ms: int, lookup: BarLookup = BarLookup.NOT_ASKED) -> str:
    exchange_now = close_of_next + P.max_age_bar_close_ms + delta_ms
    s15 = series_facts(timeframe=Timeframe.M15, latest_closed_open_ms=bar_open_ms(0), lookup=lookup)
    return evaluate_candles([s15], exchange_now, P, NOW, critical=[Timeframe.M15]).state.value


check("data.max_age_ms.bar_close ms -1/0/+1 NOT_ASKED", candle15, [-1, 0, 1], ["FRESH", "LAGGING", "LAGGING"])
check(
    "data.max_age_ms.bar_close ms -1/0/+1 NOT_FOUND",
    lambda d: candle15(d, BarLookup.NOT_FOUND),
    [-1, 0, 1],
    ["FRESH", "STALE", "STALE"],
)


def hole(ns: int) -> str:
    s15 = series_facts(timeframe=Timeframe.M15, latest_closed_open_ms=bar_open_ms(0), hole_since_mono_ns=NOW - ns)
    return evaluate_candles([s15], bar_open_ms(0) + QUARTER_MS, P, NOW, critical=[Timeframe.M15]).state.value


lim = P.backfill_deadline_s * S
check("data.backfill_deadline_s", hole, [lim - 1, lim, lim + 1], ["LAGGING", "LAGGING", "GAP"])


# ---- 5 latency ----------------------------------------------------------------------------------
def lat(p95: float, unc: float | None = 0.0, excess: float = 0.0):
    st = lag_stats(p95=p95, p50=min(p95, 100.0), p99=p95, excess_p50=excess)
    v = evaluate_latency(st, unc, P)
    return (v.state.value, v.enter_hold_ms)


check("data.lag_warn_ms p95 -1/0/+1", lambda d: lat(P.lag_warn_ms + d)[0], [-1, 0, 1], ["FRESH", "FRESH", "LAGGING"])
check("data.max_lag_ms p95 -1/0/+1", lambda d: lat(P.max_lag_ms + d)[0], [-1, 0, 1], ["LAGGING", "LAGGING", "STALE"])
check("data.enter_hold_ms.lag carried by the absolute FAIL", lambda d: lat(P.max_lag_ms + d)[1], [1], [P.enter_hold_lag_ms])
check("data.max_lag_ms p95+147 unc", lambda d: lat(P.max_lag_ms - 147 + d, 147.0)[0], [-1, 0, 1], ["LAGGING", "LAGGING", "STALE"])
check("data.lag_warn_ms p95+147 unc", lambda d: lat(P.lag_warn_ms - 147 + d, 147.0)[0], [-1, 0, 1], ["FRESH", "FRESH", "LAGGING"])
check("data.lag_excess_warn_ms", lambda d: lat(100.0, 0.0, P.lag_excess_warn_ms + d)[0], [-1, 0, 1], ["FRESH", "FRESH", "LAGGING"])
check("data.lag_excess_fail_ms", lambda d: lat(100.0, 0.0, P.lag_excess_fail_ms + d)[0], [-1, 0, 1], ["LAGGING", "LAGGING", "STALE"])
check("excess FAIL has no hold", lambda d: lat(100.0, 0.0, P.lag_excess_fail_ms + d)[1], [1], [0])

flips = []
for whole in range(0, 3200):
    for tenth in range(10):
        p95 = whole + tenth / 10
        for unc in (0.1, 0.3, 0.7, 7.0, 146.9, 147.0, 147.1, 293.7):
            exact = Decimal(str(p95)) + Decimal(str(unc))
            floated = p95 + unc
            for threshold in (P.max_lag_ms, P.lag_warn_ms):
                if (exact > threshold) != (floated > threshold):
                    flips.append((p95, unc, threshold, repr(floated), str(exact)))
RESULTS.append(
    (
        "lag compare: exact decimal sum vs float sum around the 2 thresholds",
        "no flip",
        f"{len(flips)} flips; first {flips[:3]}",
        not flips,
    )
)

# ns-derived (the real path): lag = (recv + offset - E*1e6)/1e6 ; unc = unc_ns/1e6
from trader_domain.market_quality import corrected_lag_ms

flips_ns = []
for lag_us in range(2_800_000, 3_200_000, 37):  # lag in microseconds
    lag_ns = lag_us * 1000
    for unc_ns in (147_000_000, 146_900_000, 147_100_000, 293_000_000, 1_000_000, 500_000):
        lag_ms = corrected_lag_ms(lag_ns, 0, 0)
        unc_ms = unc_ns / 1_000_000
        exact_total_ns = lag_ns + unc_ns
        for thr in (P.max_lag_ms, P.lag_warn_ms):
            exact_over = exact_total_ns > thr * 1_000_000
            float_over = (lag_ms + unc_ms) > thr
            if exact_over != float_over:
                flips_ns.append((lag_ns, unc_ns, thr, repr(lag_ms + unc_ms)))
RESULTS.append(
    (
        "lag compare on the ns path (corrected_lag_ms + uncertainty): exact ns sum vs float ms sum",
        "no flip",
        f"{len(flips_ns)} flips; first {flips_ns[:3]}",
        not flips_ns,
    )
)


# ---- 6 REST rtt ---------------------------------------------------------------------------------
def rtt(ms: float, host: str = "fapi") -> str:
    window = RestRttWindow()
    for index in range(REST_RTT_SAMPLES):
        window.add(host, NOW - index * S, float(ms))
    return evaluate_rest_rtt(window, P, NOW).state.value


w, f = P.rest_rtt_warn_ms, P.rest_rtt_fail_ms
check("data.rest_rtt_warn_ms", rtt, [w - 1, w, w + 1], ["FRESH", "FRESH", "LAGGING"])
check("data.rest_rtt_fail_ms", rtt, [f - 1, f, f + 1], ["LAGGING", "LAGGING", "STALE"])
check("rest rtt +1e-9 float noise", rtt, [w + 1e-9, f + 1e-9], ["LAGGING", "STALE"])


def loop(ms: float) -> str:
    return evaluate_loop_lag(WindowStats(n=100, p50=1.0, p95=1.0, p99=float(ms)), P).state.value


w, f = P.loop_lag_warn_ms, P.loop_lag_fail_ms
check("data.loop_lag_warn_ms", loop, [w - 1, w, w + 1], ["FRESH", "FRESH", "LAGGING"])
check("data.loop_lag_fail_ms", loop, [f - 1, f, f + 1], ["LAGGING", "LAGGING", "STALE"])


# ---- 7 reconnects -------------------------------------------------------------------------------
def recon(count: int, age_ns: int = 0) -> str:
    return evaluate_reconnects([NOW - age_ns] * count, P, NOW).state.value


n = P.reconnect_storm_n
check("data.reconnect_storm_n", recon, [n - 1, n, n + 1], ["LAGGING", "STALE", "STALE"])
check("reconnect warn (half rounded up)", recon, [P.reconnect_warn_n - 1, P.reconnect_warn_n], ["FRESH", "LAGGING"])
win = P.reconnect_storm_window_s * S
check("data.reconnect_storm_window_s", lambda a: recon(n, a), [win - 1, win, win + 1], ["STALE", "STALE", "FRESH"])

# ---- 8 price: deviation and band ------------------------------------------------------------------
rcd = make_record()
MARK = Decimal("10000.0")


def price(bid: str, ask: str):
    top = book_top(bid=Decimal(bid), ask=Decimal(ask), bid_qty=Decimal(1), ask_qty=Decimal(1))
    tick = mark_tick(mark=MARK, index=MARK)
    v = evaluate_price(rcd, top, tick, P)
    return (v.state.value, v.enter_hold_ms)


check("data.warn_dev_bps (mid 49.95 / 50.00 / 50.05 bps)", lambda p: price(*p)[0],
      [("10049.9", "10050.0"), ("10049.9", "10050.1"), ("10050.0", "10050.1")], ["FRESH", "FRESH", "LAGGING"])
check("data.max_dev_bps (mid 99.95 / 100.00 / 100.05 bps)", lambda p: price(*p)[0],
      [("10099.9", "10100.0"), ("10099.9", "10100.1"), ("10100.0", "10100.1")], ["LAGGING", "LAGGING", "INVALID"])
check("data.enter_hold_ms.dev carried by the FAIL", lambda p: price(*p)[1], [("10100.0", "10100.1")], [P.enter_hold_dev_ms])
check("percent band up edge (ask*1.05 = 10500.0)", lambda p: price(*p)[0],
      [("10499.9", "10500.0"), ("10499.9", "10500.1")], ["INVALID", "INVALID"])  # deviation dominates

# ---- 9 breadth fractions ---------------------------------------------------------------------------
from trader_domain.market_quality import (
    GlobalVerdict,
    SymbolVerdict,
    SymbolRequirements,
    aggregate_symbol,
    Admission,
    aggregate_global,
)
from tests.unit.domain.quality_support import symbol_verdict


def breadth(bad: int, good: int, quiet: int = 0) -> str:
    items = []
    for i in range(bad):
        items.append(symbol_verdict(make_record(symbol=f"B{i}USDT"), {InputKind.MARK: DataState.STALE}))
    for i in range(good):
        items.append(symbol_verdict(make_record(symbol=f"G{i}USDT")))
    for i in range(quiet):
        items.append(symbol_verdict(make_record(symbol=f"Q{i}USDT"), {InputKind.BOOK_TOP: DataState.QUIET}))
    return evaluate_breadth(items, P).state.value


check("data.global_warn_frac 0.2: 1 bad of 6 / 5 / 4", lambda d: breadth(*d), [(1, 5), (1, 4), (1, 3)], ["FRESH", "LAGGING", "LAGGING"])
check("data.global_stale_frac 0.5: 2 of 5 / 1 of 2 / 2 of 3", lambda d: breadth(*d), [(2, 3), (1, 1), (2, 1)], ["LAGGING", "STALE", "STALE"])
check("breadth: QUIET outside denominator", lambda d: breadth(*d), [(1, 3, 100)], ["LAGGING"])

# float noise on share >= frac: for all n up to 300 and 3-digit decimals
fl = []
from fractions import Fraction

for den in range(1, 301):
    for num in range(0, den + 1):
        share = num / den
        exact = Fraction(num, den)
        for thousandths in range(1, 1001):
            frac = float(Decimal(thousandths) / 1000)
            if (exact >= Fraction(thousandths, 1000)) != (share >= frac):
                fl.append((num, den, frac))
                break
        if len(fl) > 5:
            break
RESULTS.append(("breadth share >= frac: exact rational vs float for den<=300, 3-digit fractions", "no flip", f"{len(fl)} flips {fl[:3]}", not fl))

# ---- 10 admission, overage, clock step -------------------------------------------------------------
la = 900 * S
check("listing age vs 3x refresh", lambda d: evaluate_admission(rcd, listing_age_ns=la + d, listing_max_age_ns=la).value, [-1, 0, 1], ["SCORED", "SCORED", "LISTING_UNKNOWN"])
check("data.max_msg_age_ms", lambda d: is_overage_message(float(P.max_msg_age_ms + d), P), [-1, 0, 1], [False, False, True])

# ---- 11 hysteresis: clear hold, enter hold --------------------------------------------------------------
def clear_at(delta_ns: int) -> str:
    h = VerdictHysteresis(P)
    t = 1000 * S
    h.apply("x", verdict(InputKind.MARK, DataState.STALE), t)
    out = None
    h.apply("x", verdict(InputKind.MARK, DataState.FRESH), t + 1)
    out = h.apply("x", verdict(InputKind.MARK, DataState.FRESH), t + 1 + P.clear_hold_ns + delta_ns)
    return out.state.value


check("data.clear_hold_s (from first good raw)", clear_at, [-1, 0, 1], ["STALE", "FRESH", "FRESH"])


def hold_at(delta_ns: int) -> str:
    h = VerdictHysteresis(P)
    t = 1000 * S
    raw = verdict(InputKind.LATENCY, DataState.STALE, hold_ms=P.enter_hold_lag_ms)
    h.apply("g", verdict(InputKind.LATENCY, DataState.FRESH), t)
    h.apply("g", raw, t + 1)
    return h.apply("g", raw, t + 1 + P.enter_hold_lag_ms * MS + delta_ns).state.value


check("data.enter_hold_ms.lag", hold_at, [-1, 0, 1], ["LAGGING", "STALE", "STALE"])

# ---- print ------------------------------------------------------------------------------------------
bad = [r for r in RESULTS if not r[3]]
print(f"{len(RESULTS)} boundary checks, {len(bad)} deviate from the expected boundary behaviour")
for name, expected, got, ok in RESULTS:
    print(("OK   " if ok else "FLAG ") + name)
    if not ok:
        print("       expected", expected)
        print("       got     ", got)
