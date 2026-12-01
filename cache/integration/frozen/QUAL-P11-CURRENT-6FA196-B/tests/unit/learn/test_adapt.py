"""LE2 closed manifest golden, candidate transitions and adversarial admission boundaries."""

from decimal import Decimal, localcontext
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_pack import RegimeBucket
from trader_domain.contract_family import ContractFamily
from trader_domain.learn_adapt import (
    RULE_STATE_TRANSITIONS,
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
TWO = "2" * 26
THREE = "3" * 26
HASH = "a" * 64
FOURTEEN_DAYS_NS = 14 * 86_400_000_000_000
# PLAN C7 m_state per state, restated here rather than read from the product.
FACTORS = {
    RuleState.ACTIVE: D(1),
    RuleState.THROTTLED: D("0.5"),
    RuleState.OFF: D(0),
    RuleState.PROBATION: D("0.5"),
    RuleState.RETIRED: D(0),
}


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
    # A deeper throttle that ends sooner releases the in-force 0.5 early: a learned shortening.
    shorter = SymbolChange(symbol="BTCUSDT", old=D("0.5"), new=D(0), until_ns=999)
    with pytest.raises(ValueError, match="shortened"):
        apply_change(
            current,
            proposal(
                shorter, LearnLayer.SYMBOL_THROTTLE, Direction.TIGHTEN, before_hash=current.digest()
            ),
        )
    # The same deeper throttle that keeps the expiry is no shortening.
    same_end = apply_change(
        current,
        proposal(
            changed(shorter, until_ns=1000),
            LearnLayer.SYMBOL_THROTTLE,
            Direction.TIGHTEN,
            before_hash=current.digest(),
        ),
    )
    assert same_end.manifest.symbol_throttles == (
        SymbolThrottle(symbol="BTCUSDT", m=D(0), until_ns=1000),
    )


def test_a_stored_factor_one_entry_is_no_throttle_and_cannot_be_shortened() -> None:
    # manifest() lists BTCUSDT at m = 1 until 1000: nothing is restricted, so a 0.5 throttle
    # that ends at 500 is a plain addition, not a shortened throttle.
    add = SymbolChange(symbol="BTCUSDT", old=D(1), new=D("0.5"), until_ns=500)
    result = apply_change(manifest(), proposal(add, LearnLayer.SYMBOL_THROTTLE, Direction.TIGHTEN))
    assert result.manifest.symbol_throttles == (
        SymbolThrottle(symbol="BTCUSDT", m=D("0.5"), until_ns=500),
    )


@pytest.mark.parametrize("until", [10, 10 + FOURTEEN_DAYS_NS + 1])
def test_symbol_throttle_has_a_real_bounded_expiry(until: int) -> None:
    # ETHUSDT is not listed, so no shortening rule can answer for the expiry bound.
    p = proposal(
        SymbolChange(symbol="ETHUSDT", old=D(1), new=D(0), until_ns=until),
        LearnLayer.SYMBOL_THROTTLE,
        Direction.TIGHTEN,
    )
    with pytest.raises(ValueError, match="14 days"):
        apply_change(manifest(), p)


def test_a_symbol_throttle_of_exactly_fourteen_days_is_allowed() -> None:
    p = proposal(
        SymbolChange(symbol="ETHUSDT", old=D(1), new=D(0), until_ns=10 + FOURTEEN_DAYS_NS),
        LearnLayer.SYMBOL_THROTTLE,
        Direction.TIGHTEN,
    )
    result = apply_change(manifest(), p)
    assert result.manifest.symbol_throttles[1] == SymbolThrottle(
        symbol="ETHUSDT", m=D(0), until_ns=10 + FOURTEEN_DAYS_NS
    )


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


# PLAN 5.4, restated from the plan text (not from the product table): from, to, direction.
PLAN_5_4 = (
    (RuleState.ACTIVE, RuleState.THROTTLED, Direction.TIGHTEN),
    (RuleState.ACTIVE, RuleState.OFF, Direction.TIGHTEN),
    (RuleState.ACTIVE, RuleState.RETIRED, Direction.TIGHTEN),
    (RuleState.THROTTLED, RuleState.ACTIVE, Direction.LOOSEN),
    (RuleState.THROTTLED, RuleState.OFF, Direction.TIGHTEN),
    (RuleState.THROTTLED, RuleState.RETIRED, Direction.TIGHTEN),
    (RuleState.OFF, RuleState.PROBATION, Direction.LOOSEN),
    (RuleState.OFF, RuleState.RETIRED, Direction.TIGHTEN),
    (RuleState.PROBATION, RuleState.ACTIVE, Direction.LOOSEN),
    (RuleState.PROBATION, RuleState.OFF, Direction.TIGHTEN),
    (RuleState.PROBATION, RuleState.RETIRED, Direction.TIGHTEN),
)
NOT_5_4 = tuple(
    (old, new)
    for old in RuleState
    for new in RuleState
    if (old, new) not in {(row[0], row[1]) for row in PLAN_5_4}
)


def in_state(state: RuleState) -> AdaptationSet:
    return changed(
        manifest(),
        cells=(CellBinding(cell=cell(), state=state, m_state=FACTORS[state], m_regime=D(1)),),
    )


def state_move(old: RuleState, new: RuleState) -> CellChange:
    return CellChange(
        cell=cell(),
        field="STATE",
        old=FACTORS[old],
        new=FACTORS[new],
        old_state=old,
        new_state=new,
    )


@pytest.mark.parametrize(("old", "new", "direction"), PLAN_5_4)
def test_every_plan_5_4_transition_applies_with_its_direction(
    old: RuleState, new: RuleState, direction: Direction
) -> None:
    current = in_state(old)
    payload = state_move(old, new)
    assert classify_change(payload) is direction
    p = proposal(payload, LearnLayer.RULE_STATE, direction, before_hash=current.digest())
    if direction is Direction.TIGHTEN:
        # Reduce fast: no gate and not delayed under HOLD (same-factor OFF->RETIRED included).
        result = apply_change(current, changed(p, freeze=FreezeMode.HOLD))
    else:
        with pytest.raises(ValueError, match="gate reference"):
            apply_change(current, p)
        with pytest.raises(ValueError, match="freeze"):
            apply_change(current, changed(p, gate_verdict_ref="gate", freeze=FreezeMode.HOLD))
        result = apply_change(current, changed(p, gate_verdict_ref="gate"))
    assert result.manifest.cells[0].state is new
    assert result.manifest.cells[0].m_state == FACTORS[new]
    assert result.record.direction is direction


@pytest.mark.parametrize(("old", "new"), NOT_5_4)
def test_a_move_outside_plan_5_4_is_loosen_and_refused_even_with_a_gate(
    old: RuleState, new: RuleState
) -> None:
    # Covers OFF->THROTTLED and OFF->ACTIVE (OFF recovers only to PROBATION, C14), any RETIRED
    # resurrection, and the no-op X->X: none is a 5.4 row.
    current = in_state(old)
    payload = state_move(old, new)
    assert classify_change(payload) is Direction.LOOSEN
    p = proposal(
        payload,
        LearnLayer.RULE_STATE,
        Direction.LOOSEN,
        before_hash=current.digest(),
        gate_verdict_ref="gate",
    )
    expected = "retired lineages" if old is RuleState.RETIRED else r"PLAN 5\.4 transitions"
    with pytest.raises(ValueError, match=expected):
        apply_change(current, p)


def test_the_transition_table_is_exactly_plan_5_4() -> None:
    assert dict(RULE_STATE_TRANSITIONS) == {(old, new): d for old, new, d in PLAN_5_4}


@pytest.mark.parametrize(
    ("old", "new", "old_state", "new_state"),
    [
        (D(1), D(1), RuleState.ACTIVE, RuleState.THROTTLED),
        (D("0.5"), D("0.5"), RuleState.ACTIVE, RuleState.THROTTLED),
        (D(0), D("0.5"), RuleState.THROTTLED, RuleState.ACTIVE),
    ],
)
def test_a_state_change_carries_the_exact_factors_of_its_states(
    old: Decimal, new: Decimal, old_state: RuleState, new_state: RuleState
) -> None:
    with pytest.raises(ValidationError, match="exact factors"):
        CellChange(
            cell=cell(), field="STATE", old=old, new=new, old_state=old_state, new_state=new_state
        )


@pytest.mark.parametrize(
    ("field", "old_state", "new_state"),
    [
        ("REGIME", RuleState.ACTIVE, RuleState.ACTIVE),
        ("REGIME", None, RuleState.ACTIVE),
        ("STATE", None, None),
        ("STATE", RuleState.ACTIVE, None),
    ],
)
def test_only_a_state_change_carries_both_states(
    field: str, old_state: RuleState | None, new_state: RuleState | None
) -> None:
    with pytest.raises(ValidationError, match="exact new state"):
        changed(
            state_change(),
            field=field,
            old=D(1),
            new=D(1),
            old_state=old_state,
            new_state=new_state,
        )


def test_a_stale_or_absent_cell_state_is_refused() -> None:
    # Stored PROBATION (0.5) claimed as THROTTLED (also 0.5): the factor agrees, the state not.
    current = in_state(RuleState.PROBATION)
    p = proposal(
        state_move(RuleState.THROTTLED, RuleState.OFF),
        LearnLayer.RULE_STATE,
        Direction.TIGHTEN,
        before_hash=current.digest(),
    )
    with pytest.raises(ValueError, match="old state is stale"):
        apply_change(current, p)
    with pytest.raises(ValueError, match="absent or stale"):
        apply_change(manifest(), changed(p, before_hash=manifest().digest()))
    other = state_move(RuleState.ACTIVE, RuleState.OFF).model_copy(
        update={"cell": changed(cell(), regime_bucket="UNKNOWN")}
    )
    with pytest.raises(ValueError, match="absent or stale"):
        apply_change(manifest(), proposal(other, LearnLayer.RULE_STATE, Direction.TIGHTEN))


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


# --- authority: who may skip the gate, freeze, clocks ------------------------------------------


def human() -> Proposer:
    return Proposer(
        kind="HUMAN",
        provider=None,
        model=None,
        cli_version=None,
        episode_ref=None,
        actor_ref="user",
    )


def ai() -> Proposer:
    return Proposer(
        kind="AI",
        provider=ProviderId.OLLAMA,
        model="observed-model",
        cli_version="1",
        episode_ref="episode",
        actor_ref="brain",
    )


def code() -> Proposer:
    return changed(human(), kind="CODE", actor_ref="learner")


@pytest.mark.parametrize(
    ("who", "kind", "allowed"),
    [
        ("HUMAN", ChangeKind.UNDO, True),
        ("HUMAN", ChangeKind.RESTORE, True),
        ("HUMAN", ChangeKind.EFFECT, False),
        ("HUMAN", ChangeKind.RECOVER, False),
        ("CODE", ChangeKind.UNDO, False),
        ("CODE", ChangeKind.RESTORE, False),
        ("AI", ChangeKind.UNDO, False),
        ("AI", ChangeKind.RESTORE, False),
    ],
)
def test_only_a_human_undo_or_restore_with_confirmation_skips_the_gate(
    who: str, kind: ChangeKind, *, allowed: bool
) -> None:
    # PLAN LE2: "a LOOSEN without a gate verdict ref (except HUMAN undo or restore)".
    proposer = {"HUMAN": human(), "AI": ai(), "CODE": code()}[who]
    current = in_state(RuleState.PROBATION)
    p = proposal(
        state_move(RuleState.PROBATION, RuleState.ACTIVE),
        LearnLayer.RULE_STATE,
        Direction.LOOSEN,
        before_hash=current.digest(),
        proposer=proposer,
        kind=kind,
        human_confirmation_ref="typed-confirmation-record",
    )
    if allowed:
        assert apply_change(current, p).manifest.cells[0].state is RuleState.ACTIVE
    else:
        with pytest.raises(ValueError, match="gate reference"):
            apply_change(current, p)


def test_hold_refuses_a_gated_loosen_as_well_as_a_neutral() -> None:
    current = in_state(RuleState.PROBATION)
    p = proposal(
        state_move(RuleState.PROBATION, RuleState.ACTIVE),
        LearnLayer.RULE_STATE,
        Direction.LOOSEN,
        before_hash=current.digest(),
        gate_verdict_ref="gate",
        freeze=FreezeMode.HOLD,
    )
    with pytest.raises(ValueError, match="freeze state refuses the candidate"):
        apply_change(current, p)


@pytest.mark.parametrize(
    ("created", "updates"),
    [
        (11, {}),
        (0, {"cooldown_until_ns": 9}),
        (0, {"probation_until_ns": 9}),
    ],
    ids=["effect-before-manifest", "cooldown-before-effect", "probation-before-effect"],
)
def test_candidate_clocks_are_ordered(created: int, updates: dict[str, object]) -> None:
    current = changed(manifest(), created_utc_ns=created)
    p = proposal(
        state_change(),
        LearnLayer.RULE_STATE,
        Direction.TIGHTEN,
        before_hash=current.digest(),
        **updates,
    )
    with pytest.raises(ValueError, match="clocks"):
        apply_change(current, p)
    # Equal clocks are ordered: effect at the manifest time, cooldown and probation at the effect.
    same = changed(manifest(), created_utc_ns=10)
    assert (
        apply_change(
            same,
            proposal(
                state_change(),
                LearnLayer.RULE_STATE,
                Direction.TIGHTEN,
                before_hash=same.digest(),
                cooldown_until_ns=10,
                probation_until_ns=10,
            ),
        ).manifest.created_utc_ns
        == 10
    )


# --- regime, execution and reference slots: stale values and step bounds ------------------------


def test_regime_preference_moves_up_at_most_one_level() -> None:
    current = changed(manifest(), cells=(changed(manifest().cells[0], m_regime=D(0)),))
    jump = CellChange(
        cell=cell(), field="REGIME", old=D(0), new=D(1), old_state=None, new_state=None
    )
    p = proposal(
        jump,
        LearnLayer.REGIME_PREFERENCE,
        Direction.LOOSEN,
        before_hash=current.digest(),
        gate_verdict_ref="gate",
    )
    with pytest.raises(ValueError, match="one level"):
        apply_change(current, p)
    step = apply_change(current, changed(p, payload=changed(jump, new=D("0.5"))))
    assert step.manifest.cells[0].m_regime == D("0.5")
    # Down by two levels is a TIGHTEN and has no step cap.
    down = CellChange(
        cell=cell(), field="REGIME", old=D(1), new=D(0), old_state=None, new_state=None
    )
    assert apply_change(
        manifest(), proposal(down, LearnLayer.REGIME_PREFERENCE, Direction.TIGHTEN)
    ).manifest.cells[0].m_regime == D(0)


def test_a_stale_neutral_regime_proposal_cannot_raise_the_stored_factor() -> None:
    # Stored 0.5; a stale "1 -> 1" NEUTRAL would otherwise raise it to 1 with no gate.
    current = changed(manifest(), cells=(changed(manifest().cells[0], m_regime=D("0.5")),))
    stale = CellChange(
        cell=cell(), field="REGIME", old=D(1), new=D(1), old_state=None, new_state=None
    )
    p = proposal(
        stale, LearnLayer.REGIME_PREFERENCE, Direction.NEUTRAL, before_hash=current.digest()
    )
    with pytest.raises(ValueError, match="absent or stale"):
        apply_change(current, p)


def test_a_stale_or_absent_execution_factor_is_refused() -> None:
    current = changed(
        manifest(), m_exec=(ExecBinding(family=cell().family, tercile=1, m=D("0.5")),)
    )
    stale = ExecChange(family=cell().family, tercile=1, old=D(1), new=D(1))
    p = proposal(stale, LearnLayer.COST_MODEL, Direction.NEUTRAL, before_hash=current.digest())
    with pytest.raises(ValueError, match="absent or stale"):
        apply_change(current, p)
    absent = ExecChange(family=cell().family, tercile=2, old=D(1), new=D("0.5"))
    with pytest.raises(ValueError, match="absent or stale"):
        apply_change(manifest(), proposal(absent, LearnLayer.COST_MODEL, Direction.TIGHTEN))
    raised = apply_change(
        current,
        proposal(
            changed(stale, old=D("0.5")),
            LearnLayer.COST_MODEL,
            Direction.LOOSEN,
            before_hash=current.digest(),
            gate_verdict_ref="gate",
        ),
    )
    assert raised.manifest.m_exec[0].m == D(1)


@pytest.mark.parametrize(
    ("slot", "field"),
    [
        ("WEIGHTS", "brain_weights_ref"),
        ("CALIBRATION", "brain_calibration_ref"),
        ("ROUTING", "routing_ref"),
        ("COST", "cost_model_version"),
    ],
)
def test_reference_slots_bind_their_exact_old_value(slot: str, field: str) -> None:
    old = getattr(manifest(), field)
    new = {"WEIGHTS": "ws_" + OTHER, "CALIBRATION": "cs_" + OTHER}.get(slot, "next-ref")
    layer = {
        "WEIGHTS": LearnLayer.BRAIN_WEIGHT,
        "CALIBRATION": LearnLayer.BRAIN_CALIBRATION,
        "ROUTING": LearnLayer.ROUTING,
        "COST": LearnLayer.COST_MODEL,
    }[slot]
    payload = RefChange.model_validate({"slot": slot, "lineage_id": None, "old": old, "new": new})
    direction = classify_change(payload)
    assert direction is (Direction.NEUTRAL if slot in ("WEIGHTS", "ROUTING") else Direction.LOOSEN)
    p = proposal(payload, layer, direction, gate_verdict_ref="gate")
    assert getattr(apply_change(manifest(), p).manifest, field) == new
    with pytest.raises(ValueError, match="stale"):
        apply_change(manifest(), changed(p, payload=changed(payload, old="stale-ref")))


@pytest.mark.parametrize(
    ("slot", "lineage"), [("CHAMPION", None), ("WEIGHTS", "lineage"), ("ROUTING", "lineage")]
)
def test_only_a_champion_reference_is_lineage_scoped(slot: str, lineage: str | None) -> None:
    with pytest.raises(ValidationError, match="lineage-scoped"):
        RefChange.model_validate({"slot": slot, "lineage_id": lineage, "old": "a", "new": "b"})


# --- parameter steps: exact bounds, identities and directions -----------------------------------


def test_exact_twenty_percent_step_and_exact_fifty_percent_frequency_rise_are_allowed() -> None:
    step = changed(param_change(), old=D(5), new=D(6), predicted_frequency_after=D(15))
    supplied = changed(version(), params=(ParamValue(name="threshold", value=D(5)),))
    p = proposal(step, LearnLayer.RULE_PARAM, Direction.TIGHTEN)
    result = apply_change(manifest(), p, specs=(spec(),), versions=(supplied,))
    assert result.new_rule_version is not None
    assert result.new_rule_version.params == (ParamValue(name="threshold", value=D(6)),)


@pytest.mark.parametrize(
    "updates",
    [
        {"old": D(11), "new": D(12)},
        {"new_rule_version_id": "rv_" + BODY},
        {"new_version_label": "v1.0"},
        {"name": "absent"},
    ],
    ids=["stale-old-value", "same-version-id", "same-version-label", "parameter-not-in-version"],
)
def test_parameter_old_value_and_new_identity_bind_exactly(updates: dict[str, object]) -> None:
    payload = changed(param_change(), **updates)
    specs = (spec(), changed(spec(), name="absent"))
    p = proposal(payload, LearnLayer.RULE_PARAM, classify_change(payload, specs))
    with pytest.raises(ValueError, match="bind exactly"):
        apply_change(manifest(), p, specs=specs, versions=(version(),))


def test_a_one_sided_frequency_prediction_is_incomplete() -> None:
    plain = changed(spec(), frequency_proxy=False)
    payload = changed(param_change(), predicted_frequency_after=None)
    p = proposal(payload, LearnLayer.RULE_PARAM, Direction.TIGHTEN)
    with pytest.raises(ValueError, match="incomplete"):
        apply_change(manifest(), p, specs=(plain,), versions=(version(),))
    both_absent = changed(payload, predicted_frequency_before=None)
    result = apply_change(
        manifest(), changed(p, payload=both_absent), specs=(plain,), versions=(version(),)
    )
    assert result.new_rule_version is not None


def test_spec_and_version_suppliers_have_unique_identities() -> None:
    p = proposal(param_change(), LearnLayer.RULE_PARAM, Direction.TIGHTEN)
    with pytest.raises(ValueError, match="names are unique"):
        apply_change(manifest(), p, specs=(spec(), spec()), versions=(version(),))
    with pytest.raises(ValueError, match="unique identities"):
        apply_change(manifest(), p, specs=(spec(),), versions=(version(), version()))


@pytest.mark.parametrize(
    ("raised", "new", "expected"),
    [
        (Direction.TIGHTEN, D(11), Direction.TIGHTEN),
        (Direction.TIGHTEN, D(9), Direction.LOOSEN),
        (Direction.LOOSEN, D(11), Direction.LOOSEN),
        (Direction.LOOSEN, D(9), Direction.TIGHTEN),
        (Direction.NEUTRAL, D(11), Direction.NEUTRAL),
        (Direction.NEUTRAL, D(9), Direction.NEUTRAL),
        (Direction.TIGHTEN, D(10), Direction.NEUTRAL),
    ],
)
def test_parameter_direction_follows_its_registered_raise_direction(
    raised: Direction, new: Decimal, expected: Direction
) -> None:
    registered = changed(spec(), direction_when_raised=raised)
    assert classify_change(changed(param_change(), new=new), (registered,)) is expected


def test_lowering_a_raise_tighten_parameter_needs_a_gate() -> None:
    payload = changed(param_change(), new=D(9))
    p = proposal(payload, LearnLayer.RULE_PARAM, Direction.LOOSEN)
    with pytest.raises(ValueError, match="gate reference"):
        apply_change(manifest(), p, specs=(spec(),), versions=(version(),))
    with pytest.raises(ValueError, match="computed direction"):
        apply_change(
            manifest(),
            changed(p, declared_direction=Direction.TIGHTEN),
            specs=(spec(),),
            versions=(version(),),
        )


@pytest.mark.parametrize(
    ("updates", "message"),
    [
        ({"direction_when_raised": Direction.MIXED}, "single registered direction"),
        ({"default": D("10.5")}, "grid"),
        ({"default": D(21)}, "grid"),
        ({"lo": D(21), "default": D(21), "hi": D(20)}, "grid"),
    ],
)
def test_param_spec_refuses_mixed_direction_and_off_grid_values(
    updates: dict[str, object], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        changed(spec(), **updates)


@pytest.mark.parametrize(
    ("updates", "message"),
    [
        ({"change_class": "MINOR"}, "names its parent"),
        ({"parent_rule_version_id": "rv_" + BODY}, "cannot parent itself"),
        (
            {
                "params": (
                    ParamValue(name="z", value=D(1)),
                    ParamValue(name="a", value=D(1)),
                )
            },
            "sorted name order",
        ),
        (
            {"params": (ParamValue(name="a", value=D(1)), ParamValue(name="a", value=D(2)))},
            "sorted name order",
        ),
        (
            {"supported_regimes": (RegimeBucket.RANGE_NORMAL, RegimeBucket.RANGE_NORMAL)},
            "occur once",
        ),
    ],
)
def test_rule_version_refuses_unbound_or_repeated_identities(
    updates: dict[str, object], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        changed(version(), **updates)


# --- manifest invariants -------------------------------------------------------------------------


def _other_cell() -> CellBinding:
    return CellBinding(
        cell=changed(cell(), lineage_id="other"),
        state=RuleState.ACTIVE,
        m_state=D(1),
        m_regime=D(1),
    )


@pytest.mark.parametrize(
    ("updates", "message"),
    [
        (
            {
                "symbol_throttles": (
                    SymbolThrottle(symbol="BTCUSDT", m=D(1), until_ns=1000),
                    SymbolThrottle(symbol="ADAUSDT", m=D("0.5"), until_ns=1000),
                )
            },
            "canonical key order",
        ),
        ({"cells": (_other_cell(), manifest().cells[0])}, "canonical key order"),
        (
            {
                "champions": (
                    ChampionBinding(lineage_id="z", rule_version_id="rv_" + BODY),
                    ChampionBinding(lineage_id="a", rule_version_id="rv_" + OTHER),
                )
            },
            "canonical key order",
        ),
        (
            {
                "m_exec": (
                    ExecBinding(family=ContractFamily.CRYPTO_PERPETUAL, tercile=2, m=D(1)),
                    ExecBinding(family=ContractFamily.CRYPTO_PERPETUAL, tercile=1, m=D(1)),
                )
            },
            "canonical key order",
        ),
        (
            {
                "challengers": (
                    ChallengerBinding(lineage_id="z", rule_version_ids=("rv_" + TWO,)),
                    ChallengerBinding(lineage_id="a", rule_version_ids=("rv_" + TWO,)),
                )
            },
            "canonical key order",
        ),
        (
            {
                "symbol_throttles": (
                    SymbolThrottle(symbol="BTCUSDT", m=D("0.5"), until_ns=1000),
                    SymbolThrottle(symbol="BTCUSDT", m=D(1), until_ns=1000),
                )
            },
            "distinct",
        ),
        ({"cells": (manifest().cells[0], manifest().cells[0])}, "distinct"),
        (
            {
                "m_exec": (
                    ExecBinding(family=ContractFamily.CRYPTO_PERPETUAL, tercile=1, m=D(1)),
                    ExecBinding(family=ContractFamily.CRYPTO_PERPETUAL, tercile=1, m=D("0.5")),
                )
            },
            "distinct",
        ),
        ({"parent_ads_id": "ads_" + BODY}, "ancestry"),
        ({"change_ids": ("chg_" + BODY, "chg_" + BODY)}, "ancestry"),
    ],
    ids=[
        "unsorted-symbols",
        "unsorted-cells",
        "unsorted-champions",
        "unsorted-exec",
        "unsorted-challengers",
        "duplicate-symbol",
        "duplicate-cell",
        "duplicate-exec",
        "own-parent",
        "repeated-change-id",
    ],
)
def test_manifest_bindings_are_distinct_canonical_and_acyclic(
    updates: dict[str, object], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        changed(manifest(), **updates)


@pytest.mark.parametrize("versions", [(), ("rv_" + THREE, "rv_" + TWO), ("rv_" + TWO, "rv_" + TWO)])
def test_challenger_lists_are_non_empty_sorted_and_distinct(versions: tuple[str, ...]) -> None:
    with pytest.raises(ValidationError, match=r"sorted|at least 1"):
        ChallengerBinding(lineage_id="lineage", rule_version_ids=versions)


def _with_challengers(*bindings: ChallengerBinding) -> tuple[AdaptationSet, RuleVersion]:
    current = changed(manifest(), challengers=bindings)
    promoted = changed(
        version(),
        rule_version_id="rv_" + OTHER,
        version_label="v2.0",
        parent_rule_version_id=version().rule_version_id,
    )
    return current, promoted


def _promote(current: AdaptationSet, promoted: RuleVersion) -> AdaptationSet:
    payload = RefChange(
        slot="CHAMPION",
        lineage_id="lineage",
        old=version().rule_version_id,
        new=promoted.rule_version_id,
    )
    p = proposal(
        payload,
        LearnLayer.STRATEGY_VERSION,
        Direction.LOOSEN,
        before_hash=current.digest(),
        gate_verdict_ref="gate",
    )
    return apply_change(current, p, versions=(version(), promoted)).manifest


def test_a_promoted_challenger_leaves_its_lineage_challenger_list() -> None:
    other = ChallengerBinding(lineage_id="other", rule_version_ids=("rv_" + OTHER,))
    current, promoted = _with_challengers(
        ChallengerBinding(lineage_id="lineage", rule_version_ids=("rv_" + OTHER, "rv_" + TWO)),
        other,
    )
    after = _promote(current, promoted)
    assert after.champions == (
        ChampionBinding(lineage_id="lineage", rule_version_id="rv_" + OTHER),
    )
    # Another lineage's list is data of that lineage and stays as it was.
    assert after.challengers == (
        ChallengerBinding(lineage_id="lineage", rule_version_ids=("rv_" + TWO,)),
        other,
    )
    only, promoted = _with_challengers(
        ChallengerBinding(lineage_id="lineage", rule_version_ids=("rv_" + OTHER,))
    )
    assert _promote(only, promoted).challengers == ()
    untouched, promoted = _with_challengers(
        ChallengerBinding(lineage_id="lineage", rule_version_ids=("rv_" + TWO,))
    )
    assert _promote(untouched, promoted).challengers == untouched.challengers


def test_a_champion_change_names_the_actual_incumbent_and_its_own_lineage() -> None:
    stale = changed(
        version(),
        rule_version_id="rv_" + OTHER,
        version_label="v2.0",
        parent_rule_version_id="rv_" + TWO,
    )
    payload = RefChange(slot="CHAMPION", lineage_id="lineage", old="rv_" + TWO, new="rv_" + OTHER)
    p = proposal(payload, LearnLayer.STRATEGY_VERSION, Direction.LOOSEN, gate_verdict_ref="gate")
    with pytest.raises(ValueError, match="incumbent"):
        apply_change(manifest(), p, versions=(stale,))
    with pytest.raises(ValueError, match="actual lineage versions"):
        apply_change(manifest(), p, versions=())
    with pytest.raises(ValueError, match="unique identities"):
        apply_change(manifest(), p, versions=(stale, stale))
    # A version of lineage "other" cannot be named as lineage "lineage" to replace "other".
    current = changed(
        manifest(),
        champions=(
            ChampionBinding(lineage_id="lineage", rule_version_id="rv_" + BODY),
            ChampionBinding(lineage_id="other", rule_version_id="rv_" + TWO),
        ),
        cells=(manifest().cells[0], _other_cell()),
    )
    foreign = changed(
        version(),
        rule_version_id="rv_" + THREE,
        lineage_id="other",
        version_label="v2.0",
        parent_rule_version_id="rv_" + TWO,
    )
    disguised = RefChange(slot="CHAMPION", lineage_id="lineage", old="rv_" + TWO, new="rv_" + THREE)
    with pytest.raises(ValueError, match="actual lineage versions"):
        apply_change(
            current,
            proposal(
                disguised,
                LearnLayer.STRATEGY_VERSION,
                Direction.LOOSEN,
                before_hash=current.digest(),
                gate_verdict_ref="gate",
            ),
            versions=(foreign,),
        )


# --- closed records of the journal ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("updates", "message"),
    [
        ({"window_start_ns": 5, "window_end_ns": 4}, "window is ordered"),
        ({"cs_lower": D(2), "cs_upper": D(1)}, "bounds are ordered"),
        ({"excluded_counts": (("b", 1), ("a", 1))}, "distinct sorted"),
        ({"excluded_counts": (("a", 1), ("a", 2))}, "distinct sorted"),
    ],
)
def test_evidence_snapshot_refuses_disordered_windows_bounds_and_reasons(
    updates: dict[str, object], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        changed(evidence(), **updates)


@pytest.mark.parametrize(
    ("base", "updates", "message"),
    [
        ("AI", {"provider": None}, "provenance"),
        ("AI", {"episode_ref": None}, "provenance"),
        ("CODE", {"provider": ProviderId.OLLAMA}, "impersonate"),
        ("HUMAN", {"episode_ref": "episode"}, "impersonate"),
    ],
)
def test_proposer_provenance_is_complete_for_ai_and_absent_otherwise(
    base: str, updates: dict[str, object], message: str
) -> None:
    proposer = {"AI": ai(), "CODE": code(), "HUMAN": human()}[base]
    with pytest.raises(ValidationError, match=message):
        changed(proposer, **updates)


def test_classifier_refuses_foreign_register_values_and_payloads() -> None:
    route = RefChange(slot="ROUTING", lineage_id=None, old="routing-1", new="routing-2")
    with pytest.raises(TypeError, match="native Direction"):
        classify_change(route, register={"ROUTING": "NEUTRAL"})  # type: ignore[dict-item]
    with pytest.raises(TypeError, match="admitted native type"):
        classify_change(object())  # type: ignore[arg-type]


def test_multiplier_query_cannot_borrow_another_familys_execution_factor() -> None:
    current = changed(
        manifest(),
        m_exec=(
            ExecBinding(family=ContractFamily.CRYPTO_PERPETUAL, tercile=1, m=D("0.5")),
            ExecBinding(family=ContractFamily.QUARTERLY_DELIVERY, tercile=1, m=D(1)),
        ),
    )
    with pytest.raises(ValueError, match="actual contract family"):
        m_learn_of(current, cell(), "BTCUSDT", ContractFamily.QUARTERLY_DELIVERY, 1, now_ns=1)
    assert m_learn_of(current, cell(), "BTCUSDT", cell().family, 1, now_ns=1) == D("0.5")


def test_manifest_view_needs_a_native_book_and_native_lookups() -> None:
    book: object = "PAPER"
    with pytest.raises(TypeError, match="native RiskBook"):
        ManifestView(manifest(), book)  # type: ignore[arg-type]
    view = ManifestView(manifest(), RiskBook.PAPER)
    with pytest.raises(TypeError, match="native lineage and book"):
        view.version("lineage", "PAPER")  # type: ignore[arg-type]
    assert view.state(changed(cell(), regime_bucket="UNKNOWN")) is None
