"""P5 E15 real closed-bar history input for outage replay over an L0 public-read port."""

from dataclasses import replace
from typing import cast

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


class PaperGapHistoryLoader:
    """Load both original series completely, preserving the client's GET/error/clock policy.

    There is no retry or shorter-window fallback. No depth or volume is invented
    from mark OHLC. Adverse matching, funding and the atomic settlement consumer
    remain explicit dependencies of the complete outage replay.
    """

    def __init__(self, source: PaperGapReads) -> None:
        self.source = source

    async def read(self, window: PaperGapRange) -> PaperGapHistory:
        if type(window) is not PaperGapRange:
            raise TypeError("native gap range required")
        window = replace(window)
        if not window.count:
            return PaperGapHistory(window, ())
        contracts = await self._series(window, mark=False)
        marks = await self._series(window, mark=True)
        return PaperGapHistory(
            window,
            tuple(
                PaperGapBar(cast("KlineBar", contract), cast("MarkPriceBar", mark))
                for contract, mark in zip(contracts, marks, strict=True)
            ),
        )

    async def _series(
        self, window: PaperGapRange, *, mark: bool
    ) -> tuple[KlineBar | MarkPriceBar, ...]:
        cursor = window.stop_open_ms - 1
        found: list[KlineBar | MarkPriceBar] = []
        kind = "mark" if mark else "contract"
        while True:
            page = await self._page(window, cursor, mark=mark)
            if not page.bars:
                raise PaperGapHistoryUnavailableError(f"complete {kind} gap history unavailable")
            for bar in page.bars:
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
