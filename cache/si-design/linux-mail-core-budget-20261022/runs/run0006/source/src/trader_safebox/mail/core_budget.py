"""Pure core/sictl shared-mailbox admission from SI plan section 4.17.

The normal bucket permits 10/hour and 100/day, with 30 daily slots reserved
for urgent templates. A reserve is not an urgent maximum: urgent mail may use
unused normal capacity. An urgent (template, condition) repeats after six hours.

These functions neither authenticate a caller/template nor reserve/send a mail.
The future queue must supply its own trusted template classification, per-mailbox
committed history and accepted UTC under its transaction. Sbox's 150/day reserve,
24/day batch allowance, RouterOS 48/day and actual delivery remain separate work.
No clock, I/O, renderer, password, recipient, account or network access occurs.
"""

from dataclasses import dataclass
from enum import Enum

HOUR_NS = 3_600_000_000_000
DAY_NS = 24 * HOUR_NS
URGENT_REPEAT_NS = 6 * HOUR_NS
HOURLY_LIMIT = 10
DAILY_LIMIT = 100
URGENT_DAILY_RESERVE = 30
NORMAL_DAILY_LIMIT = DAILY_LIMIT - URGENT_DAILY_RESERVE


class CoreMailActor(Enum):
    CORE = "CORE"
    SICTL = "SICTL"


class CoreMailDecision(Enum):
    ALLOW = "ALLOW"
    SUPPRESS_REPEAT = "SUPPRESS_REPEAT"
    DEFER_HOUR = "DEFER_HOUR"
    DEFER_DAY = "DEFER_DAY"
    DEFER_RESERVED = "DEFER_RESERVED"


class MailBudgetInputError(ValueError):
    """Invalid policy facts; the fixed message contains no offered metadata."""


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class CoreMailAttempt:
    actor: CoreMailActor
    urgent: bool
    template_id: str
    condition_key: str | None

    def __repr__(self) -> str:
        return "<CoreMailAttempt>"


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class CoreMailSent:
    sent_utc_ns: int
    actor: CoreMailActor
    urgent: bool
    template_id: str
    condition_key: str | None

    def __repr__(self) -> str:
        return "<CoreMailSent>"


def _uint64(value: object) -> bool:
    return type(value) is int and 0 <= value <= 2**64 - 1


def _metadata(actor: object, urgent: object, template: object, condition: object) -> bool:
    return (
        type(actor) is CoreMailActor
        and type(urgent) is bool
        and type(template) is str
        and bool(template)
        and (
            (urgent and type(condition) is str and bool(condition))
            or (not urgent and condition is None)
        )
    )


def _facts(history: tuple[CoreMailSent, ...], attempt: CoreMailAttempt, now: int) -> bool:
    if type(history) is not tuple or type(attempt) is not CoreMailAttempt or not _uint64(now):
        return False
    if not _metadata(attempt.actor, attempt.urgent, attempt.template_id, attempt.condition_key):
        return False
    return all(
        type(row) is CoreMailSent
        and _uint64(row.sent_utc_ns)
        and row.sent_utc_ns <= now
        and _metadata(row.actor, row.urgent, row.template_id, row.condition_key)
        for row in history
    )


def _decision(
    history: tuple[CoreMailSent, ...], attempt: CoreMailAttempt, now: int
) -> CoreMailDecision:
    # Intervals are (now-window, now]. Exact expiry restores capacity.
    daily = tuple(row for row in history if row.sent_utc_ns > now - DAY_NS)
    if attempt.urgent and any(
        row.urgent
        and row.template_id == attempt.template_id
        and row.condition_key == attempt.condition_key
        and row.sent_utc_ns > now - URGENT_REPEAT_NS
        for row in daily
    ):
        return CoreMailDecision.SUPPRESS_REPEAT
    if len(daily) >= DAILY_LIMIT:
        return CoreMailDecision.DEFER_DAY
    if sum(row.sent_utc_ns > now - HOUR_NS for row in daily) >= HOURLY_LIMIT:
        return CoreMailDecision.DEFER_HOUR
    if not attempt.urgent and sum(not row.urgent for row in daily) >= NORMAL_DAILY_LIMIT:
        return CoreMailDecision.DEFER_RESERVED
    return CoreMailDecision.ALLOW


def core_mail_decision(
    history: tuple[CoreMailSent, ...], attempt: CoreMailAttempt, *, now_utc_ns: int
) -> CoreMailDecision:
    """Classify a prospective send; never mutate history or commit an allowance.

    The actor shares the same bucket with the other core actor. All history is
    validated, including expired rows; future timestamps refuse rather than
    disappear after a backward clock step. IDs are opaque native nonempty text,
    not rendered or treated as a complete future mail.send schema.
    """
    result = None
    try:
        if _facts(history, attempt, now_utc_ns):
            result = _decision(history, attempt, now_utc_ns)
    finally:
        del history, attempt, now_utc_ns
    if result is None:
        raise MailBudgetInputError("mail budget facts refused")
    return result
