"""Typed protection evidence for the portal's router-down view; no runtime I/O.

Every sequence is a native tuple, so a view stays exactly as validated. A verification
time (UTC nanoseconds) is never later than the millisecond of its own fact's ``as_of_ms``.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final

from trader_domain.portal_view import AgeState
from trader_domain.venues import InstrumentKey

_NS_PER_MS: Final = 1_000_000


class ProtectionState(StrEnum):
    VERIFIED = "VERIFIED"
    PENDING = "PENDING"
    MISSING = "MISSING"
    UNKNOWN = "UNKNOWN"


def _positive_decimal(value: object, name: str) -> Decimal:
    if type(value) is not Decimal or not value.is_finite() or value <= 0:
        raise ValueError(f"{name} must be a positive finite Decimal")
    return value


def _time(value: object, name: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a non-negative integer timestamp")
    return value


def _text(value: object, name: str, *, required: bool = False) -> str | None:
    if value is None and not required:
        return None
    if type(value) is not str or not value.strip():
        raise ValueError(f"{name} must be non-empty text")
    return value


def _native_tuple(value: object, name: str) -> None:
    if type(value) is not tuple:
        raise TypeError(f"{name} must be a native tuple")


def _verification_time(value: object, as_of_ms: int) -> None:
    verified_at_ns = _time(value, "verified_at_utc_ns")
    if verified_at_ns // _NS_PER_MS > as_of_ms:
        raise ValueError("a protection verification is later than its fact")


@dataclass(frozen=True, slots=True)
class ProtectionView:
    instrument: InstrumentKey
    state: ProtectionState
    as_of_ms: int
    source_version: str
    stop_price: Decimal | None = None
    take_profit_prices: tuple[Decimal, ...] = ()
    verified_at_utc_ns: int | None = None
    exchange_order_id: str | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        if type(self.instrument) is not InstrumentKey:
            raise TypeError("a native instrument key is required")
        if type(self.state) is not ProtectionState:
            raise TypeError("a native protection state is required")
        _time(self.as_of_ms, "as_of_ms")
        _text(self.source_version, "source_version", required=True)
        if self.stop_price is not None:
            _positive_decimal(self.stop_price, "stop_price")
        _native_tuple(self.take_profit_prices, "take_profit_prices")
        for price in self.take_profit_prices:
            _positive_decimal(price, "take_profit_price")
        if self.verified_at_utc_ns is not None:
            _verification_time(self.verified_at_utc_ns, self.as_of_ms)
        if self.exchange_order_id is not None:
            _text(self.exchange_order_id, "exchange_order_id")
        if self.reason is not None:
            _text(self.reason, "reason")
        if self.state is ProtectionState.VERIFIED and (
            self.stop_price is None
            or self.verified_at_utc_ns is None
            or self.exchange_order_id is None
        ):
            raise ValueError("verified protection requires a stop, verification time and order id")
        if self.state is ProtectionState.PENDING and self.verified_at_utc_ns is not None:
            raise ValueError("pending protection cannot have a verification time")
        if self.state is ProtectionState.MISSING and (
            self.reason is None
            or self.stop_price is not None
            or self.take_profit_prices
            or self.verified_at_utc_ns is not None
            or self.exchange_order_id is not None
        ):
            raise ValueError("missing protection needs a reason and no claimed protective order")
        if self.state is ProtectionState.UNKNOWN and self.reason is None:
            raise ValueError("unknown protection needs an explicit reason")


@dataclass(frozen=True, slots=True)
class RouterDownView:
    rows: tuple[ProtectionView, ...]
    as_of_ms: int
    source_version: str
    last_protect_verified_ns: int | None = None

    def __post_init__(self) -> None:
        _time(self.as_of_ms, "as_of_ms")
        _text(self.source_version, "source_version", required=True)
        _native_tuple(self.rows, "rows")
        if any(type(row) is not ProtectionView for row in self.rows):
            raise TypeError("every router-down row must be a ProtectionView")
        instruments = [row.instrument for row in self.rows]
        if len(set(instruments)) != len(instruments):
            raise ValueError("duplicate instrument protection rows")
        if any(row.as_of_ms > self.as_of_ms for row in self.rows):
            raise ValueError("a protection fact is later than its view")
        verified = [
            row.verified_at_utc_ns for row in self.rows if row.verified_at_utc_ns is not None
        ]
        expected = max(verified, default=None)
        if self.last_protect_verified_ns != expected:
            raise ValueError("last_protect_verified_ns must equal the latest actual verification")
        if self.last_protect_verified_ns is not None:
            _time(self.last_protect_verified_ns, "last_protect_verified_ns")

    @property
    def verified_count(self) -> int:
        return sum(row.state is ProtectionState.VERIFIED for row in self.rows)

    def freshness(self, now_ms: int, stale_ms: int) -> AgeState:
        return AgeState.of(self.as_of_ms, now_ms, stale_ms)
