"""The closed ``promo.*`` key table of the five P16 lane kernels (learning plan LE13; LR-T05).

The lane kernels are ``promo_gate`` (LE13a, the verdict), ``promo_criteria`` (LE13e, the gate
criteria and persistence), ``promo_alloc`` (LE13g, the allocation share), ``promo_pin`` (the LR-32
register and the LR-44 demotion pin) and ``promo_stage`` (the ladder). ``promo_stage`` reads no
``promo.*`` key: its policy values are plain parameters. The keys the lane consumes are
``promo_gate.POLICY_KEYS``, ``required_keys(g)`` for every ``Gate``,
``promo_alloc.ALLOC_POLICY_KEYS`` and the keys ``promo_pin`` reads itself: ``promo.eval_interval_s``
in ``counts_toward_persistence`` and, in the horizon of ``demotion_pin``, the cooldown and the dwell
of every stage that has a dwell row. Each set is measured from the real module when a test runs.

* Every consumed key has its LR-32 register row (LR-T05: "every key of 8.3 and 8.5 has a row").
  Rows outside the five pure kernels include owner-bound PAPER/probation/cap entries and
  the historical ``NOT_CONSUMED_YET`` list transcribed here from
  ``docs/LEARNING_RESEARCH.md`` 8.5: the trigger thresholds and windows, every
  ``promo.demote.<trigger>.action``, ``promo.demote.open_positions_policy``,
  ``promo.demote.flatten_after_s`` and ``promo.retire.*``. Each row names its future consumer:
  ``promo_demote`` (LE13d; on ``origin/claude/p16-demote-landing-r4b`` its
  ``STAGE_POLICY_KEYS`` hold the fifteen trigger keys and ``retire_due`` takes the two
  ``promo.retire.*`` values; it reaches the lane after r5a) or the core desk (the expectancy CUSUM
  that LE1 runs with ``arl0_trades``, whose alarm ``promo_demote`` takes as a fact, and the open
  positions of a demoted version). The cross-module control of ``promo_demote``'s keys and value
  types that the ``promo_pin`` docstring announces waits until ``promo_demote`` is on the lane.
* Cross-module spellings asserted here, module against module: the challenger count in
  ``promo_gate``, ``promo_pin`` and ``ALLOC_POLICY_KEYS``; the approval tap (``promo_gate`` and
  ``promo_pin``) and ``promo.ci_level`` (``promo_gate`` and ``promo_criteria``); the member value
  ``REQUIRED``; the cooldown, the dwell prefix, ``NOT_REQUIRED``, the seconds unit, the dwell each
  gate reads and the template keys (``promo_criteria`` against ``promo_pin``);
  ``promo_stage.STAGES`` against ``promo_pin.STAGES``, the live tiers of the allocation keys and
  the rung actions of the register; the ``Gate`` values against the gate names inside the
  register keys. Already covered, not repeated here (tests of ``test_promo_pin`` unless named):
  the no-worse margin, the five member names, the member keys and the ``vs_champion`` key set
  (``test_the_register_and_the_gate_read_the_same_vs_champion_keys_with_one_spelling``, which also
  holds ``POLICY_KEYS`` equal to a literal tuple); the gate's type probes and waivers
  (``test_the_pin_accepts_exactly_the_values_the_gate_reads``); ``required_keys`` within the
  register and the waiver set (``test_the_register_waives_exactly_what_promo_criteria_waives``);
  WHOLE against the integral criteria domains
  (``test_the_pin_types_whole_exactly_the_keys_the_criteria_reader_reads_as_integral``);
  ``VALUE_KINDS`` against the register (``test_the_value_kinds_are_the_closed_per_key_type_table``);
  the register's dwell keys (``test_every_key_of_8_3_and_8_5_has_exactly_its_register_row``);
  each ``STAGES`` against a literal (``test_the_stages_are_the_closed_set_of_the_rung_order`` and
  ``test_promo_stage.test_the_stage_set_is_closed_with_the_register_spelling``);
  ``ALLOC_POLICY_KEYS`` against its template
  (``test_promo_alloc.test_the_template_builds_with_its_values``).
* Value domain (r4c MINOR 2 of review p16 r4, criteria-alloc-r4c). For every consumed key, each
  boundary value its reader accepts is accepted by ``promo_pin`` (``direction(key, v, v)`` is
  NEUTRAL) and is exactly of the Python type of its ``VALUE_KINDS`` kind. The boundaries are read
  from each reader's own code: ``_gate_policy`` and ``_int64`` of ``promo_criteria`` (COUNT 0,
  FRACTION 0 and 1, ``promo.persistence_windows`` 1 to ``2**63 - 1``, the dwell and the cooldown 0
  to ``9223372036`` s), ``PromoPolicy`` of ``promo_gate`` (``promo.tail_q`` and ``promo.ci_level``
  just inside the open unit interval, a margin of 0, at least one challenger, both switch values),
  ``AllocPolicy`` of ``promo_alloc`` (shares in ``(0, 1]``) and ``_seconds_ns`` of ``promo_pin``.
  A value just outside each bound is refused by its reader naming the key, so each row sits on its
  edge.
* The known fail-closed superset. ``promo_pin`` checks types; ranges stay with the readers
  (``promo_pin`` docstring, "Value domain"). So the pin accepts values a kernel refuses:
  ``promo.tail_q`` 1 (``promo_gate``), ``dsr_min`` 1.5 and a PAPER dwell of ``9223372037`` s
  (``promo_criteria``) and a champion share of 1.5 (``promo_alloc``), one row per reading kernel at
  least. Such a value, classified or pinned, reaches its reader, which refuses it with
  ``SYS.POLICY_INCOMPLETE`` naming the key: nothing is promoted (fail closed).

Every control runs its subject on concrete inputs and its docstring names a mutant that turns it
RED; the two monkeypatch controls show theirs on the real modules (lesson 81). Every test here is
UNRUN-PENDING-LINUX: no test runs on the Windows host (lesson 82).
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final, cast

import pytest

from trader_domain import promo_alloc, promo_criteria, promo_gate, promo_pin, promo_stage
from trader_domain.promo_alloc import alloc_policy_from_values
from trader_domain.promo_criteria import (
    TEMPLATE_LR83,
    TEMPLATE_PLAN59,
    Gate,
    GateEvidence,
    GateTiming,
    evaluate_gate,
    required_keys,
)
from trader_domain.promo_gate import GateRefusal, PromoGateError, policy_from_values
from trader_domain.promo_pin import (
    REGISTER,
    VALUE_KINDS,
    Direction,
    PolicyValue,
    ValueKind,
    counts_toward_persistence,
    demotion_pin,
    direction,
)
from trader_domain.promo_stage import LIVE_TIERS, RungAction, Stage

# --- the keys, spelt from LEARNING_RESEARCH 8.3, 8.5 and the LR-32 register --------------------

CHALLENGERS: Final = "promo.max_concurrent_challengers"
APPROVAL: Final = "promo.require_user_approval"
CI_LEVEL: Final = "promo.ci_level"
TAIL_Q: Final = "promo.tail_q"
PERSISTENCE: Final = "promo.persistence_windows"
EVAL_INTERVAL: Final = "promo.eval_interval_s"
COOLDOWN: Final = "promo.cooldown_s.after_demotion"
DWELL_PREFIX: Final = "promo.min_dwell_s."
DWELL_STAGES: Final = ("PAPER", "SHADOW", "CONTROLLED_LIVE")
DWELL_KEYS: Final = tuple(f"{DWELL_PREFIX}{stage}" for stage in DWELL_STAGES)
MARGIN: Final = "promo.gate.vs_champion.noworse_metrics"
MEMBER_KEYS: Final = tuple(
    f"{MARGIN}.{member}"
    for member in ("drawdown", "tail_cvar", "fee_slippage_drag", "stability", "regime_robustness")
)
IMPROVEMENT: Final = "promo.gate.vs_champion.min_improvement"
CAP_CONTROLLED_LIVE: Final = "promo.alloc.CONTROLLED_LIVE.cap_fraction"
CAP_FULL_LIVE: Final = "promo.alloc.FULL_LIVE.cap_fraction"
CAP_LIVE: Final = "promo.alloc.live.cap_fraction"
CHAMPION_SHARE: Final = "promo.handover.champion_share"
REQUIRED: Final = "REQUIRED"
WAIVER: Final = "NOT_REQUIRED"
GATES: Final = (
    "lab_to_paper",
    "observe_to_paper",
    "paper_to_shadow",
    "shadow_to_controlled_live",
    "controlled_live_to_full_live",
)
"""The gates of LR 8.3 in rung order."""

PROMO_DEMOTE: Final = "promo_demote"
CORE_DESK: Final = "core desk"
NOT_CONSUMED_YET: Final[Mapping[str, str]] = {
    # LR 8.5 trigger table, column Keys (promo.demote.)
    "promo.demote.drawdown.soft_fraction": PROMO_DEMOTE,
    "promo.demote.drawdown.hard_fraction": PROMO_DEMOTE,
    "promo.demote.expectancy.arl0_trades": CORE_DESK,
    "promo.demote.exec_incidents.max": PROMO_DEMOTE,
    "promo.demote.exec_incidents.window_days": PROMO_DEMOTE,
    "promo.demote.protection_failures.max": PROMO_DEMOTE,
    "promo.demote.aal.max_hours": PROMO_DEMOTE,
    "promo.demote.dq.max_hours": PROMO_DEMOTE,
    "promo.demote.slip_error": PROMO_DEMOTE,
    # LR 8.5: the Action column of each trigger row is its own key
    "promo.demote.drawdown.action": PROMO_DEMOTE,
    "promo.demote.expectancy.action": PROMO_DEMOTE,
    "promo.demote.exec_incidents.action": PROMO_DEMOTE,
    "promo.demote.protection_failures.action": PROMO_DEMOTE,
    "promo.demote.aal.action": PROMO_DEMOTE,
    "promo.demote.dq.action": PROMO_DEMOTE,
    "promo.demote.slip_error.action": PROMO_DEMOTE,
    # LR 8.5 and LR-27: the open positions of a demoted version
    "promo.demote.open_positions_policy": CORE_DESK,
    "promo.demote.flatten_after_s": CORE_DESK,
    # LR 8.5: retirement after max_demotions within window_days
    "promo.retire.max_demotions": PROMO_DEMOTE,
    "promo.retire.window_days": PROMO_DEMOTE,
}
"""Historical 8.5 rows not consumed by the five pure kernels; no second runtime is implied."""

OWNER_BOUND_POLICY: Final = "original owner-bound policy producer"
OWNER_BOUND_KEYS: Final[Mapping[str, str]] = {
    # P13 PAPER thresholds and consistency, retained by the policy projection.
    "promo.paper.min_trades": OWNER_BOUND_POLICY,
    "promo.paper.min_n_eff": OWNER_BOUND_POLICY,
    "promo.paper.min_days": OWNER_BOUND_POLICY,
    "promo.paper.min_regimes": OWNER_BOUND_POLICY,
    "promo.paper.eprocess_alpha": OWNER_BOUND_POLICY,
    "promo.paper.elond": OWNER_BOUND_POLICY,
    "promo.paper.slip_ratio_max": OWNER_BOUND_POLICY,
    "promo.paper.backtest_consistency_z": OWNER_BOUND_POLICY,
    # One strategy probation and one cap relative to the original P4 rung.
    "promo.probation.min_trades": OWNER_BOUND_POLICY,
    "promo.probation.min_days": OWNER_BOUND_POLICY,
    "promo.alloc.live.cap_fraction": OWNER_BOUND_POLICY,
}

# --- the keys each lane kernel consumes, measured from the real modules at call time -----------


def _gate_consumed() -> frozenset[str]:
    return frozenset(promo_gate.POLICY_KEYS)


def _criteria_consumed() -> frozenset[str]:
    return frozenset(key for gate in Gate for key in promo_criteria.required_keys(gate))


def _alloc_consumed() -> frozenset[str]:
    return frozenset(promo_alloc.ALLOC_POLICY_KEYS)


def _pin_consumed() -> frozenset[str]:
    """``counts_toward_persistence`` reads the evaluation interval; ``demotion_pin`` reads the
    cooldown and ``promo.min_dwell_s.<stage entered>`` when the register has that dwell row."""
    dwell = (f"{promo_pin.DWELL_KEY_PREFIX}{stage}" for stage in promo_pin.STAGES)
    return frozenset(
        {
            promo_pin.EVAL_INTERVAL_KEY,
            promo_pin.COOLDOWN_KEY,
            *(key for key in dwell if key in promo_pin.REGISTER),
        }
    )


def _lane_consumed() -> frozenset[str]:
    return _gate_consumed() | _criteria_consumed() | _alloc_consumed() | _pin_consumed()


def _unregistered() -> set[str]:
    """The consumed keys without a register row (LR-T05 wants none)."""
    return set(_lane_consumed() - set(promo_pin.REGISTER))


def _remainder() -> set[str]:
    """The register rows that no lane kernel consumes."""
    return set(promo_pin.REGISTER) - _lane_consumed()


# --- the key table ------------------------------------------------------------------------------


def test_every_key_the_lane_consumes_has_its_register_row() -> None:
    """LR-T05 across the five kernels: the union of the consumed keys lies inside ``REGISTER``,
    and the lane reads at least the gate, criteria, allocation and pin keys. Mutants: a kernel
    reading a key spelt differently from the register (``promo_alloc`` reading
    ``promo.handover.champion_fraction``, shown RED on the real module by
    ``test_the_key_table_controls_go_red_when_a_kernel_misspells_a_key``); a register row dropped
    (``promo.handover.champion_share`` removed from ``_build_register``)."""
    assert _unregistered() == set()
    for consumed in (_gate_consumed(), _criteria_consumed(), _alloc_consumed(), _pin_consumed()):
        assert consumed, consumed
        assert consumed <= set(REGISTER)


def test_the_rows_no_lane_kernel_reads_are_exactly_the_8_5_demotion_and_retirement_keys() -> None:
    """Keep the independent historical 8.5 list plus current owner-bound policy names.
    No member of either explicit list is consumed by these five pure kernels.
    Mutants: ``required_keys`` without the
    cooldown (the remainder gains ``promo.cooldown_s.after_demotion``); a register row nobody
    reads (the remainder gains it); a demotion key read early by a lane kernel (the remainder
    loses it and this table must move with it)."""
    assert _remainder() == set(NOT_CONSUMED_YET) | set(OWNER_BOUND_KEYS)
    assert _lane_consumed().isdisjoint(set(NOT_CONSUMED_YET) | set(OWNER_BOUND_KEYS))
    assert set(NOT_CONSUMED_YET.values()) == {PROMO_DEMOTE, CORE_DESK}
    for key in NOT_CONSUMED_YET:
        assert key.startswith(("promo.demote.", "promo.retire.")), key


def test_the_key_table_controls_go_red_when_a_kernel_misspells_a_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The two controls above on the real modules: unchanged they hold; with ``promo_alloc``'s
    ``ALLOC_POLICY_KEYS`` spelling the champion share ``promo.handover.champion_fraction`` the
    misspelt key has no register row and the register's own key falls into the remainder."""
    expected_remainder = set(NOT_CONSUMED_YET) | set(OWNER_BOUND_KEYS)
    assert (_unregistered(), _remainder()) == (set(), expected_remainder)
    misspelt = "promo.handover.champion_fraction"
    mutant = tuple(
        misspelt if key == CHAMPION_SHARE else key for key in promo_alloc.ALLOC_POLICY_KEYS
    )
    assert mutant != promo_alloc.ALLOC_POLICY_KEYS
    monkeypatch.setattr(promo_alloc, "ALLOC_POLICY_KEYS", mutant)
    assert _unregistered() == {misspelt}
    assert _remainder() - expected_remainder == {CHAMPION_SHARE}


# --- cross-module spellings ---------------------------------------------------------------------


def test_the_challenger_count_the_approval_tap_and_the_level_have_one_spelling() -> None:
    """``promo.max_concurrent_challengers`` in ``promo_gate``, ``promo_pin`` and the allocation
    keys; the approval tap in ``promo_gate`` and ``promo_pin``; ``promo.ci_level`` in
    ``promo_gate`` and ``promo_criteria`` (the e-BH alpha and the PAPER forward alpha are one
    key). Mutants: ``promo_pin.MAX_CHALLENGERS_KEY`` spelt ``promo.max_challengers``;
    ``ALLOC_POLICY_KEYS`` without the count; ``promo_criteria.CI_LEVEL_KEY`` spelt
    ``promo.ci``."""
    assert promo_gate.KEY_MAX_CHALLENGERS == promo_pin.MAX_CHALLENGERS_KEY == CHALLENGERS
    assert CHALLENGERS in promo_gate.POLICY_KEYS
    assert CHALLENGERS in promo_alloc.ALLOC_POLICY_KEYS
    assert promo_gate.KEY_REQUIRE_APPROVAL == promo_pin.APPROVAL_KEY == APPROVAL
    assert APPROVAL in promo_gate.POLICY_KEYS
    assert promo_gate.KEY_CI_LEVEL == promo_criteria.CI_LEVEL_KEY == CI_LEVEL
    assert CI_LEVEL in required_keys(Gate.PAPER_TO_SHADOW)


def test_the_member_value_has_one_spelling_in_the_gate_and_the_pin() -> None:
    """The member value ``REQUIRED`` that ``promo_gate`` demands of each member key is the one
    member of each member row of the register. The margin key, the member names and the member
    keys are held equal by ``test_promo_pin``. Mutants: ``promo_gate.MEMBER_REQUIRED`` spelt
    ``Required`` (the gate would refuse every policy the pin classes as complete);
    ``promo_pin._MEMBER`` ordered over another text."""
    assert promo_gate.MEMBER_REQUIRED == promo_pin.MEMBER_REQUIRED == REQUIRED
    for key in promo_gate.NOWORSE_MEMBER_KEYS:
        assert REGISTER[key].order == (promo_gate.MEMBER_REQUIRED,), key


def test_the_cooldown_dwell_and_waiver_spellings_of_promo_criteria_equal_promo_pin() -> None:
    """``promo_criteria`` against ``promo_pin``: the cooldown key, the dwell prefix, the waiver
    text and the seconds unit; every gate reads the dwell of the stage it starts from exactly when
    the register has that dwell row (the pin's horizon reads the same row); the criteria
    templates write the keys the criteria consume plus the evaluation interval the pin reads.
    Mutants: ``promo_criteria.DWELL_KEY_PREFIX`` spelt ``promo.dwell_s.``; ``_HELD_STAGE`` sending
    ``paper_to_shadow`` to SHADOW (it would read the SHADOW dwell); the template key
    ``promo.eval_interval_s`` spelt ``promo.eval_interval``."""
    assert promo_criteria.COOLDOWN_KEY == promo_pin.COOLDOWN_KEY == COOLDOWN
    assert promo_criteria.DWELL_KEY_PREFIX == promo_pin.DWELL_KEY_PREFIX == DWELL_PREFIX
    assert promo_criteria.NOT_REQUIRED == promo_pin.NOT_REQUIRED == WAIVER
    assert promo_criteria.NS_PER_SECOND == promo_pin.NS_PER_SECOND
    for gate in Gate:
        held = gate.value.split("_to_")[0].upper()
        dwell = f"{promo_pin.DWELL_KEY_PREFIX}{held}"
        read = [key for key in required_keys(gate) if key.startswith(DWELL_PREFIX)]
        assert read == ([dwell] if dwell in REGISTER else []), gate
    assert set(TEMPLATE_LR83) == _criteria_consumed() | {promo_pin.EVAL_INTERVAL_KEY}
    assert set(TEMPLATE_PLAN59) == set(TEMPLATE_LR83)


def test_the_stage_set_the_live_tiers_and_the_rung_actions_have_one_spelling() -> None:
    """``promo_stage`` against ``promo_pin`` and ``promo_alloc``: the same rung tuple, the dwell
    stages among the rungs, the allocation keys built from ``LIVE_TIERS`` equal to the register's
    and to ``promo_alloc``'s, every ``.action`` row ordered over exactly the ``RungAction``
    values, and each gate name joining a rung to a higher one. Mutants: ``promo_pin.STAGES`` with
    ``CONTROLLED`` for ``CONTROLLED_LIVE``; ``promo_alloc.KEY_CAP_FULL_LIVE`` spelt
    ``promo.alloc.FULL.cap_fraction``; ``RungAction.ONE_RUNG`` spelt ``ONE_STEP``; a gate named
    ``paper_to_live``."""
    assert promo_stage.STAGES == promo_pin.STAGES
    assert (
        tuple(stage.value for stage in Stage if stage not in (Stage.RETIRED, Stage.FULL_LIVE))
        == promo_pin.STAGES
    )
    dwell_stages = {
        key.removeprefix(DWELL_PREFIX) for key in REGISTER if key.startswith(DWELL_PREFIX)
    }
    assert dwell_stages
    assert dwell_stages <= set(promo_stage.STAGES)
    allocation = {key for key in REGISTER if key.startswith("promo.alloc.")}
    from_tiers = {f"promo.alloc.{tier.value}.cap_fraction" for tier in LIVE_TIERS}
    expected_caps = {
        "promo.alloc.live.cap_fraction",
        "promo.alloc.CONTROLLED_LIVE.cap_fraction",
        "promo.alloc.FULL_LIVE.cap_fraction",
    }
    # The Settings cap and two historical codec aliases coexist. Accepted legacy
    # LIVE labels do not create two strategy probation rungs.
    assert allocation == expected_caps == {CAP_LIVE, CAP_CONTROLLED_LIVE, CAP_FULL_LIVE}
    assert from_tiers == {CAP_CONTROLLED_LIVE, CAP_FULL_LIVE}
    actions = {action.value for action in RungAction}
    action_rows = [key for key in REGISTER if key.endswith(".action")]
    assert action_rows
    for key in action_rows:
        assert set(REGISTER[key].order) == actions, key
    for gate in Gate:
        held, entered = gate.value.upper().split("_TO_")
        held_stage = promo_stage.canonical_stage(held)
        entered_stage = promo_stage.canonical_stage(entered)
        if gate is Gate.CONTROLLED_LIVE_TO_FULL_LIVE:
            # The historical criteria reader still consumes these keys; it cannot create a
            # second strategy LIVE move or probation through the canonical stage authority.
            move = promo_stage.upward_move(
                held_stage,
                entered_stage,
                promo_stage.MoveFacts(live_authorized=True, go_live_approved=True),
            )
            assert move.refusals == (promo_stage.MoveRefusal.NOT_UPWARD,)
            assert move.sub_state is None
        else:
            assert promo_stage.rung_index(held_stage) < promo_stage.rung_index(entered_stage), gate


def test_the_gate_names_inside_the_register_keys_are_the_gate_values() -> None:
    """The third segment of every ``promo.gate.*`` register key is a ``Gate`` value or
    ``vs_champion``, and the gate names appear in the order of ``Gate`` (rung order). Mutants: a
    gate renamed in ``promo_pin._GATES`` only (``controlled_to_full_live``); ``Gate`` reordered."""
    segments = list(
        dict.fromkeys(
            parts[2]
            for parts in (key.split(".") for key in REGISTER)
            if parts[:2] == ["promo", "gate"]
        )
    )
    assert [name for name in segments if name != "vs_champion"] == [gate.value for gate in Gate]
    assert [gate.value for gate in Gate] == list(GATES)
    assert set(segments) == {*GATES, "vs_champion"}


# --- the value domain: every reader's boundaries against the register's types ------------------

ZERO: Final = Decimal(0)
ONE: Final = Decimal(1)
HALF: Final = Decimal("0.5")
MINUS_ONE: Final = Decimal(-1)
JUST_ABOVE_ZERO: Final = Decimal("1E-20")
JUST_BELOW_ZERO: Final = Decimal("-1E-20")
JUST_BELOW_ONE: Final = Decimal("0.99999999999999999999")
JUST_ABOVE_ONE: Final = Decimal("1.00000000000000000001")
FAR_NEGATIVE: Final = Decimal(-1_000_000)
FAR_POSITIVE: Final = Decimal(1_000_000)
INT64_MAX: Final = 9_223_372_036_854_775_807
"""``2**63 - 1``, the int64 time domain of ``promo_criteria._int64``."""
MAX_DWELL_S: Final = 9_223_372_036
"""``(2**63 - 1) // NS_PER_SECOND``: the largest dwell or cooldown ``promo_criteria`` reads."""
NS: Final = 1_000_000_000


class Domain(StrEnum):
    """A reader's accepted range for one key, read from that reader's code."""

    COUNT = "COUNT"  # promo_criteria COUNT: integral, at least 0
    NONNEGATIVE = "NONNEGATIVE"  # at least 0
    FRACTION = "FRACTION"  # promo_criteria FRACTION: [0, 1]
    ANY = "ANY"  # any finite Decimal
    OPEN_UNIT = "OPEN_UNIT"  # (0, 1): promo.ci_level, promo.tail_q
    WINDOWS = "WINDOWS"  # promo.persistence_windows: integral, 1 to 2**63 - 1
    SECONDS_INT64 = "SECONDS_INT64"  # dwell and cooldown of promo_criteria: 0 to MAX_DWELL_S
    WHOLE_SECONDS = "WHOLE_SECONDS"  # promo_pin._seconds_ns: integral, at least 0, no upper bound
    SHARE = "SHARE"  # promo_alloc: (0, 1]
    INT_FROM_ONE = "INT_FROM_ONE"  # exactly int, at least 1
    SWITCH = "SWITCH"  # exactly bool
    MEMBER = "MEMBER"  # exactly the text REQUIRED


DOMAINS: Final[Mapping[Domain, tuple[tuple[PolicyValue, ...], tuple[PolicyValue, ...]]]] = {
    # domain: (boundary values the reader accepts, values just outside that it refuses)
    Domain.COUNT: ((ZERO,), (MINUS_ONE, HALF)),
    Domain.NONNEGATIVE: ((ZERO,), (JUST_BELOW_ZERO,)),
    Domain.FRACTION: ((ZERO, ONE), (JUST_BELOW_ZERO, JUST_ABOVE_ONE)),
    Domain.ANY: ((FAR_NEGATIVE, ZERO, FAR_POSITIVE), ()),
    Domain.OPEN_UNIT: ((JUST_ABOVE_ZERO, JUST_BELOW_ONE), (ZERO, ONE)),
    Domain.WINDOWS: ((ONE, Decimal(INT64_MAX)), (ZERO, Decimal(INT64_MAX + 1))),
    Domain.SECONDS_INT64: ((ZERO, Decimal(MAX_DWELL_S)), (MINUS_ONE, Decimal(MAX_DWELL_S + 1))),
    Domain.WHOLE_SECONDS: ((ZERO,), (MINUS_ONE, HALF)),
    Domain.SHARE: ((JUST_ABOVE_ZERO, ONE), (ZERO, JUST_ABOVE_ONE)),
    Domain.INT_FROM_ONE: ((1,), (0,)),
    Domain.SWITCH: ((True, False), ()),
    Domain.MEMBER: ((REQUIRED,), ()),
}

GATE_DOMAINS: Final[Mapping[str, Domain]] = {
    # promo_gate.PromoPolicy.__post_init__ and the typed readers of policy_from_values
    MARGIN: Domain.NONNEGATIVE,
    **dict.fromkeys(MEMBER_KEYS, Domain.MEMBER),
    IMPROVEMENT: Domain.ANY,
    TAIL_Q: Domain.OPEN_UNIT,
    CHALLENGERS: Domain.INT_FROM_ONE,
    CI_LEVEL: Domain.OPEN_UNIT,
    APPROVAL: Domain.SWITCH,
}
GATE_ITEMS: Final[Mapping[str, Domain]] = {
    # promo_criteria._GATE_SPECS
    "min_trades": Domain.COUNT,
    "min_days": Domain.COUNT,
    "min_distinct_regimes": Domain.COUNT,
    "min_expectancy_lcb_R": Domain.ANY,
    "max_drawdown_fraction": Domain.FRACTION,
    "max_slippage_model_error": Domain.NONNEGATIVE,
    "max_unresolved_incidents": Domain.COUNT,
}
REQUIRE_ITEMS: Final[Mapping[str, Domain]] = {
    # promo_criteria._REQUIRE_SPECS
    "oos_expectancy_lcb_R": Domain.ANY,
    "wf_positive_window_fraction": Domain.FRACTION,
    "wf_degradation_ratio": Domain.ANY,
    "param_stability_ratio": Domain.ANY,
    "stress_expectancy_lcb_R": Domain.ANY,
    "mc_drawdown_pctl_fraction": Domain.FRACTION,
    "baseline_p": Domain.FRACTION,
    "dsr_min": Domain.FRACTION,
    "pbo_max": Domain.FRACTION,
    "leakage_flags": Domain.COUNT,
}
CRITERIA_DOMAINS: Final[Mapping[str, Domain]] = {
    **{f"promo.gate.{gate}.{item}": kind for gate in GATES for item, kind in GATE_ITEMS.items()},
    **{f"promo.gate.lab_to_paper.require.{item}": kind for item, kind in REQUIRE_ITEMS.items()},
    CI_LEVEL: Domain.OPEN_UNIT,
    PERSISTENCE: Domain.WINDOWS,
    **dict.fromkeys(DWELL_KEYS, Domain.SECONDS_INT64),
    COOLDOWN: Domain.SECONDS_INT64,
}
ALLOC_DOMAINS: Final[Mapping[str, Domain]] = {
    # promo_alloc.AllocPolicy.__post_init__
    CAP_CONTROLLED_LIVE: Domain.SHARE,
    CAP_FULL_LIVE: Domain.SHARE,
    CHAMPION_SHARE: Domain.SHARE,
    CHALLENGERS: Domain.INT_FROM_ONE,
}
PIN_DOMAINS: Final[Mapping[str, Domain]] = {
    # promo_pin._seconds_ns, read by counts_toward_persistence and by demotion_pin
    EVAL_INTERVAL: Domain.WHOLE_SECONDS,
    COOLDOWN: Domain.WHOLE_SECONDS,
    **dict.fromkeys(DWELL_KEYS, Domain.WHOLE_SECONDS),
}

GATE_BASE: Final[Mapping[str, PolicyValue]] = {
    MARGIN: Decimal("0.10"),
    **dict.fromkeys(MEMBER_KEYS, REQUIRED),
    IMPROVEMENT: ZERO,
    TAIL_Q: Decimal("0.05"),
    CHALLENGERS: 3,
    CI_LEVEL: Decimal("0.95"),
    APPROVAL: False,
}
"""A complete ``promo_gate`` policy (LR 8.3 as amended by plan 5.9), each value its exact type."""
ALLOC_BASE: Final[Mapping[str, PolicyValue]] = {
    CAP_CONTROLLED_LIVE: ONE,
    CAP_FULL_LIVE: ONE,
    CHAMPION_SHARE: HALF,
    CHALLENGERS: 3,
}
"""A complete ``promo_alloc`` policy (the 8.3 template 1.00, 1.00, 0.5)."""
EMPTY_EVIDENCE: Final = GateEvidence(
    trades=0, span_ns=0, distinct_regimes=0, unresolved_incidents=0
)
LATE_TIMING: Final = GateTiming(now_ns=10_000_000 * NS, stage_entered_ns=0)
PIN_KEY: Final = re.compile(r"(promo\.[\w.]+)")
"""The key at the head of a ``promo_pin`` refusal message (``<key>: ...`` or ``<key> is ...``)."""


def _named(error: PromoGateError) -> str:
    """The key a ``SYS.POLICY_INCOMPLETE`` refusal names. Any other refusal (another code, or no
    key) is spelt with its code, so it never equals a probed key."""
    if error.code is GateRefusal.POLICY_INCOMPLETE and error.key is not None:
        return error.key
    return f"{error.code.value} at {error.key}"


def _gate_reading(key: str, value: PolicyValue) -> tuple[str | None, ...]:
    """``policy_from_values`` on ``GATE_BASE`` with ``value`` at ``key``: None when it reads the
    value, else the key its ``SYS.POLICY_INCOMPLETE`` names."""
    try:
        policy_from_values({**GATE_BASE, key: value})
    except PromoGateError as error:
        return (_named(error),)
    return (None,)


def _criteria_reading(key: str, value: PolicyValue) -> tuple[str | None, ...]:
    """``evaluate_gate`` on ``TEMPLATE_LR83`` with ``value`` at ``key``, for every gate that
    consumes ``key`` (empty evidence, long after the stage was entered): None per gate whose
    reading accepts it, else the key its refusal names. Any status is a reading."""
    readings: list[str | None] = []
    for gate in Gate:
        if key not in required_keys(gate):
            continue
        try:
            evaluate_gate(
                gate,
                {**TEMPLATE_LR83, key: value},
                EMPTY_EVIDENCE,
                LATE_TIMING,
                min_n_floor=1,
                persistence_count=0,
                counted=True,
            )
        except PromoGateError as error:
            readings.append(_named(error))
        else:
            readings.append(None)
    return tuple(readings)


def _alloc_reading(key: str, value: PolicyValue) -> tuple[str | None, ...]:
    """``alloc_policy_from_values`` on ``ALLOC_BASE`` with ``value`` at ``key``."""
    try:
        alloc_policy_from_values({**ALLOC_BASE, key: value})
    except PromoGateError as error:
        return (_named(error),)
    return (None,)


def _pin_reading(key: str, value: PolicyValue) -> tuple[str | None, ...]:
    """The pin's own readers: ``counts_toward_persistence`` for the evaluation interval, else
    ``demotion_pin`` into the dwell's stage (PAPER for the cooldown) on ``TEMPLATE_LR83`` with
    ``value`` at ``key``. A refusal is a ``TypeError`` or ``ValueError`` led by its key."""
    try:
        if key == EVAL_INTERVAL:
            counts_toward_persistence(None, 0, cast("Decimal", value))
        else:
            stage = key.removeprefix(DWELL_PREFIX) if key.startswith(DWELL_PREFIX) else "PAPER"
            demotion_pin("P1", {**TEMPLATE_LR83, key: value}, 0, stage)
    except (TypeError, ValueError) as error:
        found = PIN_KEY.match(str(error))
        return (found.group(1) if found else str(error),)
    return (None,)


@dataclass(frozen=True)
class Reader:
    """One lane kernel's policy reader: the keys it consumes with their domains, and the reading."""

    name: str
    domains: Mapping[str, Domain]
    read: Callable[[str, PolicyValue], tuple[str | None, ...]]
    consumed: Callable[[], frozenset[str]]


READERS: Final = (
    Reader("promo_gate", GATE_DOMAINS, _gate_reading, _gate_consumed),
    Reader("promo_criteria", CRITERIA_DOMAINS, _criteria_reading, _criteria_consumed),
    Reader("promo_alloc", ALLOC_DOMAINS, _alloc_reading, _alloc_consumed),
    Reader("promo_pin", PIN_DOMAINS, _pin_reading, _pin_consumed),
)
READER_BY_NAME: Final = {reader.name: reader for reader in READERS}
KIND_TYPES: Final[Mapping[ValueKind, type[object]]] = {
    ValueKind.DECIMAL: Decimal,
    ValueKind.WHOLE: Decimal,
    ValueKind.INT: int,
    ValueKind.BOOL: bool,
    ValueKind.CHOICE: str,
}
"""The exact Python type of each ``ValueKind`` (``promo_pin._typed``)."""


def _boundary_disagreements(reader: Reader) -> list[str]:
    """Each boundary row of ``reader`` where the real reader disagrees: an accepted value it
    refuses (or a key no reading reaches), or an outside value it accepts or refuses naming
    another key."""
    found: list[str] = []
    for key, domain in reader.domains.items():
        accepted, refused = DOMAINS[domain]
        for value in accepted:
            readings = reader.read(key, value)
            if not readings or any(reading is not None for reading in readings):
                found.append(f"{reader.name} {key} accepts {value!r}? {readings}")
        for value in refused:
            readings = reader.read(key, value)
            if not readings or any(reading != key for reading in readings):
                found.append(f"{reader.name} {key} refuses {value!r}? {readings}")
    return found


def _accepted_pairs() -> list[tuple[str, PolicyValue]]:
    """Every (key, value) a lane reader accepts at a boundary of its domain."""
    pairs: list[tuple[str, PolicyValue]] = []
    for reader in READERS:
        for key, domain in reader.domains.items():
            pairs.extend((key, value) for value in DOMAINS[domain][0])
    return pairs


def _superset_violations() -> set[tuple[str, str]]:
    """The accepted boundary values the pin refuses, classes other than NEUTRAL against
    themselves, or holds as another exact type than its kind. ``VALUE_KINDS`` is read from the
    module at call time, as ``promo_pin._checked`` reads it (``kind = VALUE_KINDS.get(key)``)."""
    found: set[tuple[str, str]] = set()
    kinds = promo_pin.VALUE_KINDS
    for key, value in _accepted_pairs():
        try:
            verdict = direction(key, value, value)
        except (TypeError, ValueError):
            found.add((key, repr(value)))
            continue
        kind = kinds.get(key)
        if verdict is not Direction.NEUTRAL or kind is None or type(value) is not KIND_TYPES[kind]:
            found.add((key, repr(value)))
    return found


def test_each_reader_table_covers_exactly_the_keys_its_kernel_consumes() -> None:
    """The domain tables, transcribed from the readers' code, name exactly the keys each kernel
    consumes, and together the whole consumed union. Mutants: a gate item added to
    ``promo_criteria._GATE_SPECS`` (its keys are missing here); ``promo_alloc`` reading a third
    cap; ``demotion_pin`` reading the dwell of OBSERVE."""
    for reader in READERS:
        assert set(reader.domains) == reader.consumed(), reader.name
    assert {key for key, _ in _accepted_pairs()} == _lane_consumed()


@pytest.mark.parametrize("reader", READERS, ids=[reader.name for reader in READERS])
def test_each_reader_accepts_its_boundary_values_and_refuses_just_outside(reader: Reader) -> None:
    """Every boundary row runs the real reader: the accepted values are read, each value just
    outside a bound is refused with the probed key named, by every gate that reads the key. This
    measures the edges the superset control below relies on. Mutants: ``promo_criteria._int64``
    with ``>=`` for ``>`` (persistence ``2**63 - 1`` and the dwell ``9223372036`` refused);
    ``promo_alloc._is_share`` with ``<`` for ``<=`` (cap 1 refused); ``promo_gate._is_open_unit``
    with ``<=`` (``promo.tail_q`` 0 accepted); FRACTION read as ANY (``dsr_min`` 1.00...01
    accepted)."""
    assert ONE - JUST_BELOW_ONE == JUST_ABOVE_ZERO
    assert JUST_ABOVE_ONE - ONE == JUST_ABOVE_ZERO
    assert -JUST_ABOVE_ZERO == JUST_BELOW_ZERO
    assert INT64_MAX == 2**63 - 1
    assert MAX_DWELL_S == INT64_MAX // NS
    assert NS == promo_criteria.NS_PER_SECOND
    assert _boundary_disagreements(reader) == []


def test_the_pin_accepts_every_boundary_value_a_lane_reader_accepts_with_its_exact_type() -> None:
    """r4c MINOR 2: the register's value domain is a superset of every lane reader. Each boundary
    value a reader accepts (``promo.ci_level`` and ``promo.tail_q`` just inside (0, 1), FRACTION 0
    and 1, a count 0, persistence ``2**63 - 1``, the dwell cap ``9223372036`` s, cap fraction 1,
    the challenger count ``int`` 1, the approval tap ``True`` and ``False``, the member text) is
    NEUTRAL against itself in ``direction`` without a refusal, and its exact type is the type of
    its ``VALUE_KINDS`` kind. Mutant: one ``VALUE_KINDS`` entry narrowed, shown RED on the real
    module by the next test."""
    assert _superset_violations() == set()


@pytest.mark.parametrize(
    ("key", "narrowed", "probe", "expected"),
    [
        (CHALLENGERS, ValueKind.WHOLE, 1, {(CHALLENGERS, "1")}),
        (
            CI_LEVEL,
            ValueKind.WHOLE,
            JUST_ABOVE_ZERO,
            {(CI_LEVEL, repr(JUST_ABOVE_ZERO)), (CI_LEVEL, repr(JUST_BELOW_ONE))},
        ),
        (APPROVAL, ValueKind.CHOICE, True, {(APPROVAL, "True"), (APPROVAL, "False")}),
        (CAP_FULL_LIVE, ValueKind.WHOLE, JUST_ABOVE_ZERO, {(CAP_FULL_LIVE, repr(JUST_ABOVE_ZERO))}),
    ],
)
def test_the_superset_control_goes_red_when_one_value_kind_is_narrowed(
    key: str,
    narrowed: ValueKind,
    probe: PolicyValue,
    expected: set[tuple[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The control above on the real module with one ``VALUE_KINDS`` entry narrowed through
    ``monkeypatch``: the challenger count typed WHOLE (the ``int`` 1 the gate and the allocation
    read is refused), ``promo.ci_level`` typed WHOLE (both values just inside (0, 1) refused), the
    approval tap typed CHOICE (both ``bool`` values refused) and the FULL_LIVE cap typed WHOLE
    (only its lower edge refused; cap 1 is whole). The probe shows that the narrowed table reaches
    ``promo_pin._checked``, which reads ``VALUE_KINDS`` from its module at call time: accepted
    before the patch, refused naming the key after it. Exactly the boundary values the narrowed
    kind refuses turn up."""
    assert _superset_violations() == set()
    assert direction(key, probe, probe) is Direction.NEUTRAL
    assert VALUE_KINDS[key] is not narrowed
    monkeypatch.setattr(
        promo_pin, "VALUE_KINDS", MappingProxyType({**promo_pin.VALUE_KINDS, key: narrowed})
    )
    with pytest.raises((TypeError, ValueError), match=re.escape(key)):
        direction(key, probe, probe)
    assert _superset_violations() == expected


KNOWN_FAIL_CLOSED_SUPERSET: Final = (
    ("promo_gate", TAIL_Q, ONE),
    ("promo_criteria", "promo.gate.lab_to_paper.require.dsr_min", Decimal("1.5")),
    ("promo_criteria", f"{DWELL_PREFIX}PAPER", Decimal(MAX_DWELL_S + 1)),
    ("promo_alloc", CHAMPION_SHARE, Decimal("1.5")),
)
"""Values the pin accepts and a kernel refuses (module docstring): ranges stay with the readers."""


def test_the_pin_is_a_known_fail_closed_superset_with_one_row_per_reading_kernel() -> None:
    """The reverse direction, pinned: each value is NEUTRAL against itself in the pin, of its
    kind's exact type, and refused by the named kernel with ``SYS.POLICY_INCOMPLETE`` naming the
    key (nothing promoted). Every kernel that reads a policy mapping has a row. Mutants: the
    criteria FRACTION widened to ANY (``dsr_min`` 1.5 read); ``promo_criteria._int64`` without
    its bound (the dwell ``9223372037`` s read); ``promo_pin`` gaining a range check for one of
    these keys (then the pin refuses, and this table and the module docstring change with it)."""
    assert {name for name, _, _ in KNOWN_FAIL_CLOSED_SUPERSET} == {
        "promo_gate",
        "promo_criteria",
        "promo_alloc",
    }
    for name, key, value in KNOWN_FAIL_CLOSED_SUPERSET:
        assert direction(key, value, value) is Direction.NEUTRAL, key
        assert type(value) is KIND_TYPES[VALUE_KINDS[key]], key
        readings = READER_BY_NAME[name].read(key, value)
        assert readings, key
        assert all(reading == key for reading in readings), (name, key, readings)
