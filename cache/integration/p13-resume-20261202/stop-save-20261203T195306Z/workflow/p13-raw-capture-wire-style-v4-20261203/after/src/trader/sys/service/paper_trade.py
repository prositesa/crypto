"""One owned capture hook and finite subscription on the original market hub.

The caller retains each original observation while applying it through the native
financial Source. This resource neither matches nor writes a Store or creates a
worker, market hub, clock estimate or continuity acknowledgement.
"""

from __future__ import annotations

from collections.abc import Callable, Collection
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from trader.adapters.paper.feed import PaperTradeReader
from trader.marketdata.events import MarketEventKind
from trader.marketdata.paper_capture import RawPaperCollector

if TYPE_CHECKING:
    from trader.adapters.paper.feed import PaperTradeObservation
    from trader.marketdata.events import EventSubscription, NativeData, NativeDataKind
    from trader.marketdata.feeds import FeedPolicy
    from trader.marketdata.paper_capture import BookOrigin, RawPaperCapture
    from trader_domain.clock import Clock
    from trader_domain.market_models import StreamHost
    from trader_domain.market_ports import MarketView
    from trader_domain.market_source import OwnedContractPrice
    from trader_domain.order_book import BookView
    from trader_domain.paper_ports import PaperContractPrices
    from trader_domain.venue_models import VenueScope
    from trader_domain.venues import InstrumentKey


type PaperCaptureCallback = Callable[[NativeData], RawPaperCapture]


class PaperCaptureHub(Protocol):
    """Public operations of the same original broker/keeper, with hook custody."""

    def compare_paper_capture(
        self,
        expected: PaperCaptureCallback | None,
        replacement: PaperCaptureCallback | None,
    ) -> bool: ...

    def paper_book_origin(self, key: InstrumentKey, book: BookView) -> BookOrigin | None: ...

    def subscribe_events(
        self,
        kinds: Collection[MarketEventKind],
        symbols: Collection[str] | None,
        maxlen: int,
        policy: FeedPolicy,
    ) -> EventSubscription: ...


def _require_capture_swap(
    hub: PaperCaptureHub,
    expected: PaperCaptureCallback | None,
    replacement: PaperCaptureCallback | None,
    *,
    message: str,
) -> None:
    if not hub.compare_paper_capture(expected, replacement):
        raise RuntimeError(message)


@dataclass(frozen=True, slots=True)
class _HubCaptureOrigins:
    hub: PaperCaptureHub

    def book_origin(self, key: InstrumentKey, book: BookView) -> BookOrigin | None:
        return self.hub.paper_book_origin(key, book)

    def native_origin(self, key: InstrumentKey, kind: NativeDataKind) -> NativeData | None:
        # Optional original audit joins are not supplied by the public hub yet.
        # The immutable snapshot's own original reception stamps stay authoritative.
        del key, kind
        return None

    def contract_origin(self, key: InstrumentKey) -> OwnedContractPrice | None:
        del key
        return None


@dataclass(frozen=True, slots=True)
class PaperCaptureLimits:
    expected_host: StreamHost
    max_age_ns: int
    max_keys: int
    maxlen: int
    policy: FeedPolicy


class PaperTradeCapture:
    """Own one hook/subscription, without replacing or detaching another owner."""

    def __init__(
        self,
        hub: PaperCaptureHub,
        view: MarketView,
        prices: PaperContractPrices,
        observation_keys: Callable[[], tuple[InstrumentKey, ...]],
        scope: VenueScope,
        clock: Clock,
        limits: PaperCaptureLimits,
    ) -> None:
        keys = observation_keys()
        if len(keys) > limits.max_keys:
            raise ValueError("original observation scope exceeds the capture allocation")
        collector = RawPaperCollector(
            view,
            prices,
            observation_keys,
            max_keys=limits.max_keys,
            origins=_HubCaptureOrigins(hub),
        )
        # Keep THIS bound method object once for both original CAS operations.
        callback: PaperCaptureCallback = collector.capture
        subscription = hub.subscribe_events(
            (MarketEventKind.RAW_TICK, MarketEventKind.GAP),
            tuple(key.symbol for key in keys),
            limits.maxlen,
            limits.policy,
        )
        try:
            reader = PaperTradeReader(
                subscription,
                scope,
                keys,
                clock,
                expected_host=limits.expected_host,
                max_age_ns=limits.max_age_ns,
            )
            _require_capture_swap(
                hub, None, callback, message="PAPER_CAPTURE_HOOK_ALREADY_OWNED"
            )
        except BaseException as error:
            try:
                subscription.close()
            except BaseException as cleanup:  # noqa: BLE001 -- Retain cleanup interrupts beside the original construction error.
                raise BaseExceptionGroup(
                    "PAPER capture construction and owned subscription cleanup failed",
                    [error, cleanup],
                ) from None
            raise
        self._hub = hub
        self._callback = callback
        self._reader = reader
        self._closed = False

    @property
    def closed(self) -> bool:
        return self._closed

    async def read(self, *, deadline_ns: int) -> PaperTradeObservation | None:
        if self._closed:
            raise RuntimeError("PAPER_CAPTURE_CLOSED")
        result = await self._reader.read(deadline_ns=deadline_ns)
        if self._closed:
            raise RuntimeError("PAPER_CAPTURE_CLOSED")
        return result

    def close(self) -> None:
        if self._closed:
            return
        errors: list[BaseException] = []
        try:
            self._reader.close()
        except BaseException as error:  # noqa: BLE001 -- Retire the hook even if owned subscription cleanup is interrupted.
            errors.append(error)
        try:
            _require_capture_swap(
                self._hub,
                self._callback,
                None,
                message="PAPER_CAPTURE_HOOK_OWNERSHIP_CHANGED",
            )
        except BaseException as error:  # noqa: BLE001 -- Preserve every original hook-retirement error or interrupt.
            errors.append(error)
        if errors:
            if len(errors) == 1:
                raise errors[0]
            raise BaseExceptionGroup("PAPER capture owned cleanup failed", errors)
        self._closed = True
