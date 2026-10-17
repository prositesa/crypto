import random, sys
sys.path.insert(0, ".")
from tests.unit.domain.quality_support import NOW, POLICY, S, verdict
from trader_domain.market_quality import DataState, InputKind, VerdictHysteresis
P = POLICY
rng = random.Random(7)
STATES = list(DataState)
h = VerdictHysteresis(P)
t = NOW
state = rng.choice(STATES); held_ok = rng.random() < 0.5; remaining = 0
log = []
for step in range(900):
    if remaining <= 0:
        state = rng.choice([DataState.FRESH] * 4 + STATES)
        remaining = rng.choice([1, 1, 2, 3, 5, 10, 29, 30, 31, 45, 70])
        held_ok = rng.random() < 0.4
    remaining -= 1
    hold = P.enter_hold_dev_ms if (held_ok and state in (DataState.STALE, DataState.INVALID)) else 0
    raw = verdict(InputKind.PRICE, state, hold_ms=hold)
    t += S
    shown = h.apply("s", raw, t)
    log.append((step, raw.state.value, hold, shown.state.value))
for row in log[300:395]:
    print(row)
