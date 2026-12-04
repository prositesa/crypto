"""P5 E15 real closed-bar history input for outage replay over an L0 public-read port."""

from dataclasses import dataclass, replace
from typing import Protocol, cast, runtime_checkable

from trader_domain.clock import NS_PER_S, Clock
from trader_domain.mark_price_klines import MarkPriceBar, MarkPriceKlinePage
from trader_domain.market_models import KlineBar, KlinePage
from trader_domain.paper_gap import (
    GAP_MINUTE_MS,
    GAP_PAGE_LIMIT,
    PaperGapBar,
    PaperGapHistory,
    PaperGapHistoryUnavailableError,
    PaperGapRange,
    PaperGapReads,
)
from trader_domain.paper_ports import PaperSaved, PaperTransition
from trader_domain.venue_gap import GapFundingPrint


@dataclass(frozen=True, slots=True)
class GapReplayBounds:
    """Explicit finite input/CPU bounds, never a claim of complete outage coverage."""

    max_bars: int
    max_pages: int
    max_rows: int
    max_funding_prints: int

    def __post_init__(self) -> None:
        if any(
            type(value) is not int or value <= 0
            for value in (self.max_bars, self.max_pages, self.max_rows, self.max_funding_prints)
        ):
            raise ValueError("positive explicit gap replay bounds required")


@dataclass(frozen=True, slots=True)
class PaperGapReconstruction:
    """One economic request anchored to an original saved cut and exchange window."""

    saved: PaperSaved
    window: PaperGapRange
    bounds: GapReplayBounds

    def __post_init__(self) -> None:
        if (
            type(self.saved) is not PaperSaved
            or type(self.window) is not PaperGapRange
            or type(self.bounds) is not GapReplayBounds
        ):
            raise TypeError("original typed gap request/cut/bounds required")


@dataclass(frozen=True, slots=True)
class PaperGapFundingHistory:
    """Original producer's complete actual prints for exactly this requested window.

    An empty tuple is an explicit source result, never an inferred absence of funding.
    This does not certify partial-minute, FM2, or overall result quality coverage.
    """

    window: PaperGapRange
    prints: tuple[GapFundingPrint, ...]


@runtime_checkable
class PaperGapDeadlineStore(Protocol):
    async def commit_with_deadline(
        self, transition: PaperTransition, *, deadline_ns: int
    ) -> PaperSaved:
        """Same original Store; H belongs to its original owner's clock domain."""
        ...


class PaperGapFundingSource(Protocol):
    async def read(
        self, window: PaperGapRange, *, deadline_ns: int, max_prints: int
    ) -> PaperGapFundingHistory | None:
        """Return actual complete window input, or None when coverage is unavailable."""
        ...


@dataclass(slots=True)
class GapReadBudget:
    """Same caller clock/H across every history dispatch, decode and funding read."""

    clock: Clock
    deadline_ns: int
    bounds: GapReplayBounds
    pages: int = 0
    rows: int = 0

    def check(self) -> None:
        if type(self.deadline_ns) is not int or self.deadline_ns < 0:
            raise ValueError("original absolute gap replay deadline required")
        if self.clock.monotonic_ns() >= self.deadline_ns:
            raise TimeoutError("PAPER_GAP_REPLAY_DEADLINE")

    def remaining(self) -> float:
        self.check()
        return (self.deadline_ns - self.clock.monotonic_ns()) / NS_PER_S

    def page(self) -> None:
        self.check()
        if self.pages >= self.bounds.max_pages:
            raise PaperGapHistoryUnavailableError("gap history page bound reached")
        self.pages += 1

    def row(self) -> None:
        self.check()
        if self.rows >= self.bounds.max_rows:
            raise PaperGapHistoryUnavailableError("gap history row bound reached")
        self.rows += 1


def _page_budget(budget: GapReadBudget | None) -> None:
    if budget is not None:
        budget.page()


def _check_budget(budget: GapReadBudget | None) -> None:
    if budget is not None:
        budget.check()


def _row_budget(budget: GapReadBudget | None) -> None:
    if budget is not None:
        budget.row()


class PaperGapHistoryLoader:
    """Load both original series completely, preserving the client's GET/error/clock policy.

    There is no retry or shorter-window fallback. No depth or volume is invented
    from mark OHLC. Adverse matching, funding and the atomic settlement consumer
    remain explicit dependencies of the complete outage replay.
    """

    def __init__(self, source: PaperGapReads) -> None:
        self.source = source

    async def read(
        self, window: PaperGapRange, *, budget: GapReadBudget | None = None
    ) -> PaperGapHistory:
        if type(window) is not PaperGapRange:
            raise TypeError("native gap range required")
        window = replace(window)
        if budget is not None:
            budget.check()
            if window.count > budget.bounds.max_bars:
                raise PaperGapHistoryUnavailableError("gap history bar bound reached")
        if not window.count:
            return PaperGapHistory(window, ())
        contracts = await self._series(window, mark=False, budget=budget)
        marks = await self._series(window, mark=True, budget=budget)
        return PaperGapHistory(
            window,
            tuple(
                PaperGapBar(cast("KlineBar", contract), cast("MarkPriceBar", mark))
                for contract, mark in zip(contracts, marks, strict=True)
            ),
        )

    async def _series(
        self, window: PaperGapRange, *, mark: bool, budget: GapReadBudget | None
    ) -> tuple[KlineBar | MarkPriceBar, ...]:
        cursor = window.stop_open_ms - 1
        found: list[KlineBar | MarkPriceBar] = []
        kind = "mark" if mark else "contract"
        while True:
            _page_budget(budget)
            page = await self._page(window, cursor, mark=mark)
            _check_budget(budget)
            if not page.bars:
                raise PaperGapHistoryUnavailableError(f"complete {kind} gap history unavailable")
            for bar in page.bars:
                _row_budget(budget)
                if (mark and type(bar) is not MarkPriceBar) or (
                    not mark and type(bar) is not KlineBar
                ):
                    raise TypeError("native history bar required")
                replace(bar)
                if (
                    bar.open_time_ms % GAP_MINUTE_MS
                    or bar.close_time_ms != bar.open_time_ms + GAP_MINUTE_MS - 1
                    or bar.open_time_ms > cursor
                ):
                    raise PaperGapHistoryUnavailableError(
                        f"{kind} history is outside requested page"
                    )
                if bar.open_time_ms >= window.start_open_ms:
                    found.append(bar)
            oldest = page.bars[0].open_time_ms
            if oldest <= window.start_open_ms:
                break
            if len(page.bars) < GAP_PAGE_LIMIT:
                # The original port defines a short page as the complete available history.
                raise PaperGapHistoryUnavailableError(f"complete {kind} gap history unavailable")
            cursor = oldest - 1
        found.sort(key=lambda bar: bar.open_time_ms)
        if len(found) != window.count or any(
            bar.open_time_ms != window.start_open_ms + index * GAP_MINUTE_MS
            for index, bar in enumerate(found)
        ):
            raise PaperGapHistoryUnavailableError(f"{kind} gap history has a hole or duplicate")
        return tuple(found)

    async def _page(
        self, window: PaperGapRange, cursor: int, *, mark: bool
    ) -> KlinePage | MarkPriceKlinePage:
        raw: KlinePage | MarkPriceKlinePage
        if mark:
            raw = await self.source.fetch_mark_price_klines(
                window.key.segment, window.key.symbol, "1m", GAP_PAGE_LIMIT, cursor
            )
            if type(raw) is not MarkPriceKlinePage:
                raise TypeError("native mark history page required")
        else:
            raw = await self.source.fetch_klines(
                window.key.segment, window.key.symbol, "1m", GAP_PAGE_LIMIT, cursor
            )
            if type(raw) is not KlinePage:
                raise TypeError("native contract history page required")
        page = replace(raw)
        if (
            page.venue is not window.key.segment
            or page.symbol != window.key.symbol
            or page.interval != "1m"
            or page.requested_limit != GAP_PAGE_LIMIT
            or page.end_ms != cursor
            or type(page.forming_dropped) is not bool
        ):
            raise PaperGapHistoryUnavailableError("history request identity differs")
        return page
