"""When a lineage's bounded Lab re-tune is due: a pure predicate over UTC nanosecond integers.

Owner document: .cache/learning-design/PLAN.md, task LE12 "Lab bridge", line "Schedule" ("a weekly
    bounded re-tune per lineage (Sunday 01:00 UTC) when at least 100 new trades or 30 days have
    passed, or at once on a THROTTLE"), and its config row ``lab.retune.interval_days`` 7,
    ``lab.retune.min_new_trades`` 100.
Filled in: Phase 15 (LE12).

This module is DATA and arithmetic only (``trader_domain``, L0). It never reads a clock: the caller
passes the instant ``at_ns`` it took from its own injected ``Clock``. It starts nothing, stores
nothing and grants nothing; a ``due`` answer is a fact about the calendar and two counters, never
permission to run a study, to write a ledger or to activate a result.

The rule, as this module reads the plan line:

* A THROTTLE makes the re-tune due at once, at any instant, whatever the slot and the counters say.
* Otherwise the calendar is a grid of slots: every ``interval_days`` days, on ``slot_weekday`` at
  ``slot_hour``:00:00 UTC. The latest slot at or before ``at_ns`` is OPEN while no run happened at
  or after its start (``last_run_ns`` is ``None`` or earlier than the slot start). A run at any
  instant, a THROTTLE run included, uses up the slot it falls in: nothing more is due on the
  calendar until the next slot starts.
* The conditions are checked AT THE SLOT START, as the plan line reads ("Sunday 01:00 UTC when at
  least 100 new trades or 30 days have passed"): an open slot is due only when
  ``new_trades >= min_new_trades`` (reason TRADES, which wins when both clauses hold) or at least
  ``quiet_days`` full days lie between ``last_run_ns`` and the slot start (QUIET_DAYS). The caller
  passes ``new_trades`` as counted at the slot start (trades closed after ``last_run_ns`` and at or
  before the slot start), never a later count. A condition that first becomes true after the slot
  start (the 100th trade on Wednesday, the 30th day on Thursday) does not make that slot due; it
  waits for the next slot. The cadence is the Sunday 01:00 slot, not "whenever the conditions are
  met".

Decisions the plan leaves open, and what this module does until the plan's owner decides:

1. The never-run case (``last_run_ns is None``). "30 days have passed" has no start instant when
   a lineage was never re-tuned, and this module invents none (not the epoch, not a creation
   time it was not given). So for a never-run lineage only the trades clause can make an open slot
   due; with fewer than ``min_new_trades`` the answer is NOT_ENOUGH however old the lineage is.
2. A missed slot stays open (catch-up): the plan names the slot's start, not a window that closes.
   A re-tune that could not run on Sunday 01:00 is still due on Monday, once, for that same slot,
   judged with the facts at that slot's start (the quiet days up to the slot start, the trades
   counted at the slot start), never with facts that became true after it.
3. ``interval_days`` must be a whole number of weeks, because the slot is a weekday; the grid is
   anchored at the first ``slot_weekday`` ``slot_hour`` on or after 1970-01-01T00:00:00Z.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from trader_domain.clock import NS_PER_S, SECONDS_PER_DAY

DAYS_PER_WEEK: Final = 7
HOURS_PER_DAY: Final = 24
NS_PER_HOUR: Final = 3_600 * NS_PER_S
NS_PER_DAY: Final = SECONDS_PER_DAY * NS_PER_S
# ``datetime.weekday()`` numbering: Monday is 0, Sunday is 6.
SUNDAY: Final = 6
# 1970-01-01 was a Thursday.
_EPOCH_WEEKDAY: Final = 3
# 9999-12-31T23:59:59.999999999Z, the last instant ``clock.utc_datetime_from_ns`` can express.
MAX_TS_UTC_NS: Final = 253_402_300_800 * NS_PER_S - 1
MAX_INTERVAL_DAYS: Final = 364
MAX_QUIET_DAYS: Final = 3_650
MAX_MIN_NEW_TRADES: Final = 1_000_000
MAX_NEW_TRADES: Final = 1_000_000_000_000


def _require_int(name: str, value: object, low: int, high: int) -> int:
    """Return ``value`` when it is exactly an ``int`` (a ``bool`` is refused) in ``low..high``."""
    if type(value) is not int:
        raise TypeError(f"{name} must be an int, not {type(value).__name__}")
    if not low <= value <= high:
        raise ValueError(f"{name} must be in {low}..{high}")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneSchedulePolicy:
    """The schedule numbers of LE12. The defaults are the plan's values."""

    interval_days: int = 7
    min_new_trades: int = 100
    quiet_days: int = 30
    slot_weekday: int = SUNDAY
    slot_hour: int = 1

    def __post_init__(self) -> None:
        _require_int("interval_days", self.interval_days, DAYS_PER_WEEK, MAX_INTERVAL_DAYS)
        if self.interval_days % DAYS_PER_WEEK != 0:
            raise ValueError("interval_days must be a whole number of weeks")
        _require_int("min_new_trades", self.min_new_trades, 1, MAX_MIN_NEW_TRADES)
        _require_int("quiet_days", self.quiet_days, 1, MAX_QUIET_DAYS)
        _require_int("slot_weekday", self.slot_weekday, 0, DAYS_PER_WEEK - 1)
        _require_int("slot_hour", self.slot_hour, 0, HOURS_PER_DAY - 1)

    @property
    def first_slot_ns(self) -> int:
        """The first slot start on or after 1970-01-01T00:00:00Z."""
        days = (self.slot_weekday - _EPOCH_WEEKDAY) % DAYS_PER_WEEK
        return days * NS_PER_DAY + self.slot_hour * NS_PER_HOUR

    @property
    def interval_ns(self) -> int:
        """The distance between two slot starts."""
        return self.interval_days * NS_PER_DAY


class RetuneReason(StrEnum):
    """Why a re-tune is, or is not, due. The first three are due; the last three are not."""

    THROTTLE = "THROTTLE"
    TRADES = "TRADES"
    QUIET_DAYS = "QUIET_DAYS"
    NOT_SLOT = "NOT_SLOT"
    SLOT_ALREADY_RUN = "SLOT_ALREADY_RUN"
    NOT_ENOUGH = "NOT_ENOUGH"


DUE_REASONS: Final = frozenset(
    {RetuneReason.THROTTLE, RetuneReason.TRADES, RetuneReason.QUIET_DAYS}
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneDue:
    """The answer of ``retune_due``.

    ``slot_start_ns`` is the latest slot start at or before the asked instant, or ``None`` when
    the instant is before the first slot of the grid (reason NOT_SLOT, or a THROTTLE there).
    """

    due: bool
    reason: RetuneReason
    slot_start_ns: int | None

    def __post_init__(self) -> None:
        if type(self.due) is not bool:
            raise TypeError("due must be a bool")
        if type(self.reason) is not RetuneReason:
            raise TypeError("reason must be a RetuneReason")
        if self.due != (self.reason in DUE_REASONS):
            raise ValueError("due does not match the reason")
        if self.slot_start_ns is None:
            if self.reason not in {RetuneReason.THROTTLE, RetuneReason.NOT_SLOT}:
                raise ValueError("only THROTTLE and NOT_SLOT can have no slot")
        else:
            _require_int("slot_start_ns", self.slot_start_ns, 0, MAX_TS_UTC_NS)
            if self.reason is RetuneReason.NOT_SLOT:
                raise ValueError("NOT_SLOT has no slot")


def _require_policy(policy: object) -> RetuneSchedulePolicy:
    if type(policy) is not RetuneSchedulePolicy:
        raise TypeError("policy must be a RetuneSchedulePolicy")
    return policy


def _slot_or_none(at_ns: int, policy: RetuneSchedulePolicy) -> int | None:
    first = policy.first_slot_ns
    if at_ns < first:
        return None
    return first + (at_ns - first) // policy.interval_ns * policy.interval_ns


def latest_slot_ns(at_ns: int, policy: RetuneSchedulePolicy) -> int:
    """The most recent slot start at or before ``at_ns`` (Sunday 01:00:00 UTC by default).

    Raises:
        TypeError: ``at_ns`` is not exactly an ``int`` or ``policy`` is not the policy class.
        ValueError: ``at_ns`` is negative, beyond year 9999, or before the first slot of the grid.
    """
    _require_policy(policy)
    _require_int("at_ns", at_ns, 0, MAX_TS_UTC_NS)
    slot = _slot_or_none(at_ns, policy)
    if slot is None:
        raise ValueError("at_ns is before the first slot of the grid")
    return slot


def _open_slot_reason(
    slot_ns: int, last_run_ns: int | None, new_trades: int, policy: RetuneSchedulePolicy
) -> RetuneReason:
    """The reason for an OPEN slot, judged at its start: trades first, then quiet days."""
    if new_trades >= policy.min_new_trades:
        return RetuneReason.TRADES
    # Open decision 1 of the module docstring: a never-run lineage has no quiet-days start.
    # The quiet days are counted up to the slot start, never up to ``at_ns``.
    if last_run_ns is not None and slot_ns - last_run_ns >= policy.quiet_days * NS_PER_DAY:
        return RetuneReason.QUIET_DAYS
    return RetuneReason.NOT_ENOUGH


def retune_due(
    *,
    at_ns: int,
    last_run_ns: int | None,
    new_trades: int,
    throttle: bool,
    policy: RetuneSchedulePolicy,
) -> RetuneDue:
    """Is the lineage's re-tune due at ``at_ns``? See the module docstring for the rule.

    ``last_run_ns`` is the instant of the lineage's last re-tune (``None``: never run) and
    ``new_trades`` the number of its trades closed after it and at or before the latest slot
    start (the count at the slot start; a THROTTLE does not need it).

    Raises:
        TypeError: a number is not exactly an ``int`` (a ``bool`` is refused), ``throttle`` is
            not exactly a ``bool``, or ``policy`` is not the policy class.
        ValueError: a negative or out-of-range instant, negative trades, or ``at_ns`` earlier
            than ``last_run_ns``.
    """
    _require_policy(policy)
    _require_int("at_ns", at_ns, 0, MAX_TS_UTC_NS)
    if last_run_ns is not None:
        _require_int("last_run_ns", last_run_ns, 0, MAX_TS_UTC_NS)
        if at_ns < last_run_ns:
            raise ValueError("at_ns is earlier than last_run_ns")
    _require_int("new_trades", new_trades, 0, MAX_NEW_TRADES)
    if type(throttle) is not bool:
        raise TypeError("throttle must be a bool")

    slot = _slot_or_none(at_ns, policy)
    if throttle:
        reason = RetuneReason.THROTTLE
    elif slot is None:
        reason = RetuneReason.NOT_SLOT
    elif last_run_ns is not None and last_run_ns >= slot:
        reason = RetuneReason.SLOT_ALREADY_RUN
    else:
        reason = _open_slot_reason(slot, last_run_ns, new_trades, policy)
    return RetuneDue(due=reason in DUE_REASONS, reason=reason, slot_start_ns=slot)
