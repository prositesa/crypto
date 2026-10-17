"""verify_interval_s just below verify_max_age_s is accepted by the policy but leaves QUIET gaps."""

import sys

sys.path.insert(0, ".")

from tests.unit.domain.quality_support import NOW, S, make_policy, top_facts
from trader_domain.market_quality import DataState, RestProof, VerdictHysteresis, evaluate_book_top

for interval in (60, 170, 172, 173, 179):
    policy = make_policy(verify_interval_s=interval)
    h = VerdictHysteresis(policy)
    base = NOW
    last_change = base - 10_000 * S  # a symbol that has been silent for hours
    proofs = []
    raw_states, shown_states = [], []
    for t in range(0, 1800):
        now = base + t * S
        if t % interval == 5:
            proofs.append(RestProof(verified_at_mono_ns=now, rest_update_id=1000, top_matches=True))
            proofs = proofs[-3:]
        facts = top_facts(last_change_mono_ns=last_change, rate_per_s=0.0, throttled=True, proofs=tuple(proofs), tracking_since_mono_ns=base - 20_000 * S)
        raw = evaluate_book_top(facts, connection=DataState.FRESH, heartbeat_ok=True, policy=policy, now_mono_ns=now)
        raw_states.append(raw.state)
        if t > 30:
            shown_states.append(h.apply("x", raw, now).state)
    stale_raw = sum(1 for s in raw_states[30:] if s is DataState.STALE)
    stale_shown = sum(1 for s in shown_states if s is DataState.STALE)
    print(f"verify_interval_s={interval:3d} (verify_max_age_s=180, grace throttled 8 s): raw STALE seconds {stale_raw}, shown STALE seconds {stale_shown} of {len(shown_states)}")
