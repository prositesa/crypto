"""Demotion of a MAJOR version: the deterministic table, retirement and the cooldown (L0).

"Given these facts about one version at exchange time ``now_ns``, which demotion fires, how strict
is it, is the version due for retirement, and may it be judged for promotion again?" The answer is
a pure function of its inputs: no AI episode, no persistence window, no clock (LR-27).

* ``demotion_decision`` is the table of the learning plan 5.9 ("Demotion: deterministic,
  immediate, no AI"). Each fired trigger maps to one fixed action and the strictest action wins,
  so a decision is never less strict than any trigger that fired:

  ====================== ============================================================ ========
  trigger                fires when                                                   action
  ====================== ============================================================ ========
  CUSUM_OFF              the CUSUM detector is at its OFF level                       OFF
  RB4                    the RB4 level holds                                          OFF
  PROTECTION_FAILURE     a protection failure happened                                OFF
  EXECUTION_INCIDENT     an incident lies at most ``exec_incident_window_days`` back  THROTTLE
  ROLE_QUORUM_LOST       brain plan families only: the role quorum has been lost for
                         at least ``role_quorum_max_hours``                           THROTTLE
  DATA_QUALITY_FAILURE   data quality has been failing for at least ``dq_max_hours``  THROTTLE
  ====================== ============================================================ ========

  Boundaries are exact and all on the strict side: an incident exactly 30 days old still counts
  (one nanosecond older does not); a quorum lost for exactly 72 h and a data-quality failure of
  exactly 12 h fire (one nanosecond less does not). A time that lies after ``now_ns`` (two clocks
  disagree) counts as fired: the uncertain reading takes the stricter side.
* ``retire_due``: retirement after ``max_demotions`` demotions inside ``window_days`` (3 in 90;
  ``promo.retire.*``). A demotion exactly ``window_days`` old still counts. Times that are
  unsorted, repeated or after ``now_ns`` are refused, never repaired.
* ``repromotion_allowed`` and ``evidence_rows_after``: a demoted version is judged again only
  after ``promo.cooldown_s.after_demotion`` and only on rows recorded strictly after the demotion
  (LR-27, LE13).

A missing policy value (``None``, or a value that is not a whole number in its range) is
``SYS.POLICY_INCOMPLETE``: nothing is decided on a guessed default (plan section 8, "Fail
closed"). Every time is an integer count of nanoseconds; there is no float in this module.

Owner document: the learning plan of ``.cache/learning-design/PLAN.md`` section 5.9 (Demotion)
    and task LE13; ``docs/LEARNING_RESEARCH.md`` 8.5 (LR-27, the ``promo.demote.*``,
    ``promo.retire.*`` and ``promo.cooldown_s.after_demotion`` keys).
Filled in: Phase 16 (LE13d kernel, 2026-11-12). The keys are plain parameters here; the desk that
    reads ``promo.*`` through the injected settings binds them (LE13).

Pure L0: no I/O, no clock, no randomness, no other project module.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

NS_PER_SECOND: Final = 1_000_000_000
NS_PER_HOUR: Final = 3_600 * NS_PER_SECOND
NS_PER_DAY: Final = 24 * NS_PER_HOUR

DEFAULT_EXEC_INCIDENT_WINDOW_DAYS: Final = 30
DEFAULT_ROLE_QUORUM_MAX_HOURS: Final = 72
DEFAULT_DQ_MAX_HOURS: Final = 12
"""Plan 5.9: an incident in 30 days, a quorum lost for 72 h, a data-quality failure for 12 h."""
DEFAULT_RETIRE_MAX_DEMOTIONS: Final = 3
DEFAULT_RETIRE_WINDOW_DAYS: Final = 90
"""Plan 5.9 and ``promo.retire.max_demotions`` / ``promo.retire.window_days``."""


class DemotionTrigger(StrEnum):
    """The closed set of plan 5.9, in the fixed order in which a decision lists what fired."""

    CUSUM_OFF = "CUSUM_OFF"
    RB4 = "RB4"
    PROTECTION_FAILURE = "PROTECTION_FAILURE"
    EXECUTION_INCIDENT = "EXECUTION_INCIDENT"
    ROLE_QUORUM_LOST = "ROLE_QUORUM_LOST"
    DATA_QUALITY_FAILURE = "DATA_QUALITY_FAILURE"


class DemotionAction(StrEnum):
    """What a demotion does, from the mildest to the strictest: NONE < THROTTLE < OFF.

    ``<``, ``<=``, ``>``, ``>=`` (and so ``max``, ``min``, ``sorted``) follow that strictness
    order, not the alphabetical order of the text values (where "OFF" < "THROTTLE"). Ordering an
    action against anything that is not a ``DemotionAction`` is a ``TypeError``: a bare text has
    no strictness. Equality and hashing stay those of the text value.
    """

    NONE = "NONE"
    THROTTLE = "THROTTLE"
    OFF = "OFF"

    def _rank_pair(self, other: object) -> tuple[int, int]:
        if type(other) is not DemotionAction:
            raise TypeError("a DemotionAction is ordered only against a DemotionAction")
        return _ACTION_RANK[self], _ACTION_RANK[other]

    def __lt__(self, other: str) -> bool:
        mine, theirs = self._rank_pair(other)
        return mine < theirs

    def __le__(self, other: str) -> bool:
        mine, theirs = self._rank_pair(other)
        return mine <= theirs

    def __gt__(self, other: str) -> bool:
        mine, theirs = self._rank_pair(other)
        return mine > theirs

    def __ge__(self, other: str) -> bool:
        mine, theirs = self._rank_pair(other)
        return mine >= theirs


_ACTION_RANK: Final = MappingProxyType(
    {DemotionAction.NONE: 0, DemotionAction.THROTTLE: 1, DemotionAction.OFF: 2}
)

TRIGGER_ACTION: Final = MappingProxyType(
    {
        DemotionTrigger.CUSUM_OFF: DemotionAction.OFF,
        DemotionTrigger.RB4: DemotionAction.OFF,
        DemotionTrigger.PROTECTION_FAILURE: DemotionAction.OFF,
        DemotionTrigger.EXECUTION_INCIDENT: DemotionAction.THROTTLE,
        DemotionTrigger.ROLE_QUORUM_LOST: DemotionAction.THROTTLE,
        DemotionTrigger.DATA_QUALITY_FAILURE: DemotionAction.THROTTLE,
    }
)
"""Plan 5.9: the one action of each trigger."""


class DemoteRefusal(StrEnum):
    """Why an input was refused. POLICY_INCOMPLETE is the project code ``SYS.POLICY_INCOMPLETE``."""

    POLICY_INCOMPLETE = "SYS.POLICY_INCOMPLETE"
    VALUE_INVALID = "VALUE_INVALID"
    TIMES_UNSORTED = "TIMES_UNSORTED"
    TIMES_DUPLICATE = "TIMES_DUPLICATE"
    TIME_IN_FUTURE = "TIME_IN_FUTURE"


class DemoteError(ValueError):
    """An input this module refuses; ``code`` says why and ``field`` names the input."""

    def __init__(self, code: DemoteRefusal, field: str) -> None:
        super().__init__(f"{code.value}: {field}")
        self.code = code
        self.field = field


def action_rank(action: DemotionAction) -> int:
    """0 for NONE, 1 for THROTTLE, 2 for OFF."""
    return _ACTION_RANK[action]


def strictest(actions: Sequence[DemotionAction]) -> DemotionAction:
    """The strictest of ``actions``; NONE when there is none."""
    result = DemotionAction.NONE
    for action in actions:
        if _ACTION_RANK[action] > _ACTION_RANK[result]:
            result = action
    return result


@dataclass(frozen=True, slots=True)
class DemotionPolicy:
    """The windows of the table. ``None`` is a missing key: ``SYS.POLICY_INCOMPLETE``."""

    exec_incident_window_days: int | None = DEFAULT_EXEC_INCIDENT_WINDOW_DAYS
    role_quorum_max_hours: int | None = DEFAULT_ROLE_QUORUM_MAX_HOURS
    dq_max_hours: int | None = DEFAULT_DQ_MAX_HOURS


@dataclass(frozen=True, slots=True)
class DemotionFacts:
    """What is known about one version at ``now_ns`` (all times in integer nanoseconds)."""

    cusum_off: bool
    rb4: bool
    protection_failure: bool
    exec_incident_times_ns: tuple[int, ...]
    role_quorum_lost_since_ns: int | None
    is_brain_plan_family: bool
    dq_failing_since_ns: int | None
    now_ns: int


@dataclass(frozen=True, slots=True)
class DemotionDecision:
    """The strictest action and every trigger that fired, in ``DemotionTrigger`` order."""

    action: DemotionAction
    fired: tuple[DemotionTrigger, ...]


def _policy_int(value: object, field: str, minimum: int) -> int:
    """A policy value: a whole number of at least ``minimum``, else SYS.POLICY_INCOMPLETE."""
    if type(value) is not int or value < minimum:
        raise DemoteError(DemoteRefusal.POLICY_INCOMPLETE, field)
    return value


def _time_ns(value: object, field: str) -> int:
    if type(value) is not int or value < 0:
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    return value


def _flag(value: object, field: str) -> bool:
    if type(value) is not bool:
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    return value


def _lasted_at_least(since_ns: int | None, now_ns: int, span_ns: int, field: str) -> bool:
    """Has the state that began at ``since_ns`` lasted ``span_ns`` or more (a future start: yes)?"""
    if since_ns is None:
        return False
    since = _time_ns(since_ns, field)
    return since > now_ns or now_ns - since >= span_ns


def demotion_decision(facts: DemotionFacts, policy: DemotionPolicy) -> DemotionDecision:
    """Plan 5.9: every fired trigger and the strictest of their actions, at once.

    The whole policy is read before any fact, so a missing value refuses the decision even when
    the trigger that uses it would not have fired.
    """
    window_ns = (
        _policy_int(policy.exec_incident_window_days, "exec_incident_window_days", 1) * NS_PER_DAY
    )
    quorum_ns = _policy_int(policy.role_quorum_max_hours, "role_quorum_max_hours", 1) * NS_PER_HOUR
    dq_ns = _policy_int(policy.dq_max_hours, "dq_max_hours", 1) * NS_PER_HOUR

    now_ns = _time_ns(facts.now_ns, "now_ns")
    if type(facts.exec_incident_times_ns) is not tuple:
        raise DemoteError(DemoteRefusal.VALUE_INVALID, "exec_incident_times_ns")
    incident = False
    for raw in facts.exec_incident_times_ns:
        at_ns = _time_ns(raw, "exec_incident_times_ns")
        if at_ns > now_ns or now_ns - at_ns <= window_ns:
            incident = True
    quorum = _flag(facts.is_brain_plan_family, "is_brain_plan_family") and _lasted_at_least(
        facts.role_quorum_lost_since_ns, now_ns, quorum_ns, "role_quorum_lost_since_ns"
    )
    state = {
        DemotionTrigger.CUSUM_OFF: _flag(facts.cusum_off, "cusum_off"),
        DemotionTrigger.RB4: _flag(facts.rb4, "rb4"),
        DemotionTrigger.PROTECTION_FAILURE: _flag(facts.protection_failure, "protection_failure"),
        DemotionTrigger.EXECUTION_INCIDENT: incident,
        DemotionTrigger.ROLE_QUORUM_LOST: quorum,
        DemotionTrigger.DATA_QUALITY_FAILURE: _lasted_at_least(
            facts.dq_failing_since_ns, now_ns, dq_ns, "dq_failing_since_ns"
        ),
    }
    fired = tuple(trigger for trigger in DemotionTrigger if state[trigger])
    return DemotionDecision(
        action=strictest([TRIGGER_ACTION[trigger] for trigger in fired]), fired=fired
    )


def retire_due(
    demotion_times_ns: Sequence[int],
    now_ns: int,
    max_demotions: int | None = DEFAULT_RETIRE_MAX_DEMOTIONS,
    window_days: int | None = DEFAULT_RETIRE_WINDOW_DAYS,
) -> bool:
    """True iff at least ``max_demotions`` demotions lie at most ``window_days`` before ``now_ns``.

    ``demotion_times_ns`` is the version's demotion history, strictly ascending and not after
    ``now_ns``; anything else is refused.
    """
    limit = _policy_int(max_demotions, "max_demotions", 1)
    window_ns = _policy_int(window_days, "window_days", 1) * NS_PER_DAY
    now = _time_ns(now_ns, "now_ns")
    inside = 0
    previous: int | None = None
    for raw in demotion_times_ns:
        at_ns = _time_ns(raw, "demotion_times_ns")
        if previous is not None and at_ns == previous:
            raise DemoteError(DemoteRefusal.TIMES_DUPLICATE, "demotion_times_ns")
        if previous is not None and at_ns < previous:
            raise DemoteError(DemoteRefusal.TIMES_UNSORTED, "demotion_times_ns")
        if at_ns > now:
            raise DemoteError(DemoteRefusal.TIME_IN_FUTURE, "demotion_times_ns")
        previous = at_ns
        if now - at_ns <= window_ns:
            inside += 1
    return inside >= limit


def repromotion_allowed(now_ns: int, last_demotion_ns: int | None, cooldown_s: int | None) -> bool:
    """May the version be judged for promotion again: the cooldown since its last demotion is over.

    A version that was never demoted (``None``) has no cooldown. The cooldown ends exactly
    ``cooldown_s`` seconds after the demotion (that instant is allowed, one nanosecond earlier is
    not). A demotion after ``now_ns`` is refused.
    """
    cooldown_ns = _policy_int(cooldown_s, "cooldown_s", 0) * NS_PER_SECOND
    now = _time_ns(now_ns, "now_ns")
    if last_demotion_ns is None:
        return True
    last = _time_ns(last_demotion_ns, "last_demotion_ns")
    if last > now:
        raise DemoteError(DemoteRefusal.TIME_IN_FUTURE, "last_demotion_ns")
    return now - last >= cooldown_ns


def evidence_rows_after(demotion_ns: int, row_times_ns: Sequence[int]) -> tuple[int, ...]:
    """The row times recorded strictly after the demotion, in their given order.

    A row recorded at the demotion instant itself belongs to the evidence that was demoted.
    """
    demotion = _time_ns(demotion_ns, "demotion_ns")
    return tuple(at_ns for at_ns in row_times_ns if _time_ns(at_ns, "row_times_ns") > demotion)
