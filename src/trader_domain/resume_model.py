"""Pure restart-resume, arming and plan-gap contracts (Phase 19 FN25).

Owner document: .cache/p17-design/PLAN.md section 3 C1 (the resume predicate), C9 (UPDATE_HOLD
    leaves through the same predicate) and task FN25 (S13 gap rules, S14 resume, CRASH_LOOP).

Every required fact is supplied by its producer. Missing evidence blocks resumption;
no outage-length bound is invented and >10 crashes in one hour is HUMAN-only ENGINE_FAULT.
Each pending HUMAN-only stop is named in the decision, so WAITING_FOR_YOU shows its reason.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from trader_domain.guard_wire import HumanResumeKind

ARMING_MAX_GAP_S: Final = 120
PLAN_MAX_GAP_S: Final = 900
CRASH_LOOP_LIMIT: Final = 10


class ResumeBlock(StrEnum):
    RECONCILIATION = "RECONCILIATION"
    PROTECTION = "PROTECTION"
    CLOCK = "CLOCK"
    QUICK_CHECK = "QUICK_CHECK"
    EMERGENCY_JOURNAL = "EMERGENCY_JOURNAL"
    LIMIT_SET = "LIMIT_SET"
    ACCOUNT = "ACCOUNT"
    KEY = "KEY"
    HUMAN_TRIP = "HUMAN_TRIP"
    CRASH_LOOP = "CRASH_LOOP"


_FACTS: Final = (
    (ResumeBlock.RECONCILIATION, "reconciliation_clean"),
    (ResumeBlock.PROTECTION, "positions_verified"),
    (ResumeBlock.CLOCK, "clock_usable"),
    (ResumeBlock.QUICK_CHECK, "quick_check_ok"),
    (ResumeBlock.EMERGENCY_JOURNAL, "emergency_journal_merged"),
    (ResumeBlock.LIMIT_SET, "same_limit_set"),
    (ResumeBlock.ACCOUNT, "same_account"),
    (ResumeBlock.KEY, "same_key"),
)


def _bool(value: object, what: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{what} must be a native bool")
    return value


def _nonnegative(value: object, what: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{what} must be a non-negative native integer")
    return value


def _human_kinds(value: object, container: type[object], what: str) -> None:
    if (
        type(value) is not container
        or not isinstance(value, frozenset | tuple)
        or any(type(kind) is not HumanResumeKind for kind in value)
    ):
        raise TypeError(f"{what} must be a {container.__name__} of HumanResumeKind rows")


@dataclass(frozen=True, slots=True)
class ResumeFacts:
    """The C1 predicate inputs; human_trips holds every HUMAN-only stop still pending."""

    reconciliation_clean: bool = False
    positions_verified: bool = False
    clock_usable: bool = False
    quick_check_ok: bool = False
    emergency_journal_merged: bool = False
    same_limit_set: bool = False
    same_account: bool = False
    same_key: bool = False
    human_trips: frozenset[HumanResumeKind] = frozenset()
    crashes_in_hour: int = 0

    def __post_init__(self) -> None:
        for _, field in _FACTS:
            _bool(getattr(self, field), field)
        _human_kinds(self.human_trips, frozenset, "human_trips")
        _nonnegative(self.crashes_in_hour, "crashes_in_hour")


@dataclass(frozen=True, slots=True)
class ResumeDecision:
    """allowed resumes LIVE; otherwise WAITING_FOR_YOU with every reason, urgent."""

    allowed: bool
    reasons: tuple[ResumeBlock, ...]
    urgent: bool
    human_trips: tuple[HumanResumeKind, ...] = ()

    def __post_init__(self) -> None:
        _bool(self.allowed, "allowed")
        _bool(self.urgent, "urgent")
        if type(self.reasons) is not tuple or any(
            type(reason) is not ResumeBlock for reason in self.reasons
        ):
            raise TypeError("reasons must be a tuple of ResumeBlock rows")
        if len(set(self.reasons)) != len(self.reasons):
            raise ValueError("reasons must not repeat")
        _human_kinds(self.human_trips, tuple, "human_trips")
        if self.human_trips != tuple(kind for kind in HumanResumeKind if kind in self.human_trips):
            raise ValueError("human_trips must be unique and in HumanResumeKind order")
        if (ResumeBlock.HUMAN_TRIP in self.reasons) != bool(self.human_trips):
            raise ValueError("HUMAN_TRIP and human_trips are inconsistent")
        if self.allowed == bool(self.reasons):
            raise ValueError("allowed and reasons are inconsistent")
        if self.allowed == self.urgent:
            raise ValueError("allowed and urgent are inconsistent")


def evaluate_resume(facts: ResumeFacts) -> ResumeDecision:
    """Apply the full S14 predicate; no time gap or unknown evidence is waived."""
    reasons: list[ResumeBlock] = []
    if facts.crashes_in_hour > CRASH_LOOP_LIMIT:
        reasons.append(ResumeBlock.CRASH_LOOP)
    for block, field in _FACTS:
        if not getattr(facts, field):
            reasons.append(block)
    pending = tuple(kind for kind in HumanResumeKind if kind in facts.human_trips)
    if pending:
        reasons.append(ResumeBlock.HUMAN_TRIP)
    return ResumeDecision(
        allowed=not reasons, reasons=tuple(reasons), urgent=bool(reasons), human_trips=pending
    )


class ArmingDecision(StrEnum):
    KEEP = "KEEP"
    DISARMED_AFTER_GAP = "DISARMED_AFTER_GAP"


def evaluate_arming(gap_s: int) -> ArmingDecision:
    """An arming survives only a gap <= 120 seconds."""
    _nonnegative(gap_s, "gap_s")
    return ArmingDecision.KEEP if gap_s <= ARMING_MAX_GAP_S else ArmingDecision.DISARMED_AFTER_GAP


class InvalidationState(StrEnum):
    NOT_CROSSED = "NOT_CROSSED"
    CROSSED = "CROSSED"
    UNKNOWN = "UNKNOWN"


class PlanGapDecision(StrEnum):
    RELOADABLE = "RELOADABLE"
    INVALIDATED_IN_GAP = "INVALIDATED_IN_GAP"


def evaluate_plan_gap(gap_s: int, invalidation: InvalidationState) -> PlanGapDecision:
    """Reload only a short gap with a proven non-crossed invalidation."""
    _nonnegative(gap_s, "gap_s")
    if type(invalidation) is not InvalidationState:
        raise TypeError("invalidation must be an InvalidationState")
    if gap_s <= PLAN_MAX_GAP_S and invalidation is InvalidationState.NOT_CROSSED:
        return PlanGapDecision.RELOADABLE
    return PlanGapDecision.INVALIDATED_IN_GAP


def fresh_transition(*, previous: bool, current: bool) -> bool:
    """Only a new false→true transition can fire a reloaded plan after S11."""
    _bool(previous, "previous")
    _bool(current, "current")
    return not previous and current
