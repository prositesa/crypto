"""Typed protection evidence for the portal's router-down view; no runtime I/O.

Owner document: .cache/p17-design/PLAN.md FN0 and FN28 (the "if the router dies now" table:
per position the symbol, size, entry, mark and liquidation price, the exchange-side stop,
take-profit and trailing order ids and prices, VERIFIED with its age, or a red NOT
protected), C19 (the same table in the recovery and daily e-mails), law 6 (never a paper
figure as his money; every number carries its age), P17 AMENDMENT 2 (FN28 is per venue) and
the coordination packet's common fields (venue/product/account/mode, Decimal amount and unit).

Every sequence is a native tuple, so a view stays exactly as validated. A verification time
(UTC nanoseconds) is never later than the millisecond of its own row's ``as_of_ms``.

A row is one LIVE position (``RiskBook.LIVE``; any other book is refused, so a paper or
simulated position can never appear as exchange-protected money). Its venue, product and
account are its ``InstrumentKey`` (the listing segment, and ``instrument.venue``, the account
identity); its signed size is in the segment's own ``QuantityUnit`` (``size_unit``). Each
protective order is a ``ProtectiveLeg`` with its own kind, order id, price and verification.
The state follows from the legs and cannot disagree with them:

* VERIFIED: at least one STOP leg, and every leg verified.
* PENDING: at least one STOP leg, and at least one leg not verified yet.
* MISSING: no STOP leg (NOT protected), with a reason. Take-profit or trailing legs that do
  exist are still listed: they are facts, but they do not protect the position.
* UNKNOWN: the protection could not be read, with a reason; no leg may claim a verification.

Ages are worst-case. A row's ``protection_verified_ns`` is its OLDEST leg verification. The
view's ``freshness`` follows its OLDEST row read, and its ``protection_verified_ns`` is the
oldest verification among the open positions, only while every position is VERIFIED. That is
not the core heartbeat's ``last_protect_verified_ns`` (P5 HO19-01), which is a separate fact.

The two FN28 columns of a row: a TRAILING leg's ``callback_rate`` (percent, as read back from
the venue, or ``None`` while not read), and a shown liquidation price's ``liquidation_source``
(the exchange's position read or a computed estimate, VERIFICATION P17-34). The page header
facts, the fixed Arabic text and the per-venue grouping of the page live in
``trader_domain.guard_page``.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final

from trader_domain.contract_family import QuantityUnit, quantity_unit_of
from trader_domain.portal_view import AgeState
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey, VenueId

_NS_PER_MS: Final = 1_000_000


class ProtectionState(StrEnum):
    VERIFIED = "VERIFIED"
    PENDING = "PENDING"
    MISSING = "MISSING"
    UNKNOWN = "UNKNOWN"


class ProtectiveKind(StrEnum):
    """The kind of one exchange-side protective order."""

    STOP = "STOP"
    TAKE_PROFIT = "TAKE_PROFIT"
    TRAILING = "TRAILING"


class LiquidationSource(StrEnum):
    """Where a shown liquidation price comes from (VERIFICATION P17-34).

    Binance's ACCOUNT_UPDATE event carries no liquidation price: the portal takes it from the
    exchange's position read (``GET /fapi/v3/positionRisk``) or computes an estimate.
    """

    EXCHANGE_POSITION = "EXCHANGE_POSITION"
    COMPUTED_ESTIMATE = "COMPUTED_ESTIMATE"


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


def _age(ns: int | None, now_ms: int, stale_ms: int) -> AgeState | None:
    return None if ns is None else AgeState.of(ns // _NS_PER_MS, now_ms, stale_ms)


@dataclass(frozen=True, slots=True)
class ProtectiveLeg:
    """One exchange-side protective order of a position, as read from the venue.

    ``price`` is the trigger price; a TRAILING leg may have none (a trailing stop without an
    activation price follows the market). ``verified_at_utc_ns`` is when this order was last
    read back from the venue, or ``None`` while it is not verified.

    ``callback_rate`` is a TRAILING leg's callback rate in percent (``Decimal(1)`` is 1 %, the
    unit of ``AlgoRequest.callback_rate``). ``None`` means it was not read: the write model
    requires it, but the venue read models do not carry it everywhere (``VenueAlgo`` has no
    callback rate, and the Bybit and OKX user streams report none), so it is never invented.
    A STOP or TAKE_PROFIT leg has no callback rate.
    """

    kind: ProtectiveKind
    exchange_order_id: str
    price: Decimal | None
    verified_at_utc_ns: int | None = None
    callback_rate: Decimal | None = None

    def __post_init__(self) -> None:
        if type(self.kind) is not ProtectiveKind:
            raise TypeError("a native protective order kind is required")
        _text(self.exchange_order_id, "exchange_order_id", required=True)
        if self.price is not None:
            _positive_decimal(self.price, "protective order price")
        elif self.kind is not ProtectiveKind.TRAILING:
            raise ValueError("a stop or take-profit order requires its price")
        if self.verified_at_utc_ns is not None:
            _time(self.verified_at_utc_ns, "verified_at_utc_ns")
        if self.callback_rate is not None:
            _positive_decimal(self.callback_rate, "callback_rate")
            if self.kind is not ProtectiveKind.TRAILING:
                raise ValueError("only a trailing order carries a callback rate")

    @property
    def verified(self) -> bool:
        return self.verified_at_utc_ns is not None


@dataclass(frozen=True, slots=True)
class ProtectionView:
    """One LIVE position and its exchange-side protection at ``as_of_ms``.

    ``size`` is signed (LONG positive, SHORT negative) and never zero, in ``size_unit``.
    ``liquidation_price`` is ``None`` only with a ``liquidation_reason`` (shown as a dash); a
    shown price always names its ``liquidation_source``, and a dash has none.
    """

    instrument: InstrumentKey
    mode: RiskBook
    state: ProtectionState
    as_of_ms: int
    source_version: str
    size: Decimal
    entry_price: Decimal
    mark_price: Decimal
    liquidation_price: Decimal | None = None
    liquidation_reason: str | None = None
    liquidation_source: LiquidationSource | None = None
    legs: tuple[ProtectiveLeg, ...] = ()
    reason: str | None = None

    def __post_init__(self) -> None:
        if type(self.instrument) is not InstrumentKey:
            raise TypeError("a native instrument key is required")
        if type(self.mode) is not RiskBook:
            raise TypeError("a native risk book is required")
        if self.mode is not RiskBook.LIVE:
            raise ValueError("the router-down view holds LIVE positions only")
        if type(self.state) is not ProtectionState:
            raise TypeError("a native protection state is required")
        _time(self.as_of_ms, "as_of_ms")
        _text(self.source_version, "source_version", required=True)
        size: object = self.size
        if type(size) is not Decimal or not size.is_finite() or size.is_zero():
            raise ValueError("size must be a non-zero finite Decimal")
        _positive_decimal(self.entry_price, "entry_price")
        _positive_decimal(self.mark_price, "mark_price")
        if self.liquidation_price is None:
            if self.liquidation_reason is None:
                raise ValueError("a missing liquidation price needs its reason")
            _text(self.liquidation_reason, "liquidation_reason")
        else:
            _positive_decimal(self.liquidation_price, "liquidation_price")
            if self.liquidation_reason is not None:
                raise ValueError("a liquidation price carries no missing reason")
        self._check_liquidation_source()
        if self.reason is not None:
            _text(self.reason, "reason")
        self._check_legs()
        self._check_state()

    def _check_liquidation_source(self) -> None:
        """A shown liquidation price names where it came from; a dash names no source."""
        source = self.liquidation_source
        if self.liquidation_price is None:
            if source is not None:
                raise ValueError("a missing liquidation price has no source")
            return
        if source is None:
            raise ValueError("a liquidation price needs its source")
        if type(source) is not LiquidationSource:
            raise TypeError("a native liquidation source is required")

    def _check_legs(self) -> None:
        _native_tuple(self.legs, "legs")
        if any(type(leg) is not ProtectiveLeg for leg in self.legs):
            raise TypeError("every protective order must be a ProtectiveLeg")
        ids = [leg.exchange_order_id for leg in self.legs]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate protective order ids")
        for leg in self.legs:
            verified_at = leg.verified_at_utc_ns
            if verified_at is not None and verified_at // _NS_PER_MS > self.as_of_ms:
                raise ValueError("a protection verification is later than its fact")

    def _check_state(self) -> None:
        has_stop = any(leg.kind is ProtectiveKind.STOP for leg in self.legs)
        all_verified = all(leg.verified for leg in self.legs)
        if self.state is ProtectionState.VERIFIED and not (has_stop and all_verified):
            raise ValueError("verified protection requires a stop and every order verified")
        if self.state is ProtectionState.PENDING and not (has_stop and not all_verified):
            raise ValueError("pending protection requires a stop and an unverified order")
        if self.state is ProtectionState.MISSING and (self.reason is None or has_stop):
            raise ValueError("missing protection needs a reason and no stop order")
        if self.state is ProtectionState.UNKNOWN and (
            self.reason is None or any(leg.verified for leg in self.legs)
        ):
            raise ValueError("unknown protection needs a reason and no verified order")

    @property
    def venue(self) -> VenueId:
        """The account this position is held on (the venue of its listing segment)."""
        return self.instrument.venue

    @property
    def size_unit(self) -> QuantityUnit:
        """What one unit of ``size`` is on this position's listing segment."""
        return quantity_unit_of(self.instrument.segment)

    @property
    def protection_verified_ns(self) -> int | None:
        """The OLDEST leg verification of a VERIFIED row; ``None`` for every other state."""
        if self.state is not ProtectionState.VERIFIED:
            return None
        return min(ns for leg in self.legs if (ns := leg.verified_at_utc_ns) is not None)

    def freshness(self, now_ms: int, stale_ms: int) -> AgeState:
        """The age of this row's read."""
        return AgeState.of(self.as_of_ms, now_ms, stale_ms)

    def verification_age(self, now_ms: int, stale_ms: int) -> AgeState | None:
        """The age of the oldest verification, or ``None`` when the row is not VERIFIED."""
        return _age(self.protection_verified_ns, now_ms, stale_ms)


@dataclass(frozen=True, slots=True)
class RouterDownView:
    """Every open LIVE position and its protection; every total is the worst case."""

    rows: tuple[ProtectionView, ...]
    as_of_ms: int
    source_version: str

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

    @property
    def verified_count(self) -> int:
        return sum(row.state is ProtectionState.VERIFIED for row in self.rows)

    @property
    def unprotected_count(self) -> int:
        """Positions that are not VERIFIED (PENDING, MISSING or UNKNOWN)."""
        return len(self.rows) - self.verified_count

    @property
    def oldest_as_of_ms(self) -> int:
        """The oldest row read, or the view's own read when no position is open."""
        return min((row.as_of_ms for row in self.rows), default=self.as_of_ms)

    @property
    def protection_verified_ns(self) -> int | None:
        """The oldest verification among the open positions, only if every one is VERIFIED."""
        if not self.rows or self.unprotected_count:
            return None
        return min(ns for row in self.rows if (ns := row.protection_verified_ns) is not None)

    def freshness(self, now_ms: int, stale_ms: int) -> AgeState:
        """The age of the OLDEST row read, so one old row makes the whole view stale."""
        return AgeState.of(self.oldest_as_of_ms, now_ms, stale_ms)

    def verification_age(self, now_ms: int, stale_ms: int) -> AgeState | None:
        """The age of ``protection_verified_ns``, or ``None`` when it does not exist."""
        return _age(self.protection_verified_ns, now_ms, stale_ms)
