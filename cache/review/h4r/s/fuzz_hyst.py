"""Fuzz the publisher's _show (bypass until first PASS) + VerdictHysteresis for PASS-from-UNKNOWN/FAIL."""
import random, types
from tests.unit.domain.quality_support import POLICY as P
from trader.marketdata.publisher import VerdictPublisher
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.market_quality import DataState, InputKind, Reason, VerdictHysteresis, _make, VerdictStatus

STATES = list(DataState)
rng = random.Random(20261015)
violations = []
N = 4000
steps_total = 0
for case in range(N):
    pub = types.SimpleNamespace(_seen=set(), _hysteresis=VerdictHysteresis(P))
    now = 10_000 * NS_PER_S
    history = []  # (t, raw)
    seen_at = None
    for step in range(rng.randint(5, 120)):
        dt = rng.choice([1, 1, 1, 2, 5, 15, 29, 30, 31, 59, 60, 61]) * NS_PER_S + rng.choice([0, 0, 1, -1]) * 1
        if rng.random() < 0.03:
            dt = -rng.randint(1, 5) * NS_PER_S  # a backward reading
        now += dt
        state = rng.choice(STATES)
        hold = 0
        if state.rank > DataState.LAGGING.rank and state is not DataState.UNKNOWN and rng.random() < 0.4:
            hold = rng.choice([P.enter_hold_dev_ms, P.enter_hold_lag_ms])
        reasons = () if state in (DataState.FRESH, DataState.QUIET) else (Reason.HEARTBEAT_MISSING,)
        raw = _make(InputKind.MARK, state, reasons, hold_ms=hold)
        was_seen = ("X", InputKind.MARK) in pub._seen
        shown = VerdictPublisher._show(pub, "X", raw, now)
        history.append((now, raw))
        if seen_at is None and ("X", InputKind.MARK) in pub._seen:
            seen_at = now
        steps_total += 1
        if raw.state is DataState.UNKNOWN and shown.state is not DataState.UNKNOWN:
            violations.append(("raw UNKNOWN not shown UNKNOWN", case, step))
        if shown.status is VerdictStatus.PASS and was_seen:
            eff_now = max(t for t, _ in history)
            recent = [r for t, r in history if t > eff_now - P.clear_hold_s * NS_PER_S and t > seen_at]
            bad = [r.state.value for r in recent if r.status is not VerdictStatus.PASS]
            if bad:
                violations.append(("PASS shown with non-PASS raw in last clear_hold", case, step, bad[:3], [(round((t-history[0][0])/1e9,1), r.state.value) for t, r in history[-6:]]))
print(f"cases {N}, steps {steps_total}, violations {len(violations)}")
for v in violations[:10]:
    print(v)
