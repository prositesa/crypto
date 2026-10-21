"""Native market originals on the existing financial root.

This bridge authenticates its actual in-process producer composition, not exchange
payloads or ENTRY permission. Legacy judgment UTC and REST host times remain
unmapped. No public frame/provider/sequence can be donated for installation.
"""

from dataclasses import dataclass
from types import MappingProxyType, MethodType
from typing import TYPE_CHECKING, Final, Protocol, cast

from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.market_client import BinanceMarketClient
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
from trader_domain.candles import TIMEFRAMES, Timeframe
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import DataSource
from trader_domain.market_quality import LinkPhase
from trader_domain.market_source import (
    MarketControlKind,
    MarketQualityPass,
    MarketSeriesSource,
    MarketSourceFrame,
    MarketSourcePublishStatus,
    MarketSourceRead,
    MarketSourceWriter,
    OriginalTimeBasis,
    OwnedBook,
    OwnedConnection,
    OwnedInstrument,
    OwnedInvalidation,
    OwnedListing,
    OwnedRiskListing,
    OwnedSchedule,
    OwnedSeries,
    OwnedSession,
    _BookUpdate,
    _ConnectionUpdate,
    _InstrumentUpdate,
    _InvalidationUpdate,
    _ListingUpdate,
    _MarketDelta,
    _MarketUpdate,
    _ProducerInvocation,
    _QualityUpdate,
    _RiskListingUpdate,
    _ScheduleUpdate,
    _SeriesBindingUpdate,
    _SeriesUpdate,
    _SourceFamily,
    _SourceOperations,
    _WatchUpdate,
)
from trader_domain.order_book import BookState
from trader_domain.quality_publication import copy_quality_pass
from trader_domain.risk_inputs import InstrumentRiskListing
from trader_domain.venues import BINANCE_SEGMENTS, InstrumentKey, VenueId

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.risk.market_source import OwnedMarketController
    from trader.risk.memory_store import _Root
    from trader.risk.inputs import NativeStageA
    from trader_domain.risk_intent import TradeIntent


_RISK_TERMINAL_ARITY: Final = 2  # Native terminal: invocation and parsed listing.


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
_CALLSITES = MappingProxyType(
    {
        "MarketStateStore.set_listing": (MarketStateStore, _SourceFamily.LISTING, "listing", False),
        "MarketStateStore.apply_book_top": (
            MarketStateStore,
            _SourceFamily.INSTRUMENT,
            "symbol",
            True,
        ),
        "MarketStateStore._apply_one_mark": (
            MarketStateStore,
            _SourceFamily.INSTRUMENT,
            "symbol",
            True,
        ),
        "MarketStateStore.apply_session": (
            MarketStateStore,
            _SourceFamily.SESSION,
            "session",
            True,
        ),
        "MarketStateStore.set_kline_handler": (
            MarketStateStore,
            _SourceFamily.CANDLE_BINDING,
            "handler",
            True,
        ),
        "MarketStateStore.attach_book": (MarketStateStore, _SourceFamily.BOOK, "symbol", False),
        "MarketStateStore.detach_book": (MarketStateStore, _SourceFamily.BOOK, "symbol", False),
        "MarketStateStore.mark_connection_down": (
            MarketStateStore,
            _SourceFamily.CONNECTION,
            "symbol",
            False,
        ),
        "MarketStateStore.invalidate_all": (
            MarketStateStore,
            _SourceFamily.INSTRUMENT,
            "all",
            False,
        ),
        "MarketStateStore._begin_quality_pass": (
            MarketStateStore,
            _SourceFamily.QUALITY,
            "pass",
            True,
        ),
        "MarketStateStore.publish_verdicts": (
            MarketStateStore,
            _SourceFamily.QUALITY,
            "pass",
            False,
        ),
        "VerdictPublisher.reset": (VerdictPublisher, _SourceFamily.QUALITY, "pass", False),
        "VerdictPublisher.forget": (VerdictPublisher, _SourceFamily.QUALITY, "pass", False),
        "MarketHub.set_candle_source": (MarketHub, _SourceFamily.CANDLE_BINDING, "source", True),
        "UniverseTracker.update": (UniverseTracker, _SourceFamily.LISTING, "listing", False),
        "UniverseTracker.watch": (UniverseTracker, _SourceFamily.LISTING, "watch", True),
        "UniverseTracker.unwatch": (UniverseTracker, _SourceFamily.LISTING, "watch", True),
        "UniverseRefresher.read_once": (UniverseRefresher, _SourceFamily.LISTING, "listing", True),
        "ScheduleKeeper.read_once": (ScheduleKeeper, _SourceFamily.SCHEDULE, "schedule", True),
        "_LinkRunner._after_failure": (
            ConnectionSupervisor,
            _SourceFamily.CONNECTION,
            "symbol",
            False,
        ),
        "_LinkRunner._shutdown": (ConnectionSupervisor, _SourceFamily.CONNECTION, "symbol", False),
        "_LinkRunner._on_listed": (ConnectionSupervisor, _SourceFamily.CONNECTION, "symbol", True),
        "_LinkRunner._hand_over": (ConnectionSupervisor, _SourceFamily.CONNECTION, "symbol", True),
        "_LinkRunner._read_frame": (ConnectionSupervisor, _SourceFamily.CONNECTION, "symbol", True),
        "BookSynchroniser._remove_symbol": (BookSynchroniser, _SourceFamily.BOOK, "symbol", False),
        "BookSynchroniser.commit_generation": (BookSynchroniser, _SourceFamily.BOOK, "all", False),
        "BookSynchroniser._drop_link": (BookSynchroniser, _SourceFamily.BOOK, "all", False),
        "BookSynchroniser._finish_build": (BookSynchroniser, _SourceFamily.BOOK, "symbol", True),
        "BookSynchroniser._schedule_rebuild": (
            BookSynchroniser,
            _SourceFamily.BOOK,
            "symbol",
            False,
        ),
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
        "BinanceMarketClient.fetch_instrument_risk": (
            BinanceMarketClient,
            _SourceFamily.RISK_LISTING,
            "risk_listing",
            True,
        ),
    }
)


def _scope_valid(shape: str, key: tuple[str, ...]) -> bool:
    fixed = {
        "handler": ("HANDLER",),
        "source": ("SOURCE",),
        "pass": ("PASS",),
        "watch": ("TRACKER_WATCH_ADMISSION",),
        "schedule": ("SCHEDULE",),
        "all": ("*",),
    }
    if shape in fixed:
        return key == fixed[shape]
    pair = len(key) == len(("scope", "row"))
    venues = {v.value for v in BINANCE_SEGMENTS}
    dynamic = {
        "symbol": len(key) == 1 and key[0] != "*",
        "session": len(key) == 1,
        "symbol_frames": pair and key[1] == "*",
        "listing": pair and key[0] == "LISTING_READ" and key[1] in venues,
        "host": pair and key[0] in venues and key[1] == "*",
        "proof": pair and key[0] in venues and key[1] != "*",
        "series": pair and key[1] in {tf.value for tf in TIMEFRAMES},
        "risk_listing": len(key) == 1 and key[0] in venues,
    }
    return dynamic.get(shape, False)


@dataclass(frozen=True, slots=True)
class _NativeQualityPass:
    bridge: "BinanceMarketSource"
    invocation: _ProducerInvocation

    def publish(self) -> MarketSourcePublishStatus:
        store = self.bridge._store()  # noqa: SLF001 - fixed native producer/controller private protocol
        if store._quality_source_invocation is not self.invocation:  # noqa: SLF001 - fixed native producer/controller private protocol
            return MarketSourcePublishStatus.STALE
        return self.invocation.operations._complete(self.invocation)  # noqa: SLF001 - fixed native producer/controller private protocol


class BinanceMarketSource:
    """One fixed native bridge; no transport ownership or donated source callback."""

    def collect_stage_a(self, intent: "TradeIntent") -> "NativeStageA":
        """Collect this owner's actual source/clock/config/book, without starting I/O."""
        from trader.risk.inputs import collect_native_stage_a  # noqa: PLC0415 - native composition cycle

        return collect_native_stage_a(self, intent)

    def __init__(self, bundle: BinanceClockBundle) -> None:
        if type(bundle) is not BinanceClockBundle:
            raise TypeError("an exact ready BinanceClockBundle is required")
        bundle._require_ready()  # noqa: SLF001 - fixed native producer/controller private protocol
        self._bundle = bundle
        self._controller: OwnedMarketController = bundle.repository.market_source()
        self._hub: MarketHub | None = None
        self._ready = False
        self._attempted = False
        self._operations: tuple[_SourceOperations, ...] = ()
        self._invocations: list[_ProducerInvocation] = []
        self._controls: dict[int, MarketControlKind | None] = {}
        self._risk_client = bundle.market
        self._risk_operations = self._risk_client._source_operations  # noqa: SLF001 - fixed native producer/controller private protocol
        self._risk_exchange_now = self._risk_client._exchange_now  # noqa: SLF001 - fixed native producer/controller private protocol
        self._risk_methods: tuple[tuple[str, object], ...] = (
            ("fetch_instrument_risk", BinanceMarketClient.fetch_instrument_risk),
            ("_get", BinanceMarketClient._get),  # noqa: SLF001 - fixed native producer/controller private protocol
            ("_rows", BinanceMarketClient._rows),  # noqa: SLF001 - fixed native producer/controller private protocol
            ("_whole", BinanceMarketClient._whole),  # noqa: SLF001 - fixed native producer/controller private protocol
        )
        self._risk_raw_get = ReadClient.get
        self._risk_clock_binding = ReadClient.require_clock_binding
        self._risk_validation_slots: dict[
            _ProducerInvocation, tuple[_ProducerInvocation, InstrumentRiskListing]
        ] = {}

    @property
    def writer(self) -> MarketSourceWriter:
        return self

    @property
    def reader(self) -> MarketSourceRead:
        return self._controller

    def _store(self) -> MarketStateStore:
        if self._hub is None:
            raise RuntimeError("native market producer is not bound")
        return self._hub._store  # noqa: SLF001 - fixed native producer/controller private protocol

    def _check_risk_client(self) -> None:
        """Inspect the fixed actual native read path, without invoking a read."""
        client, bundle = self._risk_client, self._bundle
        raw = bundle._raw_client  # noqa: SLF001 - fixed native producer/controller private protocol
        if (
            type(client) is not BinanceMarketClient
            or client is not bundle.market
            or type(raw) is not ReadClient
            or client._client is not raw  # noqa: SLF001 - fixed native producer/controller private protocol
            or client._clock is not bundle._clock  # noqa: SLF001 - fixed native producer/controller private protocol
            or client._exchange_now is not self._risk_exchange_now  # noqa: SLF001 - fixed native producer/controller private protocol
            or client._source_operations is not self._risk_operations  # noqa: SLF001 - fixed native producer/controller private protocol
            or self._risk_operations._owner is not client  # noqa: SLF001 - fixed native producer/controller private protocol
            or self._risk_operations._sink is not self  # noqa: SLF001 - fixed native producer/controller private protocol
            or raw._signer is not None  # noqa: SLF001 - fixed native producer/controller private protocol
        ):
            raise ValueError("the actual native risk read graph was replaced")
        expected_budgets = bundle._budgets  # noqa: SLF001 - fixed native producer/controller private protocol
        for budgets in (client._budgets, raw.budgets):  # noqa: SLF001 - fixed native producer/controller private protocol
            if set(budgets) != set(expected_budgets) or any(
                budgets[host] is not expected_budgets[host] for host in expected_budgets
            ):
                raise ValueError("risk reads must charge the actual native budget objects")
        self._risk_clock_binding(
            raw,
            settings=bundle._settings,  # noqa: SLF001 - fixed native producer/controller private protocol
            transport=bundle._transport,  # noqa: SLF001 - fixed native producer/controller private protocol
            on_clock_refused=bundle._handler,  # noqa: SLF001 - fixed native producer/controller private protocol
            time_source=bundle.exchange_time,
        )
        methods = (
            *((getattr(client, name), client, function) for name, function in self._risk_methods),
            (raw.get, raw, self._risk_raw_get),
        )
        if any(not _bound(actual, owner, function) for actual, owner, function in methods):
            raise ValueError("the actual native risk producer method was replaced")

    def _check_risk_terminal(
        self,
        invocation: _ProducerInvocation,
        terminal: object,
    ) -> tuple[_ProducerInvocation, InstrumentRiskListing]:
        self._registered(invocation)
        self._check_risk_client()
        if (
            invocation.family is not _SourceFamily.RISK_LISTING
            or invocation.operations is not self._risk_operations
            or not self._risk_operations._current(invocation)  # noqa: SLF001 - fixed native producer/controller private protocol
            or type(terminal) is not tuple
            or len(terminal) != _RISK_TERMINAL_ARITY
            or terminal[0] is not invocation
            or type(terminal[1]) is not InstrumentRiskListing
            or type(vars(terminal[1]).get("venue")) is not ContractVenue
            or terminal[1].venue not in BINANCE_SEGMENTS
            or invocation.key != (terminal[1].venue.value,)
            or self._risk_client._risk_source_terminal is not terminal  # noqa: SLF001 - fixed native producer/controller private protocol
        ):
            raise ValueError("the actual parsed risk terminal is no longer current")
        return cast("tuple[_ProducerInvocation, InstrumentRiskListing]", terminal)

    def _source_validate(self, invocation: _ProducerInvocation) -> None:
        """Final fixed native check after the controller's last graph preparation."""
        terminal = self._risk_validation_slots.get(invocation)
        self._check_risk_terminal(invocation, terminal)

    def _check_links(self, hub: MarketHub) -> None:
        """Validate native collaborator identities, never a copied equality/token."""
        store, tracker, sync = hub._store, hub._tracker, hub._sync  # noqa: SLF001 - fixed native producer/controller private protocol
        refresher, schedule, reconciler = hub._universe, hub._schedule, hub._reconciler  # noqa: SLF001 - fixed native producer/controller private protocol
        publisher, parts = hub._publisher, hub._supervisor._parts  # noqa: SLF001 - fixed native producer/controller private protocol
        direct = (
            (refresher._store, store),  # noqa: SLF001 - fixed native producer/controller private protocol
            (refresher._tracker, tracker),  # noqa: SLF001 - fixed native producer/controller private protocol
            (refresher._clock, hub._clock),  # noqa: SLF001 - fixed native producer/controller private protocol
            (refresher._rest, hub._rest),  # noqa: SLF001 - fixed native producer/controller private protocol
            (schedule._store, store),  # noqa: SLF001 - fixed native producer/controller private protocol
            (schedule._clock, hub._clock),  # noqa: SLF001 - fixed native producer/controller private protocol
            (schedule._rest, hub._rest),  # noqa: SLF001 - fixed native producer/controller private protocol
            (sync._store, store),  # noqa: SLF001 - fixed native producer/controller private protocol
            (sync._clock, hub._clock),  # noqa: SLF001 - fixed native producer/controller private protocol
            (reconciler._store, store),  # noqa: SLF001 - fixed native producer/controller private protocol
            (reconciler._listings, tracker),  # noqa: SLF001 - fixed native producer/controller private protocol
            (reconciler._books, sync),  # noqa: SLF001 - fixed native producer/controller private protocol
            (reconciler._clock, hub._clock),  # noqa: SLF001 - fixed native producer/controller private protocol
            (reconciler._rest, hub._rest),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._store, store),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._tracker, tracker),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._clock, hub._clock),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._policy, hub._policy),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._books, hub._books),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._links, hub._supervisor),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._rtt, self._bundle.metered_rest.window),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._lag, hub._lag),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._loop_lag, hub._loop_lag),  # noqa: SLF001 - fixed native producer/controller private protocol
            (parts.store, store),
            (parts.clock, hub._clock),  # noqa: SLF001 - fixed native producer/controller private protocol
            (parts.catalog, hub._catalog),  # noqa: SLF001 - fixed native producer/controller private protocol
            (parts.listener, hub._link_listeners),  # noqa: SLF001 - fixed native producer/controller private protocol
            (hub._books._sync, sync),  # noqa: SLF001 - fixed native producer/controller private protocol
        )
        methods = (
            (refresher._hook, hub, MarketHub._on_listing),  # noqa: SLF001 - fixed native producer/controller private protocol
            (schedule._estimate, hub, MarketHub._estimate),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._proofs, reconciler, Reconciler.proofs),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._ask_proof, reconciler, Reconciler.ask_proof),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._estimate, hub, MarketHub._estimate),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._resume, hub, MarketHub._resume_pending),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._watched, hub, MarketHub._watched_source),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._candles, hub, MarketHub._candle_source),  # noqa: SLF001 - fixed native producer/controller private protocol
            (parts.depth_sink, sync, BookSynchroniser.on_depth),
            (parts.book_top_sink, sync, BookSynchroniser.on_book_top),
            (parts.sink_failure, sync, BookSynchroniser.on_sink_failure),
            (parts.malformed_sink, sync, BookSynchroniser.on_malformed),
        )
        if any(actual is not expected for actual, expected in direct) or any(
            not _bound(actual, owner, function) for actual, owner, function in methods
        ):
            raise ValueError("native market collaborator graph was replaced")

    def _registry(self, hub: MarketHub) -> tuple[_SourceOperations, ...]:
        producers: tuple[object, ...] = (
            hub,
            hub._store,  # noqa: SLF001 - fixed native producer/controller private protocol
            hub._tracker,  # noqa: SLF001 - fixed native producer/controller private protocol
            hub._universe,  # noqa: SLF001 - fixed native producer/controller private protocol
            hub._schedule,  # noqa: SLF001 - fixed native producer/controller private protocol
            hub._supervisor,  # noqa: SLF001 - fixed native producer/controller private protocol
            hub._sync,  # noqa: SLF001 - fixed native producer/controller private protocol
            hub._reconciler,  # noqa: SLF001 - fixed native producer/controller private protocol
            hub._publisher,  # noqa: SLF001 - fixed native producer/controller private protocol
            self._risk_client,
        )
        kinds = (
            MarketHub,
            MarketStateStore,
            UniverseTracker,
            UniverseRefresher,
            ScheduleKeeper,
            ConnectionSupervisor,
            BookSynchroniser,
            Reconciler,
            VerdictPublisher,
            BinanceMarketClient,
        )
        if any(type(value) is not kind for value, kind in zip(producers, kinds, strict=True)):
            raise TypeError("native market producer classes must be exact")
        if hub._candle_store is not None:  # noqa: SLF001 - fixed native producer/controller private protocol
            if (
                type(hub._candle_store) is not CandleStore  # noqa: SLF001 - fixed native producer/controller private protocol
                or type(hub._candle_keeper) is not CandleKeeper  # noqa: SLF001 - fixed native producer/controller private protocol
            ):
                raise TypeError("native candles require their actual store and keeper")
            producers += (hub._candle_store, hub._candle_keeper)  # noqa: SLF001 - fixed native producer/controller private protocol
        elif hub._candle_keeper is not None:  # noqa: SLF001 - fixed native producer/controller private protocol
            raise ValueError("a native keeper has an actual native candle store")
        operations = tuple(cast("_Producer", producer)._source_operations for producer in producers)  # noqa: SLF001 - fixed native producer/controller private protocol
        for producer, operation in zip(producers, operations, strict=True):
            if type(operation) is not _SourceOperations or operation._owner is not producer:  # noqa: SLF001 - fixed native producer/controller private protocol
                raise TypeError("actual producer operations must belong to that producer")
            if operation._sink is None:  # noqa: SLF001 - fixed native producer/controller private protocol
                operation._bind(self)  # noqa: SLF001 - fixed native producer/controller private protocol
            elif operation._sink is not self:  # noqa: SLF001 - fixed native producer/controller private protocol
                raise ValueError("native producer already belongs to another source world")
        if len({id(value) for value in operations}) != len(operations):
            raise ValueError("native producer registry has no duplicate operations")
        return operations

    def bind(self, hub: MarketHub) -> None:
        """Bind the exact native world once, before exposure or source I/O."""
        if self._attempted:
            raise RuntimeError("native market binding was already attempted")
        if type(hub) is not MarketHub:
            raise TypeError("an exact MarketHub is required")
        if (
            hub._clock_service is not self._bundle.service  # noqa: SLF001 - fixed native producer/controller private protocol
            or hub._rest is not self._bundle.metered_rest  # noqa: SLF001 - fixed native producer/controller private protocol
            or hub._clock is not self._bundle._clock  # noqa: SLF001 - fixed native producer/controller private protocol
            or hub._store._source_writer is not self  # noqa: SLF001 - fixed native producer/controller private protocol
        ):
            raise ValueError("native market and clock must share their actual world")
        operations = self._registry(hub)
        self._check_risk_client()
        self._check_links(hub)
        self._attempted = True
        self._hub = hub
        self._operations = tuple(operations)
        expected = self._controller._capture()  # noqa: SLF001 - fixed native producer/controller private protocol
        revisions = tuple(operation._revision for operation in operations)  # noqa: SLF001 - fixed native producer/controller private protocol
        if any(operation._active for operation in operations):  # noqa: SLF001 - fixed native producer/controller private protocol
            raise RuntimeError("native source bind cannot capture an active producer")
        frame = self._frame()
        if revisions != tuple(operation._revision for operation in operations) or any(  # noqa: SLF001 - fixed native producer/controller private protocol
            operation._active  # noqa: SLF001 - fixed native producer/controller private protocol
            for operation in operations
        ):
            raise RuntimeError("native source changed during original graph capture")
        self._controller._bind(self, expected, frame, operations=self._operations)  # noqa: SLF001 - fixed native producer/controller private protocol
        self._ready = True

    def _hub_required(self) -> MarketHub:
        if self._hub is None:
            raise RuntimeError("native market source is not assembled")
        return self._hub

    def _series_source(self) -> MarketSeriesSource:
        hub = self._hub_required()
        if hub._candles is None:  # noqa: SLF001 - fixed native producer/controller private protocol
            return MarketSeriesSource.ABSENT
        if hub._candle_store is None or hub._candles is not hub._candle_store:  # noqa: SLF001 - fixed native producer/controller private protocol
            return MarketSeriesSource.DIAGNOSTIC_ONLY
        store, keeper = hub._candle_store, hub._candle_keeper  # noqa: SLF001 - fixed native producer/controller private protocol
        if (
            type(store) is not CandleStore
            or type(keeper) is not CandleKeeper
            or keeper._store is not store  # noqa: SLF001 - fixed native producer/controller private protocol
            or store._clock is not hub._clock  # noqa: SLF001 - fixed native producer/controller private protocol
            or keeper._clock is not hub._clock  # noqa: SLF001 - fixed native producer/controller private protocol
            or keeper._rest is not hub._rest  # noqa: SLF001 - fixed native producer/controller private protocol
            or not _bound(store._exchange, hub, MarketHub._exchange_now)  # noqa: SLF001 - fixed native producer/controller private protocol
            or not _bound(keeper._exchange, hub, MarketHub._exchange_now)  # noqa: SLF001 - fixed native producer/controller private protocol
            or hub._owned_kline_handler is None  # noqa: SLF001 - fixed native producer/controller private protocol
            or hub._store._kline_handler is not hub._owned_kline_handler  # noqa: SLF001 - fixed native producer/controller private protocol
        ):
            return MarketSeriesSource.DIAGNOSTIC_ONLY
        return MarketSeriesSource.NATIVE

    def _instrument(self, symbol: str) -> OwnedInstrument | None:
        store = self._store()
        snapshot, links = store.snapshot(symbol), store.links(symbol)
        tracked = store.tracked_since_mono_ns(symbol)
        if snapshot is None or links is None or tracked is None:
            return None
        observed = store._source_points.get(symbol, tracked)  # noqa: SLF001 - fixed native producer/controller private protocol
        return OwnedInstrument(
            snapshot,
            links.top,
            links.mark,
            links.book,
            tracked,
            store.activity_rate(symbol, observed),
            observed,
        )

    def _book(self, symbol: str) -> OwnedBook | None:
        hub, store = self._hub_required(), self._store()
        record = store.record(symbol)
        if record is None:
            return None
        entry = hub._sync._active_entry(symbol)  # noqa: SLF001 - fixed native producer/controller private protocol
        observed = None if entry is None else entry.source_facts_ns
        generation = None if entry is None else entry.generation.number
        links = store.links(symbol)
        return OwnedBook(
            InstrumentKey(record.venue, symbol),
            store.book_view(symbol, None),
            None if observed is None else hub._sync.facts(symbol, observed),  # noqa: SLF001 - fixed native producer/controller private protocol
            hub._reconciler.proofs(symbol),  # noqa: SLF001 - fixed native producer/controller private protocol
            None if links is None else links.book,
            generation,
            None if entry is None else entry.source_receipt_ns,
        )

    def _series(self, symbol: str, timeframe: Timeframe) -> OwnedSeries | None:
        hub = self._hub_required()
        if self._series_source() is not MarketSeriesSource.NATIVE:
            return None
        store = hub._candle_store  # noqa: SLF001 - fixed native producer/controller private protocol
        if store is None:
            return None
        segment, coverage = store.venue_of(symbol), store.coverage(symbol, timeframe)
        facts = store.series_facts(symbol)
        if segment is None or coverage is None or facts is None:
            return None
        fact = next(row for row in facts if row.timeframe is timeframe)
        return OwnedSeries(
            InstrumentKey(segment, symbol),
            timeframe,
            store.closed(symbol, timeframe),
            coverage.count,
            coverage.first_open_ms,
            coverage.last_open_ms,
            coverage.gaps,
            coverage.incomplete,
            fact,
            None,
        )

    def _connections(self) -> tuple[OwnedConnection, ...]:
        supervisor = self._hub_required()._supervisor  # noqa: SLF001 - fixed native producer/controller private protocol
        facts = supervisor.link_facts()
        rows: list[OwnedConnection] = []
        for runner in supervisor._runners.values():  # noqa: SLF001 - fixed native producer/controller private protocol
            current = runner._current  # noqa: SLF001 - fixed native producer/controller private protocol
            rows.append(
                OwnedConnection(
                    runner.name, None if current is None else current.generation, facts[runner.name]
                )
            )
        return tuple(sorted(rows, key=lambda row: row.name))

    def _sessions(self) -> tuple[OwnedSession, ...]:
        store = self._store()
        return tuple(
            OwnedSession(
                state,
                receipt.mono_ns,
                receipt.utc_ns,
                DataSource.REST
                if store._source_session_streams[group] == SCHEDULE_STREAM  # noqa: SLF001 - fixed native producer/controller private protocol
                else DataSource.STREAM,
            )
            for group, (state, receipt) in sorted(store._source_sessions.items())  # noqa: SLF001 - fixed native producer/controller private protocol
        )

    def _schedule(self) -> OwnedSchedule | None:
        keeper = self._hub_required()._schedule  # noqa: SLF001 - fixed native producer/controller private protocol
        schedule, mono = keeper._source_schedule, keeper._source_schedule_mono  # noqa: SLF001 - fixed native producer/controller private protocol
        if schedule is None or mono is None:
            return None
        return OwnedSchedule(schedule, mono, OriginalTimeBasis.HOST_UTC_UNMAPPED, self._sessions())

    def _listing(self, venue: ContractVenue) -> OwnedListing | None:
        tracker = self._hub_required()._tracker  # noqa: SLF001 - fixed native producer/controller private protocol
        listing, mono = tracker.listing(venue), tracker._fetched_mono.get(venue)  # noqa: SLF001 - fixed native producer/controller private protocol
        if listing is None or mono is None:
            return None
        records = {row.symbol: row for row in listing.records}
        actual = {
            symbol: row
            for symbol, row in self._store()._records.items()  # noqa: SLF001 - fixed native producer/controller private protocol
            if row.venue is venue
        }
        if records != actual:
            raise RuntimeError("listing Store/Tracker composite is incomplete")
        return OwnedListing(listing, mono, OriginalTimeBasis.HOST_UTC_UNMAPPED)

    def _frame(self) -> MarketSourceFrame:
        hub, store = self._hub_required(), self._store()
        listings = tuple(
            row for venue in BINANCE_SEGMENTS if (row := self._listing(venue)) is not None
        )
        symbols = tuple(snapshot.record.symbol for snapshot in store.snapshots())
        instruments = tuple(
            point for symbol in symbols if (point := self._instrument(symbol)) is not None
        )
        books = tuple(book for symbol in symbols if (book := self._book(symbol)) is not None)
        series: tuple[OwnedSeries, ...] = ()
        if self._series_source() is MarketSeriesSource.NATIVE and hub._candle_store is not None:  # noqa: SLF001 - fixed native producer/controller private protocol
            series = tuple(
                bar
                for symbol in hub._candle_store.tracked  # noqa: SLF001 - fixed native producer/controller private protocol
                for frame in TIMEFRAMES
                if (bar := self._series(symbol, frame)) is not None
            )
        current = store._quality  # noqa: SLF001 - fixed native producer/controller private protocol
        invalidation = store.last_invalidation
        last = (
            None
            if invalidation is None
            else OwnedInvalidation(
                invalidation.reason,
                invalidation.at_mono_ns,
                invalidation.symbols,
                invalidation.epoch,
            )
        )
        return MarketSourceFrame(
            VenueId.BINANCE,
            hub._policy,  # noqa: SLF001 - fixed native producer/controller private protocol
            hub._publisher._book_policy,  # noqa: SLF001 - fixed native producer/controller private protocol
            listings,
            self._schedule(),
            instruments,
            self._connections(),
            books,
            series,
            hub._tracker.watched,  # noqa: SLF001 - fixed native producer/controller private protocol
            store.capture_quality_pass(),
            tuple(current.verdicts.items()),
            current.global_verdict,
            last,
            store.epoch,
            self._series_source(),
        )

    def _registered(self, invocation: _ProducerInvocation) -> None:
        if (
            invocation.operations not in self._operations
            or invocation.owner is not invocation.operations._owner  # noqa: SLF001 - fixed native producer/controller private protocol
        ):
            raise ValueError("source invocation is not an actual registered producer")
        row = _CALLSITES.get(invocation.callsite)
        if (
            row is None
            or type(invocation.owner) is not row[0]
            or invocation.family is not row[1]
            or not _scope_valid(row[2], invocation.key)
        ):
            raise ValueError("source callsite does not belong to its actual producer")
        if invocation.family is _SourceFamily.RISK_LISTING:
            slot = self._risk_operations._slots.get((invocation.family, invocation.key))  # noqa: SLF001 - fixed native producer/controller private protocol
            if (
                type(invocation) is not _ProducerInvocation
                or invocation.operations is not self._risk_operations
                or invocation.owner is not self._risk_client
                or invocation.ended
                or slot is None
                or not any(active is invocation for active in slot.active)
            ):
                raise ValueError("only an actual active native risk invocation is registered")

    def _source_begin(
        self, invocation: _ProducerInvocation, control: MarketControlKind | None
    ) -> object | None:
        if not self._ready:
            return None
        self._registered(invocation)
        if (
            invocation.family is _SourceFamily.RISK_LISTING
            and control is not MarketControlKind.RISK_LISTING_REFRESH
        ):
            raise ValueError("an actual risk read begins with its fixed refresh close")
        self._invocations = [row for row in self._invocations if not row.ended and not row.aborted]
        self._controls = {id(row): self._controls[id(row)] for row in self._invocations}
        for parent in reversed(self._invocations):
            if (
                (parent.callsite, invocation.callsite) in _COMPOSITE_CHILDREN
                and parent.family is invocation.family
                and parent.key == invocation.key
                and self._controls.get(id(parent)) is not None
                and parent.operations._current(parent)  # noqa: SLF001 - fixed native producer/controller private protocol
            ):
                self._invocations.append(invocation)
                self._controls[id(invocation)] = control
                return parent.expected_root
        self._invocations.append(invocation)
        self._controls[id(invocation)] = control
        if control is not None:
            expected = self._controller._close(self, invocation.family, invocation.key, control)  # noqa: SLF001 - fixed native producer/controller private protocol
            if invocation.family is _SourceFamily.RISK_LISTING:
                self._check_risk_client()
            return expected
        return self._controller._capture()  # noqa: SLF001 - fixed native producer/controller private protocol

    def _source_abort(self, invocation: _ProducerInvocation) -> None:
        if not self._ready:
            return
        self._registered(invocation)
        kind = self._controls.get(id(invocation)) or MarketControlKind.SOURCE_REPLACED
        self._controller._close(self, invocation.family, invocation.key, kind)  # noqa: SLF001 - fixed native producer/controller private protocol

    def _listing_updates(self, invocation: _ProducerInvocation) -> tuple[_MarketUpdate, ...]:
        if type(invocation.owner) is UniverseTracker:
            return (_WatchUpdate(self._hub_required()._tracker.watched),)  # noqa: SLF001 - fixed native producer/controller private protocol
        listing = self._listing(ContractVenue(invocation.key[1]))
        if listing is None or invocation.expected_root is None:
            return ()
        current = {InstrumentKey(row.venue, row.symbol) for row in listing.listing.records}
        rows: list[_MarketUpdate] = [_ListingUpdate(listing)]
        rows.extend(_InstrumentUpdate(key, self._instrument(key.symbol)) for key in current)
        # Only removed keys in this actual listing segment are deleted. All other
        # immutable rows are shared, and deletion grants no unrelated repair.
        market = cast("_Root", invocation.expected_root).market
        if market is not None:
            previous = market.observations
            venue = listing.listing.venue
            rows.extend(
                _InstrumentUpdate(key, None)
                for key in previous.instruments
                if key.segment is venue and key not in current
            )
            rows.extend(
                _BookUpdate(key, None)
                for key in previous.books
                if key.segment is venue and key not in current
            )
            rows.extend(
                _SeriesUpdate(key, frame, None)
                for key, frame in previous.series
                if key.segment is venue and key not in current
            )
        return tuple(rows)

    def _instrument_updates(self, invocation: _ProducerInvocation) -> tuple[_MarketUpdate, ...]:
        point = self._instrument(invocation.key[0])
        if point is None:
            return ()
        return (
            _InstrumentUpdate(InstrumentKey(point.snapshot.record.venue, invocation.key[0]), point),
        )

    def _schedule_updates(self, _invocation: _ProducerInvocation) -> tuple[_MarketUpdate, ...]:
        return (_ScheduleUpdate(self._schedule()),)

    def _connection_updates(self, invocation: _ProducerInvocation) -> tuple[_MarketUpdate, ...]:
        supervisor = self._hub_required()._supervisor  # noqa: SLF001 - fixed native producer/controller private protocol
        terminal = supervisor._source_connection  # noqa: SLF001 - fixed native producer/controller private protocol
        if terminal is None:
            return ()
        runner, connection = terminal
        if (
            runner.name != invocation.key[0]
            or supervisor._runners.get(runner.key) is not runner  # noqa: SLF001 - exact native runner registry identity
            or runner._current is not connection  # noqa: SLF001 - fixed native producer/controller private protocol
        ):
            return ()
        points = tuple(row for row in self._connections() if row.name == runner.name)
        if (
            supervisor._runners.get(runner.key) is not runner  # noqa: SLF001 - exact native runner registry identity
            or runner._current is not connection  # noqa: SLF001 - fixed native producer/controller private protocol
            or supervisor._source_connection is not terminal  # noqa: SLF001 - fixed native producer/controller private protocol
        ):
            return ()
        # A frame during subscription cannot repair a loss/stop fence.
        return tuple(
            _ConnectionUpdate(row.name, row)
            for row in points
            if row.generation == connection.generation and row.facts.phase is LinkPhase.LIVE
        )

    def _book_updates(self, invocation: _ProducerInvocation) -> tuple[_MarketUpdate, ...]:
        sync = self._hub_required()._sync  # noqa: SLF001 - fixed native producer/controller private protocol
        entry = sync._source_entry  # noqa: SLF001 - fixed native producer/controller private protocol
        symbol = invocation.key[0]
        if (
            entry is None
            or entry.target.symbol != symbol
            or sync._active_entry(symbol) is not entry  # noqa: SLF001 - fixed native producer/controller private protocol
        ):
            return ()
        point = self._book(symbol)
        if sync._source_entry is not entry or sync._active_entry(symbol) is not entry:  # noqa: SLF001 - fixed native producer/controller private protocol
            return ()
        if (
            point is None
            or point.view is None
            or point.view.state not in (BookState.SEEDED, BookState.SYNCED)
        ):
            return ()
        return (_BookUpdate(point.key, point),)

    def _proof_updates(self, invocation: _ProducerInvocation) -> tuple[_MarketUpdate, ...]:
        point = self._book(invocation.key[1])
        if point is None or point.key.segment.value != invocation.key[0]:
            return ()
        return (_BookUpdate(point.key, point),)

    def _series_updates(self, invocation: _ProducerInvocation) -> tuple[_MarketUpdate, ...]:
        store = self._hub_required()._candle_store  # noqa: SLF001 - fixed native producer/controller private protocol
        terminal = None if store is None else store._source_series_terminal  # noqa: SLF001 - fixed native producer/controller private protocol
        if terminal is None or terminal[0] is not invocation:
            return ()
        rows: list[_MarketUpdate] = []
        for frame in terminal[1]:
            point = self._series(invocation.key[0], frame)
            if point is not None:
                rows.append(_SeriesUpdate(point.key, frame, point))
        if store is None or store._source_series_terminal is not terminal:  # noqa: SLF001 - fixed native producer/controller private protocol
            return ()
        return tuple(rows)

    def _binding_updates(self, _invocation: _ProducerInvocation) -> tuple[_MarketUpdate, ...]:
        return (_SeriesBindingUpdate(self._series_source()),)

    def _quality_updates(self, invocation: _ProducerInvocation) -> tuple[_MarketUpdate, ...]:
        store = self._store()
        candidate = store._quality_candidate  # noqa: SLF001 - fixed native producer/controller private protocol
        if candidate is None or store._quality_source_invocation is not invocation:  # noqa: SLF001 - fixed native producer/controller private protocol
            return ()
        copied = copy_quality_pass(candidate)
        rows: list[_MarketUpdate] = [
            _QualityUpdate(
                copied,
                tuple(
                    (row.final.symbol, row.final) for row in copied.rows if not row.final.excluded
                ),
                copied.global_verdict,
            )
        ]
        invalidation = store.last_invalidation
        if invalidation is not None:
            rows.append(
                _InvalidationUpdate(
                    OwnedInvalidation(
                        invalidation.reason,
                        invalidation.at_mono_ns,
                        invalidation.symbols,
                        invalidation.epoch,
                    ),
                    store.epoch,
                )
            )
        return tuple(rows)

    def _risk_listing_updates(self, invocation: _ProducerInvocation) -> tuple[_MarketUpdate, ...]:
        terminal = self._risk_validation_slots.get(invocation)
        terminal = self._check_risk_terminal(invocation, terminal)
        value = OwnedRiskListing(
            listing=terminal[1], read_time_basis=OriginalTimeBasis.HOST_UTC_UNMAPPED
        )
        self._check_risk_terminal(invocation, terminal)
        return (_RiskListingUpdate(value),)

    def _complete_risk_listing(self, invocation: _ProducerInvocation) -> MarketSourcePublishStatus:
        terminal = self._check_risk_terminal(invocation, self._risk_client._risk_source_terminal)  # noqa: SLF001 - fixed native producer/controller private protocol
        if invocation in self._risk_validation_slots:
            raise ValueError("an actual risk terminal is already being consumed")
        self._risk_validation_slots[invocation] = terminal
        try:
            updates = self._updates(invocation)
            if invocation.operations._stage(invocation, updates) is None:  # noqa: SLF001 - fixed native producer/controller private protocol
                return MarketSourcePublishStatus.STALE
            return self._consume(invocation.operations, invocation.family, invocation.key)
        finally:
            self._risk_validation_slots.pop(invocation, None)

    def _updates(self, invocation: _ProducerInvocation) -> tuple[_MarketUpdate, ...]:
        if not _CALLSITES[invocation.callsite][3]:
            return ()
        capture: dict[_SourceFamily, Callable[[_ProducerInvocation], tuple[_MarketUpdate, ...]]] = {
            _SourceFamily.LISTING: self._listing_updates,
            _SourceFamily.INSTRUMENT: self._instrument_updates,
            _SourceFamily.SCHEDULE: self._schedule_updates,
            _SourceFamily.SESSION: self._schedule_updates,
            _SourceFamily.CONNECTION: self._connection_updates,
            _SourceFamily.BOOK: self._book_updates,
            _SourceFamily.PROOF: self._proof_updates,
            _SourceFamily.SERIES: self._series_updates,
            _SourceFamily.CANDLE_BINDING: self._binding_updates,
            _SourceFamily.QUALITY: self._quality_updates,
            _SourceFamily.RISK_LISTING: self._risk_listing_updates,
        }
        return capture[invocation.family](invocation)

    def _source_complete(self, invocation: _ProducerInvocation) -> MarketSourcePublishStatus:
        if not self._ready:
            return MarketSourcePublishStatus.STALE
        self._registered(invocation)
        if invocation.family is _SourceFamily.RISK_LISTING:
            return self._complete_risk_listing(invocation)
        updates = self._updates(invocation)
        if not updates or invocation.operations._stage(invocation, updates) is None:  # noqa: SLF001 - fixed native producer/controller private protocol
            return MarketSourcePublishStatus.STALE
        return self._consume(invocation.operations, invocation.family, invocation.key)

    def _consume(
        self, operations: _SourceOperations, family: _SourceFamily, key: tuple[str, ...]
    ) -> MarketSourcePublishStatus:
        completed = operations._claim(family, key)  # noqa: SLF001 - fixed native producer/controller private protocol
        if completed is None or completed.invocation.expected_root is None:
            return MarketSourcePublishStatus.STALE
        return self._controller._publish(  # noqa: SLF001 - fixed native producer/controller private protocol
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
        invocation = self._store()._quality_source_invocation  # noqa: SLF001 - fixed native producer/controller private protocol
        if invocation is None:
            raise RuntimeError("only the actual Store can begin native quality publication")
        return _NativeQualityPass(self, invocation)

    def close_control(self, kind: MarketControlKind, *, symbols: tuple[str, ...]) -> None:
        if not self._ready:
            return
        for symbol in symbols or ("*",):
            self._controller._close(self, _SourceFamily.INSTRUMENT, (symbol,), kind)  # noqa: SLF001 - fixed native producer/controller private protocol


def build_binance_market_source(bundle: BinanceClockBundle) -> BinanceMarketSource:
    """Construct a no-I/O binding for the SAME existing native repository."""
    return BinanceMarketSource(bundle)
