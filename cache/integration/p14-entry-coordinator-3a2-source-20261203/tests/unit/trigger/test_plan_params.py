"""The shared LE2 registration feeds G8 in the actual trigger evaluator's pure replay."""

from dataclasses import replace
from decimal import Decimal

import pytest
from pydantic import ValidationError

from tests.unit.learn.test_adapt import (
    cell as learn_cell,
)
from tests.unit.learn.test_adapt import (
    changed,
)
from tests.unit.learn.test_adapt import (
    manifest as learn_manifest,
)
from tests.unit.learn.test_adapt import (
    proposal as learn_proposal,
)
from tests.unit.learn.test_adapt import (
    version as learn_version,
)
from tests.unit.trigger.oracles import fraction_eval as oracle
from tests.unit.trigger.support.bridge import World, context_for, paired, product_event
from tests.unit.trigger.support.events import Stream
from tests.unit.trigger.support.plans import LINEAGE, T0, ocross, oplan
from trader_domain.learn_adapt import (
    AdaptationSet,
    CellBinding,
    ChampionBinding,
    ParamChange,
    ParamSpec,
    ParamValue,
    RuleState,
    RuleVersion,
    apply_change,
)
from trader_domain.learn_vocab import Direction, LearnLayer
from trader_domain.plan_eval import CostFacts, PlanContext, TriggerEvent, run_plans
from trader_domain.plan_params import bind_plan_params, kappa_spec
from trader_domain.plan_vocab import AdmittedPlan

D = Decimal


def version(value: str = "5") -> RuleVersion:
    return changed(
        learn_version(),
        lineage_id=LINEAGE,
        params=(ParamValue(name="kappa", value=D(value)),),
    )


def manifest(current: RuleVersion) -> AdaptationSet:
    return changed(
        learn_manifest(),
        champions=(
            ChampionBinding(lineage_id=current.lineage_id, rule_version_id=current.rule_version_id),
        ),
        cells=(
            CellBinding(
                cell=changed(learn_cell(), lineage_id=current.lineage_id),
                state=RuleState.ACTIVE,
                m_state=D(1),
                m_regime=D(1),
            ),
        ),
    )


def inputs(current: RuleVersion) -> tuple[AdmittedPlan, PlanContext, tuple[TriggerEvent, ...]]:
    stream = Stream().guards(lineage=LINEAGE)
    stream.trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")
    outline = oplan(
        "kappa",
        (ocross("2010"),),
        activated=T0 + 1,
        origin="RULE",
        authority="ARMING",
        lineage=current.lineage_id,
        rv=current.rule_version_id,
    )
    _, plan = paired(outline)
    sheet = oracle.Sheet(
        "arm_" + "7" * 26,
        T0,
        (oracle.Entry(current.lineage_id, "GLOBAL", "ALL"),),
    )
    world = World((sheet,), frozenset({current.lineage_id}))
    context = replace(
        context_for(outline, stream.events, world),
        cost=CostFacts(D("0.055"), D("0.01"), D("0.04")),
    )
    return plan, context, tuple(product_event(event) for event in stream.events)


@pytest.mark.parametrize("frequency_proxy", [False, True])
def test_shared_kappa_registration_is_the_plan_table(frequency_proxy: bool) -> None:
    spec = kappa_spec(frequency_proxy=frequency_proxy)
    assert (
        spec.name,
        spec.lo,
        spec.hi,
        spec.grid_step,
        spec.default,
        spec.direction_when_raised,
    ) == ("kappa", D(2), D(6), D(1), D(3), Direction.TIGHTEN)
    assert spec.frequency_proxy is frequency_proxy
    fields = {name: getattr(spec, name) for name in type(spec).model_fields}
    del fields["frequency_proxy"]
    with pytest.raises(ValidationError, match="frequency_proxy"):
        ParamSpec.model_validate(fields)


def test_a_permitted_learning_step_changes_real_g8_decisions_in_replay() -> None:
    """The candidate is inspected in replay; this test does not activate it in Core."""
    parent = version()
    current = manifest(parent)
    spec = kappa_spec(frequency_proxy=True)
    payload = ParamChange(
        rule_version_id=parent.rule_version_id,
        new_rule_version_id="rv_" + "1" * 26,
        new_version_label="v1.1",
        name="kappa",
        old=D(5),
        new=D(6),
        predicted_frequency_before=D(10),
        predicted_frequency_after=D(10),
    )
    proposal = learn_proposal(
        payload, LearnLayer.RULE_PARAM, Direction.TIGHTEN, before_hash=current.digest()
    )
    candidate = apply_change(current, proposal, specs=(spec,), versions=(parent,))
    child = candidate.new_rule_version
    assert child is not None
    assert child.parent_rule_version_id == parent.rule_version_id
    assert child.lineage_id == parent.lineage_id
    for selected, expected in ((parent, [("FIRE", "")]), (child, [("SKIP", "G8_COST")])):
        plan, context, events = inputs(selected)
        bound = bind_plan_params(plan.spec, context, selected, specs=(spec,))
        # Independent literal: TP1/C_rt = 5.5, so kappa5 passes and kappa6 refuses;
        # C_rt/d_stop = 1/4 is exactly the separately permitted stop-cost boundary.
        decisions = run_plans((plan,), events, {plan.plan_id: bound})
        assert [(item.kind.value, item.code) for item in decisions] == expected
        assert [item.rv for item in decisions] == [selected.rule_version_id]
        assert plan.spec.lineage_id == selected.lineage_id
        assert replace(bound.params, kappa=context.params.kappa) == context.params
        assert bound.cost is context.cost
        assert bound.coverage is context.coverage
        assert bound.cell is context.cell
        assert bound.calendar is context.calendar
        assert context.params.kappa == 3


def test_the_same_real_change_path_refuses_three_to_four_as_over_twenty_percent() -> None:
    parent = version("3")
    current = manifest(parent)
    payload = ParamChange(
        rule_version_id=parent.rule_version_id,
        new_rule_version_id="rv_" + "1" * 26,
        new_version_label="v1.1",
        name="kappa",
        old=D(3),
        new=D(4),
        predicted_frequency_before=D(10),
        predicted_frequency_after=D(10),
    )
    proposal = learn_proposal(
        payload, LearnLayer.RULE_PARAM, Direction.TIGHTEN, before_hash=current.digest()
    )
    with pytest.raises(ValueError, match="20 percent"):
        apply_change(
            current, proposal, specs=(kappa_spec(frequency_proxy=True),), versions=(parent,)
        )


@pytest.mark.parametrize("value", ["1", "7", "2.5"])
def test_binding_refuses_values_outside_the_shared_bounds_or_grid(value: str) -> None:
    selected = version(value)
    plan, context, _ = inputs(selected)
    with pytest.raises(ValueError, match="bounds or grid"):
        bind_plan_params(plan.spec, context, selected, specs=(kappa_spec(frequency_proxy=False),))


def test_binding_needs_the_exact_plan_version_and_lineage() -> None:
    selected = version()
    plan, context, _ = inputs(selected)
    specs = (kappa_spec(frequency_proxy=False),)
    for wrong in (
        changed(selected, rule_version_id="rv_" + "1" * 26),
        changed(selected, lineage_id="lin_other"),
    ):
        with pytest.raises(ValueError, match="rule version and lineage"):
            bind_plan_params(plan.spec, context, wrong, specs=specs)


def test_missing_or_duplicate_registrations_and_missing_values_never_use_defaults() -> None:
    selected = version()
    plan, context, _ = inputs(selected)
    spec = kappa_spec(frequency_proxy=False)
    with pytest.raises(ValueError, match="registered ParamSpec"):
        bind_plan_params(plan.spec, context, selected, specs=())
    with pytest.raises(ValueError, match="distinct names"):
        bind_plan_params(plan.spec, context, selected, specs=(spec, spec))
    with pytest.raises(ValueError, match="explicit kappa value"):
        bind_plan_params(plan.spec, context, changed(selected, params=()), specs=(spec,))
    with pytest.raises(ValidationError, match="distinct in sorted"):
        changed(selected, params=(selected.params[0], selected.params[0]))


@pytest.mark.parametrize(
    "changes",
    [
        {"lo": D(1)},
        {"hi": D(7)},
        {"grid_step": D("0.5")},
        {"default": D(4)},
        {"direction_when_raised": Direction.LOOSEN},
    ],
)
def test_binding_refuses_a_different_registration(changes: dict[str, object]) -> None:
    selected = version()
    plan, context, _ = inputs(selected)
    registration = changed(kappa_spec(frequency_proxy=False), **changes)
    with pytest.raises(ValueError, match="shared bounds, grid, default and direction"):
        bind_plan_params(plan.spec, context, selected, specs=(registration,))
