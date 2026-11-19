"""Native market originals on the existing financial root.

This bridge authenticates its actual in-process producer composition, not exchange
payloads or ENTRY permission. Legacy judgment UTC and REST host times remain
unmapped. No public frame/provider/sequence can be donated for installation.
"""

import sys as _quality_sys
from _thread import LockType
from collections import deque as _nq_deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from math import isfinite as _nq_isfinite
from types import (
    CellType,
    CodeType,
    FunctionType,
    GetSetDescriptorType,
    MappingProxyType,
    MemberDescriptorType,
    MethodType,
    ModuleType,
)
from typing import TYPE_CHECKING, Any, Final, Protocol, cast

from pydantic import BaseModel

import trader_domain as _quality_parent
from trader.adapters.binance import market_client as _quote_statistics_client_module
from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.market_client import BinanceMarketClient
from trader.adapters.binance.parse_market_rest import parse_usdm_quote_statistics_24h
from trader.admin.ctl.clock_service import BinanceClockBundle, DurableBinanceClockBundle
from trader.admin.ctl.paper_clock_binding import (
    _NATIVE_PAPER_MARKET_CLOSED_ROLES as _CONTRACT_CLOCK_ROLES,
)
from trader.admin.ctl.paper_clock_binding import (
    NativePaperMarketBundle,
)
from trader.admin.ctl.paper_clock_binding import (
    _original_is_native_paper_market_bundle as is_native_paper_market_bundle,
)
from trader.admin.ctl.paper_clock_binding import (
    _original_native_paper_market_bundle_values as native_paper_market_bundle_values,
)
from trader.config import keys
from trader.config.settings import Settings
from trader.marketdata import session as _quote_statistics_hub_module
from trader.marketdata.book_sync import BookSynchroniser
from trader.marketdata.book_sync import (
    BookTarget as _NQTarget,
)
from trader.marketdata.book_sync import (
    _Build as _NQBuild,
)
from trader.marketdata.book_sync import (
    _Entry as _NQEntry,
)
from trader.marketdata.book_sync import (
    _Generation as _NQGeneration,
)
from trader.marketdata.candle_keeper import CandleKeeper
from trader.marketdata.candle_store import (
    _CONTRACT_CANDLE_DICT,
    _CONTRACT_CANDLE_READ_ROLE,
    _CONTRACT_CANDLE_ROLES,
    CandleStore,
)
from trader.marketdata.candle_store import (
    _Frame as _ObservedCandleFrame,
)
from trader.marketdata.candle_store import (
    _Sym as _ObservedCandleSymbol,
)
from trader.marketdata.ingest import (
    _NATIVE_CONTRACT_INGEST_DICT,
    _NATIVE_CONTRACT_INGEST_ROLES,
    FrameIngest,
    IngestSource,
)
from trader.marketdata.link import (
    MAX_RECONNECT_LOG,
)
from trader.marketdata.link import (
    ConnectionWatch as _NQWatch,
)
from trader.marketdata.link import (
    LinkPolicy as _NQLinkPolicy,
)
from trader.marketdata.loopmon import LagMonitor as _NQLag
from trader.marketdata.loopmon import LoopLagMonitor as _NQLoop
from trader.marketdata.publisher import UNIVERSE_MARK_LINK, UNIVERSE_TOP_LINK, VerdictPublisher
from trader.marketdata.reconcile import ProofLedger as _NQLedger
from trader.marketdata.reconcile import Reconciler
from trader.marketdata.reconcile import RestRow as _NQRestRow
from trader.marketdata.refresh import SCHEDULE_STREAM, ScheduleKeeper, UniverseRefresher
from trader.marketdata.resync import ResyncPolicy as _NQResync
from trader.marketdata.resync import ResyncSettings as _NQResyncSettings
from trader.marketdata.session import MarketHub, _CandleLinks
from trader.marketdata.session import _Books as _NQBooks
from trader.marketdata.state import MarketStateStore
from trader.marketdata.state import _Meta as _NQMeta
from trader.marketdata.subscriptions import ConnectionKey as _NQKey
from trader.marketdata.supervisor import ConnectionSupervisor, SupervisorParts
from trader.marketdata.supervisor import _Connection as _ContractConnection
from trader.marketdata.supervisor import _LinkRunner as _NQRunner
from trader.marketdata.supervisor import _Shared as _ContractShared
from trader.marketdata.topcheck import TopCrossCheck as _NQTopCheck
from trader.marketdata.universe import UniverseTracker
from trader.risk.durable_repository import DurableRiskRepository
from trader.risk.inputs import NativeStageA, NativeStageAUnavailable
from trader.risk.market_source import (
    _CONTRACT_CONTROLLER_ROLES,
    _CONTRACT_REDUCER_ROLES,
    OwnedMarketController,
    _market_blocked,
)
from trader.risk.memory_store import (
    InvalidCommit as CandleClockRefusal,
)
from trader.risk.memory_store import MemoryRiskRepository, NativeRiskRepository, _Root
from trader.risk.memory_store import OwnedClockController as _CandleClockController
from trader.risk.memory_store import _OwnedClock as _CandleOwnedClock
from trader.risk.memory_store import (
    _require_owned_clock_controller as _candle_clock_controller_original,
)
from trader.risk.native_paper import NativePaperRiskRepository
from trader.risk.paper_config import (
    _NATIVE_PAPER_ACCOUNT_KEYS,
    _NATIVE_PAPER_ACCOUNT_KEYS_DEFINITION,
    NativePaperConfigurationOwner,
    PaperConfigurationOwner,
    PaperConfigurationUnavailable,
    _ConfigActive,
)
from trader.risk.stage_a import _decision_rows, _series
from trader.risk.virtual_account import _OwnedVirtual
from trader_domain.candles import TIMEFRAMES, Timeframe, parse_timeframe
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
from trader_domain.market_models import (
    BookTop,
    DataSource,
    HubQuoteStatistics24hRead,
    SymbolSnapshot,
)
from trader_domain.market_models import StreamHost as _NQHost
from trader_domain.market_quality import (
    BASELINE_STEP_NS,
    MAX_LAG_SAMPLES,
    MAX_REST_HOSTS,
    REST_RTT_SAMPLES,
    BookFacts,
    BookPolicy,
    ConnectionFacts,
    LinkPhase,
    QualityPolicy,
    RestProof,
)
from trader_domain.market_quality import (
    ActivityRate as _NQActivity,
)
from trader_domain.market_quality import (
    LatencyTracker as _NQLatency,
)
from trader_domain.market_quality import (
    RestRttWindow as _NQRtt,
)
from trader_domain.market_quality import (
    SampleWindow as _NQWindow,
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
    _copy_market_value,
    _InstrumentUpdate,
    _InvalidationUpdate,
    _ListingUpdate,
    _MarketDelta,
    _MarketUpdate,
    _NativeOperationLease,
    _NativeQualityLease,
    _NativeQualityRun,
    _NativeQualityUpdate,
    _NativeQualityValidate,
    _ProducerCompletion,
    _ProducerInvocation,
    _ProducerSlot,
    _QualityPassOperations,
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
from trader_domain.order_book import LocalOrderBook as _NQBook
from trader_domain.paper_config import PaperRiskSelection, _same_risk_native
from trader_domain.quality_publication import (
    NativeQualityPassPublication,
    NativeQualityTime,
    NativeQualityUnavailableError,
    _copy_native_history,
    _NativeQualityRaw,
    _NativeSymbolRaw,
    _NativeWindow,
    _snapshot,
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
from trader_domain.stream_seam import StreamRoute as _NQRoute
from trader_domain.venues import BINANCE_SEGMENTS, InstrumentKey, VenueId

if TYPE_CHECKING:
    from trader.config.native_runtime import NativeConfigurationOwner
    from trader.risk.paper_config import _NativePaperConfigLoad


_SERIES_TERMINAL_ARITY: Final = 2
_RISK_TERMINAL_ARITY: Final = 2  # Native terminal: invocation and parsed listing.
_GET_SETTING = Settings.get
_READ_BRACKET = SystemClock.read_bracket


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
        "VerdictPublisher._produce_native_quality": (
            VerdictPublisher,
            _SourceFamily.QUALITY,
            "native_pass",
            True,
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
        "CandleStore.on_kline.contract_price": (
            CandleStore,
            _SourceFamily.SERIES,
            "contract_price",
            True,
        ),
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
        context, code, home = _CONTRACT_SOURCE_CONTEXT_ROLE
        if (
            context is not _CONTRACT_SOURCE_CONTEXT
            or context.__code__ is not code
            or context.__globals__ is not home
        ):
            raise ValueError("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
        context(self)
        require_context = vars(BinanceMarketSource)["_candle_read_context"](self)
        reader = _read_series_completeness
        result = reader(self, key, timeframe, require_context)
        require_context()
        return result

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

    async def quote_statistics_24h_snapshot(self, symbol: str) -> HubQuoteStatistics24hRead:
        """The actual bound Hub measures this optional public read; DATA grants no entry."""
        operation, code, home = _CONTRACT_SOURCE_CONTEXT_ROLE
        if (
            operation is not _CONTRACT_SOURCE_CONTEXT
            or operation.__code__ is not code
            or operation.__globals__ is not home
        ):
            raise ValueError("PAPER_QUOTE_STATISTICS_ORIGINAL_SOURCE_REQUIRED")
        operation(self)
        _repository, hub, _clock, _operations = _native_graph(self)
        _quote_statistics_source_check(self, hub)
        _QUOTE_STATISTICS_RISK_CHECK(self)
        result = await _QUOTE_STATISTICS_HUB_READ(hub, symbol)
        operation(self)
        _native_graph(self)
        _quote_statistics_source_check(self, hub)
        _QUOTE_STATISTICS_RISK_CHECK(self)
        if type(result) is not HubQuoteStatistics24hRead:
            raise ValueError("PAPER_QUOTE_STATISTICS_ORIGINAL_RESULT_REQUIRED")
        return result

    def _validate_quote_statistics_24h_read(self, reading: HubQuoteStatistics24hRead) -> None:
        """Validate original read ownership and DATA only; no ENTRY/READY is issued."""
        operation, code, home = _CONTRACT_SOURCE_CONTEXT_ROLE
        if (
            operation is not _CONTRACT_SOURCE_CONTEXT
            or operation.__code__ is not code
            or operation.__globals__ is not home
        ):
            raise ValueError("PAPER_QUOTE_STATISTICS_ORIGINAL_SOURCE_REQUIRED")
        operation(self)
        _repository, hub, _clock, _operations = _native_graph(self)
        _quote_statistics_source_check(self, hub)
        _QUOTE_STATISTICS_RISK_CHECK(self)
        _QUOTE_STATISTICS_HUB_VALIDATE(hub, reading)

    def _check_links(self, hub: MarketHub) -> None:
        """Validate native collaborator identities, never a copied equality/token."""
        _quote_statistics_source_check(self, hub)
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
        _BIND_NATIVE_QUALITY_OPERATIONS(
            BinanceMarketSource,
            cast("_NativeQualityRun", _NQ_RUN),
            cast("_NativeQualityValidate", _NQ_VALIDATE),
            cast("_NativeQualityLease", _NQ_LEASE),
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
        price = None
        if timeframe is Timeframe.M1:
            read, code, namespace = _CONTRACT_CANDLE_READ_ROLE
            if read.__code__ is not code or read.__globals__ is not namespace:
                raise ValueError("PAPER_CONTRACT_ORIGINAL_CANDLE_REQUIRED")
            price = read(store, symbol)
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
            expected = self._controller._close(  # noqa: SLF001 - fixed native capture or detached mathematical scratch
                self,
                invocation.family,
                invocation.key,
                control,
                native_history_block=invocation.callsite
                in {"VerdictPublisher.reset", "VerdictPublisher.forget"},
            )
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
        function, code, home = _QUALITY_OPERATIONS_ROLE
        if (
            type(function) is not FunctionType
            or function is not _quality_operations
            or function.__code__ is not code
            or function.__globals__ is not home
            or function.__closure__ is not None
            or function.__defaults__ is not None
            or function.__kwdefaults__ is not None
        ):
            raise TypeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
        operations = function()
        symbol = invocation.key[0]
        store = self._store()
        snapshot, links = store.snapshot(symbol), store.links(symbol)
        tracked = store.tracked_since_mono_ns(symbol)
        if snapshot is None or links is None or tracked is None:
            return ()
        observed = store._source_points.get(symbol, tracked)  # noqa: SLF001 - same original synchronous Store input
        return (
            operations.prepare_instrument(
                symbol,
                snapshot,
                (links.top, links.mark, links.book),
                (tracked, store.activity_rate(symbol, observed), observed),
            ),
        )

    def _schedule_updates(self, _invocation: _ProducerInvocation) -> tuple[_MarketUpdate, ...]:
        function, code, home = _QUALITY_OPERATIONS_ROLE
        if (
            type(function) is not FunctionType
            or function is not _quality_operations
            or function.__code__ is not code
            or function.__globals__ is not home
            or function.__closure__ is not None
            or function.__defaults__ is not None
            or function.__kwdefaults__ is not None
        ):
            raise TypeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
        operations = function()
        keeper = self._hub_required()._schedule  # noqa: SLF001 - same original synchronous keeper
        schedule, mono = keeper._source_schedule, keeper._source_schedule_mono  # noqa: SLF001
        if (
            schedule is not None
            and mono is not None
            and OwnedSession is not operations.schedule_session_type()
        ):
            raise TypeError("the original schedule session constructor is required")
        sessions = () if schedule is None or mono is None else self._sessions()
        return (
            operations.prepare_schedule(
                schedule, mono, OriginalTimeBasis.HOST_UTC_UNMAPPED, sessions
            ),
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
            operation, code, namespace = _CONTRACT_PRICE_UPDATE_ROLE
            if (
                operation is not _contract_price_update
                or operation.__code__ is not code
                or operation.__globals__ is not namespace
            ):
                raise ValueError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
            return operation(self, invocation)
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
                read, code, namespace = _CONTRACT_CANDLE_READ_ROLE
                if read.__code__ is not code or read.__globals__ is not namespace:
                    raise ValueError("PAPER_CONTRACT_ORIGINAL_CANDLE_REQUIRED")
                price = read(store, symbol)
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
        function, code, home = _QUALITY_OPERATIONS_ROLE
        if (
            type(function) is not FunctionType
            or function is not _quality_operations
            or function.__code__ is not code
            or function.__globals__ is not home
            or function.__closure__ is not None
            or function.__defaults__ is not None
            or function.__kwdefaults__ is not None
        ):
            raise TypeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
        quality = function()
        rows: list[_MarketUpdate] = [quality.prepare(candidate)]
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

    def _candle_read_context(self) -> Callable[[], None]:
        """Hold the already completed Source originals across actual delegated reads."""
        context, code, home = _CONTRACT_SOURCE_CONTEXT_ROLE
        closure = context.__closure__
        contents = tuple(cell.cell_contents for cell in closure or ())
        defaults, keywords = context.__defaults__, context.__kwdefaults__
        zip_of, error = zip, ValueError

        def require_context() -> None:
            if (
                context.__code__ is not code
                or context.__globals__ is not home
                or context.__closure__ is not closure
                or context.__defaults__ is not defaults
                or context.__kwdefaults__ is not keywords
            ):
                raise error("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
            for cell, original in zip_of(context.__closure__ or (), contents, strict=True):
                if cell.cell_contents is not original:
                    raise error("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
            context(self)

        require_context()
        return require_context

    def _complete_observed_series(
        self, invocation: _ProducerInvocation
    ) -> MarketSourcePublishStatus:
        """Keep authenticated originals across the actual original controller publication."""
        require_context = self._candle_read_context()
        require_context()
        mapper = _map_published_candle_observations
        predecessor = _candle_publication_predecessor(self, invocation)
        if predecessor is None:
            return MarketSourcePublishStatus.STALE
        expected, snapshot = predecessor
        result = self._consume(invocation.operations, invocation.family, invocation.key)
        if result is MarketSourcePublishStatus.PUBLISHED:
            require_context()
            mapper(self, invocation, expected, snapshot, require_context)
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
        if any(vars(kind).get(name) is not method for kind, name, method in _NQ_METHODS):
            raise NativeQualityUnavailableError("native quality original methods changed")
        own = _nq_values(self, BinanceMarketSource)
        if not _nq_controller_original() or any(
            name in own for kind, name, _ in _NQ_METHODS if kind is BinanceMarketSource
        ):
            raise NativeQualityUnavailableError("native bridge dispatch changed")
        _native_bundle_values(own["_bundle"])
        hub = own["_hub"]
        values = _nq_values(hub, MarketHub)
        for field, kind in (
            ("_store", MarketStateStore),
            ("_tracker", UniverseTracker),
            ("_sync", BookSynchroniser),
            ("_reconciler", Reconciler),
            ("_supervisor", ConnectionSupervisor),
            ("_publisher", VerdictPublisher),
        ):
            _nq_values(values[field], kind)
        _NQ_CHECK_LINKS(self, hub)
        return _NQ_ENTRY(values["_publisher"], self)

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
        if type(invocation) is not _ProducerInvocation or type(update) is not _NativeQualityUpdate:
            return False
        lease = _NQ_LEASE(self, invocation)
        if lease is None:
            return False
        hub = _nq_values(self, BinanceMarketSource)["_hub"]
        publisher = _nq_values(hub, MarketHub)["_publisher"]
        own = _nq_values(publisher, VerdictPublisher)
        candidate = own.get("_native_quality_candidate")
        return (
            type(invocation.callsite) is str
            and type(invocation.key) is tuple
            and all(type(part) is str for part in invocation.key)
            and type(invocation.revision) is int
            and invocation.callsite == "VerdictPublisher._produce_native_quality"
            and invocation.key == ("NATIVE_PASS",)
            and invocation.family is _SourceFamily.QUALITY
            and invocation.owner is publisher
            and invocation.operations is own["_source_operations"]
            and type(invocation.operations) is _SourceOperations
            and lease[_NQ_L_CURRENT]()
            and type(candidate) is tuple
            and len(candidate) == _NATIVE_PAIR
            and candidate[0] is invocation
            and candidate[1] is update
        )

    def _complete_native_quality(
        self, invocation: _ProducerInvocation
    ) -> MarketSourcePublishStatus:
        source = _nq_values(self, BinanceMarketSource)
        publisher = _nq_values(source["_hub"], MarketHub)["_publisher"]
        candidate = _nq_values(publisher, VerdictPublisher).get("_native_quality_candidate")
        if type(candidate) is not tuple or len(candidate) != _NATIVE_PAIR:
            return MarketSourcePublishStatus.STALE
        update = candidate[1]
        if type(update) is not _NativeQualityUpdate or not _NQ_VALIDATE(self, invocation, update):
            return MarketSourcePublishStatus.STALE
        operations = _nq_values(invocation, _ProducerInvocation)["operations"]
        if _NQ_STAGE(operations, invocation, (update,)) is None:
            return MarketSourcePublishStatus.STALE
        # No callback occurs between the validated original stage and claim.
        completed = _NQ_CLAIM(operations, _SourceFamily.QUALITY, ("NATIVE_PASS",))
        if completed is None:
            return MarketSourcePublishStatus.STALE
        return cast(
            "MarketSourcePublishStatus",
            _NQ_CONTROLLER_PUBLISH(
                source["_controller"],
                self,
                _nq_values(invocation, _ProducerInvocation)["expected_root"],
                _MarketDelta(completed, _nq_values(completed, _ProducerCompletion)["updates"]),
            ),
        )

    def _native_quality_prepared(
        self,
        invocation: _ProducerInvocation,
        lease: "_NativeOperationLease",
    ) -> tuple[NativeQualityPassPublication, _NativeQualityUpdate] | None:
        """All captured inputs, copies, math and outward allocation precede the CAS."""
        from trader.marketdata.publisher import _evaluate_native_quality  # noqa: PLC0415 - cyclic fixed producer seam

        expected = cast("_Root | None", invocation.expected_root)
        if expected is None or expected.market is None:
            raise NativeQualityUnavailableError("native root unavailable")
        if _market_blocked(expected.market, _SourceFamily.QUALITY, ("*",)):
            raise NativeQualityUnavailableError("native quality wildcard is closed")
        native = expected.market.native_quality
        if native is None or native.continuation is None:
            raise NativeQualityUnavailableError("native continuation unavailable")
        raw = _NQ_CAPTURE(self)
        history = _copy_native_history(native.continuation)
        if set(history.symbols) - {row.snapshot.record.symbol for row in raw.symbols}:
            raise NativeQualityUnavailableError("native selective control unsupported")
        own = _nq_values(self, BinanceMarketSource)
        if not lease[_NQ_L_CURRENT]() or _NQ_CONTROLLER_CAPTURE(own["_controller"]) is not expected:
            return None
        clock = _native_bundle_values(own["_bundle"])["_clock"]
        if type(clock) is not SystemClock:
            raise NativeQualityUnavailableError("native SystemClock is required")
        reading = _READ_BRACKET(clock)
        plan = compile_clock_plan(
            expected.clock.snapshot,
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
        own = _nq_values(self, BinanceMarketSource)
        if (
            type(publisher) is not VerdictPublisher
            or publisher is not _nq_values(own["_hub"], MarketHub)["_publisher"]
        ):
            raise NativeQualityUnavailableError("native publisher differs")
        if type(_native_bundle_values(own["_bundle"])["_clock"]) is not SystemClock:
            raise NativeQualityUnavailableError("native SystemClock is required")
        operations = _nq_values(publisher, VerdictPublisher)["_source_operations"]
        raw_operations = _nq_operation_data(operations)
        if (
            raw_operations is None
            or raw_operations["_owner"] is not publisher
            or raw_operations["_sink"] is not self
            or _nq_root_context(self, operations) is None
        ):
            raise NativeQualityUnavailableError("native operation metadata differs")
        invocation = _NQ_BEGIN(
            operations,
            _SourceFamily.QUALITY,
            ("NATIVE_PASS",),
            "VerdictPublisher._produce_native_quality",
            control=MarketControlKind.QUALITY_CLOSED,
        )
        lease = _NQ_LEASE(self, invocation)
        if lease is None:
            raise NativeQualityUnavailableError("native operation lease unavailable")
        candidate: tuple[_ProducerInvocation, _NativeQualityUpdate] | None = None
        try:
            prepared = _NQ_PREPARED(self, invocation, lease)
            if prepared is None:
                return None
            outward, update = prepared
            if (
                not lease[_NQ_L_CURRENT]()
                or _NQ_CONTROLLER_CAPTURE(own["_controller"])
                is not _nq_values(invocation, _ProducerInvocation)["expected_root"]
            ):
                return None
            candidate = (invocation, update)
            publisher._native_quality_candidate = candidate  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            result = _NQ_COMPLETE(self, invocation)
            if result is MarketSourcePublishStatus.PUBLISHED:
                lease[_NQ_L_SUCCESS]()
            else:
                lease[_NQ_L_ABORT]()
            return outward if result is MarketSourcePublishStatus.PUBLISHED else None  # noqa: TRY300 - producer failure fence
        except BaseException:
            lease[_NQ_L_ABORT]()
            raise
        finally:
            if publisher._native_quality_candidate is candidate:  # noqa: SLF001 - fixed native capture or detached mathematical scratch
                publisher._native_quality_candidate = None  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            _NQ_END(lease)

    def _capture_native_quality_raw(self) -> _NativeQualityRaw:
        hub = _nq_values(self, BinanceMarketSource)["_hub"]
        _NQ_CHECK_LINKS(self, hub)
        store = _nq_values(hub._store, MarketStateStore)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        publisher = _nq_values(hub._publisher, VerdictPublisher)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        tracker = _nq_values(hub._tracker, UniverseTracker)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        sync = _nq_values(hub._sync, BookSynchroniser)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        reconciler = _nq_values(hub._reconciler, Reconciler)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        symbols = _nq_symbols(hub, store, tracker, sync, reconciler)
        links, reconnects = _nq_connections(hub)
        lag = _nq_values(hub._lag, _NQLag)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        latency = _nq_values(lag["_tracker"], _NQLatency)
        loop = _nq_values(hub._loop_lag, _NQLoop)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        baseline = _nq_int(latency["_baseline_ns"])
        points = latency["_points"]
        if type(points) is not _nq_deque or points.maxlen != baseline // BASELINE_STEP_NS + 2:
            raise NativeQualityUnavailableError("native baseline bound differs")
        fetched = _nq_dict(tracker["_fetched_mono"])
        listings = _nq_dict(tracker["_listings"])
        success = _nq_dict(reconciler["_last_success"])
        asked = _nq_dict(reconciler["_asked_at"])
        return _NativeQualityRaw(
            _copy_market_value(publisher["_policy"], QualityPolicy),
            _copy_market_value(publisher["_book_policy"], BookPolicy),
            symbols,
            _nq_watched(tracker),
            links,
            hub._tracker.listing_max_age_ns,  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            _nq_window(latency["_window"]),
            baseline,
            _nq_samples(points, points.maxlen),
            lag["_uncertainty_ms"],
            _nq_window(loop["_window"]),
            _nq_rtts(publisher["_rtt"]),
            reconnects,
            store["_epoch"],
            hub._streaming,  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            tuple((venue, success.get(venue)) for venue in fetched if venue in listings),
            tuple(_nq_book(sync, symbol)[0].state for symbol in _nq_dict(sync["_targets"])),
            tuple(asked.items()),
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


_STAGE_A_SERIES_NATIVE = BinanceMarketSource._series  # noqa: SLF001
_STAGE_A_VENUE_NATIVE = CandleStore.venue_of
_STAGE_A_COVERAGE_NATIVE = CandleStore.coverage
_STAGE_A_FACTS_NATIVE = CandleStore.series_facts
_STAGE_A_CLOSED_NATIVE = CandleStore.closed
_STAGE_A_OBSERVATION_NATIVE = CandleStore.series_observation
_STAGE_A_OBSERVATION_PUBLICATION = CandleStore.series_observation_publication
_STAGE_A_CANDLE_READS = (
    ("venue_of", _STAGE_A_VENUE_NATIVE),
    ("coverage", _STAGE_A_COVERAGE_NATIVE),
    ("series_facts", _STAGE_A_FACTS_NATIVE),
    ("closed", _STAGE_A_CLOSED_NATIVE),
    ("series_observation", _STAGE_A_OBSERVATION_NATIVE),
    ("series_observation_publication", _STAGE_A_OBSERVATION_PUBLICATION),
)


def _native_graph(
    source: "BinanceMarketSource",
) -> tuple["NativeRiskRepository", "MarketHub", SystemClock, tuple["_SourceOperations", ...]]:
    if type(source) is not BinanceMarketSource or not source._ready:  # noqa: SLF001
        raise NativeStageAUnavailable("Stage A requires the original bound native market owner")
    bundle, controller, hub = source._bundle, source._controller, source._hub_required()  # noqa: SLF001
    if is_native_paper_market_bundle(bundle):
        native_paper_market_bundle_values(bundle)
    elif type(bundle) in (BinanceClockBundle, DurableBinanceClockBundle):
        cast("BinanceClockBundle | DurableBinanceClockBundle", bundle)._require_ready()  # noqa: SLF001
    else:
        raise NativeStageAUnavailable("Stage A actual clock bundle is unavailable")
    clock = bundle._clock  # noqa: SLF001
    if (
        type(clock) is not SystemClock
        or hub._clock is not clock  # noqa: SLF001
        or hub._clock_service is not bundle.service  # noqa: SLF001
        or hub._rest is not bundle.metered_rest  # noqa: SLF001
        or controller is not bundle.repository.market_source()
        or controller._owner is not source  # noqa: SLF001
    ):
        raise NativeStageAUnavailable("Stage A market/repository/clock world differs")
    source._check_links(hub)  # noqa: SLF001
    source._check_risk_client()  # noqa: SLF001
    operations = source._operations  # noqa: SLF001
    if (
        not operations
        or frozenset(operations) != controller._operations  # noqa: SLF001
        or any(op._sink is not source or op._active for op in operations)  # noqa: SLF001
        or source._series_source() is not MarketSeriesSource.NATIVE  # noqa: SLF001
    ):
        raise NativeStageAUnavailable("Stage A native source is absent or in progress")
    return bundle.repository, hub, clock, operations


def _clock_values(plan: CompiledClockPlan, reading: ClockBracketRead) -> tuple[int, BarClock]:
    values = check_clock_plan(plan, reading=reading)
    if isinstance(values, ClockMismatch) or values[0] < 0:
        raise NativeStageAUnavailable("native Stage A clock component changed")
    return values[0], BarClock(values[3], values[4])


def _native_dict_descriptor(kind: type[object]) -> GetSetDescriptorType:
    descriptor = vars(kind)["__dict__"]
    if type(descriptor) is not GetSetDescriptorType:
        raise TypeError("native configured risk requires its original dictionary descriptor")
    return descriptor


def _native_member_descriptor(kind: type[object], name: str) -> MemberDescriptorType:
    descriptor = vars(kind)[name]
    if type(descriptor) is not MemberDescriptorType:
        raise TypeError("native configured risk requires its original association slots")
    return descriptor


def _make_configured_owner_reader() -> Callable[
    ["NativeRiskRepository", "_Root", RiskBook, Mapping[RiskBook, PaperConfigurationOwner], object],
    PaperRiskSelection,
]:
    owner_kind, read_selection = PaperConfigurationOwner, PaperConfigurationOwner.risk_selection
    selection_kind = PaperRiskSelection
    owner_storage = _native_dict_descriptor(owner_kind)
    unavailable = PaperConfigurationUnavailable

    def read_owner(
        repository: "NativeRiskRepository",
        root: "_Root",
        book: RiskBook,
        registry: Mapping[RiskBook, PaperConfigurationOwner],
        registration: object,
    ) -> PaperRiskSelection:
        owner = registry.get(book)
        if (
            type(owner) is not owner_kind
            or vars(owner_kind).get("risk_selection") is not read_selection
            or vars(owner_kind)["__dict__"] is not owner_storage
        ):
            raise NativeStageAUnavailable("Stage A original configured risk reader changed")
        raw: object = owner_storage.__get__(owner, owner_kind)
        if type(raw) is not dict or any(type(name) is not str for name in raw):
            raise NativeStageAUnavailable("Stage A configured owner keys changed")
        if (
            raw.get("_repository") is not repository
            or raw.get("_book") is not book
            or raw.get("_load") is not registration
        ):
            raise NativeStageAUnavailable("Stage A configuration belongs to another source")
        try:
            selected = read_selection(owner)
        except unavailable as exc:
            raise NativeStageAUnavailable("Stage A configured risk reader is unavailable") from exc
        if (
            repository._capture_root() is not root  # noqa: SLF001 - getter captures its own root
            or repository._paper_configurations is not registry  # noqa: SLF001 - retain actual index
        ):
            raise NativeStageAUnavailable("Stage A configuration changed during reading")
        if type(selected) is not selection_kind or selected.book is not book:
            raise NativeStageAUnavailable("native configured risk source is unavailable")
        return selected

    return read_owner


def _make_native_method_check() -> Callable[[object], None]:
    model_owner, method_kind = BaseModel, RiskMethod
    model_storage = _native_dict_descriptor(model_owner)

    def require_native_method(value: object) -> None:
        if type(value) is not method_kind or vars(model_owner)["__dict__"] is not model_storage:
            raise NativeStageAUnavailable("native configured method storage changed")
        raw: object = model_storage.__get__(value, method_kind)
        if type(raw) is not dict or any(type(name) is not str for name in raw):
            raise NativeStageAUnavailable("native configured method keys changed")

    return require_native_method


def _make_configuration_reader() -> Callable[  # noqa: C901 -- Preserve original concrete legacy/LIVE checks with the additive native PAPER branch.
    [
        "NativeRiskRepository",
        "_Root",
        RiskBook,
        RiskMethod | None,
        "NativeConfigurationOwner | None",
    ],
    tuple[RiskMethod, Settings],
]:
    """Hold actual class operations/native storage; accept no donated read method."""
    virtual_kind, active_kind, settings_kind = _OwnedVirtual, _ConfigActive, Settings
    virtual_config = _native_member_descriptor(virtual_kind, "config")
    active_registration = _native_member_descriptor(active_kind, "registration")
    book_kind, registry_kind = RiskBook, MappingProxyType
    read_owner = _make_configured_owner_reader()
    require_native_method = _make_native_method_check()
    same_method = _same_risk_native

    def configuration(  # noqa: C901, PLR0912 -- No original model/ownership guards moved or relaxed.
        repository: "NativeRiskRepository",
        root: "_Root",
        book: RiskBook,
        expected_method: RiskMethod | None,
        live: "NativeConfigurationOwner | None" = None,
    ) -> tuple[RiskMethod, Settings]:
        if book is RiskBook.LIVE and type(repository) is DurableRiskRepository:
            from trader.config.native_runtime import NativeConfigurationOwner  # noqa: PLC0415 -- Actual optional LIVE owner, never a virtual registration.

            if type(live) is not NativeConfigurationOwner:
                raise NativeStageAUnavailable("native LIVE configuration is unavailable")
            live_method, live_settings = live.read_for(repository, root, book)
            require_native_method(live_method)
            if expected_method is not None and not same_method(live_method, expected_method):
                raise NativeStageAUnavailable("native LIVE method changed during Stage A")
            return live_method, live_settings
        if book is RiskBook.PAPER and type(repository) is NativePaperRiskRepository:
            configured = repository.paper_configuration(book)
            if type(configured) is not NativePaperConfigurationOwner:
                raise NativeStageAUnavailable("native PAPER configuration is unavailable")
            native_method, native_settings = configured.read_configured(root)
            if type(native_settings) is not Settings:
                raise NativeStageAUnavailable("native PAPER original settings are unavailable")
            require_native_method(native_method)
            if expected_method is not None and not same_method(native_method, expected_method):
                raise NativeStageAUnavailable("native PAPER method changed during Stage A")
            return native_method, native_settings
        if repository._capture_root() is not root:  # noqa: SLF001 - same captured predecessor
            raise NativeStageAUnavailable("Stage A configuration predecessor changed")
        virtual = root.books[book].virtual
        if type(virtual) is not virtual_kind or vars(virtual_kind)["config"] is not virtual_config:
            raise NativeStageAUnavailable("Stage A requires the actual active book configuration")
        active: object = virtual_config.__get__(virtual, virtual_kind)
        if (
            type(active) is not active_kind
            or vars(active_kind)["registration"] is not active_registration
        ):
            raise NativeStageAUnavailable("Stage A active registration changed")
        registration: object = active_registration.__get__(active, active_kind)
        registry = repository._paper_configurations  # noqa: SLF001 - actual fixed native registry
        if type(registry) is not registry_kind or any(
            type(key) is not book_kind for key in registry
        ):
            raise NativeStageAUnavailable("Stage A configured owner registry changed")
        selected = read_owner(repository, root, book, registry, registration)
        # A successful original owner read validated this exact registration.
        settings = cast("_NativePaperConfigLoad", registration).loader_result
        if type(settings) is not settings_kind:
            raise NativeStageAUnavailable("native configured values are absent")
        require_native_method(selected.method)
        if expected_method is not None:
            require_native_method(expected_method)
            if not same_method(selected.method, expected_method):
                raise NativeStageAUnavailable("native configured method changed during Stage A")
        # The owner already detached its exact validated originals. No ended
        # loader/validator or current RiskMethod factory is invoked here.
        return selected.method, settings

    return configuration


_configuration = _make_configuration_reader()


def _required_keys(
    root: "_Root", intent: TradeIntent, repository: "NativeRiskRepository | None" = None
) -> tuple[InstrumentKey, ...]:
    current = root.books[intent.book]
    if intent.book is RiskBook.PAPER and type(repository) is NativePaperRiskRepository:
        configured = repository.paper_configuration(intent.book)
        if type(configured) is not NativePaperConfigurationOwner:
            raise NativeStageAUnavailable("native PAPER account owner is unavailable")
        read, code, globals_ = _NATIVE_PAPER_ACCOUNT_KEYS_DEFINITION
        if (
            _NATIVE_PAPER_ACCOUNT_KEYS is not read
            or read.__code__ is not code
            or read.__globals__ is not globals_
        ):
            raise NativeStageAUnavailable("native PAPER account reader changed")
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
        max_price_dev=_GET_SETTING(settings, keys.MAP_MAX_PRICE_DEV),
        confirm_reads=_GET_SETTING(settings, keys.MAP_CONFIRM_READS),
        confirm_gap_s=_GET_SETTING(settings, keys.MAP_CONFIRM_GAP_S),
        alias_rho=_GET_SETTING(settings, keys.MAP_ALIAS_RHO),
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


def _observe_series(
    source: "BinanceMarketSource", root: "_Root", key: InstrumentKey, frame: Timeframe
) -> "OwnedSeries":
    market = root.market
    if (
        market is None
        or _market_blocked(market, _SourceFamily.CANDLE_BINDING, ("SOURCE",))
        or _market_blocked(market, _SourceFamily.CANDLE_BINDING, ("HANDLER",))
        or _market_blocked(market, _SourceFamily.SERIES, (key.symbol, frame.value))
    ):
        raise NativeStageAUnavailable("native candle series is closed")
    retained = market.observations.series.get((key, frame))
    store = source._hub_required()._candle_store  # noqa: SLF001
    if type(store) is not CandleStore or not _bound(
        source._series,  # noqa: SLF001
        source,
        _STAGE_A_SERIES_NATIVE,
    ):
        raise NativeStageAUnavailable("native series reader changed")
    if any(
        not _bound(getattr(store, name), store, function)
        for name, function in _STAGE_A_CANDLE_READS
    ):
        raise NativeStageAUnavailable("native coverage reader changed")
    # Call held original functions, not replaceable instance dispatch. These are
    # a genuinely new observation of the actual store inside the clock window.
    segment = _STAGE_A_VENUE_NATIVE(store, key.symbol)
    coverage = _STAGE_A_COVERAGE_NATIVE(store, key.symbol, frame)
    series_facts = _STAGE_A_FACTS_NATIVE(store, key.symbol)
    if segment is None or coverage is None or series_facts is None:
        raise NativeStageAUnavailable("native series observation is absent")
    fact = next(row for row in series_facts if row.timeframe is frame)
    original_time = _STAGE_A_OBSERVATION_NATIVE(store, key.symbol, frame)
    observed = OwnedSeries(
        InstrumentKey(segment, key.symbol),
        frame,
        _STAGE_A_CLOSED_NATIVE(store, key.symbol, frame),
        coverage.count,
        coverage.first_open_ms,
        coverage.last_open_ms,
        coverage.gaps,
        coverage.incomplete,
        fact,
        None if original_time is None else original_time.monotonic_after_ns,
        None if retained is None else retained.contract_price,
    )
    if retained is None or observed != retained or observed.key != key:
        raise NativeStageAUnavailable("actual candle observation differs from owned publication")
    return observed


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


def _make_candle_publication_matcher() -> Callable[[OwnedSeries, OwnedSeries | None], bool]:
    kind, kind_of, class_fields = OwnedSeries, type, type.__getattribute__
    names = (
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
    descriptors = tuple((name, vars(kind)[name]) for name in names)

    def same(original: OwnedSeries, current: OwnedSeries | None) -> bool:
        if kind_of(original) is not kind or kind_of(current) is not kind:
            return False
        fields = class_fields(kind, "__dict__")
        for name, descriptor in descriptors:
            if fields.get(name) is not descriptor:
                return False
            if descriptor.__get__(original, kind) is not descriptor.__get__(current, kind):
                return False
        return True

    return same


_same_candle_publication = _make_candle_publication_matcher()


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


def _candle_clock_binding(
    raw: dict[str, Any],
    controller: object,
    fields: Callable[[object, type[object]], dict[str, Any]],
) -> None:
    """Link the Store to the actual already weak-issued configured Clock, never cache DATA."""
    clock = fields(controller, _CandleClockController)["_clock"]
    hub = fields(raw.get("_hub"), MarketHub)
    candles = hub.get("_candle_store")
    if hub.get("_clock") is not clock or (
        candles is not None and fields(candles, CandleStore).get("_clock") is not clock
    ):
        raise ValueError("CANDLE_ORIGINAL_OBSERVATION_CLOCK_REQUIRED")


def _candle_publication_predecessor(
    source: "BinanceMarketSource", invocation: _ProducerInvocation
) -> tuple[_Root, ClockOffsetSnapshot] | None:
    """Borrow the actual current predecessor before any candidate clock-field lookup."""
    context = _nq_root_context(source, invocation.operations)
    if context is None or not context[2]():
        return None
    with context[1]:
        root = context[0]["_root"]
        if invocation.expected_root is not root or type(root) is not _Root:
            return None
        clock = root.clock
        if type(clock) is not _CandleOwnedClock:
            return None
        snapshot = clock.snapshot
        if type(snapshot) is not ClockOffsetSnapshot:
            return None
    return root, snapshot


def _map_published_candle_observations(
    source: "BinanceMarketSource",
    invocation: _ProducerInvocation,
    expected: _Root,
    snapshot: ClockOffsetSnapshot,
    require_context: Callable[[], None],
) -> None:
    """Bind only a successfully installed original row to its publication Clock snapshot."""
    source_values = _nq_values(source, BinanceMarketSource)
    store = _nq_values(source_values["_hub"], MarketHub)["_candle_store"]
    if type(store) is not CandleStore or invocation.owner is not store:
        return
    candle_values = _nq_values(store, CandleStore)
    terminal = candle_values["_source_series_terminal"]
    clock = expected.clock
    if (
        type(terminal) is not tuple
        or len(terminal) != _SERIES_TERMINAL_ARITY
        or terminal[0] is not invocation
        or type(expected) is not _Root
        or invocation.expected_root is not expected
        or type(clock) is not _CandleOwnedClock
        or clock.snapshot is not snapshot
    ):
        return
    context = _nq_root_context(source, invocation.operations)
    if context is None or not context[2]():
        return
    with context[1]:
        current = context[0]["_root"]
        if type(current) is not _Root:
            return
    if current.market is None:
        return
    symbol = invocation.key[0]
    reader, project = _STAGE_A_OBSERVATION_NATIVE, _candle_observation_utc
    for timeframe in terminal[1]:
        reading = reader(store, symbol, timeframe)
        require_context()
        if (
            invocation.expected_root is not expected
            or expected.clock is not clock
            or clock.snapshot is not snapshot
        ):
            return
        if reading is None or (corrected := project(snapshot, reading)) is None:
            continue
        require_context()
        frame = candle_values["_symbols"][symbol].frames[timeframe]
        if type(frame) is not _ObservedCandleFrame:
            continue
        held = frame.observation
        published = (
            current.market.observations.series.get((InstrumentKey(held[0][4], symbol), timeframe))
            if held is not None
            else None
        )
        if (
            invocation.expected_root is expected
            and expected.clock is clock
            and clock.snapshot is snapshot
            and held is not None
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
    source_values = _nq_values(source, BinanceMarketSource)
    store = _nq_values(source_values["_hub"], MarketHub)["_candle_store"]
    if type(store) is not CandleStore or root.market is None:
        raise NativeStageAUnavailable("native candle observation store is absent")
    times: dict[tuple[InstrumentKey, Timeframe], int] = {}
    for identity, row in observations.items():
        key, frame = identity
        original = _STAGE_A_OBSERVATION_PUBLICATION(store, key.symbol, frame)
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
    source: "BinanceMarketSource",
    key: InstrumentKey,
    timeframe: Timeframe,
    require_context: Callable[[], None],
) -> SeriesCompleteness | None:
    """Read only the original stored observation; unknown provenance stays unknown."""
    if (
        type(key) is not InstrumentKey
        or type(timeframe) is not Timeframe
        or type(key.segment) is not ContractVenue
        or type(key.symbol) is not str
    ):
        return None
    fields = _nq_values(source, BinanceMarketSource)
    context = _nq_root_context(source, fields["_risk_operations"])
    if context is None or not context[2]():
        return None
    repository, publication, current = context
    store = _nq_values(fields["_hub"], MarketHub).get("_candle_store")
    with publication:
        root = repository["_root"]
    if (
        type(store) is not CandleStore
        or type(root) is not _Root
        or root.market is None
        or _market_blocked(root.market, _SourceFamily.CANDLE_BINDING, ("SOURCE",))
        or _market_blocked(root.market, _SourceFamily.CANDLE_BINDING, ("HANDLER",))
        or _market_blocked(root.market, _SourceFamily.SERIES, (key.symbol, timeframe.value))
    ):
        return None
    row = root.market.observations.series.get((key, timeframe))
    original = (
        None if row is None else _STAGE_A_OBSERVATION_PUBLICATION(store, key.symbol, timeframe)
    )
    if original is None or row is None:
        return None
    require_context()
    reading, snapshot, corrected, published = original
    if (
        not _same_candle_publication(published, row)
        or not 0 <= reading.monotonic_before_ns <= reading.monotonic_after_ns
        or row.original_observed_mono_ns != reading.monotonic_after_ns
        or _candle_observation_utc(snapshot, reading) != corrected
    ):
        return None
    require_context()
    result = SeriesCompleteness(
        symbol=key.symbol,
        timeframe=timeframe,
        bar_count=row.count,
        first_open_ms=row.first_open_ms,
        last_open_ms=row.last_open_ms,
        gap_count=len(row.gaps),
        incomplete=row.incomplete,
        as_of_utc_ns=corrected,
    )
    with publication:
        return result if repository["_root"] is root and current() else None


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
    """Acquire once, calculate outside the lock, then reject any mixed epoch."""
    if type(intent) is not TradeIntent or intent.book not in (RiskBook.PAPER, RiskBook.SIMULATION):
        raise NativeStageAUnavailable("native Stage A currently owns PAPER/SIMULATION books")
    timeframe = parse_timeframe(intent.timeframe)
    if timeframe is None:
        raise NativeStageAUnavailable("Stage A requires the actual intent timeframe")
    repository, hub, clock, operations = _native_graph(source)
    require_candles = vars(BinanceMarketSource)["_candle_read_context"](source)
    original_times_reader = _series_observation_times
    root = repository._capture_root()  # noqa: SLF001
    if intent.book not in root.books:
        raise NativeStageAUnavailable("native book is absent")
    revisions = tuple(op._revision for op in operations)  # noqa: SLF001
    first = _READ_BRACKET(clock)
    plan = compile_clock_plan(
        root.clock.snapshot,
        reference=first,
        dependency=ClockDependency.SELECTED_BRANCH_AND_USABLE_SET,
    )
    if plan.reference_state not in (ClockOffsetState.OK, ClockOffsetState.DEGRADED):
        raise NativeStageAUnavailable("native clock has no usable corrected time")
    first_ns, initial_clock = _clock_values(plan, first)
    configuration = _configuration
    method, settings = configuration(
        repository, root, intent.book, None, source.configuration_owner
    )
    required = _required_keys(root, intent, repository)
    coins, links, facts, records = _mapped_keys(root, settings, required)
    required_frames = {timeframe, Timeframe.H1, Timeframe.D1}
    observations = {
        (key, frame): _observe_series(source, root, key, frame)
        for key in sorted(set(required) | set(coins))
        for frame in sorted(required_frames, key=lambda item: item.milliseconds)
        if frame is timeframe or key in coins
    }
    observed_at = _READ_BRACKET(clock)
    now, bar_clock = _clock_values(plan, observed_at)
    if observed_at.monotonic_before_ns < first.monotonic_after_ns or now < first_ns:
        raise NativeStageAUnavailable("native observation chronology reversed")
    if any(
        initial_clock.last_closed(frame) != bar_clock.last_closed(frame)
        for frame in required_frames
    ):
        raise NativeStageAUnavailable("bar closure boundary changed during native observation")
    require_candles()
    original_times = original_times_reader(source, root, observations, first)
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
    configuration(repository, root, intent.book, method, source.configuration_owner)
    final = _READ_BRACKET(clock)
    final_ns, final_clock = _clock_values(plan, final)
    if final.monotonic_before_ns < observed_at.monotonic_after_ns or final_ns < now:
        raise NativeStageAUnavailable("native derivation chronology reversed")
    if any(
        final_clock.last_closed(frame) != bar_clock.last_closed(frame) for frame in required_frames
    ):
        raise NativeStageAUnavailable("bar closure boundary changed during derivation")
    final_revisions = tuple(op._revision for op in operations)  # noqa: SLF001
    if (
        _native_graph(source) != (repository, hub, clock, operations)
        or revisions != final_revisions
    ):
        raise NativeStageAUnavailable("native producers changed during Stage A")
    result = NativeStageA(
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
    with repository._publication:  # noqa: SLF001 - only actual identity check under lock
        if repository._root is not root:  # noqa: SLF001
            raise NativeStageAUnavailable(
                "source/config/book/clock publication changed during Stage A"
            )
    return result


def collect_native_stage_a(source: "BinanceMarketSource", intent: TradeIntent) -> NativeStageA:
    """Normalize unavailable source failures without manufacturing NO_TRADE data."""

    def require_source_context() -> None:
        context, code, home = _CONTRACT_SOURCE_CONTEXT_ROLE
        if context.__code__ is not code or context.__globals__ is not home:
            raise NativeStageAUnavailable("native candle Source completion changed")
        context(source)

    try:
        require_source_context()
        return _collect_native_stage_a(source, intent)
    except NativeStageAUnavailable:
        raise
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise NativeStageAUnavailable(str(exc)) from exc


# Closed native field access uses held C descriptors, never a donated __dict__ getter.
_NATIVE_PAIR: Final = 2
_NQ_TYPES = (
    BinanceMarketSource,
    BinanceClockBundle,
    DurableBinanceClockBundle,
    MarketHub,
    VerdictPublisher,
    MarketStateStore,
    UniverseTracker,
    BookSynchroniser,
    Reconciler,
    ConnectionSupervisor,
    CandleStore,
    _NQMeta,
    _NQResync,
    _NQResyncSettings,
    _NQRunner,
    _NQLinkPolicy,
    _NQWatch,
    _NQEntry,
    _NQBuild,
    _NQGeneration,
    _NQTarget,
    _NQBooks,
    _NQTopCheck,
    _NQBook,
    _NQLag,
    _NQLoop,
    _NQWindow,
    _NQActivity,
    _NQRtt,
    _NQLatency,
    _NQKey,
    _NQLedger,
    _NQRestRow,
    _SourceOperations,
    _ProducerInvocation,
    _ProducerSlot,
    _ProducerCompletion,
    _NativeQualityUpdate,
    OwnedMarketController,
)
_NQ_ACCESS = tuple(
    (
        kind,
        tuple(
            (name, value)
            for name, value in vars(kind).items()
            if type(value) in (GetSetDescriptorType, MemberDescriptorType)
        ),
    )
    for kind in _NQ_TYPES
)


def _nq_values(value: object, kind: type[object]) -> dict[str, Any]:
    descriptors = next((rows for owner, rows in _NQ_ACCESS if owner is kind), None)
    if type(value) is not kind or descriptors is None:
        raise NativeQualityUnavailableError("native owner shape differs")
    result: dict[str, Any] = {}
    for name, descriptor in descriptors:
        if vars(kind).get(name) is not descriptor:
            raise NativeQualityUnavailableError("native field descriptor differs")
        if name == "__dict__" and type(descriptor) is GetSetDescriptorType:
            raw = descriptor.__get__(value, kind)
            if type(raw) is not dict or any(type(key) is not str for key in raw):
                raise NativeQualityUnavailableError("native field keys differ")
            result.update(raw)
        elif type(descriptor) is MemberDescriptorType:
            result[name] = descriptor.__get__(value, kind)
    return result


def _native_bundle_values(value: object) -> dict[str, Any]:
    kind = type(value)
    if kind in (BinanceClockBundle, DurableBinanceClockBundle):
        return _nq_values(value, kind)
    if is_native_paper_market_bundle(value):
        try:
            return native_paper_market_bundle_values(value)
        except RuntimeError as exc:
            raise NativeQualityUnavailableError("native PAPER clock owner is unavailable") from exc
    raise NativeQualityUnavailableError("native bundle type differs")


def _nq_dict(value: object) -> dict[Any, Any]:
    if type(value) is not dict:
        raise NativeQualityUnavailableError("native backing dictionary differs")
    for key in value:
        if not any(type(key) is kind for kind in (str, ContractVenue, _NQKey, tuple)):
            raise NativeQualityUnavailableError("native dictionary key differs")
        if type(key) is tuple and any(
            type(item) is not str and type(item) is not int for item in key
        ):
            raise NativeQualityUnavailableError("native tuple key differs")
        if type(key) is _NQKey:
            fields = _nq_values(key, _NQKey)
            if type(fields["host"]) is not _NQHost or type(fields["route"]) is not _NQRoute:
                raise NativeQualityUnavailableError("native connection key differs")
    return value


def _nq_int(value: object) -> int:
    if type(value) is not int or value < 0:
        raise NativeQualityUnavailableError("native timestamp/counter differs")
    return value


def _nq_link(value: object, default: str) -> str:
    if value is None:
        return default
    if type(value) is not str:
        raise NativeQualityUnavailableError("native source link differs")
    return value


def _nq_ints(value: object) -> tuple[int, ...]:
    if type(value) is not _nq_deque:
        raise NativeQualityUnavailableError("native timestamp window differs")
    return tuple(_nq_int(item) for item in value)


def _nq_samples(value: object, maximum: int | None) -> tuple[tuple[int, float], ...]:
    if (
        type(value) is not _nq_deque
        or type(maximum) is not int
        or maximum <= 0
        or len(value) > maximum
    ):
        raise NativeQualityUnavailableError("native sample window differs")
    rows = []
    for pair in value:
        if type(pair) is not tuple or len(pair) != _NATIVE_PAIR:
            raise NativeQualityUnavailableError("native sample pair differs")
        stamp, number = pair
        if type(number) is not float or not _nq_isfinite(number):
            raise NativeQualityUnavailableError("native sample number differs")
        rows.append((_nq_int(stamp), number))
    return tuple(rows)


def _nq_watched(tracker: dict[str, Any]) -> tuple[str, ...]:
    watched = _nq_dict(tracker["_watched"])
    if any(type(symbol) is not str for symbol in watched):
        raise NativeQualityUnavailableError("native watch symbol differs")
    maximum = _nq_int(tracker["_max_watched"])
    if len(watched) > maximum:
        raise NativeQualityUnavailableError("native watch bound differs")
    return tuple(watched)


def _nq_active_entry(sync: dict[str, Any], symbol: str) -> dict[str, Any] | None:
    target = _nq_dict(sync["_targets"]).get(symbol)
    if target is None:
        return None
    link = _nq_values(target, _NQTarget)["link"]
    if type(link) is not str:
        raise NativeQualityUnavailableError("native book link differs")
    number = _nq_dict(sync["_active"]).get(link)
    if number is None:
        return None
    _nq_int(number)
    generation = _nq_dict(sync["_generations"]).get((link, number))
    if generation is None:
        return None
    entries = _nq_dict(_nq_values(generation, _NQGeneration)["entries"])
    entry = entries.get(symbol)
    return None if entry is None else _nq_values(entry, _NQEntry)


def _nq_book(sync: dict[str, Any], symbol: str) -> tuple[BookFacts, tuple[int, ...]]:
    entry = _nq_active_entry(sync, symbol)
    book = None if entry is None else entry["serving"]
    if book is None and entry is not None and entry["build"] is not None:
        book = _nq_values(entry["build"], _NQBuild)["book"]
    check = None if entry is None else entry["topcheck"]
    facts = BookFacts(
        state=BookState.EMPTY if book is None else _nq_values(book, _NQBook)["_state"],
        last_verified_mono_ns=None if entry is None else entry["verified_ns"],
        top_mismatch_streak=0 if check is None else _nq_values(check, _NQTopCheck)["_streak"],
        resyncs_in_window=0,
    )
    resync = _nq_values(sync["_resync"], _NQResync)
    settings = _nq_values(resync["_settings"], _NQResyncSettings)
    window = _nq_dict(resync["_windows"]).get(symbol)
    if window is None:
        return facts, ()
    maximum = _nq_int(settings["max_per_hour"])
    if type(window) is not _nq_deque or len(window) > maximum:
        raise NativeQualityUnavailableError("native resync bound differs")
    return facts, _nq_ints(window)


def _nq_proofs(hub: MarketHub, symbol: str, reconciler: dict[str, Any]) -> tuple[RestProof, ...]:
    ledger = _nq_values(reconciler["_ledger"], _NQLedger)
    rows = _nq_dict(ledger["_rows"]).get(symbol)
    if rows is None:
        return ()
    maximum = _nq_int(ledger["_size"])
    if type(rows) is not _nq_deque or rows.maxlen != maximum or len(rows) > maximum:
        raise NativeQualityUnavailableError("native proof bound differs")
    for row in rows:
        original = _nq_values(row, _NQRestRow)
        _nq_int(original["verified_at_mono_ns"])
        _copy_market_value(original["top"], BookTop)
    meta = _nq_dict(_nq_values(hub._store, MarketStateStore)["_meta"])[symbol]  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    book = _nq_values(meta, _NQMeta)["book"]
    if book is not None:
        _nq_values(book, _NQBook)
    return hub._reconciler.proofs(symbol)  # noqa: SLF001 - fixed native capture or detached mathematical scratch


def _nq_symbol(
    hub: MarketHub,
    symbol: str,
    snapshot: SymbolSnapshot,
    metadata: object,
    tracker: dict[str, Any],
    sync: dict[str, Any],
    reconciler: dict[str, Any],
) -> _NativeSymbolRaw:
    values = _nq_values(metadata, _NQMeta)
    activity = _nq_values(values["activity"], _NQActivity)
    watched = _nq_watched(tracker)
    depth = _nq_dict(_nq_values(hub._books, _NQBooks)["links"]).get(symbol)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    facts, resync = _nq_book(sync, symbol) if symbol in watched else (None, ())
    return _NativeSymbolRaw(
        snapshot,
        _nq_link(values["top_connection"], UNIVERSE_TOP_LINK),
        _nq_link(values["mark_connection"], UNIVERSE_MARK_LINK),
        depth if symbol in watched else None,
        facts,
        resync,
        values["tracked_since_ns"],
        (activity["_tau_ns"], activity["_weight"], activity["_last_ns"]),
        _nq_proofs(hub, symbol, reconciler),
        _nq_dict(tracker["_fetched_mono"]).get(snapshot.record.venue),
    )


def _nq_symbols(
    hub: MarketHub,
    store: dict[str, Any],
    tracker: dict[str, Any],
    sync: dict[str, Any],
    reconciler: dict[str, Any],
) -> tuple[_NativeSymbolRaw, ...]:
    snapshots = _nq_dict(store["_snapshots"])
    metadata = _nq_dict(store["_meta"])
    source = hub._candles  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    if source is not None and (type(source) is not CandleStore or source is not hub._candle_store):  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        raise NativeQualityUnavailableError("native candle source differs")
    candles = {} if source is None else _nq_dict(_nq_values(source, CandleStore)["_symbols"])
    symbols = []
    for symbol, original in snapshots.items():
        snapshot = _snapshot(original)
        if type(symbol) is not str or symbol != snapshot.record.symbol:
            raise NativeQualityUnavailableError("native snapshot symbol differs")
        if snapshot.session is not None or symbol in candles:
            raise NativeQualityUnavailableError("native UTC-dependent predicate not adopted")
        symbols.append(
            _nq_symbol(hub, symbol, snapshot, metadata[symbol], tracker, sync, reconciler)
        )
    return tuple(symbols)


def _nq_connections(
    hub: MarketHub,
) -> tuple[tuple[tuple[str, ConnectionFacts], ...], tuple[int, ...]]:
    runners = _nq_dict(_nq_values(hub._supervisor, ConnectionSupervisor)["_runners"])  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    connections = []
    reconnects: list[int] = []
    for runner in runners.values():
        values = _nq_values(runner, _NQRunner)
        policy = _nq_values(values["policy"], _NQLinkPolicy)
        watch = policy["_active"]
        current = None if watch is None else _nq_values(watch, _NQWatch)
        facts = ConnectionFacts(
            phase=policy["_idle_phase"] if current is None else current["_phase"],
            ever_live=policy["_ever_live"],
            last_frame_mono_ns=None if current is None else current["_last_canary"],
            acked_mono_ns=None if current is None else current["_acked"],
        )
        connections.append((values["name"], facts))
        times = policy["_reconnects"]
        if type(times) is not _nq_deque or times.maxlen != MAX_RECONNECT_LOG:
            raise NativeQualityUnavailableError("native reconnect bound differs")
        reconnects.extend(_nq_ints(times))
    return tuple(connections), tuple(sorted(reconnects))


def _nq_window(value: object) -> _NativeWindow:
    values = _nq_values(value, _NQWindow)
    maximum = _nq_int(values["_max_samples"])
    if not 0 < maximum <= MAX_LAG_SAMPLES:
        raise NativeQualityUnavailableError("native window bound differs")
    return _NativeWindow(values["_window_ns"], maximum, _nq_samples(values["_samples"], maximum))


def _nq_rtts(value: object) -> tuple[tuple[str, tuple[tuple[int, float], ...]], ...]:
    hosts = _nq_dict(_nq_values(value, _NQRtt)["_hosts"])
    if len(hosts) > MAX_REST_HOSTS or any(type(host) is not str for host in hosts):
        raise NativeQualityUnavailableError("native RTT host bound differs")
    result = []
    for host, samples in hosts.items():
        if type(samples) is not _nq_deque or samples.maxlen != REST_RTT_SAMPLES:
            raise NativeQualityUnavailableError("native RTT window bound differs")
        result.append((host, _nq_samples(samples, REST_RTT_SAMPLES)))
    return tuple(result)


_NQ_ENTRY = VerdictPublisher._produce_native_quality  # noqa: SLF001 - fixed native capture or detached mathematical scratch
_NQ_RUN = BinanceMarketSource._run_native_quality  # noqa: SLF001 - fixed native capture or detached mathematical scratch
_NQ_CAPTURE = BinanceMarketSource._capture_native_quality_raw  # noqa: SLF001 - fixed native capture or detached mathematical scratch
_NQ_VALIDATE = BinanceMarketSource._validate_native_quality_update  # noqa: SLF001 - fixed native capture or detached mathematical scratch
_NQ_METHODS = tuple(
    (kind, name, vars(kind)[name])
    for kind, names in (
        (
            BinanceMarketSource,
            (
                "produce_native_quality",
                "_native_quality_prepared",
                "_run_native_quality",
                "_capture_native_quality_raw",
                "_complete_native_quality",
                "_validate_native_quality_update",
                "_check_links",
                "quote_statistics_24h_snapshot",
                "_validate_quote_statistics_24h_read",
                "_hub_required",
                "_registered",
                "_source_begin",
                "_source_abort",
            ),
        ),
        (
            VerdictPublisher,
            (
                "_produce_native_quality",
                "_show",
                "_show_all",
                "_inputs",
                "_top_facts",
                "_work_for",
                "_breadth",
            ),
        ),
        (UniverseTracker, ("listing_max_age_ns",)),
        (MarketStateStore, ("snapshot", "book_view")),
        (Reconciler, ("proofs",)),
        (_NQLedger, ("rows",)),
        (_NQBook, ("view",)),
        (_NQKey, ("__hash__", "__eq__")),
        (_SourceOperations, ("_current", "_begin", "_stage", "_complete", "_abort", "_end")),
        (SystemClock, ("read_bracket",)),
    )
    for name in names
)


_NQ_OPERATION_FIELDS = frozenset({"_owner", "_sink", "_slots", "_revision", "_active"})
_NQ_OPERATION_NAMESPACE = tuple(vars(_SourceOperations).items())
_NQ_OPERATION_CLASS = vars(_SourceOperations)
_NQ_CONTROLLER_CLASS = vars(OwnedMarketController)
_NQ_CONTROLLER_NAMESPACE = tuple(_NQ_CONTROLLER_CLASS.items())
_NQ_CONTROLLER_DICT = vars(OwnedMarketController)["__dict__"]
_NQ_SOURCE_DICT = vars(BinanceMarketSource)["__dict__"]
_NQ_REPOSITORY_CLASS = vars(MemoryRiskRepository)
_NQ_REPOSITORY_NAMESPACE = tuple(_NQ_REPOSITORY_CLASS.items())
_NQ_REPOSITORY_DICT = vars(MemoryRiskRepository)["__dict__"]
_NQ_DURABLE_CLASS = vars(DurableRiskRepository)
_NQ_DURABLE_NAMESPACE = tuple(_NQ_DURABLE_CLASS.items())
_NQ_DURABLE_DICT = vars(DurableRiskRepository)["__dict__"]
_NQ_PAPER_CLASS = vars(NativePaperRiskRepository)
_NQ_PAPER_NAMESPACE = tuple(_NQ_PAPER_CLASS.items())
_NQ_PAPER_DICT = vars(NativePaperRiskRepository)["__dict__"]
_NQ_OPERATION_DICT = vars(_SourceOperations)["__dict__"]
_NQ_BEGIN = vars(_SourceOperations)["_begin"]
_NQ_STAGE = vars(_SourceOperations)["_stage"]
_NQ_CLAIM = vars(_SourceOperations)["_claim"]
_NQ_CONTROLLER_PUBLISH = vars(OwnedMarketController)["_publish"]
_NQ_CONTROLLER_CLOSE = vars(OwnedMarketController)["_close"]
_NQ_CONTROLLER_CAPTURE = vars(OwnedMarketController)["_capture"]
_NQ_CHECK_LINKS = vars(BinanceMarketSource)["_check_links"]


def _nq_operations_original() -> bool:
    return len(_NQ_OPERATION_CLASS) == len(_NQ_OPERATION_NAMESPACE) and all(
        _NQ_OPERATION_CLASS.get(name) is value for name, value in _NQ_OPERATION_NAMESPACE
    )


def _nq_operation_data(operations: object) -> dict[str, Any] | None:
    if type(operations) is not _SourceOperations or not _nq_operations_original():
        return None
    raw = _NQ_OPERATION_DICT.__get__(operations, _SourceOperations)
    if (
        type(raw) is not dict
        or len(raw) != len(_NQ_OPERATION_FIELDS)
        or any(type(key) is not str for key in raw)
        or any(key not in raw for key in _NQ_OPERATION_FIELDS)
    ):
        return None
    if (
        type(raw["_revision"]) is not int
        or raw["_revision"] < 0
        or type(raw["_active"]) is not int
        or raw["_active"] < 0
        or type(raw["_owner"]) is not VerdictPublisher
        or type(raw["_sink"]) is not BinanceMarketSource
        or _nq_scope_slots(raw["_slots"]) is None
    ):
        return None
    return raw


def _nq_root_context(  # noqa: PLR0911 -- Independent exact native-kind/ownership refusals.
    source: "BinanceMarketSource", operations: _SourceOperations
) -> tuple[dict[str, Any], LockType, Callable[[], bool]] | None:
    if not _nq_controller_original() or not _nq_repository_original():
        return None
    source_values = _nq_values(source, BinanceMarketSource)
    source_raw = _NQ_SOURCE_DICT.__get__(source, BinanceMarketSource)
    source_shape = _nq_descriptors(BinanceMarketSource)
    controller = source_values["_controller"]
    anchors = tuple((name, source_values[name]) for name in ("_controller", "_hub", "_bundle"))
    if type(controller) is not OwnedMarketController:
        return None
    raw = _NQ_CONTROLLER_DICT.__get__(controller, OwnedMarketController)
    if (
        type(raw) is not dict
        or len(raw) != _NQ_ROOT_FIELD_COUNT
        or any(type(key) is not str for key in raw)
        or any(key not in raw for key in ("_repository", "_owner", "_operations"))
    ):
        return None
    repository, registry = raw["_repository"], raw["_operations"]
    if (
        raw["_owner"] is not source
        or type(registry) is not frozenset
        or not any(item is operations for item in registry)
        or type(repository)
        not in (MemoryRiskRepository, DurableRiskRepository, NativePaperRiskRepository)
    ):
        return None
    repository_kind = type(repository)
    if repository_kind is DurableRiskRepository:
        if not _nq_durable_repository_original():
            return None
        descriptor = _NQ_DURABLE_DICT
    elif repository_kind is NativePaperRiskRepository:
        if not _nq_paper_repository_original() or not _nq_paper_bundle_current(
            source_values["_bundle"], repository
        ):
            return None
        descriptor = _NQ_PAPER_DICT
    else:
        descriptor = _NQ_REPOSITORY_DICT
    store = descriptor.__get__(repository, repository_kind)
    if (
        type(store) is not dict
        or any(type(key) is not str for key in store)
        or type(store.get("_publication")) is not LockType
        or store.get("_market_controller") is not controller
    ):
        return None
    publication = store["_publication"]
    get_storage, get_repository = _NQ_CONTROLLER_DICT.__get__, descriptor.__get__

    def current() -> bool:
        return bool(
            _nq_controller_original()
            and _nq_repository_original()
            and _nq_descriptors_current(source_shape)
            and _NQ_SOURCE_DICT.__get__(source, BinanceMarketSource) is source_raw
            and all(type(key) is str for key in source_raw)
            and all(source_raw.get(name) is value for name, value in anchors)
            and get_storage(controller, OwnedMarketController) is raw
            and len(raw) == _NQ_ROOT_FIELD_COUNT
            and all(type(key) is str for key in raw)
            and all(key in raw for key in ("_repository", "_owner", "_operations"))
            and raw["_owner"] is source
            and raw["_repository"] is repository
            and raw["_operations"] is registry
            and (
                repository_kind is MemoryRiskRepository
                or (repository_kind is DurableRiskRepository and _nq_durable_repository_original())
                or (
                    repository_kind is NativePaperRiskRepository
                    and _nq_paper_repository_original()
                    and _nq_paper_bundle_current(source_values["_bundle"], repository)
                )
            )
            and get_repository(repository, repository_kind) is store
            and all(type(key) is str for key in store)
            and store.get("_publication") is publication
            and store.get("_market_controller") is controller
        )

    return store, publication, current


def _nq_repository_original() -> bool:
    return len(_NQ_REPOSITORY_CLASS) == len(_NQ_REPOSITORY_NAMESPACE) and all(
        _NQ_REPOSITORY_CLASS.get(name) is value for name, value in _NQ_REPOSITORY_NAMESPACE
    )


def _nq_durable_repository_original() -> bool:
    return len(_NQ_DURABLE_CLASS) == len(_NQ_DURABLE_NAMESPACE) and all(
        _NQ_DURABLE_CLASS.get(name) is value for name, value in _NQ_DURABLE_NAMESPACE
    )


def _nq_paper_repository_original() -> bool:
    return len(_NQ_PAPER_CLASS) == len(_NQ_PAPER_NAMESPACE) and all(
        _NQ_PAPER_CLASS.get(name) is value for name, value in _NQ_PAPER_NAMESPACE
    )


def _nq_paper_bundle_current(bundle: object, repository: NativePaperRiskRepository) -> bool:
    if not is_native_paper_market_bundle(bundle):
        return False
    try:
        values = native_paper_market_bundle_values(bundle)
    except RuntimeError:
        return False
    return values["_repository"] is repository


def _nq_controller_original() -> bool:
    return len(_NQ_CONTROLLER_CLASS) == len(_NQ_CONTROLLER_NAMESPACE) and all(
        _NQ_CONTROLLER_CLASS.get(name) is value for name, value in _NQ_CONTROLLER_NAMESPACE
    )


def _nq_scope_slots(value: object) -> dict[Any, Any] | None:
    # This exact owner is VerdictPublisher: its original registry has only the
    # legacy PASS and native NATIVE_PASS scopes, not an unbounded instrument map.
    if type(value) is not dict or len(value) > _NATIVE_PAIR:
        return None
    for scope in value:
        if (
            type(scope) is not tuple
            or len(scope) != _NATIVE_PAIR
            or scope[0] is not _SourceFamily.QUALITY
            or type(scope[1]) is not tuple
            or len(scope[1]) != 1
            or type(scope[1][0]) is not str
            or scope[1][0] not in ("PASS", "NATIVE_PASS")
        ):
            return None
    return value


def _nq_slot_member(slots: dict[Any, Any], key: tuple[str, ...], slot: _ProducerSlot) -> bool:
    # Scan at most the two closed native string keys; no enum/key hashing at CAS.
    return _nq_scope_slots(slots) is slots and any(
        scope[1][0] == key[0] and value is slot for scope, value in slots.items()
    )


def _nq_descriptors(kind: type[object]) -> tuple[Mapping[str, Any], tuple[tuple[str, Any], ...]]:
    return vars(kind), next(fields for owner, fields in _NQ_ACCESS if owner is kind)


def _nq_descriptors_current(
    snapshot: tuple[Mapping[str, Any], tuple[tuple[str, Any], ...]],
) -> bool:
    namespace, fields = snapshot
    return all(namespace.get(name) is value for name, value in fields)


def _nq_readers(kind: type[object]) -> dict[str, Any]:
    return {
        name: descriptor.__get__
        for owner, fields in _NQ_ACCESS
        if owner is kind
        for name, descriptor in fields
        if type(descriptor) is MemberDescriptorType
    }


def _nq_writers(kind: type[object]) -> dict[str, Any]:
    return {
        name: descriptor.__set__
        for owner, fields in _NQ_ACCESS
        if owner is kind
        for name, descriptor in fields
        if type(descriptor) is MemberDescriptorType
    }


def _nq_current_predicate(
    operations: _SourceOperations,
    raw: dict[str, Any],
    slots: dict[Any, Any],
    invocation: _ProducerInvocation,
    slot: _ProducerSlot,
    revision: int,
    root_current: Callable[[], bool],
) -> Callable[[], bool]:
    """Fixed live header/membership checks; no live method/descriptor dispatch."""
    inv, cell = _nq_readers(_ProducerInvocation), _nq_readers(_ProducerSlot)
    owner, sink = raw["_owner"], raw["_sink"]
    key = inv["key"](invocation, _ProducerInvocation)
    callsite = inv["callsite"](invocation, _ProducerInvocation)
    expected_root = inv["expected_root"](invocation, _ProducerInvocation)
    get_storage = _NQ_OPERATION_DICT.__get__
    inv_shape, slot_shape = _nq_descriptors(_ProducerInvocation), _nq_descriptors(_ProducerSlot)

    def current() -> bool:
        if (
            not root_current()
            or not _nq_operations_original()
            or not _nq_descriptors_current(inv_shape)
            or not _nq_descriptors_current(slot_shape)
            or get_storage(operations, _SourceOperations) is not raw
            or len(raw) != len(_NQ_OPERATION_FIELDS)
            or any(type(name) is not str for name in raw)
            or any(name not in raw for name in _NQ_OPERATION_FIELDS)
        ):
            return False
        active = cell["active"](slot, _ProducerSlot)
        now_revision = cell["revision"](slot, _ProducerSlot)
        inv_revision = inv["revision"](invocation, _ProducerInvocation)
        return bool(
            raw["_owner"] is owner
            and raw["_sink"] is sink
            and raw["_slots"] is slots
            and _nq_slot_member(slots, key, slot)
            and inv["operations"](invocation, _ProducerInvocation) is operations
            and inv["owner"](invocation, _ProducerInvocation) is owner
            and inv["family"](invocation, _ProducerInvocation) is _SourceFamily.QUALITY
            and inv["key"](invocation, _ProducerInvocation) is key
            and inv["callsite"](invocation, _ProducerInvocation) is callsite
            and inv["expected_root"](invocation, _ProducerInvocation) is expected_root
            and inv["ended"](invocation, _ProducerInvocation) is False
            and inv["aborted"](invocation, _ProducerInvocation) is False
            and type(inv_revision) is int
            and inv_revision == revision
            and type(now_revision) is int
            and now_revision == revision
            and type(active) is list
            and len(active) == 1
            and active[0] is invocation
        )

    return current


def _nq_claimed_predicate(
    current: Callable[[], bool],
    invocation: _ProducerInvocation,
    slot: _ProducerSlot,
    completed: _ProducerCompletion | None,
    updates: object,
    root_current: Callable[[], bool],
) -> Callable[[], bool]:
    cell, complete = _nq_readers(_ProducerSlot), _nq_readers(_ProducerCompletion)
    shape = _nq_descriptors(_ProducerCompletion)
    update = updates[0] if type(updates) is tuple and len(updates) == 1 else None
    original = (
        _nq_values(update, _NativeQualityUpdate) if type(update) is _NativeQualityUpdate else None
    )
    update_fields = _nq_readers(_NativeQualityUpdate)
    update_shape = _nq_descriptors(_NativeQualityUpdate)

    def claimed() -> bool:
        return bool(
            completed is not None
            and current()
            and root_current()
            and _nq_descriptors_current(shape)
            and original is not None
            and _nq_descriptors_current(update_shape)
            and all(
                update_fields[name](update, _NativeQualityUpdate) is value
                for name, value in original.items()
            )
            and cell["pending"](slot, _ProducerSlot) is completed
            and complete["invocation"](completed, _ProducerCompletion) is invocation
            and complete["updates"](completed, _ProducerCompletion) is updates
            and complete["claimed"](completed, _ProducerCompletion) is True
        )

    return claimed


def _nq_cleanup_fields(raw: dict[str, Any], slots: dict[Any, Any]) -> bool:
    # Cleanup may ignore donated method values, but never dispatch or retain
    # them as authority. Only the original five data fields are read.
    return bool(
        type(raw) is dict
        and all(type(key) is str for key in raw)
        and all(key in raw for key in _NQ_OPERATION_FIELDS)
        and raw["_slots"] is slots
        and type(raw["_active"]) is int
    )


def _nq_end_action(
    raw: dict[str, Any],
    slots: dict[Any, Any],
    invocation: _ProducerInvocation,
    slot: _ProducerSlot,
) -> Callable[[], None]:
    inv, put_inv = _nq_readers(_ProducerInvocation), _nq_writers(_ProducerInvocation)
    cell, put_cell = _nq_readers(_ProducerSlot), _nq_writers(_ProducerSlot)
    complete = _nq_readers(_ProducerCompletion)

    def end() -> None:
        if inv["ended"](invocation, _ProducerInvocation) is True:
            return
        if _nq_cleanup_fields(raw, slots):
            active = cell["active"](slot, _ProducerSlot)
            if type(active) is list and any(item is invocation for item in active):
                active[:] = [item for item in active if item is not invocation]
                raw["_active"] -= 1
            pending = cell["pending"](slot, _ProducerSlot)
            if (
                type(pending) is _ProducerCompletion
                and complete["invocation"](pending, _ProducerCompletion) is invocation
            ):
                put_cell["pending"](slot, None)
        put_inv["ended"](invocation, True)  # noqa: FBT003 - fixed held C descriptor __set__ signature

    return end


def _nq_abort_action(
    source: "BinanceMarketSource",
    raw: dict[str, Any],
    slots: dict[Any, Any],
    invocation: _ProducerInvocation,
    slot: _ProducerSlot,
) -> Callable[[], None]:
    inv, put_inv = _nq_readers(_ProducerInvocation), _nq_writers(_ProducerInvocation)
    cell, put_cell = _nq_readers(_ProducerSlot), _nq_writers(_ProducerSlot)
    complete = _nq_readers(_ProducerCompletion)
    controller = _nq_values(source, BinanceMarketSource)["_controller"]
    root_context = _nq_root_context(source, inv["operations"](invocation, _ProducerInvocation))

    def abort() -> None:
        if (
            inv["ended"](invocation, _ProducerInvocation) is True
            or inv["aborted"](invocation, _ProducerInvocation) is True
        ):
            return
        put_inv["aborted"](invocation, True)  # noqa: FBT003 - fixed held C descriptor __set__ signature
        if _nq_cleanup_fields(raw, slots):
            put_cell["closed"](slot, True)  # noqa: FBT003 - fixed held C descriptor __set__ signature
            pending = cell["pending"](slot, _ProducerSlot)
            if (
                type(pending) is _ProducerCompletion
                and complete["invocation"](pending, _ProducerCompletion) is invocation
            ):
                put_cell["pending"](slot, None)
        if root_context is None or not root_context[2]():
            return
        _NQ_CONTROLLER_CLOSE(
            controller,
            source,
            _SourceFamily.QUALITY,
            ("NATIVE_PASS",),
            MarketControlKind.QUALITY_CLOSED,
        )

    return abort


def _nq_discard_action(
    slot: _ProducerSlot, completed: _ProducerCompletion | None
) -> Callable[[], None]:
    cell, put = _nq_readers(_ProducerSlot), _nq_writers(_ProducerSlot)

    def discard() -> None:
        if cell["pending"](slot, _ProducerSlot) is completed:
            put["pending"](slot, None)

    return discard


def _nq_success_action(slot: _ProducerSlot) -> Callable[[], None]:
    put = _nq_writers(_ProducerSlot)

    def success() -> None:
        put["closed"](slot, False)  # noqa: FBT003 - fixed held C descriptor __set__ signature

    return success


_NQ_ROOT_FIELD_COUNT: Final = 3
_NQ_L_REPOSITORY: Final = 6
_NQ_L_CURRENT: Final = 0
_NQ_L_CLAIMED: Final = 1
_NQ_L_ABORT: Final = 2
_NQ_L_END: Final = 3
_NQ_L_DISCARD: Final = 4
_NQ_L_SUCCESS: Final = 5


def _nq_lease(
    source: "BinanceMarketSource",
    invocation: _ProducerInvocation,
    completed: _ProducerCompletion | None = None,
    updates: object = None,
) -> _NativeOperationLease | None:
    if type(invocation) is not _ProducerInvocation:
        return None
    fields = _nq_values(invocation, _ProducerInvocation)
    operations = fields["operations"]
    raw = _nq_operation_data(operations)
    if raw is None or raw["_sink"] is not source or fields["owner"] is not raw["_owner"]:
        return None
    key, revision = fields["key"], fields["revision"]
    if (
        fields["family"] is not _SourceFamily.QUALITY
        or type(key) is not tuple
        or any(type(part) is not str for part in key)
        or key != ("NATIVE_PASS",)
        or type(revision) is not int
        or type(fields["callsite"]) is not str
        or fields["callsite"] != "VerdictPublisher._produce_native_quality"
    ):
        return None
    context = _nq_root_context(source, operations)
    slots = _nq_scope_slots(raw["_slots"])
    slot = None if slots is None else slots.get((_SourceFamily.QUALITY, key))
    if context is None or slots is None or type(slot) is not _ProducerSlot:
        return None
    _nq_values(slot, _ProducerSlot)
    if completed is not None:
        header = _nq_values(completed, _ProducerCompletion)
        if header["invocation"] is not invocation or header["updates"] is not updates:
            return None
    current = _nq_current_predicate(operations, raw, slots, invocation, slot, revision, context[2])
    return (
        current,
        _nq_claimed_predicate(current, invocation, slot, completed, updates, context[2]),
        _nq_abort_action(source, raw, slots, invocation, slot),
        _nq_end_action(raw, slots, invocation, slot),
        _nq_discard_action(slot, completed),
        _nq_success_action(slot),
        context[0],
        context[1],
    )


def _nq_current(source: "BinanceMarketSource", invocation: _ProducerInvocation) -> bool:
    lease = _NQ_LEASE(source, invocation)
    return lease is not None and lease[_NQ_L_CURRENT]()


def _nq_native_discard(lease: _NativeOperationLease) -> None:
    """One fixed off-lock cleanup phase; not a callback supplied by a caller."""
    lease[_NQ_L_DISCARD]()


def _nq_native_end(lease: _NativeOperationLease) -> None:
    """The accepted root/history already exists if this cleanup later fails."""
    lease[_NQ_L_END]()


_NQ_PREPARED = vars(BinanceMarketSource)["_native_quality_prepared"]
_NQ_COMPLETE = vars(BinanceMarketSource)["_complete_native_quality"]
_NQ_DISCARD = _nq_native_discard
_NQ_END = _nq_native_end


def _nq_checked_lease(
    source: "BinanceMarketSource",
    invocation: _ProducerInvocation,
    completed: _ProducerCompletion | None = None,
    updates: object = None,
) -> _NativeOperationLease | None:
    try:
        return _nq_lease(source, invocation, completed, updates)
    except NativeQualityUnavailableError:
        return None


_NQ_LEASE = _nq_checked_lease


# Original operations frozen at defining-module completion for native PAPER profile DATA.
# No constructor, read, dispatch or authority is created by these references.
_PAPER_PROFILE_CHECK_RISK_CLIENT = BinanceMarketSource._check_risk_client  # noqa: SLF001 -- Defining-module original.

# Existing native graph witness, never a new market producer family or grant.
_PAPER_FUNDING_ROOT_CONTEXT = _nq_root_context


@dataclass(frozen=True, slots=True)
class _ContractSourceContext:
    source: dict[str, Any]
    hub: dict[str, Any]
    candles: CandleStore
    candle_fields: dict[str, Any]
    repository: dict[str, Any]
    repository_owner: object
    binding_stamp: tuple[object, ...]
    current: Callable[[], bool]
    fields: Callable[[object, type[object]], dict[str, Any]]


_QUOTE_STATISTICS_HUB_READ = vars(MarketHub)["quote_statistics_24h_snapshot"]
_QUOTE_STATISTICS_HUB_METADATA = vars(MarketHub)["_quote_statistics_24h_metadata"]
_QUOTE_STATISTICS_HUB_VALIDATE = vars(MarketHub)["_validate_quote_statistics_24h_read"]
_QUOTE_STATISTICS_RISK_CHECK = vars(BinanceMarketSource)["_check_risk_client"]
_QUOTE_STATISTICS_ROLES = tuple(
    (
        owner,
        name,
        fn,
        fn.__code__,
        fn.__globals__,
        fn.__closure__,
        tuple(cell.cell_contents for cell in fn.__closure__ or ()),
        fn.__defaults__,
        fn.__kwdefaults__,
    )
    for owner, names in (
        (
            vars(MarketHub),
            (
                "quote_statistics_24h_snapshot",
                "_quote_statistics_24h_metadata",
                "_validate_quote_statistics_24h_read",
            ),
        ),
        (
            vars(BinanceMarketClient),
            ("fetch_usdm_quote_statistics_24h_observed", "_get_observed", "_whole"),
        ),
        (vars(BinanceMarketSource), ("_check_risk_client",)),
        (
            vars(_quote_statistics_hub_module),
            (
                "_quote_statistics_object",
                "_quote_statistics_object_current",
                "_quote_statistics_storage",
                "_quote_statistics_links",
                "_quote_statistics_functions",
                "_quote_statistics_function_images",
                "_quote_statistics_operands",
                "_quote_statistics_capture",
                "_quote_statistics_clock",
                "_quote_statistics_function_current",
                "_new_quote_statistics_origin",
                "_require_quote_statistics_origin",
            ),
        ),
        (
            vars(_quote_statistics_client_module),
            (
                "_quote_statistics_callback_functions",
                "_capture_quote_statistics_callbacks",
                "_require_quote_statistics_callbacks",
                "_build_quote_statistics_verify",
                "_quote_statistics_boundary",
            ),
        ),
        (globals(), ("parse_usdm_quote_statistics_24h",)),
    )
    for name in names
    for fn in (cast("FunctionType", owner[name]),)
)


def _build_quote_statistics_source_check() -> FunctionType:
    roles, metadata_reader, client_kind = (
        _QUOTE_STATISTICS_ROLES,
        _QUOTE_STATISTICS_HUB_METADATA,
        BinanceMarketClient,
    )
    raw_type, raw_vars, raw_any, raw_zip, raw_len, raw_get = (
        type,
        vars,
        any,
        zip,
        len,
        object.__getattribute__,
    )
    function_kind, error, width = FunctionType, ValueError, 8

    def _quote_statistics_source_check(source: BinanceMarketSource, hub: MarketHub) -> None:
        for owner, name, fn, code, home, closure, cells, defaults, keywords in roles:
            if (
                raw_type(fn) is not function_kind
                or owner.get(name) is not fn
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not closure
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or raw_any(
                    cell.cell_contents is not value
                    for cell, value in raw_zip(closure or (), cells, strict=True)
                )
            ):
                raise error("PAPER_QUOTE_STATISTICS_ORIGINAL_OPERATION_REQUIRED")
        metadata = metadata_reader(hub)
        if metadata is not None:
            source_fields, hub_fields = raw_get(source, "__dict__"), raw_get(hub, "__dict__")
            operation = raw_vars(client_kind)["fetch_usdm_quote_statistics_24h_observed"]
            if (
                raw_type(metadata) is not tuple
                or raw_len(metadata) != width
                or metadata[1] is not source_fields["_risk_client"]
                or hub_fields["_stats"] is not source_fields["_risk_client"]
                or metadata[2] is not operation
                or metadata[3] is not operation.__code__
                or metadata[4] is not operation.__globals__
                or metadata[5] is not operation.__closure__
                or metadata[6] is not operation.__defaults__
                or metadata[7] is not operation.__kwdefaults__
            ):
                raise error("PAPER_QUOTE_STATISTICS_ORIGINAL_SUPPLIER_REQUIRED")

    return cast("FunctionType", _quote_statistics_source_check)


_quote_statistics_source_check = _build_quote_statistics_source_check()


type _CandleContextRole = tuple[
    FunctionType,
    CodeType,
    dict[str, Any],
    tuple[CellType, ...] | None,
    tuple[object, ...],
    tuple[object, ...] | None,
    dict[str, Any] | None,
    tuple[tuple[str, object], ...],
]


def _original_candle_store_seal() -> _CandleContextRole:
    """Borrow the original fourth completion from the earlier Store definition, not its alias."""
    raw_type: Callable[[object], type[object]] = ().__class__.__class__
    role = _CONTRACT_CANDLE_READ_ROLE
    if type(role) is not tuple or len(role) != len(("fn", "code", "home")):
        raise ValueError("CANDLE_ORIGINAL_STORE_COMPLETION_REQUIRED")
    read, read_code, home = role
    if (
        type(read) is not FunctionType
        or read.__code__ is not read_code
        or read.__globals__ is not home
        or home.get("CandleStore") is not CandleStore
    ):
        raise ValueError("CANDLE_ORIGINAL_STORE_COMPLETION_REQUIRED")
    value: object = read
    for name in ("current", "source_context", "source_keeper"):
        if type(value) is not FunctionType or value.__class__ is not FunctionType:
            raise ValueError("CANDLE_ORIGINAL_STORE_COMPLETION_REQUIRED")
        if any(raw_type(n) is not str for n in value.__code__.co_freevars):
            raise ValueError("CANDLE_ORIGINAL_STORE_COMPLETION_REQUIRED")
        for field, cell in zip(value.__code__.co_freevars, value.__closure__ or (), strict=True):
            if field == name:
                value = cell.cell_contents
                break
        else:
            raise ValueError("CANDLE_ORIGINAL_STORE_COMPLETION_REQUIRED")
    if type(value) is not list or len(value) != 1:
        raise ValueError("CANDLE_ORIGINAL_STORE_COMPLETION_REQUIRED")
    kept = value[0]
    native_tuple_kind: object = ().__class__
    role_kind: type[_CandleContextRole] = tuple
    if (
        role_kind is not native_tuple_kind
        or type(kept) is not tuple
        or len(kept)
        != len(("fn", "code", "home", "closure", "contents", "defaults", "keywords", "items"))
        or kept.__class__ is not role_kind
    ):
        raise ValueError("CANDLE_ORIGINAL_STORE_COMPLETION_REQUIRED")
    operation, code, namespace, cells, contents, defaults, keywords, items = kept
    if (
        raw_type(operation) is not FunctionType
        or operation.__code__ is not code
        or operation.__globals__ is not namespace
        or namespace is not home
        or operation.__closure__ is not cells
        or operation.__defaults__ is not defaults
        or operation.__kwdefaults__ is not keywords
        or type(contents) is not tuple
        or len(operation.__closure__ or ()) != len(contents)
        or any(
            c.cell_contents is not v
            for c, v in zip(operation.__closure__ or (), contents, strict=True)
        )
        or type(items) is not tuple
        or len(keywords or {}) != len(items)
        or any((keywords or {}).get(k) is not v for k, v in items)
    ):
        raise ValueError("CANDLE_ORIGINAL_STORE_COMPLETION_REQUIRED")
    return kept


_CANDLE_STORE_COMPLETION = _original_candle_store_seal()


def _make_candle_original_context(
    store_seal_role: _CandleContextRole = _CANDLE_STORE_COMPLETION,
) -> tuple[Callable[[BinanceMarketSource], None], Callable[[object], None]]:
    """Retain the genuine defining Context once; never enroll a runtime caller."""
    completed: list[_CandleContextRole] = []
    namespace = globals()
    raw_type, tuple_kind, function_kind, size = type, tuple, FunctionType, len
    zip_of, error = zip, ValueError

    def original_context(source: BinanceMarketSource) -> None:
        if raw_type(completed) is not list or size(completed) != 1:
            raise error("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
        role = completed[0]
        if raw_type(role) is not tuple_kind or size(role) != size(
            ("fn", "code", "home", "closure", "contents", "defaults", "kw", "items")
        ):
            raise error("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
        operation, code, home, closure, contents, defaults, keywords, items = role
        if (
            raw_type(operation) is not function_kind
            or operation.__code__ is not code
            or operation.__globals__ is not home
            or operation.__closure__ is not closure
            or operation.__defaults__ is not defaults
            or operation.__kwdefaults__ is not keywords
            or raw_type(contents) is not tuple_kind
            or size(closure or ()) != size(contents)
            or any(
                c.cell_contents is not v for c, v in zip_of(closure or (), contents, strict=True)
            )
            or size(keywords or {}) != size(items)
            or any((keywords or {}).get(k) is not v for k, v in items)
        ):
            raise error("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
        public_role = namespace.get("_CONTRACT_SOURCE_CONTEXT_ROLE")
        if (
            namespace.get("_CONTRACT_SOURCE_CONTEXT") is not operation
            or raw_type(public_role) is not tuple_kind
            or public_role.__class__ is not tuple
            or size(public_role) != size(("fn", "code", "home"))
            or public_role[0] is not operation
            or public_role[1] is not code
            or public_role[2] is not home
        ):
            raise error("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
        operation(source)

    def seal(context: object) -> None:
        if (
            completed
            or raw_type(context) is not function_kind
            or context.__class__ is not FunctionType
        ):
            raise error("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
        (
            complete_store,
            store_code,
            store_home,
            store_cells,
            store_values,
            store_defaults,
            store_keywords,
            store_items,
        ) = store_seal_role
        if (
            complete_store.__code__ is not store_code
            or complete_store.__globals__ is not store_home
            or complete_store.__closure__ is not store_cells
            or complete_store.__defaults__ is not store_defaults
            or complete_store.__kwdefaults__ is not store_keywords
            or any(
                c.cell_contents is not v
                for c, v in zip(store_cells or (), store_values, strict=True)
            )
            or len(store_keywords or {}) != len(store_items)
            or any((store_keywords or {}).get(k) is not v for k, v in store_items)
        ):
            raise error("CANDLE_ORIGINAL_STORE_COMPLETION_REQUIRED")
        completed.append(
            (
                context,
                context.__code__,
                context.__globals__,
                context.__closure__,
                tuple(cell.cell_contents for cell in context.__closure__ or ()),
                context.__defaults__,
                context.__kwdefaults__,
                tuple((context.__kwdefaults__ or {}).items()),
            )
        )
        complete_store(completed[0])
        store_home.pop("_SERIES_OBSERVATION_SEAL", None)

    return original_context, seal


def _complete_candle_data_entries(
    make_context: Callable[
        [], tuple[Callable[[BinanceMarketSource], None], Callable[[object], None]]
    ],
) -> Callable[[object], None]:
    """Install only the new candle DATA entries before the original Source census."""
    original_context, seal = make_context()
    namespace = globals()
    zip_of, error = zip, ValueError
    if type(original_context) is not FunctionType:
        raise error("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
    checker = original_context
    checker_code, checker_home, checker_closure = (
        checker.__code__,
        checker.__globals__,
        checker.__closure__,
    )
    checker_contents = tuple(cell.cell_contents for cell in checker_closure or ())

    def series_completeness(
        self: BinanceMarketSource, key: InstrumentKey, timeframe: Timeframe
    ) -> SeriesCompleteness | None:
        """Read the same published history and its original UTC; never sample or publish."""
        if (
            ().__class__.__class__(checker) is not (lambda: None).__class__
            or ().__class__.__class__(checker_contents) is not ().__class__
            or (
                checker_closure is not None
                and ().__class__.__class__(checker_closure) is not ().__class__
            )
            or checker.__code__ is not checker_code
            or checker.__globals__ is not checker_home
            or checker.__closure__ is not checker_closure
            or checker.__defaults__ is not None
            or checker.__kwdefaults__ is not None
            or any(
                c.cell_contents is not v
                for c, v in zip_of(checker_closure or (), checker_contents, strict=True)
            )
        ):
            raise error("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
        checker(self)
        require_context = vars(BinanceMarketSource)["_candle_read_context"](self)
        reader = _read_series_completeness
        result = reader(self, key, timeframe, require_context)
        require_context()
        return result

    def candle_read_context(self: BinanceMarketSource) -> Callable[[], None]:
        """Hold the original defining Context across each actual delegated read."""
        if (
            ().__class__.__class__(checker) is not (lambda: None).__class__
            or ().__class__.__class__(checker_contents) is not ().__class__
            or (
                checker_closure is not None
                and ().__class__.__class__(checker_closure) is not ().__class__
            )
            or checker.__code__ is not checker_code
            or checker.__globals__ is not checker_home
            or checker.__closure__ is not checker_closure
            or checker.__defaults__ is not None
            or checker.__kwdefaults__ is not None
            or any(
                c.cell_contents is not v
                for c, v in zip_of(checker_closure or (), checker_contents, strict=True)
            )
        ):
            raise error("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
        checker(self)

        def require_context() -> None:
            if (
                ().__class__.__class__(checker) is not (lambda: None).__class__
                or ().__class__.__class__(checker_contents) is not ().__class__
                or (
                    checker_closure is not None
                    and ().__class__.__class__(checker_closure) is not ().__class__
                )
                or checker.__code__ is not checker_code
                or checker.__globals__ is not checker_home
                or checker.__closure__ is not checker_closure
                or checker.__defaults__ is not None
                or checker.__kwdefaults__ is not None
                or any(
                    c.cell_contents is not v
                    for c, v in zip_of(checker_closure or (), checker_contents, strict=True)
                )
            ):
                raise error("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
            checker(self)

        return require_context

    def stage_a(source: BinanceMarketSource, intent: TradeIntent) -> NativeStageA:
        """Normalize the original unavailable errors without manufacturing derived data."""
        if (
            ().__class__.__class__(checker) is not (lambda: None).__class__
            or ().__class__.__class__(checker_contents) is not ().__class__
            or (
                checker_closure is not None
                and ().__class__.__class__(checker_closure) is not ().__class__
            )
            or checker.__code__ is not checker_code
            or checker.__globals__ is not checker_home
            or checker.__closure__ is not checker_closure
            or checker.__defaults__ is not None
            or checker.__kwdefaults__ is not None
            or any(
                c.cell_contents is not v
                for c, v in zip_of(checker_closure or (), checker_contents, strict=True)
            )
        ):
            raise error("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
        try:
            checker(source)
            return _collect_native_stage_a(source, intent)
        except NativeStageAUnavailable:
            raise
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise NativeStageAUnavailable(str(exc)) from exc

    type.__setattr__(BinanceMarketSource, "series_completeness", series_completeness)
    type.__setattr__(BinanceMarketSource, "_candle_read_context", candle_read_context)
    namespace["collect_native_stage_a"] = stage_a

    return seal


_CANDLE_DATA_ENTRIES_SEAL = _complete_candle_data_entries(_make_candle_original_context)


def _make_contract_source_context() -> Callable[  # noqa: C901, PLR0915 -- One finite defining closure validates its fixed graph before binding; original source bodies remain intact.
    [BinanceMarketSource], _ContractSourceContext | None
]:
    """One finite native graph; field fences precede every original lookup."""
    declarations = (
        (
            BinanceMarketSource,
            (
                "_hub",
                "_bundle",
                "_controller",
                "_operations",
                "_risk_operations",
                "_risk_client",
                "_ready",
                "_attempted",
            ),
        ),
        (
            MarketHub,
            (
                "_clock",
                "_clock_service",
                "_store",
                "_candle_store",
                "_candle_keeper",
                "_candles",
                "_owned_kline_handler",
                "_candle_links",
                "_supervisor",
                "_rest",
                "_stats",
                "_statistics_origin",
            ),
        ),
        (
            CandleStore,
            (
                "_clock",
                "_source_operations",
                "_exchange",
                "_symbols",
                "_source_contract_terminal",
                "_source_raw_contract",
                "_observation_clock",
            ),
        ),
        (_CandleClockController, ("_clock",)),
        (_ObservedCandleSymbol, ("frames",)),
        (_ObservedCandleFrame, ("observation",)),
        (CandleKeeper, ("_clock", "_rest", "_store", "_exchange")),
        (MarketStateStore, ("_source_writer", "_kline_handler")),
        (ConnectionSupervisor, ("_clock", "_shared", "_parts", "_runners", "_running")),
        (_NQRunner, ("name", "_s", "_current", "plan")),
        (_ContractConnection, ("source", "generation", "desired", "session", "task")),
        (IngestSource, ("name", "generation", "last_sequence")),
        (FrameIngest, ("_decoder", "_store", "_native_contract_reception", "handle")),
        (_CandleLinks, ("_store", "links")),
        (_ContractShared, ("ingest", "parts", "supervisor")),
        (SupervisorParts, ("store", "clock", "decoder")),
    )
    layouts = tuple(
        (
            kind,
            kind.__mro__,
            tuple(
                (base, name, vars(base).get(name))
                for base in kind.__mro__
                for name in (
                    "__dict__",
                    "__getattribute__",
                    "__getattr__",
                    *(
                        ("__setattr__",)
                        if kind is _ObservedCandleSymbol or kind is _ObservedCandleFrame
                        else ()
                    ),
                    *names,
                )
            ),
        )
        for kind, names in declarations
    )
    storage = {kind: vars(kind).get("__dict__") for kind, _names in declarations}
    storage[CandleStore] = _CONTRACT_CANDLE_DICT
    storage[FrameIngest] = _NATIVE_CONTRACT_INGEST_DICT
    slots = {
        kind: tuple((name, vars(kind)[name]) for name in names)
        for kind, names in declarations
        if storage[kind] is None
    }
    source_names = (
        "__init__",
        "bind",
        "_store",
        "_series",
        "_hub_required",
        "_series_source",
        "_registered",
        "_source_begin",
        "_source_abort",
        "_source_complete",
        "_complete_observed_series",
        "_candle_read_context",
        "collect_stage_a",
        "series_completeness",
        "_updates",
        "_series_updates",
        "_consume",
        "_check_links",
        "quote_statistics_24h_snapshot",
        "_validate_quote_statistics_24h_read",
        "_check_risk_client",
    )
    methods = tuple(
        (name, cast("FunctionType", vars(BinanceMarketSource)[name])) for name in source_names
    )
    definitions = tuple(
        (operation, operation.__code__, operation.__globals__) for _name, operation in methods
    )
    candle_observation_helpers = tuple(
        (
            name,
            function,
            function.__code__,
            function.__globals__,
            function.__closure__,
            tuple(cell.cell_contents for cell in function.__closure__ or ()),
            function.__defaults__,
            function.__kwdefaults__,
            tuple((function.__kwdefaults__ or {}).items()),
        )
        for name in (
            "_candle_observation_utc",
            "_map_published_candle_observations",
            "_candle_publication_predecessor",
            "_candle_clock_binding",
            "_series_observation_times",
            "_read_series_completeness",
            "_market_blocked",
            "compile_clock_plan",
            "check_clock_plan",
            "_STAGE_A_OBSERVATION_NATIVE",
            "_STAGE_A_OBSERVATION_PUBLICATION",
            "_same_candle_publication",
            "collect_native_stage_a",
            "_collect_native_stage_a",
            "_candle_clock_controller_original",
        )
        if type(function := globals()[name]) is FunctionType
    )
    completeness_bindings = (
        ("SeriesCompleteness", SeriesCompleteness),
        ("InstrumentKey", InstrumentKey),
        ("Timeframe", Timeframe),
        ("ContractVenue", ContractVenue),
    )
    completeness_layouts = tuple(
        (
            kind,
            kind.__mro__,
            tuple((base, name, vars(base).get(name)) for base in kind.__mro__ for name in names),
        )
        for kind, names in (
            (
                SeriesCompleteness,
                (
                    "__init__",
                    "__new__",
                    "__getattribute__",
                    "__getattr__",
                    "__pydantic_validator__",
                    "_consistent",
                ),
            ),
            (InstrumentKey, ("__getattribute__", "segment", "symbol", "__hash__", "__eq__")),
            (Timeframe, ("__getattribute__", "value", "milliseconds", "__hash__", "__eq__")),
            (ContractVenue, ("__getattribute__", "value", "__hash__", "__eq__")),
        )
    )
    completeness_functions = tuple(
        (
            owner,
            name,
            function,
            function.__code__,
            function.__globals__,
            function.__closure__,
            tuple(cell.cell_contents for cell in function.__closure__ or ()),
            function.__defaults__,
            function.__kwdefaults__,
        )
        for owner, names in (
            (vars(BaseModel), ("__init__",)),
            (vars(SeriesCompleteness), ("_consistent",)),
            (vars(InstrumentKey), ("__hash__", "__eq__")),
            (vars(SeriesCompleteness)["_consistent"].__globals__, ("_paired", "bucket_open_ms")),
            (
                vars(SeriesCompleteness)["_consistent"].__globals__["bucket_open_ms"].__globals__,
                ("_require_timeframe", "_require_int"),
            ),
        )
        for name in names
        if type(function := owner[name]) is FunctionType
    )
    key_home = vars(InstrumentKey)["__hash__"].__globals__
    key_builtins = key_home["__builtins__"]
    key_builtins = key_builtins if type(key_builtins) is dict else vars(key_builtins)
    completeness_lookup = (
        (key_home, "hash", "hash" in key_home, key_home.get("hash")),
        (key_builtins, "hash", True, key_builtins["hash"]),
    )
    completeness_properties = tuple(
        (
            attribute,
            attribute.fget,
            attribute.fget.__code__,
            attribute.fget.__globals__,
            attribute.fget.__closure__,
            tuple(cell.cell_contents for cell in attribute.fget.__closure__ or ()),
            attribute.fget.__defaults__,
            attribute.fget.__kwdefaults__,
        )
        for _kind, _mro, rows in completeness_layouts
        for _base, _name, attribute in rows
        if type(attribute) is property and type(attribute.fget) is FunctionType
    )
    root_helpers = tuple(
        (
            name,
            cast("FunctionType", globals()[name]),
            cast("FunctionType", globals()[name]).__code__,
            cast("FunctionType", globals()[name]).__globals__,
        )
        for name in (
            "_nq_root_context",
            "_nq_controller_original",
            "_nq_repository_original",
            "_nq_values",
            "_nq_descriptors",
            "_nq_descriptors_current",
            "_nq_durable_repository_original",
            "_nq_paper_repository_original",
            "_nq_paper_bundle_current",
            "_native_bundle_values",
            "_scope_valid",
            "_candle_observation_utc",
            "_map_published_candle_observations",
            "_candle_publication_predecessor",
            "_candle_clock_binding",
            "_series_observation_times",
            "_read_series_completeness",
            "_market_blocked",
            "_bound",
            "_native_graph",
        )
    )
    namespace = globals()
    quote_roles = _QUOTE_STATISTICS_ROLES
    quote_bindings = (
        ("_QUOTE_STATISTICS_ROLES", quote_roles),
        ("_QUOTE_STATISTICS_HUB_READ", _QUOTE_STATISTICS_HUB_READ),
        ("_QUOTE_STATISTICS_HUB_METADATA", _QUOTE_STATISTICS_HUB_METADATA),
        ("_QUOTE_STATISTICS_HUB_VALIDATE", _QUOTE_STATISTICS_HUB_VALIDATE),
        ("_QUOTE_STATISTICS_RISK_CHECK", _QUOTE_STATISTICS_RISK_CHECK),
        ("BinanceMarketSource", BinanceMarketSource),
        ("_ObservedCandleFrame", _ObservedCandleFrame),
        ("_ObservedCandleSymbol", _ObservedCandleSymbol),
        ("BinanceMarketClient", BinanceMarketClient),
        ("MarketHub", MarketHub),
        ("HubQuoteStatistics24hRead", HubQuoteStatistics24hRead),
        ("_quote_statistics_source_check", _quote_statistics_source_check),
        ("parse_usdm_quote_statistics_24h", parse_usdm_quote_statistics_24h),
    )
    quote_checker = _quote_statistics_source_check
    quote_code, quote_home, quote_closure, quote_defaults, quote_keywords = (
        quote_checker.__code__,
        quote_checker.__globals__,
        quote_checker.__closure__,
        quote_checker.__defaults__,
        quote_checker.__kwdefaults__,
    )
    quote_cells = tuple(cell.cell_contents for cell in quote_closure or ())

    native_values = next(
        operation
        for name, operation, _code, _owner in root_helpers
        if name == "_native_bundle_values"
    )
    native_predicate = next(
        row[1]
        for row in _CONTRACT_CLOCK_ROLES
        if row[0] == "_original_is_native_paper_market_bundle"
    )
    clock_aliases = (
        ("CandleClockRefusal", CandleClockRefusal),
        ("_CandleOwnedClock", _CandleOwnedClock),
        ("_CandleClockController", _CandleClockController),
        ("is_native_paper_market_bundle", native_predicate),
        (
            "native_paper_market_bundle_values",
            next(
                row[1]
                for row in _CONTRACT_CLOCK_ROLES
                if row[0] == "_original_native_paper_market_bundle_values"
            ),
        ),
    )
    compact = next(
        operation
        for name, operation, _code, _owner in _CONTRACT_REDUCER_ROLES
        if name == "_compact_fences"
    )

    def fields(value: object, kind: type[object]) -> dict[str, Any]:
        if type(value) is not kind or kind not in storage:
            raise ValueError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        descriptor = storage[kind]
        if descriptor is not None:
            raw = descriptor.__get__(value, kind)
            if type(raw) is not dict or any(type(key) is not str for key in raw):
                raise ValueError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
            return cast("dict[str, Any]", raw)
        return {name: descriptor.__get__(value, kind) for name, descriptor in slots[kind]}

    def context(source: BinanceMarketSource) -> _ContractSourceContext | None:
        if any(
            namespace.get(name) is not function
            or function.__code__ is not code
            or function.__globals__ is not home
            or function.__closure__ is not closure
            or function.__defaults__ is not defaults
            or function.__kwdefaults__ is not keywords
            or any(
                cell.cell_contents is not original
                for cell, original in zip(closure or (), contents, strict=True)
            )
            or len(function.__kwdefaults__ or {}) != len(items)
            or any(
                (function.__kwdefaults__ or {}).get(key) is not original for key, original in items
            )
            for (
                name,
                function,
                code,
                home,
                closure,
                contents,
                defaults,
                keywords,
                items,
            ) in candle_observation_helpers
        ) or (
            any((namespace.get(name) is not value for name, value in completeness_bindings))
            or any(
                (name in owner) is not present or owner.get(name) is not original
                for owner, name, present, original in completeness_lookup
            )
            or any(
                (
                    kind.__mro__ != mro
                    or any((vars(base).get(name) is not original for base, name, original in rows))
                    for kind, mro, rows in completeness_layouts
                )
            )
            or any(
                attribute.fget is not function
                or function.__code__ is not code
                or function.__globals__ is not home
                or (function.__closure__ is not closure)
                or (function.__defaults__ is not defaults)
                or (function.__kwdefaults__ is not keywords)
                or any(
                    (
                        cell.cell_contents is not original
                        for cell, original in zip(closure or (), contents, strict=True)
                    )
                )
                for (
                    attribute,
                    function,
                    code,
                    home,
                    closure,
                    contents,
                    defaults,
                    keywords,
                ) in completeness_properties
            )
            or any(
                owner.get(name) is not function
                or function.__code__ is not code
                or function.__globals__ is not home
                or (function.__closure__ is not closure)
                or (function.__defaults__ is not defaults)
                or (function.__kwdefaults__ is not keywords)
                or any(
                    (
                        cell.cell_contents is not original
                        for cell, original in zip(closure or (), contents, strict=True)
                    )
                )
                for (
                    owner,
                    name,
                    function,
                    code,
                    home,
                    closure,
                    contents,
                    defaults,
                    keywords,
                ) in completeness_functions
            )
        ):
            raise ValueError("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
        if (
            any(namespace.get(name) is not value for name, value in quote_bindings)
            or quote_checker.__code__ is not quote_code
            or quote_checker.__globals__ is not quote_home
            or quote_checker.__closure__ is not quote_closure
            or quote_checker.__defaults__ is not quote_defaults
            or quote_checker.__kwdefaults__ is not quote_keywords
            or any(
                cell.cell_contents is not value
                for cell, value in zip(quote_closure or (), quote_cells, strict=True)
            )
            or any(
                owner.get(name) is not operation
                or operation.__code__ is not code
                or operation.__globals__ is not home
                or operation.__closure__ is not closure
                or operation.__defaults__ is not defaults
                or operation.__kwdefaults__ is not keywords
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(closure or (), cells, strict=True)
                )
                for (
                    owner,
                    name,
                    operation,
                    code,
                    home,
                    closure,
                    cells,
                    defaults,
                    keywords,
                ) in quote_roles
            )
            or any(
                owner.get(name) is not operation
                or operation.__code__ is not code
                or operation.__globals__ is not owner
                or operation.__closure__ is not closure
                or any(
                    cell.cell_contents is not original
                    for cell, original in zip(closure or (), contents, strict=True)
                )
                for name, operation, code, owner, closure, contents in _CONTRACT_CLOCK_ROLES
            )
            or any(namespace.get(name) is not original for name, original in clock_aliases)
            or any(
                kind.__mro__ != mro
                or any(vars(base).get(name) is not item for base, name, item in rows)
                for kind, mro, rows in layouts
            )
            or any(
                vars(BinanceMarketSource).get(name) is not original for name, original in methods
            )
            or any(
                operation.__code__ is not code or operation.__globals__ is not owner
                for operation, code, owner in definitions
            )
            or any(
                namespace.get(name) is not operation
                or operation.__code__ is not code
                or operation.__globals__ is not owner
                for name, operation, code, owner in root_helpers
            )
            or any(
                vars(FrameIngest).get(name) is not operation
                or operation.__code__ is not code
                or operation.__globals__ is not owner
                for name, operation, code, owner in _NATIVE_CONTRACT_INGEST_ROLES
            )
            or any(
                operation.__code__ is not code or operation.__globals__ is not owner
                for operation, code, owner in _CONTRACT_CANDLE_ROLES
            )
            or any(
                vars(OwnedMarketController).get(name) is not operation
                or operation.__code__ is not code
                or operation.__globals__ is not owner
                for name, operation, code, owner in _CONTRACT_CONTROLLER_ROLES
            )
            or any(
                owner.get(name) is not operation
                or operation.__code__ is not code
                or operation.__globals__ is not owner
                for name, operation, code, owner in _CONTRACT_REDUCER_ROLES
            )
        ):
            raise ValueError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        raw = fields(source, BinanceMarketSource)
        if any(name in raw for name in source_names) or raw.get("_ready") is not True:
            raise ValueError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        clock_origin = root_helpers[0][1](source, raw["_risk_operations"])
        if clock_origin is None or not clock_origin[2]():
            raise ValueError("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
        controller_fields = _NQ_CONTROLLER_DICT.__get__(raw["_controller"], OwnedMarketController)
        try:
            _candle_clock_controller_original(
                clock_origin[0]["_clock_controller"], controller_fields["_repository"]
            )
        except CandleClockRefusal as failure:
            raise ValueError("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED") from failure
        _candle_clock_binding(raw, clock_origin[0]["_clock_controller"], fields)
        if not native_predicate(raw.get("_bundle")):
            return None  # Original public/durable feeds retain their original candle path.
        hub = raw.get("_hub")
        hub_fields = fields(hub, MarketHub)
        candles = hub_fields.get("_candle_store")
        if type(candles) is not CandleStore:
            raise ValueError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        candle_fields = fields(candles, CandleStore)
        bundle = native_values(raw["_bundle"])
        if (
            hub_fields.get("_candles") is not candles
            or candle_fields.get("_clock") is not hub_fields.get("_clock")
            or hub_fields.get("_clock") is not bundle.get("_clock")
            or hub_fields.get("_clock_service") is not bundle.get("_service")
            or hub_fields.get("_rest") is not bundle.get("_metered")
            or not any(
                item is candle_fields.get("_source_operations") for item in raw["_operations"]
            )
        ):
            raise ValueError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        keeper = fields(hub_fields.get("_candle_keeper"), CandleKeeper)
        market = fields(hub_fields.get("_store"), MarketStateStore)
        handler = hub_fields.get("_owned_kline_handler")
        if (
            keeper.get("_store") is not candles
            or keeper.get("_clock") is not hub_fields["_clock"]
            or keeper.get("_rest") is not hub_fields.get("_rest")
            or not _bound(candle_fields.get("_exchange"), hub, vars(MarketHub)["_exchange_now"])
            or not _bound(keeper.get("_exchange"), hub, vars(MarketHub)["_exchange_now"])
            or market.get("_source_writer") is not source
            or type(handler) is not MethodType
            or handler.__self__ is not candles
            or handler.__func__ is not vars(CandleStore)["on_kline"]
        ):
            raise ValueError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        root_context = root_helpers[0][1](source, raw["_risk_operations"])
        if root_context is None or not root_context[2]():
            raise ValueError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        controller = _NQ_CONTROLLER_DICT.__get__(raw["_controller"], OwnedMarketController)
        market_root = root_context[0]["_root"].market
        index = compact(None if market_root is None else market_root.fences)
        boundary = index.states.get((_SourceFamily.CANDLE_BINDING, ("HANDLER",)))
        if market.get("_kline_handler") is not handler and (
            market.get("_kline_handler") is not None
            or boundary is None
            or market_root is None
            or market_root.observations.series_source is not MarketSeriesSource.DIAGNOSTIC_ONLY
        ):
            raise ValueError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        # The original setter first closes HANDLER, then publishes DIAGNOSTIC_ONLY
        # and repairs that boundary. It remains unavailable to the price scope.
        # A direct field change while the actual Root still says NATIVE refuses.
        stamp = tuple(
            (scope, None if point is None else (point.sequence, point.closed, point.cause))
            for scope in (("SOURCE",), ("HANDLER",), ("*",))
            for point in (index.states.get((_SourceFamily.CANDLE_BINDING, scope)),)
        )
        return _ContractSourceContext(
            raw,
            hub_fields,
            cast("CandleStore", candles),
            candle_fields,
            root_context[0],
            controller["_repository"],
            stamp,
            root_context[2],
            fields,
        )

    return context


_CONTRACT_SOURCE_CONTEXT = _make_contract_source_context()
_CONTRACT_SOURCE_CONTEXT_ROLE = (
    _CONTRACT_SOURCE_CONTEXT,
    _CONTRACT_SOURCE_CONTEXT.__code__,
    _CONTRACT_SOURCE_CONTEXT.__globals__,
)

_CANDLE_DATA_ENTRIES_SEAL(_CONTRACT_SOURCE_CONTEXT)
del (
    _CANDLE_DATA_ENTRIES_SEAL,
    _complete_candle_data_entries,
    _make_candle_original_context,
    _original_candle_store_seal,
    _CANDLE_STORE_COMPLETION,
)


def _contract_price_update(  # noqa: C901, PLR0911 -- Keep independent exact raw/receipt/serving-generation refusals before the one native publication.
    source: BinanceMarketSource, invocation: _ProducerInvocation
) -> tuple[_MarketUpdate, ...]:
    operation, code, namespace = _CONTRACT_SOURCE_CONTEXT_ROLE
    if (
        operation is not _CONTRACT_SOURCE_CONTEXT
        or operation.__code__ is not code
        or operation.__globals__ is not namespace
    ):
        raise ValueError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
    context = operation(source)
    if context is None:
        return ()
    terminal = context.candle_fields.get("_source_contract_terminal")
    pending = context.candle_fields.get("_source_raw_contract")
    if terminal is None or terminal[0] is not invocation or pending is None:
        return ()
    if (
        invocation.key != (pending[0].symbol, "CONTRACT_PRICE")
        or invocation.owner is not context.candles
    ):
        return ()
    root = context.repository["_root"]
    if (
        root.market is None
        or (terminal[1].key, Timeframe.M1) not in root.market.observations.series
    ):
        return ()  # First original history/closed publication still owns series creation.
    supervisor = context.fields(context.hub.get("_supervisor"), ConnectionSupervisor)
    shared = context.fields(supervisor.get("_shared"), _ContractShared)
    ingress = shared.get("ingest")
    received = context.fields(ingress, FrameIngest).get("_native_contract_reception")
    if received is None or received[0] is not pending[0] or received[1] is not pending[1]:
        return ()
    event, receipt, frame, stream_source = received
    stream = context.fields(stream_source, IngestSource)
    links = context.fields(context.hub.get("_candle_links"), _CandleLinks)
    name = links["links"].get(event.symbol)
    runners = supervisor.get("_runners")
    if type(runners) is not dict or name is None or stream["name"] != name:
        return ()
    runner = next(
        (value for value in runners.values() if context.fields(value, _NQRunner)["name"] == name),
        None,
    )
    if runner is None:
        return ()
    running = context.fields(runner, _NQRunner)
    if type(running.get("_current")) is not _ContractConnection:
        return ()
    connection = context.fields(running["_current"], _ContractConnection)
    parts = context.fields(shared.get("parts"), SupervisorParts)
    if (
        connection.get("source") is not stream_source
        or connection.get("generation") != stream["generation"]
        or event.stream not in connection.get("desired", ())
        or frame.sequence != stream["last_sequence"]
        or frame.received_mono_ns != receipt.mono_ns
        or frame.received_utc_ns != receipt.utc_ns
        or shared.get("supervisor") is not context.hub.get("_supervisor")
        or running.get("_s") is not supervisor.get("_shared")
        or shared.get("parts") is not supervisor.get("_parts")
        or parts.get("clock") is not context.hub.get("_clock")
        or parts.get("store") is not context.hub.get("_store")
        or context.fields(ingress, FrameIngest).get("_decoder") is not parts.get("decoder")
        or links.get("_store") is not context.candles
        or context.fields(ingress, FrameIngest).get("_store") is not context.hub.get("_store")
        or not context.current()
    ):
        return ()
    read, read_code, read_namespace = _CONTRACT_CANDLE_READ_ROLE
    if read.__code__ is not read_code or read.__globals__ is not read_namespace:
        raise ValueError("PAPER_CONTRACT_ORIGINAL_CANDLE_REQUIRED")
    actual = read(context.candles, event.symbol)
    if actual is not terminal[1]:
        return ()
    value = replace(
        actual, connection=name, generation=stream["generation"], frame_sequence=frame.sequence
    )
    return (_SeriesContractPriceUpdate(value.key, value),)


_CONTRACT_PRICE_UPDATE_ROLE = (
    _contract_price_update,
    _contract_price_update.__code__,
    _contract_price_update.__globals__,
)


def _quality_operations() -> _QualityPassOperations:
    if (
        type(_quality_parent) is not ModuleType
        or _quality_sys.modules.get("trader_domain") is not _quality_parent
    ):
        raise TypeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
    _quality_home = vars(_quality_parent)
    _quality_operation = None
    for _quality_table_name, _quality_names in (
        (
            "_QUALITY_COPY_ORIGIN_OPERATIONS",
            {"_declare_quality_copy_origin", "_require_quality_copy_origin"},
        ),
        (
            "_QUALITY_COPY_ORIGIN_DEFINITIONS",
            {
                "_quality_copy_function_role",
                "_quality_copy_check_role",
                "_quality_copy_parent_current",
                "_quality_copy_declare",
                "_quality_copy_require",
            },
        ),
    ):
        _quality_table = _quality_home.get(_quality_table_name)
        if type(_quality_table) is not tuple or len(_quality_table) != len(_quality_names):
            raise TypeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
        _quality_seen = set()
        for _quality_row in _quality_table:
            if (
                type(_quality_row) is not tuple
                or len(_quality_row) != len(("name", "role"))
                or type(_quality_row[0]) is not str
            ):
                raise TypeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
            _quality_name, _quality_role = _quality_row
            if (
                _quality_name not in _quality_names
                or _quality_name in _quality_seen
                or type(_quality_role) is not tuple
                or len(_quality_role)
                != len(
                    ("fn", "code", "home", "cells", "contents", "defaults", "kwdefaults", "kwitems")
                )
            ):
                raise TypeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
            _quality_seen.add(_quality_name)
            (
                _quality_fn,
                _quality_code,
                _quality_namespace,
                _quality_cells,
                _quality_values,
                _quality_defaults,
                _quality_kwdefaults,
                _quality_kwitems,
            ) = _quality_role
            if (
                type(_quality_fn) is not FunctionType
                or _quality_fn.__code__ is not _quality_code
                or _quality_fn.__globals__ is not _quality_namespace
                or _quality_namespace is not _quality_home
                or _quality_fn.__closure__ is not _quality_cells
                or type(_quality_values) is not tuple
                or len(_quality_fn.__closure__ or ()) != len(_quality_values)
                # The same exact identity test at C level: equal id() of two live objects is `is`.
                or not all(
                    map(
                        int.__eq__,
                        map(
                            id,
                            map(
                                getattr,
                                _quality_fn.__closure__ or (),
                                ("cell_contents",) * len(_quality_values),
                            ),
                        ),
                        map(id, _quality_values),
                    )
                )
                or _quality_fn.__defaults__ is not _quality_defaults
                or _quality_fn.__kwdefaults__ is not _quality_kwdefaults
                or type(_quality_kwitems) is not tuple
                # Each generator runs only when its iterable is not empty, exactly as before.
                or (
                    _quality_fn.__kwdefaults__
                    and any(type(n) is not str for n in _quality_fn.__kwdefaults__)
                )
                or len(_quality_fn.__kwdefaults__ or {}) != len(_quality_kwitems)
                or (
                    _quality_kwitems
                    and any(
                        (_quality_fn.__kwdefaults__ or {}).get(n) is not v
                        for n, v in _quality_kwitems
                    )
                )
                or _quality_home.get(_quality_name) is not _quality_fn
            ):
                raise TypeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
            if _quality_name == "_require_quality_copy_origin":
                _quality_operation = _quality_fn
    if _quality_operation is None:
        raise TypeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
    return cast("_QualityPassOperations", _quality_operation())


_QUALITY_OPERATIONS_ROLE = (
    _quality_operations,
    _quality_operations.__code__,
    _quality_operations.__globals__,
)
