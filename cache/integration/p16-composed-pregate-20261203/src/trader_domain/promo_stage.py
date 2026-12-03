"""The MAJOR-version evidence ladder and its single LIVE probation (L0).

The strategy rungs are LAB, OBSERVE, PAPER, SHADOW and CONTROLLED_LIVE. The last
name is retained for the existing serialized contract; it is the one strategy LIVE
rung chosen by ONE-LIVE-RUNG-20261113. FULL_LIVE is accepted only as a legacy
spelling of that same rung and is normalized on every input. It cannot introduce
another promotion, evidence gate or probation. RETIRED remains terminal.

This ladder does not calculate an account's capital share. The automatic P4
10/25/50/100 percent account ladder and the below-1000-USD rule are independent
risk inputs (LIVE-CAPITAL-LADDER-AUTO-20261126 and
LIVE-PATH-PAPER-SHADOW-LADDER-20261201). They cannot skip a strategy's OBSERVE,
PAPER or SHADOW evidence, nor replace the user's GO LIVE authorization.

``upward_move`` permits only the next strategy rung. FIRST-LIVE-EVIDENCE-20261113,
reaffirmed on 2026-11-26 and 2026-12-01, supersedes the older LAB-to-PAPER shortcut.
Historical records remain historical; they cannot supply a missing OBSERVE cut.
Both native boolean GO LIVE facts are validated on every request, and any
entry to the single live rung requires both. A permitted live entry starts one
PROBATION. ``probation_status`` reads the passed policy without defaults: both its
trade and day floors must hold before ACTIVE. Times are integer nanoseconds.

``demotion_target`` normalizes legacy live labels before moving. ONE_RUNG from
live lands on SHADOW, and PAPER from live lands on PAPER. No demotion raises a
stage, and RETIRED has no destination. No unresolved-first-live branch remains:
the user settled RD-Q-49 before this implementation was resumed.

Pure input reducers only: no clock, I/O, float or other project module. The Core
Desk owns the persisted state and audit; these functions grant no trading authority.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final

__all__ = [
    "DEFAULT_PROBATION_MIN_DAYS",
    "DEFAULT_PROBATION_MIN_TRADES",
    "LIVE_TIERS",
    "M_ACTIVE",
    "M_PROBATION",
    "NS_PER_DAY",
    "STAGES",
    "DemotionOutcome",
    "DemotionTarget",
    "LiveSubState",
    "MoveDecision",
    "MoveFacts",
    "MoveRefusal",
    "ProbationPolicy",
    "ProbationStatus",
    "RungAction",
    "Stage",
    "StageError",
    "StageRefusal",
    "canonical_stage",
    "demotion_target",
    "next_rungs",
    "probation_status",
    "rung_index",
    "upward_move",
]

NS_PER_DAY: Final = 86_400 * 1_000_000_000
STAGES: Final = ("LAB", "OBSERVE", "PAPER", "SHADOW", "CONTROLLED_LIVE")
"""Canonical strategy rungs; account capital rungs are owned by P4."""
DEFAULT_PROBATION_MIN_TRADES: Final = 100
DEFAULT_PROBATION_MIN_DAYS: Final = 14
"""Plan 5.9 "max(100 trades, 14 days)": documentation only, never read as a fallback."""
M_PROBATION: Final = Decimal("0.5")
M_ACTIVE: Final = Decimal(1)


class Stage(StrEnum):
    """Canonical strategy stages, one legacy LIVE label and terminal RETIRED."""

    LAB = "LAB"
    OBSERVE = "OBSERVE"
    PAPER = "PAPER"
    SHADOW = "SHADOW"
    CONTROLLED_LIVE = "CONTROLLED_LIVE"
    FULL_LIVE = "FULL_LIVE"  # accepted historical label, normalized to CONTROLLED_LIVE
    RETIRED = "RETIRED"


LIVE_TIERS: Final = (Stage.CONTROLLED_LIVE, Stage.FULL_LIVE)
"""Accepted serialized LIVE labels, not two separate strategy rungs."""


class LiveSubState(StrEnum):
    """The sub-state of a version on a live tier (plan 5.9)."""

    PROBATION = "PROBATION"
    ACTIVE = "ACTIVE"


class RungAction(StrEnum):
    """The demotion actions of LR 8.5 (``promo.demote.<trigger>.action``)."""

    ONE_RUNG = "ONE_RUNG"
    PAPER = "PAPER"


class MoveRefusal(StrEnum):
    """Why an upward move is refused, in the fixed order in which a decision lists them."""

    RETIRED_TERMINAL = "RETIRED_TERMINAL"
    NOT_UPWARD = "NOT_UPWARD"
    STAGE_SKIP = "STAGE_SKIP"
    LIVE_NOT_AUTHORIZED = "LIVE_NOT_AUTHORIZED"
    GO_LIVE_NOT_APPROVED = "GO_LIVE_NOT_APPROVED"


class DemotionOutcome(StrEnum):
    """What a demotion action does to a stage."""

    MOVED = "MOVED"
    UNCHANGED = "UNCHANGED"
    UNDECIDED_FIRST_LIVE = "UNDECIDED_FIRST_LIVE"  # historical record compatibility only
    RETIRED_TERMINAL = "RETIRED_TERMINAL"


class StageRefusal(StrEnum):
    """Why an input was refused. POLICY_INCOMPLETE is the project code ``SYS.POLICY_INCOMPLETE``."""

    POLICY_INCOMPLETE = "SYS.POLICY_INCOMPLETE"
    VALUE_INVALID = "VALUE_INVALID"
    FACT_MISSING = "FACT_MISSING"
    TIME_IN_FUTURE = "TIME_IN_FUTURE"


class StageError(ValueError):
    """An input this module refuses; ``code`` says why and ``field`` names the input."""

    def __init__(self, code: StageRefusal, field: str) -> None:
        super().__init__(f"{code.value}: {field}")
        self.code = code
        self.field = field


@dataclass(frozen=True, slots=True)
class MoveFacts:
    """The GO LIVE facts (M§77). The kernel never infers them: each is a ``bool`` or refused."""

    live_authorized: bool | None
    go_live_approved: bool | None


@dataclass(frozen=True, slots=True)
class MoveDecision:
    """An upward move: allowed iff ``refusals`` is empty; ``sub_state`` on entering a live tier."""

    current: Stage
    target: Stage
    refusals: tuple[MoveRefusal, ...]
    sub_state: LiveSubState | None

    @property
    def allowed(self) -> bool:
        return not self.refusals


@dataclass(frozen=True, slots=True)
class ProbationPolicy:
    """The probation length. ``None`` is a missing key: ``SYS.POLICY_INCOMPLETE``."""

    min_trades: int | None
    min_days: int | None


@dataclass(frozen=True, slots=True)
class ProbationStatus:
    """The live sub-state and its size multiplier m."""

    sub_state: LiveSubState
    m: Decimal


@dataclass(frozen=True, slots=True)
class DemotionTarget:
    """The result of a demotion action; ``stage`` is None when no stage is decided."""

    outcome: DemotionOutcome
    stage: Stage | None


def _stage(value: object, field: str) -> Stage:
    """``value`` as a ``Stage``; a wrong spelling (``Paper``) or a non-text value is refused."""
    if type(value) is Stage:
        checked = value
    elif type(value) is str and value in Stage.__members__ and Stage[value].value == value:
        checked = Stage[value]
    else:
        raise StageError(StageRefusal.VALUE_INVALID, field)
    return Stage.CONTROLLED_LIVE if checked is Stage.FULL_LIVE else checked


def canonical_stage(value: Stage | str) -> Stage:
    """Decode a stage and normalize a legacy FULL_LIVE label to the single live rung.

    Restored records keep their historical bytes; new state derived from them uses this
    canonical value. This is label compatibility, not a stage transition or an approval.
    """
    return _stage(value, "stage")


def _action(value: object) -> RungAction:
    if type(value) is RungAction:
        return value
    if type(value) is str and value in RungAction.__members__ and RungAction[value].value == value:
        return RungAction[value]
    raise StageError(StageRefusal.VALUE_INVALID, "action")


def _fact(value: object, field: str) -> bool:
    if type(value) is not bool:
        raise StageError(StageRefusal.FACT_MISSING, field)
    return value


def _count(value: object, field: str) -> int:
    if type(value) is not int or value < 0:
        raise StageError(StageRefusal.VALUE_INVALID, field)
    return value


def _policy_int(value: object, field: str) -> int:
    if type(value) is not int or value < 1:
        raise StageError(StageRefusal.POLICY_INCOMPLETE, field)
    return value


def rung_index(stage: Stage | str) -> int:
    """The canonical rung index (LAB 0 ... CONTROLLED_LIVE 4); RETIRED is refused."""
    checked = _stage(stage, "stage")
    if checked is Stage.RETIRED:
        raise StageError(StageRefusal.VALUE_INVALID, "stage")
    return STAGES.index(checked.value)


def next_rungs(stage: Stage | str) -> tuple[Stage, ...]:
    """Next canonical stages; neither LIVE spelling nor RETIRED has an upward move."""
    checked = _stage(stage, "stage")
    if checked is Stage.RETIRED:
        return ()
    index = STAGES.index(checked.value)
    allowed = [Stage(STAGES[index + 1])] if index + 1 < len(STAGES) else []
    return tuple(allowed)


def upward_move(current: Stage | str, target: Stage | str, facts: MoveFacts) -> MoveDecision:
    """INV-13 / LR-26: may a version at ``current`` move up to ``target``?"""
    here = _stage(current, "current")
    there = _stage(target, "target")
    if type(facts) is not MoveFacts:
        raise StageError(StageRefusal.FACT_MISSING, "facts")
    authorized = _fact(facts.live_authorized, "live_authorized")
    approved = _fact(facts.go_live_approved, "go_live_approved")
    refusals: list[MoveRefusal] = []
    if here is Stage.RETIRED:
        refusals.append(MoveRefusal.RETIRED_TERMINAL)
    elif there is Stage.RETIRED or rung_index(there) <= rung_index(here):
        refusals.append(MoveRefusal.NOT_UPWARD)
    else:
        if there not in next_rungs(here):
            refusals.append(MoveRefusal.STAGE_SKIP)
        if there in LIVE_TIERS:
            if not authorized:
                refusals.append(MoveRefusal.LIVE_NOT_AUTHORIZED)
            if not approved:
                refusals.append(MoveRefusal.GO_LIVE_NOT_APPROVED)
    sub_state = LiveSubState.PROBATION if not refusals and there in LIVE_TIERS else None
    return MoveDecision(current=here, target=there, refusals=tuple(refusals), sub_state=sub_state)


def probation_status(
    entered_ns: int, trades: int, now_ns: int, policy: ProbationPolicy
) -> ProbationStatus:
    """Plan 5.9: PROBATION (m 0.5) until both the trade and the day minimum hold, then ACTIVE.

    The whole policy is read first, so a missing value refuses even a status it would not decide.
    """
    min_trades = _policy_int(policy.min_trades, "min_trades")
    span_ns = _policy_int(policy.min_days, "min_days") * NS_PER_DAY
    entered = _count(entered_ns, "entered_ns")
    now = _count(now_ns, "now_ns")
    done = _count(trades, "trades")
    if entered > now:
        raise StageError(StageRefusal.TIME_IN_FUTURE, "entered_ns")
    if done >= min_trades and now - entered >= span_ns:
        return ProbationStatus(LiveSubState.ACTIVE, M_ACTIVE)
    return ProbationStatus(LiveSubState.PROBATION, M_PROBATION)


def demotion_target(current: Stage | str, action: RungAction | str) -> DemotionTarget:
    """LR 8.5: the stage a demotion ``action`` sends a version at ``current`` to."""
    here = _stage(current, "current")
    chosen = _action(action)
    if here is Stage.RETIRED:
        return DemotionTarget(DemotionOutcome.RETIRED_TERMINAL, None)
    index = STAGES.index(here.value)
    if chosen is RungAction.ONE_RUNG:
        if index == 0:
            return DemotionTarget(DemotionOutcome.UNCHANGED, here)
        return DemotionTarget(DemotionOutcome.MOVED, Stage(STAGES[index - 1]))
    if index <= STAGES.index(Stage.PAPER.value):
        return DemotionTarget(DemotionOutcome.UNCHANGED, here)
    return DemotionTarget(DemotionOutcome.MOVED, Stage.PAPER)
