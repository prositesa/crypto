"""The LR-32 direction register and the LR-44 demotion pin of the promotion policy (L0).

"Is this change of a ``promo.*`` value a loosening, and which value governs a demoted version?"
Pure functions over exact values and integer nanosecond times: no clock, no float and no I/O.
The stage authority supplies canonical rungs and legacy label decoding. The key tables below
remain this module's own (it imports neither gate kernel); they
are read row by row from ``docs/LEARNING_RESEARCH.md`` 8.3, 8.5 and the LR-32 register, and the
tests hold them equal to what ``promo_gate`` and ``promo_criteria`` read.

* A policy is a flat mapping ``key -> value``. Set-valued keys of the document are written as one
  key per member: ``promo.gate.lab_to_paper.require.<item>`` holds the item's bound. The no-worse
  veto has ONE margin, ``promo.gate.vs_champion.noworse_metrics`` (8.3: "at margin 0.10
  relative"; register row 2: "the margin of ... noworse_metrics"), and its membership is one key
  per metric, ``promo.gate.vs_champion.noworse_metrics.<metric>`` for ``NOWORSE_MEMBERS``
  (``drawdown``, ``tail_cvar``, ``fee_slippage_drag``, ``stability``, ``regime_robustness``, in
  LR 8.3 order), whose value is exactly ``REQUIRED``. The members cannot be waived: M§37 judges a
  challenger on maximum drawdown, tail risk, stability, slippage, fees and regime robustness, not
  on profit only ("Sharpe up, return up, drawdown way up -> DO NOT PROMOTE"; master prompt), and
  ``docs/spec/RULES-PRECEDENCE.md`` makes a ``docs/*.md`` passage that conflicts with the master
  prompt void. So ``NOT_REQUIRED`` on a member raises ``WaiverNotPermittedError``, as
  ``promo_gate`` refuses it with ``SYS.POLICY_INCOMPLETE``; removing a member key stays an
  ordinary LOOSEN (register row 9, "or is removed"; the gate then refuses the missing key). The
  member waiver of LR-25 and LR-32 row 9 ("it becomes NOT_REQUIRED") is not applied until an
  owner decision is recorded in ``docs/spec/readme-answers.md``. ``promo_gate`` reads the same
  seven ``promo.gate.vs_champion.*`` keys (the margin, the five members and ``min_improvement``)
  with the same spelling.
* Value domain. ``VALUE_KINDS`` is the closed per-key type table, the domain of the typed
  readers: the challenger, native probation and PAPER counts are exactly ``int`` (a ``bool``
  is refused); the approval and PAPER e-LOND switches are exactly ``bool``. Historical gate
  counts, seconds, hours and days remain whole non-negative ``Decimal`` values
  (``WHOLE``), as ``promo_criteria`` reads its counts, seconds and days; every other number is a
  finite ``Decimal``; an ordered choice and ``REQUIRED`` are ``str``. A float, a NaN or an
  infinity, or a value of another exact type is refused (``TypeError`` for the type,
  ``ValueError`` for the value). Ranges inside a type (the open unit interval of
  ``promo.ci_level``, a margin of at least 0, at least one challenger) stay with the readers,
  which refuse them with ``SYS.POLICY_INCOMPLETE``. A key in neither table is an unknown key: a
  finite ``Decimal`` or a non-empty ``str``.
* The LE13d demotion kernel (``promo_demote``) reads its 8.5 counts, hours and days
  (``promo.demote.exec_incidents.max`` and ``.window_days``, ``.protection_failures.max``,
  ``.aal.max_hours``, ``.dq.max_hours``, ``promo.retire.max_demotions`` and ``.window_days``) and
  ``promo.cooldown_s.after_demotion`` as exact ``int``, while the policy mapping holds them as
  WHOLE ``Decimal`` (as ``promo_criteria`` reads the cooldown). The LE13d mapping reader (slice
  r4b) converts an integral ``Decimal`` to ``int``; the cross-module equality control for those
  keys comes in the key-table slice once r4a and r4b are on the lane. This module does not
  import ``promo_demote``.
* ``REGISTER`` gives every registered key its ``loosen_direction``: RISES (LOOSEN when the value
  rises), FALLS (LOOSEN when it falls; for ``min_expectancy_lcb_R`` and ``min_improvement``
  falling includes becoming more negative, which is the ordinary order of ``Decimal``) or ORDERED
  (a choice listed from the tightest to the loosest member).
* Readings (LR-A9 style; if the Phase 16 design reads one the other way, its row changes with it
  and LR-T05 is re-run):

  - ``wf_degradation_ratio`` is the minimum retained out-of-sample fraction (FALLS);
  - ``promo.tail_q`` LOOSENs when it rises (a larger quantile sees less of the tail);
  - ``promo.require_user_approval`` is the LE13 promotion tap (learning plan LE13: "When
    promo.require_user_approval is true, each promotion waits for his tap"). UD-17's "no human
    approval step" concerns approving a policy VERSION, not this tap. The LR-32 register table
    has no row for the key; this module gives it an ORDERED row with ``True`` (the tap ON) as
    the tightest member: OFF to ON is a TIGHTEN, ON to OFF a LOOSEN, and under a demotion pin
    the tighter-of rule keeps ON, so a pinned OFF never overrides a tap the user switched on,
    at the inclusive horizon (``now_ns == horizon``) included. Unregistered, the key would be
    LOOSEN on any change and a pinned OFF would govern until the horizon. This is a fail-safe
    reading that is NOT in the LR-32 table and needs the owner's confirmation. Its type is
    exactly ``bool``;
  - the margin of ``noworse_metrics`` is a number, not a criterion: it cannot be waived (row 2
    orders it by its value); its members cannot be waived either (M§37, above);
  - ``promo.gate.vs_champion.min_improvement`` is the paired primary, the M§37 superiority proof
    ("the Challenger must prove superiority before replacing the Champion"; LR-24: "PROMOTE only
    if ... (b)"). It cannot be waived: its row is a plain FALLS row, not waivable, so
    ``NOT_REQUIRED`` on it is refused with ``WaiverNotPermittedError``, exactly as ``promo_gate``
    reads it (a finite ``Decimal`` only). A waived paired primary would let a challenger that is
    only no worse than the champion replace it. A waivable reading needs an owner decision
    recorded in ``docs/spec/readme-answers.md`` first;
  - ``promo.demote.drawdown.action`` is ONE key for a trigger with two thresholds (8.5:
    ``drawdown.soft_fraction`` 0.08 and ``.hard_fraction`` 0.15, action "one rung; PAPER"). The
    key is the action at the soft threshold (template ONE_RUNG). A breach of the hard threshold
    always moves to PAPER, the tightest member of the ordered row, and has no key of its own, so
    no value of this key makes a hard breach milder than PAPER.
* ``direction(key, a, b)``: equal values are NEUTRAL; a key absent from the register is LOOSEN on
  any change (fail-safe, LR-32); a criterion that becomes ``NOT_REQUIRED`` or is removed (``None``)
  is LOOSEN and the reverse is TIGHTEN (waived and removed are equally loose). Only the
  absolute gate criteria of LR-25 may carry the waiver: the sample-size items (``min_trades``,
  ``min_days``, ``min_distinct_regimes``), the no-worse margin and its five members and the
  paired primary's ``min_improvement`` (M§37, above), and every key that is not a gate criterion
  (``promo.ci_level``, the approval tap, the evaluation interval, dwell, cooldown, demotion and
  allocation keys) refuse it with ``WaiverNotPermittedError`` (floor-protected items cannot be
  waived). Removing any registered key (``None``) is a LOOSEN.
* ``classify_policy_change(old, new)``: BOOTSTRAP when there is no old policy, else NEUTRAL,
  TIGHTEN, LOOSEN or MIXED from the per-key directions.
* ``demotion_pin`` stores the policy values in force at a DEMOTE verdict with the horizon
  ``t_demote + max(C, D)``: C is ``promo.cooldown_s.after_demotion`` and D is
  ``promo.min_dwell_s.<stage entered>`` (0 for a known stage without a dwell key), both read from
  the PINNED policy. The stage entered is one of the closed set ``STAGES``; any other name (a
  wrong case such as ``Paper`` included) is refused, so a misspelt stage can never shorten the
  horizon. Every pinned value is validated at construction with ``direction(key, v, v)``: a value
  of the wrong type, an ordered choice outside its order or a waiver on a key that cannot carry
  it is refused at DEMOTE, never stored to fail at a later evaluation.
* ``effective_values`` returns, per key, the tighter of the current value and the pinned ones
  while ``now_ns <= horizon``, with the sorted keys a pin overrode; a key absent from a pinned
  policy keeps the current value and an unregistered key keeps its pinned value. A second
  demotion inside the horizon joins the first pin: both apply until the latest of their horizons.
  An unregistered key held by several binding pins takes the value of the EARLIEST of them in
  demotion order (``demoted_at_ns``, then ``horizon_ns``, then ``policy_ref``); a later pin never
  replaces it, and the value can be looser than the current one (no registered key, the
  approval tap included, resolves that way). Reason: a key without a row has no "tighter"; a
  refusal would stop every evaluation of the version until the horizon, demotion triggers
  included, while a demotion never waits (LR-27, LR-47); and the earliest pin is the policy in
  force at the incident that opened the group. After the horizon the current values are
  returned unchanged.
* ``counts_toward_persistence``: an evaluation adds a persistence count only when at least
  ``promo.eval_interval_s`` separates it from the previous counted one.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.promo_stage import STAGES, StageError, canonical_stage

__all__ = [
    "APPROVAL_KEY",
    "COOLDOWN_KEY",
    "DWELL_KEY_PREFIX",
    "EVAL_INTERVAL_KEY",
    "MAX_CHALLENGERS_KEY",
    "MEMBER_REQUIRED",
    "NOT_REQUIRED",
    "NOWORSE_MARGIN_KEY",
    "NOWORSE_MEMBERS",
    "NS_PER_SECOND",
    "REGISTER",
    "STAGES",
    "VALUE_KINDS",
    "DemotionPin",
    "Direction",
    "EffectiveValues",
    "LoosenWhen",
    "PolicyChange",
    "PolicyValue",
    "RegisterRow",
    "ValueKind",
    "WaiverNotPermittedError",
    "classify_policy_change",
    "counted_evaluations",
    "counts_toward_persistence",
    "demotion_pin",
    "direction",
    "effective_values",
    "policy_directions",
]

PolicyValue = Decimal | str | bool | int
"""An exact Decimal/int, a bool switch, ``NOT_REQUIRED``, ``REQUIRED`` or an ordered choice;
``VALUE_KINDS`` fixes each key's domain."""

NOT_REQUIRED: Final = "NOT_REQUIRED"
NS_PER_SECOND: Final = 1_000_000_000
COOLDOWN_KEY: Final = "promo.cooldown_s.after_demotion"
DWELL_KEY_PREFIX: Final = "promo.min_dwell_s."
EVAL_INTERVAL_KEY: Final = "promo.eval_interval_s"
NOWORSE_MARGIN_KEY: Final = "promo.gate.vs_champion.noworse_metrics"
MAX_CHALLENGERS_KEY: Final = "promo.max_concurrent_challengers"
APPROVAL_KEY: Final = "promo.require_user_approval"
MEMBER_REQUIRED: Final = "REQUIRED"
NOWORSE_MEMBERS: Final = (
    "drawdown",
    "tail_cvar",
    "fee_slippage_drag",
    "stability",
    "regime_robustness",
)
"""The members of ``noworse_metrics`` in LR 8.3 order (drawdown, tail CVaR, fee/slippage drag,
stability, regime robustness), spelt as ``promo_gate`` spells them."""


class Direction(StrEnum):
    """The class of one key's change (LR-32)."""

    TIGHTEN = "TIGHTEN"
    NEUTRAL = "NEUTRAL"
    LOOSEN = "LOOSEN"


class PolicyChange(StrEnum):
    """The class of a whole policy version against the one before it (section 9)."""

    BOOTSTRAP = "BOOTSTRAP"
    NEUTRAL = "NEUTRAL"
    TIGHTEN = "TIGHTEN"
    LOOSEN = "LOOSEN"
    MIXED = "MIXED"


class LoosenWhen(StrEnum):
    """The ``loosen_direction`` of a register row."""

    RISES = "RISES"
    FALLS = "FALLS"
    ORDERED = "ORDERED"


class ValueKind(StrEnum):
    """The exact type of one key's value (``VALUE_KINDS``)."""

    DECIMAL = "DECIMAL"  # a finite Decimal
    WHOLE = "WHOLE"  # a finite, whole, non-negative Decimal: a count, seconds, hours or days
    INT = "INT"  # exactly int, never bool (native challenger/probation/PAPER counts)
    BOOL = "BOOL"  # exactly bool (approval and PAPER e-LOND)
    CHOICE = "CHOICE"  # a str: an ordered choice or a member's REQUIRED


class WaiverNotPermittedError(ValueError):
    """``NOT_REQUIRED`` on a key that LR-25 does not let a policy waive."""


@dataclass(frozen=True, slots=True)
class RegisterRow:
    """One key of the LR-32 register.

    ``order`` is used by ORDERED rows only: the choices from the tightest to the loosest (texts,
    or the two ``bool`` values of the approval tap). ``waivable`` marks a gate criterion that may
    carry ``NOT_REQUIRED`` (LR-25).
    """

    loosen_when: LoosenWhen
    waivable: bool = False
    order: tuple[str | bool, ...] = ()


_GATES: Final = (
    "lab_to_paper",
    "observe_to_paper",
    "paper_to_shadow",
    "shadow_to_controlled_live",
    "controlled_live_to_full_live",
)
_DWELL_STAGES: Final = ("PAPER", "SHADOW", "CONTROLLED_LIVE")
_LIVE_TIERS: Final = ("CONTROLLED_LIVE", "FULL_LIVE")
_DEMOTE_TRIGGERS: Final = (
    "drawdown",
    "expectancy",
    "exec_incidents",
    "protection_failures",
    "aal",
    "dq",
    "slip_error",
)
_REQUIRE_LOWER: Final = (
    "oos_expectancy_lcb_R",
    "wf_positive_window_fraction",
    "wf_degradation_ratio",  # LR-A9: the minimum retained out-of-sample fraction
    "param_stability_ratio",
    "stress_expectancy_lcb_R",
    "dsr_min",
)
_REQUIRE_UPPER: Final = ("mc_drawdown_pctl_fraction", "baseline_p", "pbo_max", "leakage_flags")
_WHOLE_KEYS: Final = (
    "promo.persistence_windows",
    EVAL_INTERVAL_KEY,
    *(f"{DWELL_KEY_PREFIX}{stage}" for stage in _DWELL_STAGES),
    COOLDOWN_KEY,
    *(
        f"promo.gate.{gate}.{item}"
        for gate in _GATES
        for item in ("min_trades", "min_days", "min_distinct_regimes", "max_unresolved_incidents")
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
"""The registered keys whose value is a count, seconds, hours or days (``ValueKind.WHOLE``)."""

_FALLS: Final = RegisterRow(LoosenWhen.FALLS)
_RISES: Final = RegisterRow(LoosenWhen.RISES)
_FALLS_CRITERION: Final = RegisterRow(LoosenWhen.FALLS, waivable=True)
_RISES_CRITERION: Final = RegisterRow(LoosenWhen.RISES, waivable=True)
_ACTION: Final = RegisterRow(LoosenWhen.ORDERED, order=("PAPER", "ONE_RUNG"))
_OPEN_POSITIONS: Final = RegisterRow(LoosenWhen.ORDERED, order=("FLATTEN_AFTER", "MANAGE_ONLY"))
_MEMBER: Final = RegisterRow(LoosenWhen.ORDERED, order=(MEMBER_REQUIRED,))
"""A ``noworse_metrics`` member: ``REQUIRED`` only, never waived (M§37); removal is a LOOSEN."""
_APPROVAL: Final = RegisterRow(LoosenWhen.ORDERED, order=(True, False))
"""The approval tap: ON is the tightest member (a fail-safe reading, not in the LR-32 table)."""
_NATIVE_INT_KEYS: Final = (
    "promo.probation.min_trades",
    "promo.probation.min_days",
    "promo.paper.min_trades",
    "promo.paper.min_days",
    "promo.paper.min_regimes",
)


def _build_register() -> dict[str, RegisterRow]:
    rows: dict[str, RegisterRow] = {}
    # Register row 1: LOOSEN when the value falls.
    rows["promo.ci_level"] = _FALLS
    rows["promo.persistence_windows"] = _FALLS
    rows[EVAL_INTERVAL_KEY] = _FALLS
    for stage in _DWELL_STAGES:
        rows[f"{DWELL_KEY_PREFIX}{stage}"] = _FALLS
    rows[COOLDOWN_KEY] = _FALLS
    for gate in _GATES:
        # n is floor-protected (LR-25): the three sample-size items cannot be waived.
        rows[f"promo.gate.{gate}.min_trades"] = _FALLS
        rows[f"promo.gate.{gate}.min_days"] = _FALLS
        rows[f"promo.gate.{gate}.min_distinct_regimes"] = _FALLS
        rows[f"promo.gate.{gate}.min_expectancy_lcb_R"] = _FALLS_CRITERION
    # The paired primary is the M§37 superiority proof (LR-24 b): never waived, as promo_gate
    # reads it (exactly a finite Decimal).
    rows["promo.gate.vs_champion.min_improvement"] = _FALLS
    # Register row 2: LOOSEN when the value rises.
    for gate in _GATES:
        rows[f"promo.gate.{gate}.max_drawdown_fraction"] = _RISES_CRITERION
        rows[f"promo.gate.{gate}.max_slippage_model_error"] = _RISES_CRITERION
        rows[f"promo.gate.{gate}.max_unresolved_incidents"] = _RISES_CRITERION
    rows[NOWORSE_MARGIN_KEY] = _RISES  # the one margin of the no-worse veto: a number, no waiver
    rows["promo.tail_q"] = _RISES  # LR-A9: a larger quantile sees less of the tail
    rows[MAX_CHALLENGERS_KEY] = _RISES
    for tier in _LIVE_TIERS:
        rows[f"promo.alloc.{tier}.cap_fraction"] = _RISES
    rows["promo.handover.champion_share"] = _RISES
    rows["promo.retire.max_demotions"] = _RISES
    # Register rows 3 and 4: the items of promo.gate.lab_to_*.require.
    for item in _REQUIRE_LOWER:
        rows[f"promo.gate.lab_to_paper.require.{item}"] = _FALLS_CRITERION
    for item in _REQUIRE_UPPER:
        rows[f"promo.gate.lab_to_paper.require.{item}"] = _RISES_CRITERION
    # Register row 5: demotion thresholds, LOOSEN when the value rises.
    for threshold in (
        "drawdown.soft_fraction",
        "drawdown.hard_fraction",
        "expectancy.arl0_trades",
        "exec_incidents.max",
        "protection_failures.max",
        "aal.max_hours",
        "dq.max_hours",
        "slip_error",
        "flatten_after_s",
    ):
        rows[f"promo.demote.{threshold}"] = _RISES
    # Register row 6: LOOSEN when the window falls (fewer events are counted).
    rows["promo.demote.exec_incidents.window_days"] = _FALLS
    rows["promo.retire.window_days"] = _FALLS
    # Register rows 7 and 8: ordered choices (drawdown.action: the soft threshold's action).
    for trigger in _DEMOTE_TRIGGERS:
        rows[f"promo.demote.{trigger}.action"] = _ACTION
    rows["promo.demote.open_positions_policy"] = _OPEN_POSITIONS
    # Register row 9: a noworse_metrics member LOOSENs when it is removed. NOT_REQUIRED on it is
    # refused: the M§37 vetoes cannot be waived until the owner decides otherwise.
    for metric in NOWORSE_MEMBERS:
        rows[f"{NOWORSE_MARGIN_KEY}.{metric}"] = _MEMBER
    # Not in the LR-32 table: the LE13 approval tap, ON tightest (fail-safe; owner to confirm).
    rows[APPROVAL_KEY] = _APPROVAL
    # Native probation/PAPER catalogue rows. These exact types/directions are
    # independent of the historical WHOLE gate/demotion rows above.
    for key in _NATIVE_INT_KEYS:
        rows[key] = _FALLS
    rows["promo.paper.min_n_eff"] = _FALLS
    rows["promo.paper.backtest_consistency_z"] = _FALLS
    rows["promo.paper.eprocess_alpha"] = _RISES
    rows["promo.paper.slip_ratio_max"] = _RISES
    rows["promo.paper.elond"] = _APPROVAL  # ON is tighter for this native bool switch too.
    rows["promo.alloc.live.cap_fraction"] = _RISES  # Optional actual relative cap; no seed here.
    return rows


REGISTER: Final[Mapping[str, RegisterRow]] = MappingProxyType(_build_register())
"""Key -> row, closed: a key added later needs a row here before it can be written (LR-32)."""


def _build_kinds() -> dict[str, ValueKind]:
    kinds: dict[str, ValueKind] = {
        key: ValueKind.CHOICE if row.loosen_when is LoosenWhen.ORDERED else ValueKind.DECIMAL
        for key, row in REGISTER.items()
    }
    kinds.update(dict.fromkeys(_WHOLE_KEYS, ValueKind.WHOLE))
    kinds[MAX_CHALLENGERS_KEY] = ValueKind.INT  # promo_gate reads exactly int
    kinds[APPROVAL_KEY] = ValueKind.BOOL  # an ORDERED row over the two bool values
    kinds.update(dict.fromkeys(_NATIVE_INT_KEYS, ValueKind.INT))
    kinds["promo.paper.elond"] = ValueKind.BOOL
    return kinds


VALUE_KINDS: Final[Mapping[str, ValueKind]] = MappingProxyType(_build_kinds())
"""Key -> exact value type, closed: every ``REGISTER`` key (the approval tap included)."""


def _type_refused(key: str, wanted: str, value: object) -> TypeError:
    return TypeError(f"{key}: a policy value of this key is {wanted}, not {type(value).__name__}")


def _typed(key: str, kind: ValueKind, value: object) -> PolicyValue:
    """``value`` as a value of ``kind``, or a refusal (the type, then the value)."""
    if kind is ValueKind.INT:
        if type(value) is not int:
            raise _type_refused(key, "an int", value)
        return value
    if kind is ValueKind.BOOL:
        if type(value) is not bool:
            raise _type_refused(key, "a bool", value)
        return value
    if kind is ValueKind.CHOICE:
        if type(value) is not str:
            raise _type_refused(key, "a str", value)
        if not value:
            raise ValueError(f"{key}: a policy text value must not be empty")
        return value
    if type(value) is not Decimal:
        raise _type_refused(key, "a Decimal", value)
    if not value.is_finite():
        raise ValueError(f"{key}: a policy number must be finite")
    if kind is ValueKind.WHOLE and (value < 0 or value != value.to_integral_value()):
        raise ValueError(f"{key}: {value!r} is not a whole non-negative number")
    return value


def _unknown(key: str, value: object) -> PolicyValue:
    """The value of a key that is in neither table: a finite Decimal or a non-empty str."""
    if type(value) is Decimal:
        if not value.is_finite():
            raise ValueError(f"{key}: a policy number must be finite")
        return value
    if type(value) is str:
        if not value:
            raise ValueError(f"{key}: a policy text value must not be empty")
        return value
    raise _type_refused(key, "a Decimal or a str", value)


def _checked(key: str, value: object) -> PolicyValue | None:
    """``value`` in the type domain of ``key`` (None = the key is absent); else a refusal.

    ``NOT_REQUIRED`` on a registered key passes here: ``direction`` decides whether its row may
    carry the waiver (``WaiverNotPermittedError``). An ordered choice is checked against its
    order by ``direction`` as well.
    """
    if value is None:
        return None
    if key in REGISTER and type(value) is str and value == NOT_REQUIRED:
        return value
    kind = VALUE_KINDS.get(key)
    if kind is None:
        return _unknown(key, value)
    return _typed(key, kind, value)


def _rank(key: str, row: RegisterRow, value: PolicyValue) -> Decimal:
    """A number that grows as ``value`` gets looser under ``row``."""
    if row.loosen_when is LoosenWhen.ORDERED:
        if value not in row.order:
            raise ValueError(f"{key}: {value!r} is not one of {row.order}")
        return Decimal(row.order.index(value))
    number = Decimal(value) if type(value) is int else value
    if type(number) is not Decimal:
        raise _type_refused(key, "a number", value)
    return number if row.loosen_when is LoosenWhen.RISES else -number


def direction(key: str, a: PolicyValue | None, b: PolicyValue | None) -> Direction:
    """The class of changing ``key`` from ``a`` to ``b`` (``None`` = the key is absent)."""
    old = _checked(key, a)
    new = _checked(key, b)
    row = REGISTER.get(key)
    if row is None:
        return Direction.NEUTRAL if old == new else Direction.LOOSEN
    if not row.waivable and NOT_REQUIRED in {old, new}:
        raise WaiverNotPermittedError(f"{key}: NOT_REQUIRED is not permitted on this key (LR-25)")
    old_rank = None if old is None or old == NOT_REQUIRED else _rank(key, row, old)
    new_rank = None if new is None or new == NOT_REQUIRED else _rank(key, row, new)
    if old_rank is None or new_rank is None:
        if old_rank is None and new_rank is None:
            return Direction.NEUTRAL
        return Direction.LOOSEN if new_rank is None else Direction.TIGHTEN
    if new_rank == old_rank:
        return Direction.NEUTRAL
    return Direction.LOOSEN if new_rank > old_rank else Direction.TIGHTEN


def policy_directions(
    old: Mapping[str, PolicyValue], new: Mapping[str, PolicyValue]
) -> dict[str, Direction]:
    """The direction of every key of either policy, in sorted key order."""
    return {key: direction(key, old.get(key), new.get(key)) for key in sorted({*old, *new})}


def classify_policy_change(
    old: Mapping[str, PolicyValue] | None, new: Mapping[str, PolicyValue]
) -> PolicyChange:
    """The class of version ``new`` against ``old`` (BOOTSTRAP when there is no old policy)."""
    if old is None:
        for key, value in new.items():
            direction(key, value, value)  # the values of a first policy are validated as well
        return PolicyChange.BOOTSTRAP
    found = set(policy_directions(old, new).values())
    loosens = Direction.LOOSEN in found
    tightens = Direction.TIGHTEN in found
    if loosens and tightens:
        return PolicyChange.MIXED
    if loosens:
        return PolicyChange.LOOSEN
    return PolicyChange.TIGHTEN if tightens else PolicyChange.NEUTRAL


@dataclass(frozen=True, slots=True)
class DemotionPin:
    """The policy values in force at one DEMOTE verdict and how long they bind (LR-44).

    Every value is validated here with ``direction(key, v, v)``: an invalid pin is refused at
    DEMOTE and is never stored unusable.
    """

    policy_ref: str
    values: Mapping[str, PolicyValue]
    demoted_at_ns: int
    horizon_ns: int

    def __post_init__(self) -> None:
        if not self.policy_ref:
            raise ValueError("a demotion pin names its policy version")
        _check_ns("demoted_at_ns", self.demoted_at_ns)
        _check_ns("horizon_ns", self.horizon_ns)
        if self.horizon_ns < self.demoted_at_ns:
            raise ValueError("the pin horizon is not before the demotion")
        frozen = {key: _valid(key, value) for key, value in self.values.items()}
        object.__setattr__(self, "values", MappingProxyType(frozen))


@dataclass(frozen=True, slots=True)
class EffectiveValues:
    """The values that govern one evaluation, and what the pins changed (for its record)."""

    values: Mapping[str, PolicyValue]
    overridden_keys: tuple[str, ...]
    pins_used: tuple[str, ...]


def _check_ns(name: str, value: object) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} is an integer count of nanoseconds")
    if value < 0:
        raise ValueError(f"{name} must not be negative")
    return value


def _present(key: str, value: object) -> PolicyValue:
    checked = _checked(key, value)
    if checked is None:
        raise ValueError(f"{key}: a stored policy value must not be None")
    return checked


def _valid(key: str, value: object) -> PolicyValue:
    """A stored value: present, of its key's type and accepted by ``direction(key, v, v)``."""
    checked = _present(key, value)
    direction(key, checked, checked)  # an ordered choice outside its order, a refused waiver
    return checked


def _seconds_ns(key: str, policy: Mapping[str, PolicyValue]) -> int:
    """The duration key ``key`` of ``policy`` in nanoseconds (the key is required)."""
    if key not in policy:
        raise ValueError(f"{key} is missing from the policy")
    value = policy[key]
    if (
        not isinstance(value, Decimal)
        or not value.is_finite()
        or value < 0
        or value != value.to_integral_value()
    ):
        raise ValueError(f"{key}: {value!r} is not a whole non-negative number of seconds")
    return int(value) * NS_PER_SECOND


def demotion_pin(
    policy_ref: str,
    pinned_values: Mapping[str, PolicyValue],
    demoted_at_ns: int,
    stage_entered: str,
) -> DemotionPin:
    """The pin of a DEMOTE verdict at ``demoted_at_ns`` into ``stage_entered``.

    Cooldown and dwell are read from ``pinned_values`` (the ACTIVE policy at the verdict), never
    from a later policy. Legacy FULL_LIVE uses the canonical LIVE dwell, never a zero-dwell
    alias fallback. ``stage_entered`` otherwise names one of ``STAGES``; a
    known stage without a dwell key in the register has dwell 0. Every pinned value is validated
    (``DemotionPin``), so an invalid pin is refused here.
    """
    try:
        stage = canonical_stage(stage_entered).value
    except StageError:
        raise ValueError(f"the stage entered {stage_entered!r} is not one of {STAGES}") from None
    if stage not in STAGES:
        raise ValueError(f"the stage entered {stage_entered!r} is not one of {STAGES}")
    cooldown_ns = _seconds_ns(COOLDOWN_KEY, pinned_values)
    dwell_key = f"{DWELL_KEY_PREFIX}{stage}"
    dwell_ns = _seconds_ns(dwell_key, pinned_values) if dwell_key in REGISTER else 0
    start_ns = _check_ns("demoted_at_ns", demoted_at_ns)
    return DemotionPin(
        policy_ref=policy_ref,
        values=pinned_values,
        demoted_at_ns=start_ns,
        horizon_ns=start_ns + max(cooldown_ns, dwell_ns),
    )


def _active_pins(pins: Iterable[DemotionPin], now_ns: int) -> tuple[DemotionPin, ...]:
    """The pins that bind at ``now_ns``, in demotion order.

    A pin binds until its horizon. A demotion made inside the horizon of earlier pins joins them
    and the group binds until the latest horizon of its members (LR-44, second demotion).
    """
    ordered = sorted(pins, key=lambda pin: (pin.demoted_at_ns, pin.horizon_ns, pin.policy_ref))
    active: list[DemotionPin] = []
    group: list[DemotionPin] = []
    group_horizon = -1
    for pin in ordered:
        if pin.demoted_at_ns > now_ns:
            continue  # a demotion that has not happened yet at now_ns
        if group and pin.demoted_at_ns > group_horizon:
            if now_ns <= group_horizon:
                active.extend(group)
            group = []
        group.append(pin)
        group_horizon = max(group_horizon, pin.horizon_ns) if len(group) > 1 else pin.horizon_ns
    if group and now_ns <= group_horizon:
        active.extend(group)
    return tuple(active)


def effective_values(
    current: Mapping[str, PolicyValue],
    pins: DemotionPin | Iterable[DemotionPin],
    now_ns: int,
) -> EffectiveValues:
    """The values governing an evaluation of a demoted version at ``now_ns`` (LR-44).

    Per registered key the tighter of the current value and every binding pin's value; per
    unregistered key the value of the earliest binding pin that holds it. ``overridden_keys``
    are the sorted keys whose value differs from the current policy's.
    """
    _check_ns("now_ns", now_ns)
    checked = {key: _valid(key, value) for key, value in current.items()}
    given = (pins,) if isinstance(pins, DemotionPin) else tuple(pins)
    active = _active_pins(given, now_ns)
    values: dict[str, PolicyValue] = dict(checked)
    unregistered_taken: set[str] = set()
    for pin in active:
        for key, pinned in pin.values.items():
            if key not in REGISTER:
                if key in unregistered_taken:
                    continue  # the earliest binding pin already gave this key its value
                unregistered_taken.add(key)
            # LOOSEN from the pinned value to the running one: the pinned value is the tighter
            # (or the key has no register row, and then any difference keeps the pinned value).
            if direction(key, pinned, values.get(key)) is Direction.LOOSEN:
                values[key] = pinned
    overridden = sorted(key for key, value in values.items() if checked.get(key) != value)
    return EffectiveValues(
        values=MappingProxyType(values),
        overridden_keys=tuple(overridden),
        pins_used=tuple(pin.policy_ref for pin in active),
    )


def counts_toward_persistence(
    previous_counted_ns: int | None, evaluation_ns: int, eval_interval_s: Decimal
) -> bool:
    """Whether the evaluation at ``evaluation_ns`` adds a persistence count (LR-32).

    It does when no evaluation was counted before, or when at least ``promo.eval_interval_s``
    separates it from the previous counted one.
    """
    interval_ns = _seconds_ns(EVAL_INTERVAL_KEY, {EVAL_INTERVAL_KEY: eval_interval_s})
    _check_ns("evaluation_ns", evaluation_ns)
    if previous_counted_ns is None:
        return True
    _check_ns("previous_counted_ns", previous_counted_ns)
    if evaluation_ns < previous_counted_ns:
        raise ValueError("an evaluation is not before the previous counted one")
    return evaluation_ns - previous_counted_ns >= interval_ns


def counted_evaluations(
    evaluation_times_ns: Iterable[int], eval_interval_s: Decimal
) -> tuple[int, ...]:
    """The evaluations of a non-decreasing time series that add a persistence count."""
    counted: list[int] = []
    previous: int | None = None
    for moment in evaluation_times_ns:
        if counts_toward_persistence(previous, moment, eval_interval_s):
            counted.append(moment)
            previous = moment
        # an evaluation that adds no count leaves the reference at the last counted one
    return tuple(counted)
