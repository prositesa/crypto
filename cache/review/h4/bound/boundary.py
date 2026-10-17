"""H4 boundary-flip harness: every threshold at (limit-1, limit, limit+1) against the PLAN's operator.

Oracle = the plan text (strict '>' for 'above', '>=' where the plan says 'at least'), written here
independently of the tests. Run with cwd = the review copy and PYTHONPATH = copy/src:copy.
"""

import sys
from decimal import Decimal

from tests.unit.domain.market_support import book_top, make_record, mark_tick
from tests.unit.domain.quality_support import (
    BOOK_POLICY,
    NOW,
    POLICY,
    QUARTER_MS,
    S,
    bar_open_ms,
    book_facts,
    connection_facts,
    lag_stats,
    proof,
    series_facts,
    symbol_verdict,
    top_facts,
)
from trader_domain.candles import Timeframe, last_closed_open_ms
from trader_domain.clock import NS_PER_MS
from trader_domain.market_quality import (
    BarLookup,
    DataState,
    InputKind,
    MarkFacts,
    RestRttWindow,
    WindowStats,
    evaluate_book,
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
)
from trader_domain.order_book import BookState

P = POLICY
MS = NS_PER_MS
bad = 0
total = 0


def check(label: str, got: object, want: object) -> None:
    global bad, total
    total += 1
    if got != want:
        bad += 1
        print(f"MISMATCH {label}: got {got!r} want {want!r}")


def top_state(f):
    return evaluate_book_top(
        f, connection=DataState.FRESH, heartbeat_ok=True, policy=P, now_mono_ns=NOW
    ).state


# ---- MD-01 connection silence: > conn_silence_ms is DISCONNECTED
lim = P.conn_silence_ms
for d, want in ((-1, DataState.FRESH), (0, DataState.FRESH), (1, DataState.DISCONNECTED)):
    f = connection_facts(last_frame_mono_ns=NOW - (lim + d) * MS)
    check(f"MD-01 silence {lim + d}", evaluate_connection(f, P, NOW).state, want)

# ---- MD-02 first message deadline: > first_msg_deadline_ms after the ack
lim = P.first_msg_deadline_ms
for d, want in ((-1, "AWAITING_FIRST_FRAME"), (0, "AWAITING_FIRST_FRAME"), (1, "SUBSCRIPTION_SILENT")):
    f = connection_facts(last_frame_mono_ns=None, acked_mono_ns=NOW - (lim + d) * MS)
    v = evaluate_connection(f, P, NOW)
    check(f"MD-02 wait {lim + d}", v.reasons[0].name, want)
    check(f"MD-02 wait {lim + d} state", v.state, DataState.UNKNOWN)

# ---- MD-10 mark age: > max_age_mark_ms is STALE
lim = P.max_age_mark_ms
for d, want in ((-1, DataState.FRESH), (0, DataState.FRESH), (1, DataState.STALE)):
    f = MarkFacts(last_received_mono_ns=NOW - (lim + d) * MS, from_rest=False)
    check(f"MD-10 mark age {lim + d}", evaluate_mark(f, DataState.FRESH, P, NOW).state, want)
lim = P.max_age_mark_rest_ms
for d, want in ((-1, DataState.LAGGING), (0, DataState.LAGGING), (1, DataState.STALE)):
    f = MarkFacts(last_received_mono_ns=NOW - (lim + d) * MS, from_rest=True)
    check(f"MD-10 mark rest age {lim + d}", evaluate_mark(f, DataState.FRESH, P, NOW).state, want)

# ---- MD-11 book top: silence <= T_s FRESH
for d, want in ((-1, DataState.FRESH), (0, DataState.FRESH), (1, DataState.STALE)):
    check(f"MD-11 realtime floor 2000{d:+d}",
          top_state(top_facts(last_change_mono_ns=NOW - (2000 + d) * MS, rate_per_s=10.0)), want)
    check(f"MD-11 throttled floor 12000{d:+d}",
          top_state(top_facts(last_change_mono_ns=NOW - (12000 + d) * MS, rate_per_s=5.0, throttled=True)), want)
    check(f"MD-11 k/rate 24000{d:+d}",
          top_state(top_facts(last_change_mono_ns=NOW - (24000 + d) * MS, rate_per_s=0.5)), want)
    check(f"MD-11 cap 180000{d:+d}",
          top_state(top_facts(last_change_mono_ns=NOW - (180000 + d) * MS, rate_per_s=0.0)), want)

base = dict(last_change_mono_ns=NOW - 30 * S, rate_per_s=10.0, local_update_id=1000)
for age_ms, want in ((1999, DataState.STALE), (2000, DataState.QUIET), (2001, DataState.QUIET)):
    f = top_facts(**base, proofs=(proof(verified_at_mono_ns=NOW - age_ms * MS, rest_update_id=1000),))
    check(f"MD-11 grace rt proof age {age_ms}", top_state(f), want)
base_t = dict(last_change_mono_ns=NOW - 100 * S, rate_per_s=0.2, throttled=True, local_update_id=1000)
for age_ms, want in ((7999, DataState.STALE), (8000, DataState.QUIET)):
    f = top_facts(**base_t, proofs=(proof(verified_at_mono_ns=NOW - age_ms * MS, rest_update_id=1000),))
    check(f"MD-11 grace thr proof age {age_ms}", top_state(f), want)
for age_ms, want in ((180000, DataState.QUIET), (180001, DataState.STALE)):
    f = top_facts(last_change_mono_ns=NOW - 400 * S, rate_per_s=10.0, local_update_id=1000,
                  proofs=(proof(verified_at_mono_ns=NOW - age_ms * MS, rest_update_id=1000),))
    check(f"MD-11 proof max age {age_ms}", top_state(f), want)
for dt, want in ((-1, DataState.STALE), (0, DataState.QUIET), (1, DataState.QUIET)):
    start = NOW - 100 * S
    f = top_facts(last_change_mono_ns=start, rate_per_s=10.0, local_update_id=1000,
                  proofs=(proof(verified_at_mono_ns=start + dt, rest_update_id=1000),))
    check(f"MD-11 proof vs silence start {dt:+d}ns", top_state(f), want)
for rest_id, want in ((999, DataState.QUIET), (1000, DataState.QUIET), (1001, DataState.GAP)):
    f = top_facts(last_change_mono_ns=NOW - 100 * S, rate_per_s=10.0, local_update_id=1000,
                  proofs=(proof(verified_at_mono_ns=NOW - 10 * S, rest_update_id=rest_id),))
    check(f"MD-11 rest id {rest_id}", top_state(f), want)
f = top_facts(last_change_mono_ns=NOW - 1 * S, rate_per_s=10.0, local_update_id=1000,
              proofs=(proof(verified_at_mono_ns=NOW - 1 * S, rest_update_id=5000),))
check("MD-11 ahead within grace is not GAP", top_state(f), DataState.FRESH)
for rest_id in (999, 1000, 1001):
    f = top_facts(last_change_mono_ns=NOW - 1 * S, local_update_id=1000,
                  proofs=(proof(verified_at_mono_ns=NOW - 10 * S, rest_update_id=rest_id, top_matches=False),))
    check(f"MD-11 top_matches False at rest id {rest_id}", top_state(f) in (DataState.DESYNC, DataState.GAP), True)


# ---- MD-20..24 price
def dev_verdict(mid: str):
    x = Decimal(mid)
    top = book_top(bid=x - Decimal("0.1"), ask=x + Decimal("0.1"))
    return evaluate_price(make_record(), top, mark_tick(mark=Decimal(100000)), P)


for mid, want_state, want_hold in (
    ("100499.9", DataState.FRESH, 0),
    ("100500.0", DataState.FRESH, 0),
    ("100500.1", DataState.LAGGING, 0),
    ("100999.9", DataState.LAGGING, 0),
    ("101000.0", DataState.LAGGING, 0),
    ("101000.1", DataState.INVALID, P.enter_hold_dev_ms),
    ("98999.9", DataState.INVALID, P.enter_hold_dev_ms),
):
    v = dev_verdict(mid)
    check(f"MD-24 mid {mid}", (v.state, v.enter_hold_ms), (want_state, want_hold))
mk = mark_tick(mark=Decimal(100000))
v = evaluate_price(make_record(), book_top(bid=Decimal("100000.1"), ask=Decimal("100000.0")), mk, P)
check("MD-23 crossed", (v.state, v.enter_hold_ms), (DataState.CROSSED, 0))
v = evaluate_price(make_record(), book_top(bid=Decimal("100000.0"), ask=Decimal("100000.0")), mk, P)
check("MD-23 locked bid==ask is crossed", v.state, DataState.CROSSED)
v = evaluate_price(make_record(), book_top(bid=Decimal(0), bid_qty=Decimal(0)), mk, P)
check("MD-23 empty bid side", v.state, DataState.CROSSED)
v = evaluate_price(make_record(), book_top(bid_qty=Decimal(0)), mark_tick(), P)
check("MD-20 zero qty", v.state, DataState.INVALID)
v = evaluate_price(make_record(), book_top(bid=Decimal("82784.35"), ask=Decimal("82784.40")), mark_tick(mark=Decimal("82784")), P)
check("MD-21 off tick", v.state, DataState.INVALID)
v = evaluate_price(make_record(), book_top(bid=Decimal("94999.9"), ask=Decimal("95000.1")), mk, P)
check("MD-22 below band", v.state, DataState.INVALID)

# ---- MD-05 / MD-06 latency
U = 100.0
tol = max(P.lag_warn_ms // 10, 100)


def lat(p95, excess=0.0, unc=U, n=200):
    return evaluate_latency(
        lag_stats(n=n, p50=100.0, p95=p95, p99=p95, trailing_min=80.0, excess_p50=excess), unc, P
    )


for p95, want, hold in (
    (P.lag_warn_ms - U - 1, DataState.FRESH, 0),
    (P.lag_warn_ms - U, DataState.FRESH, 0),
    (P.lag_warn_ms - U + 1, DataState.LAGGING, 0),
    (P.max_lag_ms - U - 1, DataState.LAGGING, 0),
    (P.max_lag_ms - U, DataState.LAGGING, 0),
    (P.max_lag_ms - U + 1, DataState.STALE, P.enter_hold_lag_ms),
):
    v = lat(p95)
    check(f"MD-05 p95 {p95}", (v.state, v.enter_hold_ms), (want, hold))
for ex, want in (
    (P.lag_excess_warn_ms - 1, DataState.FRESH), (P.lag_excess_warn_ms, DataState.FRESH),
    (P.lag_excess_warn_ms + 1, DataState.LAGGING),
    (P.lag_excess_fail_ms - 1, DataState.LAGGING), (P.lag_excess_fail_ms, DataState.LAGGING),
    (P.lag_excess_fail_ms + 1, DataState.STALE),
):
    check(f"MD-06 excess {ex}", lat(100.0, ex).state, want)
check("MD-05 n=4", lat(100.0, n=4).state, DataState.UNKNOWN)
check("MD-05 n=5", lat(100.0, n=5).state, DataState.FRESH)
check("MD-05 unusable clock", lat(100.0, unc=None).state, DataState.UNKNOWN)
for p95, want in ((-(U + tol), DataState.FRESH), (-(U + tol) - 1, DataState.UNKNOWN)):
    check(f"MD-05 negative p95 {p95}", lat(p95).state, want)


# ---- MD-07 REST RTT
def rtt_verdict(median_ms: int, age_ms: int = 0):
    w = RestRttWindow()
    for _ in range(3):
        w.add("fapi", NOW - age_ms * MS, float(median_ms))
    return evaluate_rest_rtt(w, P, NOW)


for m, want in (
    (P.rest_rtt_warn_ms, DataState.FRESH), (P.rest_rtt_warn_ms + 1, DataState.LAGGING),
    (P.rest_rtt_fail_ms, DataState.LAGGING), (P.rest_rtt_fail_ms + 1, DataState.STALE),
):
    check(f"MD-07 rtt {m}", rtt_verdict(m).state, want)
for age, want in ((P.verify_max_age_s * 1000, DataState.FRESH), (P.verify_max_age_s * 1000 + 1, DataState.UNKNOWN)):
    check(f"MD-07 sample age {age}", rtt_verdict(100, age).state, want)


# ---- MD-08 loop lag
def loop(p99, n=100):
    return evaluate_loop_lag(WindowStats(n=n, p50=1.0, p95=1.0, p99=p99), P)


for m, want in (
    (P.loop_lag_warn_ms, DataState.FRESH), (P.loop_lag_warn_ms + 0.5, DataState.LAGGING),
    (P.loop_lag_fail_ms, DataState.LAGGING), (P.loop_lag_fail_ms + 0.5, DataState.STALE),
):
    check(f"MD-08 p99 {m}", loop(m).state, want)
check("MD-08 n=4", loop(1.0, 4).state, DataState.UNKNOWN)

# ---- MD-03 reconnects
win = P.reconnect_storm_window_s
for count, want in (
    (P.reconnect_warn_n - 1, DataState.FRESH), (P.reconnect_warn_n, DataState.LAGGING),
    (P.reconnect_storm_n - 1, DataState.LAGGING), (P.reconnect_storm_n, DataState.STALE),
):
    check(f"MD-03 count {count}", evaluate_reconnects([NOW - 10 * S] * count, P, NOW).state, want)
check("MD-03 stamp at window edge", evaluate_reconnects([NOW - win * S] * P.reconnect_storm_n, P, NOW).state, DataState.STALE)
check("MD-03 stamp just outside", evaluate_reconnects([NOW - win * S - 1] * P.reconnect_storm_n, P, NOW).state, DataState.FRESH)


# ---- MD-52 breadth
def breadth(n_bad: int, n_ok: int, n_quiet: int = 0):
    vs = []
    for i in range(n_bad):
        vs.append(symbol_verdict(make_record(symbol=f"B{i}USDT"), {InputKind.MARK: DataState.STALE}))
    for i in range(n_ok):
        vs.append(symbol_verdict(make_record(symbol=f"G{i}USDT")))
    for i in range(n_quiet):
        vs.append(symbol_verdict(make_record(symbol=f"Q{i}USDT"), {InputKind.BOOK_TOP: DataState.QUIET}))
    return evaluate_breadth(vs, P).state


check("MD-52 19/100", breadth(19, 81), DataState.FRESH)
check("MD-52 20/100", breadth(20, 80), DataState.LAGGING)
check("MD-52 49/100", breadth(49, 51), DataState.LAGGING)
check("MD-52 50/100", breadth(50, 50), DataState.STALE)
check("MD-52 quiet excluded", breadth(20, 80, 100), DataState.LAGGING)

# ---- MD-30..35 book
bp = BOOK_POLICY
for r, want in ((bp.max_resyncs_per_hour, DataState.FRESH), (bp.max_resyncs_per_hour + 1, DataState.DESYNC)):
    check(f"MD-34 resyncs {r}", evaluate_book(book_facts(resyncs_in_window=r), bp, NOW).state, want)
for st, want in ((1, DataState.FRESH), (2, DataState.DESYNC)):
    check(f"MD-33 streak {st}", evaluate_book(book_facts(top_mismatch_streak=st), bp, NOW).state, want)
lim = bp.verify_max_age_s
for age, want in ((lim * 1000, DataState.FRESH), (lim * 1000 + 1, DataState.UNKNOWN)):
    check(f"MD-35 verify age {age}", evaluate_book(book_facts(last_verified_mono_ns=NOW - age * MS), bp, NOW).state, want)
check("MD-35 never verified", evaluate_book(book_facts(last_verified_mono_ns=None), bp, NOW).state, DataState.UNKNOWN)
print("book state table (every BookState):")
for st in BookState:
    v = evaluate_book(book_facts(state=st), bp, NOW)
    print("   ", st.name, "->", v.state.name, [r.name for r in v.reasons])

# ---- MD-13 / MD-41 candles
latest = bar_open_ms()
next_close = latest + 2 * QUARTER_MS - 1
due = next_close + P.max_age_bar_close_ms


def cndl(now_ms, lookup=BarLookup.NOT_ASKED, hole=None):
    fs = []
    for tf in (Timeframe.M15, Timeframe.H1, Timeframe.H4):
        cur = last_closed_open_ms(now_ms, tf, P.max_age_bar_close_ms)
        m15 = tf is Timeframe.M15
        fs.append(series_facts(timeframe=tf, latest_closed_open_ms=(latest if m15 else cur),
                               lookup=(lookup if m15 else BarLookup.NOT_ASKED),
                               hole_since_mono_ns=(hole if m15 else None)))
    return evaluate_candles(fs, now_ms, P, NOW)


check("MD-13 due-1", cndl(due - 1).state, DataState.FRESH)
check("MD-13 due", cndl(due).state, DataState.LAGGING)
check("MD-13 due+1", cndl(due + 1).state, DataState.LAGGING)
dl = P.backfill_deadline_s * 1000
for d, want in ((-1, DataState.LAGGING), (0, DataState.LAGGING), (1, DataState.STALE)):
    check(f"MD-13 deadline due+{dl}{d:+d} (no lookup)", cndl(due + dl + d).state, want)
check("MD-13 NOT_FOUND at due", cndl(due, BarLookup.NOT_FOUND).state, DataState.STALE)
hl = P.backfill_deadline_s
for d, want in ((-1, DataState.LAGGING), (0, DataState.LAGGING), (1, DataState.GAP)):
    fs = [series_facts(timeframe=tf, latest_closed_open_ms=last_closed_open_ms(due - 1, tf, P.max_age_bar_close_ms),
                       hole_since_mono_ns=(NOW - (hl * S + d) if tf is Timeframe.M15 else None))
          for tf in (Timeframe.M15, Timeframe.H1, Timeframe.H4)]
    check(f"MD-41 hole age {hl}s{d:+d}ns", evaluate_candles(fs, due - 1, P, NOW).state, want)

print(f"\n{total} boundary checks, {bad} mismatches")
sys.exit(1 if bad else 0)
