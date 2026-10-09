"""The one clock module.

Code rule (Step 1b, GLOSSARY.md 0.5 "Time"): the host clock is read in exactly this module.
Every other module takes a ``Clock`` (dependency injection) and never calls ``datetime.now``,
``time.time`` or ``time.monotonic`` itself; ruff bans those calls everywhere else
(``flake8-tidy-imports.banned-api`` in pyproject.toml, ``TID251``).

Time is UTC only and timezone-aware. Stored timestamps are integer nanoseconds since the Unix
epoch (``ts_utc_ns``). A monotonic reading accompanies them where ordering matters (GL 0.5);
it has an arbitrary origin and is only comparable with other readings of the same clock.

Owner document: GLOSSARY.md 0.5 and ARCHITECTURE.md section 6 (``trader_domain``, L0).
Filled in: Phase 1 (AR-P-01, Step 1b).
"""

import time
from datetime import UTC, datetime, timedelta
from typing import Protocol

NS_PER_US = 1_000
NS_PER_MS = 1_000_000
NS_PER_S = 1_000_000_000
SECONDS_PER_DAY = 86_400
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def utc_datetime_from_ns(ts_utc_ns: int) -> datetime:
    """Convert ``ts_utc_ns`` to an aware UTC datetime (microseconds, truncated)."""
    return _EPOCH + timedelta(microseconds=ts_utc_ns // NS_PER_US)


def ns_from_utc_datetime(moment: datetime) -> int:
    """Convert an aware datetime to ``ts_utc_ns``. A naive datetime is refused.

    Raises:
        ValueError: ``moment`` has no timezone.
    """
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("naive datetime refused: time is timezone-aware UTC")
    delta = moment - _EPOCH
    return (
        delta.days * SECONDS_PER_DAY + delta.seconds
    ) * NS_PER_S + delta.microseconds * NS_PER_US


class Clock(Protocol):
    """What the rest of the code base may know about time."""

    def now_utc_ns(self) -> int:
        """Nanoseconds since the Unix epoch, UTC."""
        ...

    def now_utc(self) -> datetime:
        """The same instant as an aware UTC datetime."""
        ...

    def monotonic_ns(self) -> int:
        """A monotonic reading in nanoseconds (arbitrary origin, never goes backwards)."""
        ...


class SystemClock:
    """The host clock. Constructed once by the composition root, never at import time."""

    def now_utc_ns(self) -> int:
        """Nanoseconds since the Unix epoch, UTC, from the host clock."""
        return time.time_ns()

    def now_utc(self) -> datetime:
        """The host clock as an aware UTC datetime."""
        return utc_datetime_from_ns(self.now_utc_ns())

    def monotonic_ns(self) -> int:
        """The host monotonic clock in nanoseconds."""
        return time.monotonic_ns()


class ManualClock:
    """Deterministic clock for tests and for ``SimExchange``: time moves only when told to."""

    def __init__(self, start_utc_ns: int, start_monotonic_ns: int = 0) -> None:
        """Create a clock showing ``start_utc_ns`` and the monotonic reading given."""
        self._utc_ns = start_utc_ns
        self._monotonic_ns = start_monotonic_ns

    def now_utc_ns(self) -> int:
        """The manually controlled UTC time in nanoseconds."""
        return self._utc_ns

    def now_utc(self) -> datetime:
        """The manually controlled UTC time as an aware datetime."""
        return utc_datetime_from_ns(self._utc_ns)

    def monotonic_ns(self) -> int:
        """The manually controlled monotonic reading."""
        return self._monotonic_ns

    def advance_ns(self, delta_ns: int) -> None:
        """Move both readings forward by ``delta_ns`` nanoseconds.

        Raises:
            ValueError: ``delta_ns`` is negative (monotonic readings never go backwards).
        """
        if delta_ns < 0:
            raise ValueError("a clock cannot be advanced by a negative amount")
        self._utc_ns += delta_ns
        self._monotonic_ns += delta_ns
