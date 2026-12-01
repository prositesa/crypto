"""Registered LE2 versions change the existing detector's numerical alarm, not its records."""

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
from tests.unit.scanner.test_surge import T0, ctx, feats
from tests.unit.trigger.support.plans import LINEAGE
from tests.unit.trigger.support.plans import spec as plan_spec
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
from trader_domain.plan_vocab import PlanOrigin, PlanSpec
from trader_domain.scan_vocab import SurgeKind
from trader_domain.surge import SurgeDetector, SurgeParams
from trader_domain.surge_params import bind_surge_params, surge_specs

D = Decimal


def version(*, k_det: str = "6", m_det: str = "5") -> RuleVersion:
    return changed(
        learn_version(),
        lineage_id=LINEAGE,
        params=(ParamValue(name="k_det", value=D(k_det)), ParamValue(name="m_det", value=D(m_det))),
    )


def plan(selected: RuleVersion) -> PlanSpec:
    return replace(
        plan_spec(origin=PlanOrigin.RULE),
        rv=selected.rule_version_id,
        lineage_id=selected.lineage_id,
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


@pytest.mark.parametrize(("k_proxy", "m_proxy"), [(False, True), (True, False)])
def test_registrations_are_the_approved_table_with_explicit_frequency_flags(
    k_proxy: bool, m_proxy: bool
) -> None:
    registered = surge_specs(k_det_frequency_proxy=k_proxy, m_det_frequency_proxy=m_proxy)
    assert [
        (item.name, item.lo, item.hi, item.grid_step, item.default, item.direction_when_raised)
        for item in registered
    ] == [
        ("k_det", D(4), D(10), D(1), D(6), Direction.TIGHTEN),
        ("m_det", D(3), D(10), D(1), D(5), Direction.TIGHTEN),
    ]
    assert (registered[0].frequency_proxy, registered[1].frequency_proxy) == (k_proxy, m_proxy)
    for item in registered:
        fields = {name: getattr(item, name) for name in type(item).model_fields}
        del fields["frequency_proxy"]
        with pytest.raises(ValidationError, match="frequency_proxy"):
            ParamSpec.model_validate(fields)


@pytest.mark.parametrize(
    ("name", "old", "new", "z_60", "vr_60"),
    [("m_det", "5", "6", 7.0, 5.5), ("k_det", "6", "7", 6.5, 6.0)],
)
def test_actual_learning_steps_change_the_alarm_and_preserve_the_movement_denominator(
    name: str, old: str, new: str, z_60: float, vr_60: float
) -> None:
    """Pure replay of a candidate's values does not activate a version or reconfigure scout."""
    parent = version()
    current = manifest(parent)
    registered = surge_specs(k_det_frequency_proxy=True, m_det_frequency_proxy=True)
    payload = ParamChange(
        rule_version_id=parent.rule_version_id,
        new_rule_version_id="rv_" + "1" * 26,
        new_version_label="v1.1",
        name=name,
        old=D(old),
        new=D(new),
        predicted_frequency_before=D(10),
        predicted_frequency_after=D(10),
    )
    proposal = learn_proposal(
        payload, LearnLayer.RULE_PARAM, Direction.TIGHTEN, before_hash=current.digest()
    )
    candidate = apply_change(current, proposal, specs=registered, versions=(parent,))
    child = candidate.new_rule_version
    assert child is not None
    assert child.parent_rule_version_id == parent.rule_version_id
    assert child.lineage_id == parent.lineage_id
    supplied = SurgeParams()
    before = bind_surge_params(plan(parent), supplied, parent, specs=registered)
    after = bind_surge_params(plan(child), supplied, child, specs=registered)
    features = feats(T0, z_60=z_60, vr_60=vr_60, r_60s=0.02)
    context = ctx(T0)
    found = SurgeDetector(before).observe(features, context)
    tightened = SurgeDetector(after).observe(features, context)
    # Literal independent comparisons: 5 < 5.5 < 6 and 6 < 6.5 < 7. Both pushes still
    # exceed the separate movement test (z >= 6 and return0.02 >= 4 * cost0.001).
    assert found.alarm is not None
    assert found.alarm.kind is SurgeKind.PUMP
    assert tightened.alarm is None
    assert found.record is not None
    assert tightened.record is not None
    assert found.record.surge_id == tightened.record.surge_id
    assert found.record.first_event_ms == tightened.record.first_event_ms == features.as_of_ms
    assert found.record.event_price == tightened.record.event_price == features.close
    assert found.record.detect_ms == context.detect_ms
    assert tightened.record.detect_ms is None
    for bound in (before, after):
        assert replace(bound, k_alarm=supplied.k_alarm, m_alarm=supplied.m_alarm) == supplied
        assert bound.quiet_ms == supplied.quiet_ms
    assert supplied == SurgeParams()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("k_det", "3"),
        ("k_det", "11"),
        ("k_det", "6.5"),
        ("m_det", "2"),
        ("m_det", "11"),
        ("m_det", "5.5"),
    ],
)
def test_values_outside_approved_bounds_or_grid_are_refused(name: str, value: str) -> None:
    selected = version(**{name: value})
    with pytest.raises(ValueError, match="bounds or grid"):
        bind_surge_params(
            plan(selected),
            SurgeParams(),
            selected,
            specs=surge_specs(k_det_frequency_proxy=False, m_det_frequency_proxy=False),
        )


def test_the_selected_plan_version_and_lineage_must_match() -> None:
    selected = version()
    original = plan(selected)
    registered = surge_specs(k_det_frequency_proxy=False, m_det_frequency_proxy=False)
    for wrong in (
        changed(selected, rule_version_id="rv_" + "1" * 26),
        changed(selected, lineage_id="lin_other"),
    ):
        with pytest.raises(ValueError, match="rule version and lineage"):
            bind_surge_params(original, SurgeParams(), wrong, specs=registered)


@pytest.mark.parametrize("missing", ["k_det", "m_det"])
def test_each_registration_and_each_version_value_is_required(missing: str) -> None:
    selected = version()
    registered = surge_specs(k_det_frequency_proxy=False, m_det_frequency_proxy=False)
    with pytest.raises(ValueError, match="registered ParamSpecs"):
        bind_surge_params(
            plan(selected),
            SurgeParams(),
            selected,
            specs=tuple(item for item in registered if item.name != missing),
        )
    without = changed(
        selected, params=tuple(item for item in selected.params if item.name != missing)
    )
    with pytest.raises(ValueError, match="explicit k_det and m_det"):
        bind_surge_params(plan(without), SurgeParams(), without, specs=registered)


def test_duplicate_registrations_and_rule_values_are_refused() -> None:
    selected = version()
    registered = surge_specs(k_det_frequency_proxy=False, m_det_frequency_proxy=False)
    with pytest.raises(ValueError, match="distinct names"):
        bind_surge_params(
            plan(selected), SurgeParams(), selected, specs=(*registered, registered[0])
        )
    with pytest.raises(ValidationError, match="distinct in sorted"):
        changed(selected, params=(selected.params[0], selected.params[0]))


@pytest.mark.parametrize("name", ["k_det", "m_det"])
@pytest.mark.parametrize(
    "changes",
    [
        {"lo": D(2)},
        {"hi": D(11)},
        {"grid_step": D("0.5")},
        {"default": D(7)},
        {"direction_when_raised": Direction.LOOSEN},
    ],
)
def test_a_different_registration_is_refused(name: str, changes: dict[str, object]) -> None:
    selected = version()
    registered = surge_specs(k_det_frequency_proxy=False, m_det_frequency_proxy=False)
    changed_registration = tuple(
        changed(item, **changes) if item.name == name else item for item in registered
    )
    with pytest.raises(ValueError, match="approved bounds, grid, default and direction"):
        bind_surge_params(plan(selected), SurgeParams(), selected, specs=changed_registration)
