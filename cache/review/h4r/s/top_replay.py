"""Replay a captured per-symbol bookTicker arrival pattern through the REAL model (publisher path).

ActivityRate (data.activity_window_s), evaluate_book_top and VerdictHysteresis from
trader_domain.market_quality, default registry policy; one publisher pass per second; a REST proof
every data.verify_interval_s (60 s) that matches the local id (the market is healthy: REST is never
ahead). The capture is looped to fill the run; the first 10 minutes warm the activity rate.
"""
import collections, sys
sys.path.insert(0, ".")
from load import D, load
from tests.unit.domain.quality_support import POLICY as P
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.market_quality import (
    ActivityRate, DataState, RestProof, TopFacts, VerdictHysteresis, evaluate_book_top, silence_limit_ms,
)

def arrivals(fn, sym):
    t = []; last = -1
    rows = []
    for ts, stream, data in load(D + "/" + fn):
        if isinstance(data, dict) and data.get("e") == "bookTicker" and data.get("s") == sym and stream and stream.endswith("@bookTicker") and stream != "!bookTicker":
            rows.append((ts, data["u"]))
    rows.sort()
    for ts, u in rows:
        if u > last:
            t.append(ts); last = u
    return t

def run(fn, sym, minutes=25, warm_min=10):
    base = arrivals(fn, sym)
    span = base[-1] - base[0] + (base[1] - base[0])
    t0 = 1_000_000 * NS_PER_S
    end = t0 + minutes * 60 * NS_PER_S
    times = []
    k = 0
    while True:
        off = t0 + k * span
        if off > end: break
        times.extend(off + (x - base[0]) for x in base)
        k += 1
    rate = ActivityRate(P.activity_window_s)
    hyst = VerdictHysteresis(P)
    proofs = collections.deque(maxlen=2)
    idx = 0; uid = 0; last_change = None
    shown = collections.Counter(); raw_c = collections.Counter(); transitions = 0; prev = None
    now = t0
    next_proof = t0 + 30 * NS_PER_S
    warm_end = t0 + warm_min * 60 * NS_PER_S
    while now <= end:
        while idx < len(times) and times[idx] <= now:
            uid += 1; last_change = times[idx]; rate.observe(times[idx]); idx += 1
        if now >= next_proof and last_change is not None:
            proofs.append(RestProof(verified_at_mono_ns=now, rest_update_id=uid, top_matches=True))
            next_proof += P.verify_interval_s * NS_PER_S
        if last_change is not None:
            facts = TopFacts(last_change_mono_ns=last_change, tracking_since_mono_ns=t0, local_update_id=uid,
                             throttled=False, rate_per_s=rate.rate_per_s(now), session_no_trading=False, proofs=tuple(proofs))
            raw = evaluate_book_top(facts, connection=DataState.FRESH, heartbeat_ok=True, policy=P, now_mono_ns=now)
            out = hyst.apply(sym, raw, now)
            if now >= warm_end:
                shown[out.state] += 1; raw_c[raw.state] += 1
                if prev is not None and out.state is not prev: transitions += 1
                prev = out.state
        now += NS_PER_S
    total = sum(shown.values())
    lim = silence_limit_ms(rate.rate_per_s(now), throttled=False, policy=P)
    print(f"{fn[-30:]:30} {sym:14} loop {span/1e9:5.1f}s rate {rate.rate_per_s(now):6.2f}/s T_s {lim} ms | "
          f"passes {total}: raw STALE {raw_c[DataState.STALE]/total:5.1%}, shown STALE {shown[DataState.STALE]/total:5.1%}, "
          f"gate-closed share {sum(v for s,v in shown.items() if s.rank > DataState.LAGGING.rank)/total:5.1%}, transitions {transitions}")

for fn, sym in [
    ("live-shapes/captures/c3.log", "BTCUSD_PERP"),
    ("ws-streams/w1_public_ctl.jsonl.gz", "BTCUSD_PERP"),
    ("dq-rules/ws_c4.jsonl", "BTCUSD_PERP"),
    ("ws-streams/w1_public_ctl.jsonl.gz", "BTCUSDT_261225"),
    ("live-shapes/captures/c2.log", "BTCUSDT_261225"),
    ("ws-streams/w1_public_ctl.jsonl.gz", "TSLAUSDT"),
    ("dq-rules/ws_c7.jsonl", "TSLAUSDT"),
    ("live-shapes/captures/c2.log", "XAUUSDT"),
    ("ws-streams/w1_public_ctl.jsonl.gz", "XAUUSDT"),
    ("live-shapes/captures/c2.log", "NVDAUSDT"),
    ("dq-rules/ws_c3.jsonl", "NETUSDT"),
    ("ws-streams/w1_public_ctl.jsonl.gz", "ETHUSDT_261225"),
    ("ws-streams/w1_public_ctl.jsonl.gz", "BTCUSDT"),
]:
    run(fn, sym)
