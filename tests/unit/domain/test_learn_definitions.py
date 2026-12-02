"""Research selections reuse original full CRP3 registration and version construction.

All IDs, provenance references and timestamps here are explicit synthetic DATA;
no test receipt or research selection grants registration, gate or activation.
"""

from decimal import Decimal
from hashlib import sha256
from typing import Any

import pytest
from pydantic import ValidationError

from tests.unit.domain.test_lab_retune_jobs import study_inputs
from tests.unit.learn.test_adapt import (
    changed,
    param_change,
    proposal,
)
from tests.unit.learn.test_adapt import (
    manifest as original_manifest,
)
from tests.unit.learn.test_adapt import (
    spec as original_spec,
)
from tests.unit.learn.test_adapt import (
    version as original_version,
)
from tests.unit.plans.test_catalogue import registration
from tests.unit.plans.test_strategy_definition import definition_case
from trader.plans.catalogue import crp3_catalogue_genesis, rule_definition
from trader_domain.brain_pack import RegimeBucket
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractFamily
from trader_domain.lab_retune_grid import RetuneAxis, retune_grid
from trader_domain.lab_retune_grid_codec import grid_payload
from trader_domain.lab_retune_jobs import parameters_for_candidate
from trader_domain.lab_spec import RegistrationSource
from trader_domain.learn_adapt import (
    AdaptationSet,
    CellBinding,
    CellKey,
    ChallengerBinding,
    ChampionBinding,
    ParamChange,
    ParamValue,
    RuleState,
    RuleVersion,
    SymbolThrottle,
    VersionResults,
    apply_change,
    rule_version_updates,
)
from trader_domain.learn_definitions import (
    research_adaptation_id,
    research_rule_version_id,
    select_research_adaptation,
    select_research_rule_version,
)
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


def identity_inputs() -> tuple[
    RuleVersion, CodeRuleDefinition, RegistrationSource, str, str, tuple[ParamValue, ...]
]:
    parent, specs, definition = definition_case()
    spec = next(row for row in specs if row.name == "m_v")
    current = next(row.value for row in parent.params if row.name == spec.name)
    grid = retune_grid((RetuneAxis(spec.name, current, spec.grid_step, spec.lo, spec.hi),))
    plan, _experiment, _context = study_inputs(grid, lineage_id=parent.lineage_id)
    candidate = next(row for row in grid.candidates if not row.is_status_quo)
    selected = parameters_for_candidate(candidate, parent.params)
    # Original pre-issue source: no selected child RuleVersion is in these bytes.
    data = canonical_bytes(
        {
            "format": "retune-source-v1",
            "plan": plan.to_payload(),
            "grid": grid_payload(grid),
            "baseline_parameters": tuple(value.model_dump() for value in parent.params),
        }
    )
    source = RegistrationSource(
        kind="RETUNE_STUDY",
        ref=plan.study_id,
        document_json=data.decode("ascii"),
        sha256=sha256(data).hexdigest(),
    )
    return parent, definition, source, plan.study_id, candidate.candidate_id, selected


def test_original_grid_full_vector_identity_can_construct_a_research_rule_version() -> None:
    parent, definition, source, study_id, candidate_id, selected = identity_inputs()
    identity = research_rule_version_id(
        source=source,
        parent=parent,
        parameters=selected,
        study_id=study_id,
        candidate_id=candidate_id,
    )

    version = select_research_rule_version(
        rule_version_id=identity,
        version_label="v1.1",
        change_class="MINOR",
        parent=parent,
        original_definition=definition,
        parameters=selected,
        release_id="synthetic-research-release",
        created_utc_ns=123,
        evidence_refs=(source.ref,),
        change_reason=ReasonCode.DECAY_THROTTLE,
        change_refs=(candidate_id,),
        created_by_ref="synthetic-core-research-producer",
    )

    assert len(selected) == 9
    assert version.rule_version_id == identity
    assert version.parent_rule_version_id == parent.rule_version_id
    assert version.params == selected
    assert version.created_utc_ns == 123
    assert identity == research_rule_version_id(
        source=source,
        parent=parent,
        parameters=selected,
        study_id=study_id,
        candidate_id=candidate_id,
    )


def test_research_identity_binds_original_source_bytes_and_actual_study_candidate() -> None:
    parent, _definition, source, study_id, candidate_id, selected = identity_inputs()
    identity = research_rule_version_id(
        source=source,
        parent=parent,
        parameters=selected,
        study_id=study_id,
        candidate_id=candidate_id,
    )
    data = b'{"original_input":"another independently supplied pre-issue source"}'
    another = RegistrationSource(
        kind=source.kind,
        ref=source.ref,
        document_json=data.decode("ascii"),
        sha256=sha256(data).hexdigest(),
    )
    other_source = research_rule_version_id(
        source=another,
        parent=parent,
        parameters=selected,
        study_id=study_id,
        candidate_id=candidate_id,
    )
    other_study = research_rule_version_id(
        source=source,
        parent=parent,
        parameters=selected,
        study_id="synthetic-other-original-study",
        candidate_id=candidate_id,
    )
    other_candidate = research_rule_version_id(
        source=source,
        parent=parent,
        parameters=selected,
        study_id=study_id,
        candidate_id="synthetic-other-original-candidate",
    )

    assert len({identity, other_source, other_study, other_candidate}) == 4


def test_research_identity_contains_unchanged_baseline_coordinates_as_well_as_grid_axes() -> None:
    parent, _definition, source, study_id, candidate_id, selected = identity_inputs()
    identity = research_rule_version_id(
        source=source,
        parent=parent,
        parameters=selected,
        study_id=study_id,
        candidate_id=candidate_id,
    )
    other_full_selection = tuple(
        ParamValue(name=value.name, value=Decimal(30) if value.name == "n" else value.value)
        for value in selected
    )
    other_identity = research_rule_version_id(
        source=source,
        parent=parent,
        parameters=other_full_selection,
        study_id=study_id,
        candidate_id=candidate_id,
    )

    assert {value.name: value.value for value in selected}["n"] == Decimal(20)
    assert identity != other_identity


@pytest.mark.parametrize("shape", ["unsorted", "missing-n"])
def test_research_identity_refuses_incomplete_or_unordered_parameter_basis(shape: str) -> None:
    parent, _definition, source, study_id, candidate_id, selected = identity_inputs()
    supplied = (
        tuple(reversed(selected))
        if shape == "unsorted"
        else tuple(value for value in selected if value.name != "n")
    )

    with pytest.raises(ValueError, match="full original parameter order"):
        research_rule_version_id(
            source=source,
            parent=parent,
            parameters=supplied,
            study_id=study_id,
            candidate_id=candidate_id,
        )


def adaptation_inputs() -> tuple[
    AdaptationSet, RuleVersion, RuleVersion, RegistrationSource, str, str
]:
    parent, definition, source, study_id, candidate_id, selected = identity_inputs()
    identity = research_rule_version_id(
        source=source,
        parent=parent,
        parameters=selected,
        study_id=study_id,
        candidate_id=candidate_id,
    )
    child = select_research_rule_version(
        rule_version_id=identity,
        version_label="v1.1",
        change_class="MINOR",
        parent=parent,
        original_definition=definition,
        parameters=selected,
        release_id="synthetic-research-release",
        created_utc_ns=123,
        evidence_refs=(source.ref,),
        change_reason=ReasonCode.DECAY_THROTTLE,
        change_refs=(candidate_id,),
        created_by_ref="synthetic-core-research-producer",
    )
    _versions, _specs, manifest = crp3_catalogue_genesis(**registration())
    return manifest, parent, child, source, study_id, candidate_id


def state_manifest(parent: AdaptationSet, selected: RuleVersion) -> AdaptationSet:
    """Explicit synthetic prior states; they grant no runtime activation or health."""
    lineage, foreign = selected.lineage_id, "zz_synthetic_other_lineage"
    rows = (
        (RegimeBucket.UP_HIGH, RuleState.ACTIVE, Decimal(1), Decimal(1)),
        (RegimeBucket.UP_NORMAL, RuleState.PROBATION, Decimal("0.5"), Decimal("0.5")),
        (RegimeBucket.RANGE_HIGH, RuleState.THROTTLED, Decimal("0.5"), Decimal(1)),
        (RegimeBucket.RANGE_NORMAL, RuleState.OFF, Decimal(0), Decimal("0.5")),
        (RegimeBucket.DOWN_HIGH, RuleState.RETIRED, Decimal(0), Decimal(0)),
    )
    cells = tuple(
        CellBinding(
            cell=CellKey(
                lineage_id=lineage, family=ContractFamily.CRYPTO_PERPETUAL, regime_bucket=regime
            ),
            state=state,
            m_state=factor,
            m_regime=regime_factor,
        )
        for regime, state, factor, regime_factor in rows
    )
    foreign_cell = CellBinding(
        cell=CellKey(
            lineage_id=foreign,
            family=ContractFamily.CRYPTO_PERPETUAL,
            regime_bucket=RegimeBucket.DOWN_NORMAL,
        ),
        state=RuleState.ACTIVE,
        m_state=Decimal(1),
        m_regime=Decimal(1),
    )
    champions = (
        *parent.champions,
        ChampionBinding(
            lineage_id=foreign,
            rule_version_id="rv_" + "3" * 26,
        ),
    )
    challengers = (
        ChallengerBinding(
            lineage_id=lineage,
            rule_version_ids=tuple(
                sorted(
                    (
                        selected.rule_version_id,
                        "rv_" + "2" * 26,
                    )
                )
            ),
        ),
        ChallengerBinding(lineage_id=foreign, rule_version_ids=("rv_" + "4" * 26,)),
    )
    return changed(
        parent,
        champions=tuple(sorted(champions, key=lambda row: row.lineage_id)),
        challengers=tuple(sorted(challengers, key=lambda row: row.lineage_id)),
        cells=tuple(sorted((*cells, foreign_cell), key=lambda row: row.cell.ordering_key())),
        symbol_throttles=(SymbolThrottle(symbol="ETHUSDT", m=Decimal("0.5"), until_ns=1_000),),
        change_ids=("chg_" + "5" * 26,),
    )


def test_public_version_updates_match_the_original_effective_change_algorithm() -> None:
    parent, manifest, payload = original_version(), original_manifest(), param_change()
    source = proposal(payload, LearnLayer.RULE_PARAM, Direction.TIGHTEN)
    actual = apply_change(manifest, source, specs=(original_spec(),), versions=(parent,))
    selected = actual.new_rule_version
    assert selected is not None

    updates = rule_version_updates(
        manifest, parent.lineage_id, parent.rule_version_id, selected.rule_version_id
    )

    assert updates["champions"] == actual.manifest.champions
    assert updates["challengers"] == actual.manifest.challengers
    assert updates["cells"] == actual.manifest.cells
    assert set(updates) == {"champions", "challengers", "cells"}


def test_research_adaptation_keeps_real_state_protection_and_original_nonversion_fields() -> None:
    manifest, parent, selected, source, study_id, candidate_id = adaptation_inputs()
    manifest = state_manifest(manifest, selected)
    identity = research_adaptation_id(
        source=source,
        parent_manifest=manifest,
        parent_version=parent,
        selected_version=selected,
        study_id=study_id,
        candidate_id=candidate_id,
    )

    result = select_research_adaptation(
        manifest,
        parent,
        selected,
        adapt_set_id=identity,
        release_id=selected.release_id,
        created_utc_ns=123,
    )

    incumbent = next(row for row in result.champions if row.lineage_id == parent.lineage_id)
    assert incumbent.rule_version_id == selected.rule_version_id
    remaining = next(row for row in result.challengers if row.lineage_id == parent.lineage_id)
    assert remaining.rule_version_ids == ("rv_" + "2" * 26,)
    expected = {
        RegimeBucket.UP_HIGH: (RuleState.PROBATION, Decimal("0.5")),
        RegimeBucket.UP_NORMAL: (RuleState.PROBATION, Decimal("0.5")),
        RegimeBucket.RANGE_HIGH: (RuleState.THROTTLED, Decimal("0.5")),
        RegimeBucket.RANGE_NORMAL: (RuleState.OFF, Decimal(0)),
        RegimeBucket.DOWN_HIGH: (RuleState.RETIRED, Decimal(0)),
    }
    original_regimes = {row.cell: row.m_regime for row in manifest.cells}
    for row in result.cells:
        if row.cell.lineage_id == parent.lineage_id:
            assert isinstance(row.cell.regime_bucket, RegimeBucket)
            assert (row.state, row.m_state) == expected[row.cell.regime_bucket]
        else:
            assert row.state is RuleState.ACTIVE
            assert row.m_state == Decimal(1)
        assert row.m_regime == original_regimes[row.cell]
    assert result.adapt_set_id == identity
    assert result.parent_ads_id == manifest.adapt_set_id
    assert result.release_id == selected.release_id
    assert result.created_utc_ns == 123
    for name in (
        "change_ids",
        "m_exec",
        "symbol_throttles",
        "brain_weights_ref",
        "brain_calibration_ref",
        "routing_ref",
        "cost_model_version",
    ):
        assert getattr(result, name) == getattr(manifest, name)
    assert (
        next(row for row in manifest.cells if row.cell.regime_bucket is RegimeBucket.UP_HIGH).state
        is RuleState.ACTIVE
    )
    assert (
        next(
            row for row in manifest.champions if row.lineage_id == parent.lineage_id
        ).rule_version_id
        == parent.rule_version_id
    )


def test_research_adaptation_identity_uses_original_source_and_study_candidate_coordinates() -> (
    None
):
    manifest, parent, selected, source, study_id, candidate_id = adaptation_inputs()
    identity = research_adaptation_id(
        source=source,
        parent_manifest=manifest,
        parent_version=parent,
        selected_version=selected,
        study_id=study_id,
        candidate_id=candidate_id,
    )
    another_study = research_adaptation_id(
        source=source,
        parent_manifest=manifest,
        parent_version=parent,
        selected_version=selected,
        study_id="synthetic-other-original-study",
        candidate_id=candidate_id,
    )
    another_candidate = research_adaptation_id(
        source=source,
        parent_manifest=manifest,
        parent_version=parent,
        selected_version=selected,
        study_id=study_id,
        candidate_id="synthetic-other-original-candidate",
    )

    assert len({identity, another_study, another_candidate}) == 3
    assert identity == research_adaptation_id(
        source=source,
        parent_manifest=manifest,
        parent_version=parent,
        selected_version=selected,
        study_id=study_id,
        candidate_id=candidate_id,
    )


def test_research_adaptation_cannot_overwrite_a_different_actual_incumbent() -> None:
    manifest, parent, selected, source, study_id, candidate_id = adaptation_inputs()
    identity = research_adaptation_id(
        source=source,
        parent_manifest=manifest,
        parent_version=parent,
        selected_version=selected,
        study_id=study_id,
        candidate_id=candidate_id,
    )
    successor = select_research_adaptation(
        manifest,
        parent,
        selected,
        adapt_set_id=identity,
        release_id=selected.release_id,
        created_utc_ns=123,
    )
    next_identity = research_adaptation_id(
        source=source,
        parent_manifest=successor,
        parent_version=parent,
        selected_version=selected,
        study_id=study_id,
        candidate_id=candidate_id,
    )

    with pytest.raises(ValueError, match="actual incumbent lineage"):
        select_research_adaptation(
            successor,
            parent,
            selected,
            adapt_set_id=next_identity,
            release_id=selected.release_id,
            created_utc_ns=123,
        )


def test_existing_status_quo_version_is_not_reissued_as_a_new_research_adaptation() -> None:
    manifest, parent, _selected, source, study_id, candidate_id = adaptation_inputs()
    identity = research_adaptation_id(
        source=source,
        parent_manifest=manifest,
        parent_version=parent,
        selected_version=parent,
        study_id=study_id,
        candidate_id=candidate_id,
    )

    with pytest.raises(ValueError, match="actual parent version and lineage"):
        select_research_adaptation(
            manifest,
            parent,
            parent,
            adapt_set_id=identity,
            release_id=parent.release_id,
            created_utc_ns=123,
        )
