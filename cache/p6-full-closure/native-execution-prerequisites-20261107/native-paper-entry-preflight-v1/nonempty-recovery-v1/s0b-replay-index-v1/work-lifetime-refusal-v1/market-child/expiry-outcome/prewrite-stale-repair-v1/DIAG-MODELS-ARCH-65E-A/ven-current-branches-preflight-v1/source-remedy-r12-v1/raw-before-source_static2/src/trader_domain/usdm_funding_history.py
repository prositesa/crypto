"""Bounded USD-M funding history DATA, without prediction or native ownership.

The original COIN-M history contract stays separate. Arrival order, duplicates,
Decimal representation and opaque rate-type text survive the USD-M projection.
Neither an observed page nor its samples authorize a current financial cut.
"""

from types import FunctionType
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from trader_domain.contract_family import ContractVenue
from trader_domain.venues import _NATIVE_SEGMENT_SUPPLIER, _native_segment_operations
from trader_domain.exchange_models import ID_MAX_LENGTH, SYMBOL_MAX_LENGTH
from trader_domain.funding_history import FUNDING_HISTORY_MAX_LIMIT, _number, _time

_SHA256_HEX_LENGTH: Final = 64


def _instrument(venue: object, symbol: object) -> None:
    if type(venue) is not ContractVenue:
        raise ValueError("USD-M funding history requires its exact segment")
    def original_segment_operations() -> tuple[FunctionType, FunctionType]:
        segment_role = _NATIVE_SEGMENT_SUPPLIER
        segment_size = 7
        if type(segment_role) is not tuple or len(segment_role) != segment_size:
            raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        segment_current = segment_role[0]
        if (
            type(segment_current) is not FunctionType
            or _native_segment_operations is not segment_current
            or segment_current.__code__ is not segment_role[1]
            or segment_current.__globals__ is not segment_role[2]
            or segment_current.__closure__ is not segment_role[3]
            or segment_current.__defaults__ is not segment_role[5]
            or segment_current.__kwdefaults__ is not segment_role[6]
            or len(segment_current.__closure__ or ()) != len(segment_role[4])
            or any(cell.cell_contents is not value for cell, value in zip(segment_current.__closure__ or (), segment_role[4], strict=True))
        ):
            raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        try:
            guard_operation, model_operation = segment_current()
        except ValueError as refusal:
            raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED") from refusal
        if type(guard_operation) is not FunctionType or type(model_operation) is not FunctionType:
            raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        return guard_operation, model_operation
    require_binance_segment, _ = original_segment_operations()
    try:
        require_binance_segment(venue)
    except ValueError:
        raise ValueError('USD-M funding history requires its exact segment') from None
    if venue is not ContractVenue.USD_M:
        raise ValueError("USD-M funding history requires its exact segment")
    if type(symbol) is not str:
        raise ValueError("USD-M funding history symbol must be native text")
    if (
        not symbol
        or len(symbol) > SYMBOL_MAX_LENGTH
        or symbol != symbol.upper()
        or not symbol.isprintable()
        or any(character.isspace() for character in symbol)
    ):
        raise ValueError("USD-M funding history symbol is invalid")


@dataclass(frozen=True, slots=True, kw_only=True)
class UsdFundingHistoryRequest:
    """One explicit inclusive window; zero time is retained as supplied."""

    venue: ContractVenue
    symbol: str
    limit: int
    start_ms: int | None = None
    end_ms: int | None = None

    def __post_init__(self) -> None:
        _instrument(self.venue, self.symbol)
        if type(self.limit) is not int or not 1 <= self.limit <= FUNDING_HISTORY_MAX_LIMIT:
            raise ValueError("USD-M funding history limit must be a native integer from 1 to 1000")
        for value in (self.start_ms, self.end_ms):
            if value is not None:
                _time(value)
        if self.start_ms is not None and self.end_ms is not None and self.start_ms > self.end_ms:
            raise ValueError("USD-M funding history window is reversed")


@dataclass(frozen=True, slots=True, kw_only=True)
class UsdFundingHistoryRow:
    """Known wire fields only; a rate type is never inferred or classified."""

    venue: ContractVenue
    symbol: str
    funding_time_ms: int
    funding_rate: Decimal
    mark_price: Decimal | None = None
    rate_type: str | None = None

    def __post_init__(self) -> None:
        _instrument(self.venue, self.symbol)
        _time(self.funding_time_ms)
        _number(self.funding_rate)
        if self.mark_price is not None:
            _number(self.mark_price, nonnegative=True)
        if self.rate_type is not None and (
            type(self.rate_type) is not str or len(self.rate_type) > ID_MAX_LENGTH
        ):
            raise ValueError("USD-M funding history rate type must be bounded native text")


@dataclass(frozen=True, slots=True, kw_only=True)
class UsdFundingHistoryPage:
    """A complete parsed page is not a claim of historical window coverage."""

    request: UsdFundingHistoryRequest
    rows: tuple[UsdFundingHistoryRow, ...]

    def __post_init__(self) -> None:
        if type(self.request) is not UsdFundingHistoryRequest or type(self.rows) is not tuple:
            raise ValueError("USD-M funding page requires its exact request and tuple")
        if len(self.rows) > self.request.limit:
            raise ValueError("USD-M funding page exceeds the requested limit")
        for row in self.rows:
            if type(row) is not UsdFundingHistoryRow:
                raise ValueError("USD-M funding page requires its exact rows")
            if row.venue is not self.request.venue or row.symbol != self.request.symbol:
                raise ValueError("USD-M funding row instrument differs from its request")
            if (
                self.request.start_ms is not None and row.funding_time_ms < self.request.start_ms
            ) or (self.request.end_ms is not None and row.funding_time_ms > self.request.end_ms):
                raise ValueError("USD-M funding row is outside the inclusive request window")


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class UsdFundingHistoryObservation:
    """Unqualified page/body samples; no UTC, currentness or prediction authority."""

    page: UsdFundingHistoryPage
    body_available_mono_ns: int
    page_accepted_mono_ns: int
    body_sha256: str

    def __post_init__(self) -> None:
        if type(self.page) is not UsdFundingHistoryPage:
            raise ValueError("USD-M funding observation requires its exact page")
        for value in (self.body_available_mono_ns, self.page_accepted_mono_ns):
            _time(value)
        if self.body_available_mono_ns > self.page_accepted_mono_ns:
            raise ValueError("USD-M funding observation samples are reversed")
        if (
            type(self.body_sha256) is not str
            or len(self.body_sha256) != _SHA256_HEX_LENGTH
            or any(character not in "0123456789abcdef" for character in self.body_sha256)
        ):
            raise ValueError("USD-M funding observation requires a lowercase SHA256 digest")

    def __repr__(self) -> str:
        return "UsdFundingHistoryObservation()"
