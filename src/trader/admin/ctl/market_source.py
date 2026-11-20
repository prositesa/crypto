"""Native market originals on the existing financial root.

This bridge maps its bound producer composition onto the repository's market child. Exchange
payloads are validated where they are parsed; this module checks the composition once, at bind.
Legacy judgment UTC and REST host times remain unmapped. No public frame/provider/sequence can be
donated for installation: only an actual registered producer completion installs a row.
"""

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final, Protocol, cast

from trader.admin.ctl.clock_service import BinanceClockBundle, DurableBinanceClockBundle
from trader.admin.ctl.paper_clock_binding import (
    NativePaperMarketBundle,
    is_native_paper_market_bundle,
    native_paper_market_bundle_values,
)
from trader.config import keys
from trader.config.settings import Settings
from trader.marketdata.book_sync import BookSynchroniser
from trader.marketdata.candle_keeper import CandleKeeper
from trader.marketdata.candle_store import CandleStore
from trader.marketdata.link import MAX_RECONNECT_LOG
from trader.marketdata.publisher import UNIVERSE_MARK_LINK, UNIVERSE_TOP_LINK, VerdictPublisher
from trader.marketdata.refresh import SCHEDULE_STREAM
from trader.marketdata.session import MarketHub
from trader.marketdata.state import MarketStateStore
from trader.marketdata.universe import UniverseTracker
from trader.risk.durable_repository import DurableRiskRepository
from trader.risk.inputs import NativeStageA, NativeStageAUnavailable
from trader.risk.market_source import OwnedMarketController, _compact_fences, _market_blocked
from trader.risk.memory_store import NativeRiskRepository, _Root
from trader.risk.memory_store import _OwnedClock as _CandleOwnedClock
from trader.risk.native_paper import NativePaperRiskRepository
from trader.risk.paper_config import (
    _NATIVE_PAPER_ACCOUNT_KEYS,
    NativePaperConfigurationOwner,
    PaperConfigurationOwner,
    PaperConfigurationUnavailable,
    _ConfigActive,
)
from trader.risk.stage_a import _decision_rows, _series
from trader.risk.virtual_account import _OwnedVirtual
from trader_domain.candles import TIMEFRAMES, Timeframe, last_closed_open_ms, parse_timeframe
from trader_domain.clock import (
    NS_PER_MS,
    ClockBracketRead,
    ClockOffsetSnapshot,
    ClockOffsetState,
    SystemClock,
)
from trader_domain.clock_plan import (
    ClockDependency,
    ClockMismatch,
    CompiledClockPlan,
    check_clock_plan,
    compile_clock_plan,
)
from trader_domain.coin_map import CoinListing, CoinMap, CoinMapPolicy, MatchState, build_coin_map
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_models import DataSource, HubQuoteStatistics24hRead
from trader_domain.market_quality import (
    BASELINE_STEP_NS,
    MAX_LAG_SAMPLES,
    MAX_REST_HOSTS,
    REST_RTT_SAMPLES,
    BookFacts,
    ConnectionFacts,
    LinkPhase,
    QualityPolicy,
    RestProof,
    RestRttWindow,
    SampleWindow,
)
from trader_domain.market_source import (
    _BIND_NATIVE_QUALITY_OPERATIONS,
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
    _NativeQualityRun,
    _NativeQualityUpdate,
    _NativeQualityValidate,
    _prepare_instrument_pass,
    _prepare_quality_pass,
    _prepare_schedule_pass,
    _ProducerInvocation,
    _RiskListingUpdate,
    _SeriesBindingUpdate,
    _SeriesContractPriceUpdate,
    _SeriesPassUpdate,
    _SeriesUpdate,
    _SourceFamily,
    _SourceOperations,
    _WatchUpdate,
)
from trader_domain.order_book import BookState
from trader_domain.paper_config import PaperRiskSelection, _same_risk_native
from trader_domain.quality_publication import (
    NativeQualityPassPublication,
    NativeQualityTime,
    NativeQualityUnavailableError,
    _copy_native_history,
    _NativeQualityRaw,
    _NativeSymbolRaw,
    _NativeWindow,
    copy_native_quality_pass,
)
from trader_domain.risk_evaluate import derive_inputs
from trader_domain.risk_inputs import (
    CoinMappingFacts,
    CoinMatch,
    InstrumentRiskListing,
    SeriesCompleteness,
)
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_limits import RiskMethod
from trader_domain.risk_stats import BarClock, CoinSeries
from trader_domain.venues import BINANCE_SEGMENTS, InstrumentKey, VenueId

if TYPE_CHECKING:
    from trader.config.native_runtime import NativeConfigurationOwner
    from trader_domain.market_models import SymbolSnapshot


class _Producer(Protocol):
    _source_operations: _SourceOperations


# Only genuine synchronous parent/child transitions of the SAME scope coalesce.
# Neither a later latest Root nor an unrelated family can replace the predecessor.
_COMPOSITE_CHILDREN = (
    ("UniverseRefresher.read_once", "MarketStateStore.set_listing"),
    ("UniverseRefresher.read_once", "UniverseTracker.update"),
    ("BookSynchroniser._finish_build", "MarketStateStore.attach_book"),
)

# Native operation registry: family, key-shape, positive terminal.
_CALLSITES = MappingProxyType(
    {
        "MarketStateStore.set_listing": (_SourceFamily.LISTING, "listing", False),
        "MarketStateStore.apply_book_top": (_SourceFamily.INSTRUMENT, "symbol", True),
        "MarketStateStore._apply_one_mark": (_SourceFamily.INSTRUMENT, "symbol", True),
        "MarketStateStore.apply_session": (_SourceFamily.SESSION, "session", True),
        "MarketStateStore.set_kline_handler": (_SourceFamily.CANDLE_BINDING, "handler", True),
        "MarketStateStore.attach_book": (_SourceFamily.BOOK, "symbol", False),
        "MarketStateStore.detach_book": (_SourceFamily.BOOK, "symbol", False),
        "MarketStateStore.mark_connection_down": (_SourceFamily.CONNECTION, "symbol", False),
        "MarketStateStore.invalidate_all": (_SourceFamily.INSTRUMENT, "all", False),
        "MarketStateStore._begin_quality_pass": (_SourceFamily.QUALITY, "pass", True),
        "MarketStateStore.publish_verdicts": (_SourceFamily.QUALITY, "pass", False),
        "VerdictPublisher._produce_native_quality": (_SourceFamily.QUALITY, "native_pass", True),
        "VerdictPublisher.reset": (_SourceFamily.QUALITY, "pass", False),
        "VerdictPublisher.forget": (_SourceFamily.QUALITY, "pass", False),
        "MarketHub.set_candle_source": (_SourceFamily.CANDLE_BINDING, "source", True),
        "UniverseTracker.update": (_SourceFamily.LISTING, "listing", False),
        "UniverseTracker.watch": (_SourceFamily.LISTING, "watch", True),
        "UniverseTracker.unwatch": (_SourceFamily.LISTING, "watch", True),
        "UniverseRefresher.read_once": (_SourceFamily.LISTING, "listing", True),
        "ScheduleKeeper.read_once": (_SourceFamily.SCHEDULE, "schedule", True),
        "_LinkRunner._after_failure": (_SourceFamily.CONNECTION, "symbol", False),
        "_LinkRunner._shutdown": (_SourceFamily.CONNECTION, "symbol", False),
        "_LinkRunner._on_listed": (_SourceFamily.CONNECTION, "symbol", True),
        "_LinkRunner._hand_over": (_SourceFamily.CONNECTION, "symbol", True),
        "_LinkRunner._read_frame": (_SourceFamily.CONNECTION, "symbol", True),
        "BookSynchroniser._remove_symbol": (_SourceFamily.BOOK, "symbol", False),
        "BookSynchroniser.commit_generation": (_SourceFamily.BOOK, "all", False),
        "BookSynchroniser._drop_link": (_SourceFamily.BOOK, "all", False),
        "BookSynchroniser._finish_build": (_SourceFamily.BOOK, "symbol", True),
        "BookSynchroniser._schedule_rebuild": (_SourceFamily.BOOK, "symbol", False),
        "BookSynchroniser._pull_book": (_SourceFamily.BOOK, "symbol", False),
        "BookSynchroniser._apply_serving": (_SourceFamily.BOOK, "symbol", True),
        "Reconciler.forget": (_SourceFamily.PROOF, "all", False),
        "Reconciler.reset": (_SourceFamily.PROOF, "all", False),
        "Reconciler.ask_proof": (_SourceFamily.PROOF, "host", False),
        "Reconciler._take_row": (_SourceFamily.PROOF, "proof", True),
        "CandleStore.track": (_SourceFamily.SERIES, "symbol_frames", False),
        "CandleStore.untrack": (_SourceFamily.SERIES, "symbol_frames", False),
        "CandleStore._take_closed": (_SourceFamily.SERIES, "series", True),
        "CandleStore.on_kline.contract_price": (_SourceFamily.SERIES, "contract_price", True),
        "CandleStore.add_history": (_SourceFamily.SERIES, "series", True),
        "CandleStore.request_recheck": (_SourceFamily.SERIES, "all", False),
        "CandleStore.complete": (_SourceFamily.SERIES, "series", True),
        "CandleStore.fail": (_SourceFamily.SERIES, "series", False),
        "CandleStore.abandon": (_SourceFamily.SERIES, "series", False),
        "BinanceMarketClient.fetch_instrument_risk": (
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
        "native_pass": key == ("NATIVE_PASS",),
        "host": pair and key[0] in venues and key[1] == "*",
        "proof": pair and key[0] in venues and key[1] != "*",
        "series": pair and key[1] in {tf.value for tf in TIMEFRAMES},
        "contract_price": pair and key[0] != "*" and key[1] == "CONTRACT_PRICE",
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

    def series_completeness(
        self, key: InstrumentKey, timeframe: Timeframe
    ) -> SeriesCompleteness | None:
        """Read the same published history and its original UTC; never sample or publish."""
        return _read_series_completeness(self, key, timeframe)

    def collect_stage_a(self, intent: "TradeIntent") -> "NativeStageA":
        """Collect this owner's actual source/clock/config/book, without starting I/O."""
        return collect_native_stage_a(self, intent)

    def __init__(
        self, bundle: BinanceClockBundle | DurableBinanceClockBundle | NativePaperMarketBundle
    ) -> None:
        if type(bundle) in (BinanceClockBundle, DurableBinanceClockBundle):
            cast("BinanceClockBundle | DurableBinanceClockBundle", bundle)._require_ready()  # noqa: SLF001 - fixed native producer/controller private protocol
        elif is_native_paper_market_bundle(bundle):
            native_paper_market_bundle_values(bundle)
        else:
            raise TypeError("an exact ready BinanceClockBundle is required")
        self._bundle = bundle
        self._controller: OwnedMarketController = bundle.repository.market_source()
        self._hub: MarketHub | None = None
        self._configuration_owner: NativeConfigurationOwner | None = None
        self._ready = False
        self._attempted = False
        self._operations: tuple[_SourceOperations, ...] = ()
        self._invocations: list[_ProducerInvocation] = []
        self._controls: dict[int, MarketControlKind | None] = {}
        self._risk_client = bundle.market
        self._risk_operations = self._risk_client._source_operations  # noqa: SLF001 - fixed native producer/controller private protocol
        self._risk_validation_slots: dict[
            _ProducerInvocation, tuple[_ProducerInvocation, InstrumentRiskListing]
        ] = {}

    def bind_configuration(self, owner: "NativeConfigurationOwner") -> None:
        from trader.config.native_runtime import NativeConfigurationOwner  # noqa: PLC0415 -- Avoid configured source import cycle.

        if (
            type(owner) is not NativeConfigurationOwner
            or type(self._bundle) is not DurableBinanceClockBundle
            or self._configuration_owner is not None
        ):
            raise NativeStageAUnavailable("native LIVE configuration binding refused")
        owner.bind(self._bundle.repository)
        self._configuration_owner = owner

    @property
    def configuration_owner(self) -> "NativeConfigurationOwner | None":
        return self._configuration_owner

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
        """The risk read path is the bundle's unsigned client on its shared weight budgets.

        Checked once, at bind: the public read path carries no key, and every risk read charges
        the actual HostKind WeightBudget objects of this bundle (exchange ban protection).
        """
        client, bundle = self._risk_client, self._bundle
        raw = bundle._raw_client  # noqa: SLF001 - fixed native producer/controller private protocol
        if (
            client is not bundle.market
            or client._client is not raw  # noqa: SLF001 - fixed native producer/controller private protocol
            or client._clock is not bundle._clock  # noqa: SLF001 - fixed native producer/controller private protocol
            or raw._signer is not None  # noqa: SLF001 - fixed native producer/controller private protocol
        ):
            raise ValueError("the native risk read path must be the bundle's unsigned client")
        expected_budgets = bundle._budgets  # noqa: SLF001 - fixed native producer/controller private protocol
        for budgets in (client._budgets, raw.budgets):  # noqa: SLF001 - fixed native producer/controller private protocol
            if set(budgets) != set(expected_budgets) or any(
                budgets[host] is not expected_budgets[host] for host in expected_budgets
            ):
                raise ValueError("risk reads must charge the actual native budget objects")
        raw.require_clock_binding(
            settings=bundle._settings,  # noqa: SLF001 - fixed native producer/controller private protocol
            transport=bundle._transport,  # noqa: SLF001 - fixed native producer/controller private protocol
            on_clock_refused=bundle._handler,  # noqa: SLF001 - fixed native producer/controller private protocol
            time_source=bundle.exchange_time,
        )

    def _check_risk_terminal(
        self,
        invocation: _ProducerInvocation,
        terminal: tuple[_ProducerInvocation, InstrumentRiskListing] | None,
    ) -> tuple[_ProducerInvocation, InstrumentRiskListing]:
        """The parsed listing belongs to this current risk read, its segment and its client."""
        if (
            terminal is None
            or invocation.family is not _SourceFamily.RISK_LISTING
            or invocation.operations is not self._risk_operations
            or not self._risk_operations._current(invocation)  # noqa: SLF001 - fixed native producer/controller private protocol
            or terminal[0] is not invocation
            or terminal[1].venue not in BINANCE_SEGMENTS
            or invocation.key != (terminal[1].venue.value,)
            or self._risk_client._risk_source_terminal is not terminal  # noqa: SLF001 - fixed native producer/controller private protocol
        ):
            raise ValueError("the actual parsed risk terminal is no longer current")
        return terminal

    def _source_validate(self, invocation: _ProducerInvocation) -> None:
        """Final native check after the controller's last graph preparation."""
        self._check_risk_terminal(invocation, self._risk_validation_slots.get(invocation))

    async def quote_statistics_24h_snapshot(self, symbol: str) -> HubQuoteStatistics24hRead:
        """The bound Hub's optional public 24h read; DATA grants no entry."""
        if not self._ready:
            raise NativeStageAUnavailable("native market source is not bound")
        return await self._hub_required().quote_statistics_24h_snapshot(symbol)

    # SHIM-UNTIL-S17: sys/service/paper_financial_source.py (quote adapter) still looks this up.
    def _validate_quote_statistics_24h_read(self, reading: HubQuoteStatistics24hRead) -> None:
        """No check remains: the read is validated where it is parsed and built."""
        del reading

    def _contract_source_view(self) -> "_ContractSourceContext | None":
        """The contract view CandleStore stages and records against.

        None until the bind completes: the bind captures the pre-existing DATA first, so no raw
        contract price is staged against a Source that is not exposed yet.
        """
        if not self._ready:
            return None
        return _CONTRACT_SOURCE_CONTEXT(self)

    def _check_links(self, hub: MarketHub) -> None:
        """The hub parts share one store/tracker/clock/rest graph; checked once, at bind."""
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
        hooks = (
            (refresher._hook, hub._on_listing),  # noqa: SLF001 - fixed native producer/controller private protocol
            (schedule._estimate, hub._estimate),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._proofs, reconciler.proofs),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._ask_proof, reconciler.ask_proof),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._estimate, hub._estimate),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._resume, hub._resume_pending),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._watched, hub._watched_source),  # noqa: SLF001 - fixed native producer/controller private protocol
            (publisher._candles, hub._candle_source),  # noqa: SLF001 - fixed native producer/controller private protocol
            (parts.depth_sink, sync.on_depth),
            (parts.book_top_sink, sync.on_book_top),
            (parts.sink_failure, sync.on_sink_failure),
            (parts.malformed_sink, sync.on_malformed),
        )
        if any(actual is not expected for actual, expected in direct) or any(
            actual != expected for actual, expected in hooks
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
        if hub._candle_store is not None:  # noqa: SLF001 - fixed native producer/controller private protocol
            if hub._candle_keeper is None:  # noqa: SLF001 - fixed native producer/controller private protocol
                raise TypeError("native candles require their actual store and keeper")
            producers += (hub._candle_store, hub._candle_keeper)  # noqa: SLF001 - fixed native producer/controller private protocol
        elif hub._candle_keeper is not None:  # noqa: SLF001 - fixed native producer/controller private protocol
            raise ValueError("a native keeper has an actual native candle store")
        operations = tuple(cast("_Producer", producer)._source_operations for producer in producers)  # noqa: SLF001 - fixed native producer/controller private protocol
        for producer, operation in zip(producers, operations, strict=True):
            if operation._owner is not producer:  # noqa: SLF001 - fixed native producer/controller private protocol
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
        _BIND_NATIVE_QUALITY_OPERATIONS(
            BinanceMarketSource,
            cast("_NativeQualityRun", BinanceMarketSource._run_native_quality),
            cast("_NativeQualityValidate", BinanceMarketSource._validate_native_quality_update),
        )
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
            or store._exchange != hub._exchange_now  # noqa: SLF001 - fixed native producer/controller private protocol
            or keeper._exchange != hub._exchange_now  # noqa: SLF001 - fixed native producer/controller private protocol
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
        price = None
        if timeframe is Timeframe.M1:
            price = store.contract_publication(symbol)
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
            None
            if (observed := store.series_observation(symbol, timeframe)) is None
            else observed.monotonic_after_ns,
            price,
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
        row = _CALLSITES.get(invocation.callsite)
        if (
            row is None
            or invocation.family is not row[0]
            or not _scope_valid(row[1], invocation.key)
        ):
            raise ValueError("source callsite does not belong to its actual producer")
        if invocation.family is _SourceFamily.RISK_LISTING:
            slot = self._risk_operations._slots.get((invocation.family, invocation.key))  # noqa: SLF001 - fixed native producer/controller private protocol
            if (
                invocation.operations is not self._risk_operations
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
            return self._controller._close(  # noqa: SLF001 - fixed native capture or detached mathematical scratch
                self,
                invocation.family,
                invocation.key,
                control,
                native_history_block=invocation.callsite
                in {"VerdictPublisher.reset", "VerdictPublisher.forget"},
            )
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
        symbol = invocation.key[0]
        store = self._store()
        snapshot, links = store.snapshot(symbol), store.links(symbol)
        tracked = store.tracked_since_mono_ns(symbol)
        if symbol == "ETHUSDT" and _DIAG_ETH[0] < 40:  # DIAG
            _DIAG_ETH[0] += 1
            print("DIAG-B2 instrument_updates ETHUSDT callsite=", invocation.callsite, "snapshot=", snapshot is not None,
                  "mark=", None if snapshot is None or snapshot.mark is None else (snapshot.mark.source.value, snapshot.mark.event_ms),
                  "links=", links, "tracked=", tracked, "store=", id(store), flush=True)
        if snapshot is None or links is None or tracked is None:
            return ()
        observed = store._source_points.get(symbol, tracked)  # noqa: SLF001 - same original synchronous Store input
        return (
            _prepare_instrument_pass(
                symbol,
                snapshot,
                (links.top, links.mark, links.book),
                (tracked, store.activity_rate(symbol, observed), observed),
            ),
        )

    def _schedule_updates(self, _invocation: _ProducerInvocation) -> tuple[_MarketUpdate, ...]:
        keeper = self._hub_required()._schedule  # noqa: SLF001 - same original synchronous keeper
        schedule, mono = keeper._source_schedule, keeper._source_schedule_mono  # noqa: SLF001
        sessions = () if schedule is None or mono is None else self._sessions()
        return (
            _prepare_schedule_pass(schedule, mono, OriginalTimeBasis.HOST_UTC_UNMAPPED, sessions),
        )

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
        if invocation.callsite == "CandleStore.on_kline.contract_price":
            return _contract_price_update(self, invocation)
        store = self._hub_required()._candle_store  # noqa: SLF001 - fixed native producer/controller private protocol
        terminal = None if store is None else store._source_series_terminal  # noqa: SLF001 - fixed native producer/controller private protocol
        if terminal is None or terminal[0] is not invocation:
            return ()
        rows: list[_MarketUpdate] = []
        symbol = invocation.key[0]
        for frame in terminal[1]:
            # The same synchronous Store reads as _series, in its order, handed over as
            # DATA: the risk terminal's one checked copy detaches them (no producer copy).
            if self._series_source() is not MarketSeriesSource.NATIVE or store is None:
                continue
            segment, coverage = store.venue_of(symbol), store.coverage(symbol, frame)
            facts = store.series_facts(symbol)
            if segment is None or coverage is None or facts is None:
                continue
            fact = next(row for row in facts if row.timeframe is frame)
            price = None
            if frame is Timeframe.M1:
                price = store.contract_publication(symbol)
            rows.append(
                _SeriesPassUpdate(
                    InstrumentKey(segment, symbol),
                    frame,
                    store.closed(symbol, frame),
                    coverage.count,
                    coverage.first_open_ms,
                    coverage.last_open_ms,
                    coverage.gaps,
                    coverage.incomplete,
                    fact,
                    None
                    if (observed := store.series_observation(symbol, frame)) is None
                    else observed.monotonic_after_ns,
                    price,
                )
            )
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
        rows: list[_MarketUpdate] = [_prepare_quality_pass(candidate)]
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
        terminal = self._check_risk_terminal(
            invocation, self._risk_validation_slots.get(invocation)
        )
        value = OwnedRiskListing(
            listing=terminal[1], read_time_basis=OriginalTimeBasis.HOST_UTC_UNMAPPED
        )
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
        if not _CALLSITES[invocation.callsite][2]:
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
        if invocation.callsite == "VerdictPublisher._produce_native_quality":
            return self._complete_native_quality(invocation)
        if invocation.family is _SourceFamily.RISK_LISTING:
            return self._complete_risk_listing(invocation)
        updates = self._updates(invocation)
        if not updates or invocation.operations._stage(invocation, updates) is None:  # noqa: SLF001 - fixed native producer/controller private protocol
            return MarketSourcePublishStatus.STALE
        if invocation.family is _SourceFamily.SERIES and type(invocation.owner) is CandleStore:
            return self._complete_observed_series(invocation)
        return self._consume(invocation.operations, invocation.family, invocation.key)

    def _complete_observed_series(
        self, invocation: _ProducerInvocation
    ) -> MarketSourcePublishStatus:
        """Map the observation of an actually published series to its publication Clock."""
        predecessor = _candle_publication_predecessor(invocation)
        if predecessor is None:
            return MarketSourcePublishStatus.STALE
        expected, snapshot = predecessor
        result = self._consume(invocation.operations, invocation.family, invocation.key)
        if result is MarketSourcePublishStatus.PUBLISHED:
            _map_published_candle_observations(self, invocation, expected, snapshot)
        return result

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

    def produce_native_quality(self) -> NativeQualityPassPublication | None:
        """Produce one historical native pass; session routing remains unadopted."""
        if not self._ready:
            raise NativeQualityUnavailableError("native market source is not bound")
        return self._hub_required()._publisher._produce_native_quality(self)  # noqa: SLF001 - fixed native producer/controller private protocol

    def capture_native_quality(self) -> NativeQualityPassPublication | None:
        """Return a detached historical winner, without clock or source work."""
        root = self._controller._capture()  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        native = None if root.market is None else root.market.native_quality
        if native is None or native.last_winner is None:
            return None
        return copy_native_quality_pass(native.last_winner.publication)

    def _validate_native_quality_update(
        self,
        invocation: _ProducerInvocation,
        update: _NativeQualityUpdate,
    ) -> bool:
        """The staged native update is the publisher's current candidate of this current pass."""
        publisher = self._hub_required()._publisher  # noqa: SLF001 - fixed native producer/controller private protocol
        candidate = publisher._native_quality_candidate  # noqa: SLF001 - fixed native producer/controller private protocol
        return (
            invocation.callsite == "VerdictPublisher._produce_native_quality"
            and invocation.key == ("NATIVE_PASS",)
            and invocation.family is _SourceFamily.QUALITY
            and invocation.owner is publisher
            and invocation.operations is publisher._source_operations  # noqa: SLF001 - fixed native producer/controller private protocol
            and invocation.operations._current(invocation)  # noqa: SLF001 - fixed native producer/controller private protocol
            and candidate is not None
            and candidate[0] is invocation
            and candidate[1] is update
        )

    def _complete_native_quality(
        self, invocation: _ProducerInvocation
    ) -> MarketSourcePublishStatus:
        candidate = self._hub_required()._publisher._native_quality_candidate  # noqa: SLF001 - fixed native producer/controller private protocol
        if candidate is None or not self._validate_native_quality_update(invocation, candidate[1]):
            return MarketSourcePublishStatus.STALE
        operations = invocation.operations
        if operations._stage(invocation, (candidate[1],)) is None:  # noqa: SLF001 - fixed native producer/controller private protocol
            return MarketSourcePublishStatus.STALE
        # No callback occurs between the validated stage and its claim.
        return self._consume(operations, _SourceFamily.QUALITY, ("NATIVE_PASS",))

    def _native_quality_current(
        self, invocation: _ProducerInvocation, continuation: object
    ) -> _Root | None:
        """The current Root when the pass is still the one current invocation and nothing NOW
        forbids its install, else None.

        Content of the current Root, never its identity: a clock sample or a price published
        since the pass began does not refuse it. The native continuation must be the same one
        and the QUALITY wildcard must be open; the install re-judges both under its lock. The
        returned Root is the one whose clock the pass judges its time on.
        """
        if not invocation.operations._current(invocation):  # noqa: SLF001 - fixed native producer/controller private protocol
            return None
        root = self._controller._capture()  # noqa: SLF001 - fixed native producer/controller private protocol
        market = root.market
        if (
            market is None
            or market.native_quality is None
            or market.native_quality.continuation is not continuation
            or _market_blocked(market, _SourceFamily.QUALITY, ("*",))
        ):
            return None
        return root

    def _native_quality_prepared(
        self, invocation: _ProducerInvocation
    ) -> tuple[NativeQualityPassPublication, _NativeQualityUpdate] | None:
        """All captured inputs, copies, math and outward allocation precede the install."""
        from trader.marketdata.publisher import _evaluate_native_quality  # noqa: PLC0415 - cyclic fixed producer seam

        expected = cast("_Root | None", invocation.expected_root)
        if expected is None or expected.market is None:
            raise NativeQualityUnavailableError("native root unavailable")
        if _market_blocked(expected.market, _SourceFamily.QUALITY, ("*",)):
            raise NativeQualityUnavailableError("native quality wildcard is closed")
        native = expected.market.native_quality
        if native is None or native.continuation is None:
            raise NativeQualityUnavailableError("native continuation unavailable")
        raw = self._capture_native_quality_raw()
        history = _copy_native_history(native.continuation)
        if set(history.symbols) - {row.snapshot.record.symbol for row in raw.symbols}:
            raise NativeQualityUnavailableError("native selective control unsupported")
        current = self._native_quality_current(invocation, native.continuation)
        if current is None:
            return None
        clock = self._bundle._clock  # noqa: SLF001 - fixed native producer/controller private protocol
        if type(clock) is not SystemClock:
            raise NativeQualityUnavailableError("native SystemClock is required")
        reading = clock.read_bracket()
        # The clock of the Root captured just before the bracket, not of the Root captured at
        # begin: a clock invalidation published since begin must refuse the pass (it is no
        # longer refused by a pointer check), so the verdict never carries a superseded estimate.
        plan = compile_clock_plan(
            current.clock.snapshot,
            reference=reading,
            dependency=ClockDependency.SELECTED_BRANCH_AND_USABLE_SET,
        )
        matched = check_clock_plan(plan, reading=reading)
        if type(matched) is not tuple:
            raise NativeQualityUnavailableError("native clock unavailable")
        time = NativeQualityTime(plan, *matched[:3])
        publication, after = _evaluate_native_quality(raw, history, time)
        update = _NativeQualityUpdate(publication, after, native.continuation)
        return copy_native_quality_pass(publication), update

    def _run_native_quality(
        self, publisher: VerdictPublisher
    ) -> NativeQualityPassPublication | None:
        """One native pass on the publisher's own operations: begin, prepare, install, end."""
        if publisher is not self._hub_required()._publisher:  # noqa: SLF001 - fixed native producer/controller private protocol
            raise NativeQualityUnavailableError("native publisher differs")
        if type(self._bundle._clock) is not SystemClock:  # noqa: SLF001 - fixed native producer/controller private protocol
            raise NativeQualityUnavailableError("native SystemClock is required")
        operations = publisher._source_operations  # noqa: SLF001 - fixed native producer/controller private protocol
        invocation = operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.QUALITY,
            ("NATIVE_PASS",),
            "VerdictPublisher._produce_native_quality",
            control=MarketControlKind.QUALITY_CLOSED,
        )
        candidate: tuple[_ProducerInvocation, _NativeQualityUpdate] | None = None
        try:
            prepared = self._native_quality_prepared(invocation)
            if prepared is None:
                return None
            outward, update = prepared
            if self._native_quality_current(invocation, update.predecessor_history) is None:
                return None
            candidate = (invocation, update)
            publisher._native_quality_candidate = candidate  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            # The operations close the slot and QUALITY on any refusal, and reopen it on success.
            result = operations._complete(invocation)  # noqa: SLF001 - fixed native producer/controller private protocol
        except BaseException:
            operations._abort(invocation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        else:
            return outward if result is MarketSourcePublishStatus.PUBLISHED else None
        finally:
            if publisher._native_quality_candidate is candidate:  # noqa: SLF001 - fixed native capture or detached mathematical scratch
                publisher._native_quality_candidate = None  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            operations._end(invocation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def _capture_native_quality_raw(self) -> _NativeQualityRaw:
        """The actual store/tracker/sync/reconciler/supervisor/lag state, bounded, before time."""
        hub = self._hub_required()
        store, publisher, tracker = hub._store, hub._publisher, hub._tracker  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        sync, reconciler = hub._sync, hub._reconciler  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        symbols = _nq_symbols(hub)
        links, reconnects = _nq_connections(hub)
        latency = hub._lag._tracker  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        baseline = _nq_int(latency._baseline_ns)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        points = latency._points  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        if points.maxlen != baseline // BASELINE_STEP_NS + 2:
            raise NativeQualityUnavailableError("native baseline bound differs")
        fetched, listings = tracker._fetched_mono, tracker._listings  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        success = reconciler._last_success  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        return _NativeQualityRaw(
            publisher._policy,  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            publisher._book_policy,  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            symbols,
            _nq_watched(tracker),
            links,
            tracker.listing_max_age_ns,
            _nq_window(latency._window),  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            baseline,
            _nq_samples(points, points.maxlen),
            hub._lag._uncertainty_ms,  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            _nq_window(hub._loop_lag._window),  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            _nq_rtts(publisher._rtt),  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            reconnects,
            store._epoch,  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            hub._streaming,  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            tuple((venue, success.get(venue)) for venue in fetched if venue in listings),
            tuple(_nq_book(sync, symbol)[0].state for symbol in sync._targets),  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            tuple(reconciler._asked_at.items()),  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        )

    def close_control(self, kind: MarketControlKind, *, symbols: tuple[str, ...]) -> None:
        if not self._ready:
            return
        for symbol in symbols or ("*",):
            self._controller._close(self, _SourceFamily.INSTRUMENT, (symbol,), kind)  # noqa: SLF001 - fixed native producer/controller private protocol


def build_binance_market_source(
    bundle: BinanceClockBundle | DurableBinanceClockBundle | NativePaperMarketBundle,
) -> BinanceMarketSource:
    """Construct a no-I/O binding for the SAME existing native repository."""
    return BinanceMarketSource(bundle)


# SHIM-UNTIL-S17: sys/service/paper_inputs.py (S13) reads this module attribute and calls it.
_STAGE_A_SERIES_NATIVE = BinanceMarketSource._series  # noqa: SLF001


def _native_graph(source: "BinanceMarketSource") -> tuple["NativeRiskRepository", SystemClock]:
    """The bound world Stage A reads: a ready bundle, a SystemClock, NATIVE series, no open pass."""
    if not source._ready:  # noqa: SLF001
        raise NativeStageAUnavailable("Stage A requires the original bound native market owner")
    bundle = source._bundle  # noqa: SLF001
    if is_native_paper_market_bundle(bundle):
        native_paper_market_bundle_values(bundle)
    elif type(bundle) in (BinanceClockBundle, DurableBinanceClockBundle):
        cast("BinanceClockBundle | DurableBinanceClockBundle", bundle)._require_ready()  # noqa: SLF001
    else:
        raise NativeStageAUnavailable("Stage A actual clock bundle is unavailable")
    clock = bundle._clock  # noqa: SLF001
    if type(clock) is not SystemClock:
        raise NativeStageAUnavailable("Stage A market/repository/clock world differs")
    if (
        any(operation._active for operation in source._operations)  # noqa: SLF001
        or source._series_source() is not MarketSeriesSource.NATIVE  # noqa: SLF001
    ):
        raise NativeStageAUnavailable("Stage A native source is absent or in progress")
    return bundle.repository, clock


def _clock_values(plan: CompiledClockPlan, reading: ClockBracketRead) -> tuple[int, BarClock]:
    values = check_clock_plan(plan, reading=reading)
    if isinstance(values, ClockMismatch) or values[0] < 0:
        raise NativeStageAUnavailable("native Stage A clock component changed")
    return values[0], BarClock(values[3], values[4])


def _live_configuration(
    repository: DurableRiskRepository,
    root: "_Root",
    book: RiskBook,
    live: "NativeConfigurationOwner | None",
) -> tuple[RiskMethod, Settings]:
    from trader.config.native_runtime import NativeConfigurationOwner  # noqa: PLC0415 -- Actual optional LIVE owner, never a virtual registration.

    if type(live) is not NativeConfigurationOwner:
        raise NativeStageAUnavailable("native LIVE configuration is unavailable")
    return live.read_for(repository, root, book)


def _native_paper_configuration(
    repository: NativePaperRiskRepository, root: "_Root", book: RiskBook
) -> tuple[RiskMethod, Settings]:
    configured = repository.paper_configuration(book)
    if type(configured) is not NativePaperConfigurationOwner:
        raise NativeStageAUnavailable("native PAPER configuration is unavailable")
    method, settings = configured.read_configured(root)
    if type(settings) is not Settings:
        raise NativeStageAUnavailable("native PAPER original settings are unavailable")
    return method, settings


def _legacy_configuration(
    repository: "NativeRiskRepository", root: "_Root", book: RiskBook
) -> tuple[RiskMethod, Settings]:
    """The owner must belong to this repository, this book and the root's active registration."""
    virtual = root.books[book].virtual
    if type(virtual) is not _OwnedVirtual or type(virtual.config) is not _ConfigActive:
        raise NativeStageAUnavailable("Stage A requires the actual active book configuration")
    registration = virtual.config.registration
    registry = repository._paper_configurations  # noqa: SLF001 - actual fixed native registry
    owner = registry.get(book)
    if type(owner) is not PaperConfigurationOwner:
        raise NativeStageAUnavailable("Stage A configured owner is unavailable")
    if (
        owner._repository is not repository  # noqa: SLF001 - owner association
        or owner._book is not book  # noqa: SLF001 - owner association
        or owner._load is not registration  # noqa: SLF001 - owner association
    ):
        raise NativeStageAUnavailable("Stage A configuration belongs to another source")
    try:
        selected = owner.risk_selection()
    except PaperConfigurationUnavailable as exc:
        raise NativeStageAUnavailable("Stage A configured risk reader is unavailable") from exc
    if repository._paper_configurations is not registry:  # noqa: SLF001 - actual index
        raise NativeStageAUnavailable("Stage A configuration changed during reading")
    if type(selected) is not PaperRiskSelection or selected.book is not book:
        raise NativeStageAUnavailable("native configured risk source is unavailable")
    # A successful owner read validated this exact registration. The owner already detached
    # its exact validated originals; no loader/validator or RiskMethod factory runs here.
    settings = registration.loader_result
    if type(settings) is not Settings:
        raise NativeStageAUnavailable("native configured values are absent")
    return selected.method, settings


def _configuration(
    repository: "NativeRiskRepository",
    root: "_Root",
    book: RiskBook,
    expected_method: RiskMethod | None,
    live: "NativeConfigurationOwner | None" = None,
) -> tuple[RiskMethod, Settings]:
    """The book's configured method and Settings, through its actual configuration owner.

    LIVE and native PAPER dispatch to their owners. With an expected method (the final read),
    the method must be unchanged in its exact representation.
    """
    if book is RiskBook.LIVE and type(repository) is DurableRiskRepository:
        method, settings = _live_configuration(repository, root, book, live)
    elif book is RiskBook.PAPER and type(repository) is NativePaperRiskRepository:
        method, settings = _native_paper_configuration(repository, root, book)
    else:
        method, settings = _legacy_configuration(repository, root, book)
    if expected_method is not None and not _same_risk_native(method, expected_method):
        raise NativeStageAUnavailable(f"native {book.value} method changed during Stage A")
    return method, settings


def _make_configuration_reader() -> Callable[
    [
        "NativeRiskRepository",
        "_Root",
        RiskBook,
        RiskMethod | None,
        "NativeConfigurationOwner | None",
    ],
    tuple[RiskMethod, Settings],
]:
    """The configuration reader Stage A uses (tests read the same function)."""
    return _configuration


def _required_keys(
    root: "_Root", intent: TradeIntent, repository: "NativeRiskRepository | None" = None
) -> tuple[InstrumentKey, ...]:
    current = root.books[intent.book]
    if intent.book is RiskBook.PAPER and type(repository) is NativePaperRiskRepository:
        configured = repository.paper_configuration(intent.book)
        if type(configured) is not NativePaperConfigurationOwner:
            raise NativeStageAUnavailable("native PAPER account owner is unavailable")
        result = {intent.instrument_key, *_NATIVE_PAPER_ACCOUNT_KEYS(configured, root)}
        result.update(
            item.spec.original.key for item in current.ledger.items if item.retained_units
        )
        if any(key.segment not in BINANCE_SEGMENTS for key in result):
            raise NativeStageAUnavailable("this native source cannot cover another venue")
        return tuple(sorted(result))
    virtual = current.virtual
    if type(virtual) is not _OwnedVirtual:
        raise NativeStageAUnavailable("native account is not initialized")
    account = virtual.receipt.genesis.account
    result = {intent.instrument_key}
    result.update(row.key for row in account.positions)
    result.update(row.key for row in account.working_entries)
    # Retain UNKNOWN/conflicted/filled exposure until the real reconciliation contract
    # releases it. This proves reservation coverage, not a new account-position feed.
    result.update(item.spec.original.key for item in current.ledger.items if item.retained_units)
    if any(key.segment not in BINANCE_SEGMENTS for key in result):
        raise NativeStageAUnavailable("this native source cannot cover another venue")
    return tuple(sorted(result))


def _owned_map(
    root: "_Root", settings: Settings
) -> tuple[CoinMap, dict[InstrumentKey, ContractRecord]]:
    market = root.market
    if market is None or not market.observations.listings:
        raise NativeStageAUnavailable("native listings are missing")
    records: dict[InstrumentKey, ContractRecord] = {}
    times = []
    for segment, owned in market.observations.listings.items():
        if _market_blocked(market, _SourceFamily.LISTING, ("LISTING_READ", segment.value)):
            raise NativeStageAUnavailable("native listing source is closed")
        times.append(owned.listing.fetched_utc_ns // NS_PER_MS)
        for record in owned.listing.records:
            records[InstrumentKey(record.venue, record.symbol)] = record
    policy = CoinMapPolicy(
        max_price_dev=settings.get(keys.MAP_MAX_PRICE_DEV),
        confirm_reads=settings.get(keys.MAP_CONFIRM_READS),
        confirm_gap_s=settings.get(keys.MAP_CONFIRM_GAP_S),
        alias_rho=settings.get(keys.MAP_ALIAS_RHO),
    )
    # Current native adapter is Binance only. Its same-venue fields need no
    # invented cross-venue confirmation reads. Empty reads/alias series mean
    # unavailable where the original mapping kernel actually requires them.
    mapped = build_coin_map(
        tuple(CoinListing.of_record(row, special_treatment=False) for row in records.values()),
        reads=(),
        series=(),
        policy=policy,
        as_of_ms=min(times),  # Original HOST_UTC_UNMAPPED listing time, never now.
    )
    return mapped, records


def _observe_series(root: "_Root", key: InstrumentKey, frame: Timeframe) -> OwnedSeries:
    """The one captured Root's published series row; every series field comes from it."""
    market = root.market
    if (
        market is None
        or _market_blocked(market, _SourceFamily.CANDLE_BINDING, ("SOURCE",))
        or _market_blocked(market, _SourceFamily.CANDLE_BINDING, ("HANDLER",))
        or _market_blocked(market, _SourceFamily.SERIES, (key.symbol, frame.value))
    ):
        raise NativeStageAUnavailable("native candle series is closed")
    retained = market.observations.series.get((key, frame))
    if retained is None:
        raise NativeStageAUnavailable("native series observation is absent")
    return retained


def _require_series_age(
    observations: dict[tuple[InstrumentKey, Timeframe], OwnedSeries],
    bar_clock: BarClock,
    policy: QualityPolicy,
) -> None:
    """Every retained series already holds each bar that is due (MD-13, data.max_age_ms.bar_close).

    A closed bar is due once the exchange time is past its close plus the existing bar-close age.
    A Root series that lacks a due bar is older than that age and is not decision input.
    """
    for (_key, frame), row in observations.items():
        due = last_closed_open_ms(bar_clock.exchange_now_ms, frame, policy.max_age_bar_close_ms)
        if due is not None and (row.last_open_ms is None or row.last_open_ms < due):
            raise NativeStageAUnavailable("native candle series is older than its bar-close age")


def _mapped_keys(
    root: "_Root", settings: Settings, required: tuple[InstrumentKey, ...]
) -> tuple[
    dict[InstrumentKey, str],
    dict[InstrumentKey, InstrumentKey],
    tuple[CoinMappingFacts, ...],
    dict[InstrumentKey, ContractRecord],
]:
    mapped, records = _owned_map(root, settings)
    links: dict[InstrumentKey, InstrumentKey] = {}
    coins: dict[InstrumentKey, str] = {}
    names: dict[str, bool] = {}
    facts: list[CoinMappingFacts] = []
    for key in required:
        entry = mapped.entries.get(key)
        if entry is None or entry.match is not MatchState.MATCHED or entry.coin is None:
            raise NativeStageAUnavailable("required book instrument has no original coin mapping")
        reference = mapped.reference_of(entry.coin, tradfi=entry.tradfi)
        if reference is None:
            raise NativeStageAUnavailable("mapped coin has no original reference instrument")
        if entry.coin in names and names[entry.coin] is not entry.tradfi:
            raise NativeStageAUnavailable("crypto and TradFi coin namespaces collide")
        names[entry.coin] = entry.tradfi
        links[key], coins[reference.key] = reference.key, entry.coin
        facts.append(
            CoinMappingFacts(
                venue=key.segment,
                symbol=key.symbol,
                match=CoinMatch(entry.match.value),
                coin=entry.coin,
                multiplier=entry.multiplier,
                reference_symbol=mapped.reference_symbol(entry.coin, tradfi=entry.tradfi),
                as_of_ms=entry.as_of_ms,
            )
        )
    return coins, links, tuple(facts), records


_CANDLE_PUBLICATION_FIELDS: Final = (
    "key",
    "timeframe",
    "closed",
    "count",
    "first_open_ms",
    "last_open_ms",
    "gaps",
    "incomplete",
    "facts",
    "original_observed_mono_ns",
)


def _same_candle_publication(original: OwnedSeries, current: OwnedSeries | None) -> bool:
    """The same published history: every field but the M1 contract price scalar is shared.

    A contract price tick replaces the M1 row object but reuses its history; the original
    publication mapping still describes that history.
    """
    return current is not None and all(
        getattr(original, name) is getattr(current, name) for name in _CANDLE_PUBLICATION_FIELDS
    )


def _candle_observation_utc(snapshot: object, reading: ClockBracketRead) -> int | None:
    """Pure projection at the actual publication; unusable clocks leave DATA unknown."""
    if type(snapshot) is not ClockOffsetSnapshot:
        return None
    try:
        plan = compile_clock_plan(
            snapshot,
            reference=reading,
            dependency=ClockDependency.SELECTED_BRANCH_AND_USABLE_SET,
        )
    except ValueError:
        return None
    values = check_clock_plan(plan, reading=reading)
    return None if isinstance(values, ClockMismatch) or values[0] < 0 else values[0]


def _candle_publication_predecessor(
    invocation: _ProducerInvocation,
) -> tuple[_Root, ClockOffsetSnapshot] | None:
    """The Root this publication is built from and its clock snapshot (the publication Clock).

    The candle mapping binds rows to this Root's clock snapshot without checking that it is
    still the current Root. That equals the clock of the Root actually installed only while
    the generic OwnedMarketController._publish keeps its pointer CAS on expected_root (an
    installed publication was built on the current Root). If _publish ever rebases onto the
    latest Root (W1-S01 scope), _map_published_candle_observations must take the installed
    Root's clock snapshot instead, and
    test_candle_mapping_uses_the_original_predecessor_after_a_real_later_clock_publication must
    be revisited.
    """
    root = invocation.expected_root
    if type(root) is not _Root:
        return None
    clock = root.clock
    if type(clock) is not _CandleOwnedClock or type(clock.snapshot) is not ClockOffsetSnapshot:
        return None
    return root, clock.snapshot


def _map_published_candle_observations(
    source: "BinanceMarketSource",
    invocation: _ProducerInvocation,
    expected: _Root,
    snapshot: ClockOffsetSnapshot,
) -> None:
    """Bind only a successfully installed row to its publication Clock snapshot."""
    store = source._hub_required()._candle_store  # noqa: SLF001
    if store is None or invocation.owner is not store:
        return
    terminal = store._source_series_terminal  # noqa: SLF001
    if (
        terminal is None
        or terminal[0] is not invocation
        or invocation.expected_root is not expected
    ):
        return
    repository = source._controller._repository  # noqa: SLF001
    with repository._publication:  # noqa: SLF001
        current = repository._root  # noqa: SLF001
    if current.market is None:
        return
    symbol = invocation.key[0]
    for timeframe in terminal[1]:
        reading = store.series_observation(symbol, timeframe)
        if invocation.expected_root is not expected:
            return
        if reading is None or (corrected := _candle_observation_utc(snapshot, reading)) is None:
            continue
        frame = store._symbols[symbol].frames[timeframe]  # noqa: SLF001
        held = frame.observation
        published = (
            current.market.observations.series.get((InstrumentKey(held[0][4], symbol), timeframe))
            if held is not None
            else None
        )
        if (
            held is not None
            and held[1] is reading
            and published is not None
            and published.original_observed_mono_ns == reading.monotonic_after_ns
        ):
            frame.observation = held[0], reading, (snapshot, corrected, published)


def _series_observation_times(
    source: "BinanceMarketSource",
    root: "_Root",
    observations: dict[tuple[InstrumentKey, Timeframe], OwnedSeries],
    first: ClockBracketRead,
) -> dict[tuple[InstrumentKey, Timeframe], int]:
    """Reuse original publication-time mapping even after an unrelated Clock publication."""
    store = source._hub_required()._candle_store  # noqa: SLF001
    if store is None or root.market is None:
        raise NativeStageAUnavailable("native candle observation store is absent")
    times: dict[tuple[InstrumentKey, Timeframe], int] = {}
    for identity, row in observations.items():
        key, frame = identity
        original = store.series_observation_publication(key.symbol, frame)
        if original is None:
            raise NativeStageAUnavailable("native candle publication time is absent")
        reading, snapshot, corrected, published = original
        if (
            not _same_candle_publication(published, root.market.observations.series.get(identity))
            or row.original_observed_mono_ns != reading.monotonic_after_ns
            or not 0
            <= reading.monotonic_before_ns
            <= reading.monotonic_after_ns
            <= first.monotonic_before_ns
            or _candle_observation_utc(snapshot, reading) != corrected
        ):
            raise NativeStageAUnavailable("native candle observation chronology differs")
        times[identity] = corrected
    return times


def _read_series_completeness(
    source: "BinanceMarketSource", key: InstrumentKey, timeframe: Timeframe
) -> SeriesCompleteness | None:
    """Read only the original stored observation; unknown provenance stays unknown."""
    if type(key) is not InstrumentKey or type(timeframe) is not Timeframe or not source._ready:  # noqa: SLF001
        return None
    store = source._hub_required()._candle_store  # noqa: SLF001
    repository = source._controller._repository  # noqa: SLF001
    with repository._publication:  # noqa: SLF001
        root = repository._root  # noqa: SLF001
    if (
        store is None
        or root.market is None
        or _market_blocked(root.market, _SourceFamily.CANDLE_BINDING, ("SOURCE",))
        or _market_blocked(root.market, _SourceFamily.CANDLE_BINDING, ("HANDLER",))
        or _market_blocked(root.market, _SourceFamily.SERIES, (key.symbol, timeframe.value))
    ):
        return None
    row = root.market.observations.series.get((key, timeframe))
    original = None if row is None else store.series_observation_publication(key.symbol, timeframe)
    if original is None or row is None:
        return None
    reading, snapshot, corrected, published = original
    if (
        not _same_candle_publication(published, row)
        or not 0 <= reading.monotonic_before_ns <= reading.monotonic_after_ns
        or row.original_observed_mono_ns != reading.monotonic_after_ns
        or _candle_observation_utc(snapshot, reading) != corrected
    ):
        return None
    return SeriesCompleteness(
        symbol=key.symbol,
        timeframe=timeframe,
        bar_count=row.count,
        first_open_ms=row.first_open_ms,
        last_open_ms=row.last_open_ms,
        gap_count=len(row.gaps),
        incomplete=row.incomplete,
        as_of_utc_ns=corrected,
    )


def _statistics_series(
    observations: dict[tuple[InstrumentKey, Timeframe], OwnedSeries],
    coins: dict[InstrumentKey, str],
    records: dict[InstrumentKey, ContractRecord],
    original_times: dict[tuple[InstrumentKey, Timeframe], int],
) -> tuple[CoinSeries, ...]:
    series: list[CoinSeries] = []
    for key, coin in sorted(coins.items()):
        hourly, daily = observations[key, Timeframe.H1], observations[key, Timeframe.D1]
        coverage = SeriesCompleteness(
            symbol=key.symbol,
            timeframe=Timeframe.H1,
            bar_count=hourly.count,
            first_open_ms=hourly.first_open_ms,
            last_open_ms=hourly.last_open_ms,
            gap_count=len(hourly.gaps),
            incomplete=hourly.incomplete,
            as_of_utc_ns=original_times[key, Timeframe.H1],
        )
        record = records[key]
        series.append(
            CoinSeries(
                coin=coin,
                key=key,
                family=record.family,
                underlying=record.underlying,
                bars_1h=hourly.closed,
                bars_1d=daily.closed,
                completeness_1h=coverage,
            )
        )
    return _series(tuple(series))


def _collect_native_stage_a(source: "BinanceMarketSource", intent: TradeIntent) -> NativeStageA:
    """Read the one captured Root once and calculate outside any lock.

    Collection is not refused because volatile data (a price, a clock sample, a financial FULL)
    moved after the capture: what NOW forbids trading is judged at commit. It refuses a closed
    source, an unusable clock plan, a series older than its bar-close age, a configuration or
    method change between the two reads, a bar closure during the work, and reversed time.
    """
    if type(intent) is not TradeIntent or intent.book not in (RiskBook.PAPER, RiskBook.SIMULATION):
        raise NativeStageAUnavailable("native Stage A currently owns PAPER/SIMULATION books")
    timeframe = parse_timeframe(intent.timeframe)
    if timeframe is None:
        raise NativeStageAUnavailable("Stage A requires the actual intent timeframe")
    repository, clock = _native_graph(source)
    root = repository._capture_root()  # noqa: SLF001
    if intent.book not in root.books:
        raise NativeStageAUnavailable("native book is absent")
    if root.market is None:
        raise NativeStageAUnavailable("native listings are missing")
    first = clock.read_bracket()
    plan = compile_clock_plan(
        root.clock.snapshot,
        reference=first,
        dependency=ClockDependency.SELECTED_BRANCH_AND_USABLE_SET,
    )
    if plan.reference_state not in (ClockOffsetState.OK, ClockOffsetState.DEGRADED):
        raise NativeStageAUnavailable("native clock has no usable corrected time")
    first_ns, initial_clock = _clock_values(plan, first)
    method, settings = _configuration(
        repository, root, intent.book, None, source.configuration_owner
    )
    required = _required_keys(root, intent, repository)
    coins, links, facts, records = _mapped_keys(root, settings, required)
    required_frames = {timeframe, Timeframe.H1, Timeframe.D1}
    observations = {
        (key, frame): _observe_series(root, key, frame)
        for key in sorted(set(required) | set(coins))
        for frame in sorted(required_frames, key=lambda item: item.milliseconds)
        if frame is timeframe or key in coins
    }
    observed_at = clock.read_bracket()
    now, bar_clock = _clock_values(plan, observed_at)
    if observed_at.monotonic_before_ns < first.monotonic_after_ns or now < first_ns:
        raise NativeStageAUnavailable("native observation chronology reversed")
    if any(
        initial_clock.last_closed(frame) != bar_clock.last_closed(frame)
        for frame in required_frames
    ):
        raise NativeStageAUnavailable("bar closure boundary changed during native observation")
    _require_series_age(observations, bar_clock, root.market.observations.quality_policy)
    original_times = _series_observation_times(source, root, observations, first)
    owned_series = _statistics_series(observations, coins, records, original_times)
    bars = _decision_rows(
        {key: row.closed for (key, frame), row in observations.items() if frame is timeframe},
        timeframe,
    )
    derived = derive_inputs(
        owned_series,
        decision_bars={row.key: row.bars for row in bars},
        timeframe=timeframe,
        clock=bar_clock,
        method=method,
        instrument_references=links,
    )
    _configuration(repository, root, intent.book, method, source.configuration_owner)
    final = clock.read_bracket()
    final_ns, final_clock = _clock_values(plan, final)
    if final.monotonic_before_ns < observed_at.monotonic_after_ns or final_ns < now:
        raise NativeStageAUnavailable("native derivation chronology reversed")
    if any(
        final_clock.last_closed(frame) != bar_clock.last_closed(frame) for frame in required_frames
    ):
        raise NativeStageAUnavailable("bar closure boundary changed during derivation")
    _native_graph(source)
    return NativeStageA(
        series=owned_series,
        decision_bars=bars,
        instrument_references=tuple(links.items()),
        mappings=tuple(facts),
        bar_clock=bar_clock,
        timeframe=timeframe,
        method=method,
        derived=derived,
        now_utc_ns=now,
    )


def collect_native_stage_a(source: "BinanceMarketSource", intent: TradeIntent) -> NativeStageA:
    """Normalize unavailable source failures without manufacturing NO_TRADE data."""
    try:
        return _collect_native_stage_a(source, intent)
    except NativeStageAUnavailable:
        raise
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise NativeStageAUnavailable(str(exc)) from exc


# Native quality capture: plain reads of the actual producers, with their window bounds.
# Exact types, finite numbers and non-negative stamps are checked once, by _NativeQualityRaw.


def _nq_int(value: int) -> int:
    if value < 0:
        raise NativeQualityUnavailableError("native timestamp/counter differs")
    return value


def _nq_link(value: str | None, default: str) -> str:
    return default if value is None else value


def _nq_samples(
    value: deque[tuple[int, float]], maximum: int | None
) -> tuple[tuple[int, float], ...]:
    if maximum is None or maximum <= 0 or len(value) > maximum:
        raise NativeQualityUnavailableError("native sample window differs")
    return tuple(value)


def _nq_watched(tracker: UniverseTracker) -> tuple[str, ...]:
    watched = tracker._watched  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    if len(watched) > _nq_int(tracker._max_watched):  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        raise NativeQualityUnavailableError("native watch bound differs")
    return tuple(watched)


def _nq_book(sync: BookSynchroniser, symbol: str) -> tuple[BookFacts, tuple[int, ...]]:
    entry = sync._active_entry(symbol)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    book = None if entry is None else entry.serving
    if book is None and entry is not None and entry.build is not None:
        book = entry.build.book
    check = None if entry is None else entry.topcheck
    facts = BookFacts(
        state=BookState.EMPTY if book is None else book._state,  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        last_verified_mono_ns=None if entry is None else entry.verified_ns,
        top_mismatch_streak=0 if check is None else check._streak,  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        resyncs_in_window=0,
    )
    resync = sync._resync  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    window = resync._windows.get(symbol)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    if window is None:
        return facts, ()
    if len(window) > _nq_int(resync._settings.max_per_hour):  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        raise NativeQualityUnavailableError("native resync bound differs")
    return facts, tuple(window)


def _nq_proofs(hub: MarketHub, symbol: str) -> tuple[RestProof, ...]:
    ledger = hub._reconciler._ledger  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    rows = ledger._rows.get(symbol)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    if rows is None:
        return ()
    maximum = _nq_int(ledger._size)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    if rows.maxlen != maximum or len(rows) > maximum:
        raise NativeQualityUnavailableError("native proof bound differs")
    return hub._reconciler.proofs(symbol)  # noqa: SLF001 - fixed native capture or detached mathematical scratch


def _nq_symbol(
    hub: MarketHub, snapshot: "SymbolSnapshot", watched: tuple[str, ...]
) -> _NativeSymbolRaw:
    symbol = snapshot.record.symbol
    metadata = hub._store._meta[symbol]  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    activity = metadata.activity
    depth = hub._books.links.get(symbol)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    facts, resync = _nq_book(hub._sync, symbol) if symbol in watched else (None, ())  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    return _NativeSymbolRaw(
        snapshot,
        _nq_link(metadata.top_connection, UNIVERSE_TOP_LINK),
        _nq_link(metadata.mark_connection, UNIVERSE_MARK_LINK),
        depth if symbol in watched else None,
        facts,
        resync,
        metadata.tracked_since_ns,
        (activity._tau_ns, activity._weight, activity._last_ns),  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        _nq_proofs(hub, symbol),
        hub._tracker._fetched_mono.get(snapshot.record.venue),  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    )


def _nq_symbols(hub: MarketHub) -> tuple[_NativeSymbolRaw, ...]:
    source, store = hub._candles, hub._candle_store  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    if source is not None and source is not store:
        raise NativeQualityUnavailableError("native candle source differs")
    candles = {} if source is None or store is None else store._symbols  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    watched = _nq_watched(hub._tracker)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    symbols = []
    for symbol, snapshot in hub._store._snapshots.items():  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        if snapshot.session is not None or symbol in candles:
            raise NativeQualityUnavailableError("native UTC-dependent predicate not adopted")
        symbols.append(_nq_symbol(hub, snapshot, watched))
    return tuple(symbols)


def _nq_connections(
    hub: MarketHub,
) -> tuple[tuple[tuple[str, ConnectionFacts], ...], tuple[int, ...]]:
    connections = []
    reconnects: list[int] = []
    for runner in hub._supervisor._runners.values():  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        policy = runner.policy
        watch = policy._active  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        facts = ConnectionFacts(
            phase=policy._idle_phase if watch is None else watch._phase,  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            ever_live=policy._ever_live,  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            last_frame_mono_ns=None if watch is None else watch._last_canary,  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            acked_mono_ns=None if watch is None else watch._acked,  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        )
        connections.append((runner.name, facts))
        times = policy._reconnects  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        if times.maxlen != MAX_RECONNECT_LOG:
            raise NativeQualityUnavailableError("native reconnect bound differs")
        reconnects.extend(times)
    return tuple(connections), tuple(sorted(reconnects))


def _nq_window(value: SampleWindow) -> _NativeWindow:
    maximum = _nq_int(value._max_samples)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    if not 0 < maximum <= MAX_LAG_SAMPLES:
        raise NativeQualityUnavailableError("native window bound differs")
    return _NativeWindow(
        value._window_ns,  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        maximum,
        _nq_samples(value._samples, maximum),  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    )


def _nq_rtts(value: RestRttWindow) -> tuple[tuple[str, tuple[tuple[int, float], ...]], ...]:
    hosts = value._hosts  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    if len(hosts) > MAX_REST_HOSTS:
        raise NativeQualityUnavailableError("native RTT host bound differs")
    result = []
    for host, samples in hosts.items():
        if samples.maxlen != REST_RTT_SAMPLES:
            raise NativeQualityUnavailableError("native RTT window bound differs")
        result.append((host, _nq_samples(samples, REST_RTT_SAMPLES)))
    return tuple(result)


# SHIM-UNTIL-S17: plain names later slices still read from this module.
# sys/service/paper_profiles.py (S13) unpacks (kind, name, function) rows of this table.
_NQ_METHODS = (
    (BinanceMarketSource, "_hub_required", BinanceMarketSource._hub_required),  # noqa: SLF001
    (BinanceMarketSource, "_check_links", BinanceMarketSource._check_links),  # noqa: SLF001
)
# sys/service/paper_profiles.py (S13) calls this unsigned-client and budget check.
_PAPER_PROFILE_CHECK_RISK_CLIENT = BinanceMarketSource._check_risk_client  # noqa: SLF001
# sys/service/paper_service.py (S14) reads the Source's storage through this descriptor.
_NQ_SOURCE_DICT = vars(BinanceMarketSource)["__dict__"]


@dataclass(frozen=True, slots=True)
class _ContractSourceContext:
    """The bound PAPER Source's live candle graph and its CANDLE_BINDING stamp (plain DATA).

    ``source``, ``hub`` and ``repository`` are the live attribute dictionaries of those owners;
    ``binding_stamp`` changes with every SOURCE/HANDLER/* candle-binding fence change.
    """

    source: dict[str, Any]
    hub: dict[str, Any]
    candles: CandleStore
    repository: dict[str, Any]
    repository_owner: object
    binding_stamp: tuple[object, ...]
    # SHIM-UNTIL-S17: sys/service/paper_inputs.py (S13) still calls context.current().
    current: Callable[[], bool]


def _context_current() -> bool:
    """SHIM-UNTIL-S17 for paper_inputs (S13): nothing is re-checked here."""
    return True


def _contract_source_context(source: BinanceMarketSource) -> _ContractSourceContext | None:
    """The bound PAPER Source's candle graph; None for public/durable feeds.

    One clock: the candle store reads the hub's clock. The owned kline handler is installed,
    unless the Root already says DIAGNOSTIC_ONLY after the original HANDLER closure.
    """
    if not source._ready:  # noqa: SLF001
        raise ValueError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
    if not is_native_paper_market_bundle(source._bundle):  # noqa: SLF001
        return None  # Original public/durable feeds retain their original candle path.
    hub = source._hub_required()  # noqa: SLF001
    candles = hub._candle_store  # noqa: SLF001
    if candles is None or hub._candles is not candles or candles._clock is not hub._clock:  # noqa: SLF001
        raise ValueError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
    repository = source._controller._repository  # noqa: SLF001
    market = repository._root.market  # noqa: SLF001
    index = _compact_fences(None if market is None else market.fences)
    installed = hub._store._kline_handler  # noqa: SLF001
    # The original setter first closes HANDLER, then publishes DIAGNOSTIC_ONLY and repairs that
    # boundary; the price scope stays unavailable. A handler change while the Root still says
    # NATIVE refuses.
    if installed is not hub._owned_kline_handler and (  # noqa: SLF001
        installed is not None
        or (_SourceFamily.CANDLE_BINDING, ("HANDLER",)) not in index.states
        or market is None
        or market.observations.series_source is not MarketSeriesSource.DIAGNOSTIC_ONLY
    ):
        raise ValueError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
    stamp = tuple(
        (scope, None if point is None else (point.sequence, point.closed, point.cause))
        for scope in (("SOURCE",), ("HANDLER",), ("*",))
        for point in (index.states.get((_SourceFamily.CANDLE_BINDING, scope)),)
    )
    return _ContractSourceContext(
        vars(source),
        vars(hub),
        candles,
        vars(repository),
        repository,
        stamp,
        _context_current,
    )


_CONTRACT_SOURCE_CONTEXT = _contract_source_context
# SHIM-UNTIL-S17: sys/service/paper_inputs.py (S13) unpacks (function, Code, globals).
_CONTRACT_SOURCE_CONTEXT_ROLE = (
    _CONTRACT_SOURCE_CONTEXT,
    _CONTRACT_SOURCE_CONTEXT.__code__,
    _CONTRACT_SOURCE_CONTEXT.__globals__,
)


_DIAG_ETH = [0]  # DIAG

def _contract_price_update(
    source: BinanceMarketSource, invocation: _ProducerInvocation
) -> tuple[_MarketUpdate, ...]:
    """Publish a raw 1m price only from its current serving connection's own reception.

    The M1 series must already exist (the first history publication owns its creation). The
    kline must be the one in ingest reception, on the symbol's current linked connection of the
    same generation, a desired stream, the connection's last frame and its receipt times.
    """
    context = _contract_source_context(source)
    if context is None:
        return ()
    candles = context.candles
    terminal = candles._source_contract_terminal  # noqa: SLF001
    pending = candles._source_raw_contract  # noqa: SLF001
    root = context.repository["_root"]
    if (
        terminal is None
        or terminal[0] is not invocation
        or pending is None
        or invocation.key != (pending[0].symbol, "CONTRACT_PRICE")
        or invocation.owner is not candles
        or root.market is None
        # The first original history/closed publication still owns series creation.
        or (terminal[1].key, Timeframe.M1) not in root.market.observations.series
    ):
        return ()
    hub = source._hub_required()  # noqa: SLF001
    supervisor = hub._supervisor  # noqa: SLF001
    received = supervisor._shared.ingest._native_contract_reception  # noqa: SLF001
    if received is None or received[0] is not pending[0] or received[1] is not pending[1]:
        return ()
    event, receipt, frame, stream = received
    links = hub._candle_links  # noqa: SLF001
    name = None if links is None else links.links.get(event.symbol)
    runner = next((value for value in supervisor._runners.values() if value.name == name), None)  # noqa: SLF001
    connection = None if name is None or runner is None else runner._current  # noqa: SLF001
    if (
        connection is None
        or stream.name != name
        or connection.source is not stream
        or connection.generation != stream.generation
        or event.stream not in connection.desired
        or frame.sequence != stream.last_sequence
        or frame.received_mono_ns != receipt.mono_ns
        or frame.received_utc_ns != receipt.utc_ns
    ):
        return ()
    actual = candles.contract_publication(event.symbol)
    if actual is not terminal[1]:
        return ()
    value = replace(
        actual, connection=name, generation=stream.generation, frame_sequence=frame.sequence
    )
    return (_SeriesContractPriceUpdate(value.key, value),)
