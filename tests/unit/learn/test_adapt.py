"""LE2 closed manifest golden, candidate transitions and adversarial admission boundaries."""

from decimal import Decimal, localcontext
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from trader_domain.brain_pack import RegimeBucket
from trader_domain.contract_family import ContractFamily
from trader_domain.learn_adapt import (
    AdaptationSet,
    CellBinding,
    CellChange,
    CellKey,
    ChallengerBinding,
    ChampionBinding,
    EvidenceSnapshot,
    ExecBinding,
    ExecChange,
    ParamChange,
    ParamSpec,
    ParamValue,
    Proposal,
    Proposer,
    RefChange,
    RuleState,
    RuleVersion,
    SymbolChange,
    SymbolThrottle,
    VersionResults,
    apply_change,
    classify_change,
    m_learn_of,
)
from trader_domain.learn_view import AdaptView, ManifestView
from trader_domain.learn_vocab import ChangeKind, Direction, FreezeMode, LearnLayer, ReasonCode
from trader_domain.risk_intent import RiskBook

D = Decimal
BODY = "0" * 26
OTHER = "1" * 26
HASH = "a" * 64


def changed[T: BaseModel](model: T, **values: object) -> T:
    return type(model).model_validate(model.model_copy(update=values))


def cell() -> CellKey:
    return CellKey(
        lineage_id="lineage",
        family=ContractFamily.CRYPTO_PERPETUAL,
        regime_bucket=RegimeBucket.RANGE_NORMAL,
    )


def manifest() -> AdaptationSet:
    return AdaptationSet(
        adapt_set_id="ads_" + BODY,
        release_id="release-observed",
        parent_ads_id=None,
        champions=(ChampionBinding(lineage_id="lineage", rule_version_id="rv_" + BODY),),
        challengers=(),
        cells=(CellBinding(cell=cell(), state=RuleState.ACTIVE, m_state=D(1), m_regime=D(1)),),
        m_exec=(ExecBinding(family=cell().family, tercile=1, m=D(1)),),
        symbol_throttles=(SymbolThrottle(symbol="BTCUSDT", m=D(1), until_ns=1000),),
        brain_weights_ref="ws_" + BODY,
        brain_calibration_ref="cs_" + BODY,
        routing_ref="routing-1",
        cost_model_version="cost-1",
        created_utc_ns=0,
        change_ids=(),
    )


def evidence() -> EvidenceSnapshot:
    return EvidenceSnapshot(
        snapshot_id="evs_" + BODY,
        release_id="release-observed",
        n=30,
        n_eff=D(30),
        statistic=None,
        threshold=None,
        e_value=None,
        alpha_j=None,
        j=None,
        cs_lower=None,
        cs_upper=None,
        concentration_report_ref=None,
        excluded_counts=(),
        window_start_ns=0,
        window_end_ns=1,
    )


def proposal(payload: Any, layer: LearnLayer, direction: Direction, **updates: object) -> Proposal:
    base = Proposal(
        proposal_id="prp_" + BODY,
        release_id="release-observed",
        before_hash=manifest().digest(),
        layer=layer,
        payload=payload,
        declared_direction=direction,
        kind=ChangeKind.EFFECT,
        reason_code=ReasonCode.DECAY_THROTTLE,
        evidence=evidence(),
        proposer=Proposer(
            kind="CODE",
            provider=None,
            model=None,
            cli_version=None,
            episode_ref=None,
            actor_ref="learner",
        ),
        gate_verdict_ref=None,
        human_confirmation_ref=None,
        approver_ref="core-must-admit",
        effect_ns=10,
        cooldown_until_ns=11,
        probation_until_ns=11,
        armed_trigger_refs=(),
        freeze=FreezeMode.OFF,
        policy_hash=HASH,
    )
    return changed(base, **updates)


def state_change() -> CellChange:
    return CellChange(
        cell=cell(),
        field="STATE",
        old=D(1),
        new=D("0.5"),
        old_state=RuleState.ACTIVE,
        new_state=RuleState.THROTTLED,
    )


def spec() -> ParamSpec:
    return ParamSpec(
        name="threshold",
        lo=D(1),
        hi=D(20),
        grid_step=D(1),
        default=D(10),
        direction_when_raised=Direction.TIGHTEN,
        frequency_proxy=True,
    )


def version() -> RuleVersion:
    return RuleVersion(
        rule_version_id="rv_" + BODY,
        version_label="v1.0",
        release_id="release-observed",
        lineage_id="lineage",
        parent_rule_version_id=None,
        change_class="MAJOR",
        params=(ParamValue(name="threshold", value=D(10)),),
        spec_hash=HASH,
        objective_ref="objective",
        setup_ref="setup",
        universe_ref="universe",
        hypothesis_ref="hypothesis",
        risk_plan_ref="risk",
        invalidation_ref="invalidation",
        created_utc_ns=0,
        evidence_refs=(),
        change_reason=ReasonCode.STRATEGY_PROMOTED,
        change_refs=(),
        created_by_ref="creator",
        results=VersionResults(
            backtest_result_ref=None,
            out_of_sample_result_ref=None,
            paper_result_ref=None,
            shadow_result_ref=None,
            live_result_ref=None,
        ),
        risk_characteristics_ref=None,
        supported_regimes=(RegimeBucket.RANGE_NORMAL,),
        known_weakness_refs=(),
        stage_record_refs=(),
    )


def param_change() -> ParamChange:
    return ParamChange(
        rule_version_id="rv_" + BODY,
        new_rule_version_id="rv_" + OTHER,
        new_version_label="v1.1",
        name="threshold",
        old=D(10),
        new=D(11),
        predicted_frequency_before=D(10),
        predicted_frequency_after=D(10),
    )


def test_manifest_exact_golden_field_list_and_independent_digest() -> None:
    assert tuple(AdaptationSet.model_fields) == (
        "schema_version",
        "adapt_set_id",
        "release_id",
        "parent_ads_id",
        "champions",
        "challengers",
        "cells",
        "m_exec",
        "symbol_throttles",
        "brain_weights_ref",
        "brain_calibration_ref",
        "routing_ref",
        "cost_model_version",
        "created_utc_ns",
        "change_ids",
    )
    assert manifest().digest() == "a15dc0d0fb55abace8e538b93ebc817c428f5f2953da7c662ed8ab8b72982eeb"
    assert AdaptationSet.from_bytes(manifest().canonical_bytes()) == manifest()


def test_tighten_candidate_journal_bindings_and_input_immutability() -> None:
    before = manifest()
    original = before.canonical_bytes()
    p = proposal(state_change(), LearnLayer.RULE_STATE, Direction.TIGHTEN)
    result = apply_change(before, p)
    assert before.canonical_bytes() == original
    assert result.manifest.cells[0].m_state == D("0.5")
    assert result.record.before_hash == before.digest()
    assert result.record.after_hash == result.manifest.digest()
    assert result.record.change_id == result.manifest.change_ids[-1]
    assert result.record.stage == "CANDIDATE"
    assert result.manifest.parent_ads_id == before.adapt_set_id
    assert apply_change(before, p) == result


@pytest.mark.parametrize("mode", [None, FreezeMode.FULL, FreezeMode.REVERT_TO_BASELINE])
def test_unreadable_full_and_restore_freeze_refuse_changes(mode: FreezeMode | None) -> None:
    with pytest.raises(ValueError, match="freeze state refuses the candidate"):
        apply_change(
            manifest(),
            proposal(state_change(), LearnLayer.RULE_STATE, Direction.TIGHTEN, freeze=mode),
        )


def test_hold_allows_tighten_but_blocks_neutral() -> None:
    assert apply_change(
        manifest(),
        proposal(state_change(), LearnLayer.RULE_STATE, Direction.TIGHTEN, freeze=FreezeMode.HOLD),
    ).manifest.cells[0].m_state == D("0.5")
    route = RefChange(slot="ROUTING", lineage_id=None, old="routing-1", new="routing-2")
    with pytest.raises(ValueError, match="freeze state refuses the candidate"):
        apply_change(
            manifest(),
            proposal(route, LearnLayer.ROUTING, Direction.NEUTRAL, freeze=FreezeMode.HOLD),
        )


@pytest.mark.parametrize(
    "updates",
    [
        {"before_hash": "b" * 64},
        {"release_id": "other-release"},
        {
            "effect_ns": 0,
            "cooldown_until_ns": 0,
            "probation_until_ns": 0,
            "evidence": evidence().model_copy(update={"release_id": "different"}),
        },
    ],
)
def test_before_and_release_bindings_are_not_shape_only(updates: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="manifest and release"):
        apply_change(
            manifest(),
            proposal(state_change(), LearnLayer.RULE_STATE, Direction.TIGHTEN, **updates),
        )


@pytest.mark.parametrize(
    "layer",
    [
        LearnLayer.WORKING_LIMITS,
        LearnLayer.CHARTER_ADDITIONS,
        LearnLayer.STRATEGY_AUTHORING,
        LearnLayer.ROUTING,
    ],
)
def test_missing_or_mismatched_capabilities_are_explicitly_refused(layer: LearnLayer) -> None:
    with pytest.raises(ValueError, match="capability"):
        apply_change(manifest(), proposal(state_change(), layer, Direction.TIGHTEN))


def test_declared_direction_cannot_disguise_a_loosen() -> None:
    current = changed(
        manifest(),
        cells=(changed(manifest().cells[0], state=RuleState.PROBATION, m_state=D("0.5")),),
    )
    payload = CellChange(
        cell=cell(),
        field="STATE",
        old=D("0.5"),
        new=D(1),
        old_state=RuleState.PROBATION,
        new_state=RuleState.ACTIVE,
    )
    p = proposal(payload, LearnLayer.RULE_STATE, Direction.TIGHTEN, before_hash=current.digest())
    with pytest.raises(ValueError, match="computed direction"):
        apply_change(current, p)
    with pytest.raises(ValueError, match="gate reference"):
        apply_change(current, changed(p, declared_direction=Direction.LOOSEN))
    candidate = apply_change(
        current,
        changed(
            p, declared_direction=Direction.LOOSEN, gate_verdict_ref="untrusted-reference-shape"
        ),
    )
    assert candidate.record.stage == "CANDIDATE"  # Core must verify the actual gate before effect.


def test_human_undo_exception_requires_explicit_confirmation_but_is_only_a_candidate() -> None:
    current = changed(
        manifest(),
        cells=(changed(manifest().cells[0], state=RuleState.PROBATION, m_state=D("0.5")),),
    )
    payload = CellChange(
        cell=cell(),
        field="STATE",
        old=D("0.5"),
        new=D(1),
        old_state=RuleState.PROBATION,
        new_state=RuleState.ACTIVE,
    )
    human = Proposer(
        kind="HUMAN",
        provider=None,
        model=None,
        cli_version=None,
        episode_ref=None,
        actor_ref="user",
    )
    p = proposal(
        payload,
        LearnLayer.RULE_STATE,
        Direction.LOOSEN,
        before_hash=current.digest(),
        proposer=human,
        kind=ChangeKind.UNDO,
    )
    with pytest.raises(ValueError, match="gate reference"):
        apply_change(current, p)
    assert (
        apply_change(
            current, changed(p, human_confirmation_ref="typed-confirmation-record")
        ).record.stage
        == "CANDIDATE"
    )


def test_symbol_downward_only_including_time_extension_and_human_restore() -> None:
    down = SymbolChange(symbol="BTCUSDT", old=D(1), new=D("0.5"), until_ns=1001)
    assert apply_change(
        manifest(), proposal(down, LearnLayer.SYMBOL_THROTTLE, Direction.TIGHTEN)
    ).manifest.symbol_throttles[0].m == D("0.5")
    current = changed(
        manifest(), symbol_throttles=(SymbolThrottle(symbol="BTCUSDT", m=D("0.5"), until_ns=1000),)
    )
    up = changed(down, old=D("0.5"), new=D(1))
    with pytest.raises(ValueError, match="per-symbol"):
        apply_change(
            current,
            proposal(
                up,
                LearnLayer.SYMBOL_THROTTLE,
                Direction.LOOSEN,
                before_hash=current.digest(),
                gate_verdict_ref="gate",
            ),
        )
    shorter = changed(down, until_ns=999)
    with pytest.raises(ValueError, match="shortened"):
        apply_change(manifest(), proposal(shorter, LearnLayer.SYMBOL_THROTTLE, Direction.TIGHTEN))


@pytest.mark.parametrize("until", [10, 10 + 14 * 86400 * 1000000000 + 1])
def test_symbol_throttle_has_a_real_bounded_expiry(until: int) -> None:
    p = proposal(
        SymbolChange(symbol="BTCUSDT", old=D(1), new=D(0), until_ns=until),
        LearnLayer.SYMBOL_THROTTLE,
        Direction.TIGHTEN,
    )
    with pytest.raises(ValueError, match=r"14 days|shortened"):
        apply_change(manifest(), p)


def test_symbol_throttle_is_added_for_an_unlisted_symbol_in_canonical_order() -> None:
    # PLAN3.1 L7: TIGHTEN "add". The first throttle of a symbol is an addition, old factor one.
    add = SymbolChange(symbol="ADAUSDT", old=D(1), new=D(0), until_ns=500)
    result = apply_change(
        manifest(),
        proposal(add, LearnLayer.SYMBOL_THROTTLE, Direction.TIGHTEN, freeze=FreezeMode.HOLD),
    )
    assert tuple(x.symbol for x in result.manifest.symbol_throttles) == ("ADAUSDT", "BTCUSDT")
    assert result.manifest.symbol_throttles[0] == SymbolThrottle(
        symbol="ADAUSDT", m=D(0), until_ns=500
    )
    assert m_learn_of(result.manifest, cell(), "ADAUSDT", cell().family, 1, now_ns=499) == 0
    assert m_learn_of(result.manifest, cell(), "ADAUSDT", cell().family, 1, now_ns=500) == 1
    with pytest.raises(ValueError, match="stale"):
        apply_change(
            manifest(),
            proposal(changed(add, old=D("0.5")), LearnLayer.SYMBOL_THROTTLE, Direction.TIGHTEN),
        )
    with pytest.raises(ValueError, match="adding a throttle"):
        apply_change(
            manifest(),
            proposal(changed(add, new=D(1)), LearnLayer.SYMBOL_THROTTLE, Direction.NEUTRAL),
        )


def test_an_expired_symbol_throttle_is_factor_one_and_a_new_one_is_a_tighten() -> None:
    expired = changed(
        manifest(), symbol_throttles=(SymbolThrottle(symbol="BTCUSDT", m=D("0.5"), until_ns=5),)
    )
    # Effect at 10 is after the expiry at 5: the in-force factor is one, not the stored 0.5.
    stale = SymbolChange(symbol="BTCUSDT", old=D("0.5"), new=D("0.5"), until_ns=20)
    with pytest.raises(ValueError, match="stale"):
        apply_change(
            expired,
            proposal(
                stale, LearnLayer.SYMBOL_THROTTLE, Direction.NEUTRAL, before_hash=expired.digest()
            ),
        )
    again = changed(stale, old=D(1))
    result = apply_change(
        expired,
        proposal(
            again,
            LearnLayer.SYMBOL_THROTTLE,
            Direction.TIGHTEN,
            before_hash=expired.digest(),
            freeze=FreezeMode.HOLD,
        ),
    )
    assert result.manifest.symbol_throttles == (
        SymbolThrottle(symbol="BTCUSDT", m=D("0.5"), until_ns=20),
    )


def test_parameter_step_creates_a_distinct_version_and_half_size_probation() -> None:
    p = proposal(param_change(), LearnLayer.RULE_PARAM, Direction.TIGHTEN)
    result = apply_change(manifest(), p, specs=(spec(),), versions=(version(),))
    assert result.new_rule_version is not None
    assert result.new_rule_version.params[0].value == D(11)
    assert result.new_rule_version.parent_rule_version_id == version().rule_version_id
    assert result.manifest.champions[0].rule_version_id == result.new_rule_version.rule_version_id
    assert result.manifest.cells[0].state is RuleState.PROBATION
    assert result.manifest.cells[0].m_state == D("0.5")
    assert version().params[0].value == D(10)


@pytest.mark.parametrize(
    "updates",
    [
        {"new": D(21)},
        {"new": D("10.5")},
        {"new": D(12)},
        {"old": D(4), "new": D(5)},
        {"predicted_frequency_after": D("15.01")},
        {"predicted_frequency_before": None, "predicted_frequency_after": None},
    ],
)
def test_parameter_bounds_grid_step_relative_and_frequency_caps(updates: dict[str, object]) -> None:
    payload = changed(param_change(), **updates)
    p = proposal(payload, LearnLayer.RULE_PARAM, classify_change(payload, (spec(),)))
    supplied = changed(version(), params=(ParamValue(name="threshold", value=payload.old),))
    with pytest.raises(ValueError, match=r"grid|step|20 percent|frequency"):
        apply_change(manifest(), p, specs=(spec(),), versions=(supplied,))


def test_missing_parameter_register_is_loosen_not_neutral_and_cannot_apply() -> None:
    payload = param_change()
    assert classify_change(payload) is Direction.LOOSEN
    with pytest.raises(ValueError, match="actual version"):
        apply_change(
            manifest(),
            proposal(payload, LearnLayer.RULE_PARAM, Direction.LOOSEN, gate_verdict_ref="gate"),
            versions=(version(),),
        )
    route = RefChange(slot="ROUTING", lineage_id=None, old="routing-1", new="routing-2")
    assert classify_change(route, register={}) is Direction.LOOSEN


@pytest.mark.parametrize(
    ("state", "new", "new_state"),
    [
        (RuleState.OFF, D(1), RuleState.ACTIVE),
        (RuleState.THROTTLED, D(1), RuleState.ACTIVE),
        (RuleState.RETIRED, D("0.5"), RuleState.PROBATION),
    ],
)
def test_recovery_cannot_skip_probation_or_resurrect_a_retired_lineage(
    state: RuleState, new: Decimal, new_state: RuleState
) -> None:
    factor = D(0) if state in (RuleState.OFF, RuleState.RETIRED) else D("0.5")
    current = changed(
        manifest(), cells=(CellBinding(cell=cell(), state=state, m_state=factor, m_regime=D(1)),)
    )
    payload = CellChange(
        cell=cell(), field="STATE", old=factor, new=new, old_state=state, new_state=new_state
    )
    p = proposal(
        payload,
        LearnLayer.RULE_STATE,
        classify_change(payload),
        before_hash=current.digest(),
        gate_verdict_ref="gate",
    )
    with pytest.raises(ValueError, match=r"PROBATION|retired"):
        apply_change(current, p)


def test_same_factor_recovery_is_still_loosen_and_needs_gate() -> None:
    payload = CellChange(
        cell=cell(),
        field="STATE",
        old=D("0.5"),
        new=D("0.5"),
        old_state=RuleState.THROTTLED,
        new_state=RuleState.PROBATION,
    )
    assert classify_change(payload) is Direction.LOOSEN


@pytest.mark.parametrize("value", [D(0), D("0.75")])
def test_execution_factor_refuses_zero_and_off_grid_values(value: Decimal) -> None:
    payload = ExecChange(family=cell().family, tercile=1, old=D(1), new=value)
    with pytest.raises(ValueError, match="execution factor"):
        apply_change(manifest(), proposal(payload, LearnLayer.COST_MODEL, Direction.TIGHTEN))


def test_execution_factor_refuses_above_one_at_the_record_boundary() -> None:
    with pytest.raises(ValidationError):
        ExecBinding(family=cell().family, tercile=1, m=D("1.01"))


@pytest.mark.parametrize(
    "build",
    [
        lambda: CellChange(
            cell=cell(), field="REGIME", old=D(1), new=D("1.5"), old_state=None, new_state=None
        ),
        lambda: ExecChange(family=cell().family, tercile=1, old=D(1), new=D("1.5")),
        lambda: SymbolChange(symbol="BTCUSDT", old=D(1), new=D("1.5"), until_ns=11),
        lambda: SymbolChange(symbol="BTCUSDT", old=D("1.01"), new=D(1), until_ns=11),
    ],
)
def test_change_payloads_refuse_any_factor_above_the_class_c_ceiling_of_one(
    build: Any,
) -> None:
    # inv.learn.m_ceiling = 1: a payload cannot even carry a multiplier above one.
    with pytest.raises(ValidationError):
        build()


@pytest.mark.parametrize(
    "build",
    [
        lambda: CellBinding(cell=cell(), state=RuleState.ACTIVE, m_state=D(1), m_regime=D("0.25")),
        lambda: CellBinding(cell=cell(), state=RuleState.ACTIVE, m_state=D(1), m_regime=D("0.75")),
        lambda: CellBinding(cell=cell(), state=RuleState.ACTIVE, m_state=D("0.5"), m_regime=D(1)),
        lambda: SymbolThrottle(symbol="BTCUSDT", m=D("0.25"), until_ns=1),
    ],
)
def test_bound_factors_take_only_their_discrete_values(build: Any) -> None:
    with pytest.raises(ValidationError, match=r"discrete|factor"):
        build()


def test_adapt_view_book_scope_missing_factors_and_expiry() -> None:
    current = changed(
        manifest(),
        cells=(
            changed(
                manifest().cells[0], state=RuleState.PROBATION, m_state=D("0.5"), m_regime=D("0.5")
            ),
        ),
        m_exec=(ExecBinding(family=cell().family, tercile=1, m=D("0.5")),),
        symbol_throttles=(SymbolThrottle(symbol="BTCUSDT", m=D("0.5"), until_ns=1000),),
    )
    view: AdaptView = ManifestView(current, RiskBook.PAPER)
    with localcontext() as context:
        context.prec = 1
        assert view.multiplier(cell(), "BTCUSDT", cell().family, 1, now_ns=999) == D("0.0625")
    assert view.multiplier(cell(), "BTCUSDT", cell().family, 1, now_ns=1000) == D("0.125")
    # The L7 map lists throttles only: an unlisted symbol carries no throttle, not UNKNOWN.
    assert view.multiplier(cell(), "ETHUSDT", cell().family, 1, now_ns=999) == D("0.125")
    assert view.version("lineage", RiskBook.LIVE) is None
    assert view.version("lineage", RiskBook.PAPER) == "rv_" + BODY
    assert view.state(cell()) == current.cells[0]
    assert (
        m_learn_of(changed(current, m_exec=()), cell(), "BTCUSDT", cell().family, 1, now_ns=1)
        is None
    )


@pytest.mark.parametrize("corruption", [1.0, "1", True, D("NaN"), D("1e1000000")])
def test_native_manifest_tamper_is_revalidated_not_rounded_or_coerced(corruption: Any) -> None:
    current = manifest()
    corrupt = current.cells[0].model_copy(update={"m_regime": corruption})
    with pytest.raises((TypeError, ValueError)):
        m_learn_of(
            current.model_copy(update={"cells": (corrupt,)}),
            cell(),
            "BTCUSDT",
            cell().family,
            1,
            now_ns=1,
        )


def test_closed_manifest_has_no_generic_config_or_hard_limit_slot() -> None:
    for field in ("risk.limits.per_trade_fraction", "bench", "config", "working_limits", "balance"):
        with pytest.raises(ValidationError):
            AdaptationSet.model_validate({**manifest().model_dump(mode="python"), field: D(100)})
    with pytest.raises(ValueError, match="own challenger"):
        changed(
            manifest(),
            challengers=(
                ChallengerBinding(lineage_id="lineage", rule_version_ids=("rv_" + BODY,)),
            ),
        )


def test_rule_version_records_the_m36_fields_without_an_invented_stage_gate() -> None:
    required = {
        "version_label",
        "change_refs",
        "change_reason",
        "results",
        "risk_characteristics_ref",
        "supported_regimes",
        "known_weakness_refs",
        "stage_record_refs",
        "release_id",
    }
    assert required <= set(RuleVersion.model_fields)
    assert tuple(VersionResults.model_fields) == (
        "backtest_result_ref",
        "out_of_sample_result_ref",
        "paper_result_ref",
        "shadow_result_ref",
        "live_result_ref",
    )
    assert RuleVersion.from_bytes(version().canonical_bytes()) == version()
    assert all(value is None for value in version().results.model_dump().values())


def test_new_rule_version_does_not_inherit_parent_result_qualifications() -> None:
    parent = changed(
        version(),
        results=VersionResults(
            backtest_result_ref="job-backtest",
            out_of_sample_result_ref="job-oos",
            paper_result_ref="paper-result",
            shadow_result_ref="shadow-result",
            live_result_ref="live-result",
        ),
        risk_characteristics_ref="computed-risk",
        evidence_refs=("parent-evidence",),
        stage_record_refs=("parent-stage",),
        known_weakness_refs=("retained-weakness",),
    )
    p = proposal(param_change(), LearnLayer.RULE_PARAM, Direction.TIGHTEN)
    candidate = apply_change(manifest(), p, specs=(spec(),), versions=(parent,))
    child = candidate.new_rule_version
    assert child is not None
    assert child.version_label == "v1.1"
    assert child.created_utc_ns == p.effect_ns
    assert child.created_by_ref == p.proposer.actor_ref
    assert child.change_refs == (p.proposal_id,)
    assert child.evidence_refs == (p.evidence.snapshot_id,)
    assert all(value is None for value in child.results.model_dump().values())
    assert child.stage_record_refs == ()
    assert child.risk_characteristics_ref is None
    assert child.known_weakness_refs == parent.known_weakness_refs
    assert parent.results.live_result_ref == "live-result"


@pytest.mark.parametrize("old_state", [RuleState.OFF, RuleState.THROTTLED])
def test_parameter_version_does_not_reenable_disabled_or_throttled_cells(
    old_state: RuleState,
) -> None:
    factor = D(0) if old_state is RuleState.OFF else D("0.5")
    current = changed(
        manifest(),
        cells=(CellBinding(cell=cell(), state=old_state, m_state=factor, m_regime=D(1)),),
    )
    p = proposal(
        param_change(), LearnLayer.RULE_PARAM, Direction.TIGHTEN, before_hash=current.digest()
    )
    candidate = apply_change(current, p, specs=(spec(),), versions=(version(),))
    assert candidate.manifest.cells[0].m_state <= current.cells[0].m_state
    assert candidate.manifest.cells[0].state is old_state


def test_champion_replacement_does_not_reenable_an_off_cell() -> None:
    current = changed(
        manifest(),
        cells=(CellBinding(cell=cell(), state=RuleState.OFF, m_state=D(0), m_regime=D(1)),),
    )
    new_version = changed(
        version(),
        rule_version_id="rv_" + OTHER,
        version_label="v2.0",
        parent_rule_version_id=version().rule_version_id,
    )
    payload = RefChange(
        slot="CHAMPION",
        lineage_id="lineage",
        old=version().rule_version_id,
        new=new_version.rule_version_id,
    )
    p = proposal(
        payload,
        LearnLayer.STRATEGY_VERSION,
        Direction.LOOSEN,
        before_hash=current.digest(),
        gate_verdict_ref="candidate-gate-reference",
    )
    candidate = apply_change(current, p, versions=(version(), new_version))
    assert candidate.manifest.champions[0].rule_version_id == new_version.rule_version_id
    assert candidate.manifest.cells[0].state is RuleState.OFF
    assert candidate.manifest.cells[0].m_state == 0
