"""P5 E15 closed contract/mark history facts for outage catch-up; no matching authority."""

from dataclasses import dataclass, replace
from typing import Final, Protocol

from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractVenue
from trader_domain.mark_price_klines import MarkPriceBar, MarkPriceKlinePage
from trader_domain.market_models import MAX_INT64, KlineBar, KlinePage
from trader_domain.venues import InstrumentKey, require_binance_segment

GAP_MINUTE_MS: Final = 60_000
GAP_PAGE_LIMIT: Final = 499


class PaperGapHistoryUnavailableError(ValueError):
    """The observed history cannot prove the complete requested closed window."""


@dataclass(frozen=True, slots=True)
class PaperGapRange:
    """An explicit half-open window of whole one-minute bars, in exchange UTC.

    The caller retains its actual last-processed cut. This object does not claim
    that a partial minute or the complete restart gap has already been replayed.
    """

    key: InstrumentKey
    start_open_ms: int
    stop_open_ms: int

    def __post_init__(self) -> None:
        if type(self.key) is not InstrumentKey:
            raise TypeError("native gap instrument required")
        require_binance_segment(self.key.segment)
        for moment in (self.start_open_ms, self.stop_open_ms):
            if type(moment) is not int or not 0 <= moment <= MAX_INT64:
                raise ValueError("native bounded gap time required")
            if moment % GAP_MINUTE_MS:
                raise ValueError("gap window must name whole one-minute bars")
        if self.stop_open_ms < self.start_open_ms:
            raise ValueError("gap window regressed")

    @property
    def count(self) -> int:
        return (self.stop_open_ms - self.start_open_ms) // GAP_MINUTE_MS


@dataclass(frozen=True, slots=True)
class PaperGapBar:
    """The two original price paths; only the contract bar carries traded volume."""

    contract: KlineBar
    mark: MarkPriceBar

    def __post_init__(self) -> None:
        if type(self.contract) is not KlineBar or type(self.mark) is not MarkPriceBar:
            raise TypeError("native contract and price-only mark bars required")
        # Revalidate detached native records, including a tampered frozen instance.
        replace(self.contract)
        replace(self.mark)
        opening = self.contract.open_time_ms
        closing = opening + GAP_MINUTE_MS - 1
        if (
            opening % GAP_MINUTE_MS
            or self.contract.close_time_ms != closing
            or self.mark.open_time_ms != opening
            or self.mark.close_time_ms != closing
        ):
            raise PaperGapHistoryUnavailableError("contract and mark one-minute identities differ")
        for price in (
            self.contract.open,
            self.contract.high,
            self.contract.low,
            self.contract.close,
        ):
            if price <= 0:
                raise PaperGapHistoryUnavailableError("gap contract price is not positive")
            canonical_bytes(price)


@dataclass(frozen=True, slots=True)
class PaperGapHistory:
    """Complete aligned historical input, not a financial RESTORED or fill result."""

    window: PaperGapRange
    bars: tuple[PaperGapBar, ...]

    def __post_init__(self) -> None:
        if type(self.window) is not PaperGapRange:
            raise TypeError("native gap range required")
        replace(self.window)
        if type(self.bars) is not tuple or len(self.bars) != self.window.count:
            raise PaperGapHistoryUnavailableError("complete gap history required")
        for index, bar in enumerate(self.bars):
            if type(bar) is not PaperGapBar:
                raise TypeError("native paired gap bars required")
            replace(bar)
            if bar.contract.open_time_ms != self.window.start_open_ms + index * GAP_MINUTE_MS:
                raise PaperGapHistoryUnavailableError(
                    "gap history has a duplicate, hole or regression"
                )


class PaperGapReads(Protocol):
    """The existing public reads; composition supplies the real shared-budget client."""

    async def fetch_klines(
        self, venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
    ) -> KlinePage: ...

    async def fetch_mark_price_klines(
        self, venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
    ) -> MarkPriceKlinePage: ...
