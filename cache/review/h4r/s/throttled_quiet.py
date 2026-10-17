"""A !bookTicker-fed symbol at the throttle's top rate (one row per 5 s) that then falls silent.

Real model: ActivityRate, evaluate_book_top (throttled), proofs every data.verify_interval_s at a
phase phi, evaluated once per second. Counts the phases for which the silent symbol shows STALE
before a proof covers it; also with one failed reconcile pass (retry 10 s later).
"""
from tests.unit.domain.quality_support import POLICY as P
from trader_domain.clock import NS_PER_S as S
from trader_domain.market_quality import ActivityRate, DataState, RestProof, TopFacts, evaluate_book_top

def run(phase_s, fail_first=False, spacing_s=5):
    t0 = 1_000_000 * S
    rate = ActivityRate(P.activity_window_s)
    uid = 0; last = None
    silence_at = t0 + 600 * S
    t = t0
    while t < silence_at:
        uid += 1; last = t; rate.observe(t); t += spacing_s * S
    proofs = []
    nxt = t0 + phase_s * S
    stale = 0
    now = silence_at
    failed = False
    while now < silence_at + 200 * S:
        while nxt <= now:
            if fail_first and nxt > last and not failed:
                failed = True; nxt += 10 * S; continue
            proofs.append(RestProof(verified_at_mono_ns=nxt, rest_update_id=uid, top_matches=True)); proofs = proofs[-2:]
            nxt += P.verify_interval_s * S
        f = TopFacts(last_change_mono_ns=last, tracking_since_mono_ns=t0, local_update_id=uid, throttled=True,
                     rate_per_s=rate.rate_per_s(now), session_no_trading=False, proofs=tuple(proofs))
        if evaluate_book_top(f, connection=DataState.FRESH, heartbeat_ok=True, policy=P, now_mono_ns=now).state is DataState.STALE:
            stale += 1
        now += S
    return stale

for spacing in (5, 4):
    for fail in (False, True):
        res = [run(phi, fail, spacing) for phi in range(60)]
        print(f"rows every {spacing} s, failed first pass={fail}: phases with STALE {sum(1 for r in res if r)}/60, max STALE seconds {max(res)}")
