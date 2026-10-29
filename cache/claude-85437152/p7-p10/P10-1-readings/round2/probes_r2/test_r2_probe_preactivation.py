"""Round-2 probe (scratch copy only, never committed): a pre-activation trade that arrives after
the plan's first evaluation sets the side at activation and is never a cross (6.6: "CROSS_* are
relative to the side at activation"; "a plan activated while TRUE waits for FALSE first")."""

from tests.unit.trigger.support.plans import SYMBOL, T0, cross_up, spec
from tests.unit.trigger.test_plan_eval_inputs import CONTEXT, _guarded
from trader_domain.plan_eval import DecisionKind, run_plans
from trader_domain.plan_vocab import AdmittedPlan


def test_r2_a_late_pre_activation_trade_beyond_the_level_never_fires_at_the_next_trade() -> None:
    activated = T0 + 1_000
    plan = AdmittedPlan(
        "pln_pre", spec((cross_up("2010"),), activated=activated), frozenset({SYMBOL})
    )
    tape = _guarded().trade(T0 + 500, "2000")  # below the level, before activation
    tape.tick(T0 + 1_500)  # the first evaluation: the side at activation is known, below
    tape.trade(T0 + 900, "2011")  # E before activation, arrives after the first evaluation
    tape.trade(T0 + 2_000, "2012")  # the price stays above: no crossing at this trade
    decisions = run_plans((plan,), tape.events, {"pln_pre": CONTEXT})
    assert [d.kind for d in decisions if d.kind is DecisionKind.FIRE] == []
