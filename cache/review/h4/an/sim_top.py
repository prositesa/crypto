"""Replay captured per-symbol bookTicker through evaluate_book_top + VerdictHysteresis (publisher cadence 1 s).

Steady-state assumption: ActivityRate warm-started at the capture's mean rate (the hub reaches this after
about one activity window of 300 s). Proofs: a REST read every 60 s (first at +10 s) whose row equals the
newest stream id at that moment (a healthy REST path), graced 2 s. Output: share of the passes in which the
shown BOOK_TOP state is STALE or worse (entry gate closed).
"""

import collections
import math
import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h4/an")
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h4/clean/src")
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h4/clean")
from load import D, files, load

import os
from tests.unit.domain.quality_support import make_policy

_ov = {}
if os.environ.get('FLOOR_MS'):
    _ov['max_age_book_top_ms'] = int(os.environ['FLOOR_MS'])
if os.environ.get('FLOOR_THR'):
    _ov['max_age_book_top_throttled_ms'] = int(os.environ['FLOOR_THR'])
if os.environ.get('K'):
    _ov['silence_k'] = int(os.environ['K'])
P = make_policy(**_ov)
from trader_domain.market_quality import (
    ActivityRate,
    DataState,
    InputKind,
    RestProof,
    TopFacts,
    VerdictHysteresis,
    evaluate_book_top,
)

NS = 1_000_000_000
WITH_PROOFS = "noproof" not in sys.argv
STEP = NS  # one pass per second


def per_symbol(path):
    per = collections.defaultdict(list)
    for ts, stream, data in load(path):
        if isinstance(data, dict) and data.get("e") == "bookTicker" and stream != "!bookTicker":
            per[data["s"]].append((ts, data["u"]))
    return per


def replay(rows, proofs_on):
    seen = set()
    arr = []
    for ts, u in sorted(rows):
        if u in seen:
            continue
        seen.add(u)
        arr.append((ts, u))
    n = len(arr)
    span = (arr[-1][0] - arr[0][0]) / 1e9
    if n < 100 or span < 25:
        return None
    mean_rate = (n - 1) / span
    act = ActivityRate(P.activity_window_s)
    act._weight = mean_rate * P.activity_window_s  # noqa: SLF001 steady-state warm start
    act._last_ns = arr[0][0]  # noqa: SLF001
    hyst = VerdictHysteresis(P)
    seen_key = False
    t0 = arr[0][0]
    t_end = arr[-1][0]
    idx = 0
    last_ts, last_u = arr[0]
    proofs = []
    next_read = t0 + 10 * NS
    closed = total = 0
    raw_stale = 0
    episodes = 0
    in_ep = False
    t = t0 + NS
    while t <= t_end:
        while idx < n and arr[idx][0] <= t:
            last_ts, last_u = arr[idx]
            act.observe(last_ts)
            idx += 1
        if proofs_on:
            while next_read <= t:
                proofs.append(RestProof(verified_at_mono_ns=next_read, rest_update_id=last_u, top_matches=True))
                next_read += 60 * NS
        facts = TopFacts(
            last_change_mono_ns=last_ts, tracking_since_mono_ns=t0 - 3600 * NS, local_update_id=last_u,
            throttled=False, rate_per_s=act.rate_per_s(t), session_no_trading=False,
            proofs=tuple(proofs[-2:]),
        )
        raw = evaluate_book_top(facts, connection=DataState.FRESH, heartbeat_ok=True, policy=P, now_mono_ns=t)
        if raw.state.rank >= DataState.STALE.rank:
            raw_stale += 1
        if not seen_key:
            if raw.state.rank > DataState.QUIET.rank and not raw.enter_hold_ms:
                shown = raw
            else:
                seen_key = True
                shown = hyst.apply("s", raw, t)
        else:
            shown = hyst.apply("s", raw, t)
        bad = shown.state.rank >= DataState.STALE.rank
        total += 1
        closed += bad
        if bad and not in_ep:
            episodes += 1
        in_ep = bad
        t += STEP
    return n, span, mean_rate, total, raw_stale, closed, episodes


print(f"proofs={'on' if WITH_PROOFS else 'off'}")
print(f"{'file':38s} {'symbol':16s} {'n':>6s} {'span':>5s} {'rate':>7s} {'passes':>6s} {'rawSTALE':>8s} {'gateClosed':>10s} {'closed%':>7s} {'episodes':>8s}")
results = []
for p in files():
    name = p.replace(D + "/", "")
    if name.endswith("captures/c4.log"):
        continue  # protocol experiment (SUBSCRIBE/UNSUBSCRIBE tests): gaps are not market silence
    for sym, rows in per_symbol(p).items():
        r = replay(rows, WITH_PROOFS)
        if r is not None:
            results.append((name, sym, *r))
for name, sym, n, span, rate, total, raw_stale, closed, episodes in sorted(
    results, key=lambda r: -(r[7] / r[5])
):
    print(
        f"{name[-38:]:38s} {sym[:16]:16s} {n:6d} {span:5.0f} {rate:7.2f} {total:6d} {raw_stale:8d} "
        f"{closed:10d} {100 * closed / total:6.1f}% {episodes:8d}"
    )
ok = sum(1 for r in results if r[7] == 0)
print(f"\n{len(results)} symbol series, {ok} never closed the gate, {len(results) - ok} closed it at least once")
tot_p = sum(r[5] for r in results)
tot_c = sum(r[7] for r in results)
print(f"overall: {tot_c} of {tot_p} symbol-seconds with the gate closed ({100 * tot_c / tot_p:.1f}%)")
