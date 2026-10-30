"""The mail budgets of the sender mailbox (task SI7; 4.17 "Budgets", ATK-14, row :180).

Owner document: .cache/si-design/PLAN.md 4.17: one rolling 24 h window per sender mailbox, enforced
    by sbox (Gmail blocks sending for 1-24 h after about 500 a day):
    - core and sictl together: at most 10 an hour and 100 a day, of which 30 are reserved for
      URGENT templates; each URGENT (template_id, condition_key) sends at most once per 6 h;
    - when that bucket is empty, queued core and sictl mails are merged into one batch mail an
      hour, with a separate allowance of 24 a day, never into the daily digest;
    - sbox's own mails use a separate reserve of 150 a day that core and sictl can never consume;
    - a core or sictl bucket that runs empty is a T0 SAFETY event and a sictl P7 trigger, and
      sbox sends one notice from its own reserve.

``decide`` is pure: the queued mail, every send of the last 24 h, and now.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from trader_safebox.mail.templates import Source

NS: Final = 1_000_000_000
HOUR_NS: Final = 3_600 * NS
DAY_NS: Final = 24 * HOUR_NS
URGENT_REPEAT_NS: Final = 6 * HOUR_NS
CORE_PER_HOUR: Final = 10
CORE_PER_DAY: Final = 100
CORE_URGENT_RESERVED: Final = 30
BATCH_PER_DAY: Final = 24
SBOX_PER_DAY: Final = 150
ALERT_RSC_PER_DAY: Final = 48
MAILBOX_PER_DAY: Final = 500
"""Gmail's limit of about 500 a day; the four allowances stay under it (322)."""
assert CORE_PER_DAY + BATCH_PER_DAY + SBOX_PER_DAY + ALERT_RSC_PER_DAY < MAILBOX_PER_DAY  # noqa: S101


class Lane(StrEnum):
    """Which allowance a send drew from."""

    CORE = "CORE"
    BATCH = "BATCH"
    SBOX = "SBOX"


class Decision(StrEnum):
    SEND = "SEND"
    BATCH = "BATCH"
    """Merged into the hourly batch mail (core bucket empty)."""
    DEDUP = "DEDUP"
    """An URGENT condition already sent within 6 h."""
    WAIT = "WAIT"
    """Stays queued (sbox's own reserve is spent for the window)."""


@dataclass(frozen=True, slots=True)
class Sent:
    lane: Lane
    urgent: bool
    condition: str
    at_ns: int


@dataclass(frozen=True, slots=True)
class Queued:
    source: Source
    urgent: bool
    condition: str


def _within(sent: Sequence[Sent], now_ns: int, span_ns: int) -> list[Sent]:
    return [item for item in sent if now_ns - span_ns < item.at_ns <= now_ns]


def decide(mail: Queued, sent: Sequence[Sent], now_ns: int) -> tuple[Decision, Lane | None]:
    """What happens to ``mail`` now, and the lane a SEND draws from."""
    if mail.urgent and any(
        item.condition == mail.condition for item in _within(sent, now_ns, URGENT_REPEAT_NS)
    ):
        return Decision.DEDUP, None
    day = _within(sent, now_ns, DAY_NS)
    if mail.source is Source.SBOX:
        spent = sum(item.lane is Lane.SBOX for item in day)
        return (Decision.SEND, Lane.SBOX) if spent < SBOX_PER_DAY else (Decision.WAIT, None)
    if core_open(sent, now_ns, urgent=mail.urgent):
        return Decision.SEND, Lane.CORE
    return Decision.BATCH, None


def core_open(sent: Sequence[Sent], now_ns: int, *, urgent: bool) -> bool:
    """Room in the core bucket: 10 an hour, 100 a day, the last 30 of the day URGENT only."""
    core_day = [item for item in _within(sent, now_ns, DAY_NS) if item.lane is Lane.CORE]
    core_hour = [item for item in core_day if now_ns - HOUR_NS < item.at_ns]
    if len(core_hour) >= CORE_PER_HOUR or len(core_day) >= CORE_PER_DAY:
        return False
    normal = sum(not item.urgent for item in core_day)
    return urgent or normal < CORE_PER_DAY - CORE_URGENT_RESERVED


def batch_open(sent: Sequence[Sent], now_ns: int) -> bool:
    """One batch mail an hour, 24 a day."""
    batches = [item for item in _within(sent, now_ns, DAY_NS) if item.lane is Lane.BATCH]
    return len(batches) < BATCH_PER_DAY and not any(
        now_ns - HOUR_NS < item.at_ns for item in batches
    )
