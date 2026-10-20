"""Native market originals on the existing financial root.

This bridge authenticates its actual in-process producer composition, not exchange
payloads or ENTRY permission. Legacy judgment UTC and REST host times remain
unmapped. No public frame/provider/sequence can be donated for installation.
"""

from dataclasses import dataclass
from types import MethodType
from typing import TYPE_CHECKING, Protocol, cast

from trader.admin.ctl.clock_service import BinanceClockBundle
from trader.marketdata.book_sync import BookSynchroniser
from trader.marketdata.candle_keeper import CandleKeeper
from trader.marketdata.candle_store import CandleStore
from trader.marketdata.publisher import VerdictPublisher
from trader.marketdata.reconcile import Reconciler
from trader.marketdata.refresh import SCHEDULE_STREAM, ScheduleKeeper, UniverseRefresher
from trader.marketdata.session import MarketHub
from trader.marketdata.state import MarketStateStore
from trader.marketdata.supervisor import ConnectionSupervisor
from trader.marketdata.universe import UniverseTracker
from trader.risk.market_source import OwnedMarketController
from trader_domain.candles import TIMEFRAMES, Timeframe
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import DataSource
from trader_domain.market_source import (
    MarketControlKind, MarketQualityPass, MarketSeriesSource,
    MarketSourceFrame, MarketSourcePublishStatus, MarketSourceRead, MarketSourceWriter,
    OriginalTimeBasis, OwnedBook, OwnedConnection, OwnedInstrument, OwnedInvalidation,
    OwnedListing, OwnedSchedule, OwnedSeries, OwnedSession,
    _BookUpdate, _ConnectionUpdate, _InstrumentUpdate, _InvalidationUpdate,
    _ListingUpdate, _MarketDelta, _MarketUpdate, _ProducerInvocation,
    _QualityUpdate, _ScheduleUpdate, _SeriesBindingUpdate, _SeriesUpdate,
    _SourceFamily, _SourceOperations, _WatchUpdate,
)
from trader_domain.quality_publication import copy_quality_pass
from trader_domain.market_quality import LinkPhase
from trader_domain.order_book import BookState
from trader_domain.venues import BINANCE_SEGMENTS, InstrumentKey, VenueId

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.risk.memory_store import _Root


class _Producer(Protocol):
    _source_operations: _SourceOperations


def _bound(value: object, owner: object, function: object) -> bool:
    return type(value) is MethodType and value.__self__ is owner and value.__func__ is function


# Only genuine synchronous parent/child transitions of the SAME scope coalesce.
# Neither a later latest Root nor an unrelated family can replace the predecessor.
_COMPOSITE_CHILDREN = (
    ("UniverseRefresher.read_once", "MarketStateStore.set_listing"),
    ("UniverseRefresher.read_once", "UniverseTracker.update"),
    ("BookSynchroniser._finish_build", "MarketStateStore.attach_book"),
)

# Exact native operation registry: owner type, family, key-shape, positive terminal.
_CALLSITES = {
    "MarketStateStore.set_listing": (MarketStateStore, _SourceFamily.LISTING, "listing", False),
    "MarketStateStore.apply_book_top": (MarketStateStore, _SourceFamily.INSTRUMENT, "symbol", True),
    "MarketStateStore._apply_one_mark": (MarketStateStore, _SourceFamily.INSTRUMENT, "symbol", True),
    "MarketStateStore.apply_session": (MarketStateStore, _SourceFamily.SESSION, "session", True),
    "MarketStateStore.set_kline_handler": (MarketStateStore, _SourceFamily.CANDLE_BINDING, "handler", True),
    "MarketStateStore.attach_book": (MarketStateStore, _SourceFamily.BOOK, "symbol", False),
    "MarketStateStore.detach_book": (MarketStateStore, _SourceFamily.BOOK, "symbol", False),
    "MarketStateStore.mark_connection_down": (MarketStateStore, _SourceFamily.CONNECTION, "symbol", False),
    "MarketStateStore.invalidate_all": (MarketStateStore, _SourceFamily.INSTRUMENT, "all", False),
    "MarketStateStore._begin_quality_pass": (MarketStateStore, _SourceFamily.QUALITY, "pass", True),
    "MarketStateStore.publish_verdicts": (MarketStateStore, _SourceFamily.QUALITY, "pass", False),
    "VerdictPublisher.reset": (VerdictPublisher, _SourceFamily.QUALITY, "pass", False),
    "VerdictPublisher.forget": (VerdictPublisher, _SourceFamily.QUALITY, "pass", False),
    "MarketHub.set_candle_source": (MarketHub, _SourceFamily.CANDLE_BINDING, "source", True),
    "UniverseTracker.update": (UniverseTracker, _SourceFamily.LISTING, "listing", False),
    "UniverseTracker.watch": (UniverseTracker, _SourceFamily.LISTING, "watch", True),
    "UniverseTracker.unwatch": (UniverseTracker, _SourceFamily.LISTING, "watch", True),
    "UniverseRefresher.read_once": (UniverseRefresher, _SourceFamily.LISTING, "listing", True),
    "ScheduleKeeper.read_once": (ScheduleKeeper, _SourceFamily.SCHEDULE, "schedule", True),
    "_LinkRunner._after_failure": (ConnectionSupervisor, _SourceFamily.CONNECTION, "symbol", False),
    "_LinkRunner._shutdown": (ConnectionSupervisor, _SourceFamily.CONNECTION, "symbol", False),
    "_LinkRunner._on_listed": (ConnectionSupervisor, _SourceFamily.CONNECTION, "symbol", True),
    "_LinkRunner._read_frame": (ConnectionSupervisor, _SourceFamily.CONNECTION, "symbol", True),
    "BookSynchroniser._remove_symbol": (BookSynchroniser, _SourceFamily.BOOK, "symbol", False),
    "BookSynchroniser._drop_link": (BookSynchroniser, _SourceFamily.BOOK, "all", False),
    "BookSynchroniser._finish_build": (BookSynchroniser, _SourceFamily.BOOK, "symbol", True),
    "BookSynchroniser._schedule_rebuild": (BookSynchroniser, _SourceFamily.BOOK, "symbol", False),
    "BookSynchroniser._pull_book": (BookSynchroniser, _SourceFamily.BOOK, "symbol", False),
    "BookSynchroniser._apply_serving": (BookSynchroniser, _SourceFamily.BOOK, "symbol", True),
    "Reconciler.forget": (Reconciler, _SourceFamily.PROOF, "all", False),
    "Reconciler.reset": (Reconciler, _SourceFamily.PROOF, "all", False),
    "Reconciler.ask_proof": (Reconciler, _SourceFamily.PROOF, "host", False),
    "Reconciler._take_row": (Reconciler, _SourceFamily.PROOF, "proof", True),
    "CandleStore.track": (CandleStore, _SourceFamily.SERIES, "symbol_frames", False),
    "CandleStore.untrack": (CandleStore, _SourceFamily.SERIES, "symbol_frames", False),
    "CandleStore._take_closed": (CandleStore, _SourceFamily.SERIES, "series", True),
    "CandleStore.add_history": (CandleStore, _SourceFamily.SERIES, "series", True),
    "CandleStore.request_recheck": (CandleStore, _SourceFamily.SERIES, "all", False),
    "CandleStore.complete": (CandleStore, _SourceFamily.SERIES, "series", True),
    "CandleStore.fail": (CandleStore, _SourceFamily.SERIES, "series", False),
    "CandleStore.abandon": (CandleStore, _SourceFamily.SERIES, "series", False),
}


def _scope_valid(shape: str, key: tuple[str, ...]) -> bool:
    fixed = {"handler": ("HANDLER",), "source": ("SOURCE",), "pass": ("PASS",),
             "watch": ("TRACKER_WATCH_ADMISSION",), "schedule": ("SCHEDULE",), "all": ("*",)}
    if shape in fixed:
        return key == fixed[shape]
    if shape == "symbol":
        return len(key) == 1 and key[0] != "*"
    if shape == "session":
        return len(key) == 1
    if shape == "symbol_frames":
        return len(key) == 2 and key[1] == "*"
    if shape == "listing":
        return len(key) == 2 and key[0] == "LISTING_READ" and key[1] in {v.value for v in BINANCE_SEGMENTS}
    if shape == "host":
        return len(key) == 2 and key[0] in {v.value for v in BINANCE_SEGMENTS} and key[1] == "*"
    if shape == "proof":
        return len(key) == 2 and key[0] in {v.value for v in BINANCE_SEGMENTS} and key[1] != "*"
    return shape == "series" and len(key) == 2 and key[1] in {tf.value for tf in TIMEFRAMES}


@dataclass(frozen=True, slots=True)
class _NativeQualityPass:
    bridge: "BinanceMarketSource"
    invocation: _ProducerInvocation

    def publish(self) -> MarketSourcePublishStatus:
        store = self.bridge._store()
        if store._quality_source_invocation is not self.invocation:
            return MarketSourcePublishStatus.STALE
        return self.invocation.operations._complete(self.invocation)


class BinanceMarketSource:
    """One fixed native bridge; no transport ownership or donated source callback."""

    def __init__(self, bundle: BinanceClockBundle) -> None:
        if type(bundle) is not BinanceClockBundle:
            raise TypeError("an exact ready BinanceClockBundle is required")
        bundle._require_ready()
        self._bundle = bundle
        self._controller: OwnedMarketController = bundle.repository.market_source()
        self._hub: MarketHub | None = None
        self._ready = False
        self._attempted = False
        self._operations: tuple[_SourceOperations, ...] = ()
        self._invocations: list[_ProducerInvocation] = []
        self._controls: dict[int, MarketControlKind | None] = {}

    @property
    def writer(self) -> MarketSourceWriter:
        return self

    @property
    def reader(self) -> MarketSourceRead:
        return self._controller

    def _store(self) -> MarketStateStore:
        if self._hub is None:
            raise RuntimeError("native market producer is not bound")
        return self._hub._store

    def bind(self, hub: MarketHub) -> None:
        """Bind the exact native world once, before exposure or source I/O."""
        if self._attempted:
            raise RuntimeError("native market binding was already attempted")
        if type(hub) is not MarketHub:
            raise TypeError("an exact MarketHub is required")
        if (
            hub._clock_service is not self._bundle.service
            or hub._rest is not self._bundle.metered_rest
            or hub._clock is not self._bundle._clock
            or hub._store._source_writer is not self
        ):
            raise ValueError("native market and clock must share their actual world")
        producers: tuple[object, ...] = (
            hub, hub._store, hub._tracker, hub._universe, hub._schedule,
            hub._supervisor, hub._sync, hub._reconciler, hub._publisher,
        )
        kinds = (
            MarketHub, MarketStateStore, UniverseTracker, UniverseRefresher,
            ScheduleKeeper, ConnectionSupervisor, BookSynchroniser, Reconciler,
            VerdictPublisher,
        )
        if any(type(value) is not kind for value, kind in zip(producers, kinds, strict=True)):
            raise TypeError("native market producer classes must be exact")
        if hub._candle_store is not None:
            if type(hub._candle_store) is not CandleStore or type(hub._candle_keeper) is not CandleKeeper:
                raise TypeError("native candles require their actual store and keeper")
            producers += (hub._candle_store, hub._candle_keeper)
        elif hub._candle_keeper is not None:
            raise ValueError("a native keeper has an actual native candle store")
        operations: list[_SourceOperations] = []
        for producer in producers:
            operation = cast(_SourceOperations, getattr(producer, "_source_operations"))
            if type(operation) is not _SourceOperations or operation._owner is not producer:
                raise TypeError("actual producer operations must belong to that producer")
            if operation._sink is None:
                operation._bind(self)
            elif operation._sink is not self:
                raise ValueError("native producer already belongs to another source world")
            operations.append(operation)
        if len({id(value) for value in operations}) != len(operations):
            raise ValueError("native producer registry has no duplicate operations")
        self._attempted = True
        self._hub = hub
        self._operations = tuple(operations)
        expected = self._controller._capture()
        revisions = tuple(operation._revision for operation in operations)
        if any(operation._active for operation in operations):
            raise RuntimeError("native source bind cannot capture an active producer")
        frame = self._frame()
        if revisions != tuple(operation._revision for operation in operations) or any(
            operation._active for operation in operations
        ):
            raise RuntimeError("native source changed during original graph capture")
        self._controller._bind(self, expected, frame, operations=self._operations)
        self._ready = True

    def _hub_required(self) -> MarketHub:
        if self._hub is None:
            raise RuntimeError("native market source is not assembled")
        return self._hub

    def _series_source(self) -> MarketSeriesSource:
        hub = self._hub_required()
        if hub._candles is None:
            return MarketSeriesSource.ABSENT
        if hub._candle_store is None or hub._candles is not hub._candle_store:
            return MarketSeriesSource.DIAGNOSTIC_ONLY
        store, keeper = hub._candle_store, hub._candle_keeper
        if (
            type(store) is not CandleStore or type(keeper) is not CandleKeeper
            or keeper._store is not store or store._clock is not hub._clock
            or keeper._clock is not hub._clock
            or hub._owned_kline_handler is None
            or hub._store._kline_handler is not hub._owned_kline_handler
        ):
            return MarketSeriesSource.DIAGNOSTIC_ONLY
        return MarketSeriesSource.NATIVE

    def _instrument(self, symbol: str) -> OwnedInstrument | None:
        store = self._store()
        snapshot, links = store.snapshot(symbol), store.links(symbol)
        tracked = store.tracked_since_mono_ns(symbol)
        if snapshot is None or links is None or tracked is None:
            return None
        observed = store._source_points.get(symbol, tracked)
        return OwnedInstrument(
            snapshot, links.top, links.mark, links.book, tracked,
            store.activity_rate(symbol, observed), observed,
        )

    def _book(self, symbol: str) -> OwnedBook | None:
        hub, store = self._hub_required(), self._store()
        record = store.record(symbol)
        if record is None:
            return None
        entry = hub._sync._active_entry(symbol)
        observed = None if entry is None else entry.verified_ns
        generation = None if entry is None else entry.generation.number
        links = store.links(symbol)
        return OwnedBook(
            InstrumentKey(record.venue, symbol), store.book_view(symbol, None),
            None if observed is None else hub._sync.facts(symbol, observed),
            hub._reconciler.proofs(symbol), None if links is None else links.book,
            generation, observed,
        )

    def _series(self, symbol: str, timeframe: Timeframe) -> OwnedSeries | None:
        hub = self._hub_required()
        if self._series_source() is not MarketSeriesSource.NATIVE:
            return None
        store = hub._candle_store
        if store is None:
            return None
        segment, coverage = store.venue_of(symbol), store.coverage(symbol, timeframe)
        facts = store.series_facts(symbol)
        if segment is None or coverage is None or facts is None:
            return None
        fact = next(row for row in facts if row.timeframe is timeframe)
        return OwnedSeries(
            InstrumentKey(segment, symbol), timeframe, store.closed(symbol, timeframe),
            coverage.count, coverage.first_open_ms, coverage.last_open_ms,
            coverage.gaps, coverage.incomplete, fact, None,
        )

    def _connections(self) -> tuple[OwnedConnection, ...]:
        supervisor = self._hub_required()._supervisor
        facts = supervisor.link_facts()
        rows: list[OwnedConnection] = []
        for runner in supervisor._runners.values():
            current = runner._current
            rows.append(OwnedConnection(
                runner.name, None if current is None else current.generation, facts[runner.name]
            ))
        return tuple(sorted(rows, key=lambda row: row.name))

    def _sessions(self) -> tuple[OwnedSession, ...]:
        store = self._store()
        return tuple(
            OwnedSession(state, receipt.mono_ns, receipt.utc_ns,
                         DataSource.REST if store._source_session_streams[group] == SCHEDULE_STREAM
                         else DataSource.STREAM)
            for group, (state, receipt) in sorted(store._source_sessions.items())
        )

    def _schedule(self) -> OwnedSchedule | None:
        keeper = self._hub_required()._schedule
        schedule, mono = keeper._source_schedule, keeper._source_schedule_mono
        if schedule is None or mono is None:
            return None
        return OwnedSchedule(schedule, mono, OriginalTimeBasis.HOST_UTC_UNMAPPED, self._sessions())

    def _listing(self, venue: ContractVenue) -> OwnedListing | None:
        tracker = self._hub_required()._tracker
        listing, mono = tracker.listing(venue), tracker._fetched_mono.get(venue)
        if listing is None or mono is None:
            return None
        records = {row.symbol: row for row in listing.records}
        actual = {symbol: row for symbol, row in self._store()._records.items() if row.venue is venue}
        if records != actual:
            raise RuntimeError("listing Store/Tracker composite is incomplete")
        return OwnedListing(listing, mono, OriginalTimeBasis.HOST_UTC_UNMAPPED)

    def _frame(self) -> MarketSourceFrame:
        hub, store = self._hub_required(), self._store()
        listings = tuple(row for venue in BINANCE_SEGMENTS if (row := self._listing(venue)) is not None)
        symbols = tuple(snapshot.record.symbol for snapshot in store.snapshots())
        instruments = tuple(row for symbol in symbols if (row := self._instrument(symbol)) is not None)
        books = tuple(row for symbol in symbols if (row := self._book(symbol)) is not None)
        series: tuple[OwnedSeries, ...] = ()
        if self._series_source() is MarketSeriesSource.NATIVE and hub._candle_store is not None:
            series = tuple(row for symbol in hub._candle_store.tracked for frame in TIMEFRAMES
                           if (row := self._series(symbol, frame)) is not None)
        current = store._quality
        invalidation = store.last_invalidation
        last = None if invalidation is None else OwnedInvalidation(
            invalidation.reason, invalidation.at_mono_ns, invalidation.symbols, invalidation.epoch
        )
        return MarketSourceFrame(
            VenueId.BINANCE, hub._policy, hub._publisher._book_policy, listings,
            self._schedule(), instruments, self._connections(), books, series,
            hub._tracker.watched, store.capture_quality_pass(),
            tuple(current.verdicts.items()), current.global_verdict, last, store.epoch,
            self._series_source(),
        )

    def _registered(self, invocation: _ProducerInvocation) -> None:
        if invocation.operations not in self._operations or invocation.owner is not invocation.operations._owner:
            raise ValueError("source invocation is not an actual registered producer")
        if not invocation.callsite.startswith(type(invocation.owner).__name__ + ".") and not (
            type(invocation.owner) is ConnectionSupervisor
            and invocation.callsite.startswith("_LinkRunner.")
        ):
            raise ValueError("source callsite does not belong to its actual producer")

    def _source_begin(
        self, invocation: _ProducerInvocation, control: MarketControlKind | None
    ) -> object | None:
        if not self._ready:
            return None
        self._registered(invocation)
        self._invocations = [row for row in self._invocations if not row.ended and not row.aborted]
        for parent in reversed(self._invocations):
            if (
                (parent.callsite, invocation.callsite) in _COMPOSITE_CHILDREN
                and parent.family is invocation.family and parent.key == invocation.key
                and self._controls.get(id(parent)) is not None
                and parent.operations._current(parent)
            ):
                self._invocations.append(invocation)
                self._controls[id(invocation)] = control
                return parent.expected_root
        self._invocations.append(invocation)
        self._controls[id(invocation)] = control
        if control is not None:
            return self._controller._close(self, invocation.family, invocation.key, control)
        return self._controller._capture()

    def _source_abort(self, invocation: _ProducerInvocation) -> None:
        if not self._ready:
            return
        self._registered(invocation)
        kind = self._controls.get(id(invocation)) or MarketControlKind.SOURCE_REPLACED
        self._controller._close(self, invocation.family, invocation.key, kind)

    def _updates(self, invocation: _ProducerInvocation) -> tuple[_MarketUpdate, ...]:
        hub, owner, family = self._hub_required(), invocation.owner, invocation.family
        key = invocation.key
        if family is _SourceFamily.LISTING:
            if type(owner) is UniverseTracker and key == ("TRACKER_WATCH_ADMISSION",):
                return (_WatchUpdate(hub._tracker.watched),)
            if type(owner) is not UniverseRefresher:
                return ()
            venue = ContractVenue(key[1])
            listing = self._listing(venue)
            if listing is None:
                return ()
            rows: list[_MarketUpdate] = [_ListingUpdate(listing)]
            for record in listing.listing.records:
                point = self._instrument(record.symbol)
                rows.append(_InstrumentUpdate(InstrumentKey(record.venue, record.symbol), point))
            return tuple(rows)
        if family is _SourceFamily.INSTRUMENT:
            if len(key) != 1 or key == ("*",):
                return ()
            point = self._instrument(key[0])
            if point is None:
                return ()
            return (_InstrumentUpdate(InstrumentKey(point.snapshot.record.venue, key[0]), point),)
        if family in (_SourceFamily.SCHEDULE, _SourceFamily.SESSION):
            return (_ScheduleUpdate(self._schedule()),)
        if family is _SourceFamily.CONNECTION:
            return tuple(_ConnectionUpdate(row.name, row) for row in self._connections() if row.name == key[0])
        if family in (_SourceFamily.BOOK, _SourceFamily.PROOF):
            if len(key) != 1 or key == ("*",):
                return ()
            point = self._book(key[0])
            if point is None:
                return ()
            if family is _SourceFamily.BOOK and (point.view is None or not point.view.state.is_usable):
                return ()
            return (_BookUpdate(point.key, point),)
        if family is _SourceFamily.SERIES:
            if len(key) != 2 or key[1] == "*":
                return ()
            point = self._series(key[0], Timeframe(key[1]))
            if point is None:
                return ()
            return (_SeriesUpdate(point.key, point.timeframe, point),)
        if family is _SourceFamily.CANDLE_BINDING:
            return (_SeriesBindingUpdate(self._series_source()),)
        if family is _SourceFamily.QUALITY:
            candidate = self._store()._quality_candidate
            if candidate is None or self._store()._quality_source_invocation is not invocation:
                return ()
            copied = copy_quality_pass(candidate)
            return (_QualityUpdate(copied, tuple((row.final.symbol, row.final) for row in copied.rows
                                                if not row.final.excluded), copied.global_verdict),)
        return ()

    def _source_complete(self, invocation: _ProducerInvocation) -> MarketSourcePublishStatus:
        if not self._ready:
            return MarketSourcePublishStatus.STALE
        self._registered(invocation)
        updates = self._updates(invocation)
        if not updates or invocation.operations._stage(invocation, updates) is None:
            return MarketSourcePublishStatus.STALE
        return self._consume(invocation.operations, invocation.family, invocation.key)

    def _consume(
        self, operations: _SourceOperations, family: _SourceFamily, key: tuple[str, ...]
    ) -> MarketSourcePublishStatus:
        completed = operations._claim(family, key)
        if completed is None or completed.invocation.expected_root is None:
            return MarketSourcePublishStatus.STALE
        return self._controller._publish(
            self, completed.invocation.expected_root, _MarketDelta(completed, completed.updates)
        )

    def _select(self, family: _SourceFamily, key: tuple[str, ...]) -> MarketSourcePublishStatus:
        if not self._ready:
            return MarketSourcePublishStatus.STALE
        for operations in self._operations:
            result = self._consume(operations, family, key)
            if result is MarketSourcePublishStatus.PUBLISHED:
                return result
        return MarketSourcePublishStatus.STALE

    def publish_listing(self, venue: ContractVenue) -> MarketSourcePublishStatus:
        return self._select(_SourceFamily.LISTING, ("LISTING_READ", venue.value))

    def publish_schedule(self) -> MarketSourcePublishStatus:
        return self._select(_SourceFamily.SCHEDULE, ("SCHEDULE",))

    def publish_instrument(self, symbol: str) -> MarketSourcePublishStatus:
        return self._select(_SourceFamily.INSTRUMENT, (symbol,))

    def publish_book(self, symbol: str) -> MarketSourcePublishStatus:
        return self._select(_SourceFamily.BOOK, (symbol,))

    def publish_connections(self) -> MarketSourcePublishStatus:
        for invocation in reversed(self._invocations):
            if invocation.family is _SourceFamily.CONNECTION:
                result = self._select(invocation.family, invocation.key)
                if result is MarketSourcePublishStatus.PUBLISHED:
                    return result
        return MarketSourcePublishStatus.STALE

    def publish_series(self, symbol: str, timeframe: Timeframe) -> MarketSourcePublishStatus:
        return self._select(_SourceFamily.SERIES, (symbol, timeframe.value))

    def publish_candle_binding(self) -> MarketSourcePublishStatus:
        for key in (("SOURCE",), ("HANDLER",)):
            result = self._select(_SourceFamily.CANDLE_BINDING, key)
            if result is MarketSourcePublishStatus.PUBLISHED:
                return result
        return MarketSourcePublishStatus.STALE

    def begin_quality_pass(self) -> MarketQualityPass:
        invocation = self._store()._quality_source_invocation
        if invocation is None:
            raise RuntimeError("only the actual Store can begin native quality publication")
        return _NativeQualityPass(self, invocation)

    def close_control(self, kind: MarketControlKind, *, symbols: tuple[str, ...]) -> None:
        if not self._ready:
            return
        for symbol in symbols or ("*",):
            self._controller._close(self, _SourceFamily.INSTRUMENT, (symbol,), kind)


def build_binance_market_source(bundle: BinanceClockBundle) -> BinanceMarketSource:
    """Construct a no-I/O binding for the SAME existing native repository."""
    return BinanceMarketSource(bundle)
