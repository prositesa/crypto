"""Original RAW trade observations from the existing finite hub subscription.

This projects exchange DATA and preserves sticky continuity/receipt/clock facts.
It neither opens a stream nor reconstructs depth from a BBO. T2 application still
needs the producer's immutable original full-book/mark capture at this receipt;
reading the latest mutable market view after queueing cannot supply that fact.
Live stream normal volume is the original nq, never a fallback to full q.
Both original quantities remain on DATA for audit; archive/header interpretation
is outside this reader. No financial, learning-quality, backfill or order
permission is issued here.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from trader.marketdata.events import (
    MarketEvent,
    MarketEventKind,
    NativeDataKind,
    NativeGap,
    NativeGapReason,
)
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.exchange_models import Side
from trader_domain.risk_intent import RiskBook
from trader_domain.trade_display import AggregateTrade
from trader_domain.venue_core import CoreTrade

if TYPE_CHECKING:
    from collections.abc import Mapping
    from decimal import Decimal

    from trader.marketdata.paper_capture import RawPaperCapture
    from trader_domain.paper_capture import CapturedMarketInputs

    from trader.marketdata.events import (
        EventSubscription,
        NativeData,
        NativeDataKey,
    )
    from trader_domain.clock import Clock, OffsetObservation
    from trader_domain.market_models import StreamHost
    from trader_domain.venue_models import VenueScope
    from trader_domain.venues import InstrumentKey


class PaperTradeUnavailable(StrEnum):
    CONTINUITY = "CONTINUITY"
    RECEIPT_AGE = "RECEIPT_AGE"
    HOST = "HOST"
    CLOCK = "CLOCK"
    NORMAL_QUANTITY = "NORMAL_QUANTITY"
    NO_NORMAL_VOLUME = "NO_NORMAL_VOLUME"


@dataclass(frozen=True, slots=True)
class PaperTradeObservation:
    key: InstrumentKey
    data: NativeData | None
    gap: NativeGap | None
    trade: CoreTrade | None
    clock_projection: OffsetObservation | None
    blocked_series: frozenset[NativeDataKey]
    unavailable: tuple[PaperTradeUnavailable, ...]
    paper_capture: RawPaperCapture | None = None
    paper_capture_error: Exception | None = None

    def captured_inputs(self) -> Mapping[InstrumentKey, CapturedMarketInputs]:
        """An explicit missing capture never selects the legacy latest-view path.

        Keep the original RAW trade available for durable economic duplicate
        lookup. A new application will refuse the empty capture before matching.
        Read errors remain on the original capture/error fields for the caller.
        """
        capture = self.paper_capture
        if capture is None or self.paper_capture_error is not None:
            return {}
        return capture.inputs


def _normal_quantity(
    raw: AggregateTrade,
) -> tuple[Decimal | None, PaperTradeUnavailable | None]:
    normal = raw.normal_quantity
    if normal is None:
        return None, PaperTradeUnavailable.NORMAL_QUANTITY
    if (
        not normal.is_finite()
        or not raw.quantity.is_finite()
        or normal < 0
        or normal > raw.quantity
    ):
        raise ValueError("normal quantity must be between zero and original full quantity")
    if normal == 0:
        return None, PaperTradeUnavailable.NO_NORMAL_VOLUME
    return normal, None


class PaperTradeReader:
    """Own only the supplied hub subscription; preserve its original delivery order.

    Source composition supplies the actual segment, keys, host and freshness
    bound. A caller closes this reader to retire only this subscription. There
    is no second queue, clock estimator, latest-price fallback or replay ACK.
    """

    def __init__(
        self,
        subscription: EventSubscription,
        scope: VenueScope,
        keys: tuple[InstrumentKey, ...],
        clock: Clock,
        *,
        expected_host: StreamHost,
        max_age_ns: int,
    ) -> None:
        if scope.book is not RiskBook.PAPER or not keys:
            raise ValueError("explicit PAPER scope and original instrument keys required")
        selected = {key.symbol: key for key in keys}
        if len(selected) != len(keys) or any(key.segment is not scope.segment for key in keys):
            raise ValueError("each PAPER symbol has one actual instrument in its segment")
        if subscription.symbols != frozenset(selected):
            raise ValueError("the original finite subscription must cover these PAPER symbols")
        if type(max_age_ns) is not int or max_age_ns <= 0:
            raise ValueError("original positive market freshness bound required")
        self._subscription, self._scope, self._keys = subscription, scope, selected
        self._clock, self._host, self._max_age = clock, expected_host, max_age_ns

    def close(self) -> None:
        self._subscription.close()

    def _remaining(self, deadline_ns: int) -> float:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("original absolute market consumer deadline required")
        remaining = deadline_ns - self._clock.monotonic_ns()
        if remaining <= 0:
            raise TimeoutError("original market consumer deadline expired")
        return remaining / NS_PER_S

    async def read(self, *, deadline_ns: int) -> PaperTradeObservation | None:
        remaining = self._remaining(deadline_ns)
        event: MarketEvent | None = None
        try:
            async with asyncio.timeout(remaining):
                event = await self._subscription.get()
            self._remaining(deadline_ns)
            return self.project(event)
        except BaseException as error:
            if event is not None:
                try:
                    self._lost(event)
                except BaseException as cleanup:  # noqa: BLE001 -- Retain both the original interruption and failed loss recording.
                    raise BaseExceptionGroup(
                        "PAPER read failure and original subscription loss recording failure",
                        [error, cleanup],
                    ) from None
            raise

    def _lost(self, event: MarketEvent) -> None:
        """Retain a real post-dequeue loss on this SAME subscription before rethrowing.

        The original frame/receipt remain on GAP. This is local consumer loss,
        not a broker-wide fault or a backfill/quality acknowledgement.
        """
        data = event.native
        if data is None or data.key.kind is not NativeDataKind.AGGREGATE_TRADE:
            return
        now = self._clock.monotonic_ns()
        gap = NativeGap(
            key=data.key,
            reason=NativeGapReason.SUBSCRIBER_LOSS,
            at_mono_ns=now,
            connection=data.origin.connection,
            generation=data.origin.generation,
            origin=data.origin,
        )
        self._subscription.deliver(
            MarketEvent(
                kind=MarketEventKind.GAP,
                as_of_mono_ns=now,
                symbol=data.key.symbol,
                gap=gap,
                detail="PAPER consumer failed after dequeue",
            )
        )

    def _blocked(self, symbol: str) -> frozenset[NativeDataKey]:
        return frozenset(
            key
            for key in self._subscription.incomplete_keys()
            if key.symbol == symbol and key.kind is NativeDataKind.AGGREGATE_TRADE
        )

    def _gap(self, event: MarketEvent, key: InstrumentKey) -> PaperTradeObservation | None:
        gap = event.gap
        if gap is None or gap.key.kind is not NativeDataKind.AGGREGATE_TRADE:
            return None
        return PaperTradeObservation(
            key,
            None,
            gap,
            None,
            None,
            self._blocked(key.symbol),
            (PaperTradeUnavailable.CONTINUITY,),
        )

    def _availability(
        self, data: NativeData, blocked: frozenset[NativeDataKey]
    ) -> tuple[OffsetObservation | None, tuple[PaperTradeUnavailable, ...]]:
        origin = data.origin
        problems: list[PaperTradeUnavailable] = []
        if blocked:
            problems.append(PaperTradeUnavailable.CONTINUITY)
        age = self._clock.monotonic_ns() - origin.receipt.mono_ns
        if not 0 <= age <= self._max_age:
            problems.append(PaperTradeUnavailable.RECEIPT_AGE)
        if origin.host is not self._host:
            problems.append(PaperTradeUnavailable.HOST)
        projection = None
        if origin.clock is not None:
            projection = origin.clock.project(
                host_utc_ns=origin.receipt.utc_ns, monotonic_ns=origin.receipt.mono_ns
            )
        if projection is None or not projection.estimate.usable_for_signing:
            problems.append(PaperTradeUnavailable.CLOCK)
        return projection, tuple(problems)

    def project(self, event: MarketEvent) -> PaperTradeObservation | None:
        """Project one delivered record; notification alone never clears a gap."""
        key = None if event.symbol is None else self._keys.get(event.symbol)
        if key is None:
            return None
        blocked = self._blocked(key.symbol)
        if event.kind is MarketEventKind.GAP:
            return self._gap(event, key)
        data = event.native
        if data is None or data.key.kind is not NativeDataKind.AGGREGATE_TRADE:
            return None
        raw = data.value
        if not isinstance(raw, AggregateTrade):
            raise TypeError("original aggregate print required")
        normal, quantity_reason = _normal_quantity(raw)
        projection, problems = self._availability(data, blocked)
        if quantity_reason is not None:
            problems = (*problems, quantity_reason)
        trade = (
            None
            if problems or normal is None
            else CoreTrade(
                sequence=raw.aggregate_id,
                event_utc_ns=raw.trade_ms * NS_PER_MS,
                price=raw.price,
                quantity=normal,
                aggressor=Side.SELL if raw.buyer_maker else Side.BUY,
                source_event_ref=f"aggTrade:{self._scope.segment.value}:{raw.symbol}:{raw.aggregate_id}",
            )
        )
        return PaperTradeObservation(
            key,
            data,
            None,
            trade,
            projection,
            blocked,
            tuple(problems),
            event.paper_capture,
            event.paper_capture_error,
        )
