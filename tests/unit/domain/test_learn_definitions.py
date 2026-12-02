"""Research selections reuse original full CRP3 registration and version construction.

All IDs, provenance references and timestamps here are explicit synthetic DATA;
no test receipt or research selection grants registration, gate or activation.
"""

from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from tests.unit.learn.test_adapt import changed, proposal
from tests.unit.plans.test_catalogue import registration
from tests.unit.plans.test_strategy_definition import definition_case
from trader.plans.catalogue import crp3_catalogue_genesis, rule_definition
from trader_domain.learn_adapt import (
    ParamChange,
    ParamValue,
    RuleVersion,
    VersionResults,
    apply_change,
)
from trader_domain.learn_definitions import select_research_rule_version
from trader_domain.learn_vocab import Direction, LearnLayer, ReasonCode
from trader_domain.risk_records import content_hash
from trader_domain.strategy_definition import CodeRuleDefinition


def parameters(parent: RuleVersion, **selection: Decimal) -> tuple[ParamValue, ...]:
    return tuple(
        ParamValue(name=value.name, value=selection.get(value.name, value.value))
        for value in parent.params
    )


def research(
    parent: RuleVersion, original_definition: CodeRuleDefinition, selected: tuple[ParamValue, ...]
) -> RuleVersion:
    return select_research_rule_version(
        rule_version_id="rv_" + "1" * 26,
        version_label="v1.1",
        change_class="MINOR",
        parent=parent,
        original_definition=original_definition,
        parameters=selected,
        release_id="synthetic-research-release",
        created_utc_ns=123,
        evidence_refs=("synthetic-original-study",),
        change_reason=ReasonCode.DECAY_THROTTLE,
        change_refs=("synthetic-original-study-candidate",),
        created_by_ref="synthetic-core-research-producer",
    )


def test_full_nine_value_selection_uses_actual_grids_and_categorical_choice() -> None:
    parent, specs, definition = definition_case()
    selected = parameters(parent, m_v=Decimal(2), s_atr=Decimal(3), n=Decimal(30))

    result = research(parent, definition, selected)

    assert len(result.params) == 9
    assert result.params == selected
    assert result.spec_hash == parent.spec_hash == content_hash(specs)
    assert result.parent_rule_version_id == parent.rule_version_id
    assert result.rule_version_id == "rv_" + "1" * 26
    assert result.version_label == "v1.1"
    assert result.change_class == "MINOR"
    assert result.created_utc_ns == 123
    assert result.release_id == "synthetic-research-release"
    assert result.created_by_ref == "synthetic-core-research-producer"
    assert result.evidence_refs == ("synthetic-original-study",)
    assert result.change_refs == ("synthetic-original-study-candidate",)
    untouched = {
        row.name: row.value for row in parent.params if row.name not in {"m_v", "s_atr", "n"}
    }
    assert {row.name: row.value for row in result.params if row.name in untouched} == untouched
    assert {row.name: row.value for row in parent.params}["s_atr"] == Decimal(2)


def test_existing_p10_definition_factory_retains_original_semantics_and_source_pins() -> None:
    parent, specs, original = definition_case()
    selected = research(parent, original, parameters(parent, n=Decimal(30), m_v=Decimal(2)))

    definition = rule_definition(
        selected,
        specs,
        strategy_id=original.strategy_id,
        major=1,
        minor=1,
        source_pins=original.source_pins,
        n=30,
        timeframe=original.timeframe,
        side=original.side,
    )

    assert definition.param_values == selected.params
    assert definition.rule_version_id == selected.rule_version_id
    assert definition.content_sha256() != original.content_sha256()
    assert definition.source_pins == original.source_pins
    assert definition.operation_refs == original.operation_refs
    assert definition.param_specs == original.param_specs
    assert definition.n_choices == original.n_choices
    assert definition.objective_ref == original.objective_ref
    assert definition.risk_plan_ref == original.risk_plan_ref


def test_legacy_effective_parameter_change_and_research_have_identical_version_outputs() -> None:
    parent, specs, definition = definition_case()
    _versions, _specs, manifest = crp3_catalogue_genesis(**registration())
    payload = ParamChange(
        rule_version_id=parent.rule_version_id,
        new_rule_version_id="rv_" + "1" * 26,
        new_version_label="v1.1",
        name="m_v",
        old=Decimal("1.5"),
        new=Decimal("1.75"),
        predicted_frequency_before=Decimal(10),
        predicted_frequency_after=Decimal(10),
    )
    source = proposal(
        payload,
        LearnLayer.RULE_PARAM,
        Direction.TIGHTEN,
        before_hash=manifest.digest(),
        release_id=manifest.release_id,
    )
    source = changed(source, evidence=changed(source.evidence, release_id=manifest.release_id))
    original = apply_change(manifest, source, specs=specs, versions=(parent,))

    selected = select_research_rule_version(
        rule_version_id=payload.new_rule_version_id,
        version_label=payload.new_version_label,
        change_class="MINOR",
        parent=parent,
        original_definition=definition,
        parameters=parameters(parent, m_v=Decimal("1.75")),
        release_id=source.release_id,
        created_utc_ns=source.effect_ns,
        evidence_refs=(source.evidence.snapshot_id,),
        change_reason=source.reason_code,
        change_refs=(source.proposal_id,),
        created_by_ref=source.proposer.actor_ref,
    )

    assert original.new_rule_version == selected
    assert original.new_rule_version is not None
    assert original.new_rule_version.canonical_bytes() == selected.canonical_bytes()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("s_atr", Decimal(1)),
        ("s_atr", Decimal("3.5")),
        ("s_atr", Decimal("2.25")),
        ("m_v", Decimal("1.6")),
    ],
)
def test_research_values_keep_real_registered_bounds_and_grid(name: str, value: Decimal) -> None:
    parent, _specs, definition = definition_case()

    with pytest.raises(ValueError, match="actual registered bounds and grid"):
        research(parent, definition, parameters(parent, **{name: value}))


@pytest.mark.parametrize("value", [Decimal(11), Decimal("20.5")])
def test_n_uses_original_discrete_choices_without_a_fabricated_numeric_spec(value: Decimal) -> None:
    parent, _specs, definition = definition_case()
    assert all(spec.name != "n" for spec in definition.param_specs)

    with pytest.raises(ValueError, match="original categorical choices"):
        research(parent, definition, parameters(parent, n=value))


@pytest.mark.parametrize("shape", ["missing-n", "duplicate", "unsorted", "extra"])
def test_external_full_selection_requires_its_complete_declared_parameter_vector(
    shape: str,
) -> None:
    parent, _specs, definition = definition_case()
    if shape == "missing-n":
        selected = tuple(row for row in parent.params if row.name != "n")
    elif shape == "duplicate":
        selected = (*parent.params, parent.params[0])
    elif shape == "unsorted":
        selected = tuple(reversed(parent.params))
    else:
        selected = (*parent.params, ParamValue(name="unregistered", value=Decimal(1)))

    with pytest.raises(ValueError, match="every original parameter once in sorted order"):
        research(parent, definition, selected)


def test_research_keeps_parent_metadata_and_cannot_inherit_qualified_stage_results() -> None:
    parent, _specs, definition = definition_case()
    parent = changed(
        parent,
        results=VersionResults(
            backtest_result_ref="parent-backtest",
            out_of_sample_result_ref="parent-oos",
            paper_result_ref="parent-paper",
            shadow_result_ref="parent-shadow",
            live_result_ref="parent-live",
        ),
        risk_characteristics_ref="parent-risk-measurement",
        known_weakness_refs=("original-known-weakness",),
        stage_record_refs=("parent-stage",),
    )

    child = research(parent, definition, parameters(parent, s_atr=Decimal(3)))

    for name in (
        "lineage_id",
        "objective_ref",
        "setup_ref",
        "universe_ref",
        "hypothesis_ref",
        "risk_plan_ref",
        "invalidation_ref",
        "supported_regimes",
        "known_weakness_refs",
    ):
        assert getattr(child, name) == getattr(parent, name)
    assert child.results == VersionResults(
        backtest_result_ref=None,
        out_of_sample_result_ref=None,
        paper_result_ref=None,
        shadow_result_ref=None,
        live_result_ref=None,
    )
    assert child.risk_characteristics_ref is None
    assert child.stage_record_refs == ()
    assert parent.results.live_result_ref == "parent-live"


def test_research_selection_does_not_activate_or_replace_a_manifest_champion() -> None:
    (parent,), specs, manifest = crp3_catalogue_genesis(**registration())
    _parent, _specs, definition = definition_case()
    before = manifest.canonical_bytes()

    result = research(parent, definition, parameters(parent, n=Decimal(55), s_atr=Decimal(3)))

    assert result.params != parent.params
    assert result.spec_hash == content_hash(specs)
    assert manifest.canonical_bytes() == before
    assert manifest.champions[0].rule_version_id == parent.rule_version_id
    assert manifest.champions[0].rule_version_id != result.rule_version_id


@pytest.mark.parametrize("field", ["rule_version_id", "version_label", "change_class"])
def test_research_identity_and_classification_use_original_typed_record_validation(
    field: str,
) -> None:
    parent, _specs, definition = definition_case()
    fields: dict[str, Any] = {
        "rule_version_id": "rv_" + "1" * 26,
        "version_label": "v1.1",
        "change_class": "MINOR",
        "parent": parent,
        "original_definition": definition,
        "parameters": parent.params,
        "release_id": "synthetic-research-release",
        "created_utc_ns": 123,
        "evidence_refs": (),
        "change_reason": ReasonCode.DECAY_THROTTLE,
        "change_refs": (),
        "created_by_ref": "synthetic-core-research-producer",
    }
    fields[field] = "invalid-original-field"

    with pytest.raises(ValidationError):
        select_research_rule_version(**fields)
