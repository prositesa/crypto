"""Cache-only finite verifier control; changes only detached synthetic test values."""

import json
import sys
from decimal import Decimal
from pathlib import Path


project = next(parent for parent in Path(__file__).resolve().parents if (parent / "pyproject.toml").is_file())
sys.path[:0] = [str(project / "src"), str(project)]

from tests.unit.risk.test_mapped_economics import _wrapped_case  # noqa: E402
from trader_domain.risk_evaluate import evaluate  # noqa: E402
from trader_domain.risk_limits import RiskLimitSet  # noqa: E402
from trader_domain.risk_ports import GateAnswer  # noqa: E402
from trader_domain.risk_verify import verify_approval  # noqa: E402


case = _wrapped_case(held_plain=True)
intent, inputs, limits, state, derived, policy = case
baseline = evaluate(*case)
assert baseline.approval is not None
baseline_valid = verify_approval(*case, baseline)
verdict = baseline.verdict.model_copy(update={
    "approved_quantity": Decimal("1.001"),
    "approved_notional_usd": Decimal("100.1"),
    "approved_notional_fraction": Decimal(".01001"),
})
approval = baseline.approval.model_copy(update={
    "quantity": Decimal("1.001"),
    "verdict_hash": verdict.verdict_hash,
}).sealed()
over = GateAnswer(verdict=verdict, approval=approval)
over_valid = verify_approval(*case, over)

# This detached fixture alone permits $2,500.10 instead of $2,500.00.
# Every other input, policy, guard, quantity and dependent output stays EXACT.
relieved = RiskLimitSet.model_validate({
    **limits.model_dump(),
    "max_underlying_notional_fraction": Decimal(".25001"),
})
assert relieved.max_underlying_notional_fraction != limits.max_underlying_notional_fraction
assert {
    key: value for key, value in relieved.model_dump().items()
    if key != "max_underlying_notional_fraction"
} == {
    key: value for key, value in limits.model_dump().items()
    if key != "max_underlying_notional_fraction"
}
rebound_verdict = verdict.model_copy(update={"limit_set_hash": relieved.content_hash})
rebound_approval = approval.model_copy(update={
    "limit_set_hash": relieved.content_hash,
    "verdict_hash": rebound_verdict.verdict_hash,
}).sealed()
rebound = GateAnswer(verdict=rebound_verdict, approval=rebound_approval)
relieved_valid = verify_approval(intent, inputs, relieved, state, derived, policy, rebound)
print(json.dumps({
    "kind": "SYNTHETIC_ONLY_SHARED_UNDERLYING_COUNTERFACTUAL",
    "baseline_verified": baseline_valid,
    "one_step_over_original_limit_verified": over_valid,
    "same_candidate_only_underlying_limit_relieved_verified": relieved_valid,
    "old_underlying_fraction": str(limits.max_underlying_notional_fraction),
    "relieved_underlying_fraction": str(relieved.max_underlying_notional_fraction),
    "changed_economic_limit_fields": ["max_underlying_notional_fraction"],
    "unchanged_other_dependent_verdict_fields": True,
    "scope": "cache-only synthetic values; no tracked file, config, account or risk-limit write",
}, sort_keys=True))
assert baseline_valid and not over_valid and relieved_valid
