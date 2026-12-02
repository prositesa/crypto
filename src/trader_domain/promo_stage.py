"""The stage ladder of a MAJOR version and its LIVE probation (L0).

"May this version move from its stage to that one, how much of its size does it get while it is on
LIVE probation, and which stage does a demotion action send it to?" Pure functions of their
inputs: no clock, no float, no I/O and no other project module.

* The closed rungs, from the lowest to the highest, are ``STAGES`` = LAB, OBSERVE, PAPER, SHADOW,
  CONTROLLED_LIVE, FULL_LIVE (the same spelling as the LR-32 register's stage set, LR 8.3 rung
  order). ``Stage`` adds RETIRED, which is not a rung: it is terminal, and a retired version
  returns only as a new version. CONTROLLED_LIVE and FULL_LIVE are the live tiers; a version on a
  live tier is in the sub-state PROBATION (m 0.5) or ACTIVE (plan 5.9, "After the forward gate").
* ``upward_move(current, target, facts)`` (INV-13, LR-26): an upward move goes to the next rung
  only; the one exception is that LAB may enter PAPER directly. Any skip is refused
  (``STAGE_SKIP``), as is a move that is not upward (``NOT_UPWARD``) and any move out of RETIRED
  (``RETIRED_TERMINAL``). A move into a live tier also needs both facts ``live_authorized`` and
  ``go_live_approved`` (M§77 GO LIVE). They are inputs the kernel never infers: ``facts`` must be
  a ``MoveFacts`` (anything else, ``None`` or a look-alike object included, is ``FACT_MISSING``
  on ``facts``) and each fact must be given as a ``bool`` (anything else, ``None`` included, is
  ``FACT_MISSING``); both are read for every move so a missing fact is never hidden by a move
  that would not need it. Every refusal that applies is listed in a fixed order; the move is
  allowed only when the list is empty. A move into a live tier starts in PROBATION. Whether the
  CONTROLLED_LIVE to FULL_LIVE gate applies (USER DEPARTURE RD-Q-29, UNDECIDED-FIRST-LIVE
  RD-Q-49) is the gate's question, not the ladder's: the ladder only says FULL_LIVE is the next
  rung of CONTROLLED_LIVE.
* ``probation_status(entered_ns, trades, now_ns, policy)``: m 0.5 (PROBATION) until BOTH at least
  ``policy.min_trades`` trades and at least ``policy.min_days`` days since entry hold, then m 1
  (ACTIVE): plan 5.9 "max(100 trades, 14 days)". Both numbers come only from the passed policy;
  a missing value or one that is not a whole number of at least 1 is ``SYS.POLICY_INCOMPLETE``
  (plan section 8, "Fail closed"). The boundaries are exact: exactly ``min_trades`` trades and
  exactly ``min_days`` days give ACTIVE, one trade or one nanosecond less gives PROBATION. An entry
  after ``now_ns`` is refused.
* ``demotion_target(current, action)`` for the LR 8.5 actions ``ONE_RUNG`` and ``PAPER`` (the
  spelling of the register's ``promo.demote.<trigger>.action`` choices). ``PAPER`` sends a stage
  above PAPER to PAPER. ``ONE_RUNG`` sends a stage to the rung just below it. ``ONE_RUNG`` from
  FULL_LIVE is reported as ``UNDECIDED_FIRST_LIVE`` with no stage (USER DEPARTURE RD-Q-29: with
  both live tiers at c = 1.00 which rung it lands on is RD-Q-49, not decided), never guessed. A
  demotion never raises a stage: a stage at or below the destination (LAB under ONE_RUNG, LAB,
  OBSERVE and PAPER under PAPER) is ``UNCHANGED``. RETIRED is ``RETIRED_TERMINAL`` with no stage.

Two readings for the integrated review (review p16 r2, stage-ladder-r2c), each pinned by one
assertion in ``tests/unit/promo/test_promo_stage.py``:

* Every promotion into a live tier re-enters PROBATION, CONTROLLED_LIVE to FULL_LIVE included
  (PLAN C8: "every promoted change, and every new version, enters PROBATION at m_state 0.5").
  Plan 5.9 names one LIVE PROBATION after the forward gate; the second probation at FULL_LIVE
  is UNDECIDED-FIRST-LIVE (RD-Q-49: whether two live tiers remain at c = 1.00, RD-Q-29), so the
  desk may still drop it when RD-Q-49 is decided.
* ``ONE_RUNG`` below PAPER follows the literal ladder: PAPER goes to OBSERVE and OBSERVE to LAB.
  LR 8.5 defines its triggers on stage books and does not fix where "one rung" lands below
  PAPER (a version that entered PAPER straight from LAB is sent to OBSERVE, a stage it never
  held); this is a reading, not a documented rule.

Owner document: the learning plan ``.cache/learning-design/PLAN.md`` 5.9 ("After the forward
    gate") and task LE13 (test "A stage skip is impossible"); ``docs/LEARNING_RESEARCH.md`` LR-26
    (8.2) and 8.5 (LR-27, USER DEPARTURE RD-Q-29).
Filled in: Phase 16 (LE13f kernel, 2026-11-12). The policy values are plain parameters here; the
    desk that reads ``promo.*`` through the injected settings binds them (LE13).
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
    "demotion_target",
    "next_rungs",
    "probation_status",
    "rung_index",
    "upward_move",
]

NS_PER_DAY: Final = 86_400 * 1_000_000_000
STAGES: Final = ("LAB", "OBSERVE", "PAPER", "SHADOW", "CONTROLLED_LIVE", "FULL_LIVE")
"""The closed rungs, lowest first (LR 8.3 rung order; the LR-32 register's stage set)."""
DEFAULT_PROBATION_MIN_TRADES: Final = 100
DEFAULT_PROBATION_MIN_DAYS: Final = 14
"""Plan 5.9 "max(100 trades, 14 days)": documentation only, never read as a fallback."""
M_PROBATION: Final = Decimal("0.5")
M_ACTIVE: Final = Decimal(1)


class Stage(StrEnum):
    """A stage a version can hold: the six rungs of ``STAGES`` and the terminal RETIRED."""

    LAB = "LAB"
    OBSERVE = "OBSERVE"
    PAPER = "PAPER"
    SHADOW = "SHADOW"
    CONTROLLED_LIVE = "CONTROLLED_LIVE"
    FULL_LIVE = "FULL_LIVE"
    RETIRED = "RETIRED"


LIVE_TIERS: Final = (Stage.CONTROLLED_LIVE, Stage.FULL_LIVE)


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
    UNDECIDED_FIRST_LIVE = "UNDECIDED_FIRST_LIVE"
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
        return value
    if type(value) is str and value in Stage.__members__ and Stage[value].value == value:
        return Stage[value]
    raise StageError(StageRefusal.VALUE_INVALID, field)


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
    """The position of a rung in ``STAGES`` (LAB 0 ... FULL_LIVE 5); RETIRED is refused."""
    checked = _stage(stage, "stage")
    if checked is Stage.RETIRED:
        raise StageError(StageRefusal.VALUE_INVALID, "stage")
    return STAGES.index(checked.value)


def next_rungs(stage: Stage | str) -> tuple[Stage, ...]:
    """The stages an upward move from ``stage`` may enter (none from FULL_LIVE or RETIRED)."""
    checked = _stage(stage, "stage")
    if checked is Stage.RETIRED:
        return ()
    index = STAGES.index(checked.value)
    allowed = [Stage(STAGES[index + 1])] if index + 1 < len(STAGES) else []
    if checked is Stage.LAB:
        allowed.append(Stage.PAPER)  # LR-26: LAB may enter PAPER directly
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
        if here is Stage.FULL_LIVE:
            return DemotionTarget(DemotionOutcome.UNDECIDED_FIRST_LIVE, None)  # RD-Q-49
        if index == 0:
            return DemotionTarget(DemotionOutcome.UNCHANGED, here)
        return DemotionTarget(DemotionOutcome.MOVED, Stage(STAGES[index - 1]))
    if index <= STAGES.index(Stage.PAPER.value):
        return DemotionTarget(DemotionOutcome.UNCHANGED, here)
    return DemotionTarget(DemotionOutcome.MOVED, Stage.PAPER)
