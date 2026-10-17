"""Replay the recorded universe streams of .cache/design through the evaluators; count verdict changes.

Run from the pristine copy with the venv python (not -I: it needs PYTHONPATH):
  cd clean && PYTHONPATH=src python -X utf8 ../s/replay.py [full|mc]
"""

import gzip
import json
import math
import random
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, ".")

from tests.unit.domain.quality_support import BOOK_POLICY, POLICY, verdict
from trader.adapters.binance.parse_market_rest import parse_book_tickers_all, parse_listing, parse_mark_prices
from trader.adapters.binance.parsing import decode_json
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import BookTop, DataSource, MarkPriceTick
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.market_quality import (
    ActivityRate,
    Admission,
    ConnectionFacts,
    ConnectionVerdict,
    DataState,
    InputKind,
    LagStats,
    LatencyTracker,
    LinkPhase,
    MarkFacts,
    RestProof,
    RestRttWindow,
    SymbolRequirements,
    TopFacts,
    VerdictHysteresis,
    WindowStats,
    aggregate_global,
    aggregate_symbol,
    corrected_lag_ms,
    evaluate_book_top,
    evaluate_breadth,
    evaluate_connection,
    evaluate_latency,
    evaluate_loop_lag,
    evaluate_mark,
    evaluate_price,
    evaluate_reconnects,
    evaluate_rest_rtt,
    evaluate_resume,
    uncertainty_ms_of,
)

P = POLICY
NO_CROSS_SOURCE = True  # the universe top (w3) and the mark arrays (w4) are two minutes apart: no deviation test
DESIGN = Path(r"C:/Users/NSDAA/CRYPTO/.cache/design")
S = NS_PER_S
FETCHED = 1_791_619_800_000_000_000
OFFSET_NS = -120 * NS_PER_MS  # exchange minus PC clock, LIVE -90..-149 ms
UNC_MS = 147.0


def frames(name):
    with gzip.open(DESIGN / "ws-streams" / f"{name}.jsonl.gz", "rt", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row.get("k") != "t":
                continue
            yield row["r"], row["m"]


def load_listing():
    out = {}
    for label, venue in (("fapi", ContractVenue.USD_M), ("dapi", ContractVenue.COIN_M)):
        body = decode_json((DESIGN / "dq-rules" / f"{label}_exchangeInfo.json").read_bytes())
        for rec in parse_listing(venue, body, FETCHED).value.records:
            out[rec.symbol] = rec
    return out


def load_events():
    tops, marks = [], []
    first_top = first_mark = None
    for r, m in frames("w3_allbook"):
        msg = json.loads(m, parse_float=Decimal)
        if msg.get("stream") != "!bookTicker":
            continue
        d = msg["data"]
        first_top = r if first_top is None else first_top
        tops.append((r, d["s"], Decimal(d["b"]), Decimal(d["B"]), Decimal(d["a"]), Decimal(d["A"]), int(d["u"]), int(d["E"]), d.get("st")))
    for r, m in frames("w4_allmarket"):
        msg = json.loads(m, parse_float=Decimal)
        if msg.get("stream") != "!markPrice@arr":
            continue
        first_mark = r if first_mark is None else first_mark
        for d in msg["data"]:
            marks.append((r, d["s"], Decimal(d["p"]), Decimal(d["i"]), int(d["E"]), int(d["T"]), d.get("st")))
    return tops, marks, first_top, first_mark


class Shower:
    """The publisher's _show: an input that was never PASS is shown raw, then through the hysteresis."""

    def __init__(self):
        self.h = VerdictHysteresis(P)
        self.seen = set()

    def show(self, subject, raw, now):
        key = (subject, raw.kind)
        if key not in self.seen:
            if raw.state.rank > DataState.QUIET.rank and not raw.enter_hold_ms:
                return raw
            self.seen.add(key)
        return self.h.apply(subject, raw, now)


def full_replay(mode: str = "steady"):
    listing = load_listing()
    tops, marks, t0_top, t0_mark = load_events()
    trading = {s for s, r in listing.items() if r.is_trading}
    # REST seeds (the hub seeds from REST at start)
    seed_top, seed_mark = {}, {}
    for label, venue in (("fapi", ContractVenue.USD_M), ("dapi", ContractVenue.COIN_M)):
        for t in parse_book_tickers_all(venue, decode_json((DESIGN / "dq-rules" / f"{label}_bookTicker.json").read_bytes()), FETCHED).value.tops:
            seed_top[t.symbol] = t
        for t in parse_mark_prices(venue, decode_json((DESIGN / "dq-rules" / f"{label}_premiumIndex.json").read_bytes()), FETCHED).value.ticks:
            seed_mark[t.symbol] = t
    DURATION = 89
    # events by tick second
    top_by_sec = defaultdict(list)
    mark_by_sec = defaultdict(list)
    for ev in tops:
        top_by_sec[(ev[0] - t0_top) // S].append(ev)
    for ev in marks:
        mark_by_sec[(ev[0] - t0_mark) // S].append(ev)
    counts = Counter(ev[1] for ev in tops)
    # per-symbol state
    class Sym:
        __slots__ = ("top", "top_t", "mark", "mark_t", "rate", "local_id", "proofs")

    sym = {}
    for s in trading:
        o = Sym()
        o.top = seed_top.get(s)
        o.top_t = -1 * S if o.top else None  # REST seed one second before start
        o.mark = seed_mark.get(s)
        o.mark_t = -1 * S if o.mark else None
        o.rate = ActivityRate(P.activity_window_s)
        if mode == "steady":
            rate = counts.get(s, 0) / 90.0
            n_prev = int(rate * 600)
            for i in range(n_prev):
                o.rate.observe(-600 * S + int(i * (600 * S) / max(1, n_prev)) - 2 * S)
        o.local_id = o.top.update_id if o.top else None
        o.proofs = []
        sym[s] = o
    sh = Shower()
    tracker = LatencyTracker(P.lag_window_s * S, P.lag_baseline_s * S)
    rtt = RestRttWindow()
    changes = defaultdict(Counter)
    last_state = {}
    last_gate = {}
    last_top_shown = {}
    last_top_raw = {}
    state_hist_ticks = []
    lat_log = []
    top_frames = sorted(ev[0] for ev in tops)
    mark_frames = sorted(ev[0] for ev in marks)
    last_top_frame = -1 * S
    last_mark_frame = -1 * S
    base = 1000 * S  # a monotonic offset so times stay positive
    for sec in range(0, DURATION + 1):
        now_rel = sec * S
        for ev in top_by_sec.get(sec - 1, []) if False else []:
            pass
        # events with arrival in (sec-1, sec]
        for ev in top_by_sec.get(sec - 1, []) if sec > 0 else []:
            r, s, b, B, a, A, u, E, st = ev
            last_top_frame = r - t0_top
            tracker.add(base + (r - t0_top), corrected_lag_ms(r, OFFSET_NS, E))
            o = sym.get(s)
            if o is None:
                continue  # ghost / non-trading
            if B == 0 and A == 0 and b == 0 and a == 0:
                continue
            o.top = BookTop(symbol=s, bid=b, bid_qty=B, ask=a, ask_qty=A, update_id=u, event_ms=E, tx_ms=E, source=DataSource.STREAM, venue_tag=st)
            o.top_t = r - t0_top
            o.local_id = u
            o.rate.observe(base + o.top_t)
        for ev in mark_by_sec.get(sec - 1, []) if sec > 0 else []:
            r, s, p, i, E, T, st = ev
            last_mark_frame = r - t0_mark
            o = sym.get(s)
            if o is None:
                continue
            o.mark = MarkPriceTick(symbol=s, mark=p, index=i, next_funding_ms=T, event_ms=E, source=DataSource.STREAM, venue_tag=st)
            o.mark_t = r - t0_mark
        now = base + now_rel
        # REST proofs at 5 s and 65 s: REST row == local state (the capture is the truth)
        if sec in (5, 65):
            for s, o in sym.items():
                if o.local_id is not None:
                    o.proofs.append(RestProof(verified_at_mono_ns=now, rest_update_id=o.local_id, top_matches=True))
        for host in ("fapi", "dapi"):
            if sec % 20 == 0:
                rtt.add(host, now, 300.0 if host == "fapi" else 190.0)
        top_conn = evaluate_connection(
            ConnectionFacts(phase=LinkPhase.LIVE, ever_live=True, last_frame_mono_ns=base + last_top_frame, acked_mono_ns=base - 60 * S), P, now
        )
        mark_conn = evaluate_connection(
            ConnectionFacts(phase=LinkPhase.LIVE, ever_live=True, last_frame_mono_ns=base + last_mark_frame, acked_mono_ns=base - 60 * S), P, now
        )
        top_conn = sh.show("link:top", top_conn, now)
        mark_conn = sh.show("link:mark", mark_conn, now)
        prov = {}
        work = []
        for s, o in sym.items():
            mk = evaluate_mark(MarkFacts(last_received_mono_ns=None if o.mark_t is None else base + o.mark_t, from_rest=bool(o.mark and o.mark.source is DataSource.REST)), mark_conn.state, P, now)
            tf = TopFacts(
                last_change_mono_ns=None if o.top_t is None else base + o.top_t,
                tracking_since_mono_ns=base - 3600 * S,
                local_update_id=o.local_id,
                throttled=True,
                rate_per_s=o.rate.rate_per_s(now),
                session_no_trading=False,
                proofs=tuple(o.proofs),
            )
            tp = evaluate_book_top(tf, connection=top_conn.state, heartbeat_ok=mk.state.rank <= DataState.LAGGING.rank, policy=P, now_mono_ns=now)
            pr = evaluate_price(listing[s], o.top, None if NO_CROSS_SOURCE else o.mark, P)
            inputs = [
                verdict(InputKind.CONNECTION, DataState.FRESH) if top_conn.state is DataState.FRESH and mark_conn.state is DataState.FRESH else top_conn,
                sh.show(s, mk, now),
                sh.show(s, tp, now),
                sh.show(s, pr, now),
            ]
            last_top_raw[s] = tp.state
            work.append((s, inputs))
            prov[s] = aggregate_symbol(listing[s], Admission.SCORED, inputs, SymbolRequirements(book=False, candles=False), None, now)
        stats = tracker.stats(now)
        gl = [
            evaluate_latency(stats, UNC_MS, P),
            evaluate_rest_rtt(rtt, P, now),
            evaluate_loop_lag(WindowStats(n=100, p50=1.0, p95=5.0, p99=20.0), P),
            evaluate_reconnects([], P, now),
            evaluate_resume(resync_pending=False, estimator=None, step_detected=False),
            evaluate_breadth(prov.values(), P),
        ]
        gl_shown = [sh.show("global", g, now) for g in gl]
        gv = aggregate_global(gl_shown, [], None, now)
        lat_log.append((sec, stats.n, None if stats.p95 is None else round(stats.p95, 1), None if stats.excess_p50 is None else round(stats.excess_p50, 1), gl[0].state.value, gv.state.value))
        hist = Counter()
        for s, inputs in work:
            final = aggregate_symbol(listing[s], Admission.SCORED, inputs, SymbolRequirements(book=False, candles=False), gv, now)
            hist[final.state.value] += 1
            if s in last_state:
                if final.state is not last_state[s]:
                    changes[s]["state"] += 1
                if final.gate_open != last_gate[s]:
                    changes[s]["gate"] += 1
            last_state[s] = final.state
            last_gate[s] = final.gate_open
            top_shown = inputs[2].state
            if s in last_top_shown and top_shown is not last_top_shown[s]:
                changes[s]["top_shown"] += 1
            last_top_shown[s] = top_shown
        state_hist_ticks.append(dict(hist))
    print(f"[{mode}] symbols {len(sym)}, ticks {DURATION + 1}")
    print("  state histogram first/last tick:", state_hist_ticks[0], state_hist_ticks[-1])
    worst = Counter()
    for s, c in changes.items():
        for k, v in c.items():
            worst[(k, v)] += 1
    print("  symbols with state changes:", sum(1 for c in changes.values() if c["state"]), "gate flips:", sum(1 for c in changes.values() if c["gate"]), "top_shown changes:", sum(1 for c in changes.values() if c["top_shown"]))
    print("  distribution (kind, n changes) -> symbols:", dict(worst))
    print("  latency/global (sec, n, p95, excess, latency verdict, global):", lat_log[0], lat_log[30], lat_log[-1])
    print("  global states seen:", Counter(x[5] for x in lat_log))
    return changes


def mc_replay(hours: float = 1.0, seed: int = 11):
    """Long-run model: per-symbol event gaps resampled from the capture; top path only, REST proofs every 60 s."""
    rng = random.Random(seed)
    listing = load_listing()
    tops, _, t0_top, _ = load_events()
    trading = {s for s, r in listing.items() if r.is_trading}
    times = defaultdict(list)
    for ev in tops:
        times[ev[1]].append((ev[0] - t0_top) / S)
    n_ticks = int(hours * 3600)
    base = 1000 * S
    total_raw = Counter()
    flap_hist = Counter()
    false_stale_events = 0
    sym_changes = {}
    quiet_ticks = 0
    for s in sorted(trading):
        ts = times.get(s, [])
        # empirical gaps; symbols with < 2 events: assume the rate is below the capture's resolution: one event / 20 min
        if len(ts) >= 2:
            gaps = [b - a for a, b in zip(ts, ts[1:])]
        else:
            gaps = None
        # build events for the whole run
        ev_times = []
        t = rng.random() * 30
        while t < n_ticks:
            ev_times.append(t)
            if gaps:
                t += rng.choice(gaps) * (0.5 + rng.random())
            else:
                t += rng.expovariate(1 / 1200.0)
        rate = ActivityRate(P.activity_window_s)
        rate_est = len(ts) / 90.0
        for i in range(int(rate_est * 600)):
            rate.observe(base - 600 * S + int(i * (600 * S) / max(1, int(rate_est * 600))) - 2 * S)
        h = VerdictHysteresis(P)
        seen = False
        idx = 0
        last_change = base - 5 * S
        local_id = 1
        proofs = []
        raw_prev = shown_prev = None
        raw_changes = shown_changes = 0
        for tick in range(n_ticks):
            now = base + tick * S
            while idx < len(ev_times) and ev_times[idx] <= tick:
                last_change = base + int(ev_times[idx] * S)
                local_id += 1
                rate.observe(last_change)
                idx += 1
            if tick % 60 == 5:
                proofs.append(RestProof(verified_at_mono_ns=now, rest_update_id=local_id, top_matches=True))
                proofs = proofs[-4:]
            tf = TopFacts(last_change_mono_ns=last_change, tracking_since_mono_ns=base - 3600 * S, local_update_id=local_id, throttled=True, rate_per_s=rate.rate_per_s(now), session_no_trading=False, proofs=tuple(proofs))
            raw = evaluate_book_top(tf, connection=DataState.FRESH, heartbeat_ok=True, policy=P, now_mono_ns=now)
            if not seen:
                seen = raw.state.rank <= DataState.QUIET.rank
            shown = h.apply(s, raw, now) if seen else raw
            if raw_prev is not None and raw.state is not raw_prev:
                raw_changes += 1
            if shown_prev is not None and shown.state is not shown_prev:
                shown_changes += 1
            raw_prev, shown_prev = raw.state, shown.state
            total_raw[raw.state.value] += 1
        sym_changes[s] = (raw_changes, shown_changes)
    print(f"[mc {hours} h] symbols {len(trading)}; total symbol-seconds {sum(total_raw.values())}")
    print("  raw state seconds:", dict(total_raw))
    rc = Counter(v[0] for v in sym_changes.values())
    sc = Counter(v[1] for v in sym_changes.values())
    print("  raw state changes per symbol (n -> symbols):", dict(sorted(rc.items())))
    print("  shown state changes per symbol (n -> symbols):", dict(sorted(sc.items())))
    worst = sorted(sym_changes.items(), key=lambda kv: -kv[1][1])[:5]
    print("  worst shown:", [(w[0].encode('unicode_escape').decode(), w[1]) for w in worst])


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "full"
    if which == "full":
        full_replay("steady")
        full_replay("cold")
    else:
        mc_replay(float(sys.argv[2]) if len(sys.argv) > 2 else 1.0)
