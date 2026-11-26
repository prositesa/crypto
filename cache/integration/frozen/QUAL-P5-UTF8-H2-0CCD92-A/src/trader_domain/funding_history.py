"""Bounded COIN-M settlement-history facts, without current or prediction authority.

The page retains the request and the known wire projection in arrival order. It does not
claim coverage, classify settlement types or attach a knowledge/observation clock.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    DECIMAL_MAX_EXPONENT,
    ID_MAX_LENGTH,
    SYMBOL_MAX_LENGTH,
)
from trader_domain.market_models import MAX_INT64
from trader_domain.venues import require_binance_segment

_BODY_SHA256_HEX_CHARS: Final = 64

FUNDING_HISTORY_MAX_LIMIT: Final = 1000
"""Documented maximum rows in one COIN-M funding-history request, not a risk limit."""


def _instrument(venue: object, symbol: object) -> None:
    """Refuse foreign types before invoking symbol protocols."""
    if type(venue) is not ContractVenue:
        raise ValueError("funding history requires COIN-M")
    try:
        require_binance_segment(venue)
    except ValueError:
        raise ValueError("funding history requires COIN-M") from None
    if venue is not ContractVenue.COIN_M:
        raise ValueError("funding history requires COIN-M")
    if type(symbol) is not str:
        raise ValueError("funding history symbol must be native text")
    if (
        not symbol
        or len(symbol) > SYMBOL_MAX_LENGTH
        or symbol != symbol.upper()
        or not symbol.isprintable()
        or any(char.isspace() for char in symbol)
    ):
        raise ValueError("funding history symbol is invalid")


def _time(value: object) -> None:
    """Use the existing nonnegative int64 representation, without a clock comparison."""
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise ValueError("funding history time must be a native nonnegative int64")


def _number(value: object, *, nonnegative: bool = False) -> None:
    """Preserve finite Decimal scale/sign within the original representation bounds."""
    if type(value) is not Decimal or not value.is_finite():
        raise ValueError("funding history number must be a native finite Decimal")
    if (
        len(value.as_tuple().digits) > DECIMAL_MAX_DIGITS
        or abs(value.adjusted()) > DECIMAL_MAX_EXPONENT
        or (nonnegative and value < 0)
    ):
        raise ValueError("funding history number exceeds representation bounds")


@dataclass(frozen=True, slots=True, kw_only=True)
class FundingHistoryRequest:
    """One explicit, inclusive bounded COIN-M request; zero time is not absence."""

    venue: ContractVenue
    symbol: str
    limit: int
    start_ms: int | None = None
    end_ms: int | None = None

    def __post_init__(self) -> None:
        """Validate exact native inputs before their comparison or string methods."""
        _instrument(self.venue, self.symbol)
        if type(self.limit) is not int or not 1 <= self.limit <= FUNDING_HISTORY_MAX_LIMIT:
            raise ValueError("funding history limit must be a native integer from 1 to 1000")
        for value in (self.start_ms, self.end_ms):
            if value is not None:
                _time(value)
        if self.start_ms is not None and self.end_ms is not None and self.start_ms > self.end_ms:
            raise ValueError("funding history time window is reversed")


@dataclass(frozen=True, slots=True, kw_only=True)
class FundingHistoryRow:
    """One supplied history row; rate_type is opaque text, never an enum verdict."""

    venue: ContractVenue
    symbol: str
    funding_time_ms: int
    funding_rate: Decimal
    mark_price: Decimal | None = None
    rate_type: str | None = None

    def __post_init__(self) -> None:
        """Refuse malformed factual values without coercion or scalar reduction."""
        _instrument(self.venue, self.symbol)
        _time(self.funding_time_ms)
        _number(self.funding_rate)
        if self.mark_price is not None:
            _number(self.mark_price, nonnegative=True)
        if self.rate_type is not None and (
            type(self.rate_type) is not str or len(self.rate_type) > ID_MAX_LENGTH
        ):
            raise ValueError("funding history rate type must be bounded native text")


@dataclass(frozen=True, slots=True, kw_only=True)
class FundingHistoryPage:
    """Detached history rows, preserving order and every duplicate without coverage claims."""

    request: FundingHistoryRequest
    rows: tuple[FundingHistoryRow, ...]

    def __post_init__(self) -> None:
        """Reject count/shape before traversal, then instrument and inclusive-window mismatch."""
        if type(self.request) is not FundingHistoryRequest or type(self.rows) is not tuple:
            raise ValueError("funding history page requires native request and tuple")
        if len(self.rows) > self.request.limit:
            raise ValueError("funding history page exceeds requested limit")
        for row in self.rows:
            if type(row) is not FundingHistoryRow:
                raise ValueError("funding history page requires native rows")
            if row.venue is not self.request.venue or row.symbol != self.request.symbol:
                raise ValueError("funding history row instrument differs from request")
            if (
                self.request.start_ms is not None and row.funding_time_ms < self.request.start_ms
            ) or (self.request.end_ms is not None and row.funding_time_ms > self.request.end_ms):
                raise ValueError("funding history row is outside requested window")


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class FundingHistoryObservation:
    """Supplied unqualified historical-page/body facts; no provenance or Clock authority.

    A numeric order check does not prove that the two samples use the same Clock coordinate.
    The record does not authorize currentness, UTC, prediction, publication or risk ingestion.
    """

    page: FundingHistoryPage
    body_available_mono_ns: int
    page_accepted_mono_ns: int
    body_sha256: str

    def __post_init__(self) -> None:
        """Refuse foreign fields before their protocols; keep fixed, payload-free errors."""
        if type(self.page) is not FundingHistoryPage:
            raise ValueError("history observation requires a native page")
        if any(
            type(value) is not int
            for value in (self.body_available_mono_ns, self.page_accepted_mono_ns)
        ):
            raise ValueError("history observation requires native integer samples")
        if self.body_available_mono_ns > self.page_accepted_mono_ns:
            raise ValueError("history observation samples are reversed")
        if (
            type(self.body_sha256) is not str
            or len(self.body_sha256) != _BODY_SHA256_HEX_CHARS
            or any(char not in "0123456789abcdef" for char in self.body_sha256)
        ):
            raise ValueError("history observation requires a lowercase SHA256 digest")

    def __repr__(self) -> str:
        """Omit page, request, rates, digest and samples from incidental descriptions."""
        return "FundingHistoryObservation()"
