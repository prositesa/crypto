"""Read-only Phase3 market/owned exchange-clock composition for Paper."""

from dataclasses import dataclass

from trader.adapters.paper.state import PaperOperationClock
from trader_domain.clock import Clock
from trader_domain.clock_service import OwnedExchangeTime
from trader_domain.market_models import SymbolSnapshot
from trader_domain.market_ports import MarketView
from trader_domain.market_quality import SymbolVerdict, VerdictStatus
from trader_domain.order_book import BookState, BookView
from trader_domain.paper_ports import PaperContractPrices, PaperContractPrint, PaperEngineRecord
from trader_domain.venue_core import LiquidityLevel, MarketFrame
from trader_domain.venue_profile import VenueProfile

# Original immutable DATA, captured together by the market producer. This tuple
# issues no Source/quality authority and creates no keeper or book implementation.
type CapturedMarketInputs = tuple[
    SymbolSnapshot | None, BookView | None, PaperContractPrint | None, SymbolVerdict | None
]


class PaperMarketUnavailableError(ValueError):
    """The selected listing or book is actually absent at the original market read."""


@dataclass(frozen=True, slots=True)
class PaperObservation:
    frame: MarketFrame
    book_update_id: int
    mark_event_ms: int
    contract_event_ms: int
    new_book: bool


class PaperMarket:
    def __init__(
        self,
        view: MarketView,
        clock: Clock,
        exchange_time: OwnedExchangeTime,
        contract_prices: PaperContractPrices,
    ) -> None:
        self.view, self.clock, self.exchange_time = view, clock, exchange_time
        self.contract_prices = contract_prices

    def capture_clock(self) -> PaperOperationClock:
        # A detached ClockOffsetSnapshot cannot replace this actual owned facade.
        estimate = self.exchange_time.estimate()
        if not estimate.usable_for_signing:
            raise ValueError("owned exchange-time correction unavailable")
        return PaperOperationClock(self.exchange_time.corrected_utc_ns(), self.clock.monotonic_ns())

    def _require_verdict(
        self, profile: VenueProfile, captured: CapturedMarketInputs | None
    ) -> None:
        key = profile.key
        verdict = None if captured is None else captured[3]
        if captured is None:
            verdict = self.view.verdict(key.symbol)
        if verdict is None:
            raise PaperMarketUnavailableError("original captured market verdict is unavailable")
        if captured is not None and (
            verdict.symbol != key.symbol or verdict.family is not profile.family
        ):
            raise ValueError("captured market verdict belongs to another listing")
        if (
            verdict.status not in {VerdictStatus.PASS, VerdictStatus.WARN}
            or verdict.provisional
            or verdict.excluded
            or not verdict.gate_open
            or not verdict.book_judged
        ):
            raise ValueError("Phase3 market verdict does not permit current Paper matching")

    def observation(
        self,
        profile: VenueProfile,
        prior: PaperEngineRecord,
        clock: PaperOperationClock,
        *,
        max_age_ns: int,
        captured: CapturedMarketInputs | None = None,
    ) -> PaperObservation:
        key = profile.key
        snapshot, book, contract, _verdict = (
            (
                self.view.symbol(key.symbol),
                self.view.book(key.symbol, None),
                self.contract_prices.latest(key),
                None,
            )
            if captured is None
            else captured
        )
        if snapshot is not None and (
            snapshot.record.venue is not key.segment
            or snapshot.record.symbol != key.symbol
            or snapshot.record.family is not profile.family
        ):
            raise ValueError("exact listing snapshot and book are required")
        if snapshot is None or book is None:
            raise PaperMarketUnavailableError("exact listing snapshot and book are required")
        if type(contract) is not PaperContractPrint:
            raise ValueError("exact original native contract-price publication required")
        contract = PaperContractPrint.model_validate(dict(vars(contract)), strict=True)
        mark = snapshot.mark
        top = snapshot.top
        if (
            mark is None
            or top is None
            or snapshot.mark_received_mono_ns is None
            or snapshot.top_received_mono_ns is None
            or contract.key != key
        ):
            raise ValueError("actual mark, top and contract-price publications are required")
        now = clock.monotonic_ns()
        if any(
            not 0 <= now - stamp <= max_age_ns
            for stamp in (
                snapshot.mark_received_mono_ns,
                snapshot.top_received_mono_ns,
                contract.received_mono_ns,
            )
        ):
            raise ValueError("market publication is stale or from another monotonic chronology")
        if (
            mark.event_ms * 1_000_000 > clock.now_utc_ns()
            or contract.event_ms * 1_000_000 > clock.now_utc_ns()
        ):
            raise ValueError("future native market event")
        if (
            book.symbol != key.symbol
            or book.state not in {BookState.SEEDED, BookState.SYNCED}
            or book.last_update_id != snapshot.book_last_update_id
            or not book.bids
            or not book.asks
            or top.update_id < book.last_update_id
        ):
            raise ValueError("book/top lineage is unavailable or inconsistent")
        self._require_verdict(profile, captured)
        if prior.mark_event_ms is not None and mark.event_ms < prior.mark_event_ms:
            raise ValueError("mark publication regressed across committed state")
        if prior.contract_event_ms is not None and contract.event_ms < prior.contract_event_ms:
            raise ValueError("contract-price publication regressed across committed state")
        new_book = prior.book_update_id != book.last_update_id
        if prior.book_update_id is not None and book.last_update_id < prior.book_update_id:
            raise ValueError("book identity regressed")
        sequence = 0 if prior.frame is None else prior.frame.sequence + 1
        frame = MarketFrame(
            sequence,
            clock.now_utc_ns(),
            mark.mark,
            contract.price,
            tuple(LiquidityLevel(p, q) for p, q in book.bids),
            tuple(LiquidityLevel(p, q) for p, q in book.asks),
        )
        if (
            not new_book
            and prior.frame is not None
            and (frame.bids != prior.frame.bids or frame.asks != prior.frame.asks)
        ):
            raise ValueError("same book identity changed bytes")
        return PaperObservation(
            frame, book.last_update_id, mark.event_ms, contract.event_ms, new_book
        )
