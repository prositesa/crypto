"""LE10 probation rollback triggers RB1-RB10 (pure L0).

Learning PLAN 5.7 (probation and automatic rollback) and the LE10 file list. The PLAN puts
``rollback_triggers`` inside ``learn_gate.py``; it lives in its own module so the LE10 slices
stay disjoint files. A reviewer confirms whether ``learn_gate`` later re-exports it.

Everything here is a deterministic function of caller-supplied facts and a caller-owned policy
(PLAN section 7 ``learn.rb.*`` and the other numbers of 5.7): no clock, entropy, I/O, storage,
configuration default or trader import. A decision is DATA. It journals, applies and
authenticates nothing; Core (RollbackGuard/ProbationMonitor) binds the real evidence, audits the
TIGHTEN first and applies it.

Fail closed: every fact is required and typed; an absent fact is ``None`` and makes its row
MISSING. A MISSING row neither passes nor fires, and the decision lists it, so a caller can
never read "no rollback" as "all clear" while a fact is absent.

Order and scope rules (PLAN 5.7):
* the original rows are RB1..RB10 in that order; L9 appends its four health rows;
* a rollback is COMPONENT-WISE: RB1, RB2 (in probation), RB4 and RB9 (> freq_rollback) roll back
  only the evaluated component; RB5 rolls back the execution-related changes in probation (an L8
  component only when it lowers a cost: a LOOSEN, or a MIXED change, which PLAN 3.3 G1 counts as
  LOOSEN; never a cost-raising TIGHTEN, which may not even list itself there) and raises L8; RB8
  reverts the L1-L3 map of the component;
* PLAN 3.1 L8 has only a cost raise (TIGHTEN) and a cost lower (LOOSEN): a NEUTRAL COST_MODEL
  change is refused;
* RB6 rolls back every LOOSEN in probation touching the scope, RB7 every LOOSEN still in
  probation; neither has a sample floor;
* RB2 is ROLLBACK in probation and THROTTLE after it; RB3 (OFF) applies only after probation;
* RB9 is THROTTLE above freq_throttle x and ROLLBACK above freq_rollback x the S1 prediction;
* RB10 pauses the probation clock and never rolls anything back.

HUMAN_PIN (PLAN 5.10): after an UNDO the scope carries a 7-day HUMAN_PIN; Core computes the 7 days
and supplies ``human_pin``. Under it the soft triggers (RB2, RB3 and RB9's THROTTLE band) are
SUSPENDED when they fire: no action, no scope, measured values kept, neither FIRED nor MISSING.
The hard triggers (RB1, RB4, RB6, RB7, and RB9 above freq_rollback) act unchanged. RB5, RB8 and
RB10 are not named in 5.10 and act unchanged too (the literal reading; an owner question).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext
from enum import StrEnum
from typing import Final

from trader_domain.lab_vocab import INT64_MAX
from trader_domain.learn_seq import CusumState
from trader_domain.learn_stats import LEARN_CTX, native_decimal, quantize
from trader_domain.learn_vocab import Direction, LearnLayer

D = Decimal
DAY_NS: Final = 86_400_000_000_000
HOUR_NS: Final = DAY_NS // 24
_MAX_REF_CHARS: Final = 160
_HASH: Final = re.compile(r"[0-9a-f]{64}")
_CALIBRATION_LAYERS: Final = frozenset(
    {LearnLayer.BRAIN_WEIGHT, LearnLayer.BRAIN_CALIBRATION, LearnLayer.ROUTING}
)
_ZERO: Final = D(0)
_ONE: Final = D(1)
_LOOSENING: Final = frozenset({Direction.LOOSEN, Direction.MIXED})
"""PLAN 3.3 G1: MIXED counts as LOOSEN."""


class RollbackTrigger(StrEnum):
    RB1 = "RB1"
    RB2 = "RB2"
    RB3 = "RB3"
    RB4 = "RB4"
    RB5 = "RB5"
    RB6 = "RB6"
    RB7 = "RB7"
    RB8 = "RB8"
    RB9 = "RB9"
    RB10 = "RB10"


TRIGGER_ORDER: Final = tuple(RollbackTrigger)


class MajorTrigger(StrEnum):
    """Additive LE13 health rows; the original RB1..RB10 register stays unchanged."""

    PROTECTION_FAILURE = "MAJOR_PROTECTION_FAILURE"
    EXECUTION_INCIDENT = "MAJOR_EXECUTION_INCIDENT"
    ROLE_QUORUM = "MAJOR_ROLE_QUORUM"
    DATA_QUALITY = "MAJOR_DATA_QUALITY"


MAJOR_TRIGGER_ORDER: Final = tuple(MajorTrigger)


class MajorCondition(StrEnum):
    CLEAR = "CLEAR"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class MajorCoverage(StrEnum):
    COMPLETE = "COMPLETE"
    INCOMPLETE = "INCOMPLETE"
    UNKNOWN = "UNKNOWN"


class RollbackAction(StrEnum):
    NONE = "NONE"
    PAUSE_CLOCK = "PAUSE_CLOCK"
    THROTTLE = "THROTTLE"
    ROLLBACK = "ROLLBACK"
    OFF = "OFF"
    REVERT = "REVERT"


SEVERITY: Final = (
    RollbackAction.NONE,
    RollbackAction.PAUSE_CLOCK,
    RollbackAction.THROTTLE,
    RollbackAction.REVERT,
    RollbackAction.ROLLBACK,
    RollbackAction.OFF,
)
"""Increasing protection for the evaluated component; OFF (m 0) outranks a parent rollback."""


class TriggerStatus(StrEnum):
    FIRED = "FIRED"
    CLEAR = "CLEAR"
    MISSING = "MISSING"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    # PLAN 5.10: a soft trigger that fired under a HUMAN_PIN; it acts on nothing.
    SUSPENDED = "SUSPENDED"


class RollbackScope(StrEnum):
    NONE = "NONE"
    COMPONENT = "COMPONENT"
    EXECUTION_CHANGES = "EXECUTION_CHANGES"
    SCOPE_PROBATION_LOOSENS = "SCOPE_PROBATION_LOOSENS"
    ALL_PROBATION_LOOSENS = "ALL_PROBATION_LOOSENS"
    PROBATION_CLOCK = "PROBATION_CLOCK"


def _ref(value: str) -> str:
    if type(value) is not str or not 0 < len(value) <= _MAX_REF_CHARS or value != value.strip():
        raise ValueError("a change reference is nonempty trimmed text of at most 160 chars")
    return value


def _refs(values: tuple[str, ...]) -> frozenset[str]:
    if type(values) is not tuple:
        raise TypeError("change reference lists are native tuples")
    checked = [_ref(value) for value in values]
    if len(set(checked)) != len(checked):
        raise ValueError("change reference lists hold distinct references")
    return frozenset(checked)


def _flag(value: object) -> None:
    if value is not None and type(value) is not bool:
        raise TypeError("a flag fact is a native bool or None")


def _count(value: int | None) -> None:
    if value is not None and (type(value) is not int or not 0 <= value <= INT64_MAX):
        raise ValueError("a count fact is a nonnegative int64 or None")


def _decimal(value: Decimal | None, *, minimum: Decimal | None = None) -> None:
    if value is None:
        return
    native_decimal(value)
    if minimum is not None and value < minimum:
        raise ValueError("a measured fact lies below its domain")


def _cost_direction(
    layer: LearnLayer, direction: Direction, change_ref: str, execution: tuple[str, ...]
) -> None:
    """PLAN 3.1 L8 has only a cost raise (TIGHTEN) and a cost lower (LOOSEN); PLAN 3.3 G1 counts
    MIXED as LOOSEN. NEUTRAL names neither and is refused. A cost raise never lists itself among
    the execution changes RB5 rolls back: rolling it back would lower the model while RB5 raises
    it (PLAN 5.7)."""
    if layer is not LearnLayer.COST_MODEL:
        return
    if direction is Direction.NEUTRAL:
        raise ValueError("a COST_MODEL change raises or lowers a cost; NEUTRAL is refused")
    if direction is Direction.TIGHTEN and change_ref in execution:
        raise ValueError(
            "a COST_MODEL TIGHTEN (a cost raise) never lists itself among the execution changes"
        )


def _cusum(value: CusumState | None) -> None:
    if value is None:
        return
    if type(value) is not CusumState:
        raise TypeError("a CUSUM fact is a native learn_seq.CusumState or None")
    if value.upper:
        raise ValueError("a rollback CUSUM is the downward (lower) detector of the version's R")


@dataclass(frozen=True, slots=True)
class RollbackPolicy:
    """Required caller-owned thresholds (PLAN 5.7 and section 7 learn.rb.*); no defaults here."""

    policy_hash: str
    cost_ratio_max: Decimal
    cost_min_fills: int
    slip_cap_share_max: Decimal
    brier_min_n_eff: Decimal
    ece_max: Decimal
    freq_throttle: Decimal
    freq_rollback: Decimal
    flagged_share_max: Decimal

    def __post_init__(self) -> None:
        if type(self.policy_hash) is not str or _HASH.fullmatch(self.policy_hash) is None:
            raise ValueError("policy hash is lowercase sha256 hex")
        for value in (
            self.cost_ratio_max,
            self.slip_cap_share_max,
            self.brier_min_n_eff,
            self.ece_max,
            self.freq_throttle,
            self.freq_rollback,
            self.flagged_share_max,
        ):
            native_decimal(value)
        if type(self.cost_min_fills) is not int or not 1 <= self.cost_min_fills <= INT64_MAX:
            raise ValueError("the cost floor is a positive int64 fill count")
        if self.cost_ratio_max <= 0 or self.brier_min_n_eff <= 0:
            raise ValueError("cost ratio and Brier floor are positive")
        for share in (self.slip_cap_share_max, self.ece_max, self.flagged_share_max):
            if not 0 < share < 1:
                raise ValueError("share thresholds lie strictly between 0 and 1")
        if not _ONE <= self.freq_throttle < self.freq_rollback:
            raise ValueError("runaway multiples satisfy 1 <= throttle < rollback")


def _major_duration(value: Decimal, scale: int, *, positive: bool = False) -> int:
    if (
        type(value) is not Decimal
        or not value.is_finite()
        or value < 0
        or value != value.to_integral_value()
        or (positive and value == 0)
        or value > INT64_MAX // scale
    ):
        raise ValueError("SYS.POLICY_INCOMPLETE: MAJOR duration is an integral bounded value")
    return int(value) * scale


@dataclass(frozen=True, slots=True)
class MajorPolicy:
    """Actual effective promo policy values, including demotion pins; no defaults.

    Core binds this policy and RollbackPolicy to the same frozen policy content.
    The values are promo.demote.exec_incidents.window_days, .aal.max_hours and
    .dq.max_hours. The published plan's 30/72/12 are not runtime fallbacks.
    """

    policy_hash: str
    execution_window_days: Decimal
    quorum_max_hours: Decimal
    dq_max_hours: Decimal

    def __post_init__(self) -> None:
        if type(self.policy_hash) is not str or _HASH.fullmatch(self.policy_hash) is None:
            raise ValueError("a MAJOR policy hash is lowercase sha256 hex")
        _major_duration(self.execution_window_days, DAY_NS, positive=True)
        _major_duration(self.quorum_max_hours, HOUR_NS)
        _major_duration(self.dq_max_hours, HOUR_NS)


@dataclass(frozen=True, slots=True)
class MajorSource:
    """Provenance DATA, loaded from an original owner; not an authority token.

    observed_ns and available_ns are original Core UTC nanoseconds. Their source
    owner converts clock domains/units at the boundary and refuses or preserves
    UNKNOWN when a conversion is unavailable. Valid UTC sources may span reboots
    and offset snapshots; no clock-reference equality is required. The adapter
    binds independent original bytes/ref/hash. Core still binds their native
    audit and freshness; no clock or producer exists here.
    """

    source_ref: str
    source_sha256: str
    change_ref: str
    version_ref: str
    observed_ns: int
    available_ns: int

    def __post_init__(self) -> None:
        for value in (self.source_ref, self.change_ref, self.version_ref):
            _ref(value)
        if type(self.source_sha256) is not str or _HASH.fullmatch(self.source_sha256) is None:
            raise ValueError("a MAJOR source hash is lowercase sha256 hex")
        for timestamp in (self.observed_ns, self.available_ns):
            if type(timestamp) is not int or not 0 <= timestamp <= INT64_MAX:
                raise ValueError("MAJOR source times are nonnegative int64 nanoseconds")
        if self.observed_ns > self.available_ns:
            raise ValueError("a MAJOR observation is available after it is observed")


@dataclass(frozen=True, slots=True)
class MajorProtectionFact:
    source: MajorSource
    condition: MajorCondition

    def __post_init__(self) -> None:
        if type(self.source) is not MajorSource or type(self.condition) is not MajorCondition:
            raise TypeError("protection facts require their original source and closed condition")
        if self.condition is MajorCondition.NOT_APPLICABLE:
            raise ValueError("MAJOR protection is always applicable")


@dataclass(frozen=True, slots=True)
class MajorExecutionFact:
    source: MajorSource
    coverage: MajorCoverage
    window_start_ns: int | None
    window_end_ns: int | None
    last_incident_ns: int | None

    def __post_init__(self) -> None:
        if type(self.source) is not MajorSource or type(self.coverage) is not MajorCoverage:
            raise TypeError("execution facts require their original source and closed coverage")
        for value in (self.window_start_ns, self.window_end_ns, self.last_incident_ns):
            _count(value)
            if value is not None and value > self.source.observed_ns:
                raise ValueError("an execution fact cannot follow its original observation")
        if (
            self.window_start_ns is not None
            and self.window_end_ns is not None
            and self.window_start_ns > self.window_end_ns
        ):
            raise ValueError("execution coverage has ordered window endpoints")


@dataclass(frozen=True, slots=True)
class MajorDurationFact:
    """Current measured condition and the original continuous failure onset.

    UNKNOWN or a FAILED condition without its onset is MISSING. CLEAR is an
    explicit source observation; a None onset alone never means healthy.
    """

    source: MajorSource
    condition: MajorCondition
    since_ns: int | None

    def __post_init__(self) -> None:
        if type(self.source) is not MajorSource or type(self.condition) is not MajorCondition:
            raise TypeError("duration facts require their original source and closed condition")
        _count(self.since_ns)
        if self.since_ns is not None and self.since_ns > self.source.observed_ns:
            raise ValueError("a continuous failure starts no later than its observation")
        if self.condition is not MajorCondition.FAILED and self.since_ns is not None:
            raise ValueError("only an observed failed condition has a failure onset")


@dataclass(frozen=True, slots=True)
class MajorFacts:
    """The original Core UTC cutoff, with source times in that same units/domain.

    The native source owner binds the conversion and current observations. An
    arbitrary scalar timestamp, source hash or matching clock label proves none
    of that. This reducer neither reads nor repairs a clock.
    """

    change_ref: str
    version_ref: str
    as_of_ns: int
    protection: MajorProtectionFact | None
    execution: MajorExecutionFact | None
    quorum: MajorDurationFact | None
    data_quality: MajorDurationFact | None

    def __post_init__(self) -> None:
        _ref(self.change_ref)
        _ref(self.version_ref)
        if type(self.as_of_ns) is not int or not 0 <= self.as_of_ns <= INT64_MAX:
            raise ValueError("a MAJOR cutoff is nonnegative int64 nanoseconds")
        typed = (
            (self.protection, MajorProtectionFact),
            (self.execution, MajorExecutionFact),
            (self.quorum, MajorDurationFact),
            (self.data_quality, MajorDurationFact),
        )
        for fact, expected in typed:
            if fact is None:
                continue
            if type(fact) is not expected:
                raise TypeError("MAJOR facts use their closed source-specific record types")
            source = fact.source
            if (source.change_ref, source.version_ref) != (self.change_ref, self.version_ref):
                raise ValueError("a MAJOR source names the same change and version")
            if source.available_ns > self.as_of_ns:
                raise ValueError("a MAJOR source must be available at the original cutoff")
        if (
            self.data_quality is not None
            and self.data_quality.condition is MajorCondition.NOT_APPLICABLE
        ):
            raise ValueError("MAJOR data quality is always applicable")


@dataclass(frozen=True, slots=True)
class ProbationFacts:
    """Measured facts of one component (change) and its scope; no defaults, None is absent.

    paired_cs_upper_r is the upper bound, in R, of the paired confidence sequence of
    d = R_new - R_incumbent at one-sided alpha 0.05 (RB1). cusum_throttle and cusum_off are the
    version's slow downward CUSUMs at h_THROTTLE and h_OFF (RB2, RB3); their alarm is read from
    learn_seq.CusumState.alarm. drawdown_p99_r is the 99th percentile of the stationary-bootstrap
    drawdown at the same trade count from the gate evidence (RB4). The three reference lists name
    the changes in probation that RB5, RB6 and RB7 roll back; a LOOSEN or MIXED change (PLAN 3.3
    G1) in probation is among its scope's LOOSENs, and a COST_MODEL TIGHTEN (a cost raise) is never
    among the execution changes. human_pin is True while the scope carries the 7-day HUMAN_PIN of
    an UNDO (PLAN 5.10); it is required, never absent, and Core computes the 7 days."""

    change_ref: str
    layer: LearnLayer
    direction: Direction
    in_probation: bool
    human_pin: bool
    scope_probation_loosens: tuple[str, ...]
    all_probation_loosens: tuple[str, ...]
    execution_changes_in_probation: tuple[str, ...]
    paired_cs_upper_r: Decimal | None
    cusum_throttle: CusumState | None
    cusum_off: CusumState | None
    drawdown_r: Decimal | None
    drawdown_p99_r: Decimal | None
    cost_ratio: Decimal | None
    cost_fills: int | None
    slip_cap_hits: int | None
    entries: int | None
    scope_incidents: int | None
    p4_trip_or_latch: bool | None
    brier_skill_lcb: Decimal | None
    brier_n_eff: Decimal | None
    ece: Decimal | None
    trades_24h: int | None
    predicted_trades_24h: Decimal | None
    probation_trades: int | None
    flagged_trades: int | None

    def __post_init__(self) -> None:
        _ref(self.change_ref)
        if type(self.layer) is not LearnLayer or type(self.direction) is not Direction:
            raise TypeError("layer and direction are the closed learning enums")
        if type(self.in_probation) is not bool:
            raise TypeError("in_probation is a native bool")
        if type(self.human_pin) is not bool:
            raise TypeError("human_pin is a native bool, never absent")
        scope = _refs(self.scope_probation_loosens)
        every = _refs(self.all_probation_loosens)
        _refs(self.execution_changes_in_probation)
        if not scope <= every:
            raise ValueError("the scope's LOOSENs in probation are among all LOOSENs in probation")
        if self.in_probation and self.direction in _LOOSENING and self.change_ref not in scope:
            raise ValueError("a LOOSEN (or MIXED) in probation is listed among its scope's LOOSENs")
        _cost_direction(
            self.layer, self.direction, self.change_ref, self.execution_changes_in_probation
        )
        _decimal(self.paired_cs_upper_r)
        _cusum(self.cusum_throttle)
        _cusum(self.cusum_off)
        if (
            self.cusum_throttle is not None
            and self.cusum_off is not None
            and self.cusum_off.h <= self.cusum_throttle.h
        ):
            raise ValueError("h_OFF exceeds h_THROTTLE (arl0_off > arl0_throttle)")
        _decimal(self.drawdown_r, minimum=_ZERO)
        _decimal(self.drawdown_p99_r, minimum=_ZERO)
        _decimal(self.cost_ratio, minimum=_ZERO)
        _decimal(self.brier_skill_lcb)
        _decimal(self.brier_n_eff, minimum=_ZERO)
        _decimal(self.ece, minimum=_ZERO)
        if self.ece is not None and self.ece > 1:
            raise ValueError("ECE lies in [0, 1]")
        _decimal(self.predicted_trades_24h)
        if self.predicted_trades_24h is not None and self.predicted_trades_24h <= 0:
            raise ValueError("the S1 trade-count prediction is positive")
        for count in (
            self.cost_fills,
            self.slip_cap_hits,
            self.entries,
            self.scope_incidents,
            self.trades_24h,
            self.probation_trades,
            self.flagged_trades,
        ):
            _count(count)
        _flag(self.p4_trip_or_latch)
        if (
            self.slip_cap_hits is not None
            and self.entries is not None
            and self.slip_cap_hits > self.entries
        ):
            raise ValueError("slippage-cap hits cannot exceed entries")
        if (
            self.flagged_trades is not None
            and self.probation_trades is not None
            and self.flagged_trades > self.probation_trades
        ):
            raise ValueError("flagged probation trades cannot exceed probation trades")


Measurement = tuple[str, Decimal | None]


@dataclass(frozen=True, slots=True)
class TriggerRow:
    trigger: RollbackTrigger | MajorTrigger
    status: TriggerStatus
    action: RollbackAction
    scope: RollbackScope
    measured: tuple[Measurement, ...]
    """The measured values the trigger compared, by name; None when the fact was absent. Only a
    FIRED row acts: a SUSPENDED row keeps the values of the firing it withheld."""

    def __post_init__(self) -> None:
        if (
            type(self.trigger) not in (RollbackTrigger, MajorTrigger)
            or type(self.status) is not TriggerStatus
            or type(self.action) is not RollbackAction
            or type(self.scope) is not RollbackScope
        ):
            raise TypeError("trigger rows use the closed rollback enums")
        fired = self.status is TriggerStatus.FIRED
        if fired is (self.action is RollbackAction.NONE) or fired is (
            self.scope is RollbackScope.NONE
        ):
            raise ValueError("a row has an action and a scope exactly when it fired")
        for name, value in self.measured:
            if type(name) is not str or not name:
                raise ValueError("a measurement has a name")
            _decimal(value)


@dataclass(frozen=True, slots=True)
class RollbackDecision:
    """DATA for Core: what PLAN 5.7 asks for; it applies nothing itself."""

    change_ref: str
    policy_hash: str
    rows: tuple[TriggerRow, ...]
    component_action: RollbackAction
    rollback_refs: tuple[str, ...]
    revert_refs: tuple[str, ...]
    pause_clock: bool
    raise_cost_model: bool
    missing: tuple[RollbackTrigger | MajorTrigger, ...]
    suspended: tuple[RollbackTrigger | MajorTrigger, ...]
    """PLAN 5.10: the soft triggers a HUMAN_PIN suspended; they act on nothing."""

    def __post_init__(self) -> None:
        if tuple(row.trigger for row in self.rows) not in (
            TRIGGER_ORDER,
            (*TRIGGER_ORDER, *MAJOR_TRIGGER_ORDER),
        ):
            raise ValueError("a decision carries RB1..RB10 then the applicable MAJOR rows once")
        for status, listed in (
            (TriggerStatus.MISSING, self.missing),
            (TriggerStatus.SUSPENDED, self.suspended),
        ):
            if listed != tuple(row.trigger for row in self.rows if row.status is status):
                raise ValueError(f"{status.value.lower()} lists exactly the {status.value} rows")
        for refs in (self.rollback_refs, self.revert_refs):
            if refs != tuple(sorted(_refs(refs))):
                raise ValueError("target references are distinct and sorted")

    @property
    def complete(self) -> bool:
        """True only when no fact needed by an applicable trigger was absent."""
        return not self.missing


def _value(value: int | Decimal | None) -> Decimal | None:
    return None if value is None else D(value)


def _row(
    trigger: RollbackTrigger | MajorTrigger,
    *,
    fired: bool | None,
    action: RollbackAction,
    scope: RollbackScope,
    measured: tuple[Measurement, ...],
) -> TriggerRow:
    """fired None means a needed fact was absent: MISSING, never CLEAR and never FIRED."""
    if fired is None:
        return TriggerRow(
            trigger, TriggerStatus.MISSING, RollbackAction.NONE, RollbackScope.NONE, measured
        )
    if not fired:
        return TriggerRow(
            trigger, TriggerStatus.CLEAR, RollbackAction.NONE, RollbackScope.NONE, measured
        )
    return TriggerRow(trigger, TriggerStatus.FIRED, action, scope, measured)


def _not_applicable(
    trigger: RollbackTrigger | MajorTrigger, measured: tuple[Measurement, ...]
) -> TriggerRow:
    return TriggerRow(
        trigger, TriggerStatus.NOT_APPLICABLE, RollbackAction.NONE, RollbackScope.NONE, measured
    )


def _either(parts: Sequence[bool | None]) -> bool | None:
    """A firing part fires the row; otherwise any unknown part leaves it MISSING."""
    if any(part is True for part in parts):
        return True
    if any(part is None for part in parts):
        return None
    return False


def _rb1(facts: ProbationFacts, _policy: RollbackPolicy) -> TriggerRow:
    upper = facts.paired_cs_upper_r
    return _row(
        RollbackTrigger.RB1,
        fired=None if upper is None else upper < 0,
        action=RollbackAction.ROLLBACK,
        scope=RollbackScope.COMPONENT,
        measured=(("paired_cs_upper_r", upper),),
    )


def _cusum_measured(state: CusumState | None) -> tuple[Measurement, ...]:
    return (
        ("score", None if state is None else quantize(state.score)),
        ("h", None if state is None else quantize(state.h)),
    )


def _rb2(facts: ProbationFacts, _policy: RollbackPolicy) -> TriggerRow:
    state = facts.cusum_throttle
    return _row(
        RollbackTrigger.RB2,
        fired=None if state is None else state.alarm,
        action=RollbackAction.ROLLBACK if facts.in_probation else RollbackAction.THROTTLE,
        scope=RollbackScope.COMPONENT,
        measured=_cusum_measured(state),
    )


def _rb3(facts: ProbationFacts, _policy: RollbackPolicy) -> TriggerRow:
    state = facts.cusum_off
    if facts.in_probation:
        return _not_applicable(RollbackTrigger.RB3, _cusum_measured(state))
    return _row(
        RollbackTrigger.RB3,
        fired=None if state is None else state.alarm,
        action=RollbackAction.OFF,
        scope=RollbackScope.COMPONENT,
        measured=_cusum_measured(state),
    )


def _rb4(facts: ProbationFacts, _policy: RollbackPolicy) -> TriggerRow:
    drawdown, limit = facts.drawdown_r, facts.drawdown_p99_r
    return _row(
        RollbackTrigger.RB4,
        fired=None if drawdown is None or limit is None else drawdown > limit,
        action=RollbackAction.ROLLBACK,
        scope=RollbackScope.COMPONENT,
        measured=(("drawdown_r", drawdown), ("drawdown_p99_r", limit)),
    )


def _rb5(facts: ProbationFacts, policy: RollbackPolicy) -> TriggerRow:
    ratio, fills = facts.cost_ratio, facts.cost_fills
    hits, entries = facts.slip_cap_hits, facts.entries
    with localcontext(LEARN_CTX):
        if ratio is None or fills is None:
            cost: bool | None = None
        else:
            cost = fills >= policy.cost_min_fills and ratio > policy.cost_ratio_max
        if hits is None or entries is None:
            slip: bool | None = None
            share: Decimal | None = None
        else:
            slip = D(hits) > policy.slip_cap_share_max * D(entries)
            share = None if entries == 0 else quantize(D(hits) / D(entries))
    return _row(
        RollbackTrigger.RB5,
        fired=_either((cost, slip)),
        action=RollbackAction.ROLLBACK,
        scope=RollbackScope.EXECUTION_CHANGES,
        measured=(
            ("cost_ratio", ratio),
            ("cost_fills", _value(fills)),
            ("slip_cap_share", share),
            ("entries", _value(entries)),
        ),
    )


def _rb6(facts: ProbationFacts, _policy: RollbackPolicy) -> TriggerRow:
    incidents = facts.scope_incidents
    return _row(
        RollbackTrigger.RB6,
        fired=None if incidents is None else incidents > 0,
        action=RollbackAction.ROLLBACK,
        scope=RollbackScope.SCOPE_PROBATION_LOOSENS,
        measured=(("scope_incidents", _value(incidents)),),
    )


def _rb7(facts: ProbationFacts, _policy: RollbackPolicy) -> TriggerRow:
    tripped = facts.p4_trip_or_latch
    return _row(
        RollbackTrigger.RB7,
        fired=tripped,
        action=RollbackAction.ROLLBACK,
        scope=RollbackScope.ALL_PROBATION_LOOSENS,
        measured=(("p4_trip_or_latch", None if tripped is None else D(int(tripped))),),
    )


def _rb8(facts: ProbationFacts, policy: RollbackPolicy) -> TriggerRow:
    lcb, n_eff, ece = facts.brier_skill_lcb, facts.brier_n_eff, facts.ece
    measured = (("brier_skill_lcb", lcb), ("brier_n_eff", n_eff), ("ece", ece))
    if facts.layer not in _CALIBRATION_LAYERS:
        return _not_applicable(RollbackTrigger.RB8, measured)
    if lcb is None or n_eff is None:
        skill: bool | None = None
    else:
        skill = n_eff >= policy.brier_min_n_eff and lcb < 0
    calibration = None if ece is None else ece > policy.ece_max
    return _row(
        RollbackTrigger.RB8,
        fired=_either((skill, calibration)),
        action=RollbackAction.REVERT,
        scope=RollbackScope.COMPONENT,
        measured=measured,
    )


def _rb9(facts: ProbationFacts, policy: RollbackPolicy) -> TriggerRow:
    trades, predicted = facts.trades_24h, facts.predicted_trades_24h
    if trades is None or predicted is None:
        return _row(
            RollbackTrigger.RB9,
            fired=None,
            action=RollbackAction.NONE,
            scope=RollbackScope.NONE,
            measured=(("trade_ratio", None), ("trades_24h", _value(trades))),
        )
    with localcontext(LEARN_CTX):
        observed = D(trades)
        ratio = quantize(observed / predicted)
        if observed > policy.freq_rollback * predicted:
            action = RollbackAction.ROLLBACK
        elif observed > policy.freq_throttle * predicted:
            action = RollbackAction.THROTTLE
        else:
            action = RollbackAction.NONE
    return _row(
        RollbackTrigger.RB9,
        fired=action is not RollbackAction.NONE,
        action=action,
        scope=RollbackScope.COMPONENT,
        measured=(("trade_ratio", ratio), ("trades_24h", observed)),
    )


def _rb10(facts: ProbationFacts, policy: RollbackPolicy) -> TriggerRow:
    trades, flagged = facts.probation_trades, facts.flagged_trades
    share = (
        None
        if trades is None or flagged is None or trades == 0
        else quantize(D(flagged) / D(trades))
    )
    measured = (("flagged_share", share), ("probation_trades", _value(trades)))
    if not facts.in_probation:
        return _not_applicable(RollbackTrigger.RB10, measured)
    with localcontext(LEARN_CTX):
        fired = (
            None
            if trades is None or flagged is None
            else D(flagged) > policy.flagged_share_max * D(trades)
        )
    return _row(
        RollbackTrigger.RB10,
        fired=fired,
        action=RollbackAction.PAUSE_CLOCK,
        scope=RollbackScope.PROBATION_CLOCK,
        measured=measured,
    )


def _major_protection(facts: MajorFacts | None) -> TriggerRow:
    protection = None if facts is None else facts.protection
    condition = None if protection is None else protection.condition
    failed = (
        None
        if condition is None or condition is MajorCondition.UNKNOWN
        else condition is MajorCondition.FAILED
    )
    return _row(
        MajorTrigger.PROTECTION_FAILURE,
        fired=failed,
        action=RollbackAction.OFF,
        scope=RollbackScope.COMPONENT,
        measured=(("protection_failure", None if failed is None else D(int(failed))),),
    )


def _major_execution(facts: MajorFacts | None, policy: MajorPolicy) -> TriggerRow:
    execution = None if facts is None else facts.execution
    window_ns = _major_duration(policy.execution_window_days, DAY_NS, positive=True)
    cutoff = None if execution is None else max(0, execution.source.observed_ns - window_ns)
    incident = None if execution is None else execution.last_incident_ns
    fired: bool | None = None
    if execution is not None and cutoff is not None:
        if incident is not None and incident >= cutoff:
            # An actual incident fires even if other parts of the window are missing.
            fired = True
        elif (
            execution.coverage is MajorCoverage.COMPLETE
            and execution.window_start_ns is not None
            and execution.window_start_ns <= cutoff
            and execution.window_end_ns == execution.source.observed_ns
        ):
            fired = False
    return _row(
        MajorTrigger.EXECUTION_INCIDENT,
        fired=fired,
        action=RollbackAction.THROTTLE,
        scope=RollbackScope.COMPONENT,
        measured=(
            ("last_incident_ns", _value(incident)),
            ("window_start_ns", _value(cutoff)),
            ("window_ns", D(window_ns)),
        ),
    )


def _major_duration_row(
    trigger: MajorTrigger, fact: MajorDurationFact | None, max_hours: Decimal
) -> TriggerRow:
    threshold_ns = _major_duration(max_hours, HOUR_NS)
    elapsed = (
        None if fact is None or fact.since_ns is None else fact.source.observed_ns - fact.since_ns
    )
    measured = (("elapsed_ns", _value(elapsed)), ("threshold_ns", D(threshold_ns)))
    if fact is not None and fact.condition is MajorCondition.NOT_APPLICABLE:
        return _not_applicable(trigger, measured)
    if fact is None or fact.condition is MajorCondition.UNKNOWN:
        fired: bool | None = None
    elif fact.condition is MajorCondition.CLEAR:
        fired = False
    else:
        fired = None if elapsed is None else elapsed >= threshold_ns
    return _row(
        trigger,
        fired=fired,
        action=RollbackAction.THROTTLE,
        scope=RollbackScope.COMPONENT,
        measured=measured,
    )


def _major_rows(facts: MajorFacts | None, policy: MajorPolicy) -> tuple[TriggerRow, ...]:
    return (
        _major_protection(facts),
        _major_execution(facts, policy),
        _major_duration_row(
            MajorTrigger.ROLE_QUORUM,
            None if facts is None else facts.quorum,
            policy.quorum_max_hours,
        ),
        _major_duration_row(
            MajorTrigger.DATA_QUALITY,
            None if facts is None else facts.data_quality,
            policy.dq_max_hours,
        ),
    )


def _targets(row: TriggerRow, facts: ProbationFacts) -> frozenset[str]:
    if row.scope is RollbackScope.COMPONENT:
        return frozenset({facts.change_ref})
    if row.scope is RollbackScope.EXECUTION_CHANGES:
        execution = set(facts.execution_changes_in_probation)
        # PLAN 5.7: RB5 raises L8 and a rollback is a TIGHTEN. An L8 TIGHTEN raises a cost
        # (PLAN L8 row), so only a change in probation that lowers a cost is its own RB5 target:
        # a LOOSEN, or a MIXED change, which PLAN 3.3 G1 counts as LOOSEN. Rolling back a cost
        # raise would lower the model while asking to raise it (ProbationFacts refuses one that
        # lists itself, and a NEUTRAL L8 change).
        if (
            facts.layer is LearnLayer.COST_MODEL
            and facts.in_probation
            and facts.direction in _LOOSENING
        ):
            execution.add(facts.change_ref)
        return frozenset(execution)
    if row.scope is RollbackScope.SCOPE_PROBATION_LOOSENS:
        return frozenset(facts.scope_probation_loosens)
    if row.scope is RollbackScope.ALL_PROBATION_LOOSENS:
        return frozenset(facts.all_probation_loosens)
    return frozenset()


PIN_SOFT: Final = frozenset({RollbackTrigger.RB2, RollbackTrigger.RB3})
"""PLAN 5.10: soft triggers a HUMAN_PIN suspends when they fire, whatever action they ask. RB9 is
soft only in its THROTTLE band; above freq_rollback it is the runaway ROLLBACK and still acts."""


def _soft(row: TriggerRow) -> bool:
    return row.trigger in PIN_SOFT or (
        row.trigger is RollbackTrigger.RB9 and row.action is RollbackAction.THROTTLE
    )


def _pinned(row: TriggerRow, facts: ProbationFacts) -> TriggerRow:
    """PLAN 5.10: under a HUMAN_PIN a FIRED soft trigger is SUSPENDED, with no action and no scope
    and its measured values kept. Every other row is unchanged: the hard triggers (RB1, RB4, RB6,
    RB7, RB9 runaway) act, and so do RB5, RB8 and RB10, which 5.10 does not name. A soft row that
    is CLEAR, MISSING or NOT_APPLICABLE keeps its status: suspension withholds an action, it never
    vouches for an absent fact."""
    if not facts.human_pin or row.status is not TriggerStatus.FIRED or not _soft(row):
        return row
    return TriggerRow(
        row.trigger, TriggerStatus.SUSPENDED, RollbackAction.NONE, RollbackScope.NONE, row.measured
    )


def rollback_triggers(
    facts: ProbationFacts,
    *,
    policy: RollbackPolicy,
    major: MajorFacts | None = None,
    major_policy: MajorPolicy | None = None,
) -> RollbackDecision:
    """The same reduction serves MINOR and MAJOR; DATA, never an applied effect.

    MINOR retains exactly its original rows. L9 requires its actual bound policy
    and appends the four MAJOR health rows. Missing MAJOR facts stay MISSING.
    """
    if type(facts) is not ProbationFacts or type(policy) is not RollbackPolicy:
        raise TypeError("rollback triggers take native ProbationFacts and RollbackPolicy")
    if facts.layer is LearnLayer.STRATEGY_VERSION:
        if type(major_policy) is not MajorPolicy:
            raise ValueError("SYS.POLICY_INCOMPLETE: original MAJOR policy required")
        if major_policy.policy_hash != policy.policy_hash:
            raise ValueError("MAJOR and rollback policies bind the same frozen policy content")
        if major is not None and (
            type(major) is not MajorFacts or major.change_ref != facts.change_ref
        ):
            raise ValueError("MAJOR facts bind the same actual component")
        additional = _major_rows(major, major_policy)
    else:
        if major is not None or major_policy is not None:
            raise ValueError("MAJOR inputs apply only to STRATEGY_VERSION")
        additional = ()
    rows = (
        tuple(
            _pinned(row, facts)
            for row in (
                _rb1(facts, policy),
                _rb2(facts, policy),
                _rb3(facts, policy),
                _rb4(facts, policy),
                _rb5(facts, policy),
                _rb6(facts, policy),
                _rb7(facts, policy),
                _rb8(facts, policy),
                _rb9(facts, policy),
                _rb10(facts, policy),
            )
        )
        + additional
    )
    rollback: set[str] = set()
    revert: set[str] = set()
    component = RollbackAction.NONE
    for row in rows:
        targets = _targets(row, facts)
        if row.action is RollbackAction.ROLLBACK:
            rollback |= targets
        elif row.action is RollbackAction.REVERT:
            revert |= targets
        if facts.change_ref in targets and SEVERITY.index(row.action) > SEVERITY.index(component):
            component = row.action
    return RollbackDecision(
        change_ref=facts.change_ref,
        policy_hash=policy.policy_hash,
        rows=rows,
        component_action=component,
        rollback_refs=tuple(sorted(rollback)),
        revert_refs=tuple(sorted(revert)),
        pause_clock=any(row.action is RollbackAction.PAUSE_CLOCK for row in rows),
        raise_cost_model=rows[4].status is TriggerStatus.FIRED,
        missing=tuple(row.trigger for row in rows if row.status is TriggerStatus.MISSING),
        suspended=tuple(row.trigger for row in rows if row.status is TriggerStatus.SUSPENDED),
    )


@dataclass(frozen=True, slots=True)
class RollbackEvent:
    """One recorded rollback of a parameter vector, identified by its content hash."""

    vector_hash: str
    at_ns: int

    def __post_init__(self) -> None:
        if type(self.vector_hash) is not str or _HASH.fullmatch(self.vector_hash) is None:
            raise ValueError("a parameter vector hash is lowercase sha256 hex")
        if type(self.at_ns) is not int or not 0 <= self.at_ns <= INT64_MAX:
            raise ValueError("rollback time is a nonnegative int64 of nanoseconds")
