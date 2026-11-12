"""LR-T05 (the LR-32 direction register) and the kernel part of LR-T01 (the LR-44 demotion pin).

The key tables below are transcribed here from ``docs/LEARNING_RESEARCH.md`` 8.3, 8.5 and the LR-32
register, independently of the module under test, so a row dropped or flipped in the module turns
a test RED. Every control runs its subject on a concrete input; its docstring names one mutant of
the subject that turns it RED.
"""

import importlib
import importlib.util
from decimal import Decimal
from itertools import pairwise

import pytest
from hypothesis import given
from hypothesis import strategies as st

from trader_domain.promo_pin import (
    MEMBER_REQUIRED,
    NOT_REQUIRED,
    NOWORSE_MARGIN_KEY,
    NS_PER_SECOND,
    REGISTER,
    STAGES,
    DemotionPin,
    Direction,
    LoosenWhen,
    PolicyChange,
    PolicyValue,
    WaiverNotPermittedError,
    classify_policy_change,
    counted_evaluations,
    counts_toward_persistence,
    demotion_pin,
    direction,
    effective_values,
    policy_directions,
)

GATES = (
    "lab_to_paper",
    "observe_to_paper",
    "paper_to_shadow",
    "shadow_to_controlled_live",
    "controlled_live_to_full_live",
)
COOLDOWN = "promo.cooldown_s.after_demotion"
DWELL_PAPER = "promo.min_dwell_s.PAPER"
DURATION_KEYS = (
    COOLDOWN,
    DWELL_PAPER,
    "promo.min_dwell_s.SHADOW",
    "promo.min_dwell_s.CONTROLLED_LIVE",
    "promo.eval_interval_s",
)

# LOOSEN when the value falls (register rows 1, 3 and 6).
FALLS_PLAIN = (
    "promo.ci_level",
    "promo.persistence_windows",
    *DURATION_KEYS,
    *(f"promo.gate.{g}.{s}" for g in GATES for s in ("min_trades", "min_days")),
    *(f"promo.gate.{g}.min_distinct_regimes" for g in GATES),
    "promo.demote.exec_incidents.window_days",
    "promo.retire.window_days",
)
FALLS_CRITERIA = (
    *(f"promo.gate.{g}.min_expectancy_lcb_R" for g in GATES),
    "promo.gate.vs_champion.min_improvement",
    "promo.gate.lab_to_paper.require.oos_expectancy_lcb_R",
    "promo.gate.lab_to_paper.require.wf_positive_window_fraction",
    "promo.gate.lab_to_paper.require.wf_degradation_ratio",
    "promo.gate.lab_to_paper.require.param_stability_ratio",
    "promo.gate.lab_to_paper.require.stress_expectancy_lcb_R",
    "promo.gate.lab_to_paper.require.dsr_min",
)
# LOOSEN when the value rises (register rows 2, 4 and 5).
RISES_PLAIN = (
    "promo.tail_q",
    "promo.max_concurrent_challengers",
    "promo.alloc.CONTROLLED_LIVE.cap_fraction",
    "promo.alloc.FULL_LIVE.cap_fraction",
    "promo.handover.champion_share",
    "promo.retire.max_demotions",
    "promo.demote.drawdown.soft_fraction",
    "promo.demote.drawdown.hard_fraction",
    "promo.demote.expectancy.arl0_trades",
    "promo.demote.exec_incidents.max",
    "promo.demote.protection_failures.max",
    "promo.demote.aal.max_hours",
    "promo.demote.dq.max_hours",
    "promo.demote.slip_error",
    "promo.demote.flatten_after_s",
)
RISES_CRITERIA = (
    *(
        f"promo.gate.{g}.{s}"
        for g in GATES
        for s in ("max_drawdown_fraction", "max_slippage_model_error", "max_unresolved_incidents")
    ),
    # 8.3 gives the no-worse veto ONE margin ("at margin 0.10 relative"), register row 2
    "promo.gate.vs_champion.noworse_metrics",
    "promo.gate.lab_to_paper.require.mc_drawdown_pctl_fraction",
    "promo.gate.lab_to_paper.require.baseline_p",
    "promo.gate.lab_to_paper.require.pbo_max",
    "promo.gate.lab_to_paper.require.leakage_flags",
)
# Ordered choices, (tightest, loosest) (register rows 7 and 8).
CHOICES: dict[str, tuple[str, str]] = {
    **{
        f"promo.demote.{t}.action": ("PAPER", "ONE_RUNG")
        for t in (
            "drawdown",
            "expectancy",
            "exec_incidents",
            "protection_failures",
            "aal",
            "dq",
            "slip_error",
        )
    },
    "promo.demote.open_positions_policy": ("FLATTEN_AFTER", "MANAGE_ONLY"),
}
# The members of noworse_metrics (8.3): REQUIRED, or waived / removed (register row 9: LOOSEN).
MEMBERS = (
    "promo.gate.vs_champion.noworse_metrics.drawdown",
    "promo.gate.vs_champion.noworse_metrics.tail_cvar",
    "promo.gate.vs_champion.noworse_metrics.fee_slippage_drag",
    "promo.gate.vs_champion.noworse_metrics.stability",
    "promo.gate.vs_champion.noworse_metrics.regime_robustness",
)
FALLS_KEYS = (*FALLS_PLAIN, *FALLS_CRITERIA)
RISES_KEYS = (*RISES_PLAIN, *RISES_CRITERIA)
NUMERIC_KEYS = (*FALLS_KEYS, *RISES_KEYS)
CRITERIA = (*FALLS_CRITERIA, *RISES_CRITERIA, *MEMBERS)
NOT_WAIVABLE = (*FALLS_PLAIN, *RISES_PLAIN, *CHOICES)
ALL_KEYS = (*NUMERIC_KEYS, *CHOICES, *MEMBERS)

NUMBERS = st.decimals(min_value=-1000, max_value=1000, places=4)
UNKNOWN_KEYS = st.text(min_size=1, max_size=30).filter(lambda key: key not in REGISTER)
HORIZON_S = 1_209_600


def looser(key: str, value: Decimal) -> Decimal:
    return value - 1 if key in FALLS_KEYS else value + 1


def tighter(key: str, value: Decimal) -> Decimal:
    return value + 1 if key in FALLS_KEYS else value - 1


def policy_p1() -> dict[str, PolicyValue]:
    """A complete policy: every key of the register with a tight value."""
    policy: dict[str, PolicyValue] = dict.fromkeys(NUMERIC_KEYS, Decimal(10))
    policy.update({key: choice[0] for key, choice in CHOICES.items()})
    policy.update(dict.fromkeys(MEMBERS, MEMBER_REQUIRED))
    policy[COOLDOWN] = Decimal(HORIZON_S)
    policy[DWELL_PAPER] = Decimal(604_800)
    return policy


def policy_p2() -> dict[str, PolicyValue]:
    """P1 with EVERY key moved in its LOOSEN direction (LR-T01): durations 0, criteria waived."""
    policy: dict[str, PolicyValue] = {key: Decimal(9) for key in FALLS_PLAIN}
    policy.update(dict.fromkeys(DURATION_KEYS, Decimal(0)))
    policy.update(dict.fromkeys(RISES_PLAIN, Decimal(11)))
    policy.update(dict.fromkeys(CRITERIA, NOT_REQUIRED))
    policy.update({key: choice[1] for key, choice in CHOICES.items()})
    return policy


def test_every_key_of_8_3_and_8_5_has_exactly_its_register_row() -> None:
    """Mutant: delete any row of the module's register, or flip ``promo.tail_q`` to FALLS."""
    assert len(set(ALL_KEYS)) == len(ALL_KEYS)
    assert set(REGISTER) == set(ALL_KEYS)
    for key in FALLS_KEYS:
        assert REGISTER[key].loosen_when is LoosenWhen.FALLS, key
    for key in RISES_KEYS:
        assert REGISTER[key].loosen_when is LoosenWhen.RISES, key
    for key, choice in CHOICES.items():
        assert REGISTER[key].loosen_when is LoosenWhen.ORDERED, key
        assert REGISTER[key].order == choice, key
    for key in MEMBERS:
        assert REGISTER[key].loosen_when is LoosenWhen.ORDERED, key
        assert REGISTER[key].order == (MEMBER_REQUIRED,), key
    assert {key for key, row in REGISTER.items() if row.waivable} == set(CRITERIA)


@given(st.sampled_from(NUMERIC_KEYS), NUMBERS, NUMBERS)
def test_a_numeric_key_loosens_one_way_and_tightens_the_other(
    key: str, a: Decimal, b: Decimal
) -> None:
    """Mutant: ``_rank`` returns ``value`` for a FALLS row (no sign flip)."""
    forward = direction(key, a, b)
    backward = direction(key, b, a)
    assert (forward is Direction.LOOSEN) == (backward is Direction.TIGHTEN)
    assert (forward is Direction.TIGHTEN) == (backward is Direction.LOOSEN)
    assert (forward is Direction.NEUTRAL) == (a == b)
    if a != b:
        b_is_looser = (b < a) if key in FALLS_KEYS else (b > a)
        assert forward is (Direction.LOOSEN if b_is_looser else Direction.TIGHTEN)


@pytest.mark.parametrize("key", ALL_KEYS)
def test_equal_values_are_neutral_on_every_register_key(key: str) -> None:
    """Mutant: ``direction`` returns LOOSEN when the ranks are equal."""
    value: PolicyValue = Decimal("0.5")
    if key in CHOICES:
        value = CHOICES[key][0]
    elif key in MEMBERS:
        value = MEMBER_REQUIRED
    assert direction(key, value, value) is Direction.NEUTRAL
    if isinstance(value, Decimal):
        assert direction(key, Decimal("0.5"), Decimal("0.50")) is Direction.NEUTRAL


@pytest.mark.parametrize(
    ("key", "old", "new"),
    [
        # LR-A9 readings
        ("promo.gate.lab_to_paper.require.wf_degradation_ratio", "0.5", "0.4"),
        ("promo.tail_q", "0.05", "0.10"),
        # "falls includes becoming more negative"
        ("promo.gate.paper_to_shadow.min_expectancy_lcb_R", "-0.10", "-0.20"),
        ("promo.gate.vs_champion.min_improvement", "0.0", "-0.01"),
        # one concrete case per remaining register row
        ("promo.ci_level", "0.95", "0.90"),
        ("promo.gate.shadow_to_controlled_live.max_drawdown_fraction", "0.12", "0.13"),
        ("promo.gate.lab_to_paper.require.pbo_max", "0.20", "0.25"),
        ("promo.demote.drawdown.hard_fraction", "0.15", "0.16"),
        ("promo.demote.flatten_after_s", "86400", "86401"),
        ("promo.demote.exec_incidents.window_days", "30", "29"),
        ("promo.retire.window_days", "90", "60"),
        ("promo.cooldown_s.after_demotion", "1209600", "0"),
    ],
)
def test_the_stated_loosen_direction_of_each_register_row(key: str, old: str, new: str) -> None:
    """Mutant: move the key to the opposite row of the module's register."""
    assert direction(key, Decimal(old), Decimal(new)) is Direction.LOOSEN
    assert direction(key, Decimal(new), Decimal(old)) is Direction.TIGHTEN


def test_a_shorter_evaluation_interval_is_a_loosen() -> None:
    """Mutant: ``promo.eval_interval_s`` registered as RISES."""
    key = "promo.eval_interval_s"
    assert direction(key, Decimal(86400), Decimal(3600)) is Direction.LOOSEN
    assert direction(key, Decimal(3600), Decimal(86400)) is Direction.TIGHTEN


@pytest.mark.parametrize("key", sorted(CHOICES))
def test_an_ordered_choice_loosens_towards_its_last_member(key: str) -> None:
    """Mutant: reverse the ``order`` tuple of the row."""
    tight, loose = CHOICES[key]
    assert direction(key, tight, loose) is Direction.LOOSEN
    assert direction(key, loose, tight) is Direction.TIGHTEN
    with pytest.raises(ValueError, match="is not one of"):
        direction(key, tight, "SOMETHING_ELSE")
    with pytest.raises(ValueError, match="is not one of"):
        direction(key, Decimal(1), tight)


@pytest.mark.parametrize("key", MEMBERS)
def test_a_noworse_member_loosens_when_waived_or_removed_and_holds_only_required(key: str) -> None:
    """Register row 9. Mutant: a member row built as RISES with a numeric margin (the earlier
    per-member margin shape), which refuses ``REQUIRED`` as not a number.
    """
    assert direction(key, MEMBER_REQUIRED, NOT_REQUIRED) is Direction.LOOSEN
    assert direction(key, MEMBER_REQUIRED, None) is Direction.LOOSEN
    assert direction(key, None, MEMBER_REQUIRED) is Direction.TIGHTEN
    assert direction(key, MEMBER_REQUIRED, MEMBER_REQUIRED) is Direction.NEUTRAL
    with pytest.raises(ValueError, match="is not one of"):
        direction(key, MEMBER_REQUIRED, "OPTIONAL")
    with pytest.raises(ValueError, match="is not one of"):
        direction(key, Decimal("0.10"), MEMBER_REQUIRED)


def test_the_noworse_margin_is_one_key_that_loosens_when_it_rises() -> None:
    """8.3 "at margin 0.10 relative". Mutant: the single margin row deleted (any change of the
    key the gate kernel reads would then be an unregistered LOOSEN, a tightening included).
    """
    assert NOWORSE_MARGIN_KEY == "promo.gate.vs_champion.noworse_metrics"
    assert direction(NOWORSE_MARGIN_KEY, Decimal("0.10"), Decimal("0.05")) is Direction.TIGHTEN
    assert direction(NOWORSE_MARGIN_KEY, Decimal("0.10"), Decimal("0.20")) is Direction.LOOSEN
    tightened = {**policy_p1(), NOWORSE_MARGIN_KEY: Decimal(9)}
    assert classify_policy_change(policy_p1(), tightened) is PolicyChange.TIGHTEN


# The policy keys the sibling gate kernel (slice r1a, ``trader_domain.promo_gate.POLICY_KEYS``)
# reads, transcribed from its source at origin/claude/p16-verdict-kernel-r1a.
GATE_KERNEL_KEYS = (
    "promo.gate.vs_champion.noworse_metrics",
    "promo.gate.vs_champion.min_improvement",
    "promo.tail_q",
    "promo.max_concurrent_challengers",
    "promo.ci_level",
    "promo.require_user_approval",
)
# No row in LR 8.3, 8.5 or the LR-32 register (section 9: under UD-17 there is no human approval
# step). Until the document gives it a row, it stays unregistered: fail-safe LOOSEN on any change.
UNREGISTERED_GATE_KERNEL_KEYS = ("promo.require_user_approval",)


def test_every_documented_key_the_gate_kernel_reads_has_a_register_row() -> None:
    """Cross-slice control. Mutant: the single margin row removed, or the kernel adding a key
    that has no row here (the equality with ``POLICY_KEYS`` turns RED once both slices are on
    one head).
    """
    if importlib.util.find_spec("trader_domain.promo_gate") is not None:
        gate = importlib.import_module("trader_domain.promo_gate")
        assert tuple(gate.POLICY_KEYS) == GATE_KERNEL_KEYS
    for key in GATE_KERNEL_KEYS:
        if key in UNREGISTERED_GATE_KERNEL_KEYS:
            assert key not in REGISTER, key
            assert direction(key, "ON", "OFF") is Direction.LOOSEN
            assert direction(key, "OFF", "ON") is Direction.LOOSEN
        else:
            assert key in REGISTER, key


@pytest.mark.parametrize("key", CRITERIA)
def test_waiving_or_removing_a_criterion_is_a_loosen(key: str) -> None:
    """Mutant: ``direction`` returns TIGHTEN when only the new value is waived."""
    value: PolicyValue = MEMBER_REQUIRED if key in MEMBERS else Decimal("0.25")
    assert direction(key, value, NOT_REQUIRED) is Direction.LOOSEN
    assert direction(key, value, None) is Direction.LOOSEN
    assert direction(key, NOT_REQUIRED, value) is Direction.TIGHTEN
    assert direction(key, None, value) is Direction.TIGHTEN
    assert direction(key, NOT_REQUIRED, None) is Direction.NEUTRAL
    assert direction(key, None, NOT_REQUIRED) is Direction.NEUTRAL
    assert direction(key, NOT_REQUIRED, NOT_REQUIRED) is Direction.NEUTRAL


@pytest.mark.parametrize("key", NOT_WAIVABLE)
def test_a_floor_protected_or_non_criterion_key_cannot_be_waived(key: str) -> None:
    """Mutant: mark the row ``waivable`` (``min_trades`` built from ``_FALLS_CRITERION``)."""
    value: PolicyValue = CHOICES[key][0] if key in CHOICES else Decimal(30)
    with pytest.raises(WaiverNotPermittedError):
        direction(key, value, NOT_REQUIRED)
    with pytest.raises(WaiverNotPermittedError):
        direction(key, NOT_REQUIRED, value)
    # removal is not a waiver: it is classed, fail-safe, as a LOOSEN
    assert direction(key, value, None) is Direction.LOOSEN


@given(UNKNOWN_KEYS, NUMBERS, NUMBERS)
def test_a_key_absent_from_the_register_is_a_loosen_on_any_change(
    key: str, a: Decimal, b: Decimal
) -> None:
    """Mutant: the unregistered branch compares the numbers and may return TIGHTEN."""
    expected = Direction.NEUTRAL if a == b else Direction.LOOSEN
    assert direction(key, a, b) is expected
    assert direction(key, b, a) is expected
    assert direction(key, a, None) is Direction.LOOSEN
    assert direction(key, None, a) is Direction.LOOSEN
    assert direction(key, a, "TEXT") is Direction.LOOSEN


@pytest.mark.parametrize("bad", [0.5, 1, True, Decimal("NaN"), Decimal("Infinity"), ""])
def test_a_value_that_is_not_an_exact_number_or_a_text_is_refused(bad: object) -> None:
    """Mutant: ``_checked`` lets a float (or a NaN) through to the comparison."""
    with pytest.raises((TypeError, ValueError)):
        direction("promo.ci_level", Decimal("0.95"), bad)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="is not a number"):
        direction("promo.ci_level", Decimal("0.95"), "HIGH")


MOVES = st.dictionaries(
    st.sampled_from(ALL_KEYS), st.sampled_from(("LOOSEN", "TIGHTEN")), max_size=len(ALL_KEYS)
)


def moved(base: dict[str, PolicyValue], moves: dict[str, str]) -> dict[str, PolicyValue]:
    """``base`` (every choice at its tight member) with each named key moved as told."""
    new = dict(base)
    for key, move in moves.items():
        old = base[key]
        if isinstance(old, Decimal):
            new[key] = looser(key, old) if move == "LOOSEN" else tighter(key, old)
        elif key in MEMBERS:
            new[key] = NOT_REQUIRED if move == "LOOSEN" else MEMBER_REQUIRED
        else:
            tight, loose = CHOICES[key]
            new[key] = loose if move == "LOOSEN" else tight
    return new


def mid_policy() -> dict[str, PolicyValue]:
    """A complete policy whose choices alternate, so each can move either way."""
    policy = policy_p1()
    for index, key in enumerate(sorted(CHOICES)):
        policy[key] = CHOICES[key][index % 2]
    return policy


@given(MOVES)
def test_a_policy_is_classed_from_the_directions_of_its_keys(moves: dict[str, str]) -> None:
    """Mutant: ``classify_policy_change`` returns LOOSEN whenever a LOOSEN is found (no MIXED)."""
    old = mid_policy()
    real: dict[str, str] = {}
    for key, move in moves.items():
        if key in CHOICES:
            tight, _ = CHOICES[key]
            # a choice has two members: from the tight one it can only loosen, and the reverse
            real[key] = "LOOSEN" if old[key] == tight else "TIGHTEN"
        elif key in MEMBERS:
            real[key] = "LOOSEN"  # every member starts REQUIRED: it can only be waived
        else:
            real[key] = move
    new = moved(old, real)
    kinds = set(real.values())
    if not kinds:
        expected = PolicyChange.NEUTRAL
    elif kinds == {"LOOSEN"}:
        expected = PolicyChange.LOOSEN
    elif kinds == {"TIGHTEN"}:
        expected = PolicyChange.TIGHTEN
    else:
        expected = PolicyChange.MIXED
    assert classify_policy_change(old, new) is expected
    directions = policy_directions(old, new)
    assert list(directions) == sorted(old)
    for key in old:
        assert directions[key].value == real.get(key, "NEUTRAL"), key


def test_the_five_policy_classes_on_concrete_policies() -> None:
    """Mutant: ``classify_policy_change`` treats ``old is None`` as an empty policy (LOOSEN)."""
    p1 = policy_p1()
    assert classify_policy_change(None, p1) is PolicyChange.BOOTSTRAP
    assert classify_policy_change(p1, dict(p1)) is PolicyChange.NEUTRAL
    assert classify_policy_change(p1, policy_p2()) is PolicyChange.LOOSEN
    assert classify_policy_change(policy_p2(), p1) is PolicyChange.TIGHTEN
    mixed = dict(p1)
    mixed["promo.ci_level"] = Decimal(9)  # falls: LOOSEN
    mixed["promo.tail_q"] = Decimal(9)  # falls: TIGHTEN
    assert classify_policy_change(p1, mixed) is PolicyChange.MIXED
    unknown = {**p1, "promo.new_key": Decimal(1)}
    assert classify_policy_change(p1, unknown) is PolicyChange.LOOSEN
    assert classify_policy_change(unknown, p1) is PolicyChange.LOOSEN
    with pytest.raises(WaiverNotPermittedError):
        classify_policy_change(None, {"promo.gate.paper_to_shadow.min_trades": NOT_REQUIRED})


def test_p2_moves_every_key_of_p1_in_its_loosen_direction() -> None:
    """Mutant: any register row flipped makes one key of P2 a TIGHTEN."""
    directions = policy_directions(policy_p1(), policy_p2())
    assert sorted(directions) == sorted(ALL_KEYS)
    assert set(directions.values()) == {Direction.LOOSEN}


# LR-44 / LR-T01 kernel

T_DEMOTE_NS = 5_000 * NS_PER_SECOND
HORIZON_NS = T_DEMOTE_NS + HORIZON_S * NS_PER_SECOND


def pin_p1() -> DemotionPin:
    return demotion_pin("P1", policy_p1(), T_DEMOTE_NS, "PAPER")


def test_the_pinned_policy_governs_until_the_horizon_and_the_current_one_after_it() -> None:
    """Mutants: ``now_ns < horizon`` (RED at the horizon itself); skip one LOOSEN key (RED on the
    listed keys); return the pinned values after the horizon (RED one second later).
    """
    p1, p2 = policy_p1(), policy_p2()
    pin = pin_p1()
    assert pin.horizon_ns == HORIZON_NS
    for now_ns in (T_DEMOTE_NS, T_DEMOTE_NS + 1, HORIZON_NS - 1, HORIZON_NS):
        before = effective_values(p2, pin, now_ns)
        assert dict(before.values) == p1, now_ns
        assert before.overridden_keys == tuple(sorted(ALL_KEYS))
        assert before.pins_used == ("P1",)
    after = effective_values(p2, pin, HORIZON_NS + NS_PER_SECOND)
    assert dict(after.values) == p2
    assert after.overridden_keys == ()
    assert after.pins_used == ()
    just_after = effective_values(p2, pin, HORIZON_NS + 1)
    assert dict(just_after.values) == p2


def test_the_horizon_is_the_larger_of_cooldown_and_dwell_of_the_pinned_policy() -> None:
    """Mutants: ``min`` for ``max``; reading cooldown or dwell from the current policy."""
    pinned = policy_p1()
    pinned[COOLDOWN] = Decimal(100)
    pinned[DWELL_PAPER] = Decimal(300)
    pin = demotion_pin("P1", pinned, T_DEMOTE_NS, "PAPER")
    assert pin.horizon_ns == T_DEMOTE_NS + 300 * NS_PER_SECOND
    pinned[COOLDOWN] = Decimal(700)
    assert demotion_pin("P1", pinned, T_DEMOTE_NS, "PAPER").horizon_ns == (
        T_DEMOTE_NS + 700 * NS_PER_SECOND
    )
    # the pin copied its values: the edit above did not reach the stored pin
    assert pin.values[COOLDOWN] == Decimal(100)
    # the current policy has longer and shorter values; the horizon stays the pinned 300 s
    for cooldown, dwell in ((Decimal(0), Decimal(0)), (Decimal(9000), Decimal(9000))):
        current = policy_p1()
        current[COOLDOWN] = cooldown
        current[DWELL_PAPER] = dwell
        at_horizon = effective_values(current, pin, pin.horizon_ns)
        assert at_horizon.pins_used == ("P1",)
        assert effective_values(current, pin, pin.horizon_ns + 1).pins_used == ()


@pytest.mark.parametrize("stage", ["LAB", "OBSERVE", "FULL_LIVE"])
def test_a_stage_without_a_dwell_key_has_dwell_zero(stage: str) -> None:
    """Mutant: the dwell of PAPER is used for every stage entered."""
    pinned = policy_p1()
    pinned[COOLDOWN] = Decimal(100)
    pin = demotion_pin("P1", pinned, T_DEMOTE_NS, stage)
    assert pin.horizon_ns == T_DEMOTE_NS + 100 * NS_PER_SECOND


def test_the_stages_are_the_closed_set_of_the_rung_order() -> None:
    """Mutant: a stage dropped from or added to ``STAGES``."""
    assert STAGES == ("LAB", "OBSERVE", "PAPER", "SHADOW", "CONTROLLED_LIVE", "FULL_LIVE")


@pytest.mark.parametrize("stage", ["Paper", "paper", "PAPER ", "OFF", "RETIRED", ""])
def test_an_unknown_stage_entered_is_refused_and_never_shortens_the_horizon(stage: str) -> None:
    """Measured defect: with cooldown 100 and PAPER dwell 1000, ``'Paper'`` gave a 100 s horizon
    against 1000 s for ``'PAPER'`` (a LOOSEN). Mutant: the old fallback
    ``dwell_ns = ... if dwell_key in REGISTER else 0`` without the ``STAGES`` check.
    """
    pinned = policy_p1()
    pinned[COOLDOWN] = Decimal(100)
    pinned[DWELL_PAPER] = Decimal(1000)
    known = demotion_pin("P1", pinned, T_DEMOTE_NS, "PAPER")
    assert known.horizon_ns == T_DEMOTE_NS + 1000 * NS_PER_SECOND
    with pytest.raises(ValueError, match="is not one of"):
        demotion_pin("P1", pinned, T_DEMOTE_NS, stage)


def test_the_dwell_of_the_stage_entered_is_the_one_read() -> None:
    """Mutant: the dwell key is built from a fixed stage instead of ``stage_entered``."""
    pinned = policy_p1()
    pinned[COOLDOWN] = Decimal(1)
    pinned[DWELL_PAPER] = Decimal(20)
    pinned["promo.min_dwell_s.SHADOW"] = Decimal(30)
    pinned["promo.min_dwell_s.CONTROLLED_LIVE"] = Decimal(40)
    for stage, seconds in (("PAPER", 20), ("SHADOW", 30), ("CONTROLLED_LIVE", 40)):
        pin = demotion_pin("P1", pinned, T_DEMOTE_NS, stage)
        assert pin.horizon_ns == T_DEMOTE_NS + seconds * NS_PER_SECOND


def test_a_pin_needs_the_cooldown_and_dwell_of_its_own_policy() -> None:
    """Mutant: a missing cooldown is read as 0 (the pin would bind for the dwell only)."""
    without_cooldown = policy_p1()
    del without_cooldown[COOLDOWN]
    with pytest.raises(ValueError, match="is missing from the policy"):
        demotion_pin("P1", without_cooldown, T_DEMOTE_NS, "PAPER")
    without_dwell = policy_p1()
    del without_dwell[DWELL_PAPER]
    with pytest.raises(ValueError, match="is missing from the policy"):
        demotion_pin("P1", without_dwell, T_DEMOTE_NS, "PAPER")
    fractional = policy_p1()
    fractional[COOLDOWN] = Decimal("1.5")
    with pytest.raises(ValueError, match="whole non-negative number of seconds"):
        demotion_pin("P1", fractional, T_DEMOTE_NS, "PAPER")
    with pytest.raises(TypeError, match="integer count of nanoseconds"):
        demotion_pin("P1", policy_p1(), 1.0, "PAPER")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="must not be negative"):
        demotion_pin("P1", policy_p1(), -1, "PAPER")


def test_a_tighten_applies_at_once_and_a_mixed_policy_resolves_per_key() -> None:
    """LR-T01 (a), (b). Mutant: the pinned value always wins inside the horizon."""
    p1 = policy_p1()
    current = dict(p1)
    current["promo.gate.paper_to_shadow.min_trades"] = Decimal(50)  # rises: TIGHTEN
    current["promo.demote.drawdown.hard_fraction"] = Decimal(5)  # falls: TIGHTEN
    current["promo.ci_level"] = Decimal(1)  # falls: LOOSEN
    current["promo.alloc.FULL_LIVE.cap_fraction"] = Decimal(99)  # rises: LOOSEN
    result = effective_values(current, pin_p1(), T_DEMOTE_NS + 1)
    expected = dict(current)
    expected["promo.ci_level"] = p1["promo.ci_level"]
    expected["promo.alloc.FULL_LIVE.cap_fraction"] = p1["promo.alloc.FULL_LIVE.cap_fraction"]
    assert dict(result.values) == expected
    assert result.overridden_keys == ("promo.alloc.FULL_LIVE.cap_fraction", "promo.ci_level")


def test_unregistered_and_absent_keys_follow_lr_44() -> None:
    """LR-T01 (i). Mutant: an unregistered key takes the current value."""
    pinned = policy_p1()
    pinned["promo.extra"] = Decimal(1)
    del pinned["promo.tail_q"]
    pin = demotion_pin("P1", pinned, T_DEMOTE_NS, "PAPER")
    current = policy_p1()
    current["promo.extra"] = Decimal(2)  # unregistered: the pinned value applies
    current["promo.tail_q"] = Decimal(77)  # absent from the pinned policy: current applies
    del current["promo.ci_level"]  # removed from the current policy: the pinned value applies
    result = effective_values(current, pin, T_DEMOTE_NS)
    assert result.values["promo.extra"] == Decimal(1)
    assert result.values["promo.tail_q"] == Decimal(77)
    assert result.values["promo.ci_level"] == Decimal(10)
    assert result.overridden_keys == ("promo.ci_level", "promo.extra")


def test_a_second_demotion_inside_the_horizon_adds_a_pin() -> None:
    """LR-T01 (c). Mutant: only the latest pin is applied (the first pin's key is lost)."""
    first_values = policy_p1()
    first_values[COOLDOWN] = Decimal(100)
    first_values[DWELL_PAPER] = Decimal(0)
    first_values["promo.ci_level"] = Decimal(50)  # the tightest ci_level of the three
    second_values = dict(first_values)
    second_values["promo.ci_level"] = Decimal(20)
    second_values["promo.tail_q"] = Decimal(2)  # the tightest tail_q of the three
    first = demotion_pin("P1", first_values, 0, "PAPER")
    second = demotion_pin("P1b", second_values, 60 * NS_PER_SECOND, "PAPER")
    assert (first.horizon_ns, second.horizon_ns) == (100 * NS_PER_SECOND, 160 * NS_PER_SECOND)
    current = policy_p1()
    current["promo.ci_level"] = Decimal(1)
    # after the first pin's own horizon and inside the second's: both still bind
    result = effective_values(current, (second, first), 150 * NS_PER_SECOND)
    assert result.pins_used == ("P1", "P1b")
    assert result.values["promo.ci_level"] == Decimal(50)
    assert result.values["promo.tail_q"] == Decimal(2)
    # the current cooldown and dwell are longer (tighter) than the pinned ones: not overridden
    assert result.overridden_keys == ("promo.ci_level", "promo.tail_q")
    # the horizon of the pair is the latest one
    assert effective_values(current, (first, second), 160 * NS_PER_SECOND).pins_used == (
        "P1",
        "P1b",
    )
    released = effective_values(current, (first, second), 160 * NS_PER_SECOND + 1)
    assert released.pins_used == ()
    assert dict(released.values) == current
    # before the second demotion only the first pin exists
    assert effective_values(current, (first, second), 59 * NS_PER_SECOND).pins_used == ("P1",)
    # a demotion made after the first horizon elapsed does not revive the first pin
    late = demotion_pin("P1c", second_values, 101 * NS_PER_SECOND, "PAPER")
    assert effective_values(current, (first, late), 150 * NS_PER_SECOND).pins_used == ("P1c",)


def test_a_version_without_a_pin_is_graded_under_the_current_policy() -> None:
    """LR-T01 (d). Mutant: ``effective_values`` drops keys when no pin is given."""
    p2 = policy_p2()
    result = effective_values(p2, (), T_DEMOTE_NS)
    assert dict(result.values) == p2
    assert result.overridden_keys == ()
    assert result.pins_used == ()


def test_a_pin_is_immutable() -> None:
    """Mutant: the pin keeps the caller's dict instead of a read-only copy."""
    pin = pin_p1()
    with pytest.raises(TypeError):
        pin.values["promo.ci_level"] = Decimal(0)  # type: ignore[index]
    with pytest.raises(AttributeError):
        pin.horizon_ns = 0  # type: ignore[misc]
    with pytest.raises(ValueError, match="not before the demotion"):
        DemotionPin(policy_ref="P1", values={}, demoted_at_ns=10, horizon_ns=9)


# The persistence-count rule (LR-32)

DAY_S = Decimal(86400)
DAY_NS = 86400 * NS_PER_SECOND


def test_an_evaluation_counts_only_a_full_interval_after_the_last_counted_one() -> None:
    """Mutants: ``>`` for ``>=`` (RED at exactly one interval); no first count."""
    assert counts_toward_persistence(None, 7, DAY_S) is True
    assert counts_toward_persistence(7, 7, DAY_S) is False
    assert counts_toward_persistence(7, 7 + DAY_NS - 1, DAY_S) is False
    assert counts_toward_persistence(7, 7 + DAY_NS, DAY_S) is True
    with pytest.raises(ValueError, match="not before the previous counted one"):
        counts_toward_persistence(8, 7, DAY_S)
    with pytest.raises(ValueError, match="whole non-negative number of seconds"):
        counts_toward_persistence(None, 7, Decimal("0.5"))


def test_an_uncounted_evaluation_does_not_move_the_reference() -> None:
    """Mutant: the previous EVALUATION, not the previous COUNTED one, is the reference."""
    times = (0, 6 * DAY_NS // 10, 12 * DAY_NS // 10, 2 * DAY_NS, 22 * DAY_NS // 10)
    assert counted_evaluations(times, DAY_S) == (0, 12 * DAY_NS // 10, 22 * DAY_NS // 10)


@given(
    st.lists(st.integers(min_value=0, max_value=10**15), max_size=40).map(sorted),
    st.integers(min_value=1, max_value=200_000),
)
def test_evaluations_closer_than_the_interval_add_at_most_one_count(
    times: list[int], interval_s: int
) -> None:
    """Mutant: every evaluation is counted (two inside one interval give two counts)."""
    interval_ns = interval_s * NS_PER_SECOND
    counted = counted_evaluations(times, Decimal(interval_s))
    assert set(counted) <= set(times)
    assert all(later - earlier >= interval_ns for earlier, later in pairwise(counted))
    if times:
        assert counted[0] == times[0]
        # every evaluation left out is closer than the interval to the counted one before it
        for moment in times:
            reference = max(c for c in counted if c <= moment)
            assert moment - reference < interval_ns or moment in counted
