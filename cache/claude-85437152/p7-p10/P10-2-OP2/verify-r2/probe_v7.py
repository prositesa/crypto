"""Verifier probe for survivor V7: one side's DepthFact beside a sample the gate refuses."""

from decimal import Decimal as D

from tests.unit.risk.op2_support import NS_PER_S, authorised, with_partial_depth
from tests.unit.risk.test_op2_guards import _liquidity, _on_inputs, _sample
from trader_domain.risk_evaluate import decide
from trader_domain.risk_verify import verify_approval

counting = with_partial_depth(authorised(), ask_usd=D(1_000_000), keep_sample=True)
answer = decide(*counting)
print("counting sample + facts:", answer.verdict.decision.value, answer.verdict.approved_quantity)
for label, bid in (("bid fact missing", None), ("both facts present", "keep")):
    stale = _sample(counting, age_ns=6 * NS_PER_S)
    if bid is None:
        stale = _liquidity(stale, bid_depth=None)
    engine = decide(*stale)
    forged = _on_inputs(answer, stale[1])
    print(
        f"stale sample (6 s) + {label}: engine {engine.verdict.decision.value} "
        f"{[c.value for c in engine.verdict.reason_codes]}; verifier accepts the forged "
        f"{answer.verdict.approved_quantity}: {verify_approval(*stale, forged)}"
    )
no_facts = _liquidity(_sample(counting, age_ns=6 * NS_PER_S), bid_depth=None, ask_depth=None)
print(
    "stale sample, no facts (P4 economic age, decision (d)): verifier accepts the forged:",
    verify_approval(*no_facts, _on_inputs(answer, no_facts[1])),
)
