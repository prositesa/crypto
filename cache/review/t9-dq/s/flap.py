"""Flapping: alternate raw inputs around each threshold; count shown-state changes against the hysteresis.

Run from the pristine copy: cd clean && PYTHONPATH=src python -X utf8 ../s/flap.py
"""

import sys
from decimal import Decimal

sys.path.insert(0, ".")

from tests.unit.domain.market_support import book_top, make_record, mark_tick
from tests.unit.domain.quality_support import NOW, POLICY, MS, S, connection_facts, lag_stats, proof, top_facts
from trader_domain.market_quality import (
    REST_RTT_SAMPLES,
    DataState,
    MarkFacts,
    RestRttWindow,
    VerdictHysteresis,
    WindowStats,
    evaluate_book_top,
    evaluate_breadth,
    evaluate_connection,
    evaluate_latency,
    evaluate_loop_lag,
    evaluate_mark,
    evaluate_price,
    evaluate_reconnects,
    evaluate_rest_rtt,
    silence_limit_ms,
)
from tests.unit.domain.quality_support import symbol_verdict
from trader_domain.market_quality import InputKind

P = POLICY
rcd = make_record()
DURATION = 1200  # seconds

# (good_s, bad_s) duty cycles. The hold is clear_hold_s = 30.
CYCLES = [(1, 1), (20, 1), (29, 1), (30, 1), (31, 1), (60, 5), (2, 30), (5, 6)]


def gen_mark(bad: bool, t: int):
    age = P.max_age_mark_ms * MS + (1 if bad else -1)
    return evaluate_mark(MarkFacts(last_received_mono_ns=NOW + t * S - age, from_rest=False), DataState.FRESH, P, NOW + t * S)


def gen_conn(bad: bool, t: int):
    sil = P.conn_silence_ms * MS + (1 if bad else -1)
    now = NOW + t * S
    return evaluate_connection(connection_facts(last_frame_mono_ns=now - sil), P, now)


def gen_top(bad: bool, t: int):
    now = NOW + t * S
    limit = silence_limit_ms(10.0, throttled=False, policy=P) * MS
    sil = limit + (1 if bad else -1)
    return evaluate_book_top(top_facts(last_change_mono_ns=now - sil), connection=DataState.FRESH, heartbeat_ok=True, policy=P, now_mono_ns=now)


def gen_lat_warn(bad: bool, t: int):
    return evaluate_latency(lag_stats(p95=P.lag_warn_ms + (1 if bad else -1), p50=100.0, p99=2000.0, excess_p50=0.0), 0.0, P)


def gen_lat_fail(bad: bool, t: int):
    return evaluate_latency(lag_stats(p95=P.max_lag_ms + (1 if bad else -1), p50=100.0, p99=4000.0, excess_p50=0.0), 0.0, P)


def gen_excess(bad: bool, t: int):
    return evaluate_latency(lag_stats(p95=100.0, excess_p50=P.lag_excess_fail_ms + (1 if bad else -1)), 0.0, P)


def gen_rtt(bad: bool, t: int):
    w = RestRttWindow()
    for i in range(REST_RTT_SAMPLES):
        w.add("fapi", NOW + t * S - i * S, float(P.rest_rtt_fail_ms + (1 if bad else 0)))
    return evaluate_rest_rtt(w, P, NOW + t * S)


def gen_loop(bad: bool, t: int):
    return evaluate_loop_lag(WindowStats(n=100, p50=1.0, p95=1.0, p99=float(P.loop_lag_fail_ms + (1 if bad else 0))), P)


def gen_reconn(bad: bool, t: int):
    n = P.reconnect_storm_n if bad else P.reconnect_storm_n - 1
    now = NOW + t * S
    return evaluate_reconnects([now] * n, P, now)


MARK = Decimal("10000.0")


def gen_dev(bad: bool, t: int):
    bid, ask = ("10100.0", "10100.1") if bad else ("10099.9", "10100.1")
    top = book_top(bid=Decimal(bid), ask=Decimal(ask), bid_qty=Decimal(1), ask_qty=Decimal(1))
    return evaluate_price(rcd, top, mark_tick(mark=MARK, index=MARK), P)


def gen_dev_fail(bad: bool, t: int):
    bid, ask = ("10100.0", "10100.1") if bad else ("10099.9", "10100.0")
    top = book_top(bid=Decimal(bid), ask=Decimal(ask), bid_qty=Decimal(1), ask_qty=Decimal(1))
    return evaluate_price(rcd, top, mark_tick(mark=MARK, index=MARK), P)


def gen_breadth(bad: bool, t: int):
    items = [symbol_verdict(make_record(symbol=f"B{i}USDT"), {InputKind.MARK: DataState.STALE}) for i in range(1 if bad else 0)]
    items += [symbol_verdict(make_record(symbol=f"G{i}USDT")) for i in range(1)]
    return evaluate_breadth(items, P)


GENS = {
    "mark age 4000ms": gen_mark,
    "conn silence 3000ms": gen_conn,
    "book top silence limit": gen_top,
    "lag p95 warn 1500": gen_lat_warn,
    "lag p95 fail 3000 (hold 5 s)": gen_lat_fail,
    "lag excess fail 2500": gen_excess,
    "rest rtt fail 4000": gen_rtt,
    "loop lag fail 2000": gen_loop,
    "reconnect storm 5": gen_reconn,
    "deviation warn..fail (100.0 bps, hold 3 s)": gen_dev,
    "deviation fail 100.05 bps vs 100.0 bps": gen_dev_fail,
    "breadth 50%": gen_breadth,
}

print(f"{'input':44s} " + " ".join(f"{g}/{b}".rjust(7) for g, b in CYCLES) + "   (shown-state changes in", DURATION, "s; raw changes in brackets for the first cycle)")
worst = 0
for name, gen in GENS.items():
    row = []
    for good, bad in CYCLES:
        h = VerdictHysteresis(P)
        last = None
        changes = 0
        raw_changes = 0
        raw_last = None
        period = good + bad
        for t in range(DURATION):
            is_bad = (t % period) >= good
            raw = gen(is_bad, t)
            shown = h.apply("x", raw, NOW + t * S)
            if last is not None and shown.state is not last:
                changes += 1
            if raw_last is not None and raw.state is not raw_last:
                raw_changes += 1
            last, raw_last = shown.state, raw.state
        row.append((changes, raw_changes))
        # bound: one enter + one clear per cycle, clears only when good >= clear hold
        cycles = DURATION // period + 1
        bound = 1 + (2 * cycles if good >= P.clear_hold_s else 0) + 1
        if changes > bound:
            print("  !! over the bound:", name, good, bad, changes, bound)
        worst = max(worst, changes)
    print(f"{name:44s} " + " ".join(f"{c}".rjust(7) for c, _ in row) + "   raw " + ",".join(str(r) for _, r in row))
print("max shown changes in any cell:", worst)
