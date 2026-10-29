"""P7 display context cannot influence a fixed authentic risk snapshot.

Benchmarks and displayed daily profit live outside the typed risk interface.
The projection below deliberately injects unvalidated extra attributes, testing
that even this boundary fault cannot affect gates, sizing, audit or prior reuse.
Actual outcomes, equity, NAV, day-loss state and all source receipts stay fixed;
changing real economic history would correctly change its provenance hash.
"""

from decimal import Decimal

import pytest

from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.gate_support import approved_case
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_records import GENESIS_HASH, canonical_json, content_hash
from trader_domain.risk_verdict import check_record
from trader_domain.risk_verify import verify_approval

D = Decimal


@pytest.mark.parametrize("bench", [None, D(0), D(3000), D("1e9")])
@pytest.mark.parametrize("displayed_pnl", [D(500), D(3000), D(8000)])
def test_display_only_benchmark_and_positive_pnl_cannot_change_fixed_risk_decision(
    bench: Decimal | None, displayed_pnl: Decimal
) -> None:
    case = entry_case()
    original = approved_case(case)
    before_input = canonical_json(case[1])
    before_state = canonical_json(case[3])
    view = {"daily_pnl_display_usd": displayed_pnl}
    if bench is not None:
        view["bench"] = bench
    # model_copy bypasses extra=forbid deliberately. Ordinary validated callers
    # cannot send these display fields as RiskInputs in the first place.
    projected = case[1].model_copy(update=view)
    assert projected.__dict__["daily_pnl_display_usd"] == displayed_pnl
    assert getattr(projected, "bench", None) == bench
    assert canonical_json(projected) == before_input
    assert content_hash(projected) == content_hash(case[1])
    altered = (case[0], projected, *case[2:])
    actual = evaluate(*altered)
    assert actual.approval is not None
    assert verify_approval(*altered, actual)
    assert canonical_json(actual) == canonical_json(original)
    assert evaluate(*altered, prior=original) is original
    before = check_record(
        case[0], original.verdict, prev_hash=GENESIS_HASH, at_utc_ns=case[1].now_utc_ns
    )
    after = check_record(
        case[0], actual.verdict, prev_hash=GENESIS_HASH, at_utc_ns=case[1].now_utc_ns
    )
    assert after.to_json() == before.to_json()
    assert canonical_json(case[1]) == before_input
    assert canonical_json(case[3]) == before_state
