"""Shared helpers of the hub tests (Phase 3, task T10): settings, a clock, a waiter, a world.

The numbers come from the registry defaults (``trader.config.keys``), never from values typed
here: ``trader.marketdata`` holds no defaults, so a test obtains them the way the composition root
does. The listing of the "full universe" is built from the CAPTURED classification rows of both
hosts (tests/unit/domain/data, 924 USD-M and 30 COIN-M symbols of 2026-10-10 08:10 UTC): the
classification is real, the price filters are those of the stock test records. Times are monotonic
nanoseconds; ``NOW`` is large enough that "N seconds ago" is never negative.
"""

import asyncio
import gc
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from decimal import Decimal
from functools import cache
from typing import Any, Final

from tests.unit.domain.market_support import (
    FETCHED_UTC_NS,
    book_top,
    load_capture,
    make_coin_m_record,
    make_record,
    mark_tick,
)
from trader.config.keys import PHASE_3_HUB_KEYS, PHASE_3_KEYS
from trader.marketdata.loopmon import LagMonitor
from trader.marketdata.settings import MarketSettings
from trader.marketdata.state import MarketStateStore, MarketViewImpl, Receipt
from trader_domain.candles import Timeframe
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockOffsetState,
    ManualClock,
    OffsetEstimate,
    OffsetReason,
)
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_models import BookTop, Listing, MarkPriceTick
from trader_domain.market_ports import BookTopEvent, MarkPriceEvents
from trader_domain.market_quality import QualityPolicy
from trader_domain.market_source import (
    MarketControlKind,
    MarketSourcePublishStatus,
)


@dataclass
class RecordingQualityPass:
    """Diagnostic L0 collaborator; it cannot grant native association."""

    events: list[tuple[object, ...]]

    def publish(self) -> MarketSourcePublishStatus:
        """Record argument-free completion while remaining natively stale."""
        self.events.append(("quality.publish",))
        return MarketSourcePublishStatus.STALE


@dataclass
class RecordingMarketSourceWriter:
    """Explicit legacy-fixture port, never native producer/root authority."""

    events: list[tuple[object, ...]] = field(default_factory=list)

    def _source_begin(self, invocation: object, control: MarketControlKind | None) -> None:
        """Unbound diagnostic scopes have no native predecessor."""
        self.events.append(("source.begin", invocation, control))

    def _source_complete(self, invocation: object) -> MarketSourcePublishStatus:
        """Record a real producer terminal without manufacturing lineage."""
        return self._publish("source.complete", invocation)

    def _source_abort(self, invocation: object) -> None:
        """Record a conservative diagnostic abort."""
        self.events.append(("source.abort", invocation))

    def _publish(self, *event: object) -> MarketSourcePublishStatus:
        self.events.append(event)
        return MarketSourcePublishStatus.STALE

    def publish_listing(self, venue: ContractVenue) -> MarketSourcePublishStatus:
        """Record a diagnostic selector."""
        return self._publish("listing", venue)

    def publish_schedule(self) -> MarketSourcePublishStatus:
        """Record a diagnostic selector."""
        return self._publish("schedule")

    def publish_instrument(self, symbol: str) -> MarketSourcePublishStatus:
        """Record a diagnostic selector."""
        return self._publish("instrument", symbol)

    def publish_book(self, symbol: str) -> MarketSourcePublishStatus:
        """Record a diagnostic selector."""
        return self._publish("book", symbol)

    def publish_connections(self) -> MarketSourcePublishStatus:
        """Record a diagnostic selector."""
        return self._publish("connections")

    def publish_series(self, symbol: str, timeframe: Timeframe) -> MarketSourcePublishStatus:
        """Record a diagnostic selector."""
        return self._publish("series", symbol, timeframe)

    def publish_candle_binding(self) -> MarketSourcePublishStatus:
        """Record a diagnostic selector."""
        return self._publish("candle_binding")

    def begin_quality_pass(self) -> RecordingQualityPass:
        """Record closure without creating an evaluation or source time."""
        self.events.append(("quality.begin",))
        return RecordingQualityPass(self.events)

    def close_control(self, kind: MarketControlKind, *, symbols: tuple[str, ...]) -> None:
        """Keep the exact conservative event, including an empty scope."""
        self.events.append(("close", kind, symbols))


S: Final = NS_PER_S
MS: Final = NS_PER_MS
NOW: Final = 10_000 * S
"""The starting monotonic reading of a test clock."""

REGISTRY_VALUES: Final = {
    key.name: key.default.value
    for key in (*PHASE_3_KEYS, *PHASE_3_HUB_KEYS)
    if key.default.kind.value == "VALUE"
}
"""Every key the hub reads, with its registry default (what the composition root would pass in)."""


def make_policy(**overrides: Any) -> QualityPolicy:
    """The default quality policy (registry defaults), with any field replaced by keyword."""
    base = QualityPolicy.from_values(REGISTRY_VALUES)
    return QualityPolicy.model_validate({**base.model_dump(), **overrides})


def make_settings(**overrides: Any) -> MarketSettings:
    """The default hub settings (registry defaults), with any field replaced by keyword."""
    base = MarketSettings.from_values(REGISTRY_VALUES)
    return MarketSettings.model_validate({**base.model_dump(), **overrides})


def run_async[T](coroutine: Coroutine[Any, Any, T]) -> T:
    """Run a coroutine to the end on a fresh event loop and collect garbage (no leaked task)."""
    try:
        return asyncio.run(coroutine)
    finally:
        gc.collect()


def make_clock() -> ManualClock:
    """A manual clock at the moment of the captured listings, monotonic reading ``NOW``."""
    return ManualClock(FETCHED_UTC_NS, NOW)


class ManualWaiter:
    """A ``Waiter`` that moves a ``ManualClock`` to the deadline instead of sleeping.

    ``overshoot_ns`` is added to every wait (a loop that runs late); ``overshoots`` is a list of
    overshoots used first, one per call. ``on_wait`` is called with the number of waits so far,
    after the clock moved, so a test can stop a loop at a chosen tick. Every wait yields to the
    event loop once.
    """

    def __init__(
        self,
        clock: ManualClock,
        *,
        overshoot_ns: int = 0,
        overshoots: list[int] | None = None,
        on_wait: Callable[[int], None] | None = None,
    ) -> None:
        self._clock = clock
        self._overshoot_ns = overshoot_ns
        self._overshoots = list(overshoots or [])
        self._on_wait = on_wait
        self.deadlines: list[int] = []

    async def wait_until(self, deadline_mono_ns: int) -> None:
        self.deadlines.append(deadline_mono_ns)
        extra = self._overshoots.pop(0) if self._overshoots else self._overshoot_ns
        target = deadline_mono_ns + extra
        now = self._clock.monotonic_ns()
        if target > now:
            self._clock.advance_ns(target - now)
        if self._on_wait is not None:
            self._on_wait(len(self.deadlines))
        await asyncio.sleep(0)


def estimate(
    offset_ms: int = 0,
    uncertainty_ms: int = 147,
    *,
    usable: bool = True,
    too_uncertain: bool = False,
) -> OffsetEstimate:
    """A clock estimate: the exchange is ``offset_ms`` ahead of the host, +/- ``uncertainty_ms``.

    ``usable=False`` has no sample at all (no offset); ``too_uncertain=True`` keeps the offset and
    the uncertainty but carries the reason that makes the estimate unusable for signing and for the
    lag (UNCERTAINTY_TOO_LARGE).
    """
    return OffsetEstimate(
        state=ClockOffsetState.OK if usable and not too_uncertain else ClockOffsetState.NO_TRADE,
        reasons=(OffsetReason.UNCERTAINTY_TOO_LARGE,) if too_uncertain else (),
        offset_ns=offset_ms * MS if usable else None,
        uncertainty_ns=uncertainty_ms * MS if usable else None,
        rtt_ns=2 * uncertainty_ms * MS,
        sample_age_ns=0,
        samples_usable=8 if usable else 0,
        samples_held=8,
    )


EVENT_MS: Final = FETCHED_UTC_NS // MS
"""The event time (exchange milliseconds) of the stock events: the captured listings' moment."""


def receipt_at(clock: ManualClock, *, late_ms: int | None = None) -> Receipt:
    """The receipt of a frame that arrives now.

    With ``late_ms`` the UTC reading is ``EVENT_MS`` plus ``late_ms`` (a clock estimate with offset
    zero then gives an element stamped ``EVENT_MS`` exactly that lag); without it the UTC reading is
    the clock's own.
    """
    utc = clock.now_utc_ns() if late_ms is None else (EVENT_MS + late_ms) * MS
    return Receipt(mono_ns=clock.monotonic_ns(), utc_ns=utc)


def top_event(
    symbol: str = "BTCUSDT",
    *,
    update_id: int = 100,
    bid: str = "82784.30",
    ask: str = "82784.40",
    event_ms: int = EVENT_MS,
    venue_tag: int | None = 1,
    **overrides: Any,
) -> BookTopEvent:
    """A stream book top event of ``symbol``."""
    top: BookTop = book_top(
        symbol=symbol,
        update_id=update_id,
        bid=Decimal(bid),
        ask=Decimal(ask),
        event_ms=event_ms,
        tx_ms=event_ms,
        venue_tag=venue_tag,
        **overrides,
    )
    return BookTopEvent(stream=f"{symbol.lower()}@bookTicker", top=top)


def mark_event(
    *ticks: MarkPriceTick, array: bool = True, rejected: int = 0, samples: tuple[str, ...] = ()
) -> MarkPriceEvents:
    """A mark price frame holding ``ticks``."""
    return MarkPriceEvents(
        stream="!markPrice@arr@1s" if array else "btcusdt@markPrice@1s",
        ticks=ticks,
        is_array=array,
        rejected=rejected,
        samples=samples,
    )


def tick(symbol: str = "BTCUSDT", *, event_ms: int = EVENT_MS, **overrides: Any) -> MarkPriceTick:
    """A stream mark price tick of ``symbol``."""
    return mark_tick(symbol=symbol, event_ms=event_ms, **overrides)


def listing_of(*records: ContractRecord, fetched_utc_ns: int = FETCHED_UTC_NS) -> Listing:
    """A listing of one host holding ``records`` (all of one venue)."""
    return Listing(venue=records[0].venue, records=records, fetched_utc_ns=fetched_utc_ns)


def eth_record(**overrides: Any) -> ContractRecord:
    """An ETHUSDT-like USD-M perpetual record; any field can be overridden by keyword."""
    fields: dict[str, Any] = {
        "symbol": "ETHUSDT",
        "pair": "ETHUSDT",
        "base_asset": "ETH",
        "tick_size": Decimal("0.01"),
    }
    fields.update(overrides)
    return make_record(**fields)


def small_universe() -> tuple[Listing, Listing]:
    """A few symbols of both hosts: BTCUSDT, ETHUSDT (USD-M) and BTCUSD_PERP (COIN-M)."""
    usd = listing_of(make_record(), eth_record())
    coin = listing_of(make_coin_m_record())
    return usd, coin


@cache
def _full_listings() -> tuple[Listing, Listing]:
    records: dict[ContractVenue, list[ContractRecord]] = {
        ContractVenue.USD_M: [],
        ContractVenue.COIN_M: [],
    }
    for label, venue in (("fapi", ContractVenue.USD_M), ("dapi", ContractVenue.COIN_M)):
        for row in load_capture(label)["rows"]:
            fields: dict[str, Any] = {
                "symbol": row["symbol"],
                "pair": row["pair"],
                "contract_type_raw": row["contractType"],
                "status_raw": row.get("status", row.get("contractStatus")),
                "underlying_raw": row["underlyingType"],
                "base_asset": row["baseAsset"],
                "quote_asset": row["quoteAsset"],
                "margin_asset": row["marginAsset"],
            }
            record = (
                make_record(**fields)
                if venue is ContractVenue.USD_M
                else make_coin_m_record(**fields)
            )
            records[venue].append(record)
    return (
        Listing(
            venue=ContractVenue.USD_M,
            records=tuple(records[ContractVenue.USD_M]),
            fetched_utc_ns=FETCHED_UTC_NS,
        ),
        Listing(
            venue=ContractVenue.COIN_M,
            records=tuple(records[ContractVenue.COIN_M]),
            fetched_utc_ns=FETCHED_UTC_NS,
        ),
    )


def full_universe() -> tuple[Listing, Listing]:
    """Every symbol of both hosts on 2026-10-10 08:10 UTC (924 and 30), classification captured."""
    return _full_listings()


@dataclass(frozen=True)
class World:
    """A store with its view, lag monitor, policy and clock."""

    clock: ManualClock
    policy: QualityPolicy
    lag: LagMonitor
    store: MarketStateStore
    view: MarketViewImpl


def make_world(*, usable_clock: bool = True, load_small: bool = True) -> World:
    """A fresh world with the small universe loaded and a usable clock estimate (offset zero)."""
    clock = make_clock()
    policy = make_policy()
    lag = LagMonitor(policy)
    if usable_clock:
        lag.set_estimate(estimate())
    store = MarketStateStore(clock, policy, lag, source_writer=RecordingMarketSourceWriter())
    if load_small:
        for listing in small_universe():
            store.set_listing(listing)
    return World(clock, policy, lag, store, MarketViewImpl(store, clock))
