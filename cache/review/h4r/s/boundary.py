"""H4 boundary flips: every threshold of the data-quality model at limit-1, limit, limit+1.

Prints one row per threshold and the states at the three points, and whether they match the
documented semantics (plan T9 / Appendix A). Run with PYTHONPATH=<work>;<work>/src.
"""

from decimal import Decimal

from tests.unit.domain.market_support import book_top, make_record, mark_tick
from tests.unit.domain.quality_support import (
    BOOK_POLICY,
    MS,
    NOW,
    POLICY,
    S,
    book_facts,
    connection_facts,
    lag_stats,
    proof,
    top_facts,
)
from trader_domain.market_quality import (
    DataState,
    InputKind,
    LagStats,
    LinkPhase,
    MarkFacts,
    RestRttWindow,
    VerdictHysteresis,
    WindowStats,
    _make,
    evaluate_book,
    evaluate_book_top,
    evaluate_breadth,
    evaluate_connection,
    evaluate_latency,
    evaluate_loop_lag,
    evaluate_mark,
    evaluate_price,
    evaluate_reconnects,
    evaluate_rest_rtt,
    is_overage_message,
    silence_limit_ms,
)
from tests.unit.domain.quality_support import symbol_verdict

P = POLICY
rows: list[tuple[str, str, str, str, str]] = []
bad: list[str] = []


def record(name: str, below: object, at: object, above: object, expect: tuple[object, object, object]) -> None:
    got = (below, at, above)
    ok = all(str(g) == str(e) for g, e in zip(got, expect))
    rows.append((name, str(below), str(at), str(above), "ok" if ok else f"MISMATCH expected {expect}"))
    if not ok:
        bad.append(name)


F, L, ST, D, U, I, Q, G = (
    DataState.FRESH,
    DataState.LAGGING,
    DataState.STALE,
    DataState.DISCONNECTED,
    DataState.UNKNOWN,
    DataState.INVALID,
    DataState.QUIET,
    DataState.GAP,
)

# MD-01 conn_silence_ms (strict: silence EQUAL to the limit is alive)
lim = P.conn_silence_ms * MS


def conn(silence_ns: int) -> DataState:
    return evaluate_connection(connection_facts(last_frame_mono_ns=NOW - silence_ns), P, NOW).state


record("MD-01 conn_silence_ms", conn(lim - 1), conn(lim), conn(lim + 1), (F, F, D))

# MD-02 first_msg_deadline_ms: still UNKNOWN; reason flips
dl = P.first_msg_deadline_ms * MS


def first(waited: int) -> str:
    v = evaluate_connection(
        connection_facts(last_frame_mono_ns=None, acked_mono_ns=NOW - waited), P, NOW
    )
    return f"{v.state.value}:{v.reasons[0].name}"


record(
    "MD-02 first_msg_deadline_ms",
    first(dl - 1),
    first(dl),
    first(dl + 1),
    ("UNKNOWN:AWAITING_FIRST_FRAME", "UNKNOWN:AWAITING_FIRST_FRAME", "UNKNOWN:SUBSCRIPTION_SILENT"),
)

# MD-10 mark age
ml = P.max_age_mark_ms * MS


def mark(age: int, rest: bool = False) -> DataState:
    return evaluate_mark(MarkFacts(last_received_mono_ns=NOW - age, from_rest=rest), F, P, NOW).state


record("MD-10 max_age_ms.mark", mark(ml - 1), mark(ml), mark(ml + 1), (F, F, ST))
mr = P.max_age_mark_rest_ms * MS
record(
    "MD-10 max_age_ms.mark_rest",
    mark(mr - 1, True),
    mark(mr, True),
    mark(mr + 1, True),
    (L, L, ST),
)

# MD-11 silence limit at the floor (rate high) and at the cap (rate 0)
for throttled in (False, True):
    for rate in (100.0, 0.0):
        tl = silence_limit_ms(rate, throttled=throttled, policy=P) * MS

        def top(sil: int, *, t: bool = throttled, r: float = rate) -> DataState:
            return evaluate_book_top(
                top_facts(last_change_mono_ns=NOW - sil, throttled=t, rate_per_s=r),
                connection=F,
                heartbeat_ok=True,
                policy=P,
                now_mono_ns=NOW,
            ).state

        record(
            f"MD-11 silence T_s={tl // MS} ms (throttled={throttled}, rate={rate})",
            top(tl - 1),
            top(tl),
            top(tl + 1),
            (F, F, ST),
        )

# MD-11 proof grace (D12): a proof AHEAD of local is a GAP once graced (>= grace)
for throttled, grace in ((False, P.verify_grace_ms), (True, P.verify_grace_throttled_ms)):
    g = grace * MS

    def ahead(age: int, *, t: bool = throttled) -> DataState:
        return evaluate_book_top(
            top_facts(
                throttled=t,
                proofs=(proof(verified_at_mono_ns=NOW - age, rest_update_id=1001),),
            ),
            connection=F,
            heartbeat_ok=True,
            policy=P,
            now_mono_ns=NOW,
        ).state

    record(f"D12 grace {grace} ms (throttled={throttled})", ahead(g - 1), ahead(g), ahead(g + 1), (F, G, G))

# MD-11 proof max age (covers at <= max age)
pa = P.verify_max_age_s * S


def quiet(age: int) -> DataState:
    return evaluate_book_top(
        top_facts(
            last_change_mono_ns=NOW - 3600 * S,
            tracking_since_mono_ns=NOW - 7200 * S,
            rate_per_s=0.0,
            proofs=(proof(verified_at_mono_ns=NOW - age),),
        ),
        connection=F,
        heartbeat_ok=True,
        policy=P,
        now_mono_ns=NOW,
    ).state


record("MD-11 verify_max_age_s", quiet(pa - 1), quiet(pa), quiet(pa + 1), (Q, Q, ST))

# MD-24 deviation (bps of mark): warn 50, max 100, strict
rec = make_record(percent_price_up=None, percent_price_down=None)
mk = Decimal("100000.0")


def dev(bps: str) -> tuple[DataState, int]:
    # mid = mark * (1 + bps/1e4); bid/ask straddle the mid by one tick
    mid = mk * (1 + Decimal(bps) / Decimal(10_000))
    t = book_top(bid=mid - Decimal("0.1"), ask=mid + Decimal("0.1"))
    v = evaluate_price(rec, t, mark_tick(mark=mk, index=mk), P)
    return v.state, v.enter_hold_ms


record("MD-24 warn_dev_bps 50", dev("49.99")[0], dev("50")[0], dev("50.01")[0], (F, F, L))
record("MD-24 max_dev_bps 100", dev("99.99")[0], dev("100")[0], dev("100.01")[0], (L, L, I))

# MD-05 absolute lag: p95 + uncertainty vs warn 1500 / max 3000
unc = 147.0


def lag(p95: float) -> DataState:
    return evaluate_latency(lag_stats(p95=p95), unc, P).state


record("MD-05 lag_warn_ms 1500 (p95+u)", lag(1500 - unc - 1), lag(1500 - unc), lag(1500 - unc + 1), (F, F, L))
record("MD-05 max_lag_ms 3000 (p95+u)", lag(3000 - unc - 1), lag(3000 - unc), lag(3000 - unc + 1), (L, L, ST))


def exc(x: float) -> DataState:
    return evaluate_latency(lag_stats(excess_p50=x), unc, P).state


record("MD-06 lag_excess_warn_ms 800", exc(799), exc(800), exc(801), (F, F, L))
record("MD-06 lag_excess_fail_ms 2500", exc(2499), exc(2500), exc(2501), (L, L, ST))


def nlag(p95: float) -> DataState:
    return evaluate_latency(lag_stats(p95=p95, p50=p95), unc, P).state


tol = max(P.lag_warn_ms // 10, 100)
record(
    "F6 negative lag -(u+tol)",
    nlag(-(unc + tol) + 1),
    nlag(-(unc + tol)),
    nlag(-(unc + tol) - 1),
    (F, F, U),
)


def samples(n: int) -> DataState:
    return evaluate_latency(lag_stats(n=n), unc, P).state


record("MIN_LAG_SAMPLES 5", samples(4), samples(5), samples(6), (U, F, F))


# MD-07 REST rtt per host
def rtt(ms: float) -> DataState:
    w = RestRttWindow()
    for i in range(8):
        w.add("fapi", NOW - i * S, ms)
    return evaluate_rest_rtt(w, P, NOW).state


record("MD-07 rest_rtt_warn_ms 1000", rtt(999), rtt(1000), rtt(1001), (F, F, L))
record("MD-07 rest_rtt_fail_ms 4000", rtt(3999), rtt(4000), rtt(4001), (L, L, ST))


def rtt_age(age: int) -> DataState:
    w = RestRttWindow()
    w.add("fapi", NOW - age, 300.0)
    return evaluate_rest_rtt(w, P, NOW).state


va = P.verify_max_age_s * S
record("MD-07 sample age (verify_max_age_s)", rtt_age(va - 1), rtt_age(va), rtt_age(va + 1), (F, F, U))


# MD-08 loop lag p99
def loop(p99: float) -> DataState:
    return evaluate_loop_lag(WindowStats(n=100, p50=1.0, p95=1.0, p99=p99), P).state


record("MD-08 loop_lag_warn_ms 500", loop(499), loop(500), loop(501), (F, F, L))
record("MD-08 loop_lag_fail_ms 2000", loop(1999), loop(2000), loop(2001), (L, L, ST))


# MD-03 reconnect storm (>=) and window (inclusive)
def storm(n: int) -> DataState:
    return evaluate_reconnects([NOW - i * S for i in range(n)], P, NOW).state


record("MD-03 reconnect warn n=3", storm(2), storm(3), storm(4), (F, L, L))
record("MD-03 reconnect_storm_n 5", storm(4), storm(5), storm(6), (L, ST, ST))
w = P.reconnect_storm_window_s * S


def win(age: int) -> DataState:
    return evaluate_reconnects([NOW - age] + [NOW] * 4, P, NOW).state


record("MD-03 reconnect window 600 s", win(w - 1), win(w), win(w + 1), (ST, ST, L))


# MD-52 breadth (>=)
def breadth(bad_n: int, total: int = 100) -> DataState:
    vs = [
        symbol_verdict(states={InputKind.MARK: ST if i < bad_n else F}) for i in range(total)
    ]
    return evaluate_breadth(vs, P).state


record("MD-52 global_warn_frac 0.2", breadth(19), breadth(20), breadth(21), (F, L, L))
record("MD-52 global_stale_frac 0.5", breadth(49), breadth(50), breadth(51), (L, ST, ST))


# MD-35 book verify age, MD-34 resyncs
bv = BOOK_POLICY.verify_max_age_s * S


def bage(age: int) -> DataState:
    return evaluate_book(book_facts(last_verified_mono_ns=NOW - age), BOOK_POLICY, NOW).state


record("MD-35 book.verify_max_age_s", bage(bv - 1), bage(bv), bage(bv + 1), (F, F, U))


def rs(n: int) -> DataState:
    return evaluate_book(book_facts(resyncs_in_window=n), BOOK_POLICY, NOW).state


record("MD-34 book.max_resyncs_per_hour 6", rs(5), rs(6), rs(7), (F, F, DataState.DESYNC))


def mm(n: int) -> DataState:
    return evaluate_book(book_facts(top_mismatch_streak=n), BOOK_POLICY, NOW).state


record("MD-33 mismatch streak 2", mm(1), mm(2), mm(3), (F, DataState.DESYNC, DataState.DESYNC))

# max_msg_age_ms
record(
    "MD-10 max_msg_age_ms 10000",
    is_overage_message(9999.0, P),
    is_overage_message(10000.0, P),
    is_overage_message(10001.0, P),
    (False, False, True),
)


# MD-54 holds: statistical FAIL shown after enter_hold (>=), clear after clear_hold (>=)
def held(after_ms: int, hold_ms: int = P.enter_hold_dev_ms) -> DataState:
    h = VerdictHysteresis(P)
    raw = _make(InputKind.PRICE, I, (next(iter(__import__("trader_domain.market_quality", fromlist=["Reason"]).Reason)),), hold_ms=hold_ms)
    h.apply("X", _make(InputKind.PRICE, F), NOW - 100 * S)
    t0 = NOW
    h.apply("X", raw, t0)
    return h.apply("X", raw, t0 + after_ms * MS).state


record("MD-54 enter_hold_ms.dev 3000", held(2999), held(3000), held(3001), (L, I, I))
record(
    "MD-54 enter_hold_ms.lag 5000",
    held(4999, P.enter_hold_lag_ms),
    held(5000, P.enter_hold_lag_ms),
    held(5001, P.enter_hold_lag_ms),
    (L, I, I),
)


def clear(after_ms: int, state: DataState = ST) -> DataState:
    from trader_domain.market_quality import Reason

    h = VerdictHysteresis(P)
    h.apply("X", _make(InputKind.MARK, F), NOW - 100 * S)
    h.apply("X", _make(InputKind.MARK, state, (Reason.HEARTBEAT_MISSING,)), NOW - 50 * S)
    t0 = NOW
    h.apply("X", _make(InputKind.MARK, F), t0)
    return h.apply("X", _make(InputKind.MARK, F), t0 + after_ms * MS).state


ch = P.clear_hold_s * 1000
record("MD-54 clear_hold_s 30", clear(ch - 1), clear(ch), clear(ch + 1), (ST, F, F))
record(
    "MD-54 DESYNC clears after 2x",
    clear(2 * ch - 1, DataState.DESYNC),
    clear(2 * ch, DataState.DESYNC),
    clear(2 * ch + 1, DataState.DESYNC),
    (DataState.DESYNC, F, F),
)

width = max(len(r[0]) for r in rows)
for r in rows:
    print(f"{r[0]:<{width}}  {r[1]:>32} | {r[2]:>32} | {r[3]:>32}  {r[4]}")
print()
print("MISMATCHES:", bad or "none")
