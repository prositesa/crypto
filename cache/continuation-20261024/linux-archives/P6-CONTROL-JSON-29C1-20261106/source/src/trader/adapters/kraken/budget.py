"""One monotonic request pool for core's Kraken public REST reads.

Owner document: .cache/kr-design/PLAN.md sections 4.8 and KR6 (public_rps 2; HTTP 403/429 or
    Cloudflare 1015 stops every core public REST call for 600 s), section 4.6 (history reset
    seconds), and KR9's planned class-C venue.kraken.public_rps setting.
Filled in: KR6 OFFLINE public-read foundation, READ SIDE ONLY.

One owner shares this instance across all public REST service families. At most two admissions
fit any rolling second; there is no extra pacing rule, sleeping or automatic retry. Only the
documented public-stop statuses/rule impose 600 s. An ordinary apiLimitExceeded outcome honors
an explicit retry delay without inventing that stop. No external recorder flag, entry state,
WS state or other venue's pool is read or changed. Runtime/config adoption is later KR6/KR9 work.
"""

from collections import deque
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from trader.adapters.kraken.outcomes import RULE_CLOUDFLARE_1015
from trader_domain.clock import NS_PER_S, Clock
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass

PUBLIC_RPS: Final = 2
PUBLIC_STOP_S: Final = 600


class RefusalReason(StrEnum):
    """Only local public REST admission is refused, never entry or WS authority."""

    POOL_FULL = "pool_full"
    VENUE_DOWN = "venue_down"
    RETRY_AFTER = "retry_after"


class BudgetRefusal(Exception):  # noqa: N818 - local admission refusal, not an internal error
    """Nothing may be sent until the nonnegative monotonic wait has elapsed."""

    def __init__(self, reason: RefusalReason, retry_after_ns: int) -> None:
        super().__init__(f"public request refused locally: {reason.value}")
        self.reason = reason
        self.retry_after_ns = max(0, retry_after_ns)


@dataclass(frozen=True, slots=True)
class BudgetSnapshot:
    """The shared REST pool at one injected-clock reading."""

    public_rps: int
    used_in_window: int
    venue_down: bool
    venue_down_until_mono_ns: int | None
    retry_until_mono_ns: int | None


class RequestBudget:
    """Single-owner rolling-second pool; clock reads are monotonic only."""

    def __init__(self, clock: Clock, *, public_rps: int = PUBLIC_RPS) -> None:
        if type(public_rps) is not int or not 1 <= public_rps <= PUBLIC_RPS:
            raise ValueError("public_rps must be an integer from 1 to 2")
        self._clock = clock
        self._rps = public_rps
        self._admissions: deque[int] = deque()
        self._last_now: int | None = None
        self._down_until: int | None = None
        self._retry_until: int | None = None

    def _now(self) -> int:
        now = self._clock.monotonic_ns()
        if type(now) is not int or (self._last_now is not None and now < self._last_now):
            raise ValueError("the monotonic clock must supply nondecreasing integer nanoseconds")
        self._last_now = now
        while self._admissions and self._admissions[0] <= now - NS_PER_S:
            self._admissions.popleft()
        return now

    def admit(self) -> None:
        """Consume one shared slot or refuse locally; the budget never sends or sleeps."""
        now = self._now()
        if self._down_until is not None and now < self._down_until:
            raise BudgetRefusal(RefusalReason.VENUE_DOWN, self._down_until - now)
        if self._retry_until is not None and now < self._retry_until:
            raise BudgetRefusal(RefusalReason.RETRY_AFTER, self._retry_until - now)
        if len(self._admissions) >= self._rps:
            wait = self._admissions[0] + NS_PER_S - now
            raise BudgetRefusal(RefusalReason.POOL_FULL, wait)
        self._admissions.append(now)

    def record_outcome(self, outcome: ClassifiedOutcome) -> None:
        """Honor only core's supplied native response, with no external stop-file interface."""
        if (
            type(outcome) is not ClassifiedOutcome
            or type(outcome.outcome_class) is not OutcomeClass
        ):
            raise TypeError("a native ClassifiedOutcome and OutcomeClass are required")
        now = self._now()
        delay = outcome.retry_after_s
        seconds = delay if type(delay) is int and delay >= 0 else 0
        public_stop = outcome.http_status in {403, 429} or (
            outcome.outcome_class is OutcomeClass.RATE_LIMITED
            and outcome.rule == RULE_CLOUDFLARE_1015
        )
        if public_stop:
            until = now + max(PUBLIC_STOP_S, seconds) * NS_PER_S
            self._down_until = until if self._down_until is None else max(self._down_until, until)
        elif outcome.outcome_class is OutcomeClass.RATE_LIMITED and seconds > 0:
            until = now + seconds * NS_PER_S
            self._retry_until = (
                until if self._retry_until is None else max(self._retry_until, until)
            )

    def snapshot(self) -> BudgetSnapshot:
        """Report REST availability only; expired deadlines are not active stops."""
        now = self._now()
        down = self._down_until if self._down_until is not None and now < self._down_until else None
        retry = (
            self._retry_until if self._retry_until is not None and now < self._retry_until else None
        )
        return BudgetSnapshot(self._rps, len(self._admissions), down is not None, down, retry)
