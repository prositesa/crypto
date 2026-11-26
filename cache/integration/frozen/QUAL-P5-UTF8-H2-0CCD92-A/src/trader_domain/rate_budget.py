"""Transport-neutral rate data and an injected weight-budget contract (L0)."""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from trader_domain.clock import Clock


class Lane(StrEnum):
    """The four lanes of the RateGovernor (GLOSSARY.md, EXECUTION 12)."""

    PROTECT = "PROTECT"
    EXEC = "EXEC"
    RECON = "RECON"
    DATA = "DATA"


class RefusalReason(StrEnum):
    """Why a request was refused locally."""

    BAN_ACTIVE = "ban_active"
    THROTTLE_ACTIVE = "throttle_active"
    WEIGHT_CAP = "weight_cap"


class BudgetRefusal(Exception):  # noqa: N818 - a refusal, not an error of the program
    """The request does not fit the budget now. Nothing was sent."""

    def __init__(self, reason: RefusalReason, retry_after_ns: int) -> None:
        """Create the refusal; ``retry_after_ns`` is a lower bound on the wait (never negative)."""
        super().__init__(f"request refused locally: {reason.value}")
        self.reason = reason
        self.retry_after_ns = max(retry_after_ns, 0)


@dataclass(slots=True)
class _RefundMark:
    refunded: bool = False


@dataclass(frozen=True, slots=True)
class _RefundReceipt:
    owner: object
    number: int
    weight: int
    mark: _RefundMark = field(default_factory=_RefundMark, repr=False, compare=False)


@dataclass(frozen=True, slots=True)
class Ticket:
    """The reservation of one request. Hand it back to ``record_response`` or ``refund``."""

    number: int
    lane: Lane
    weight: int
    admitted_mono_ns: int
    _refund: _RefundReceipt | None = field(default=None, repr=False, compare=False, kw_only=True)


@dataclass(frozen=True, slots=True)
class BudgetSnapshot:
    """The state of the budget at one instant, for the status page and the tests."""

    limit_per_minute: int | None
    cap_non_protect: int | None
    used_estimate: int
    own_in_window: int
    observed_used: int | None
    banned_until_mono_ns: int | None
    throttled_until_mono_ns: int | None
    missing_weight_headers: int
    unreadable_weight_headers: int
    order_counts: tuple[tuple[int, int], ...]
    """``(window_seconds, value)`` of the last ``X-MBX-ORDER-COUNT-*`` readings."""


class RateLimitKind(StrEnum):
    """Which counter a header carries."""

    USED_WEIGHT = "USED_WEIGHT"
    ORDER_COUNT = "ORDER_COUNT"


class RateLimitReading(BaseModel):
    """One counter: ``value`` used in the window of ``interval_number`` ``interval_unit``."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    kind: RateLimitKind
    interval_number: int = Field(gt=0)
    interval_unit: str
    window_s: int = Field(gt=0)
    value: int = Field(ge=0)


class RateLimitHeaders(BaseModel):
    """Every counter of one response, in header order, and the names of unreadable ones."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    readings: tuple[RateLimitReading, ...]
    malformed: tuple[str, ...]

    def value(self, kind: RateLimitKind, window_s: int) -> int | None:
        """The counter of ``kind`` for a window of ``window_s`` seconds, or None if absent."""
        for reading in self.readings:
            if reading.kind is kind and reading.window_s == window_s:
                return reading.value
        return None


class WeightBudget(Protocol):
    """The native weight budget supplied by composition, with no adapter dependency."""

    def admit(self, lane: Lane, weight: int) -> Ticket: ...

    def refund(self, ticket: Ticket) -> None: ...

    def record_response(
        self, ticket: Ticket, headers: RateLimitHeaders, *, weight_header_reliable: bool = True
    ) -> None: ...

    def record_throttle(self, http_status: int, retry_after_s: int | None) -> int: ...

    def snapshot(self) -> BudgetSnapshot: ...


class WeightBudgetFactory(Protocol):
    """The constructor of an injected WeightBudget."""

    def __call__(
        self, clock: Clock, *, limit_per_minute: int, non_protect_fraction: float
    ) -> WeightBudget: ...


Lane.__module__ = "trader.adapters.binance.budget"
RefusalReason.__module__ = "trader.adapters.binance.budget"
BudgetRefusal.__module__ = "trader.adapters.binance.budget"
_RefundMark.__module__ = "trader.adapters.binance.budget"
_RefundReceipt.__module__ = "trader.adapters.binance.budget"
Ticket.__module__ = "trader.adapters.binance.budget"
BudgetSnapshot.__module__ = "trader.adapters.binance.budget"
RateLimitKind.__module__ = "trader.adapters.base.transport.ratelimit"
RateLimitReading.__module__ = "trader.adapters.base.transport.ratelimit"
RateLimitHeaders.__module__ = "trader.adapters.base.transport.ratelimit"
