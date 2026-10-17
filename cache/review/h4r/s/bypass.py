"""Publisher._show exempts an input from MD-54 until its first PASS (repro with the publisher's code)."""
import types
from tests.unit.domain.quality_support import POLICY as P
from trader.marketdata.publisher import VerdictPublisher
from trader_domain.clock import NS_PER_S as S
from trader_domain.market_quality import DataState, InputKind, Reason, VerdictHysteresis, _make, entry_gate_open, GlobalState

def fresh_pub():
    return types.SimpleNamespace(_seen=set(), _hysteresis=VerdictHysteresis(P))

T = 10_000 * S
crossed = _make(InputKind.PRICE, DataState.CROSSED, (Reason.CROSSED_TOP,))
fresh = _make(InputKind.PRICE, DataState.FRESH)

# A: the first sight of a symbol's price is CROSSED, one second later it is fine
pub = fresh_pub()
a = [VerdictPublisher._show(pub, "SYM", crossed, T).state, VerdictPublisher._show(pub, "SYM", fresh, T + S).state]
# B: the same after the input had been PASS once
pub = fresh_pub()
VerdictPublisher._show(pub, "SYM", fresh, T - 10 * S)
b = [VerdictPublisher._show(pub, "SYM", crossed, T).state, VerdictPublisher._show(pub, "SYM", fresh, T + S).state,
     VerdictPublisher._show(pub, "SYM", fresh, T + 59 * S).state, VerdictPublisher._show(pub, "SYM", fresh, T + 61 * S).state]
print("A never PASS before: CROSSED at t, FRESH at t+1 s ->", [s.value for s in a])
print("B PASS before:       CROSSED at t, FRESH at t+1, t+59, t+61 s ->", [s.value for s in b])

# C: a global input that alternates FAIL / WARN from the start (REST round trip around data.rest_rtt_fail_ms)
fail = _make(InputKind.REST_RTT, DataState.STALE, (Reason.REST_RTT_FAIL,))
warn = _make(InputKind.REST_RTT, DataState.LAGGING, (Reason.REST_RTT_WARN,))
pub = fresh_pub()
shown = [VerdictPublisher._show(pub, "global", fail if i % 2 == 0 else warn, T + i * S).state for i in range(10)]
print("C never PASS: REST_RTT raw FAIL/WARN alternating each pass ->", [s.value for s in shown])
pub = fresh_pub()
VerdictPublisher._show(pub, "global", _make(InputKind.REST_RTT, DataState.FRESH), T - S)
shown2 = [VerdictPublisher._show(pub, "global", fail if i % 2 == 0 else warn, T + i * S).state for i in range(10)]
print("C' after one PASS: same raw ->", [s.value for s in shown2])
