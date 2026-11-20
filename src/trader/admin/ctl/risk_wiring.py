"""R12 public diagnostic composition: one native virtual book, clock, hub and RiskEngine.

Owner document: .cache/p4-design/PLAN.md R12 and amendment 8 section 6 (explicit OFFLINE dry
    run, PAPER/SIMULATION only); ARCHITECTURE.md AR-D-06 (composition-root injection).
Filled in: Phase 4 (READ SIDE ONLY), task R12 part 2.

No credentials or order transport are constructed. Missing public observations remain missing;
in particular Phase 3 currently supplies neither rolling quote volume nor both funding rates.
The resource and projection factories are offline test seams, never verdict providers.
"""

from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import overload

from trader.adapters.base.transport import (
    HttpTransport,
    PatternScrubber,
    StreamSettings,
    TransportKind,
    create_stream_transport,
    create_transport,
)
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.admin.ctl.exit_codes import exit_code_for_verdict
from trader.admin.ctl.market_real_wiring import (
    PRODUCTION_STREAM_ORIGINS,
    AsyncioWaiter,
    BudgetRateSink,
    SystemJitter,
    market_config,
    rest_pool_probe,
)
from trader.admin.ctl.market_source import BinanceMarketSource, build_binance_market_source
from trader.admin.ctl.market_wiring import MarketConfig
from trader.admin.ctl.public_settings import RegistryDefaults, production_read_settings
from trader.admin.ctl.risk import CheckRequest, _value_json, offline_ceiling_copy
from trader.admin.ctl.virtual_account import (
    VirtualAccountRuntime,
    build_risk_engine,
    build_virtual_account_runtime,
)
from trader.config.bootstrap import BootstrapConfig, load_bootstrap
from trader.config.keys import PAPER_STARTING_EQUITY_USD, default_registry
from trader.config.rows import ActorRef, ConfigRow
from trader.config.settings import Settings, build_settings
from trader.config.vocab import ActorKind
from trader.marketdata.session import HubConfig, HubParts, MarketHub
from trader.risk.inputs import (
    OFFLINE_GUARD_NOTE,
    MarketQuote,
    OwnedInstruments,
    RepositoryClock,
    SyntheticBrackets,
    offline_guard_selection,
)
from trader.risk.paper_leverage import PaperLeverageBound
from trader_domain.ai_health import UnknownAiHealth
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.clock import NS_PER_MS, NS_PER_S, Clock, SystemClock
from trader_domain.contract_family import SessionGroup
from trader_domain.market_models import StreamHost, TradingSchedule
from trader_domain.market_ports import MarketRestError, MarketRestFault, Waiter
from trader_domain.risk_inputs import (
    DEPTH_BAND_FRACTION,
    DepthSample,
    FundingSample,
    GlobalQuality,
    LiquiditySource,
    MarkSample,
    OperatingFacts,
    ReconciliationStatus,
    SeriesCompleteness,
    SessionSegment,
    SymbolQuality,
    TopSample,
    VenueActivationFacts,
    VenueOperatingFacts,
    depth_sample,
)
from trader_domain.risk_limits import LimitSetStatus, RiskLimitSet
from trader_domain.risk_verdict import RiskVerdict
from trader_domain.stream_seam import StreamTransport
from trader_domain.venues import InstrumentKey, VenueId
from trader_domain.virtual_account import paper_account_of

CHECK_POLL_NS = 50 * NS_PER_MS
MAX_RISK_LISTING_READ_ATTEMPTS = 3


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckResult:
    verdict: RiskVerdict
    used_request_weight: int
    public_data_gaps: tuple[str, ...] = ()
    guard_note: str = OFFLINE_GUARD_NOTE

    @property
    def exit_code(self) -> int:
        return exit_code_for_verdict(self.verdict)


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckResources:
    bootstrap: BootstrapConfig
    http: HttpTransport
    streams: StreamTransport
    clock: Clock
    budgets: Mapping[HostKind, WeightBudget]
    market: MarketConfig
    waiter: Waiter
    jitter: Callable[[], float]
    stream_origins: Mapping[StreamHost, str]


@asynccontextmanager
async def public_resources() -> AsyncIterator[CheckResources]:
    bootstrap = load_bootstrap(Path("/etc/trader/bootstrap.toml"))
    clock = SystemClock()
    defaults = RegistryDefaults()
    read = production_read_settings(defaults)
    config = market_config(defaults, read)
    scrubber = PatternScrubber()
    http = create_transport(TransportKind.HTTPX2, read.transport_settings(), clock, scrubber)
    streams = create_stream_transport(
        StreamSettings(
            allowed_origins=frozenset(PRODUCTION_STREAM_ORIGINS.values()),
            compression=config.settings.compression,
        ),
        clock,
        scrubber,
    )
    try:
        yield CheckResources(
            bootstrap=bootstrap,
            http=http,
            streams=streams,
            clock=clock,
            budgets=default_budgets(read, clock),
            market=config,
            waiter=AsyncioWaiter(clock),
            jitter=SystemJitter(),
            stream_origins=PRODUCTION_STREAM_ORIGINS,
        )
    finally:
        try:
            await streams.aclose()
        finally:
            await http.aclose()


def scenario_rows(request: CheckRequest, timestamp: int) -> tuple[ConfigRow, ...]:
    """Transient HUMAN inputs to the native loader; no row is stored or attributed to a DB."""
    registry = default_registry()
    values = dict(request.limits_document)
    if request.equity is not None:
        values[PAPER_STARTING_EQUITY_USD.name] = str(request.equity)
    rows = []
    for name, value in sorted(values.items()):
        key = registry.resolve(name)
        rows.append(
            ConfigRow(
                key=name,
                key_class=key.cls,
                type_name=key.type_name,
                value_json=_value_json(key, value),
                version=1,
                ts_utc_ns=timestamp,
                actor=ActorRef(kind=ActorKind.HUMAN),
                rationale="ephemeral risk check scenario; never stored",
                evidence_refs=(),
            )
        )
    return tuple(rows)


class HubRiskInputs:
    """Read projections retain component ages. Unknown producers supply None."""

    public_data_gaps: tuple[str, ...] = (
        "rolling 24h quote volume unavailable",
        "last trade price unavailable",
        "independent funding pair unavailable",
    )

    def __init__(self, runtime: VirtualAccountRuntime, hub: MarketHub, clock: Clock) -> None:
        self.runtime, self.hub = runtime, hub
        self.clock = clock
        self.owned_clock = RepositoryClock(runtime.clock_bundle.repository)
        self.schedule: TradingSchedule | None = None
        self.depths: dict[InstrumentKey, DepthSample | None] = {}
        self.public_read_gaps: list[str] = []

    def now(self) -> int:
        now = self.owned_clock.now_utc_ns()
        if now is None:
            raise ValueError("the native decision clock is unavailable")
        return now

    def moment(self, mono_ns: int) -> int:
        return max(0, self.now() - max(0, self.clock.monotonic_ns() - mono_ns))

    def quote(self, key: InstrumentKey) -> MarketQuote | None:
        snapshot = self.hub.view.symbol(key.symbol)
        if snapshot is None or snapshot.record.venue is not key.segment:
            return None
        verdict = self.hub.view.verdict(key.symbol)
        mark, top = snapshot.mark, snapshot.top
        mark_sample = None
        if mark is not None and snapshot.mark_received_mono_ns is not None:
            mark_sample = MarkSample(
                mark_price=mark.mark,
                index_price=mark.index,
                funding_rate=mark.funding_rate,
                next_funding_ms=mark.next_funding_ms,
                as_of_utc_ns=self.moment(snapshot.mark_received_mono_ns),
            )
        top_sample = None
        if top is not None and snapshot.top_received_mono_ns is not None:
            top_sample = TopSample(
                best_bid=top.bid,
                best_ask=top.ask,
                as_of_utc_ns=self.moment(snapshot.top_received_mono_ns),
            )
        return MarketQuote(
            mark=mark_sample,
            last_price=None,
            last_price_as_of_utc_ns=None,
            quality=SymbolQuality.of(
                verdict, venue=key.segment, as_of_utc_ns=self.moment(verdict.as_of_mono_ns)
            ),
            source=LiquiditySource.MARKET_VIEW,
            volume=None,
            top=top_sample,
            impact=None,
        )

    def funding(self, key: InstrumentKey) -> FundingSample | None:
        del key
        return None

    @overload
    def operating(self) -> OperatingFacts: ...

    @overload
    def operating(self, venue: VenueId) -> VenueOperatingFacts: ...

    def operating(self, venue: VenueId | None = None) -> OperatingFacts | VenueOperatingFacts:
        if venue is None:
            # These are this in-memory diagnostic's actual local components, not live-core health.
            # No brain runs in this diagnostic: both AI facts stay unknown, never a constant.
            ai = UnknownAiHealth().facts()
            return OperatingFacts(
                as_of_utc_ns=self.now(),
                ai_available=ai.ai_available,
                db_ok=True,
                audit_ok=True,
                malformed_ai_response=ai.malformed_ai_response,
            )
        return VenueOperatingFacts(
            as_of_utc_ns=self.now(),
            venue_id=venue,
            network_down=False,
            exchange_degraded=None,
            exchange_inconsistent=None,
            reconciliation=ReconciliationStatus.CLEAN,
            unknown_position_symbols=(),
            clock_usable=self.owned_clock.now_utc_ns() is not None,
            withdrawal_permission_detected=None,
            live_lock_passed=False,
        )

    def activation(self, venue: VenueId) -> VenueActivationFacts | None:
        del venue
        return None

    def global_quality(self) -> GlobalQuality:
        verdict = self.hub.view.global_verdict()
        return GlobalQuality.of(verdict, as_of_utc_ns=self.moment(verdict.as_of_mono_ns))

    def closed_bars(
        self, key: InstrumentKey, timeframe: Timeframe, limit: int
    ) -> tuple[Candle, ...]:
        store = self.hub.candles
        return () if store is None else store.closed(key.symbol, timeframe, limit)

    def completeness(self, key: InstrumentKey, timeframe: Timeframe) -> SeriesCompleteness | None:
        store = self.hub.candles
        view = None if store is None else store.coverage(key.symbol, timeframe)
        if view is None:
            return None
        return SeriesCompleteness(
            symbol=key.symbol,
            timeframe=timeframe,
            bar_count=view.count,
            first_open_ms=view.first_open_ms,
            last_open_ms=view.last_open_ms,
            gap_count=len(view.gaps),
            incomplete=view.incomplete,
            as_of_utc_ns=self.now(),
        )

    async def depth(self, key: InstrumentKey) -> DepthSample | None:
        return self.depths.get(key)

    def segments(self, group: SessionGroup) -> tuple[SessionSegment, ...] | None:
        if self.schedule is None:
            return None
        return tuple(
            SessionSegment(
                group=row.group,
                session_type=row.session_type,
                start_ms=row.start_ms,
                end_ms=row.end_ms,
            )
            for row in self.schedule.sessions
            if row.group is group
        )

    def as_of_utc_ns(self) -> int | None:
        return None if self.schedule is None else self.schedule.fetched_utc_ns


async def _optional_public[T](
    inputs: HubRiskInputs, operation: str, read: Awaitable[T]
) -> T | None:
    """Keep declared public failures unknown; never manufacture a verdict or input."""
    try:
        return await read
    except MarketRestError as error:
        # A native local argument refusal is a programming/precondition fault, not an
        # exchange outage. Keep that and unrelated ValueError/TypeError on the exit4 path.
        if error.fault is MarketRestFault.REJECTED and error.http_status is None:
            raise
        inputs.public_read_gaps.append(f"{operation}: {error.fault.value}")
        return None


async def _corrected_public_now(runtime: VirtualAccountRuntime, inputs: HubRiskInputs) -> int:
    """One native probe if the owned clock is unavailable; no host-time substitute."""
    now = inputs.owned_clock.now_utc_ns()
    if now is not None:
        return now
    await runtime.clock_bundle.service.refresh_once()
    return inputs.now()


async def _bootstrap_risk_listings(
    keys: set[InstrumentKey],
    deadline: int,
    resources: CheckResources,
    runtime: VirtualAccountRuntime,
    inputs: HubRiskInputs,
) -> None:
    rest = runtime.clock_bundle.market
    owned = OwnedInstruments(runtime.clock_bundle.repository.market_source())
    for venue in sorted({key.segment for key in keys}):
        required = tuple(key for key in keys if key.segment is venue)
        for _attempt in range(MAX_RISK_LISTING_READ_ATTEMPTS):
            listing = await _optional_public(
                inputs, "risk_listing", rest.fetch_instrument_risk(venue)
            )
            if listing is None:
                break
            if all(owned.instrument(key) is not None for key in required):
                break
            # A concurrent native publication may consume this read as STALE. Its parsed
            # rows are not authority: only a fresh read can reopen the owned scope. Missing
            # vendor rows cannot be repaired by retrying, and every attempt spends the same
            # shared pool. Never carry retries beyond the original bootstrap deadline.
            if any(listing.spec(key.symbol) is None for key in required):
                break
            if resources.clock.monotonic_ns() >= deadline:
                break


async def _bootstrap_market(
    request: CheckRequest,
    resources: CheckResources,
    runtime: VirtualAccountRuntime,
    hub: MarketHub,
    inputs: HubRiskInputs,
) -> None:
    keys = {
        InstrumentKey(request.intent.venue, request.intent.symbol),
        *(row.held.key for row in request.static_positions),
    }
    deadline = resources.clock.monotonic_ns() + request.wait_s * NS_PER_S
    watched = False
    while resources.clock.monotonic_ns() < deadline:
        listed = all(hub.view.symbol(key.symbol) is not None for key in keys)
        if listed and not watched:
            hub.watch(key.symbol for key in sorted(keys))
            watched = True
        store = hub.candles
        if (
            watched
            and store is not None
            and all(
                (coverage := store.coverage(key.symbol, Timeframe.D1)) is not None
                and coverage.count >= resources.market.history.min_days
                and not coverage.incomplete
                and hub.view.verdict(key.symbol).gate_open
                for key in keys
            )
        ):
            break
        await resources.waiter.wait_until(
            min(deadline, resources.clock.monotonic_ns() + CHECK_POLL_NS)
        )
    await _bootstrap_risk_listings(keys, deadline, resources, runtime, inputs)
    rest = runtime.clock_bundle.market
    inputs.schedule = await _optional_public(inputs, "schedule", rest.fetch_trading_schedule())
    for key in keys:
        store = hub.candles
        coverage = None if store is None else store.coverage(key.symbol, Timeframe.D1)
        if (
            store is not None
            and coverage is not None
            and coverage.count < resources.market.history.min_days
        ):
            bars = await _optional_public(
                inputs,
                "klines",
                rest.fetch_klines(
                    key.segment,
                    key.symbol,
                    Timeframe.D1,
                    resources.market.history.min_days,
                    end_ms=(await _corrected_public_now(runtime, inputs)) // NS_PER_MS - 1,
                ),
            )
            if bars is not None:
                store.add_history(
                    key.symbol,
                    Timeframe.D1,
                    tuple(
                        Candle.from_bar(
                            symbol=key.symbol,
                            timeframe=Timeframe.D1,
                            bar=bar,
                            kind=CandleKind.TRADE,
                            source=CandleSource.REST,
                            closed=True,
                        )
                        for bar in bars.bars
                    ),
                )
        snapshot = hub.view.symbol(key.symbol)
        if snapshot is not None and snapshot.record.is_trading:
            read = await _optional_public(inputs, "depth", hub.depth_snapshot(key.symbol, 1000))
            if read is None:
                continue
            await _corrected_public_now(runtime, inputs)
            inputs.depths[key] = depth_sample(
                key.symbol,
                inputs.moment(read.taken_mono_ns),
                read.snapshot.bids,
                read.snapshot.asks,
                bids_whole=len(read.snapshot.bids) < read.limit,
                asks_whole=len(read.snapshot.asks) < read.limit,
                band_fraction=DEPTH_BAND_FRACTION,
                contract_size=snapshot.record.contract_size,
                contract_value=None,
            )


class R12CheckWiring:
    """Only public resource/input seams are injectable; the verdict is always computed."""

    def __init__(
        self,
        resources: Callable[[], AbstractAsyncContextManager[CheckResources]] = public_resources,
        inputs: Callable[[VirtualAccountRuntime, MarketHub, Clock], HubRiskInputs] = HubRiskInputs,
    ) -> None:
        self._resources, self._inputs = resources, inputs

    async def check(self, request: CheckRequest) -> CheckResult:
        async with self._resources() as resources:
            rows = scenario_rows(request, resources.clock.now_utc_ns())
            settings = build_settings(resources.bootstrap, rows)
            runtime = await build_virtual_account_runtime(
                bootstrap=resources.bootstrap,
                rows=rows,
                transport=resources.http,
                clock=resources.clock,
                budgets=resources.budgets,
                book=request.intent.book,
                static_positions=request.static_positions,
            )
            bundle = runtime.clock_bundle
            source = build_binance_market_source(bundle)
            pool = resources.budgets[HostKind.FUTURES]
            hub = MarketHub(
                HubParts(
                    transport=resources.streams,
                    catalog=BinanceStreamCatalog(),
                    decoder=BinanceStreamDecoder(),
                    rest=bundle.metered_rest,
                    clock_service=bundle.service,
                    source_writer=source.writer,
                    clock=resources.clock,
                    waiter=resources.waiter,
                    jitter=resources.jitter,
                    rate_sink=BudgetRateSink(pool),
                    rest_pool=rest_pool_probe(pool, resources.clock),
                ),
                HubConfig(
                    settings=resources.market.settings,
                    policy=resources.market.policy,
                    origins=resources.stream_origins,
                    history=resources.market.history,
                ),
            )
            source.bind(hub)
            try:
                await hub.start()
                inputs = self._inputs(runtime, hub, resources.clock)
                await _bootstrap_market(request, resources, runtime, hub, inputs)
                result = await self._preview(request, settings, runtime, pool, source, inputs)
            finally:
                await hub.stop()
        return replace(result, used_request_weight=pool.lifetime_charged_weight)

    async def _preview(
        self,
        request: CheckRequest,
        settings: Settings,
        runtime: VirtualAccountRuntime,
        pool: WeightBudget,
        source: BinanceMarketSource,
        inputs: HubRiskInputs,
    ) -> CheckResult:
        repository = runtime.clock_bundle.repository
        owned = OwnedInstruments(repository.market_source())
        guard = runtime.guard
        if guard is None:
            raise ValueError("the native virtual guard is unavailable")
        leverage = PaperLeverageBound(
            request.intent.book,
            guard=guard,
            brackets=SyntheticBrackets(owned),
            clock=RepositoryClock(repository),
        )
        engine = build_risk_engine(
            settings,
            runtime,
            operating=inputs,
            quotes=inputs,
            funding=inputs,
            status=inputs,
            candles=inputs,
            depth=inputs,
            sessions=inputs,
            stage_a=source.collect_stage_a,
            leverage=leverage,
        )
        limits = RiskLimitSet.from_values(
            settings.values,
            status=(
                LimitSetStatus.USER_SET
                if request.limits_document
                else LimitSetStatus.REGISTRY_DEFAULT
            ),
        )
        copy = offline_ceiling_copy(limits)
        snapshot = repository.read(request.intent.book)
        if snapshot is None:
            raise ValueError("the native virtual book is unavailable")
        account = paper_account_of(
            runtime.genesis.genesis,
            runtime.account.static_positions(),
            snapshot.ledger,
            await _corrected_public_now(runtime, inputs),
        )
        selection = offline_guard_selection(
            account, ceilings=copy.ceilings, steps=copy.steps, leverage=leverage
        )
        before = repository.read(request.intent.book)
        answer = await engine.dry_run(request.intent, offline_guard=selection)
        if (
            repository.read(request.intent.book) != before
            or answer.approval is not None
            or answer.protection_approval is not None
            or not answer.verdict.dry_run
            or answer.verdict.reservation_id is not None
        ):
            raise RuntimeError("a diagnostic preview cannot have financial effects")
        return CheckResult(
            verdict=answer.verdict,
            used_request_weight=pool.lifetime_charged_weight,
            public_data_gaps=(*inputs.public_data_gaps, *inputs.public_read_gaps),
        )


BinanceRiskWiring = R12CheckWiring
