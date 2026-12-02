"""LE12 re-tune schedule predicate (.cache/learning-design/PLAN.md, LE12 line "Schedule").

Every instant is a fixed literal built from a known UTC date; no clock is read and nothing sleeps.
Each boundary control shows the adjacent value that gives the other answer.
"""

from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime

import pytest

from trader_domain.clock import NS_PER_S, ns_from_utc_datetime, utc_datetime_from_ns
from trader_domain.lab_retune_schedule import (
    DUE_REASONS,
    MAX_TS_UTC_NS,
    NS_PER_DAY,
    NS_PER_HOUR,
    SUNDAY,
    RetuneDue,
    RetuneReason,
    RetuneSchedulePolicy,
    latest_slot_ns,
    retune_due,
)

POLICY = RetuneSchedulePolicy()
WEEK_NS = 7 * NS_PER_DAY
# 2026-01-01T00:00:00Z, a Thursday (the same literal as tests/unit/domain/test_clock.py).
EPOCH_2026_NS = 1_767_225_600 * NS_PER_S
# 2026-01-04T01:00:00Z, the first Sunday 01:00 UTC of 2026.
SLOT_NS = 1_767_488_400 * NS_PER_S
NEXT_SLOT_NS = SLOT_NS + WEEK_NS
# 2026-01-07T12:00:00Z, a Wednesday inside the week of SLOT_NS.
WEDNESDAY_NS = SLOT_NS + 3 * NS_PER_DAY + 11 * NS_PER_HOUR
# 2025-12-30T09:00:00Z, a Tuesday before SLOT_NS (a run in the previous slot's week).
EARLIER_RUN_NS = SLOT_NS - 4 * NS_PER_DAY - 16 * NS_PER_HOUR


def _due(
    at_ns: int,
    last_run_ns: int | None,
    new_trades: int,
    *,
    throttle: bool = False,
    policy: RetuneSchedulePolicy = POLICY,
) -> RetuneDue:
    return retune_due(
        at_ns=at_ns,
        last_run_ns=last_run_ns,
        new_trades=new_trades,
        throttle=throttle,
        policy=policy,
    )


def test_the_literal_instants_are_the_utc_dates_they_claim() -> None:
    assert utc_datetime_from_ns(EPOCH_2026_NS) == datetime(2026, 1, 1, tzinfo=UTC)
    slot = utc_datetime_from_ns(SLOT_NS)
    assert slot == datetime(2026, 1, 4, 1, tzinfo=UTC)
    assert slot.weekday() == SUNDAY
    assert utc_datetime_from_ns(WEDNESDAY_NS) == datetime(2026, 1, 7, 12, tzinfo=UTC)
    assert utc_datetime_from_ns(EARLIER_RUN_NS) == datetime(2025, 12, 30, 9, tzinfo=UTC)
    assert SLOT_NS - 3 * NS_PER_DAY - NS_PER_HOUR == EPOCH_2026_NS


def test_the_policy_defaults_equal_the_plan_values() -> None:
    # PLAN.md config row: lab.retune.interval_days 7, lab.retune.min_new_trades 100;
    # LE12 "Schedule": Sunday 01:00 UTC, 100 new trades or 30 days.
    default = RetuneSchedulePolicy()
    assert default == RetuneSchedulePolicy(
        interval_days=7, min_new_trades=100, quiet_days=30, slot_weekday=6, slot_hour=1
    )
    assert (POLICY.interval_days, POLICY.min_new_trades, POLICY.quiet_days) == (7, 100, 30)
    assert (POLICY.slot_weekday, POLICY.slot_hour) == (SUNDAY, 1)
    assert replace(POLICY, min_new_trades=101) != POLICY
    assert POLICY.interval_ns == WEEK_NS
    # 1970-01-04T01:00:00Z, the first Sunday 01:00 after the epoch.
    assert POLICY.first_slot_ns == 3 * NS_PER_DAY + NS_PER_HOUR
    assert utc_datetime_from_ns(POLICY.first_slot_ns) == datetime(1970, 1, 4, 1, tzinfo=UTC)


def test_the_policy_and_the_answer_are_frozen() -> None:
    with pytest.raises(FrozenInstanceError):
        POLICY.min_new_trades = 1  # type: ignore[misc]
    answer = _due(SLOT_NS, None, 100)
    with pytest.raises(FrozenInstanceError):
        answer.due = False  # type: ignore[misc]


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("interval_days", 0, ValueError),
        ("interval_days", 6, ValueError),
        ("interval_days", 8, ValueError),
        ("interval_days", 371, ValueError),
        ("interval_days", True, TypeError),
        ("interval_days", 7.0, TypeError),
        ("min_new_trades", 0, ValueError),
        ("min_new_trades", -1, ValueError),
        ("min_new_trades", 1_000_001, ValueError),
        ("min_new_trades", True, TypeError),
        ("quiet_days", 0, ValueError),
        ("quiet_days", 3_651, ValueError),
        ("quiet_days", "30", TypeError),
        ("slot_weekday", -1, ValueError),
        ("slot_weekday", 7, ValueError),
        ("slot_weekday", False, TypeError),
        ("slot_hour", -1, ValueError),
        ("slot_hour", 24, ValueError),
        ("slot_hour", True, TypeError),
    ],
)
def test_the_policy_refuses_a_value_outside_its_domain(
    field: str, value: object, error: type[Exception]
) -> None:
    with pytest.raises(error):
        RetuneSchedulePolicy(**{field: value})  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("interval_days", 7),
        ("interval_days", 14),
        ("interval_days", 364),
        ("min_new_trades", 1),
        ("min_new_trades", 1_000_000),
        ("quiet_days", 1),
        ("quiet_days", 3_650),
        ("slot_weekday", 0),
        ("slot_weekday", 6),
        ("slot_hour", 0),
        ("slot_hour", 23),
    ],
)
def test_the_policy_accepts_the_edges_of_its_domain(field: str, value: int) -> None:
    assert getattr(RetuneSchedulePolicy(**{field: value}), field) == value


@pytest.mark.parametrize(
    ("at_ns", "expected"),
    [
        (SLOT_NS, SLOT_NS),
        (SLOT_NS + 1, SLOT_NS),
        (WEDNESDAY_NS, SLOT_NS),
        (NEXT_SLOT_NS - 1, SLOT_NS),
        (NEXT_SLOT_NS, NEXT_SLOT_NS),
        (SLOT_NS - 1, SLOT_NS - WEEK_NS),
        (EPOCH_2026_NS, SLOT_NS - WEEK_NS),
        # Sunday 00:59:59.999999999 belongs to the previous week's slot.
        (SLOT_NS - NS_PER_HOUR, SLOT_NS - WEEK_NS),
    ],
)
def test_latest_slot_is_the_most_recent_sunday_0100_utc(at_ns: int, expected: int) -> None:
    slot = latest_slot_ns(at_ns, POLICY)
    assert slot == expected
    moment = utc_datetime_from_ns(slot)
    assert (moment.weekday(), moment.hour, moment.minute, moment.second) == (SUNDAY, 1, 0, 0)
    assert slot % NS_PER_S == 0
    assert slot <= at_ns < slot + WEEK_NS


def test_latest_slot_agrees_with_calendar_dates_across_a_year_and_a_leap_day() -> None:
    # 2028-02-29 is a Tuesday; the Sunday before it is 2028-02-27.
    leap_day = ns_from_utc_datetime(datetime(2028, 2, 29, 23, 59, 59, tzinfo=UTC))
    assert utc_datetime_from_ns(latest_slot_ns(leap_day, POLICY)) == datetime(
        2028, 2, 27, 1, tzinfo=UTC
    )
    # 2027-01-01 is a Friday; its slot is in the previous year.
    new_year = ns_from_utc_datetime(datetime(2027, 1, 1, tzinfo=UTC))
    assert utc_datetime_from_ns(latest_slot_ns(new_year, POLICY)) == datetime(
        2026, 12, 27, 1, tzinfo=UTC
    )


def test_latest_slot_follows_the_policy_weekday_hour_and_interval() -> None:
    wednesday_15 = RetuneSchedulePolicy(slot_weekday=2, slot_hour=15)
    # 2026-01-07T15:00:00Z is a Wednesday; WEDNESDAY_NS is three hours before it.
    assert utc_datetime_from_ns(latest_slot_ns(WEDNESDAY_NS, wednesday_15)) == datetime(
        2025, 12, 31, 15, tzinfo=UTC
    )
    assert utc_datetime_from_ns(
        latest_slot_ns(WEDNESDAY_NS + 3 * NS_PER_HOUR, wednesday_15)
    ) == datetime(2026, 1, 7, 15, tzinfo=UTC)
    fortnight = RetuneSchedulePolicy(interval_days=14)
    first = latest_slot_ns(SLOT_NS, fortnight)
    assert utc_datetime_from_ns(first).weekday() == SUNDAY
    assert latest_slot_ns(first + 2 * WEEK_NS - 1, fortnight) == first
    assert latest_slot_ns(first + 2 * WEEK_NS, fortnight) == first + 2 * WEEK_NS


def test_latest_slot_refusals() -> None:
    # Inclusive UTC end: 9999-12-31T23:59:59.999999999Z, followed by the first invalid instant.
    assert MAX_TS_UTC_NS == 253_402_300_799_999_999_999
    first = POLICY.first_slot_ns
    assert latest_slot_ns(first, POLICY) == first
    with pytest.raises(ValueError, match="before the first slot"):
        latest_slot_ns(first - 1, POLICY)
    with pytest.raises(ValueError, match="at_ns"):
        latest_slot_ns(-1, POLICY)
    assert latest_slot_ns(253_402_300_799_999_999_999, POLICY) <= 253_402_300_799_999_999_999
    with pytest.raises(ValueError, match="at_ns"):
        latest_slot_ns(253_402_300_800_000_000_000, POLICY)
    with pytest.raises(TypeError):
        latest_slot_ns(at_ns=True, policy=POLICY)
    with pytest.raises(TypeError):
        latest_slot_ns(float(SLOT_NS), POLICY)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        latest_slot_ns(SLOT_NS, None)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("at_ns", "last_run_ns", "new_trades"),
    [
        (WEDNESDAY_NS, None, 0),
        # the slot of this week was already run, and nothing else is due
        (WEDNESDAY_NS, SLOT_NS + 5, 0),
        (SLOT_NS - 1, EARLIER_RUN_NS, 0),
        # before the first slot of the grid
        (0, None, 0),
        (WEDNESDAY_NS, WEDNESDAY_NS, 0),
    ],
)
def test_a_throttle_is_due_at_once_at_any_instant(
    at_ns: int, last_run_ns: int | None, new_trades: int
) -> None:
    answer = _due(at_ns, last_run_ns, new_trades, throttle=True)
    assert (answer.due, answer.reason) == (True, RetuneReason.THROTTLE)
    # the adjacent value: the same inputs without the THROTTLE are not due
    calm = _due(at_ns, last_run_ns, new_trades)
    assert calm.due is False
    assert calm.reason is not RetuneReason.THROTTLE
    assert calm.slot_start_ns == answer.slot_start_ns


def test_sunday_0100_with_100_new_trades_is_due_and_99_is_not() -> None:
    answer = _due(SLOT_NS, EARLIER_RUN_NS, 100)
    assert answer == RetuneDue(due=True, reason=RetuneReason.TRADES, slot_start_ns=SLOT_NS)
    short = _due(SLOT_NS, EARLIER_RUN_NS, 99)
    assert short == RetuneDue(due=False, reason=RetuneReason.NOT_ENOUGH, slot_start_ns=SLOT_NS)


def test_one_ns_before_the_slot_the_previous_slot_decides() -> None:
    # The run at EARLIER_RUN_NS is inside the previous slot's week: one ns before Sunday 01:00
    # that slot is already used, and at Sunday 01:00 exactly the new slot is open.
    before = _due(SLOT_NS - 1, EARLIER_RUN_NS, 100)
    assert before == RetuneDue(
        due=False, reason=RetuneReason.SLOT_ALREADY_RUN, slot_start_ns=SLOT_NS - WEEK_NS
    )
    assert _due(SLOT_NS, EARLIER_RUN_NS, 100).due is True


def test_99_trades_and_29_days_is_not_due_and_30_days_with_no_trade_is_due() -> None:
    # The quiet days are counted up to the slot start, Sunday 2026-02-01T01:00Z.
    slot = SLOT_NS + 4 * WEEK_NS
    assert utc_datetime_from_ns(slot) == datetime(2026, 2, 1, 1, tzinfo=UTC)
    run_30 = slot - 30 * NS_PER_DAY
    assert utc_datetime_from_ns(run_30) == datetime(2026, 1, 2, 1, tzinfo=UTC)
    assert latest_slot_ns(run_30, POLICY) < slot
    assert _due(slot, run_30, 0) == RetuneDue(
        due=True, reason=RetuneReason.QUIET_DAYS, slot_start_ns=slot
    )
    # one ns short of 30 days at the slot start: not due even with 99 trades
    assert _due(slot, run_30 + 1, 99) == RetuneDue(
        due=False, reason=RetuneReason.NOT_ENOUGH, slot_start_ns=slot
    )
    run_29 = slot - 29 * NS_PER_DAY
    answer = _due(slot, run_29, 99)
    assert (answer.due, answer.reason) == (False, RetuneReason.NOT_ENOUGH)
    # the trades clause alone turns the 29-day case due
    assert _due(slot, run_29, 100).reason is RetuneReason.TRADES


def test_a_condition_that_becomes_true_after_the_slot_start_waits_for_the_next_slot() -> None:
    # Run on Monday 2026-01-05T12:00Z; 30 days later is Wednesday 2026-02-04T12:00Z, inside the
    # week of the 2026-02-01 slot, which saw only 26.5 quiet days at its start.
    run = SLOT_NS + NS_PER_DAY + 11 * NS_PER_HOUR
    assert utc_datetime_from_ns(run) == datetime(2026, 1, 5, 12, tzinfo=UTC)
    slot = SLOT_NS + 4 * WEEK_NS
    next_slot = slot + WEEK_NS
    at_30_days = run + 30 * NS_PER_DAY
    assert utc_datetime_from_ns(at_30_days) == datetime(2026, 2, 4, 12, tzinfo=UTC)
    not_yet = RetuneDue(due=False, reason=RetuneReason.NOT_ENOUGH, slot_start_ns=slot)
    assert _due(slot, run, 99) == not_yet
    # Wednesday, 30 days after the run: the open slot stays NOT_ENOUGH (no mid-week re-tune)
    assert _due(at_30_days, run, 99) == not_yet
    assert _due(next_slot - 1, run, 99) == not_yet
    # the adjacent value: the next Sunday 01:00 slot is due on the quiet days
    assert _due(next_slot, run, 0) == RetuneDue(
        due=True, reason=RetuneReason.QUIET_DAYS, slot_start_ns=next_slot
    )


def test_trades_win_over_quiet_days_when_both_hold() -> None:
    at_ns = EARLIER_RUN_NS + 45 * NS_PER_DAY
    assert _due(at_ns, EARLIER_RUN_NS, 100).reason is RetuneReason.TRADES
    assert _due(at_ns, EARLIER_RUN_NS, 99).reason is RetuneReason.QUIET_DAYS


def test_a_slot_already_run_is_not_due_until_the_next_sunday_0100() -> None:
    # A run exactly at the slot start, or anywhere in its week, uses the slot up.
    for last_run_ns in (SLOT_NS, SLOT_NS + 1, WEDNESDAY_NS):
        for at_ns in (WEDNESDAY_NS, NEXT_SLOT_NS - 1):
            answer = _due(at_ns, last_run_ns, 5_000)
            assert answer == RetuneDue(
                due=False, reason=RetuneReason.SLOT_ALREADY_RUN, slot_start_ns=SLOT_NS
            )
        rolled = _due(NEXT_SLOT_NS, last_run_ns, 5_000)
        assert rolled == RetuneDue(due=True, reason=RetuneReason.TRADES, slot_start_ns=NEXT_SLOT_NS)
    # the adjacent value: a run one ns before the slot start leaves the slot open
    assert _due(WEDNESDAY_NS, SLOT_NS - 1, 5_000).reason is RetuneReason.TRADES


def test_week_rollover_opens_a_new_slot_but_still_needs_trades_or_quiet_days() -> None:
    rolled = _due(NEXT_SLOT_NS, WEDNESDAY_NS, 99)
    assert rolled == RetuneDue(
        due=False, reason=RetuneReason.NOT_ENOUGH, slot_start_ns=NEXT_SLOT_NS
    )
    assert _due(NEXT_SLOT_NS, WEDNESDAY_NS, 100).due is True
    # a throttle run on Wednesday used the first slot; four slots later the quiet clause is short
    # of 30 days (2026-02-01T01:00Z is 24.5 days after the run) and the fifth slot reaches it
    assert _due(SLOT_NS + 4 * WEEK_NS, WEDNESDAY_NS, 0).reason is RetuneReason.NOT_ENOUGH
    assert _due(SLOT_NS + 5 * WEEK_NS, WEDNESDAY_NS, 0).reason is RetuneReason.QUIET_DAYS


def test_a_missed_slot_stays_open_and_is_due_once() -> None:
    # Open decision 2: the slot of Sunday is still due on Wednesday, then used up by that run.
    assert _due(WEDNESDAY_NS, EARLIER_RUN_NS, 100).reason is RetuneReason.TRADES
    assert _due(WEDNESDAY_NS + 1, WEDNESDAY_NS, 100).reason is RetuneReason.SLOT_ALREADY_RUN


def test_a_missed_slot_is_judged_on_the_quiet_days_at_its_start() -> None:
    slot = SLOT_NS + 4 * WEEK_NS
    wednesday = slot + 3 * NS_PER_DAY + 11 * NS_PER_HOUR
    run_30 = slot - 30 * NS_PER_DAY
    # catch-up on Wednesday for a slot that had 30 quiet days at its start
    assert _due(wednesday, run_30, 0) == RetuneDue(
        due=True, reason=RetuneReason.QUIET_DAYS, slot_start_ns=slot
    )
    # the adjacent value: one ns short at the slot start, although Wednesday is 33 days later
    assert wednesday - (run_30 + 1) > 30 * NS_PER_DAY
    assert _due(wednesday, run_30 + 1, 0) == RetuneDue(
        due=False, reason=RetuneReason.NOT_ENOUGH, slot_start_ns=slot
    )


def test_a_never_run_lineage_is_due_on_trades_only() -> None:
    # Open decision 1: no start instant for "30 days", so quiet days never apply to None.
    assert _due(WEDNESDAY_NS, None, 100) == RetuneDue(
        due=True, reason=RetuneReason.TRADES, slot_start_ns=SLOT_NS
    )
    assert _due(WEDNESDAY_NS, None, 99) == RetuneDue(
        due=False, reason=RetuneReason.NOT_ENOUGH, slot_start_ns=SLOT_NS
    )
    # the adjacent value: a known run 30 days before the slot start turns the same 99 trades due
    run_30 = SLOT_NS - 30 * NS_PER_DAY
    assert _due(WEDNESDAY_NS, run_30, 99).reason is RetuneReason.QUIET_DAYS
    assert _due(WEDNESDAY_NS, run_30 + 1, 99).reason is RetuneReason.NOT_ENOUGH


def test_before_the_first_slot_of_the_grid_nothing_is_due_without_a_throttle() -> None:
    first = POLICY.first_slot_ns
    assert _due(first - 1, None, 5_000) == RetuneDue(
        due=False, reason=RetuneReason.NOT_SLOT, slot_start_ns=None
    )
    assert _due(first, None, 5_000) == RetuneDue(
        due=True, reason=RetuneReason.TRADES, slot_start_ns=first
    )
    assert _due(first - 1, None, 0, throttle=True) == RetuneDue(
        due=True, reason=RetuneReason.THROTTLE, slot_start_ns=None
    )


def test_the_policy_numbers_drive_the_answer() -> None:
    strict = RetuneSchedulePolicy(min_new_trades=101, quiet_days=31)
    at_30_days = EARLIER_RUN_NS + 30 * NS_PER_DAY
    assert _due(at_30_days, EARLIER_RUN_NS, 100).reason is RetuneReason.TRADES
    assert _due(at_30_days, EARLIER_RUN_NS, 100, policy=strict).reason is RetuneReason.NOT_ENOUGH
    assert _due(at_30_days, EARLIER_RUN_NS, 101, policy=strict).reason is RetuneReason.TRADES
    slot = SLOT_NS + 4 * WEEK_NS
    run_31 = slot - 31 * NS_PER_DAY
    assert _due(slot, run_31, 0, policy=strict).reason is RetuneReason.QUIET_DAYS
    assert _due(slot, run_31 + 1, 0, policy=strict).reason is RetuneReason.NOT_ENOUGH
    assert _due(slot, run_31 + 1, 0).reason is RetuneReason.QUIET_DAYS


@pytest.mark.parametrize(
    ("kwargs", "error", "match"),
    [
        ({"at_ns": -1}, ValueError, "at_ns"),
        ({"at_ns": 253_402_300_800_000_000_000}, ValueError, "at_ns"),
        ({"at_ns": True}, TypeError, "at_ns"),
        ({"at_ns": float(WEDNESDAY_NS)}, TypeError, "at_ns"),
        ({"at_ns": None}, TypeError, "at_ns"),
        ({"last_run_ns": -1}, ValueError, "last_run_ns"),
        ({"last_run_ns": False}, TypeError, "last_run_ns"),
        ({"last_run_ns": float(SLOT_NS)}, TypeError, "last_run_ns"),
        ({"new_trades": -1}, ValueError, "new_trades"),
        ({"new_trades": True}, TypeError, "new_trades"),
        ({"new_trades": 100.0}, TypeError, "new_trades"),
        ({"new_trades": 1_000_000_000_001}, ValueError, "new_trades"),
        ({"throttle": 1}, TypeError, "throttle"),
        ({"throttle": None}, TypeError, "throttle"),
        ({"policy": None}, TypeError, "policy"),
        ({"policy": (7, 100, 30, 6, 1)}, TypeError, "policy"),
    ],
)
def test_retune_due_refuses_bad_input(
    kwargs: dict[str, object], error: type[Exception], match: str
) -> None:
    good: dict[str, object] = {
        "at_ns": WEDNESDAY_NS,
        "last_run_ns": EARLIER_RUN_NS,
        "new_trades": 100,
        "throttle": False,
        "policy": POLICY,
    }
    # the complete valid call reaches the predicate; only the one changed field is refused
    assert retune_due(**good).reason is RetuneReason.TRADES  # type: ignore[arg-type]
    with pytest.raises(error, match=match):
        retune_due(**{**good, **kwargs})  # type: ignore[arg-type]


def test_the_refusals_hold_under_a_throttle_too() -> None:
    assert _due(SLOT_NS, SLOT_NS + 1, 0, throttle=True).due is True
    assert _due(SLOT_NS, SLOT_NS, 0, throttle=True).due is True
    with pytest.raises(ValueError, match="new_trades"):
        _due(SLOT_NS, None, -1, throttle=True)


def test_clock_backstep_preserves_the_completed_slot_and_throttle() -> None:
    last_run_ns = WEDNESDAY_NS + 1
    calm = _due(WEDNESDAY_NS, last_run_ns, 100)
    assert calm == RetuneDue(due=False, reason=RetuneReason.SLOT_ALREADY_RUN, slot_start_ns=SLOT_NS)
    urgent = _due(WEDNESDAY_NS, last_run_ns, 100, throttle=True)
    assert urgent == RetuneDue(due=True, reason=RetuneReason.THROTTLE, slot_start_ns=SLOT_NS)
    assert _due(NEXT_SLOT_NS, last_run_ns, 100).reason is RetuneReason.TRADES


def test_a_subclass_of_the_policy_is_refused() -> None:
    class Loose(RetuneSchedulePolicy):
        pass

    with pytest.raises(TypeError, match="policy"):
        _due(WEDNESDAY_NS, None, 100, policy=Loose())
    with pytest.raises(TypeError, match="policy"):
        latest_slot_ns(WEDNESDAY_NS, Loose())


def test_the_reason_set_is_closed_and_the_answer_refuses_a_contradiction() -> None:
    assert [reason.value for reason in RetuneReason] == [
        "THROTTLE",
        "TRADES",
        "QUIET_DAYS",
        "NOT_SLOT",
        "SLOT_ALREADY_RUN",
        "NOT_ENOUGH",
    ]
    due_reasons = DUE_REASONS
    assert due_reasons == {RetuneReason.THROTTLE, RetuneReason.TRADES, RetuneReason.QUIET_DAYS}
    for reason in RetuneReason:
        slot = None if reason is RetuneReason.NOT_SLOT else SLOT_NS
        good = RetuneDue(due=reason in DUE_REASONS, reason=reason, slot_start_ns=slot)
        assert good.due is (reason in DUE_REASONS)
        with pytest.raises(ValueError, match="does not match"):
            RetuneDue(due=reason not in DUE_REASONS, reason=reason, slot_start_ns=slot)
    with pytest.raises(ValueError, match="NOT_SLOT has no slot"):
        RetuneDue(due=False, reason=RetuneReason.NOT_SLOT, slot_start_ns=SLOT_NS)
    with pytest.raises(ValueError, match="no slot"):
        RetuneDue(due=True, reason=RetuneReason.TRADES, slot_start_ns=None)
    with pytest.raises(TypeError, match="due"):
        RetuneDue(due=1, reason=RetuneReason.TRADES, slot_start_ns=SLOT_NS)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="reason"):
        RetuneDue(due=True, reason="TRADES", slot_start_ns=SLOT_NS)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="slot_start_ns"):
        RetuneDue(due=True, reason=RetuneReason.TRADES, slot_start_ns=True)
