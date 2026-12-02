"""One-shot LONG CRP3 maker price from the original fresh measured BBO.

P10-CRP3-MAKER-BID-20261203 selects the exact best bid at FIRE. The immutable
quote has no update/reprice operation. Original Risk, tick/GTX/protection,
slippage, authority and the original order TTL/expiry remain their owners'
checks. This DATA value grants no execution or publication authority.

The caller supplies FIRE availability in the same original UTC-ns coordinate
as TopSample, its actual policy.book_terms.max_price_age_ns and source reference.
No clock, market query, candle/last/ask fallback or new age default exists here.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from trader_domain.market_models import MAX_INT64
from trader_domain.risk_inputs import LiquiditySource

if TYPE_CHECKING:
    from decimal import Decimal

    from trader_domain.risk_inputs import MarketFacts, TopSample
    from trader_domain.venues import InstrumentKey


class Crp3EntryUnavailableReason(StrEnum):
    MARKET_MISSING = "MARKET_MISSING"
    INSTRUMENT_MISMATCH = "INSTRUMENT_MISMATCH"
    BBO_PROXY = "BBO_PROXY"
    TOP_MISSING = "TOP_MISSING"
    PRICE_AGE_UNKNOWN = "PRICE_AGE_UNKNOWN"
    TOP_FUTURE = "TOP_FUTURE"
    TOP_STALE = "TOP_STALE"


@dataclass(frozen=True, slots=True, kw_only=True)
class Crp3EntryQuote:
    """The original selected snapshot; entry_price is never recomputed or rounded."""

    instrument: InstrumentKey
    top: TopSample
    fire_available_ns: int
    source_ref: str

    @property
    def entry_price(self) -> Decimal:
        return self.top.best_bid


@dataclass(frozen=True, slots=True, kw_only=True)
class Crp3EntryUnavailable:
    """Explicit missing usable BBO DATA, retaining the observed sample if present."""

    reason: Crp3EntryUnavailableReason
    instrument: InstrumentKey
    top: TopSample | None
    fire_available_ns: int
    source_ref: str


def _check_coordinates(
    fire_available_ns: object, max_price_age_ns: object, source_ref: object
) -> None:
    if (
        not isinstance(fire_available_ns, int)
        or isinstance(fire_available_ns, bool)
        or not 0 <= fire_available_ns <= MAX_INT64
    ):
        raise ValueError("FIRE availability must be an original nonnegative UTC-ns moment")
    if max_price_age_ns is not None and (
        not isinstance(max_price_age_ns, int)
        or isinstance(max_price_age_ns, bool)
        or max_price_age_ns < 0
    ):
        raise ValueError("the supplied price age must be nonnegative or explicitly unknown")
    if not isinstance(source_ref, str) or not source_ref.strip():
        raise ValueError("an original FIRE source reference is required")


def select_crp3_maker_entry(
    market: MarketFacts | None,
    *,
    instrument: InstrumentKey,
    fire_available_ns: int,
    max_price_age_ns: int | None,
    source_ref: str,
) -> Crp3EntryQuote | Crp3EntryUnavailable:
    """Choose once from matching measured facts, using the original closed freshness bound."""
    _check_coordinates(fire_available_ns, max_price_age_ns, source_ref)
    top = None if market is None else market.liquidity.top
    if market is None:
        reason = Crp3EntryUnavailableReason.MARKET_MISSING
    elif market.key != instrument:
        reason = Crp3EntryUnavailableReason.INSTRUMENT_MISMATCH
    elif market.liquidity.source is LiquiditySource.LIQUIDITY_PROXY:
        reason = Crp3EntryUnavailableReason.BBO_PROXY
    elif top is None:
        reason = Crp3EntryUnavailableReason.TOP_MISSING
    elif max_price_age_ns is None:
        reason = Crp3EntryUnavailableReason.PRICE_AGE_UNKNOWN
    elif fire_available_ns < top.as_of_utc_ns:
        reason = Crp3EntryUnavailableReason.TOP_FUTURE
    elif fire_available_ns - top.as_of_utc_ns > max_price_age_ns:
        reason = Crp3EntryUnavailableReason.TOP_STALE
    else:
        return Crp3EntryQuote(
            instrument=instrument,
            top=top,
            fire_available_ns=fire_available_ns,
            source_ref=source_ref,
        )
    return Crp3EntryUnavailable(
        reason=reason,
        instrument=instrument,
        top=top,
        fire_available_ns=fire_available_ns,
        source_ref=source_ref,
    )
