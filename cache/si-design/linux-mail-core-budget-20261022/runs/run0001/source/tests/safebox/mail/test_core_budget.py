"""Behavioral caps and exact boundaries from SI 4.17, with public metadata only."""

from dataclasses import FrozenInstanceError

import pytest

from trader_safebox.mail.core_budget import (
    CoreMailActor as Actor,
    CoreMailAttempt as Attempt,
    CoreMailDecision as Decision,
    CoreMailSent as Sent,
    MailBudgetInputError,
    core_mail_decision,
)

# Independent literal time units, not candidate policy constants.
HOUR = 3_600_000_000_000
NOW = 30 * HOUR
NORMAL = Attempt(Actor.CORE, False, "NORMAL", None)
URGENT = Attempt(Actor.SICTL, True, "URGENT", "condition")


def row(when: int, index: int, *, urgent: bool = False) -> Sent:
    return Sent(
        when, (Actor.CORE, Actor.SICTL)[index % 2], urgent, "OTHER", str(index) if urgent else None
    )


@pytest.mark.parametrize("attempt", [NORMAL, URGENT])
def test_empty_bucket_admits_each_class(attempt: Attempt) -> None:
    assert core_mail_decision((), attempt, now_utc_ns=NOW) is Decision.ALLOW


@pytest.mark.parametrize(
    "count,expected", [(9, Decision.ALLOW), (10, Decision.DEFER_HOUR), (11, Decision.DEFER_HOUR)]
)
@pytest.mark.parametrize("attempt", [NORMAL, URGENT])
def test_core_and_sictl_share_hourly_capacity(
    count: int, expected: Decision, attempt: Attempt
) -> None:
    history = tuple(row(NOW - 1, i, urgent=i % 2 == 0) for i in range(count))
    assert core_mail_decision(history, attempt, now_utc_ns=NOW) is expected


@pytest.mark.parametrize(
    "delta,expected", [(-1, Decision.ALLOW), (0, Decision.ALLOW), (1, Decision.DEFER_HOUR)]
)
def test_hour_boundary_is_open_on_left(delta: int, expected: Decision) -> None:
    history = tuple(row(NOW - HOUR + delta, i) for i in range(10))
    assert core_mail_decision(history, NORMAL, now_utc_ns=NOW) is expected


@pytest.mark.parametrize(
    "count,expected", [(99, Decision.ALLOW), (100, Decision.DEFER_DAY), (101, Decision.DEFER_DAY)]
)
def test_urgent_may_use_all_unspent_daily_capacity(count: int, expected: Decision) -> None:
    history = tuple(row(NOW - 2 * HOUR, i, urgent=True) for i in range(count))
    assert core_mail_decision(history, URGENT, now_utc_ns=NOW) is expected


@pytest.mark.parametrize(
    "delta,expected", [(-1, Decision.ALLOW), (0, Decision.ALLOW), (1, Decision.DEFER_DAY)]
)
def test_day_boundary_is_open_on_left(delta: int, expected: Decision) -> None:
    history = tuple(row(NOW - 24 * HOUR + delta, i, urgent=True) for i in range(100))
    assert core_mail_decision(history, URGENT, now_utc_ns=NOW) is expected


@pytest.mark.parametrize(
    "normal,urgent,expected",
    [
        (69, 0, Decision.ALLOW),
        (70, 0, Decision.DEFER_RESERVED),
        (70, 29, Decision.DEFER_RESERVED),
        (69, 30, Decision.ALLOW),
        (69, 31, Decision.DEFER_DAY),
    ],
)
def test_thirty_daily_slots_remain_reserved_for_urgent(
    normal: int, urgent: int, expected: Decision
) -> None:
    history = tuple(row(NOW - 2 * HOUR, i) for i in range(normal)) + tuple(
        row(NOW - 2 * HOUR, 100 + i, urgent=True) for i in range(urgent)
    )
    assert core_mail_decision(history, NORMAL, now_utc_ns=NOW) is expected


@pytest.mark.parametrize(
    "delta,expected", [(-1, Decision.ALLOW), (0, Decision.ALLOW), (1, Decision.SUPPRESS_REPEAT)]
)
@pytest.mark.parametrize("actor", list(Actor))
def test_urgent_pair_repeat_boundary_is_shared_across_actors(
    delta: int, expected: Decision, actor: Actor
) -> None:
    prior = Sent(NOW - 6 * HOUR + delta, actor, True, "URGENT", "condition")
    assert core_mail_decision((prior,), URGENT, now_utc_ns=NOW) is expected


@pytest.mark.parametrize("template,condition", [("OTHER", "condition"), ("URGENT", "different")])
def test_urgent_dedup_uses_both_template_and_condition(template: str, condition: str) -> None:
    prior = Sent(NOW - 1, Actor.CORE, True, template, condition)
    assert core_mail_decision((prior,), URGENT, now_utc_ns=NOW) is Decision.ALLOW


def test_duplicate_is_suppressed_before_capacity_deferral() -> None:
    history = tuple(Sent(NOW, Actor.CORE, True, "URGENT", "condition") for _ in range(100))
    assert core_mail_decision(history, URGENT, now_utc_ns=NOW) is Decision.SUPPRESS_REPEAT


def test_history_order_and_repeated_queries_do_not_change_facts() -> None:
    history = tuple(row(NOW - (i + 1) * HOUR, i, urgent=True) for i in range(25))
    before = tuple(history)
    assert core_mail_decision(history, URGENT, now_utc_ns=NOW) is Decision.ALLOW
    assert core_mail_decision(tuple(reversed(history)), URGENT, now_utc_ns=NOW) is Decision.ALLOW
    assert history == before


@pytest.mark.parametrize("now", [-1, True, 1.0, "1", 2**64])
def test_invalid_current_time_refuses(now: object) -> None:
    with pytest.raises(MailBudgetInputError, match="^mail budget facts refused$"):
        core_mail_decision((), NORMAL, now_utc_ns=now)  # type: ignore[arg-type]


@pytest.mark.parametrize("when", [-1, True, 1.0, "1", 2**64, NOW + 1])
def test_even_expired_or_future_history_must_be_valid(when: object) -> None:
    prior = Sent(when, Actor.CORE, False, "NORMAL", None)  # type: ignore[arg-type]
    with pytest.raises(MailBudgetInputError):
        core_mail_decision((prior,), NORMAL, now_utc_ns=NOW)


@pytest.mark.parametrize(
    "attempt",
    [
        Attempt("CORE", False, "NORMAL", None),
        Attempt(Actor.CORE, 1, "NORMAL", None),
        Attempt(Actor.CORE, False, "", None),
        Attempt(Actor.CORE, True, "URGENT", None),
        Attempt(Actor.CORE, True, "URGENT", ""),
        Attempt(Actor.CORE, False, "NORMAL", "extra"),
    ],
)
def test_closed_native_metadata_refuses(attempt: Attempt) -> None:
    with pytest.raises(MailBudgetInputError):
        core_mail_decision((), attempt, now_utc_ns=NOW)


@pytest.mark.parametrize("now", [0, 2**64 - 1])
def test_unsigned_time_endpoints(now: int) -> None:
    assert core_mail_decision((), NORMAL, now_utc_ns=now) is Decision.ALLOW


def test_non_native_history_does_not_invoke_protocol() -> None:
    class Donor:
        def __iter__(self) -> None:
            raise AssertionError("foreign iteration")

    with pytest.raises(MailBudgetInputError):
        core_mail_decision(Donor(), NORMAL, now_utc_ns=NOW)  # type: ignore[arg-type]


def test_models_are_frozen_and_redacted() -> None:
    record = Sent(0, Actor.CORE, False, "PUBLIC_CANARY", None)
    assert "PUBLIC_CANARY" not in repr(record)
    assert "URGENT" not in repr(URGENT)
    with pytest.raises(FrozenInstanceError):
        record.sent_utc_ns = 1  # type: ignore[misc]
