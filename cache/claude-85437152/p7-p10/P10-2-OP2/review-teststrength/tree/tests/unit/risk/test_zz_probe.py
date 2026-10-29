"""Probe: print the exact answers the review kill tests assert on (pristine code)."""

from decimal import Decimal

from tests.unit.risk.test_op2_review_kills import (
    PLAN,
    _arming,
    _tight_fast_headroom,
)
from tests.unit.risk.op2_support import authorised, fast_limits
from tests.unit.risk.test_engine_aggregate import judged, scope, world
from trader_domain.risk_evaluate import decide

D = Decimal


def test_probe() -> None:
    fast = decide(*_tight_fast_headroom(authorised()))
    print("R13 fast", fast.verdict.decision, fast.verdict.reason_codes, fast.verdict.approved_quantity, fast.verdict.binding_constraint)
    normal = decide(*_tight_fast_headroom(authorised(PLAN)))
    print("R13 normal", normal.verdict.decision, normal.verdict.approved_quantity)
    case = _arming(world())
    ans = judged(case, scope(case))
    print("R15", ans.verdict.decision, ans.verdict.reason_codes, ans.verdict.gates)
    unrecorded = decide(*authorised(budget=False, limits=None))
    print("unrecorded ARMING", unrecorded.verdict.decision, unrecorded.verdict.approved_quantity)
    for lev in (1, 2, 3, 4, 5):
        a = decide(*authorised(limits=fast_limits(risk_fraction_of_normal=D(1)), leverage_in_force=lev))
        print("rf1 in_force", lev, a.verdict.approved_quantity, a.verdict.effective_leverage)
    assert False
