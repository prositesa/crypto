"""The LR-32 direction register and the LR-44 demotion pin of the promotion policy (L0).

"Is this change of a ``promo.*`` value a loosening, and which value governs a demoted version?"
Pure functions over exact ``Decimal`` values and integer nanosecond times: no clock, no float, no
I/O and no project import. The key table below is this module's own (it does not read the gate
module's table); it is read row by row from ``docs/LEARNING_RESEARCH.md`` 8.3, 8.5 and the LR-32
register.

* A policy is a flat mapping ``key -> Decimal | str``. Set-valued keys of the document are written
  as one key per member: ``promo.gate.lab_to_paper.require.<item>`` holds the item's bound. The
  no-worse veto has ONE margin, ``promo.gate.vs_champion.noworse_metrics`` (8.3: "at margin 0.10
  relative"; register row 2: "the margin of ... noworse_metrics"), the key the gate kernel reads,
  and its membership is one key per metric, ``promo.gate.vs_champion.noworse_metrics.<metric>``,
  whose value is ``REQUIRED`` or ``NOT_REQUIRED`` (register row 9: a member that becomes
  NOT_REQUIRED or is removed is a LOOSEN). A string value is ``NOT_REQUIRED`` (the LR-25 waiver),
  ``REQUIRED`` (a member in the set) or the member of an ordered choice (a demotion action, the
  open-positions policy).
* ``REGISTER`` gives every key its ``loosen_direction``: RISES (LOOSEN when the value rises),
  FALLS (LOOSEN when it falls; for ``min_expectancy_lcb_R`` and ``min_improvement`` falling
  includes becoming more negative, which is the ordinary order of ``Decimal``) or ORDERED (a
  choice listed from the tightest to the loosest member). Readings of LR-A9:
  ``wf_degradation_ratio`` is the minimum retained out-of-sample fraction (FALLS) and
  ``promo.tail_q`` LOOSENs when it rises (a larger quantile sees less of the tail).
* ``direction(key, a, b)``: equal values are NEUTRAL; a key absent from the register is LOOSEN on
  any change (fail-safe, LR-32); a criterion that becomes ``NOT_REQUIRED`` or is removed (``None``)
  is LOOSEN and the reverse is TIGHTEN (waived and removed are equally loose). Only the criteria
  of LR-25 may carry the waiver: the sample-size items (``min_trades``, ``min_days``,
  ``min_distinct_regimes``) and every key that is not a gate criterion (``promo.ci_level``, the
  evaluation interval, dwell, cooldown, demotion and allocation keys) refuse it with
  ``WaiverNotPermittedError`` (floor-protected items cannot be waived).
* ``classify_policy_change(old, new)``: BOOTSTRAP when there is no old policy, else NEUTRAL,
  TIGHTEN, LOOSEN or MIXED from the per-key directions.
* ``demotion_pin`` stores the policy values in force at a DEMOTE verdict with the horizon
  ``t_demote + max(C, D)``: C is ``promo.cooldown_s.after_demotion`` and D is
  ``promo.min_dwell_s.<stage entered>`` (0 for a known stage without a dwell key), both read from
  the PINNED policy. The stage entered is one of the closed set ``STAGES``; any other name (a
  wrong case such as ``Paper`` included) is refused, so a misspelt stage can never shorten the
  horizon. ``effective_values`` returns, per key, the tighter of the current value and the
  pinned ones while ``now_ns <= horizon``, with the sorted keys a pin overrode; a key absent from
  a pinned policy keeps the current value and an unregistered key keeps its pinned value. A second
  demotion inside the horizon joins the first pin: both apply until the latest of their horizons.
  After the horizon the current values are returned unchanged.
* ``counts_toward_persistence``: an evaluation adds a persistence count only when at least
  ``promo.eval_interval_s`` separates it from the previous counted one.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

__all__ = [
    "COOLDOWN_KEY",
    "DWELL_KEY_PREFIX",
    "EVAL_INTERVAL_KEY",
    "MEMBER_REQUIRED",
    "NOT_REQUIRED",
    "NOWORSE_MARGIN_KEY",
    "NS_PER_SECOND",
    "REGISTER",
    "STAGES",
    "DemotionPin",
    "Direction",
    "EffectiveValues",
    "LoosenWhen",
    "PolicyChange",
    "PolicyValue",
    "RegisterRow",
    "WaiverNotPermittedError",
    "classify_policy_change",
    "counted_evaluations",
    "counts_toward_persistence",
    "demotion_pin",
    "direction",
    "effective_values",
    "policy_directions",
]

PolicyValue = Decimal | str
"""A policy value: an exact number, ``NOT_REQUIRED``, ``REQUIRED`` or an ordered choice."""

NOT_REQUIRED: Final = "NOT_REQUIRED"
NS_PER_SECOND: Final = 1_000_000_000
COOLDOWN_KEY: Final = "promo.cooldown_s.after_demotion"
DWELL_KEY_PREFIX: Final = "promo.min_dwell_s."
EVAL_INTERVAL_KEY: Final = "promo.eval_interval_s"
NOWORSE_MARGIN_KEY: Final = "promo.gate.vs_champion.noworse_metrics"
MEMBER_REQUIRED: Final = "REQUIRED"
STAGES: Final = ("LAB", "OBSERVE", "PAPER", "SHADOW", "CONTROLLED_LIVE", "FULL_LIVE")
"""The closed set of stages a version can hold (LR 8.3 rung order, GL D-06/D-07)."""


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


class WaiverNotPermittedError(ValueError):
    """``NOT_REQUIRED`` on a key that LR-25 does not let a policy waive."""


@dataclass(frozen=True, slots=True)
class RegisterRow:
    """One key of the LR-32 register.

    ``order`` is used by ORDERED rows only: the choices from the tightest to the loosest.
    ``waivable`` marks a gate criterion that may carry ``NOT_REQUIRED`` (LR-25).
    """

    loosen_when: LoosenWhen
    waivable: bool = False
    order: tuple[str, ...] = ()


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
_NOWORSE_METRICS: Final = (
    "drawdown",
    "tail_cvar",
    "fee_slippage_drag",
    "stability",
    "regime_robustness",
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

_FALLS: Final = RegisterRow(LoosenWhen.FALLS)
_RISES: Final = RegisterRow(LoosenWhen.RISES)
_FALLS_CRITERION: Final = RegisterRow(LoosenWhen.FALLS, waivable=True)
_RISES_CRITERION: Final = RegisterRow(LoosenWhen.RISES, waivable=True)
_ACTION: Final = RegisterRow(LoosenWhen.ORDERED, order=("PAPER", "ONE_RUNG"))
_OPEN_POSITIONS: Final = RegisterRow(LoosenWhen.ORDERED, order=("FLATTEN_AFTER", "MANAGE_ONLY"))
_MEMBER: Final = RegisterRow(LoosenWhen.ORDERED, waivable=True, order=(MEMBER_REQUIRED,))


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
    rows["promo.gate.vs_champion.min_improvement"] = _FALLS_CRITERION
    # Register row 2: LOOSEN when the value rises.
    for gate in _GATES:
        rows[f"promo.gate.{gate}.max_drawdown_fraction"] = _RISES_CRITERION
        rows[f"promo.gate.{gate}.max_slippage_model_error"] = _RISES_CRITERION
        rows[f"promo.gate.{gate}.max_unresolved_incidents"] = _RISES_CRITERION
    rows[NOWORSE_MARGIN_KEY] = _RISES_CRITERION  # the one margin of the no-worse veto
    rows["promo.tail_q"] = _RISES  # LR-A9: a larger quantile sees less of the tail
    rows["promo.max_concurrent_challengers"] = _RISES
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
    # Register rows 7 and 8: ordered choices.
    for trigger in _DEMOTE_TRIGGERS:
        rows[f"promo.demote.{trigger}.action"] = _ACTION
    rows["promo.demote.open_positions_policy"] = _OPEN_POSITIONS
    # Register row 9: a noworse_metrics member LOOSENs when it becomes NOT_REQUIRED or is removed.
    for metric in _NOWORSE_METRICS:
        rows[f"{NOWORSE_MARGIN_KEY}.{metric}"] = _MEMBER
    return rows


REGISTER: Final[Mapping[str, RegisterRow]] = MappingProxyType(_build_register())
"""Key -> row, closed: a key added later needs a row here before it can be written (LR-32)."""


def _checked(key: str, value: object) -> PolicyValue | None:
    """``value`` as a policy value (None = the key is absent); anything else is refused."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError(f"{key}: a policy number must be finite")
        return value
    if isinstance(value, str):
        if not value:
            raise ValueError(f"{key}: a policy text value must not be empty")
        return value
    raise TypeError(f"{key}: a policy value is a Decimal or a str, not {type(value).__name__}")


def _rank(key: str, row: RegisterRow, value: PolicyValue) -> Decimal:
    """A number that grows as ``value`` gets looser under ``row``."""
    if row.loosen_when is LoosenWhen.ORDERED:
        if not isinstance(value, str) or value not in row.order:
            raise ValueError(f"{key}: {value!r} is not one of {row.order}")
        return Decimal(row.order.index(value))
    if not isinstance(value, Decimal):
        raise ValueError(f"{key}: {value!r} is not a number")  # noqa: TRY004
    return value if row.loosen_when is LoosenWhen.RISES else -value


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
    """The policy values in force at one DEMOTE verdict and how long they bind (LR-44)."""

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
        frozen = {key: _present(key, value) for key, value in self.values.items()}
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
    from a later policy. ``stage_entered`` is one of ``STAGES`` (anything else is refused); a
    known stage without a dwell key in the register has dwell 0.
    """
    if stage_entered not in STAGES:
        raise ValueError(f"the stage entered {stage_entered!r} is not one of {STAGES}")
    cooldown_ns = _seconds_ns(COOLDOWN_KEY, pinned_values)
    dwell_key = f"{DWELL_KEY_PREFIX}{stage_entered}"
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

    Per key the tighter of the current value and every binding pin's value; ``overridden_keys``
    are the sorted keys whose value differs from the current policy's.
    """
    _check_ns("now_ns", now_ns)
    checked = {key: _present(key, value) for key, value in current.items()}
    given = (pins,) if isinstance(pins, DemotionPin) else tuple(pins)
    active = _active_pins(given, now_ns)
    values: dict[str, PolicyValue] = dict(checked)
    for pin in active:
        for key, pinned in pin.values.items():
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
