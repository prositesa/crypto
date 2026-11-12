"""LE10 rollback triggers RB1-RB10 and the rollback quarantine (learn_rollback, PLAN 5.7).

Each trigger has a golden (a concrete fact set and its exact expected row and decision) and a
mutant: the trigger's evaluator replaced by one that never fires, which turns that golden RED
(lesson 81). Boundary neighbours (a value exactly at the threshold) are CLEAR, so a >= mutant of
a > comparison is RED too. Absent facts are MISSING, never CLEAR and never FIRED.

The seeded world measures, for the paired-CUSUM form of RB2 within a 500-pair window,
P(rollback | change worse by 0.15R) >= 0.95. It is sized from support/sizes.py (repetitions // 20:
20 in the gate, 200 at thorough scale); worse streams stop at their first rollback, so it stays
small. P(false rollback | change better by 0.10R) <= 0.10 runs every stream the full 500 pairs
and needs hundreds of them to resolve near its bound; that measurement is LH1's.
"""

from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from typing import Any, Final

import pytest

from tests.unit.learn.support.sizes import active_world_sizes
from tests.unit.learn.support.worlds import gaussian
from tests.unit.learn.test_learn_static import learn_modules
from trader_domain import learn_rollback
from trader_domain.learn_rollback import (
    DAY_NS,
    QUARANTINE_WINDOW_NS,
    TRIGGER_ORDER,
    ProbationFacts,
    RollbackAction,
    RollbackDecision,
    RollbackEvent,
    RollbackPolicy,
    RollbackScope,
    RollbackTrigger,
    TriggerRow,
    TriggerStatus,
    quarantine_after_rollbacks,
    rollback_triggers,
)
from trader_domain.learn_seq import CusumState
from trader_domain.learn_vocab import Direction, LearnLayer

D = Decimal
CHANGE: Final = "chg-a"
SCOPE_PEER: Final = "chg-b"
OTHER_SCOPE: Final = "chg-c"
EXECUTION: Final = "chg-exec"
H_THROTTLE: Final = D("14.0")
H_OFF: Final = D("20.0")
POLICY: Final = RollbackPolicy(
    policy_hash="cd" * 32,
    cost_ratio_max=D("1.5"),
    cost_min_fills=30,
    slip_cap_share_max=D("0.20"),
    brier_min_n_eff=D(50),
    ece_max=D("0.10"),
    freq_throttle=D(2),
    freq_rollback=D(3),
    flagged_share_max=D("0.30"),
)


def cusum(h: Decimal, score: Decimal) -> CusumState:
    return CusumState(
        reference_mean=D(0),
        sigma_ref=D(1),
        k=D("0.075"),
        h=h,
        upper=False,
        score=score,
        observations=200,
    )


BASE: Final[dict[str, Any]] = {
    "change_ref": CHANGE,
    "layer": LearnLayer.RULE_PARAM,
    "direction": Direction.LOOSEN,
    "in_probation": True,
    "scope_probation_loosens": (CHANGE, SCOPE_PEER),
    "all_probation_loosens": (CHANGE, SCOPE_PEER, OTHER_SCOPE),
    "execution_changes_in_probation": (EXECUTION,),
    "paired_cs_upper_r": D("0.2"),
    "cusum_throttle": cusum(H_THROTTLE, D(1)),
    "cusum_off": cusum(H_OFF, D(1)),
    "drawdown_r": D("1.0"),
    "drawdown_p99_r": D("2.0"),
    "cost_ratio": D("1.0"),
    "cost_fills": 40,
    "slip_cap_hits": 5,
    "entries": 100,
    "scope_incidents": 0,
    "p4_trip_or_latch": False,
    "brier_skill_lcb": D("0.02"),
    "brier_n_eff": D(80),
    "ece": D("0.05"),
    "trades_24h": 10,
    "predicted_trades_24h": D(10),
    "probation_trades": 100,
    "flagged_trades": 10,
}


def facts(**changes: Any) -> ProbationFacts:
    return ProbationFacts(**(BASE | changes))


def row_of(decision: RollbackDecision, trigger: RollbackTrigger) -> TriggerRow:
    return decision.rows[TRIGGER_ORDER.index(trigger)]


def test_the_healthy_base_fires_nothing_and_is_complete() -> None:
    decision = rollback_triggers(facts(), policy=POLICY)
    assert tuple(row.trigger for row in decision.rows) == TRIGGER_ORDER
    statuses = {row.trigger: row.status for row in decision.rows}
    assert statuses == {
        trigger: TriggerStatus.NOT_APPLICABLE
        if trigger in (RollbackTrigger.RB3, RollbackTrigger.RB8)
        else TriggerStatus.CLEAR
        for trigger in TRIGGER_ORDER
    }
    assert decision.component_action is RollbackAction.NONE
    assert decision.rollback_refs == decision.revert_refs == ()
    assert decision.complete
    assert not decision.pause_clock
    assert not decision.raise_cost_model
    assert decision.policy_hash == POLICY.policy_hash


# trigger -> (fact changes, row action, row scope, component action, rollback refs, revert refs)
Golden = tuple[
    dict[str, Any], RollbackAction, RollbackScope, RollbackAction, tuple[str, ...], tuple[str, ...]
]
GOLDENS: Final[dict[RollbackTrigger, Golden]] = {
    RollbackTrigger.RB1: (
        {"paired_cs_upper_r": D("-0.01")},
        RollbackAction.ROLLBACK,
        RollbackScope.COMPONENT,
        RollbackAction.ROLLBACK,
        (CHANGE,),
        (),
    ),
    RollbackTrigger.RB2: (
        {"cusum_throttle": cusum(H_THROTTLE, D("14.000000000001"))},
        RollbackAction.ROLLBACK,
        RollbackScope.COMPONENT,
        RollbackAction.ROLLBACK,
        (CHANGE,),
        (),
    ),
    RollbackTrigger.RB3: (
        {"in_probation": False, "cusum_off": cusum(H_OFF, D(21))},
        RollbackAction.OFF,
        RollbackScope.COMPONENT,
        RollbackAction.OFF,
        (),
        (),
    ),
    RollbackTrigger.RB4: (
        {"drawdown_r": D("2.01")},
        RollbackAction.ROLLBACK,
        RollbackScope.COMPONENT,
        RollbackAction.ROLLBACK,
        (CHANGE,),
        (),
    ),
    RollbackTrigger.RB5: (
        {"cost_ratio": D("1.51"), "cost_fills": 30},
        RollbackAction.ROLLBACK,
        RollbackScope.EXECUTION_CHANGES,
        RollbackAction.NONE,
        (EXECUTION,),
        (),
    ),
    RollbackTrigger.RB6: (
        {"scope_incidents": 1},
        RollbackAction.ROLLBACK,
        RollbackScope.SCOPE_PROBATION_LOOSENS,
        RollbackAction.ROLLBACK,
        (CHANGE, SCOPE_PEER),
        (),
    ),
    RollbackTrigger.RB7: (
        {"p4_trip_or_latch": True},
        RollbackAction.ROLLBACK,
        RollbackScope.ALL_PROBATION_LOOSENS,
        RollbackAction.ROLLBACK,
        (CHANGE, SCOPE_PEER, OTHER_SCOPE),
        (),
    ),
    RollbackTrigger.RB8: (
        {
            "layer": LearnLayer.BRAIN_CALIBRATION,
            "brier_skill_lcb": D("-0.01"),
            "brier_n_eff": D(50),
        },
        RollbackAction.REVERT,
        RollbackScope.COMPONENT,
        RollbackAction.REVERT,
        (),
        (CHANGE,),
    ),
    RollbackTrigger.RB9: (
        {"trades_24h": 31},
        RollbackAction.ROLLBACK,
        RollbackScope.COMPONENT,
        RollbackAction.ROLLBACK,
        (CHANGE,),
        (),
    ),
    RollbackTrigger.RB10: (
        {"flagged_trades": 31},
        RollbackAction.PAUSE_CLOCK,
        RollbackScope.PROBATION_CLOCK,
        RollbackAction.NONE,
        (),
        (),
    ),
}


def check_golden(trigger: RollbackTrigger) -> None:
    changes, action, scope, component, rollback, revert = GOLDENS[trigger]
    decision = rollback_triggers(facts(**changes), policy=POLICY)
    row = row_of(decision, trigger)
    assert row.status is TriggerStatus.FIRED
    assert (row.action, row.scope) == (action, scope)
    assert decision.component_action is component
    assert decision.rollback_refs == rollback
    assert decision.revert_refs == revert
    assert decision.pause_clock is (trigger is RollbackTrigger.RB10)
    assert decision.raise_cost_model is (trigger is RollbackTrigger.RB5)
    assert decision.complete
    others = [r.trigger for r in decision.rows if r.status is TriggerStatus.FIRED]
    assert others == [trigger]


@pytest.mark.parametrize("trigger", TRIGGER_ORDER, ids=str)
def test_trigger_golden(trigger: RollbackTrigger) -> None:
    check_golden(trigger)


def _never_fires(
    original: Callable[[ProbationFacts, RollbackPolicy], TriggerRow],
) -> Callable[[ProbationFacts, RollbackPolicy], TriggerRow]:
    def mutant(row_facts: ProbationFacts, policy: RollbackPolicy) -> TriggerRow:
        row = original(row_facts, policy)
        if row.status is not TriggerStatus.FIRED:
            return row
        return replace(
            row, status=TriggerStatus.CLEAR, action=RollbackAction.NONE, scope=RollbackScope.NONE
        )

    return mutant


@pytest.mark.parametrize("trigger", TRIGGER_ORDER, ids=str)
def test_trigger_mutant_turns_its_golden_red(
    trigger: RollbackTrigger, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = f"_rb{trigger.value[2:]}"
    monkeypatch.setattr(learn_rollback, name, _never_fires(getattr(learn_rollback, name)))
    with pytest.raises(AssertionError):
        check_golden(trigger)


@pytest.mark.parametrize(
    ("trigger", "changes"),
    [
        (RollbackTrigger.RB1, {"paired_cs_upper_r": D(0)}),
        (RollbackTrigger.RB2, {"cusum_throttle": cusum(H_THROTTLE, H_THROTTLE)}),
        (RollbackTrigger.RB3, {"in_probation": False, "cusum_off": cusum(H_OFF, H_OFF)}),
        (RollbackTrigger.RB4, {"drawdown_r": D("2.0")}),
        (RollbackTrigger.RB5, {"cost_ratio": D("1.5"), "cost_fills": 30}),
        (RollbackTrigger.RB5, {"cost_ratio": D("9"), "cost_fills": 29}),
        (RollbackTrigger.RB5, {"slip_cap_hits": 20, "entries": 100}),
        (RollbackTrigger.RB5, {"slip_cap_hits": 0, "entries": 0}),
        (RollbackTrigger.RB6, {"scope_incidents": 0}),
        (RollbackTrigger.RB7, {"p4_trip_or_latch": False}),
        (
            RollbackTrigger.RB8,
            {"layer": LearnLayer.ROUTING, "brier_skill_lcb": D("-0.5"), "brier_n_eff": D(49)},
        ),
        (RollbackTrigger.RB8, {"layer": LearnLayer.BRAIN_WEIGHT, "ece": D("0.10")}),
        (RollbackTrigger.RB8, {"layer": LearnLayer.BRAIN_WEIGHT, "brier_skill_lcb": D(0)}),
        (RollbackTrigger.RB9, {"trades_24h": 20}),
        (RollbackTrigger.RB10, {"flagged_trades": 30}),
        (RollbackTrigger.RB10, {"probation_trades": 0, "flagged_trades": 0}),
    ],
)
def test_threshold_neighbour_is_clear(trigger: RollbackTrigger, changes: dict[str, Any]) -> None:
    decision = rollback_triggers(facts(**changes), policy=POLICY)
    assert row_of(decision, trigger).status is TriggerStatus.CLEAR
    assert decision.component_action is RollbackAction.NONE
    assert decision.rollback_refs == decision.revert_refs == ()


@pytest.mark.parametrize(
    ("changes", "action", "ratio"),
    [
        ({"trades_24h": 21}, RollbackAction.THROTTLE, D("2.1")),
        ({"trades_24h": 30}, RollbackAction.THROTTLE, D("3")),
        ({"trades_24h": 31}, RollbackAction.ROLLBACK, D("3.1")),
    ],
)
def test_rb9_throttles_above_twice_and_rolls_back_above_three_times(
    changes: dict[str, Any], action: RollbackAction, ratio: Decimal
) -> None:
    decision = rollback_triggers(facts(**changes), policy=POLICY)
    row = row_of(decision, RollbackTrigger.RB9)
    assert row.action is action
    assert decision.component_action is action
    assert decision.rollback_refs == ((CHANGE,) if action is RollbackAction.ROLLBACK else ())
    assert dict(row.measured)["trade_ratio"] == ratio


def test_rb2_throttles_after_probation_and_rb3_is_not_applicable_in_probation() -> None:
    after = rollback_triggers(
        facts(in_probation=False, cusum_throttle=cusum(H_THROTTLE, D(15))), policy=POLICY
    )
    assert row_of(after, RollbackTrigger.RB2).action is RollbackAction.THROTTLE
    assert after.component_action is RollbackAction.THROTTLE
    assert after.rollback_refs == ()
    during = rollback_triggers(facts(cusum_off=cusum(H_OFF, D(21))), policy=POLICY)
    assert row_of(during, RollbackTrigger.RB3).status is TriggerStatus.NOT_APPLICABLE
    assert dict(row_of(during, RollbackTrigger.RB3).measured)["score"] == D(21)
    assert during.component_action is RollbackAction.NONE


def test_rb10_pauses_the_clock_never_rolls_back_and_is_inert_after_probation() -> None:
    paused = rollback_triggers(facts(flagged_trades=100), policy=POLICY)
    assert paused.pause_clock
    assert paused.rollback_refs == paused.revert_refs == ()
    assert paused.component_action is RollbackAction.NONE
    after = rollback_triggers(facts(in_probation=False, flagged_trades=100), policy=POLICY)
    assert row_of(after, RollbackTrigger.RB10).status is TriggerStatus.NOT_APPLICABLE
    assert not after.pause_clock


def test_rb5_slippage_part_fires_on_the_execution_changes() -> None:
    slip = rollback_triggers(facts(slip_cap_hits=21), policy=POLICY)
    assert row_of(slip, RollbackTrigger.RB5).status is TriggerStatus.FIRED
    assert dict(row_of(slip, RollbackTrigger.RB5).measured)["slip_cap_share"] == D("0.21")
    assert slip.rollback_refs == (EXECUTION,)


def _cost_model_decision(direction: Direction) -> RollbackDecision:
    return rollback_triggers(
        facts(
            layer=LearnLayer.COST_MODEL,
            direction=direction,
            cost_ratio=D(2),
            execution_changes_in_probation=(),
        ),
        policy=POLICY,
    )


def check_cost_lower_is_rolled_back() -> None:
    # PLAN L8 row: a LOOSEN lowers a cost. RB5 (cost above 1.5x the model) rolls it back.
    lower = _cost_model_decision(Direction.LOOSEN)
    assert row_of(lower, RollbackTrigger.RB5).status is TriggerStatus.FIRED
    assert lower.rollback_refs == (CHANGE,)
    assert lower.component_action is RollbackAction.ROLLBACK
    assert lower.raise_cost_model


def check_cost_raise_is_kept() -> None:
    # PLAN L8 row: a TIGHTEN raises a cost; PLAN 5.7: RB5 raises L8 and a rollback is a TIGHTEN.
    # Rolling back a cost raise would lower the model while asking to raise it.
    raise_ = _cost_model_decision(Direction.TIGHTEN)
    assert row_of(raise_, RollbackTrigger.RB5).status is TriggerStatus.FIRED
    assert raise_.rollback_refs == ()
    assert CHANGE not in raise_.rollback_refs
    assert raise_.component_action is RollbackAction.NONE
    assert raise_.raise_cost_model


def test_rb5_rolls_back_a_cost_model_lower_in_probation() -> None:
    check_cost_lower_is_rolled_back()


def test_rb5_never_rolls_back_a_cost_model_raise() -> None:
    check_cost_raise_is_kept()


def test_rb5_mutant_without_the_direction_check_turns_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = learn_rollback._targets

    def mutant(row: TriggerRow, row_facts: ProbationFacts) -> frozenset[str]:
        return original(row, replace(row_facts, direction=Direction.LOOSEN))

    monkeypatch.setattr(learn_rollback, "_targets", mutant)
    check_cost_lower_is_rolled_back()
    with pytest.raises(AssertionError):
        check_cost_raise_is_kept()


def test_rb5_mutant_without_the_cost_model_target_turns_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = learn_rollback._targets

    def mutant(row: TriggerRow, row_facts: ProbationFacts) -> frozenset[str]:
        return original(row, replace(row_facts, layer=LearnLayer.RULE_PARAM))

    monkeypatch.setattr(learn_rollback, "_targets", mutant)
    check_cost_raise_is_kept()
    with pytest.raises(AssertionError):
        check_cost_lower_is_rolled_back()


def test_rb6_and_rb7_roll_back_without_a_floor_and_spare_other_scopes() -> None:
    empty = {"probation_trades": 0, "flagged_trades": 0, "cost_fills": 0}
    incident = rollback_triggers(facts(scope_incidents=1, **empty), policy=POLICY)
    assert incident.rollback_refs == (CHANGE, SCOPE_PEER)
    assert OTHER_SCOPE not in incident.rollback_refs
    trip = rollback_triggers(facts(p4_trip_or_latch=True, **empty), policy=POLICY)
    assert trip.rollback_refs == (CHANGE, SCOPE_PEER, OTHER_SCOPE)


def test_rb8_calibration_part_reverts_and_skips_non_brain_layers() -> None:
    ece = rollback_triggers(facts(layer=LearnLayer.BRAIN_WEIGHT, ece=D("0.11")), policy=POLICY)
    assert ece.revert_refs == (CHANGE,)
    assert ece.component_action is RollbackAction.REVERT
    rule = rollback_triggers(facts(ece=D("0.9"), brier_skill_lcb=D(-1)), policy=POLICY)
    assert row_of(rule, RollbackTrigger.RB8).status is TriggerStatus.NOT_APPLICABLE
    assert rule.revert_refs == ()


def test_off_outranks_rollback_for_the_component() -> None:
    decision = rollback_triggers(
        facts(in_probation=False, cusum_off=cusum(H_OFF, D(21)), paired_cs_upper_r=D(-1)),
        policy=POLICY,
    )
    assert decision.component_action is RollbackAction.OFF
    assert decision.rollback_refs == (CHANGE,)


@pytest.mark.parametrize(
    ("absent", "trigger", "layer"),
    [
        ("paired_cs_upper_r", RollbackTrigger.RB1, LearnLayer.RULE_PARAM),
        ("cusum_throttle", RollbackTrigger.RB2, LearnLayer.RULE_PARAM),
        ("drawdown_r", RollbackTrigger.RB4, LearnLayer.RULE_PARAM),
        ("drawdown_p99_r", RollbackTrigger.RB4, LearnLayer.RULE_PARAM),
        ("cost_ratio", RollbackTrigger.RB5, LearnLayer.RULE_PARAM),
        ("cost_fills", RollbackTrigger.RB5, LearnLayer.RULE_PARAM),
        ("slip_cap_hits", RollbackTrigger.RB5, LearnLayer.RULE_PARAM),
        ("entries", RollbackTrigger.RB5, LearnLayer.RULE_PARAM),
        ("scope_incidents", RollbackTrigger.RB6, LearnLayer.RULE_PARAM),
        ("p4_trip_or_latch", RollbackTrigger.RB7, LearnLayer.RULE_PARAM),
        ("brier_skill_lcb", RollbackTrigger.RB8, LearnLayer.BRAIN_CALIBRATION),
        ("brier_n_eff", RollbackTrigger.RB8, LearnLayer.BRAIN_CALIBRATION),
        ("ece", RollbackTrigger.RB8, LearnLayer.BRAIN_CALIBRATION),
        ("trades_24h", RollbackTrigger.RB9, LearnLayer.RULE_PARAM),
        ("predicted_trades_24h", RollbackTrigger.RB9, LearnLayer.RULE_PARAM),
        ("probation_trades", RollbackTrigger.RB10, LearnLayer.RULE_PARAM),
        ("flagged_trades", RollbackTrigger.RB10, LearnLayer.RULE_PARAM),
    ],
)
def test_an_absent_fact_is_missing_never_clear_or_fired(
    absent: str, trigger: RollbackTrigger, layer: LearnLayer
) -> None:
    decision = rollback_triggers(facts(layer=layer, **{absent: None}), policy=POLICY)
    assert row_of(decision, trigger).status is TriggerStatus.MISSING
    assert decision.missing == (trigger,)
    assert not decision.complete
    assert decision.component_action is RollbackAction.NONE


def test_rb3_absent_after_probation_is_missing() -> None:
    decision = rollback_triggers(facts(in_probation=False, cusum_off=None), policy=POLICY)
    assert decision.missing == (RollbackTrigger.RB3,)


def test_a_firing_part_still_fires_while_its_sibling_part_is_absent() -> None:
    decision = rollback_triggers(facts(cost_ratio=None, slip_cap_hits=50), policy=POLICY)
    assert row_of(decision, RollbackTrigger.RB5).status is TriggerStatus.FIRED
    assert decision.missing == ()


@pytest.mark.parametrize(
    "changes",
    [
        {"paired_cs_upper_r": 0},
        {"cost_fills": True},
        {"cost_fills": -1},
        {"p4_trip_or_latch": 1},
        {"drawdown_r": D(-1)},
        {"ece": D("1.1")},
        {"predicted_trades_24h": D(0)},
        {"slip_cap_hits": 101},
        {"flagged_trades": 101},
        {"change_ref": ""},
        {"layer": "RULE_PARAM"},
        {"in_probation": None},
        {"scope_probation_loosens": [CHANGE]},
        {"scope_probation_loosens": (CHANGE, CHANGE)},
        {"scope_probation_loosens": (SCOPE_PEER,)},
        {"scope_probation_loosens": (CHANGE, "chg-zz")},
        {"cusum_throttle": replace(cusum(H_THROTTLE, D(1)), upper=True)},
        {"cusum_off": cusum(H_THROTTLE, D(1))},
        {"paired_cs_upper_r": D("NaN")},
    ],
)
def test_malformed_facts_are_refused(changes: dict[str, Any]) -> None:
    with pytest.raises((TypeError, ValueError)):
        facts(**changes)


def test_the_valid_neighbour_of_the_refused_scope_list_is_accepted() -> None:
    # The LOOSEN-in-scope refusal above is the guard, not an unrelated refusal: the same list
    # for a TIGHTEN (no probation membership required) constructs.
    accepted = facts(direction=Direction.TIGHTEN, scope_probation_loosens=(SCOPE_PEER,))
    assert accepted.scope_probation_loosens == (SCOPE_PEER,)


@pytest.mark.parametrize(
    "changes",
    [
        {"policy_hash": "CD" * 32},
        {"cost_min_fills": 0},
        {"slip_cap_share_max": D(1)},
        {"freq_throttle": D(3)},
        {"freq_throttle": D("0.5")},
        {"ece_max": D("0.1") * 0},
        {"cost_ratio_max": 1},
    ],
)
def test_malformed_policy_is_refused(changes: dict[str, Any]) -> None:
    with pytest.raises((TypeError, ValueError)):
        replace(POLICY, **changes)


def test_rollback_triggers_refuses_foreign_inputs() -> None:
    with pytest.raises(TypeError):
        rollback_triggers(BASE, policy=POLICY)  # type: ignore[arg-type]


# --- quarantine -----------------------------------------------------------------------------

VECTOR: Final = "ab" * 32
OTHER_VECTOR: Final = "ef" * 32
NOW: Final = 400 * DAY_NS


def check_quarantine_boundary() -> None:
    edge = RollbackEvent(VECTOR, NOW - 30 * DAY_NS)
    latest = RollbackEvent(VECTOR, NOW - DAY_NS)
    verdict = quarantine_after_rollbacks((edge, latest), VECTOR, NOW)
    assert verdict.rollbacks_in_window == 2
    assert verdict.quarantined
    outside = quarantine_after_rollbacks(
        (RollbackEvent(VECTOR, NOW - 30 * DAY_NS - 1), latest), VECTOR, NOW
    )
    assert outside.rollbacks_in_window == 1
    assert not outside.quarantined


def test_two_rollbacks_within_30_days_quarantine_the_vector() -> None:
    check_quarantine_boundary()
    assert QUARANTINE_WINDOW_NS == 30 * DAY_NS


def test_quarantine_mutant_window_turns_the_boundary_red(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(learn_rollback, "QUARANTINE_WINDOW_NS", 29 * DAY_NS)
    with pytest.raises(AssertionError):
        check_quarantine_boundary()


def test_quarantine_counts_only_the_same_hash_and_reports_its_window() -> None:
    history = (RollbackEvent(VECTOR, NOW - DAY_NS), RollbackEvent(OTHER_VECTOR, NOW - 2))
    verdict = quarantine_after_rollbacks(history, VECTOR, NOW)
    assert verdict.rollbacks_in_window == 1
    assert not verdict.quarantined
    assert verdict.window_start_ns == NOW - 30 * DAY_NS
    assert verdict.vector_hash == VECTOR


@pytest.mark.parametrize(
    ("history", "vector"),
    [
        ((RollbackEvent(VECTOR, NOW + 1),), VECTOR),
        ((RollbackEvent(VECTOR, NOW - 5), RollbackEvent(VECTOR, NOW - 5)), VECTOR),
        (((VECTOR, NOW - 5),), VECTOR),
        ((), "AB" * 32),
        ("ab", VECTOR),
    ],
)
def test_quarantine_refuses_future_replayed_or_foreign_history(history: Any, vector: str) -> None:
    with pytest.raises((TypeError, ValueError)):
        quarantine_after_rollbacks(history, vector, NOW)


# --- seeded paired-CUSUM world -------------------------------------------------------------

# sd(d) 0.63R is the quant SIM figure the PLAN quotes for paired d (section 6, range 0.5-0.8R);
# the detector is RB2's FIR slow CUSUM at ARL0 600 (learn.decay.arl0_throttle), reference 0
# and adverse shift 0.15R (learn.decay.shift_R).

WINDOW: Final = 500
SHIFT_R: Final = D("0.15")
SIGMA_D: Final = D("0.63")
ARL0_THROTTLE: Final = D(600)


def _rolled_back_within_window(seed: int, *, trial: str, mean: Decimal) -> bool:
    state = CusumState.register(
        mu_ref=D(0), mu_bad=-SHIFT_R, sigma_ref=SIGMA_D, arl0=ARL0_THROTTLE, fir=True
    )
    stream = gaussian(seed, trial=trial, mean=mean, sd=SIGMA_D)
    for _ in range(WINDOW):
        state = state.update(next(stream))
        decision = rollback_triggers(facts(cusum_throttle=state), policy=POLICY)
        if CHANGE in decision.rollback_refs:
            return True
    return False


def check_worse_change_is_rolled_back(repetitions: int) -> None:
    worse = sum(
        _rolled_back_within_window(7, trial=f"worse-{i}", mean=-SHIFT_R) for i in range(repetitions)
    )
    assert D(worse) >= D("0.95") * repetitions, (worse, repetitions)


def test_paired_cusum_world_rolls_back_a_worse_change_within_500_pairs() -> None:
    # P(false rollback | better by 0.10R) <= 0.10 needs a few hundred full 500-pair streams to
    # resolve near its bound, beyond the gate budget of support/sizes.py: it is LH1's.
    check_worse_change_is_rolled_back(active_world_sizes().repetitions // 20)


def test_paired_cusum_world_mutant_without_rb2_turns_red(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(learn_rollback, "_rb2", _never_fires(learn_rollback._rb2))
    with pytest.raises(AssertionError):
        check_worse_change_is_rolled_back(2)


def test_the_new_module_is_in_the_static_scan() -> None:
    assert "learn_rollback.py" in {path.name for path in learn_modules()}
