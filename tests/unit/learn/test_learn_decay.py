"""LE6 pure reductions over actual kernel updates and explicit controlled source facts.

These outputs are DATA. No fixture claims a native source, publication or permission.
"""

from __future__ import annotations

from decimal import Decimal
from functools import cache
from typing import TYPE_CHECKING

import pytest

from tests.unit.learn import test_learn_admission as admission
from trader_domain.learn_adapt import STATE_FACTOR, CellChange, CellKey, RuleState, SymbolChange
from trader_domain.learn_admission import AdmissionFacts, Setback
from trader_domain.learn_decay import (
    DAY_NS,
    AnytimeRetirement,
    ControlFacts,
    CostVersionEvidence,
    DecayHold,
    ExecObservation,
    ExecPolicy,
    ExecSnapshot,
    FreshEvidence,
    RecoveryObservation,
    RecoveryPolicy,
    RecoverySnapshot,
    RegimeObservation,
    RegimePolicy,
    RegimeSnapshot,
    RuleObservation,
    RulePolicy,
    RuleSnapshot,
    SetbackAge,
    SlowMonitor,
    StrikeHistory,
    SymbolObservation,
    SymbolPolicy,
    SymbolSnapshot,
    exec_step,
    recovery_step,
    regime_level,
    step_rule_state,
    symbol_throttle_step,
)
from trader_domain.learn_seq import CusumState, EbEProcess, h_for_arl0
from trader_domain.learn_stats import bounds, n_eff, quantize, shrink, winsor
from trader_domain.learn_vocab import FreezeMode, ReasonCode

if TYPE_CHECKING:
    from typing import Literal


D = Decimal
ZERO, ONE, THREE, TWENTY = D(0), D(1), D(3), D(20)
RULE_ADVERSE = D("-0.5")
UTC = admission.NOW
ORDER_CUT = 1_000_000
CELL = CellKey(lineage_id=admission.LINEAGE, family=admission.PERP, regime_bucket=admission.UP)
RULE_POLICY = RulePolicy(
    policy_hash="10" * 32,
    shift_r=D("0.15"),
    bad_floor_r=D("-0.05"),
    sigma_floor_r=D("0.5"),
    winsor_r=D(3),
    arl0_throttle=D(600),
    arl0_off=D(2000),
)
EXEC_POLICY = ExecPolicy(
    policy_hash="20" * 32,
    slip_k_bps=D(2),
    sigma_floor_bps=D("0.5"),
    arl0=D(600),
    min_new_cost_fills=200,
)
REGIME_POLICY = RegimePolicy(
    policy_hash="30" * 32, min_n_eff=D(50), shrink_n0=D(180), up_step_days=7
)
SYMBOL_POLICY = SymbolPolicy(
    policy_hash="40" * 32,
    min_attempts=10,
    slip_cap_share=D("0.30"),
    rejects_24h=3,
    throttle_days=7,
    max_days=14,
    multiplier=D("0.5"),
)
RECOVERY_POLICY = RecoveryPolicy(
    policy_hash="50" * 32,
    arl0_throttled=D(600),
    arl0_off=D(2000),
    min_observations=100,
    min_n_eff=D(30),
    min_days=7,
    throttled_min_days=3,
    probation_trades=50,
    probation_days=5,
)


def control(
    *,
    mode: FreezeMode | None = FreezeMode.OFF,
    setbacks: tuple[Setback, ...] = (),
    missing: bool = False,
    loss: bool = False,
    order: int = ORDER_CUT,
) -> ControlFacts:
    facts = AdmissionFacts(**(admission.FACTS | {"setbacks": setbacks, "daily_latch": loss}))
    return ControlFacts(
        mode=mode,
        admission=None if missing else facts,
        admission_order=None if missing else order,
        admission_policy=admission.POLICY,
    )


def history(
    setbacks: tuple[Setback, ...] = (), *, ages: tuple[int | None, ...] | None = None
) -> StrikeHistory:
    if ages is None:
        assert not setbacks
    actual_ages = () if ages is None else ages
    return StrikeHistory(
        setbacks=setbacks,
        ages=tuple(
            SetbackAge(change_ref=item.change_ref, elapsed_ns=age)
            for item, age in zip(setbacks, actual_ages, strict=True)
        ),
        through_order=ORDER_CUT,
    )


@cache
def slow(*, probation: bool = False) -> SlowMonitor:
    return SlowMonitor.register(
        version_ref=admission.RULE,
        reference_ref="original-accepted-bound",
        mu_ref=D("0.1"),
        sigma_ref=D("0.5"),
        policy=RULE_POLICY,
        probation=probation,
    )


def rule(state: RuleState = RuleState.ACTIVE, *, gate_order: int | None = 0) -> RuleSnapshot:
    return RuleSnapshot(
        cell=CELL,
        version_ref=admission.RULE,
        state=state,
        slow=slow(probation=state is RuleState.PROBATION),
        changed_order=0,
        gate_order=gate_order,
        changed_utc_ns=UTC,
        last_order=0,
        origin_change_ref="original-applied-change",
        pending_rollback=None,
    )


def rule_observation(
    order: int,
    value: Decimal | None,
    *,
    source: Literal["BOOK", "SHADOW"] = "BOOK",
    thinning: str | None = None,
    utc: int = UTC,
) -> RuleObservation:
    return RuleObservation(
        order=order,
        recorded_utc_ns=utc,
        source_ref=f"original-rule-observation-{order}",
        source=source,
        value_r=value,
        thinning_ref=thinning,
    )


def driven_rule(target: RuleState, *, clear_slow: bool = False) -> RuleSnapshot:
    current = rule()
    for order in range(1, 201):
        current = step_rule_state(
            current,
            rule_observation(order, RULE_ADVERSE),
            policy=RULE_POLICY,
            control=control(),
            history=history(),
            anytime=None,
        ).state
        if current.state is target:
            break
    assert current.state is target
    if clear_slow:
        for order in range(current.last_order + 1, current.last_order + 201):
            current = step_rule_state(
                current,
                rule_observation(order, D(3)),
                policy=RULE_POLICY,
                control=control(),
                history=history(),
                anytime=None,
            ).state
            assert current.slow is not None
            if current.slow.cusum.score == 0:
                break
        assert current.slow is not None
        assert current.slow.cusum.score == 0
    return current


def fresh(
    *,
    start: int,
    through: int,
    observations: int,
    days: int | None,
    latest: Decimal | None = ONE,
) -> FreshEvidence:
    return FreshEvidence(
        source_ref=f"original-fresh-cut-{start}-{through}",
        start_order=start,
        through_order=through,
        observations=observations,
        n_eff=n_eff((D(1),) * observations, deff=D(1), hac=D(1)),
        latest_value_r=latest,
        elapsed_ns=None if days is None else days * DAY_NS,
    )


def execution_state() -> ExecSnapshot:
    return ExecSnapshot(
        family=admission.PERP,
        tercile=1,
        cost_model_version="original-cost-v1",
        multiplier=D(1),
        monitor=None,
        last_order=0,
        pending_raise=None,
    )


def exec_observation(
    order: int,
    *,
    version: str = "original-cost-v1",
    realised: Decimal | None = TWENTY,
    update: CostVersionEvidence | None = None,
    latest: Decimal | None = ZERO,
) -> ExecObservation:
    return ExecObservation(
        order=order,
        recorded_utc_ns=UTC,
        source_ref=f"original-execution-{order}",
        cost_model_version=version,
        realised_slippage_bps=realised,
        modelled_slippage_bps=D(0),
        sigma_ref_bps=D(2),
        latest_value_r=latest,
        cost_update=update,
    )


def raised_execution() -> ExecSnapshot:
    current = execution_state()
    for order in range(1, 201):
        result = exec_step(current, exec_observation(order), policy=EXEC_POLICY, control=control())
        current = result.state
        if current.pending_raise is not None:
            assert result.cost_raise == current.pending_raise
            assert current.multiplier == D("0.5")
            break
    assert current.pending_raise is not None
    return current


def test_one_registered_slow_score_has_literal_updates_and_two_solved_thresholds() -> None:
    original = slow()
    assert original.clip_h == original.cusum.h
    assert original.cusum.h == h_for_arl0(original.cusum.k, D(600))
    assert original.off_h == h_for_arl0(original.cusum.k, D(2000))
    assert original.off_h > original.clip_h
    assert original.cusum.k == D("0.15")
    assert not original.cusum.upper
    current = rule()
    scores = []
    for order, value in enumerate((D("0.1"), D("-0.05"), D("0.1")), start=1):
        before = current.slow
        assert before is not None
        result = step_rule_state(
            current,
            rule_observation(order, value),
            policy=RULE_POLICY,
            control=control(),
            history=history(),
            anytime=None,
        )
        current = result.state
        assert current.slow is not None
        assert current.slow.cusum == before.cusum.update(winsor(value))
        assert current.slow.cusum.observations == order
        assert current.slow.off_h == original.off_h
        assert result.change is None
        scores.append(current.slow.cusum.score)
    assert scores == [D(0), D("0.15"), D(0)]


@pytest.mark.parametrize("mode", [FreezeMode.OFF, FreezeMode.HOLD])
def test_same_slow_score_tightens_through_throttle_then_off_without_calendar_floor(
    mode: FreezeMode,
) -> None:
    current = rule()
    changes = []
    for order in range(1, 201):
        result = step_rule_state(
            current,
            rule_observation(order, RULE_ADVERSE, utc=UTC - order),
            policy=RULE_POLICY,
            control=control(mode=mode),
            history=history(),
            anytime=None,
        )
        current = result.state
        assert current.slow is not None
        assert current.slow.cusum.observations == order
        if result.change is not None:
            assert isinstance(result.change, CellChange)
            changes.append(result.change)
            assert current.changed_utc_ns == UTC - order
        if current.state is RuleState.OFF:
            break
    assert [change.new_state for change in changes] == [RuleState.THROTTLED, RuleState.OFF]
    assert [(change.old, change.new) for change in changes] == [(D(1), D("0.5")), (D("0.5"), D(0))]


def test_full_freeze_keeps_real_score_updates_and_blocks_the_effect() -> None:
    current = rule()
    changed = False
    for order in range(1, 201):
        result = step_rule_state(
            current,
            rule_observation(order, D(-3)),
            policy=RULE_POLICY,
            control=control(mode=FreezeMode.FULL),
            history=history(),
            anytime=None,
        )
        current = result.state
        assert current.state is RuleState.ACTIVE
        assert result.change is None
        assert DecayHold.FREEZE_BLOCKED in result.holds
        assert current.slow is not None
        assert current.slow.cusum.observations == order
        changed |= current.slow.cusum.alarm
        if changed:
            break
    assert changed


def test_probation_fir_alarm_retains_original_pending_rollback_after_later_clear() -> None:
    current = rule(RuleState.PROBATION)
    assert current.slow is not None
    assert current.slow.cusum.score == quantize(current.slow.cusum.h / 2)
    pending = None
    reason = None
    for order in range(1, 201):
        result = step_rule_state(
            current,
            rule_observation(order, D(-3)),
            policy=RULE_POLICY,
            control=control(),
            history=history(),
            anytime=None,
        )
        current = result.state
        if result.rollback is not None:
            pending = result.rollback
            reason = result.reason
            break
    assert pending is not None
    assert pending.change_ref == current.origin_change_ref
    assert reason is ReasonCode.ROLLBACK_CUSUM
    assert pending.source_ref == f"original-rule-observation-{pending.order}"
    cleared = step_rule_state(
        current,
        rule_observation(current.last_order + 1, D(3)),
        policy=RULE_POLICY,
        control=control(),
        history=history(),
        anytime=None,
    )
    assert cleared.state.pending_rollback == pending
    assert cleared.rollback == pending
    recovery = RecoverySnapshot(anchor_order=0, upper=None, last_order=0)
    blocked = recovery_step(
        cleared.state,
        recovery,
        recovery_observation(cleared.state, 1, source="BOOK", days=5),
        policy=RECOVERY_POLICY,
        rule_policy=RULE_POLICY,
        control=control(),
        history=history(),
    )
    assert blocked.rule.pending_rollback == pending
    assert blocked.recovery == recovery
    assert blocked.change is None
    assert blocked.holds == (DecayHold.PENDING_ROLLBACK,)


@pytest.mark.parametrize(
    ("source", "value", "thinning"), [("SHADOW", D(-3), None), ("BOOK", None, None)]
)
def test_missing_observation_or_shadow_thinning_never_updates_the_down_score(
    source: Literal["BOOK", "SHADOW"], value: Decimal | None, thinning: str | None
) -> None:
    original = rule()
    result = step_rule_state(
        original,
        rule_observation(1, value, source=source, thinning=thinning),
        policy=RULE_POLICY,
        control=control(),
        history=history(),
        anytime=None,
    )
    assert result.state.slow == original.slow
    assert result.change is None
    assert result.holds


def test_unified_original_setback_ages_retire_while_unknown_ages_only_hold_retirement() -> None:
    setbacks = tuple(
        admission.setback(kind, f"original-strike-{index}", UTC - index)
        for index, kind in enumerate(("OFF", "ROLLBACK", "DEMOTE"), start=1)
    )
    actual_history = history(setbacks, ages=(DAY_NS, 2 * DAY_NS, 90 * DAY_NS))
    facts = control(setbacks=setbacks)
    assert facts.admission is not None
    assert facts.admission.setbacks == actual_history.setbacks
    retired = step_rule_state(
        rule(),
        rule_observation(1, D("0.1")),
        policy=RULE_POLICY,
        control=facts,
        history=actual_history,
        anytime=None,
    )
    assert retired.state.state is RuleState.RETIRED
    assert retired.change is not None
    assert retired.change.new == STATE_FACTOR[RuleState.RETIRED]
    missing = history(setbacks, ages=(DAY_NS, None, 90 * DAY_NS))
    held = step_rule_state(
        rule(),
        rule_observation(1, D("0.1")),
        policy=RULE_POLICY,
        control=facts,
        history=missing,
        anytime=None,
    )
    assert held.state.state is RuleState.ACTIVE
    assert DecayHold.SETBACK_WINDOW_MISSING in held.holds
    missing_all = step_rule_state(
        rule(),
        rule_observation(1, D("0.1")),
        policy=RULE_POLICY,
        control=facts,
        history=None,
        anytime=None,
    )
    assert missing_all.state.state is RuleState.ACTIVE
    assert DecayHold.SETBACK_WINDOW_MISSING in missing_all.holds
    known_down = driven_rule(RuleState.THROTTLED)
    for order in range(known_down.last_order + 1, known_down.last_order + 201):
        step = step_rule_state(
            known_down,
            rule_observation(order, RULE_ADVERSE),
            policy=RULE_POLICY,
            control=facts,
            history=missing,
            anytime=None,
        )
        known_down = step.state
        assert DecayHold.SETBACK_WINDOW_MISSING in step.holds
        if known_down.state is RuleState.OFF:
            assert step.change is not None
            break
    assert known_down.state is RuleState.OFF


def test_only_post_gate_anytime_bound_can_retire_and_retired_is_terminal() -> None:
    original = rule()
    process = EbEProcess(alpha=D("0.05"), lambda_cap=D("0.75"), null_mean=D("0.5"))
    for _ in range(1000):
        process = process.update(D(0))
    upper_r = 6 * process.confidence_sequence.upper - 3
    assert upper_r < 0
    bound = AnytimeRetirement(
        source_ref="original-post-gate-cs", start_order=1, through_order=1000, upper_r=upper_r
    )
    result = step_rule_state(
        original,
        rule_observation(1000, D("0.1")),
        policy=RULE_POLICY,
        control=control(),
        history=history(),
        anytime=bound,
    )
    assert result.state.state is RuleState.RETIRED
    for unbound in (rule(gate_order=None), rule(gate_order=1000)):
        held = step_rule_state(
            unbound,
            rule_observation(1000, D("0.1")),
            policy=RULE_POLICY,
            control=control(),
            history=history(),
            anytime=bound,
        )
        assert held.state.state is RuleState.ACTIVE
        assert held.change is None
    terminal = step_rule_state(
        result.state,
        rule_observation(1001, D(3)),
        policy=RULE_POLICY,
        control=control(),
        history=history(),
        anytime=None,
    )
    assert terminal.state == result.state
    assert terminal.change is None
    assert terminal.holds == (DecayHold.LINEAGE_RETIRED,)


def test_execution_alarm_uses_actual_upper_error_and_retains_structured_cost_raise() -> None:
    initial = execution_state()
    first = exec_step(initial, exec_observation(1), policy=EXEC_POLICY, control=control())
    expected = CusumState.register(
        mu_ref=D(4), mu_bad=D(0), sigma_ref=D(2), arl0=D(600), upper=True
    ).update(D(20))
    assert first.state.monitor == expected
    assert first.state.monitor is not None
    assert first.state.monitor.reference_mean == 0
    raised = raised_execution()
    request = raised.pending_raise
    assert request is not None
    assert request.cost_model_version == initial.cost_model_version
    assert request.source_ref == f"original-execution-{request.order}"
    clear = exec_step(
        raised,
        exec_observation(raised.last_order + 1, realised=D(0)),
        policy=EXEC_POLICY,
        control=control(),
    )
    assert clear.state.multiplier == D("0.5")
    assert clear.state.pending_raise == request
    assert clear.cost_raise == request


@pytest.mark.parametrize("fills", [None, 199])
def test_new_cost_version_cannot_pool_insufficient_new_fills(fills: int | None) -> None:
    raised = raised_execution()
    order = raised.last_order + 1
    update = CostVersionEvidence(
        source_ref="original-new-cost-fills",
        old_version=raised.cost_model_version,
        new_version="original-cost-v2",
        from_order=order,
        through_order=order,
        fills=fills,
    )
    result = exec_step(
        raised,
        exec_observation(order, version="original-cost-v2", update=update),
        policy=EXEC_POLICY,
        control=control(),
    )
    assert result.state.cost_model_version == raised.cost_model_version
    assert result.state.monitor == raised.monitor
    assert result.state.multiplier == raised.multiplier
    assert result.state.pending_raise == raised.pending_raise
    assert result.state.last_order == order
    assert result.change is None
    assert result.cost_raise == raised.pending_raise
    assert result.holds


def test_only_fresh_new_cost_version_with_200_fills_and_no_loss_clears_execution_throttle() -> None:
    raised = raised_execution()
    order = raised.last_order + 1
    update = CostVersionEvidence(
        source_ref="original-new-cost-fills",
        old_version=raised.cost_model_version,
        new_version="original-cost-v2",
        from_order=order,
        through_order=order,
        fills=200,
    )
    observation = exec_observation(order, version="original-cost-v2", update=update)
    for facts in (control(mode=FreezeMode.HOLD), control(loss=True), control(missing=True)):
        held = exec_step(raised, observation, policy=EXEC_POLICY, control=facts)
        assert held.state.cost_model_version == raised.cost_model_version
        assert held.state.monitor == raised.monitor
        assert held.state.multiplier == raised.multiplier
        assert held.state.pending_raise == raised.pending_raise
        assert held.state.last_order == order
        assert held.change is None
    cleared = exec_step(raised, observation, policy=EXEC_POLICY, control=control())
    assert cleared.state.cost_model_version == "original-cost-v2"
    assert cleared.state.multiplier == 1
    assert cleared.state.pending_raise is None
    assert cleared.state.monitor is not None
    assert cleared.state.monitor.observations == 0
    assert cleared.change is not None
    assert (cleared.change.old, cleared.change.new) == (
        D("0.5"),
        D(1),
    )


def test_full_execution_alarm_still_tightens_under_hold_when_new_version_cannot_clear() -> None:
    current = execution_state()
    for order in range(1, 201):
        step = exec_step(
            current,
            exec_observation(order),
            policy=EXEC_POLICY,
            control=control(mode=FreezeMode.FULL),
        )
        current = step.state
        assert current.multiplier == 1
        assert step.change is None
        assert current.monitor is not None
        assert current.monitor.observations == order
        if current.pending_raise is not None:
            assert DecayHold.FREEZE_BLOCKED in step.holds
            break
    request = current.pending_raise
    assert request is not None
    next_order = current.last_order + 1
    tightened = exec_step(
        current,
        exec_observation(next_order, version="original-cost-v2", update=None, realised=D(0)),
        policy=EXEC_POLICY,
        control=control(mode=FreezeMode.HOLD),
    )
    assert tightened.state.multiplier == D("0.5")
    assert tightened.state.cost_model_version == current.cost_model_version
    assert tightened.state.monitor == current.monitor
    assert tightened.state.last_order == next_order
    assert tightened.state.pending_raise == request
    assert tightened.cost_raise == request
    assert tightened.change is not None
    assert (tightened.change.old, tightened.change.new) == (D(1), D("0.5"))
    assert DecayHold.COST_VERSION_EVIDENCE_MISSING in tightened.holds


def regime_state(multiplier: Decimal = ONE) -> RegimeSnapshot:
    return RegimeSnapshot(
        cell=CELL,
        multiplier=multiplier,
        changed_order=10,
        changed_utc_ns=UTC,
        last_order=10,
    )


def regime_observation(
    *,
    mean: Decimal,
    count: int = 50,
    start: int = 11,
    order: int = 60,
    days: int | None = 7,
    latest: Decimal | None = ONE,
) -> RegimeObservation:
    return RegimeObservation(
        order=order,
        recorded_utc_ns=UTC - order,
        source_ref=f"original-regime-{order}",
        mean_r=mean,
        sd_r=D(1),
        parent_mean_r=mean,
        evidence=fresh(start=start, through=order, observations=count, days=days, latest=latest),
    )


@pytest.mark.parametrize(("mean", "expected"), [(D(-1), D(0)), (D(0), D("0.5")), (D(1), D(1))])
def test_regime_exact_fixed_shrink_bounds_and_immediate_known_down_steps(
    mean: Decimal, expected: Decimal
) -> None:
    observation = regime_observation(mean=mean, days=None)
    estimate = shrink(mean, D(1), D(50), mean, D(180))
    interval = bounds(estimate.mean, estimate.standard_error)
    assert (D(0) if interval.upper < 0 else D("0.5") if interval.lower < 0 else D(1)) == expected
    result = regime_level(
        regime_state(),
        observation,
        policy=REGIME_POLICY,
        control=control(mode=FreezeMode.HOLD, missing=True),
        history=None,
    )
    assert result.state.multiplier == expected
    if expected < 1:
        assert result.change is not None
        assert result.change.new == expected
        assert result.reason is ReasonCode.REGIME_DOWN
    else:
        assert result.change is None
    assert result.state.changed_utc_ns <= UTC


def test_regime_floor_and_full_freeze_prevent_unproven_down_effect() -> None:
    below = regime_level(
        regime_state(),
        regime_observation(mean=D(-1), count=49),
        policy=REGIME_POLICY,
        control=control(),
        history=history(),
    )
    assert below.change is None
    assert below.holds == (DecayHold.EVIDENCE_FLOOR,)
    frozen = regime_level(
        regime_state(),
        regime_observation(mean=D(-1)),
        policy=REGIME_POLICY,
        control=control(mode=FreezeMode.FULL),
        history=history(),
    )
    assert frozen.state.multiplier == 1
    assert frozen.change is None
    assert frozen.holds == (DecayHold.FREEZE_BLOCKED,)


def test_regime_up_moves_one_level_and_requires_new_post_effect_evidence() -> None:
    first = regime_level(
        regime_state(D(0)),
        regime_observation(mean=D(1)),
        policy=REGIME_POLICY,
        control=control(),
        history=history(),
    )
    assert first.change is not None
    assert first.change.new == D("0.5")
    assert first.state.changed_order == 60
    repeated = regime_level(
        first.state,
        regime_observation(mean=D(1), order=61),
        policy=REGIME_POLICY,
        control=control(),
        history=history(),
    )
    assert repeated.change is None
    assert DecayHold.FRESH_EVIDENCE_MISSING in repeated.holds
    second = regime_level(
        first.state,
        regime_observation(mean=D(1), start=61, order=110),
        policy=REGIME_POLICY,
        control=control(),
        history=history(),
    )
    assert second.change is not None
    assert (second.change.old, second.change.new) == (D("0.5"), D(1))


@pytest.mark.parametrize("failure", ["elapsed", "days", "latest", "hold", "loss", "facts", "ages"])
def test_regime_up_waits_for_actual_age_fresh_loss_facts_and_clear_mode(failure: str) -> None:
    observation = regime_observation(
        mean=D(1),
        days=None if failure == "elapsed" else 6 if failure == "days" else 7,
        latest=D(-1) if failure == "latest" else D(1),
    )
    result = regime_level(
        regime_state(D(0)),
        observation,
        policy=REGIME_POLICY,
        control=control(
            mode=FreezeMode.HOLD if failure == "hold" else FreezeMode.OFF,
            loss=failure == "loss",
            missing=failure == "facts",
        ),
        history=None if failure == "ages" else history(),
    )
    assert result.change is None
    assert result.state.multiplier == 0
    assert result.holds


def symbol_state() -> SymbolSnapshot:
    return SymbolSnapshot(
        symbol="BTCUSDT",
        multiplier=D(1),
        started_utc_ns=None,
        until_utc_ns=None,
        duration_ns=None,
        max_duration_ns=None,
        last_order=0,
    )


def symbol_observation(  # noqa: PLR0913 -- Original independent execution-quality facts stay explicit.
    order: int,
    *,
    utc: int = UTC,
    attempts: int | None = 10,
    hits: int | None = 0,
    incident: bool | None = False,
    rejects: int | None = 0,
    integrity: bool | None = False,
    elapsed: int | None = None,
) -> SymbolObservation:
    return SymbolObservation(
        order=order,
        recorded_utc_ns=utc,
        source_ref=f"original-symbol-quality-{order}",
        attempts=attempts,
        slip_cap_hits=hits,
        protection_incident=incident,
        rejects_24h=rejects,
        market_integrity_failed=integrity,
        elapsed_since_start_ns=elapsed,
    )


@pytest.mark.parametrize("quality", ["slip", "incident", "rejects", "integrity"])
def test_symbol_only_original_execution_quality_starts_seven_day_throttle(quality: str) -> None:
    observation = symbol_observation(
        1,
        hits=4 if quality == "slip" else 0,
        incident=quality == "incident",
        rejects=3 if quality == "rejects" else 0,
        integrity=quality == "integrity",
    )
    result = symbol_throttle_step(
        symbol_state(), observation, policy=SYMBOL_POLICY, mode=FreezeMode.HOLD
    )
    assert result.state.multiplier == D("0.5")
    assert result.state.started_utc_ns == UTC
    assert result.state.until_utc_ns == UTC + 7 * DAY_NS
    assert result.change is not None
    assert isinstance(result.change, SymbolChange)
    assert result.change.until_ns == result.state.until_utc_ns
    assert result.reason is ReasonCode.SYMBOL_THROTTLE


@pytest.mark.parametrize(("attempts", "hits"), [(10, 3), (9, 9)])
def test_symbol_slippage_boundary_does_not_borrow_an_attempt_or_round_30_percent(
    attempts: int, hits: int
) -> None:
    result = symbol_throttle_step(
        symbol_state(),
        symbol_observation(1, attempts=attempts, hits=hits),
        policy=SYMBOL_POLICY,
        mode=FreezeMode.OFF,
    )
    assert result.change is None
    assert result.state.multiplier == 1


def test_symbol_extensions_cap_from_first_start_and_backstep_never_retimes_until() -> None:
    first = symbol_throttle_step(
        symbol_state(),
        symbol_observation(1, hits=4),
        policy=SYMBOL_POLICY,
        mode=FreezeMode.OFF,
    ).state
    extended = symbol_throttle_step(
        first,
        symbol_observation(2, utc=UTC + 6 * DAY_NS, hits=4, elapsed=6 * DAY_NS),
        policy=SYMBOL_POLICY,
        mode=FreezeMode.OFF,
    ).state
    assert extended.until_utc_ns == UTC + 13 * DAY_NS
    capped = symbol_throttle_step(
        extended,
        symbol_observation(3, utc=UTC + 8 * DAY_NS, hits=4, elapsed=8 * DAY_NS),
        policy=SYMBOL_POLICY,
        mode=FreezeMode.OFF,
    ).state
    assert capped.started_utc_ns == UTC
    assert capped.duration_ns == 14 * DAY_NS
    assert capped.until_utc_ns == UTC + 14 * DAY_NS
    backstep = symbol_throttle_step(
        capped,
        symbol_observation(4, utc=UTC - 1),
        policy=SYMBOL_POLICY,
        mode=FreezeMode.OFF,
    )
    assert backstep.state.until_utc_ns == capped.until_utc_ns
    assert backstep.state.started_utc_ns == capped.started_utc_ns
    assert backstep.change is None
    assert backstep.holds == ()
    expiry = symbol_throttle_step(
        backstep.state,
        symbol_observation(5, utc=UTC + 14 * DAY_NS),
        policy=SYMBOL_POLICY,
        mode=FreezeMode.FULL,
    )
    assert expiry.state.multiplier == 1
    assert expiry.state.until_utc_ns == capped.until_utc_ns
    assert expiry.change is None


def test_symbol_missing_quality_and_full_freeze_cannot_start_a_new_throttle() -> None:
    missing = symbol_throttle_step(
        symbol_state(),
        symbol_observation(1, incident=None),
        policy=SYMBOL_POLICY,
        mode=FreezeMode.OFF,
    )
    assert missing.change is None
    assert missing.holds == (DecayHold.QUALITY_FACTS_MISSING,)
    frozen = symbol_throttle_step(
        symbol_state(),
        symbol_observation(1, incident=True),
        policy=SYMBOL_POLICY,
        mode=FreezeMode.FULL,
    )
    assert frozen.change is None
    assert frozen.holds == (DecayHold.FREEZE_BLOCKED,)


@pytest.mark.parametrize("expiry", [False, True], ids=["known-reduction", "authorised-expiry"])
def test_original_symbol_expiry_survives_missing_legacy_span_and_replayed_quality(
    expiry: bool,
) -> None:
    until = UTC + 7 * DAY_NS
    original = SymbolSnapshot(
        symbol="BTCUSDT",
        multiplier=D("0.5"),
        started_utc_ns=None,
        until_utc_ns=until,
        duration_ns=None,
        max_duration_ns=None,
        last_order=1,
    )
    policy = SymbolPolicy(**(SYMBOL_POLICY.model_dump() | {"multiplier": D(0)}))
    observed = symbol_observation(
        1 if expiry else 2,
        utc=until if expiry else UTC + 1,
        attempts=None,
        hits=None,
        incident=None if expiry else True,
        rejects=None,
        integrity=None,
    )
    result = symbol_throttle_step(
        original, observed, policy=policy, mode=FreezeMode.FULL if expiry else FreezeMode.HOLD
    )
    assert result.state.until_utc_ns == until
    assert result.state.started_utc_ns is None
    if expiry:
        assert result.state.multiplier == 1
        assert result.state.last_order == original.last_order
        assert result.change is None
    else:
        assert result.state.multiplier == 0
        assert isinstance(result.change, SymbolChange)
        assert (result.change.old, result.change.new, result.change.until_ns) == (
            D("0.5"),
            D(0),
            until,
        )
        assert result.holds == (DecayHold.ELAPSED_MISSING,)


def recovery_observation(
    original: RuleSnapshot,
    index: int,
    *,
    source: Literal["BOOK", "SHADOW"],
    days: int | None,
    value: Decimal = THREE,
    thinning: str | None = "original-independent-thinning",
) -> RecoveryObservation:
    start = original.last_order + 1
    order = original.last_order + index
    evidence = fresh(start=start, through=order, observations=index, days=days, latest=value)
    return RecoveryObservation(
        order=order,
        recorded_utc_ns=UTC - index,
        source_ref=f"original-recovery-observation-{order}",
        source=source,
        value_r=value,
        thinning_ref=thinning if source == "SHADOW" else None,
        evidence=evidence,
        shrunk_mean_r=shrink(value, D(1), D(index), D("0.1"), D(180)).mean,
        book_trades=index if source == "BOOK" else 0,
    )


def test_throttled_recovery_restarts_upper_at_down_anchor_and_waits_three_days() -> None:
    original = driven_rule(RuleState.THROTTLED, clear_slow=True)
    recovery = RecoverySnapshot(anchor_order=0, upper=None, last_order=0)
    last_holds: tuple[DecayHold, ...] = ()
    for index in range(1, 31):
        observation = recovery_observation(original, index, source="BOOK", days=2)
        result = recovery_step(
            original,
            recovery,
            observation,
            policy=RECOVERY_POLICY,
            rule_policy=RULE_POLICY,
            control=control(),
            history=history(),
        )
        recovery = result.recovery
        last_holds = result.holds
        assert result.change is None
    assert recovery.anchor_order == original.changed_order
    assert recovery.upper is not None
    assert recovery.upper.observations == 30
    assert recovery.upper.alarm
    assert DecayHold.AGE_FLOOR in last_holds
    recovered = recovery_step(
        original,
        recovery,
        recovery_observation(original, 31, source="BOOK", days=3),
        policy=RECOVERY_POLICY,
        rule_policy=RULE_POLICY,
        control=control(),
        history=history(),
    )
    assert recovered.rule.state is RuleState.ACTIVE
    assert recovered.change is not None
    assert recovered.change.old_state is RuleState.THROTTLED
    assert recovered.change.new_state is RuleState.ACTIVE
    assert recovered.recovery.upper is None
    new_down = original
    for order in range(recovery.last_order + 1, recovery.last_order + 201):
        new_down = step_rule_state(
            new_down,
            rule_observation(order, RULE_ADVERSE),
            policy=RULE_POLICY,
            control=control(),
            history=history(),
            anytime=None,
        ).state
        if new_down.state is RuleState.OFF:
            break
    assert new_down.state is RuleState.OFF
    assert new_down.changed_order > recovery.last_order
    restarted = recovery_step(
        new_down,
        recovery,
        recovery_observation(new_down, 1, source="SHADOW", days=7),
        policy=RECOVERY_POLICY,
        rule_policy=RULE_POLICY,
        control=control(),
        history=history(),
    )
    assert restarted.change is None
    assert restarted.recovery.anchor_order == new_down.changed_order
    assert restarted.recovery.upper is not None
    assert restarted.recovery.upper.observations == 1


def off_recovery_prefix(count: int) -> tuple[RuleSnapshot, RecoverySnapshot]:
    original = driven_rule(RuleState.OFF)
    recovery = RecoverySnapshot(anchor_order=0, upper=None, last_order=0)
    for index in range(1, count + 1):
        result = recovery_step(
            original,
            recovery,
            recovery_observation(original, index, source="SHADOW", days=7),
            policy=RECOVERY_POLICY,
            rule_policy=RULE_POLICY,
            control=control(),
            history=history(),
        )
        assert result.change is None
        recovery = result.recovery
    return original, recovery


def test_off_recovery_needs_100_actual_thinned_shadow_updates_and_starts_probation_fir() -> None:
    original, recovery = off_recovery_prefix(99)
    assert recovery.upper is not None
    assert recovery.upper.observations == 99
    last = recovery_observation(original, 100, source="SHADOW", days=7)
    recovered = recovery_step(
        original,
        recovery,
        last,
        policy=RECOVERY_POLICY,
        rule_policy=RULE_POLICY,
        control=control(),
        history=history(),
    )
    assert recovered.rule.state is RuleState.PROBATION
    assert recovered.change is not None
    assert recovered.change.new == D("0.5")
    assert recovered.reason is ReasonCode.RECOVERY_PROBATION
    assert recovered.rule.slow is not None
    assert original.slow is not None
    assert recovered.rule.slow.cusum.h == original.slow.cusum.h
    assert recovered.rule.slow.cusum.score == quantize(original.slow.cusum.h / 2)
    assert recovered.rule.slow.cusum.observations == 0
    assert recovered.recovery.upper is None


@pytest.mark.parametrize(
    "failure", ["book", "thinning", "elapsed", "days", "latest", "hold", "loss", "ages"]
)
def test_off_recovery_keeps_original_upper_evidence_but_blocks_missing_safety(failure: str) -> None:
    original, recovery = off_recovery_prefix(99)
    observation = recovery_observation(
        original,
        100,
        source="BOOK" if failure == "book" else "SHADOW",
        days=None if failure == "elapsed" else 6 if failure == "days" else 7,
        value=D(-1) if failure == "latest" else D(3),
        thinning=None if failure == "thinning" else "original-independent-thinning",
    )
    held = recovery_step(
        original,
        recovery,
        observation,
        policy=RECOVERY_POLICY,
        rule_policy=RULE_POLICY,
        control=control(
            mode=FreezeMode.HOLD if failure == "hold" else FreezeMode.OFF, loss=failure == "loss"
        ),
        history=None if failure == "ages" else history(),
    )
    assert held.rule == original
    assert held.change is None
    assert held.holds
    assert held.recovery.anchor_order == original.changed_order


def test_probation_recovery_requires_50_actual_book_observations_and_five_days_without_alarm() -> (
    None
):
    original = rule(RuleState.PROBATION)
    recovery = RecoverySnapshot(anchor_order=0, upper=None, last_order=0)
    for index in range(1, 51):
        down = step_rule_state(
            original,
            rule_observation(index, D(3)),
            policy=RULE_POLICY,
            control=control(),
            history=history(),
            anytime=None,
        )
        original = down.state
        observation = RecoveryObservation(
            order=index,
            recorded_utc_ns=UTC - index,
            source_ref=f"original-probation-book-{index}",
            source="BOOK",
            value_r=D(3),
            thinning_ref=None,
            evidence=fresh(start=1, through=index, observations=index, days=5),
            shrunk_mean_r=None,
            book_trades=index,
        )
        result = recovery_step(
            original,
            recovery,
            observation,
            policy=RECOVERY_POLICY,
            rule_policy=RULE_POLICY,
            control=control(),
            history=history(),
        )
        recovery = result.recovery
        if index < 50:
            assert result.change is None
        else:
            assert result.rule.state is RuleState.ACTIVE
            assert result.change is not None
            assert result.change.new == 1
            assert result.reason is ReasonCode.PROBATION_PASSED


def test_replayed_causal_order_does_not_update_any_decay_statistic() -> None:
    original = driven_rule(RuleState.THROTTLED)
    duplicate = step_rule_state(
        original,
        rule_observation(original.last_order, D(-3)),
        policy=RULE_POLICY,
        control=control(),
        history=history(),
        anytime=None,
    )
    assert duplicate.state == original
    assert duplicate.holds == (DecayHold.CAUSAL_ORDER_NOT_NEW,)
