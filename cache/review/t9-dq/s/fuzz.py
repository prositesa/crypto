"""Property fuzz of the evaluators: no PASS without its proof, gate invariants, NaN/missing inputs.

Run from the pristine copy:  cd clean && PYTHONPATH=src python -X utf8 ../s/fuzz.py
"""

import math
import random
import sys
from decimal import Decimal

sys.path.insert(0, ".")

from tests.unit.domain.market_support import book_top, make_record, mark_tick
from tests.unit.domain.quality_support import (
    BOOK_POLICY,
    NOW,
    POLICY,
    MS,
    S,
    bar_open_ms,
    book_facts,
    connection_facts,
    lag_stats,
    proof,
    series_facts,
    top_facts,
    verdict,
)
from trader_domain.candles import Timeframe
from trader_domain.market_quality import (
    GLOBAL_KINDS,
    SYMBOL_KINDS,
    Admission,
    BarLookup,
    BookFacts,
    ConnectionFacts,
    DataState,
    GlobalState,
    InputKind,
    LagStats,
    LatencyTracker,
    LinkPhase,
    MarkFacts,
    RestProof,
    RestRttWindow,
    SymbolRequirements,
    TopFacts,
    WindowStats,
    aggregate_global,
    aggregate_symbol,
    entry_gate_open,
    evaluate_book,
    evaluate_book_top,
    evaluate_candles,
    evaluate_connection,
    evaluate_latency,
    evaluate_loop_lag,
    evaluate_mark,
    evaluate_price,
    silence_limit_ms,
    status_of,
)
from trader_domain.order_book import BookState

P = POLICY
rng = random.Random(20261011)
FAILS: list[str] = []
PASS_STATES = (DataState.FRESH, DataState.QUIET)


def fail(msg: str) -> None:
    if len(FAILS) < 40:
        FAILS.append(msg)


def pick_ns(base: int) -> int:
    """A time offset near a threshold (in ns): base +- {0,1,1ms,1s} or random."""
    return max(0, base + rng.choice([0, 1, -1, MS, -MS, S, -S, 0, 0, rng.randint(-5 * S, 5 * S)]))


# ---------------------------------------------------------------- book top
N = 60_000
quiet = fresh = 0
for _ in range(N):
    throttled = rng.random() < 0.4
    rate = rng.choice([0.0, 0.001, 0.0667, 0.2, 1.0, 5.0, 100.0, rng.random() * 3])
    limit_ms = silence_limit_ms(rate, throttled=throttled, policy=P)
    has_top = rng.random() < 0.95
    since_change = pick_ns(limit_ms * MS) if rng.random() < 0.8 else rng.randint(0, 400) * S
    track_age = rng.choice([3600 * S, since_change // 2, since_change + 5 * S, pick_ns(limit_ms * MS)])
    local_id = rng.choice([1000, 1000, 1000, 500])
    proofs = []
    for _p in range(rng.choice([0, 0, 1, 2, 3])):
        age = rng.choice([pick_ns(P.verify_max_age_s * S), pick_ns(P.verify_grace_ms * MS), pick_ns(P.verify_grace_throttled_ms * MS), rng.randint(0, 300) * S, since_change + rng.randint(-5, 5) * S])
        age = max(0, age)
        proofs.append(
            RestProof(
                verified_at_mono_ns=NOW - age,
                rest_update_id=rng.choice([local_id, local_id, local_id - 1, local_id + 1, local_id + 500]),
                top_matches=rng.random() < 0.9,
            )
        )
    facts = TopFacts(
        last_change_mono_ns=(NOW - since_change) if has_top else None,
        tracking_since_mono_ns=NOW - track_age,
        local_update_id=local_id if has_top else None,
        throttled=throttled,
        rate_per_s=rate,
        session_no_trading=rng.random() < 0.3,
        proofs=tuple(proofs),
    )
    conn = rng.choice([DataState.FRESH] * 8 + [DataState.DISCONNECTED, DataState.UNKNOWN])
    hb = rng.random() < 0.9
    v = evaluate_book_top(facts, connection=conn, heartbeat_ok=hb, policy=P, now_mono_ns=NOW)
    # oracle properties
    if v.state in PASS_STATES:
        if conn is not DataState.FRESH:
            fail(f"PASS on a {conn} link {facts}")
        if not hb:
            fail(f"PASS without heartbeat {facts}")
        if not has_top:
            fail("PASS without a top")
        since = max(NOW - since_change, NOW - track_age)
        silence = max(0, NOW - since)
        graced = [p for p in proofs if NOW - p.verified_at_mono_ns >= (P.verify_grace_throttled_ms if throttled else P.verify_grace_ms) * MS]
        newest = max(graced, key=lambda p: p.verified_at_mono_ns, default=None)
        if newest is not None and (newest.rest_update_id > local_id or (newest.rest_update_id == local_id and not newest.top_matches)):
            fail(f"PASS with a contradicting newest graced proof {facts} {newest}")
        if v.state is DataState.QUIET:
            quiet += 1
            ok = (
                newest is not None
                and NOW - newest.verified_at_mono_ns <= P.verify_max_age_s * S
                and newest.verified_at_mono_ns >= since
                and silence > limit_ms * MS
            )
            if not ok:
                fail(f"QUIET without covering proof {facts} newest={newest}")
        else:
            fresh += 1
            if silence > limit_ms * MS:
                fail(f"FRESH beyond the silence limit {facts}")
    # session flag must not matter for state
    if facts.session_no_trading:
        import dataclasses

        other = evaluate_book_top(dataclasses.replace(facts, session_no_trading=False), connection=conn, heartbeat_ok=hb, policy=P, now_mono_ns=NOW)
        if other.state is not v.state:
            fail(f"session flag changed the state {v.state} vs {other.state}")
    # adding a covering proof (graced, fresh, matching, REST id == local) must never worsen to a non-PASS... (monotone for stale->quiet)
print(f"book top: {N} cases, {quiet} QUIET, {fresh} FRESH checked")

# ---------------------------------------------------------------- mark
cnt = 0
for _ in range(30_000):
    age = pick_ns(P.max_age_mark_ms * MS) if rng.random() < 0.7 else pick_ns(P.max_age_mark_rest_ms * MS)
    has = rng.random() < 0.9
    rest = rng.random() < 0.4
    conn = rng.choice([DataState.FRESH, DataState.FRESH, DataState.DISCONNECTED, DataState.UNKNOWN])
    v = evaluate_mark(MarkFacts(last_received_mono_ns=(NOW - age) if has else None, from_rest=rest), conn, P, NOW)
    if v.state in PASS_STATES:
        cnt += 1
        if not has:
            fail("mark PASS without row")
        if conn is not DataState.FRESH:
            fail(f"mark PASS on {conn} link rest={rest} (stream)")
        if age > P.max_age_mark_ms * MS:
            fail("mark PASS beyond age")
        if rest:
            fail("a REST mark is FRESH")
print(f"mark: {cnt} PASS checked")

# ---------------------------------------------------------------- connection
cnt = 0
for _ in range(30_000):
    phase = rng.choice(list(LinkPhase))
    last = None if rng.random() < 0.2 else NOW - pick_ns(P.conn_silence_ms * MS)
    ack = None if rng.random() < 0.2 else NOW - pick_ns(P.first_msg_deadline_ms * MS)
    v = evaluate_connection(ConnectionFacts(phase=phase, ever_live=rng.random() < 0.5, last_frame_mono_ns=last, acked_mono_ns=ack), P, NOW)
    if v.state in PASS_STATES:
        cnt += 1
        if phase is not LinkPhase.LIVE or last is None or NOW - last > P.conn_silence_ms * MS:
            fail(f"connection PASS {phase} {last}")
print(f"connection: {cnt} PASS checked")

# ---------------------------------------------------------------- book
cnt = 0
for _ in range(30_000):
    state = rng.choice(list(BookState))
    ver = None if rng.random() < 0.2 else NOW - pick_ns(P.verify_max_age_s * S)
    streak = rng.choice([0, 0, 1, 2, 3])
    resyncs = rng.choice([0, 3, 6, 7, 20])
    v = evaluate_book(BookFacts(state=state, last_verified_mono_ns=ver, top_mismatch_streak=streak, resyncs_in_window=resyncs), BOOK_POLICY, NOW)
    if v.state in PASS_STATES:
        cnt += 1
        ok = (
            state in (BookState.SEEDED, BookState.SYNCED)
            and ver is not None
            and NOW - ver <= BOOK_POLICY.verify_max_age_s * S
            and streak < 2
            and resyncs <= BOOK_POLICY.max_resyncs_per_hour
        )
        if not ok:
            fail(f"book PASS {state} {ver} {streak} {resyncs}")
print(f"book: {cnt} PASS checked; BookState members = {[s.value for s in BookState]}")

# ---------------------------------------------------------------- candles
cnt = 0
tfs = [Timeframe.M15, Timeframe.H1, Timeframe.H4]
for _ in range(20_000):
    facts = []
    for tf in tfs:
        if rng.random() < 0.15:
            continue
        step = tf.milliseconds
        latest_slot = 1_791_619_200_000 // step
        latest = None if rng.random() < 0.1 else (latest_slot - rng.randint(0, 3)) * step
        facts.append(
            series_facts(
                timeframe=tf,
                latest_closed_open_ms=latest,
                lookup=rng.choice(list(BarLookup)),
                hole_since_mono_ns=None if rng.random() < 0.8 else NOW - pick_ns(P.backfill_deadline_s * S),
                rest_mismatch=rng.random() < 0.1,
            )
        )
    now_ms = None if rng.random() < 0.1 else 1_791_619_200_000 + rng.randint(0, 5 * 3600 * 1000)
    v = evaluate_candles(facts, now_ms, P, NOW)
    if v.state in PASS_STATES:
        cnt += 1
        have = {f.timeframe for f in facts}
        if not set(tfs) <= have or now_ms is None or any(f.latest_closed_open_ms is None for f in facts):
            fail("candles PASS with missing facts")
print(f"candles: {cnt} PASS checked")

# ---------------------------------------------------------------- latency / loop / nan / negative
cnt = 0
for _ in range(40_000):
    n = rng.choice([0, 1, 4, 5, 6, 200])
    p95 = rng.choice([None, 0.0, 100.0, 1499.9, 1500.0, 1500.1, 2999.0, 3000.0, 3001.0, rng.random() * 4000])
    exc = rng.choice([None, 0.0, 799.9, 800.0, 800.1, 2500.0, 2500.1, 5000.0])
    unc = rng.choice([None, 0.0, 147.0, 500.0])
    st = LagStats(n=n, p50=p95, p95=p95, p99=p95, trailing_min=0.0, excess_p50=exc)
    v = evaluate_latency(st, unc, P)
    if v.state in PASS_STATES:
        cnt += 1
        if n < 5 or p95 is None or exc is None or unc is None:
            fail(f"latency PASS with missing {n} {p95} {exc} {unc}")
        elif p95 + unc > P.lag_warn_ms or exc > P.lag_excess_warn_ms:
            fail("latency PASS above warn")
print(f"latency: {cnt} PASS checked")

nan = float("nan")
inf = float("inf")
def probe(fn):
    try:
        v = fn()
        return f"{v.state.value} {[r.name for r in v.reasons]}", v.state in PASS_STATES
    except Exception as exc:  # noqa: BLE001
        return f"RAISES {type(exc).__name__}: {exc}", False


probes = {
    "latency p95=NaN": lambda: evaluate_latency(lag_stats(p95=nan), 100.0, P),
    "latency excess=NaN": lambda: evaluate_latency(lag_stats(excess_p50=nan), 100.0, P),
    "latency unc=NaN": lambda: evaluate_latency(lag_stats(), nan, P),
    "latency unc=-5000": lambda: evaluate_latency(lag_stats(p95=100.0), -5000.0, P),
    "latency p95=-5000 (offset grossly wrong)": lambda: evaluate_latency(lag_stats(p95=-5000.0, p50=-5000.0, p99=-5000.0), 147.0, P),
    "latency p95=+inf": lambda: evaluate_latency(lag_stats(p95=inf), 100.0, P),
    "loop p99=NaN": lambda: evaluate_loop_lag(WindowStats(n=100, p50=1.0, p95=1.0, p99=nan), P),
    "loop p99=-1": lambda: evaluate_loop_lag(WindowStats(n=100, p50=1.0, p95=1.0, p99=-1.0), P),
}
for name, fn in probes.items():
    text, passed = probe(fn)
    print(f"  probe {name}: {text}")
    if passed and "NaN" in name:
        fail(f"NaN input gives PASS: {name}")

# ---------------------------------------------------------------- aggregation invariants
rec = make_record()
kinds_all = list(SYMBOL_KINDS)
cnt_open = 0
for _ in range(60_000):
    chosen = {}
    for kind in kinds_all:
        if rng.random() < 0.03:
            continue
        chosen[kind] = verdict(kind, rng.choice([DataState.FRESH] * 14 + [DataState.QUIET, DataState.LAGGING] + list(DataState)))
    req = SymbolRequirements(book=rng.random() < 0.5, candles=rng.random() < 0.7)
    admission = rng.choice([Admission.SCORED] * 40 + [Admission.EXCLUDED, Admission.LISTING_UNKNOWN])
    g_inputs = {}
    for kind in GLOBAL_KINDS:
        if rng.random() < 0.02:
            continue
        g_inputs[kind] = verdict(kind, rng.choice([DataState.FRESH] * 20 + [DataState.LAGGING] + list(DataState)))
    gv = aggregate_global(list(g_inputs.values()), [], None, NOW) if rng.random() < 0.9 else None
    sv = aggregate_symbol(rec, admission, list(chosen.values()), req, gv, NOW)
    if sv.gate_open:
        cnt_open += 1
        required = [InputKind.CONNECTION, InputKind.MARK, InputKind.BOOK_TOP, InputKind.PRICE]
        if req.book:
            required.append(InputKind.BOOK)
        if req.candles:
            required.append(InputKind.CANDLES)
        if admission is not Admission.SCORED:
            fail("gate open for a non-scored symbol")
        if gv is None:
            fail("gate open without a global verdict")
        else:
            if gv.state not in (GlobalState.OK, GlobalState.DEGRADED):
                fail("gate open while global is " + gv.state.value)
            if set(g_inputs) != set(GLOBAL_KINDS):
                fail("gate open with a missing global input")
            if any(g_inputs[k].state.rank > DataState.LAGGING.rank for k in g_inputs):
                fail("gate open with a failing global input")
        for k in required:
            c = chosen.get(k)
            if c is None or c.state.rank > DataState.LAGGING.rank:
                fail(f"gate open with critical {k} = {None if c is None else c.state}")
    else:
        # a closed gate for a scored symbol must say why: a code, unless excluded
        if admission is Admission.SCORED and gv is not None and sv.state.rank <= DataState.LAGGING.rank and gv.allows_entries:
            fail("closed gate without a reason (scored, state ok, global ok)")
        if not sv.excluded and not sv.ntc_codes and gv is not None and not sv.gate_open:
            fail(f"closed gate without an NTC code: {sv.state} global={gv.state}")
print(f"aggregation: {cnt_open} open gates checked")

# status mapping: UNKNOWN never PASS
for s in DataState:
    if s is DataState.UNKNOWN and status_of(s).value == "PASS":
        fail("UNKNOWN is PASS")

print("FAILURES:", len(FAILS))
for item in FAILS:
    print("  ", item[:400])
