"""Reviewer killer tests for surviving LE1/LE2 mutants (scratch only; never committed here).

Each test name starts with the mutant id it kills. Every test passes on a06a5a563 as is.
"""

from dataclasses import replace
from decimal import Decimal, localcontext

import pytest
from pydantic import ValidationError

from tests.unit.learn.test_adapt import (
    BODY,
    OTHER,
    cell,
    changed,
    evidence,
    manifest,
    param_change,
    proposal,
    spec,
    state_change,
    version,
)
from tests.unit.learn.test_records import (
    clean_facts,
    execution,
    policy,
    training_example,
)
from trader_domain.brain_catalog import Role
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import PositionDirection
from trader_domain.learn_adapt import (
    AdaptationSet,
    CellBinding,
    CellChange,
    ChallengerBinding,
    ChampionBinding,
    ExecBinding,
    ExecChange,
    ParamValue,
    Proposer,
    RefChange,
    RuleState,
    RuleVersion,
    SymbolChange,
    SymbolThrottle,
    apply_change,
    classify_change,
    m_learn_of,
)
from trader_domain.learn_records import (
    AutopsyPolicy,
    CauseCode,
    EntryLeg,
    ExactRatio,
    MultiplierRecord,
    Shortfall,
    TrainingOrigin,
    c1_causes,
    shortfall,
)
from trader_domain.learn_seq import CusumState, EbEProcess, ELondBudget, MixtureEta, h_for_arl0
from trader_domain.learn_stats import (
    LEARN_CTX,
    DecayedMoments,
    Observation,
    dersimonian_laird_n0,
    design_effect,
    hac_factor,
    n_eff,
    normal_cdf,
    quantize,
    wilson,
)
from trader_domain.learn_view import ManifestView
from trader_domain.learn_vocab import ChangeKind, Direction, FreezeMode, LearnLayer
from trader_domain.manage_vocab import Truth
from trader_domain.market_quality import VerdictStatus
from trader_domain.regime_v1 import RegimeGroup
from trader_domain.risk_intent import RiskBook

D = Decimal
DAY_NS = 86_400_000_000_000
FOURTEEN_DAYS_NS = 14 * DAY_NS
TWO = "2" * 26
THREE = "3" * 26


def _human() -> Proposer:
    return Proposer(
        kind="HUMAN", provider=None, model=None, cli_version=None, episode_ref=None, actor_ref="u"
    )


def _probation_recovery() -> tuple[AdaptationSet, CellChange]:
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
    return current, payload


# ------------------------------------------------------------------ learn_adapt refusals


def test_a01_code_proposer_cannot_use_the_human_undo_exception() -> None:
    current, payload = _probation_recovery()
    p = proposal(
        payload,
        LearnLayer.RULE_STATE,
        Direction.LOOSEN,
        before_hash=current.digest(),
        kind=ChangeKind.UNDO,
        human_confirmation_ref="typed-confirmation-record",
    )
    with pytest.raises(ValueError, match="gate reference"):
        apply_change(current, p)


def test_a02_human_effect_is_not_an_undo_or_restore_exception() -> None:
    current, payload = _probation_recovery()
    p = proposal(
        payload,
        LearnLayer.RULE_STATE,
        Direction.LOOSEN,
        before_hash=current.digest(),
        proposer=_human(),
        kind=ChangeKind.EFFECT,
        human_confirmation_ref="typed-confirmation-record",
    )
    with pytest.raises(ValueError, match="gate reference"):
        apply_change(current, p)


@pytest.mark.parametrize(
    ("label", "created", "updates"),
    [
        ("a03_", 20, {}),
        ("a04_", 0, {"cooldown_until_ns": 9}),
        ("a05_", 0, {"probation_until_ns": 9}),
    ],
)
def test_a03_a04_a05_candidate_clock_order_is_refused(
    label: str, created: int, updates: dict[str, object]
) -> None:
    current = changed(manifest(), created_utc_ns=created)
    p = proposal(
        state_change(),
        LearnLayer.RULE_STATE,
        Direction.TIGHTEN,
        before_hash=current.digest(),
        **updates,
    )
    assert label
    with pytest.raises(ValueError, match="clocks"):
        apply_change(current, p)


def test_a06_regime_recovery_cannot_jump_two_levels() -> None:
    current = changed(manifest(), cells=(changed(manifest().cells[0], m_regime=D(0)),))
    payload = CellChange(
        cell=cell(), field="REGIME", old=D(0), new=D(1), old_state=None, new_state=None
    )
    p = proposal(
        payload,
        LearnLayer.REGIME_PREFERENCE,
        Direction.LOOSEN,
        before_hash=current.digest(),
        gate_verdict_ref="gate",
    )
    with pytest.raises(ValueError, match="one level"):
        apply_change(current, p)
    half = changed(payload, new=D("0.5"))
    assert apply_change(current, changed(p, payload=half)).manifest.cells[0].m_regime == D("0.5")


def test_a07_a_new_symbol_throttle_expiring_at_its_effect_is_refused() -> None:
    p = proposal(
        SymbolChange(symbol="ETHUSDT", old=D(1), new=D(0), until_ns=10),
        LearnLayer.SYMBOL_THROTTLE,
        Direction.TIGHTEN,
    )
    with pytest.raises(ValueError, match="14 days"):
        apply_change(manifest(), p)


def test_a08_a_symbol_throttle_of_exactly_fourteen_days_is_allowed() -> None:
    p = proposal(
        SymbolChange(symbol="ETHUSDT", old=D(1), new=D(0), until_ns=10 + FOURTEEN_DAYS_NS),
        LearnLayer.SYMBOL_THROTTLE,
        Direction.TIGHTEN,
    )
    result = apply_change(manifest(), p)
    assert result.manifest.symbol_throttles[1].until_ns == 10 + FOURTEEN_DAYS_NS


def test_a09_same_expiry_symbol_tighten_is_not_a_shortening() -> None:
    current = changed(
        manifest(), symbol_throttles=(SymbolThrottle(symbol="BTCUSDT", m=D("0.5"), until_ns=1000),)
    )
    p = proposal(
        SymbolChange(symbol="BTCUSDT", old=D("0.5"), new=D(0), until_ns=1000),
        LearnLayer.SYMBOL_THROTTLE,
        Direction.TIGHTEN,
        before_hash=current.digest(),
    )
    assert apply_change(current, p).manifest.symbol_throttles[0].m == D(0)


def test_a10_predicted_frequency_of_exactly_plus_fifty_percent_is_allowed() -> None:
    payload = changed(param_change(), predicted_frequency_after=D(15))
    p = proposal(payload, LearnLayer.RULE_PARAM, Direction.TIGHTEN)
    assert apply_change(manifest(), p, specs=(spec(),), versions=(version(),)).new_rule_version


def test_a11_a_step_of_exactly_twenty_percent_relative_is_allowed() -> None:
    payload = changed(param_change(), old=D(5), new=D(6))
    supplied = changed(version(), params=(ParamValue(name="threshold", value=D(5)),))
    p = proposal(payload, LearnLayer.RULE_PARAM, Direction.TIGHTEN)
    result = apply_change(manifest(), p, specs=(spec(),), versions=(supplied,))
    assert result.new_rule_version is not None
    assert result.new_rule_version.params[0].value == D(6)


def test_a12_a_stale_parameter_old_value_is_refused() -> None:
    payload = changed(param_change(), old=D(11), new=D(12))
    p = proposal(payload, LearnLayer.RULE_PARAM, Direction.TIGHTEN)
    with pytest.raises(ValueError, match="bind exactly"):
        apply_change(manifest(), p, specs=(spec(),), versions=(version(),))


def test_a13_new_rule_version_id_must_differ() -> None:
    payload = changed(param_change(), new_rule_version_id="rv_" + BODY)
    p = proposal(payload, LearnLayer.RULE_PARAM, Direction.TIGHTEN)
    with pytest.raises(ValueError, match="bind exactly"):
        apply_change(manifest(), p, specs=(spec(),), versions=(version(),))


def test_a14_new_version_label_must_differ() -> None:
    payload = changed(param_change(), new_version_label="v1.0")
    p = proposal(payload, LearnLayer.RULE_PARAM, Direction.TIGHTEN)
    with pytest.raises(ValueError, match="bind exactly"):
        apply_change(manifest(), p, specs=(spec(),), versions=(version(),))


def _two_lineages() -> tuple[AdaptationSet, RuleVersion]:
    other_cell = changed(cell(), lineage_id="other")
    current = changed(
        manifest(),
        champions=(
            ChampionBinding(lineage_id="lineage", rule_version_id="rv_" + BODY),
            ChampionBinding(lineage_id="other", rule_version_id="rv_" + TWO),
        ),
        cells=(
            manifest().cells[0],
            CellBinding(cell=other_cell, state=RuleState.ACTIVE, m_state=D(1), m_regime=D(1)),
        ),
    )
    other_new = changed(
        version(),
        rule_version_id="rv_" + THREE,
        lineage_id="other",
        version_label="v2.0",
        parent_rule_version_id="rv_" + TWO,
    )
    return current, other_new


def test_a16_a_champion_change_cannot_name_one_lineage_and_replace_another() -> None:
    current, other_new = _two_lineages()
    payload = RefChange(
        slot="CHAMPION", lineage_id="lineage", old="rv_" + TWO, new=other_new.rule_version_id
    )
    p = proposal(
        payload,
        LearnLayer.STRATEGY_VERSION,
        Direction.LOOSEN,
        before_hash=current.digest(),
        gate_verdict_ref="gate",
    )
    with pytest.raises(ValueError, match="actual lineage"):
        apply_change(current, p, versions=(other_new,))


def test_a17_multiplier_query_cannot_borrow_another_familys_execution_factor() -> None:
    current = changed(
        manifest(),
        m_exec=(
            ExecBinding(family=ContractFamily.CRYPTO_PERPETUAL, tercile=1, m=D("0.5")),
            ExecBinding(family=ContractFamily.QUARTERLY_DELIVERY, tercile=1, m=D(1)),
        ),
    )
    with pytest.raises(ValueError, match="actual contract family"):
        m_learn_of(current, cell(), "BTCUSDT", ContractFamily.QUARTERLY_DELIVERY, 1, now_ns=1)


def test_a18_lowering_a_raise_tighten_parameter_is_loosen() -> None:
    assert classify_change(changed(param_change(), new=D(9)), (spec(),)) is Direction.LOOSEN


def test_a19_lowering_a_neutral_parameter_stays_neutral() -> None:
    neutral = changed(spec(), direction_when_raised=Direction.NEUTRAL)
    assert classify_change(changed(param_change(), new=D(9)), (neutral,)) is Direction.NEUTRAL


def test_a20_a21_param_spec_refuses_mixed_direction_and_off_grid_default() -> None:
    with pytest.raises(ValidationError, match="single registered direction"):
        changed(spec(), direction_when_raised=Direction.MIXED)
    with pytest.raises(ValidationError, match="grid"):
        changed(spec(), default=D("10.5"))


@pytest.mark.parametrize(
    ("old_state", "new_state", "factor"),
    [
        (RuleState.PROBATION, RuleState.THROTTLED, D("0.5")),
        (RuleState.OFF, RuleState.RETIRED, D(0)),
    ],
)
def test_a23_same_factor_demotion_is_tighten_and_passes_hold(
    old_state: RuleState, new_state: RuleState, factor: Decimal
) -> None:
    payload = CellChange(
        cell=cell(),
        field="STATE",
        old=factor,
        new=factor,
        old_state=old_state,
        new_state=new_state,
    )
    assert classify_change(payload) is Direction.TIGHTEN
    current = changed(
        manifest(),
        cells=(CellBinding(cell=cell(), state=old_state, m_state=factor, m_regime=D(1)),),
    )
    p = proposal(
        payload,
        LearnLayer.RULE_STATE,
        Direction.TIGHTEN,
        before_hash=current.digest(),
        freeze=FreezeMode.HOLD,
    )
    assert apply_change(current, p).manifest.cells[0].state is new_state


def test_a25_unsorted_symbol_throttles_are_refused() -> None:
    with pytest.raises(ValidationError, match="canonical key order"):
        changed(
            manifest(),
            symbol_throttles=(
                SymbolThrottle(symbol="BTCUSDT", m=D(1), until_ns=1000),
                SymbolThrottle(symbol="ADAUSDT", m=D("0.5"), until_ns=1000),
            ),
        )


def test_a27_duplicate_manifest_bindings_are_refused() -> None:
    first = SymbolThrottle(symbol="BTCUSDT", m=D("0.5"), until_ns=1000)
    second = SymbolThrottle(symbol="BTCUSDT", m=D(1), until_ns=1000)
    with pytest.raises(ValidationError, match="distinct"):
        changed(manifest(), symbol_throttles=(first, second))


def test_a28_a_manifest_cannot_be_its_own_parent() -> None:
    with pytest.raises(ValidationError, match="ancestry"):
        changed(manifest(), parent_ads_id=manifest().adapt_set_id)


def test_a29_change_ids_do_not_repeat_in_a_manifest() -> None:
    with pytest.raises(ValidationError, match="ancestry"):
        changed(manifest(), change_ids=("chg_" + BODY, "chg_" + BODY))


def test_a31_evidence_window_is_ordered() -> None:
    with pytest.raises(ValidationError, match="window"):
        changed(evidence(), window_start_ns=5, window_end_ns=4)


def test_a32_an_ai_proposal_records_its_provenance() -> None:
    with pytest.raises(ValidationError, match="provenance"):
        Proposer(
            kind="AI", provider=None, model=None, cli_version=None, episode_ref=None, actor_ref="a"
        )


def test_a33_a_stale_neutral_regime_proposal_cannot_raise_the_factor() -> None:
    current = changed(manifest(), cells=(changed(manifest().cells[0], m_regime=D("0.5")),))
    payload = CellChange(
        cell=cell(), field="REGIME", old=D(1), new=D(1), old_state=None, new_state=None
    )
    p = proposal(
        payload, LearnLayer.REGIME_PREFERENCE, Direction.NEUTRAL, before_hash=current.digest()
    )
    with pytest.raises(ValueError, match="stale"):
        apply_change(current, p)


def test_a34_a_stale_neutral_execution_proposal_cannot_raise_the_factor() -> None:
    current = changed(
        manifest(), m_exec=(ExecBinding(family=cell().family, tercile=1, m=D("0.5")),)
    )
    payload = ExecChange(family=cell().family, tercile=1, old=D(1), new=D(1))
    p = proposal(payload, LearnLayer.COST_MODEL, Direction.NEUTRAL, before_hash=current.digest())
    with pytest.raises(ValueError, match="stale"):
        apply_change(current, p)


def test_a35_a_stale_reference_slot_is_refused() -> None:
    payload = RefChange(slot="ROUTING", lineage_id=None, old="routing-0", new="routing-2")
    with pytest.raises(ValueError, match="stale"):
        apply_change(manifest(), proposal(payload, LearnLayer.ROUTING, Direction.NEUTRAL))


def test_a36_a_champion_change_names_the_actual_incumbent() -> None:
    new_version = changed(
        version(),
        rule_version_id="rv_" + OTHER,
        version_label="v2.0",
        parent_rule_version_id="rv_" + TWO,
    )
    payload = RefChange(
        slot="CHAMPION", lineage_id="lineage", old="rv_" + TWO, new=new_version.rule_version_id
    )
    p = proposal(payload, LearnLayer.STRATEGY_VERSION, Direction.LOOSEN, gate_verdict_ref="gate")
    with pytest.raises(ValueError, match="incumbent"):
        apply_change(manifest(), p, versions=(new_version,))


def test_a37_only_a_state_change_carries_states() -> None:
    with pytest.raises(ValidationError, match="exact new state"):
        CellChange(
            cell=cell(),
            field="REGIME",
            old=D(1),
            new=D("0.5"),
            old_state=RuleState.ACTIVE,
            new_state=RuleState.ACTIVE,
        )


def test_a38_challengers_are_sorted_and_distinct() -> None:
    with pytest.raises(ValidationError, match="sorted"):
        ChallengerBinding(lineage_id="lineage", rule_version_ids=("rv_" + TWO, "rv_" + TWO))


def test_v01_manifest_view_needs_a_native_book() -> None:
    book: object = "PAPER"
    with pytest.raises(TypeError, match="native RiskBook"):
        ManifestView(manifest(), book)  # type: ignore[arg-type]
    assert ManifestView(manifest(), RiskBook.PAPER).version("lineage", RiskBook.PAPER)


# ------------------------------------------------------------------ learn_records


@pytest.mark.parametrize(
    ("label", "cause", "changes"),
    [
        ("r01_", CauseCode.SLIPPAGE, {"actual_slippage_r": D("0.125")}),
        ("r02_", CauseCode.STOP_TOO_TIGHT, {"stop_distance_atr": D(1)}),
        ("r03_", CauseCode.OVERTRADING, {"trade_count": 15}),
        ("r04_", CauseCode.LATE_ENTRY, {"late_entry_extension_r": D(1)}),
        ("r05_", CauseCode.STOP_TOO_WIDE, {"stop_distance_atr": D(3)}),
    ],
)
def test_r01_to_r05_exact_threshold_is_clean(
    label: str, cause: CauseCode, changes: dict[str, object]
) -> None:
    report = c1_causes(changed(clean_facts(), **changes), policy())
    assert label
    assert next(x.incident for x in report.checks if x.cause is cause) is Truth.FALSE


def test_r06_a_quality_flagged_example_is_excluded() -> None:
    example = training_example()
    flagged = changed(example.outcome, quality_flags=("stale-book",))
    with pytest.raises(ValueError, match="excluded"):
        changed(example, outcome=flagged)


@pytest.mark.parametrize("verdict", [VerdictStatus.FAIL, VerdictStatus.UNKNOWN])
def test_r07_a_failed_or_unknown_dq_verdict_is_excluded(verdict: VerdictStatus) -> None:
    example = training_example()
    with pytest.raises(ValueError, match="excluded"):
        changed(example, context=changed(example.context, dq_verdict=verdict))


@pytest.mark.parametrize("field", ["fees", "funding"])
def test_r08_missing_cash_facts_are_excluded(field: str) -> None:
    example = training_example()
    missing = changed(example.execution.shortfall_input, **{field: None})
    with pytest.raises(ValueError, match="excluded"):
        changed(
            example,
            execution=changed(example.execution, shortfall_input=missing),
            outcome=changed(example.outcome, shortfall=shortfall(missing)),
        )


def test_r09_a_missing_observed_ledger_is_excluded() -> None:
    example = training_example()
    missing = changed(
        example.execution.shortfall_input, observed_net_pnl=None, observed_ledger_ref=None
    )
    outcome = changed(
        example.outcome,
        observed_pnl=None,
        observed_pnl_asset=None,
        net_r=None,
        shortfall=shortfall(missing),
    )
    with pytest.raises(ValueError, match="excluded"):
        changed(
            example, execution=changed(example.execution, shortfall_input=missing), outcome=outcome
        )


@pytest.mark.parametrize(("plan_id", "family_id"), [("plan", "family"), (None, None)])
def test_r10_an_automated_example_names_exactly_one_plan(
    plan_id: str | None, family_id: str | None
) -> None:
    example = training_example()
    with pytest.raises(ValidationError, match="exactly one plan"):
        changed(example.identity, plan_id=plan_id, plan_family_id=family_id)
    manual = changed(
        example.identity, origin=TrainingOrigin.MANUAL, plan_id=plan_id, plan_family_id=family_id
    )
    assert manual.origin is TrainingOrigin.MANUAL


def test_r11_the_multiplier_chain_records_m_learn() -> None:
    plan = training_example().plan
    with pytest.raises(ValidationError, match="m_learn"):
        changed(
            plan,
            multiplier_chain=(MultiplierRecord(name="m_kelly", value=D(1), source_ref="k"),),
        )


def test_r12_a_probability_vector_sums_to_one_hundred() -> None:
    brain = training_example().brains[0]
    with pytest.raises(ValidationError, match="sum to 100"):
        changed(brain, probability_down=D(30))


def test_r13_a_brain_role_occurs_once() -> None:
    example = training_example()
    with pytest.raises(ValueError, match="role occurs once"):
        changed(example, brains=(example.brains[0], example.brains[0]))
    critic = changed(example.brains[0], role=Role.BEAR)
    assert len(changed(example, brains=(example.brains[0], critic)).brains) == 2


def test_r14_the_frozen_plan_entry_binds_the_shortfall_risk() -> None:
    example = training_example()
    with pytest.raises(ValueError, match="frozen planned entry"):
        changed(example, plan=changed(example.plan, planned_entry=D(99)))


def test_r15_the_recorded_shortfall_binds_its_execution_inputs() -> None:
    example = training_example()
    data = example.execution.shortfall_input
    other = changed(
        data,
        entries=(
            EntryLeg(quantity=D(6), fill_price=D(101), arrival_mark=D("100.8"), exchange_ns=3),
        ),
    )
    forged = shortfall(other)
    assert forged.gross_pnl == example.outcome.shortfall.gross_pnl
    assert forged != example.outcome.shortfall
    with pytest.raises(ValueError, match="exact execution inputs"):
        changed(example, outcome=changed(example.outcome, shortfall=forged))


def test_r16_identity_side_binds_the_execution_side() -> None:
    example = training_example()
    with pytest.raises(ValueError, match="native instrument and direction"):
        changed(example, identity=changed(example.identity, side=PositionDirection.SHORT))


@pytest.mark.parametrize(
    ("side", "stop"), [(PositionDirection.LONG, D(110)), (PositionDirection.SHORT, D(90))]
)
def test_r17_r25_the_planned_stop_is_on_the_loss_side(
    side: PositionDirection, stop: Decimal
) -> None:
    data = execution(side=side)
    with pytest.raises(ValueError, match="loss side"):
        changed(data, planned_stop=stop)


def test_r18_linear_contracts_have_multiplier_one() -> None:
    with pytest.raises(ValidationError, match="multiplier one"):
        changed(execution(), contract_multiplier=D(2))


def test_r19_exact_ratio_is_normalized() -> None:
    with pytest.raises(ValidationError, match="normalized"):
        ExactRatio(numerator=2, denominator=4)


def test_r20_shortfall_net_equals_the_exact_term_sum() -> None:
    result = shortfall(execution())
    forged = result.model_copy(update={"economic_net_r": ExactRatio(numerator=1, denominator=1)})
    with pytest.raises(ValidationError, match="exact component sum"):
        Shortfall.model_validate(forged)


def test_r21_settlement_difference_is_observed_minus_economic() -> None:
    result = shortfall(execution())
    forged = result.model_copy(
        update={"settlement_difference_r": ExactRatio(numerator=1, denominator=1)}
    )
    assert result.settlement_difference_r != forged.settlement_difference_r
    with pytest.raises(ValidationError, match="observed ledger net"):
        Shortfall.model_validate(forged)


@pytest.mark.parametrize(
    "changes",
    [
        {"expected_regime": RegimeGroup.UNKNOWN},
        {"observed_regime": RegimeGroup.UNKNOWN},
    ],
)
def test_r22_r23_an_unknown_regime_is_unknown_not_wrong(changes: dict[str, object]) -> None:
    report = c1_causes(changed(clean_facts(), **changes), policy())
    wrong = next(x for x in report.checks if x.cause is CauseCode.WRONG_REGIME)
    assert wrong.incident is Truth.UNKNOWN


def test_r24_autopsy_stop_interval_is_ordered() -> None:
    with pytest.raises(ValidationError, match="ordered"):
        AutopsyPolicy.model_validate(policy().model_copy(update={"stop_min_atr": D(4)}))


# ------------------------------------------------------------------ learn_stats


def test_s01_design_effect_is_floored_at_one() -> None:
    assert design_effect((D(-1), D(1), D(-1), D(1)), ("a", "a", "b", "b")) == D(1)


def test_s02_hac_factor_is_floored_at_one() -> None:
    assert hac_factor((D(1), D(-1), D(1), D(-1)), lags=1) == D(1)


def test_s03_s04_dl_prior_is_clamped_to_its_explicit_bounds() -> None:
    def prior(within: str) -> Decimal:
        return dersimonian_laird_n0(
            (D(0), D(2), D(4)),
            (D(1),) * 3,
            within_variance=D(within),
            minimum=D(50),
            maximum=D(1000),
            fallback=D(180),
        ).n0

    assert prior("30") == D(50)  # tau^2 = 3: 10 is clamped up
    assert prior("6000") == D(1000)  # 2000 is clamped down


def test_s05_a_nonpositive_cell_variance_uses_the_fallback() -> None:
    result = dersimonian_laird_n0(
        (D(0), D(2)),
        (D(1), D(0)),
        within_variance=D(100),
        minimum=D(50),
        maximum=D(1000),
        fallback=D(180),
    )
    assert result.used_default is True
    assert result.n0 == D(180)


def test_s07_capacity_counts_an_item_exactly_at_the_window_edge() -> None:
    state = DecayedMoments(half_life_ns=DAY_NS, max_window_observations=1)
    state.update(Observation(0, "a", D(1)))
    with pytest.raises(ValueError, match="capacity"):
        state.update(Observation(90 * DAY_NS, "b", D(2)))


def test_s08_exchange_time_cannot_regress() -> None:
    state = DecayedMoments(half_life_ns=DAY_NS, max_window_observations=10)
    state.update(Observation(10, "a", D(1)))
    with pytest.raises(ValueError, match="regressed"):
        state.advance(5)


def test_s09_negative_kish_weights_are_refused() -> None:
    with pytest.raises(ValueError, match="negative"):
        n_eff((D(1), D(-1), D(2)), deff=D(1), hac=D(1))


def test_s10_normal_cdf_matches_published_values() -> None:
    assert normal_cdf(D(0)) == D("0.5")
    assert abs(normal_cdf(D("1.959963984540")) - D("0.975")) <= D("1e-12")
    assert abs(normal_cdf(D("-1.644853626951")) - D("0.05")) <= D("1e-12")
    assert normal_cdf(D(20)) == D(1)
    assert normal_cdf(D(-20)) == D(0)


def test_s11_wilson_refuses_more_successes_than_trials() -> None:
    with pytest.raises(ValueError, match="Wilson"):
        wilson(3, 2)


# ------------------------------------------------------------------ learn_seq


def _cusum() -> CusumState:
    return CusumState.register(mu_ref=D("0.1"), mu_bad=D("-0.05"), sigma_ref=D("1.3"), arl0=D(600))


def test_q01_a_score_equal_to_h_is_not_an_alarm() -> None:
    state = _cusum()
    at_h = replace(state, score=state.h, observations=10)
    assert at_h.alarm is False
    with localcontext(LEARN_CTX):
        above = replace(state, score=state.h + D("1e-12"), observations=10)
    assert above.alarm is True


def test_q02_a_tampered_score_beyond_the_clipped_bound_is_refused() -> None:
    state = _cusum().update(D(0))
    with pytest.raises(ValueError, match="clipped-increment bound"):
        replace(state, score=state.h * 2)


def test_q03_a_tampered_log_e_after_observations_is_refused() -> None:
    state = EbEProcess(alpha=D("0.05")).update(D("0.5"))
    with pytest.raises(ValueError, match="accumulated equation"):
        replace(state, log_e=D(100))


def test_q04_registration_floors_sigma_ref_at_half_r() -> None:
    state = CusumState.register(mu_ref=D("0.1"), mu_bad=D("-0.05"), sigma_ref=D("0.3"), arl0=D(600))
    assert state.sigma_ref == D("0.5")


def test_q05_an_infeasible_arl0_target_is_refused() -> None:
    with pytest.raises(ValueError, match="feasible"):
        h_for_arl0(D("0.15") / D("2.6"), D(1))


def test_q06_e_lond_threshold_rounds_up_never_overspends() -> None:
    budget = ELondBudget(alpha=D("0.07"))
    threshold = budget.next_threshold
    assert threshold == D("28.571428571429")
    with localcontext(LEARN_CTX):
        assert threshold >= D(2) / D("0.07")


def test_q07_tampered_bounded_sums_after_observations_are_refused() -> None:
    state = EbEProcess(alpha=D("0.05")).update(D("0.5"))
    with pytest.raises(ValueError, match="bounded-observation sums"):
        replace(state, last_lambda=D("0.9"))
    with pytest.raises(ValueError, match="bounded-observation sums"):
        replace(state, residual_square_sum=D(5))


def test_q09_zero_sd_mixture_need_is_unknown() -> None:
    estimate = MixtureEta(alpha=D("0.05"), rho=D(1))
    assert estimate.n_needed(mu=D("0.2"), sd=D(0), observed=0, maximum=1000) is None


@pytest.mark.parametrize(
    ("mu_bad", "arl0"),
    [(D("-0.05"), D(600)), (D("-0.05"), D(2000)), (D("-0.5"), D(2000))],
    ids=["slow-throttle", "slow-off", "fast-off"],
)
@pytest.mark.parametrize("fir", [False, True])
@pytest.mark.parametrize("value", [D("-1e1000000"), D(-1000), D(1000)])
def test_q11_one_observation_never_crosses_any_design_h(
    mu_bad: Decimal, arl0: Decimal, value: Decimal, *, fir: bool
) -> None:
    for upper in (False, True):
        state = CusumState.register(
            mu_ref=D("0.1"), mu_bad=mu_bad, sigma_ref=D("1.3"), arl0=arl0, upper=upper, fir=fir
        )
        assert state.update(value).alarm is False


def test_q10_log_e_exactly_at_ln_one_over_alpha_crosses() -> None:
    with localcontext(LEARN_CTX):
        level = quantize((1 / D("0.05")).ln())
    state = EbEProcess(
        alpha=D("0.05"),
        observations=10,
        sum_x=D(5),
        residual_square_sum=D(1),
        weighted_x=D("3.75") + level,
        weight_sum=D("7.5"),
        penalty=D(0),
        log_e=level,
        lower=D(0),
        upper=D(1),
        last_lambda=D("0.75"),
    )
    assert state.crossed() is True
