"""LR-T05 (the LR-32 direction register) and the kernel part of LR-T01 (the LR-44 demotion pin).

The key tables below are transcribed here from ``docs/LEARNING_RESEARCH.md`` 8.3, 8.5 and the LR-32
register, independently of the module under test, so a row dropped or flipped in the module turns
a test RED. Every control runs its subject on a concrete input; its docstring names one mutant of
the subject that turns it RED. The last section holds the register and its value domain equal to
what the sibling kernels read (``promo_gate`` and ``promo_criteria``) and runs the real typed
policy through the pin into both of them.

Two readings of this module are not in the LR-32 table and wait for an owner decision (see the
module docstring): the ``noworse_metrics`` members cannot be waived (M§37), and the approval tap
``promo.require_user_approval`` has an ORDERED row with ON as the tightest member.

Tests added or changed in rounds r3a, r4a and r5b are UNRUN-PENDING-LINUX: no test runs on the
Windows host.
"""

import sys
import types
from collections.abc import Mapping
from dataclasses import fields, replace
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from typing import Any, Final, get_args

import pytest
from hypothesis import given
from hypothesis import strategies as st

from trader_domain import promo_gate, promo_pin
from trader_domain.promo_criteria import (
    TEMPLATE_LR83,
    Gate,
    GateCode,
    GateCriterion,
    GateEvidence,
    GateStatus,
    GateTiming,
    WaiverRefusedError,
    evaluate_gate,
    required_keys,
)
from trader_domain.promo_gate import (
    NOWORSE_MEMBER_KEYS,
    POLICY_KEYS,
    Criterion,
    EvidenceRow,
    NicheMetrics,
    PromoGateError,
    PromoPolicy,
    PromotionCase,
    Verdict,
    VerdictCode,
    policy_from_values,
    promotion_verdict,
)
from trader_domain.promo_pin import (
    APPROVAL_KEY,
    MAX_CHALLENGERS_KEY,
    MEMBER_REQUIRED,
    NOT_REQUIRED,
    NOWORSE_MARGIN_KEY,
    NOWORSE_MEMBERS,
    NS_PER_SECOND,
    REGISTER,
    STAGES,
    VALUE_KINDS,
    DemotionPin,
    Direction,
    LoosenWhen,
    PolicyChange,
    PolicyValue,
    ValueKind,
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
INT_KEY = "promo.max_concurrent_challengers"
BOOL_KEY = "promo.require_user_approval"
INTEGER_KEYS = (
    INT_KEY,
    "promo.probation.min_trades",
    "promo.probation.min_days",
    "promo.paper.min_trades",
    "promo.paper.min_days",
    "promo.paper.min_regimes",
)
ON: Final = True
OFF: Final = False

# LOOSEN when the value falls (register rows 1, 3 and 6).
FALLS_PLAIN = (
    "promo.ci_level",
    "promo.persistence_windows",
    *DURATION_KEYS,
    *(f"promo.gate.{g}.{s}" for g in GATES for s in ("min_trades", "min_days")),
    *(f"promo.gate.{g}.min_distinct_regimes" for g in GATES),
    "promo.demote.exec_incidents.window_days",
    "promo.retire.window_days",
    # the paired primary is the M§37 superiority proof (LR-24 b): a number that is never waived,
    # as promo_gate reads it
    "promo.gate.vs_champion.min_improvement",
    "promo.probation.min_trades",
    "promo.probation.min_days",
    "promo.paper.min_trades",
    "promo.paper.min_days",
    "promo.paper.min_regimes",
    "promo.paper.min_n_eff",
    "promo.paper.backtest_consistency_z",
)
FALLS_CRITERIA = (
    *(f"promo.gate.{g}.min_expectancy_lcb_R" for g in GATES),
    "promo.gate.lab_to_paper.require.oos_expectancy_lcb_R",
    "promo.gate.lab_to_paper.require.wf_positive_window_fraction",
    "promo.gate.lab_to_paper.require.wf_degradation_ratio",
    "promo.gate.lab_to_paper.require.param_stability_ratio",
    "promo.gate.lab_to_paper.require.stress_expectancy_lcb_R",
    "promo.gate.lab_to_paper.require.dsr_min",
)
# LOOSEN when the value rises (register rows 2, 4 and 5).
RISES_PLAIN = (
    # 8.3 gives the no-worse veto ONE margin ("at margin 0.10 relative"), register row 2: a
    # number, not a criterion, so it is never waived (its members cannot be waived either:
    # M§37; register row 9 removal only)
    "promo.gate.vs_champion.noworse_metrics",
    "promo.tail_q",
    INT_KEY,
    "promo.alloc.CONTROLLED_LIVE.cap_fraction",
    "promo.alloc.FULL_LIVE.cap_fraction",
    "promo.alloc.live.cap_fraction",
    "promo.paper.eprocess_alpha",
    "promo.paper.slip_ratio_max",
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
# The members of noworse_metrics (8.3): REQUIRED only; removal is a LOOSEN (register row 9), and
# NOT_REQUIRED is refused (M§37: the vetoes cannot be waived until the owner decides otherwise).
MEMBERS = (
    "promo.gate.vs_champion.noworse_metrics.drawdown",
    "promo.gate.vs_champion.noworse_metrics.tail_cvar",
    "promo.gate.vs_champion.noworse_metrics.fee_slippage_drag",
    "promo.gate.vs_champion.noworse_metrics.stability",
    "promo.gate.vs_champion.noworse_metrics.regime_robustness",
)
# The approval tap (plan LE13), not in the LR-32 table: an ORDERED row, ON tightest (fail-safe).
SWITCHES: dict[str, tuple[bool, bool]] = {
    BOOL_KEY: (ON, OFF),
    "promo.paper.elond": (ON, OFF),
}
# Whole non-negative Decimal values: counts, seconds, hours and days (as promo_criteria reads its
# counts, seconds and days).
WHOLE_KEYS = (
    "promo.persistence_windows",
    *DURATION_KEYS,
    *(
        f"promo.gate.{g}.{s}"
        for g in GATES
        for s in ("min_trades", "min_days", "min_distinct_regimes", "max_unresolved_incidents")
    ),
    "promo.gate.lab_to_paper.require.leakage_flags",
    "promo.retire.max_demotions",
    "promo.retire.window_days",
    "promo.demote.expectancy.arl0_trades",
    "promo.demote.exec_incidents.max",
    "promo.demote.exec_incidents.window_days",
    "promo.demote.protection_failures.max",
    "promo.demote.aal.max_hours",
    "promo.demote.dq.max_hours",
    "promo.demote.flatten_after_s",
)
FALLS_KEYS = (*FALLS_PLAIN, *FALLS_CRITERIA)
RISES_KEYS = (*RISES_PLAIN, *RISES_CRITERIA)
NUMERIC_KEYS = (*FALLS_KEYS, *RISES_KEYS)
CRITERIA = (*FALLS_CRITERIA, *RISES_CRITERIA)
"""The waivable keys: the absolute gate criteria of LR-25 (never a noworse member, M§37)."""
NOT_WAIVABLE = (*FALLS_PLAIN, *RISES_PLAIN, *CHOICES, *MEMBERS, *SWITCHES)
ALL_KEYS = (*NUMERIC_KEYS, *CHOICES, *MEMBERS, *SWITCHES)

NUMBERS = st.decimals(min_value=-1000, max_value=1000, places=4)
UNKNOWN_KEYS = st.text(min_size=1, max_size=30).filter(
    lambda key: key not in REGISTER and key not in VALUE_KINDS
)
HORIZON_S = 1_209_600


def number(key: str, value: int) -> Decimal | int:
    """``value`` in the exact type of the numeric register key ``key``."""
    return value if key in INTEGER_KEYS else Decimal(value)


def example(key: str) -> PolicyValue:
    """One valid value of the register key ``key``."""
    if key in CHOICES:
        return CHOICES[key][0]
    if key in MEMBERS:
        return MEMBER_REQUIRED
    if key in SWITCHES:
        return SWITCHES[key][0]
    if key in INTEGER_KEYS:
        return 3
    return Decimal(5) if key in WHOLE_KEYS else Decimal("0.5")


def values_of(key: str) -> st.SearchStrategy[Decimal | int]:
    """Valid values of the numeric register key ``key``."""
    if key in INTEGER_KEYS:
        return st.integers(min_value=-1000, max_value=1000)
    if key in WHOLE_KEYS:
        return st.integers(min_value=0, max_value=10**6).map(Decimal)
    return NUMBERS


def looser(key: str, value: Decimal | int) -> Decimal | int:
    return value - 1 if key in FALLS_KEYS else value + 1


def tighter(key: str, value: Decimal | int) -> Decimal | int:
    return value + 1 if key in FALLS_KEYS else value - 1


def policy_p1() -> dict[str, PolicyValue]:
    """A complete policy: every key of the register with a tight value."""
    policy: dict[str, PolicyValue] = {key: number(key, 10) for key in NUMERIC_KEYS}
    policy.update({key: choice[0] for key, choice in CHOICES.items()})
    policy.update(dict.fromkeys(MEMBERS, MEMBER_REQUIRED))
    policy.update({key: switch[0] for key, switch in SWITCHES.items()})
    policy[COOLDOWN] = Decimal(HORIZON_S)
    policy[DWELL_PAPER] = Decimal(604_800)
    return policy


def policy_p2() -> dict[str, PolicyValue]:
    """P1 with EVERY key moved in its LOOSEN direction (LR-T01): durations 0, criteria waived,
    the noworse members removed (they cannot be waived), the approval tap OFF."""
    policy: dict[str, PolicyValue] = {key: number(key, 9) for key in FALLS_PLAIN}
    policy.update(dict.fromkeys(DURATION_KEYS, Decimal(0)))
    policy.update({key: number(key, 11) for key in RISES_PLAIN})
    policy.update(dict.fromkeys(CRITERIA, NOT_REQUIRED))
    policy.update({key: choice[1] for key, choice in CHOICES.items()})
    policy.update({key: switch[1] for key, switch in SWITCHES.items()})
    return policy


def native_policy() -> dict[str, PolicyValue]:
    """Literal native catalogue projection, with no inferred cap or count conversions."""
    return {
        COOLDOWN: Decimal(HORIZON_S),
        DWELL_PAPER: Decimal(604_800),
        "promo.probation.min_trades": 100,
        "promo.probation.min_days": 14,
        "promo.paper.min_trades": 100,
        "promo.paper.min_days": 14,
        "promo.paper.min_regimes": 2,
        "promo.paper.min_n_eff": Decimal(80),
        "promo.paper.backtest_consistency_z": Decimal("-2.33"),
        "promo.paper.eprocess_alpha": Decimal("0.05"),
        "promo.paper.slip_ratio_max": Decimal("1.5"),
        "promo.paper.elond": True,
        "promo.alloc.live.cap_fraction": Decimal("0.25"),
    }


def test_native_policy_projection_reaches_demotion_and_keeps_every_loosen_pinned() -> None:
    pinned = native_policy()
    current: dict[str, PolicyValue] = {
        **pinned,
        "promo.probation.min_trades": 50,
        "promo.probation.min_days": 7,
        "promo.paper.min_trades": 50,
        "promo.paper.min_days": 7,
        "promo.paper.min_regimes": 1,
        "promo.paper.min_n_eff": Decimal(40),
        "promo.paper.backtest_consistency_z": Decimal(-3),
        "promo.paper.eprocess_alpha": Decimal("0.10"),
        "promo.paper.slip_ratio_max": Decimal(2),
        "promo.paper.elond": False,
        "promo.alloc.live.cap_fraction": Decimal("0.50"),
    }
    assert classify_policy_change(pinned, current) is PolicyChange.LOOSEN
    pin = demotion_pin("native:pinned", pinned, 0, "PAPER")
    effective = effective_values(current, pin, pin.horizon_ns)
    assert dict(effective.values) == pinned
    assert effective.overridden_keys == tuple(sorted(set(pinned) - {COOLDOWN, DWELL_PAPER}))
    assert effective.pins_used == ("native:pinned",)
    assert type(effective.values["promo.probation.min_days"]) is int
    assert type(effective.values["promo.paper.min_regimes"]) is int
    assert effective.values["promo.paper.elond"] is True
    assert dict(effective_values(current, pin, pin.horizon_ns + 1).values) == current


def test_native_tightening_applies_immediately_inside_an_original_demotion_horizon() -> None:
    pinned = native_policy()
    current: dict[str, PolicyValue] = {
        **pinned,
        "promo.probation.min_trades": 200,
        "promo.probation.min_days": 28,
        "promo.paper.min_trades": 200,
        "promo.paper.min_days": 28,
        "promo.paper.min_regimes": 3,
        "promo.paper.min_n_eff": Decimal(120),
        "promo.paper.backtest_consistency_z": Decimal(-2),
        "promo.paper.eprocess_alpha": Decimal("0.025"),
        "promo.paper.slip_ratio_max": Decimal(1),
        "promo.alloc.live.cap_fraction": Decimal("0.10"),
    }
    assert classify_policy_change(pinned, current) is PolicyChange.TIGHTEN
    pin = demotion_pin("native:pinned", pinned, 0, "PAPER")
    effective = effective_values(current, pin, pin.horizon_ns)
    assert dict(effective.values) == current
    assert effective.overridden_keys == ()
    assert effective.values["promo.paper.backtest_consistency_z"] == Decimal(-2)


def test_native_elond_switch_keeps_on_tighter_than_off_without_bool_int_aliasing() -> None:
    pinned = {**native_policy(), "promo.paper.elond": False}
    current = {**pinned, "promo.paper.elond": True}
    pin = demotion_pin("native:elond-off", pinned, 0, "PAPER")
    assert effective_values(current, pin, pin.horizon_ns).values["promo.paper.elond"] is True
    on = demotion_pin("native:elond-on", current, 0, "PAPER")
    assert effective_values(pinned, on, on.horizon_ns).values["promo.paper.elond"] is True
    assert effective_values(pinned, on, on.horizon_ns + 1).values["promo.paper.elond"] is False
    assert direction("promo.paper.elond", ON, OFF) is Direction.LOOSEN
    assert direction("promo.paper.elond", OFF, ON) is Direction.TIGHTEN


@pytest.mark.parametrize("key", INTEGER_KEYS[1:])
@pytest.mark.parametrize("bad", [True, False, Decimal(10), "10", 10.0])
def test_native_integer_projection_rejects_bool_decimal_and_text_before_pin_or_evaluation(
    key: str,
    bad: Any,
) -> None:
    policy = {**native_policy(), key: bad}
    with pytest.raises(TypeError):
        effective_values(policy, (), 0)
    with pytest.raises(TypeError):
        demotion_pin("native:invalid", policy, 0, "PAPER")


@pytest.mark.parametrize("bad", [0, 1, Decimal(1), "true", 1.0])
def test_native_elond_projection_rejects_integer_and_text_before_pin_or_evaluation(
    bad: Any,
) -> None:
    policy = {**native_policy(), "promo.paper.elond": bad}
    with pytest.raises(TypeError):
        effective_values(policy, (), 0)
    with pytest.raises(TypeError):
        demotion_pin("native:invalid", policy, 0, "PAPER")


def test_optional_actual_relative_cap_is_not_seeded_by_registration_or_a_demotion_pin() -> None:
    policy = native_policy()
    del policy["promo.alloc.live.cap_fraction"]
    pin = demotion_pin("native:no-cap", policy, 0, "PAPER")
    assert "promo.alloc.live.cap_fraction" not in pin.values
    assert "promo.alloc.live.cap_fraction" not in effective_values(policy, pin, 0).values
    supplied = {**policy, "promo.alloc.live.cap_fraction": Decimal("0.10")}
    assert effective_values(supplied, pin, 0).values["promo.alloc.live.cap_fraction"] == Decimal(
        "0.10"
    )


def test_every_key_of_8_3_and_8_5_has_exactly_its_register_row() -> None:
    """Mutants: delete any row of the module's register, or flip ``promo.tail_q`` to FALLS; a
    member row waivable again (the waivable set gains the members); the approval row's order
    reversed."""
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
    for key, switch in SWITCHES.items():
        assert REGISTER[key].loosen_when is LoosenWhen.ORDERED, key
        assert REGISTER[key].order == switch == (True, False), key
    assert {key for key, row in REGISTER.items() if row.waivable} == set(CRITERIA)


def test_the_value_kinds_are_the_closed_per_key_type_table() -> None:
    """Mutants: ``promo.max_concurrent_challengers`` typed WHOLE like the other counts (the int
    ``promo_gate`` reads would be refused); ``promo.require_user_approval`` typed CHOICE like the
    other ORDERED rows (every bool refused); ``min_trades`` typed DECIMAL."""
    assert set(WHOLE_KEYS) <= set(REGISTER)
    assert set(VALUE_KINDS) == set(REGISTER)
    assert BOOL_KEY in REGISTER
    for key, kind in VALUE_KINDS.items():
        if key in INTEGER_KEYS:
            expected = ValueKind.INT
        elif key in SWITCHES:
            expected = ValueKind.BOOL
        elif key in CHOICES or key in MEMBERS:
            expected = ValueKind.CHOICE
        elif key in WHOLE_KEYS:
            expected = ValueKind.WHOLE
        else:
            expected = ValueKind.DECIMAL
        assert kind is expected, key
    assert (MAX_CHALLENGERS_KEY, APPROVAL_KEY) == (INT_KEY, BOOL_KEY)


@pytest.mark.parametrize(
    ("key", "accepted", "refused"),
    [
        (INT_KEY, [3, 0, -2], [True, False, Decimal(3), 3.0, "3"]),
        (BOOL_KEY, [True, False], [1, 0, Decimal(1), "true", NOT_REQUIRED]),
        (
            "promo.gate.paper_to_shadow.min_trades",
            [Decimal(50), Decimal("50.0"), Decimal(0)],
            [50, Decimal("50.5"), Decimal(-1), Decimal("NaN"), 50.0, True],
        ),
        (
            "promo.cooldown_s.after_demotion",
            [Decimal(1_209_600)],
            [1_209_600, Decimal("0.5"), Decimal(-1), Decimal("Infinity")],
        ),
        (
            # ranges inside the type stay with the reader: -3 is a Decimal, refused by the gate
            "promo.ci_level",
            [Decimal("0.95"), Decimal(-3)],
            [0.95, 1, True, Decimal("NaN"), Decimal("Infinity"), "0.95"],
        ),
        ("promo.demote.drawdown.action", ["PAPER", "ONE_RUNG"], [Decimal(0), 0, True, "", "SOFT"]),
        (
            # a member cannot be waived (M§37): NOT_REQUIRED is refused like any other text
            "promo.gate.vs_champion.noworse_metrics.stability",
            [MEMBER_REQUIRED],
            [True, Decimal(1), "OPTIONAL", "", NOT_REQUIRED],
        ),
    ],
)
def test_each_value_kind_accepts_exactly_its_exact_type(
    key: str, accepted: list[Any], refused: list[Any]
) -> None:
    """Mutants: the ``_checked`` of 3822e2a94 (any ``Decimal`` or ``str`` by ``isinstance``): the
    int and the bool are refused, and a fractional or negative count is accepted; the member row
    waivable again (``NOT_REQUIRED`` accepted on the member)."""
    for value in accepted:
        assert direction(key, value, value) is Direction.NEUTRAL, value
    for value in refused:
        with pytest.raises((TypeError, ValueError)):
            direction(key, value, value)


@given(st.sampled_from(NUMERIC_KEYS), st.data())
def test_a_numeric_key_loosens_one_way_and_tightens_the_other(
    key: str, data: st.DataObject
) -> None:
    """Mutant: ``_rank`` returns ``value`` for a FALLS row (no sign flip)."""
    a = data.draw(values_of(key))
    b = data.draw(values_of(key))
    forward = direction(key, a, b)
    backward = direction(key, b, a)
    assert (forward is Direction.LOOSEN) == (backward is Direction.TIGHTEN)
    assert (forward is Direction.TIGHTEN) == (backward is Direction.LOOSEN)
    assert (forward is Direction.NEUTRAL) == (Decimal(a) == Decimal(b))
    if Decimal(a) != Decimal(b):
        b_is_looser = (Decimal(b) < Decimal(a)) if key in FALLS_KEYS else (Decimal(b) > Decimal(a))
        assert forward is (Direction.LOOSEN if b_is_looser else Direction.TIGHTEN)


@pytest.mark.parametrize("key", ALL_KEYS)
def test_equal_values_are_neutral_on_every_register_key(key: str) -> None:
    """Mutant: ``direction`` returns LOOSEN when the ranks are equal."""
    value = example(key)
    assert direction(key, value, value) is Direction.NEUTRAL
    if isinstance(value, Decimal):
        same = value + Decimal("0.00")  # equal number, another exponent
        assert str(same) != str(value)
        assert direction(key, value, same) is Direction.NEUTRAL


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


def test_the_challenger_count_is_an_int_ordered_by_its_number() -> None:
    """``promo_gate`` reads exactly ``int``. Mutants: the key typed WHOLE (every int refused with
    ``TypeError``); the row built as FALLS (3 to 4 classed TIGHTEN)."""
    assert direction(INT_KEY, 3, 4) is Direction.LOOSEN
    assert direction(INT_KEY, 4, 3) is Direction.TIGHTEN
    assert direction(INT_KEY, 3, 3) is Direction.NEUTRAL
    assert direction(INT_KEY, 3, None) is Direction.LOOSEN
    not_an_int: tuple[Any, ...] = (True, Decimal(3), 3.0, "3")
    for bad in not_an_int:
        with pytest.raises(TypeError, match="is an int"):
            direction(INT_KEY, 3, bad)


def test_the_approval_switch_is_an_ordered_bool_with_the_tap_on_as_the_tightest() -> None:
    """The LE13 promotion tap (plan LE13), read fail-safe and NOT in the LR-32 table (owner to
    confirm): switching the tap on is a TIGHTEN, off a LOOSEN, removing it a LOOSEN; exactly
    ``bool``; never waived. Fails on 23cd45a75 (unregistered: OFF to ON classed LOOSEN). Mutants:
    the row left out (OFF to ON a LOOSEN, shown RED on the mutated source by
    ``test_the_approval_control_goes_red_when_the_key_is_left_unregistered``); the order reversed
    (OFF to ON a LOOSEN); the key typed CHOICE (every bool refused)."""
    assert REGISTER[BOOL_KEY].loosen_when is LoosenWhen.ORDERED
    assert VALUE_KINDS[BOOL_KEY] is ValueKind.BOOL
    assert direction(BOOL_KEY, OFF, ON) is Direction.TIGHTEN
    assert direction(BOOL_KEY, ON, OFF) is Direction.LOOSEN
    assert direction(BOOL_KEY, ON, ON) is Direction.NEUTRAL
    assert direction(BOOL_KEY, OFF, OFF) is Direction.NEUTRAL
    assert direction(BOOL_KEY, ON, None) is Direction.LOOSEN
    assert direction(BOOL_KEY, None, ON) is Direction.TIGHTEN
    not_a_bool: tuple[Any, ...] = ("ON", 1, 0, Decimal(1))
    for bad in not_a_bool:
        with pytest.raises(TypeError, match="is a bool"):
            direction(BOOL_KEY, ON, bad)
    with pytest.raises(WaiverNotPermittedError):
        direction(BOOL_KEY, ON, NOT_REQUIRED)
    base: dict[str, PolicyValue] = {**policy_p1(), BOOL_KEY: OFF}
    assert classify_policy_change(base, {**base, BOOL_KEY: ON}) is PolicyChange.TIGHTEN
    assert classify_policy_change({**base, BOOL_KEY: ON}, base) is PolicyChange.LOOSEN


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
    with pytest.raises(TypeError, match="a str, not Decimal"):
        direction(key, Decimal(1), tight)


@pytest.mark.parametrize("key", MEMBERS)
def test_a_noworse_member_cannot_be_waived_and_loosens_only_when_removed(key: str) -> None:
    """M§37 (the vetoes cannot be waived; the LR-25 / row 9 waiver waits for an owner decision):
    ``NOT_REQUIRED`` on a member raises ``WaiverNotPermittedError`` either way, as ``promo_gate``
    refuses it; removing the member stays an ordinary LOOSEN (row 9, "or is removed"). Fails on
    23cd45a75 (REQUIRED to NOT_REQUIRED classed LOOSEN). Mutants: ``_MEMBER`` built waivable
    again (the refusal half); a member row built as RISES with a numeric margin (the earlier
    per-member margin shape, which types the key DECIMAL and refuses ``REQUIRED``)."""
    with pytest.raises(WaiverNotPermittedError, match="not permitted"):
        direction(key, MEMBER_REQUIRED, NOT_REQUIRED)
    with pytest.raises(WaiverNotPermittedError, match="not permitted"):
        direction(key, NOT_REQUIRED, MEMBER_REQUIRED)
    with pytest.raises(WaiverNotPermittedError, match="not permitted"):
        direction(key, None, NOT_REQUIRED)
    assert direction(key, MEMBER_REQUIRED, None) is Direction.LOOSEN
    assert direction(key, None, MEMBER_REQUIRED) is Direction.TIGHTEN
    assert direction(key, MEMBER_REQUIRED, MEMBER_REQUIRED) is Direction.NEUTRAL
    with pytest.raises(ValueError, match="is not one of"):
        direction(key, MEMBER_REQUIRED, "OPTIONAL")
    with pytest.raises(TypeError, match="a str, not Decimal"):
        direction(key, Decimal("0.10"), MEMBER_REQUIRED)
    removed = {name: value for name, value in policy_p1().items() if name != key}
    assert classify_policy_change(policy_p1(), removed) is PolicyChange.LOOSEN


def test_the_noworse_margin_is_one_key_that_loosens_when_it_rises_and_is_never_waived() -> None:
    """8.3 "at margin 0.10 relative". Mutants: the single margin row deleted (any change of the
    key the gate kernel reads would then be an unregistered LOOSEN, a tightening included); the
    row built from ``_RISES_CRITERION`` as in 3822e2a94 (the waiver the gate refuses accepted).
    """
    assert NOWORSE_MARGIN_KEY == "promo.gate.vs_champion.noworse_metrics"
    assert direction(NOWORSE_MARGIN_KEY, Decimal("0.10"), Decimal("0.05")) is Direction.TIGHTEN
    assert direction(NOWORSE_MARGIN_KEY, Decimal("0.10"), Decimal("0.20")) is Direction.LOOSEN
    tightened = {**policy_p1(), NOWORSE_MARGIN_KEY: Decimal(9)}
    assert classify_policy_change(policy_p1(), tightened) is PolicyChange.TIGHTEN
    with pytest.raises(WaiverNotPermittedError):
        direction(NOWORSE_MARGIN_KEY, Decimal("0.10"), NOT_REQUIRED)


@pytest.mark.parametrize("key", CRITERIA)
def test_waiving_or_removing_a_criterion_is_a_loosen(key: str) -> None:
    """Mutant: ``direction`` returns TIGHTEN when only the new value is waived."""
    value = example(key)
    assert direction(key, value, NOT_REQUIRED) is Direction.LOOSEN
    assert direction(key, value, None) is Direction.LOOSEN
    assert direction(key, NOT_REQUIRED, value) is Direction.TIGHTEN
    assert direction(key, None, value) is Direction.TIGHTEN
    assert direction(key, NOT_REQUIRED, None) is Direction.NEUTRAL
    assert direction(key, None, NOT_REQUIRED) is Direction.NEUTRAL
    assert direction(key, NOT_REQUIRED, NOT_REQUIRED) is Direction.NEUTRAL


@pytest.mark.parametrize("key", NOT_WAIVABLE)
def test_a_floor_protected_or_non_criterion_key_cannot_be_waived(key: str) -> None:
    """Mutant: mark the row ``waivable`` (``min_trades`` built from ``_FALLS_CRITERION``; a
    member's ``_MEMBER`` built waivable)."""
    value: PolicyValue = (
        example(key) if key in CHOICES or key in MEMBERS or key in SWITCHES else number(key, 30)
    )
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
    with pytest.raises(TypeError, match="a Decimal, not str"):
        direction("promo.ci_level", Decimal("0.95"), "HIGH")
    # an unknown key holds a finite Decimal or a non-empty str, never an int, a bool or a float
    with pytest.raises((TypeError, ValueError)):
        direction("promo.unknown", Decimal(1), bad)  # type: ignore[arg-type]


MOVES = st.dictionaries(
    st.sampled_from(ALL_KEYS), st.sampled_from(("LOOSEN", "TIGHTEN")), max_size=len(ALL_KEYS)
)


def moved(base: dict[str, PolicyValue], moves: dict[str, str]) -> dict[str, PolicyValue]:
    """``base`` (every choice at its tight member) with each named key moved as told."""
    new = dict(base)
    for key, move in moves.items():
        old = base[key]
        if key in NUMERIC_KEYS:
            assert isinstance(old, Decimal | int)
            new[key] = looser(key, old) if move == "LOOSEN" else tighter(key, old)
        elif key in MEMBERS:
            # a member cannot be waived: it loosens only by removal
            if move == "LOOSEN":
                del new[key]
            else:
                new[key] = MEMBER_REQUIRED
        elif key in SWITCHES:
            on, off = SWITCHES[key]
            new[key] = off if move == "LOOSEN" else on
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
            real[key] = "LOOSEN"  # every member starts REQUIRED: it can only be removed
        elif key in SWITCHES:
            real[key] = "LOOSEN"  # the tap starts ON, its tightest member: it can only loosen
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


@pytest.mark.parametrize("stage", ["LAB", "OBSERVE"])
def test_a_stage_without_a_dwell_key_has_dwell_zero(stage: str) -> None:
    """Mutant: the dwell of PAPER is used for every stage entered."""
    pinned = policy_p1()
    pinned[COOLDOWN] = Decimal(100)
    pin = demotion_pin("P1", pinned, T_DEMOTE_NS, stage)
    assert pin.horizon_ns == T_DEMOTE_NS + 100 * NS_PER_SECOND


def test_the_stages_are_the_closed_set_of_the_rung_order() -> None:
    """Mutant: a stage dropped from or added to ``STAGES``."""
    assert STAGES == ("LAB", "OBSERVE", "PAPER", "SHADOW", "CONTROLLED_LIVE")


def test_the_legacy_live_label_keeps_the_canonical_live_demotion_pin_horizon() -> None:
    pinned = policy_p1()
    pinned[COOLDOWN] = Decimal(1)
    pinned["promo.min_dwell_s.CONTROLLED_LIVE"] = Decimal(40)
    canonical = demotion_pin("P1", pinned, T_DEMOTE_NS, "CONTROLLED_LIVE")
    legacy = demotion_pin("P1", pinned, T_DEMOTE_NS, "FULL_LIVE")
    assert legacy == canonical
    assert legacy.horizon_ns == T_DEMOTE_NS + 40 * NS_PER_SECOND
    assert "promo.min_dwell_s.FULL_LIVE" not in REGISTER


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


@pytest.mark.parametrize(
    ("key", "bad", "message"),
    [
        ("promo.demote.drawdown.action", "SOFT", "is not one of"),
        ("promo.demote.open_positions_policy", "CLOSE_ALL", "is not one of"),
        ("promo.gate.vs_champion.noworse_metrics.stability", "OPTIONAL", "is not one of"),
        ("promo.gate.paper_to_shadow.min_trades", NOT_REQUIRED, "not permitted"),
        ("promo.tail_q", NOT_REQUIRED, "not permitted"),
        ("promo.gate.vs_champion.noworse_metrics", NOT_REQUIRED, "not permitted"),
        ("promo.gate.vs_champion.min_improvement", NOT_REQUIRED, "not permitted"),
        # the M§37 vetoes and the approval tap cannot be waived either
        ("promo.gate.vs_champion.noworse_metrics.drawdown", NOT_REQUIRED, "not permitted"),
        ("promo.require_user_approval", NOT_REQUIRED, "not permitted"),
    ],
)
def test_an_invalid_pinned_value_is_refused_at_demote_and_never_stored(
    key: str, bad: str, message: str
) -> None:
    """r1b MINOR: every pinned value is validated with ``direction(key, v, v)`` at construction.
    Mutant: ``_valid`` without its ``direction`` call (the ``_present``-only check of 3822e2a94):
    each pin below is stored and fails only at a later evaluation."""
    pinned: dict[str, PolicyValue] = {**policy_p1(), key: bad}
    with pytest.raises(ValueError, match=message):
        demotion_pin("P1", pinned, T_DEMOTE_NS, "PAPER")
    with pytest.raises(ValueError, match=message):
        DemotionPin(policy_ref="P1", values=pinned, demoted_at_ns=0, horizon_ns=0)
    # the same policy with the key's valid value is pinned and usable at once
    pin = demotion_pin("P1", {**pinned, key: example(key)}, T_DEMOTE_NS, "PAPER")
    assert effective_values(policy_p1(), pin, T_DEMOTE_NS).pins_used == ("P1",)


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


def test_an_unregistered_key_held_by_several_pins_takes_the_earliest_demotions_value() -> None:
    """r1b MINOR: the documented rule, on keys that are genuinely unregistered (a number and a
    text; the approval tap now has a row and resolves tighter-of, see the next test). Mutant: the
    loop of 3822e2a94, where a later pin replaces an unregistered key whenever its value differs
    (the latest pin's value wins)."""
    note = "promo.extra_note"
    for unregistered in ("promo.extra", note):
        assert unregistered not in REGISTER, unregistered
        assert unregistered not in VALUE_KINDS, unregistered
    first_values: dict[str, PolicyValue] = {**policy_p1(), "promo.extra": Decimal(1), note: "A"}
    first_values[COOLDOWN] = Decimal(100)
    first_values[DWELL_PAPER] = Decimal(0)
    second_values: dict[str, PolicyValue] = {**first_values, "promo.extra": Decimal(2)}
    second_values[note] = "B"
    first = demotion_pin("P1", first_values, 0, "PAPER")
    second = demotion_pin("P1b", second_values, 60 * NS_PER_SECOND, "PAPER")
    current: dict[str, PolicyValue] = {**policy_p1(), "promo.extra": Decimal(3), note: "B"}
    # inside both horizons, then after the first pin's own horizon while the group still binds
    for now_s in (90, 150):
        for pins in ((first, second), (second, first)):
            result = effective_values(current, pins, now_s * NS_PER_SECOND)
            assert result.pins_used == ("P1", "P1b")
            assert result.values["promo.extra"] == Decimal(1)
            assert result.values[note] == "A"
            assert {"promo.extra", note} <= set(result.overridden_keys)
    # a key that only the later pin holds takes that pin's value
    later_values: dict[str, PolicyValue] = {**second_values, "promo.later": Decimal(7)}
    later = demotion_pin("P1c", later_values, 60 * NS_PER_SECOND, "PAPER")
    joined = effective_values(current, (first, later), 90 * NS_PER_SECOND)
    assert (joined.values["promo.extra"], joined.values["promo.later"]) == (Decimal(1), Decimal(7))
    # equal pinned values are no conflict: the shared value applies
    same_values: dict[str, PolicyValue] = {**second_values, "promo.extra": Decimal(1)}
    same = demotion_pin("P1d", same_values, 60 * NS_PER_SECOND, "PAPER")
    shared = effective_values(current, (same, first), 90 * NS_PER_SECOND)
    assert shared.values["promo.extra"] == Decimal(1)


PIN_MODULE: Final = Path(promo_pin.__file__)
APPROVAL_ROW: Final = "    rows[APPROVAL_KEY] = _APPROVAL\n"
"""The exact line of ``_build_register`` that gives the approval tap its ORDERED row."""


def _module_from(source: str, name: str, monkeypatch: pytest.MonkeyPatch) -> types.ModuleType:
    """A fresh build of ``promo_pin`` from ``source``, original or mutated (as test_promo_gate)."""
    module = types.ModuleType(name)
    module.__file__ = str(PIN_MODULE)
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(source, str(PIN_MODULE), "exec"), module.__dict__)  # noqa: S102
    return module


def _approval_at_the_horizon(module: types.ModuleType) -> tuple[tuple[str, ...], object]:
    """On a build of ``promo_pin``: the pins used and the approval tap that govern an evaluation
    at exactly the pin horizon, with the tap ON in the current policy and OFF in the pinned one."""
    pinned: dict[str, PolicyValue] = {**policy_p1(), BOOL_KEY: OFF}
    current: dict[str, PolicyValue] = {**policy_p1(), BOOL_KEY: ON}
    pin = module.demotion_pin("P1", pinned, T_DEMOTE_NS, "PAPER")
    result = module.effective_values(current, pin, pin.horizon_ns)
    return tuple(result.pins_used), result.values[BOOL_KEY]


def test_a_pinned_off_never_overrides_a_tap_switched_on_at_the_inclusive_horizon() -> None:
    """r3a MINOR (a fail-open at the horizon): with the tap ON now and OFF in the pin, the
    evaluation at exactly ``now_ns == horizon`` (the pin still binds) runs with the tap ON: the
    tighter-of rule keeps ON. A pinned ON also keeps the tap ON over a current OFF until the
    horizon, and the current OFF applies after it. Fails on 23cd45a75 (unregistered: the pinned
    OFF applied at the horizon). Mutant: the key left unregistered (its register line removed),
    shown RED on the mutated source by the next test."""
    assert _approval_at_the_horizon(promo_pin) == (("P1",), True)

    pin = demotion_pin("P1", {**policy_p1(), BOOL_KEY: ON}, T_DEMOTE_NS, "PAPER")
    current: dict[str, PolicyValue] = {**policy_p1(), BOOL_KEY: OFF}
    at = effective_values(current, pin, pin.horizon_ns)
    assert (at.pins_used, at.values[BOOL_KEY]) == (("P1",), True)
    assert BOOL_KEY in at.overridden_keys
    after = effective_values(current, pin, pin.horizon_ns + 1)
    assert (after.pins_used, after.values[BOOL_KEY]) == ((), False)


def test_the_approval_control_goes_red_when_the_key_is_left_unregistered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The control above on two builds of the module from the same source: the original keeps
    the tap ON at the horizon; the mutant without the approval row applies the pinned OFF."""
    source = PIN_MODULE.read_text(encoding="utf-8")
    assert source.count(APPROVAL_ROW) == 1
    original = _module_from(source, "promo_pin_approval_original", monkeypatch)
    mutant = _module_from(
        source.replace(APPROVAL_ROW, ""), "promo_pin_approval_mutant", monkeypatch
    )
    assert BOOL_KEY in original.REGISTER
    assert BOOL_KEY not in mutant.REGISTER

    assert _approval_at_the_horizon(original) == (("P1",), True)
    assert _approval_at_the_horizon(mutant) == (("P1",), False)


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


# Cross-module controls: the register and its value domain against the kernels that read them

GATE_VALUES: Final[Mapping[str, PolicyValue]] = {
    "promo.gate.vs_champion.noworse_metrics": Decimal("0.10"),
    **dict.fromkeys(MEMBERS, MEMBER_REQUIRED),
    "promo.gate.vs_champion.min_improvement": Decimal(0),
    "promo.tail_q": Decimal("0.05"),
    INT_KEY: 3,
    "promo.ci_level": Decimal("0.95"),
    BOOL_KEY: False,
}
"""The ``promo_gate`` policy (LR 8.3 as amended by plan 5.9) in reading order, each scalar value of
the exact type of its ``PromoPolicy`` field, each member as its policy text."""
GATE_FIELDS: Final[Mapping[str, str]] = {
    "promo.gate.vs_champion.noworse_metrics": "noworse_margin",
    "promo.gate.vs_champion.min_improvement": "min_improvement",
    "promo.tail_q": "tail_q",
    INT_KEY: "max_concurrent_challengers",
    "promo.ci_level": "ci_level",
    BOOL_KEY: "require_user_approval",
}
PROBES: Final[tuple[Any, ...]] = (
    NOT_REQUIRED,
    MEMBER_REQUIRED,
    "OPTIONAL",
    "",
    0.5,
    Decimal("NaN"),
    Decimal("Infinity"),
    3,
    True,
    False,
)
"""Values each gate key is probed with besides its valid one: waiver, member text, other text,
float, NaN, infinity, int and bool. No probe is a finite Decimal, so a range of the reader
(refused by the gate, not a type of the pin) never decides a probe."""
LATE_NS: Final = 10_000_000 * NS_PER_SECOND


def _pin_accepts(key: str, value: Any) -> bool:
    try:
        direction(key, value, value)
    except (TypeError, ValueError):
        return False
    return True


def _gate_accepts(key: str, value: object) -> bool:
    try:
        policy_from_values({**GATE_VALUES, key: value})
    except PromoGateError:
        return False
    return True


def test_the_register_and_the_gate_read_the_same_vs_champion_keys_with_one_spelling() -> None:
    """Mutants: a member renamed in one module only (``fee_slippage_drag`` spelt ``cost_drag``);
    the gate no longer reading a member key (its waiver or absence then builds a policy); the
    ``min_improvement`` row dropped (fails on 3822e2a94, whose gate read no member key); the
    approval row dropped (every gate key has a register row)."""
    prefix = "promo.gate.vs_champion."
    register = {key for key in REGISTER if key.startswith(prefix)}
    gate = {key for key in POLICY_KEYS if key.startswith(prefix)}
    assert register == gate == {NOWORSE_MARGIN_KEY, *MEMBERS, f"{prefix}min_improvement"}
    assert NOWORSE_MEMBERS == promo_gate.NOWORSE_MEMBERS
    assert tuple(f"{NOWORSE_MARGIN_KEY}.{member}" for member in NOWORSE_MEMBERS) == MEMBERS
    assert NOWORSE_MEMBER_KEYS == MEMBERS
    assert tuple(GATE_VALUES) == POLICY_KEYS
    for key in POLICY_KEYS:
        assert key in VALUE_KINDS, key
        assert key in REGISTER, key
    # the gate reads every member under the same spelling: a waived or absent one is refused
    # naming it, and the pin refuses the same waiver
    for member in MEMBERS:
        absent = {key: value for key, value in GATE_VALUES.items() if key != member}
        for values in ({**GATE_VALUES, member: NOT_REQUIRED}, absent):
            with pytest.raises(PromoGateError) as error:
                policy_from_values(values)
            assert (error.value.code.value, error.value.key) == ("SYS.POLICY_INCOMPLETE", member)
        assert _pin_accepts(member, NOT_REQUIRED) is False


@pytest.mark.parametrize("key", POLICY_KEYS)
def test_the_pin_accepts_exactly_the_values_the_gate_reads(key: str) -> None:
    """The value domain of the pin equals the gate's typed reader, waivers included: the
    ``NOT_REQUIRED`` probe is refused by both on every gate key (the margin, each member, the
    paired primary and the scalars). Fails on 3822e2a94 (the int count and the bool switch
    refused by the pin, the margin's waiver accepted by it) and on 23cd45a75 (the member waiver
    accepted by both). Mutants: ``VALUE_KINDS`` typing the count WHOLE; the margin row waivable
    again; a member row or the ``min_improvement`` row waivable in the pin only, or its waiver
    read by the gate only."""
    probes = (GATE_VALUES[key], *PROBES)
    verdicts = {
        repr(value): (_pin_accepts(key, value), _gate_accepts(key, value)) for value in probes
    }
    assert all(pin is gate for pin, gate in verdicts.values()), verdicts
    accepted = [name for name, (pin, _) in verdicts.items() if pin]
    assert repr(GATE_VALUES[key]) in accepted
    assert len(accepted) < len(verdicts)


IMPROVEMENT_KEY: Final = "promo.gate.vs_champion.min_improvement"


def test_the_paired_primary_refuses_the_waiver_in_the_pin_and_in_the_gate() -> None:
    """M§37 ("the Challenger must prove superiority before replacing the Champion"; LR-24 b): the
    pin and the gate both refuse ``NOT_REQUIRED`` on ``min_improvement``, the gate naming the key,
    so no policy, classified change or pin carries a waived paired primary. Fails on 0eaf35fba,
    whose register row was waivable and whose gate read the waiver as None (both accepted it).
    Mutants: the row built from ``_FALLS_CRITERION`` again (the pin half turns RED); ``promo_gate``
    reading the key with a waivable reader (the gate half)."""
    row = REGISTER[IMPROVEMENT_KEY]
    assert (row.loosen_when, row.waivable) == (LoosenWhen.FALLS, False)
    assert _pin_accepts(IMPROVEMENT_KEY, NOT_REQUIRED) is False
    assert _gate_accepts(IMPROVEMENT_KEY, NOT_REQUIRED) is False
    # the valid number is accepted by both, so the refusal belongs to the waiver alone
    assert _pin_accepts(IMPROVEMENT_KEY, Decimal(0)) is True
    assert _gate_accepts(IMPROVEMENT_KEY, Decimal(0)) is True
    with pytest.raises(WaiverNotPermittedError, match="not permitted"):
        direction(IMPROVEMENT_KEY, Decimal(0), NOT_REQUIRED)
    with pytest.raises(PromoGateError) as error:
        policy_from_values({**GATE_VALUES, IMPROVEMENT_KEY: NOT_REQUIRED})
    assert (error.value.code.value, error.value.key) == ("SYS.POLICY_INCOMPLETE", IMPROVEMENT_KEY)

    values = _typed_policy()
    waived = {**values, IMPROVEMENT_KEY: NOT_REQUIRED}
    with pytest.raises(WaiverNotPermittedError):
        classify_policy_change(values, waived)
    with pytest.raises(WaiverNotPermittedError):
        demotion_pin("P1", waived, 0, "PAPER")
    # a lower minimum stays an ordinary LOOSEN of the number ("falls includes more negative")
    lowered = {**values, IMPROVEMENT_KEY: Decimal("-0.01")}
    assert classify_policy_change(values, lowered) is PolicyChange.LOOSEN
    assert policy_from_values(lowered).min_improvement == Decimal("-0.01")


def _evaluate_criteria(gate: Gate, values: Mapping[str, object]) -> None:
    """Run ``evaluate_gate`` on ``values`` with empty evidence long after the stage was entered;
    any status is a reading of the policy, a ``PromoGateError`` its refusal."""
    evidence = GateEvidence(trades=0, span_ns=0, distinct_regimes=0, unresolved_incidents=0)
    timing = GateTiming(now_ns=LATE_NS, stage_entered_ns=0)
    evaluate_gate(gate, values, evidence, timing, min_n_floor=1, persistence_count=0, counted=True)


def _criteria_waiver_refusal(
    gate: Gate, key: str, base: Mapping[str, object] = TEMPLATE_LR83
) -> str | None:
    """The key ``evaluate_gate`` names when it refuses ``NOT_REQUIRED`` at ``key`` (``base``
    elsewhere) with ``WaiverRefusedError``, or None when it reads the waiver."""
    values = {**base, key: NOT_REQUIRED}
    try:
        _evaluate_criteria(gate, values)
    except WaiverRefusedError as error:
        return error.key
    return None


def _criteria_refuses_waiver(
    gate: Gate, key: str, base: Mapping[str, object] = TEMPLATE_LR83
) -> bool:
    """Whether ``evaluate_gate`` refuses the waiver at ``key`` itself. A ``WaiverRefusedError``
    naming another key fails the test: a refusal counts only for the key it names."""
    named = _criteria_waiver_refusal(gate, key, base)
    if named is not None and named != key:
        pytest.fail(f"{gate.value}: the waiver refusal names {named}, not the probed {key}")
    return named == key


def test_a_waiver_refusal_counts_only_for_the_key_it_names() -> None:
    """r3a MINOR: ``_criteria_refuses_waiver`` checks ``error.key``. With a foreign protected
    waiver in the policy (``min_trades`` NOT_REQUIRED, read first), probing the waivable
    ``max_drawdown_fraction`` raises a refusal that names ``min_trades``: the checked helper fails
    the test, where the helper of 23cd45a75 (any ``WaiverRefusedError`` counted) classed the
    waivable key as refused. Mutants: the ``pytest.fail`` guard removed (the helper then
    silently returns ``named == key``, False for the foreign key, so the
    ``pytest.raises(pytest.fail.Exception)`` expectation below turns RED); the helper of
    23cd45a75 put back (any ``WaiverRefusedError`` returns True without ``pytest.fail``: the same
    expectation turns RED)."""
    gate = Gate.PAPER_TO_SHADOW
    protected = "promo.gate.paper_to_shadow.min_trades"
    probed = "promo.gate.paper_to_shadow.max_drawdown_fraction"
    foreign: dict[str, object] = {**TEMPLATE_LR83, protected: NOT_REQUIRED}
    assert REGISTER[probed].waivable
    assert not REGISTER[protected].waivable

    assert _criteria_waiver_refusal(gate, probed, foreign) == protected
    assert _criteria_waiver_refusal(gate, probed) is None
    assert _criteria_refuses_waiver(gate, probed) is False
    assert _criteria_refuses_waiver(gate, protected) is True
    with pytest.raises(pytest.fail.Exception, match="names"):
        _criteria_refuses_waiver(gate, probed, foreign)


@pytest.mark.parametrize("gate", list(Gate))
def test_the_register_waives_exactly_what_promo_criteria_waives(gate: Gate) -> None:
    """``REGISTER.waivable`` against the real criteria kernel, for all five gates: ``NOT_REQUIRED``
    raises ``WaiverRefusedError`` exactly on the non-waivable keys of ``required_keys(gate)``.
    Mutants: ``min_trades`` built from ``_FALLS_CRITERION`` in the register; ``promo_criteria``
    making ``max_unresolved_incidents`` non-waivable."""
    keys = required_keys(gate)
    assert set(keys) <= set(REGISTER)
    refused = [key for key in keys if _criteria_refuses_waiver(gate, key)]
    protected = [key for key in keys if not REGISTER[key].waivable]
    assert refused == protected
    assert 0 < len(protected) < len(keys)
    for key in keys:
        if REGISTER[key].waivable:
            assert direction(key, example(key), NOT_REQUIRED) is Direction.LOOSEN, key
        else:
            with pytest.raises(WaiverNotPermittedError):
                direction(key, example(key), NOT_REQUIRED)


HALF: Final = Decimal("0.5")
UNIT: Final = Decimal(1)
LEAKAGE_KEY: Final = "promo.gate.lab_to_paper.require.leakage_flags"
LEAKAGE_WHOLE: Final = '    "promo.gate.lab_to_paper.require.leakage_flags",\n'
"""The exact ``_WHOLE_KEYS`` entry of ``promo_pin`` that the mutant below drops."""


def _criteria_reads(gate: Gate, key: str, value: Decimal) -> bool:
    """Whether ``evaluate_gate`` reads ``value`` at ``key`` (``TEMPLATE_LR83`` elsewhere). A
    refusal naming another key fails the test: it would not belong to the probe."""
    values = {**TEMPLATE_LR83, key: value}
    try:
        _evaluate_criteria(gate, values)
    except PromoGateError as error:
        if error.key != key:
            pytest.fail(f"{gate.value}: the refusal names {error.key}, not the probed {key}")
        return False
    return True


def _pin_reads(module: types.ModuleType, key: str, value: Decimal) -> bool:
    """Whether a build of ``promo_pin`` accepts ``value`` at ``key`` (``direction(key, v, v)``)."""
    try:
        module.direction(key, value, value)
    except (TypeError, ValueError):
        return False
    return True


def _integral_domain_disagreements(module: types.ModuleType, gate: Gate) -> list[str]:
    """The keys of ``required_keys(gate)`` where a build of ``promo_pin`` and the criteria reader
    disagree, by behaviour: on accepting the fractional probe 0.5, on being integral-only (the
    integral probe 1 accepted, 0.5 refused), or where the pin refuses the integral probe the
    reader accepts. Ranges stay with the reader (1 is outside ``promo.ci_level``'s open
    interval), so only the acceptance of integral and fractional values is compared."""
    found: list[str] = []
    for key in required_keys(gate):
        pin_unit, pin_half = _pin_reads(module, key, UNIT), _pin_reads(module, key, HALF)
        reader_unit = _criteria_reads(gate, key, UNIT)
        reader_half = _criteria_reads(gate, key, HALF)
        pin_whole = pin_unit and not pin_half
        reader_whole = reader_unit and not reader_half
        disagrees = pin_half is not reader_half or pin_whole is not reader_whole
        if disagrees or (reader_unit and not pin_unit):
            found.append(key)
    return found


@pytest.mark.parametrize("gate", list(Gate))
def test_the_pin_types_whole_exactly_the_keys_the_criteria_reader_reads_as_integral(
    gate: Gate,
) -> None:
    """r3a MINOR: no control held ``VALUE_KINDS`` WHOLE against the integral domains of
    ``promo_criteria`` (COUNT, the persistence, dwell and cooldown readers). For every key of
    ``required_keys(gate)``: the in-domain fractional probe 0.5 and the integral probe 1, each
    through ``direction(key, v, v)`` and through ``evaluate_gate`` on ``TEMPLATE_LR83`` with that
    key changed, agree, and the pin types WHOLE exactly the keys the reader reads as integral.
    Mutants: one ``_WHOLE_KEYS`` entry dropped (leakage_flags typed DECIMAL), shown RED on the
    mutated source by the next test; ``promo_criteria`` moving ``max_unresolved_incidents`` to
    NONNEGATIVE (the reader then accepts 0.5 where the pin refuses it)."""
    assert _integral_domain_disagreements(promo_pin, gate) == []
    for key in required_keys(gate):
        reader_whole = _criteria_reads(gate, key, UNIT) and not _criteria_reads(gate, key, HALF)
        assert (VALUE_KINDS[key] is ValueKind.WHOLE) is reader_whole, key


def test_the_integral_domain_control_goes_red_when_a_whole_key_is_dropped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The control above on two builds of ``promo_pin`` from the same source: the original agrees
    with the criteria reader on every LAB to PAPER key; the mutant without the leakage_flags
    WHOLE entry accepts 0.5 there while the reader's COUNT refuses it (RED on that key)."""
    source = PIN_MODULE.read_text(encoding="utf-8")
    assert source.count(LEAKAGE_WHOLE) == 1
    original = _module_from(source, "promo_pin_whole_original", monkeypatch)
    mutant = _module_from(source.replace(LEAKAGE_WHOLE, ""), "promo_pin_whole_mutant", monkeypatch)
    assert original.VALUE_KINDS[LEAKAGE_KEY] is original.ValueKind.WHOLE
    assert mutant.VALUE_KINDS[LEAKAGE_KEY] is mutant.ValueKind.DECIMAL

    assert _integral_domain_disagreements(original, Gate.LAB_TO_PAPER) == []
    assert _integral_domain_disagreements(mutant, Gate.LAB_TO_PAPER) == [LEAKAGE_KEY]


def _typed_policy() -> dict[str, PolicyValue]:
    values: dict[str, PolicyValue] = dict(TEMPLATE_LR83)
    values.update(GATE_VALUES)
    return values


def test_the_real_typed_policy_flows_through_the_pin_into_both_gate_kernels() -> None:
    """The r1b MAJOR, end to end: ``TEMPLATE_LR83`` plus the gate's values with ``PromoPolicy``'s
    own field types, through ``classify_policy_change`` and ``effective_values`` with a pin, back
    into ``policy_from_values``, ``promotion_verdict`` and ``evaluate_gate``. Fails on 3822e2a94,
    whose ``_checked`` refused the int count with ``TypeError`` at the first classification.
    The current policy switches the approval tap ON (a TIGHTEN that applies at once) and removes
    the drawdown member (a LOOSEN the pin overrides; the gate refuses the current policy alone).
    Mutants: the count typed WHOLE; the approval switch left out of ``VALUE_KINDS``; the approval
    row dropped (the pinned OFF would then govern at the horizon)."""
    field_types = {field.name: field.type for field in fields(PromoPolicy)}
    for key, name in GATE_FIELDS.items():
        allowed = get_args(field_types[name]) or (field_types[name],)
        assert type(GATE_VALUES[key]) in allowed, key

    values = _typed_policy()
    assert classify_policy_change(None, values) is PolicyChange.BOOTSTRAP
    baseline = policy_from_values(values)
    assert (baseline.max_concurrent_challengers, baseline.require_user_approval) == (3, False)

    pin = demotion_pin("P1", values, 0, "PAPER")
    assert pin.horizon_ns == HORIZON_S * NS_PER_SECOND  # the 8.5 cooldown beats the PAPER dwell
    drawdown_member = MEMBERS[0]
    paper_min_trades = "promo.gate.paper_to_shadow.min_trades"
    current = dict(values)
    current[INT_KEY] = 5  # LOOSEN
    current[BOOL_KEY] = True  # the tap switched ON: TIGHTEN
    del current[drawdown_member]  # removed: LOOSEN (a member cannot be waived)
    current[paper_min_trades] = Decimal(60)  # TIGHTEN (template 50)
    assert classify_policy_change(values, current) is PolicyChange.MIXED

    result = effective_values(current, pin, pin.horizon_ns)
    assert result.pins_used == ("P1",)
    assert result.overridden_keys == tuple(sorted((INT_KEY, drawdown_member)))
    assert type(result.values[INT_KEY]) is int
    assert result.values[INT_KEY] == 3
    assert result.values[BOOL_KEY] is True
    assert result.values[drawdown_member] == MEMBER_REQUIRED
    assert result.values[paper_min_trades] == Decimal(60)

    # the verdict kernel reads the effective values: the pinned policy with the tap ON, the
    # drawdown member REQUIRED
    assert policy_from_values(result.values) == replace(baseline, require_user_approval=True)
    champion = NicheMetrics(
        drawdown=Decimal("0.10"),
        cvar=Decimal(1),
        cost_drag=Decimal("0.20"),
        stability=Decimal("0.70"),
        regime_robustness=Decimal("0.05"),
    )
    case = PromotionCase(
        candidate="v",
        challenger=replace(champion, drawdown=Decimal("0.35")),
        champion=champion,
        paired_lcb=Decimal("0.02"),
        e_values={"v": Decimal(25)},
        evidence=(EvidenceRow(1),),
        last_demotion_ms=0,
        loss_event_active=False,
        raises_allocation=True,
    )
    pinned = promotion_verdict(policy_from_values(result.values), case)
    assert (pinned.verdict, pinned.failed) == (Verdict.HOLD, (Criterion.DRAWDOWN,))
    # a challenger that passes every row now waits for the tap the current policy switched on
    passing = promotion_verdict(
        policy_from_values(result.values), replace(case, challenger=champion)
    )
    assert (passing.verdict, passing.code) == (Verdict.AWAIT_APPROVAL, VerdictCode.APPROVAL_PENDING)
    # the current policy alone lacks the drawdown member: the gate refuses it, nothing promoted
    with pytest.raises(PromoGateError) as error:
        policy_from_values(current)
    assert (error.value.code.value, error.value.key) == ("SYS.POLICY_INCOMPLETE", drawdown_member)

    # the criteria kernel reads the same values: the current TIGHTEN of min_trades applies at once
    timing = GateTiming(now_ns=pin.horizon_ns, stage_entered_ns=0, last_demotion_ns=0)
    at_bounds = GateEvidence(
        trades=60,
        span_ns=21 * DAY_NS,
        distinct_regimes=2,
        unresolved_incidents=0,
        expectancy_lcb_r=Decimal("-0.10"),
        drawdown_fraction=Decimal("0.15"),
        slippage_model_error=Decimal("0.50"),
        e_value=Decimal(20),
    )
    outcomes = []
    for evidence in (at_bounds, replace(at_bounds, trades=55)):
        evaluation = evaluate_gate(
            Gate.PAPER_TO_SHADOW,
            result.values,
            evidence,
            timing,
            min_n_floor=1,
            persistence_count=2,
            counted=True,
        )
        outcomes.append((evaluation.status, evaluation.code, evaluation.failed))
    assert outcomes == [
        (GateStatus.PASSED, GateCode.CRITERIA_PASSED, ()),
        (GateStatus.HOLD, GateCode.CRITERIA_FAILED, (GateCriterion.MIN_TRADES,)),
    ]
