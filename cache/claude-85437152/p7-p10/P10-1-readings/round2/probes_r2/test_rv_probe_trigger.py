"""Reviewer probes (scratch copy only, never committed)."""

from tests.unit.trigger.support.plans import SYMBOL, T0, cross_up, pred, spec
from tests.unit.trigger.test_plan_eval_inputs import CONTEXT, _guarded
from trader_domain.plan_eval import (
    INITIAL_STATE,
    DecisionKind,
    Evaluation,
    FactName,
    TriggerTape,
    evaluate,
)
from trader_domain.plan_vocab import AdmittedPlan, PredicateKind, PredicateOp, PredicateUnit


def test_rv_a_lower_bound_ge_false_in_the_invalidation_lets_the_plan_fire() -> None:
    """V6 is always a lower bound (6.6). The sample says 400k USD, the true flow may be above
    the 1M of the INVALIDATION: GE FALSE from a lower bound is not sound, yet the plan fires.
    LR-7 item 4(b) refuses only LE; this probe documents the GE-FALSE side it leaves open."""
    liq = pred(PredicateKind.LIQ_FLOW, PredicateOp.GE, "1000000", PredicateUnit.USD)
    plan = AdmittedPlan(
        "pln_v6", spec((cross_up("2010"),), invalidation=(liq,)), frozenset({SYMBOL})
    )
    tape = _guarded().fact(T0, FactName.LIQ_FLOW, "400000", PredicateUnit.USD)
    tape.trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")
    result = Evaluation(INITIAL_STATE, ())
    replay = TriggerTape()
    kinds: list[DecisionKind] = []
    for event in tape.events:
        replay.ingest(event)
        result = evaluate(plan, result.state, replay, event, CONTEXT)
        kinds += [d.kind for d in result.decisions]
    assert kinds == [DecisionKind.FIRE]
