"""Real native PAPER preview inputs owned by the existing service lifetime.

Collection reads one native financial cut through the original RiskCollector.
Public refresh happens only after its original reduction classification. Missing
observations stay unknown; this module neither publishes finance nor grants entry.
"""

from __future__ import annotations

import asyncio
from contextvars import ContextVar
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING, NoReturn, cast

from trader.adapters.paper.venue import PaperVenue
from trader.admin.ctl import market_source
from trader.admin.ctl.virtual_account import policy_terms_from_settings, risk_release_sha256
from trader.config.keys import EXEC_REPORT_WAIT_MS
from trader.risk.engine import PreviewPacket, RiskEngine
from trader.risk.inputs import (
    CollectorUnavailable,
    GuardSources,
    OwnedInstruments,
    RepositoryClock,
    RiskCollector,
    SyntheticBrackets,
    VenueSources,
    _require,
)
from trader.risk.paper_config import NativePaperConfigurationOwner
from trader.risk.paper_leverage import PaperLeverageBound
from trader.sys.service.paper_fast_use import (
    PaperFastUseBounds,
    PaperFastUseUnavailableError,
    paper_fast_book_use,
    paper_fast_native_census,
)
from trader.sys.service.plan_resources import PlanResourceReadCell
from trader_domain.ai_health import AiHealthPort, UnknownAiHealth
from trader_domain.clock import NS_PER_MS
from trader_domain.market_ports import MarketRestError
from trader_domain.paper_financial import native_paper_projection
from trader_domain.risk_inputs import (
    DEPTH_BAND_FRACTION,
    FastBookUse,
    FundingSample,
    GlobalQuality,
    OperatingFacts,
    PaperAccountState,
    ReconciliationStatus,
    VenueOperatingFacts,
    depth_sample,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_limits import LIMIT_KEYS, LimitSetStatus, RiskLimitSet
from trader_domain.risk_ports import GuardUnavailable
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from trader.admin.ctl.market_source import _ContractSourceContext
    from trader.config.settings import Settings
    from trader.risk.inputs import MarketQuote, _Read
    from trader.risk.memory_store import AdmissionStamp
    from trader.risk.native_paper import (
        NativePaperRiskRepository,
        NativePaperSourceRead,
        NativeQuoteInputs,
    )
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader.sys.service.paper_financial_source import NativePaperFinancialSource, _SourceOrigin
    from trader.sys.service.paper_funding import NativePaperFunding
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader.sys.service.plan_resources import PlanResourceRead
    from trader_domain.candles import Candle, Timeframe
    from trader_domain.clock import SystemClock
    from trader_domain.guard_wire import CeilingView
    from trader_domain.paper_financial import PaperFinancialPolicy, PaperNativeProjection
    from trader_domain.risk_inputs import (
        AccountState,
        DepthSample,
        SeriesCompleteness,
    )
    from trader_domain.risk_intent import TradeIntent


_DEPTH_LIMIT = 1000


@dataclass(frozen=True, slots=True)
class NativePaperInputParts:
    settings: Settings
    runtime: NativePaperRuntime
    market: market_source.BinanceMarketSource
    quotes: NativeQuoteInputs
    keys: tuple[InstrumentKey, ...]
    clock: SystemClock
    policy: PaperFinancialPolicy
    ai_health: AiHealthPort = field(default_factory=UnknownAiHealth)
    """The service's one AI-health producer (AI-HEALTH-PRODUCER-20261121); unknown by default."""
    local_execution: Callable[[], NativePaperExecution | None] | None = None
    """The owning service's live PAPER execution resource; absent means unknown."""
    fast_use_bounds: PaperFastUseBounds | None = None
    """Explicit read allocations; missing allocations retain unknown FAST use."""


@dataclass(frozen=True, slots=True, eq=False)
class NativePaperInputState:
    parts: NativePaperInputParts
    repository: NativePaperRiskRepository
    collector: RiskCollector
    ports: _NativePorts
    operating: _Operating
    pending: dict[asyncio.Future[None], asyncio.Task[object]]
    loop: asyncio.AbstractEventLoop
    closed: list[bool]
    financial_source: NativePaperFinancialSource
    funding: NativePaperFunding
    accounts: ContextVar[tuple[PaperAccountState, ...]]
    depths: ContextVar[Mapping[InstrumentKey, DepthSample | None]]


def _context(parts: NativePaperInputParts) -> _ContractSourceContext:
    context = market_source._contract_source_context(parts.market)  # noqa: SLF001 -- Native source read protocol.
    if context is None:
        raise CollectorUnavailable("PAPER_INPUTS_SAME_NATIVE_GRAPH_REQUIRED")
    return context


def _financial_owner(
    parts: NativePaperInputParts,
) -> tuple[NativePaperFinancialSource, _SourceOrigin, NativePaperFunding]:
    source = cast("NativePaperFinancialSource | None", parts.runtime._open_source)  # noqa: SLF001 -- The configured runtime source.
    if source is None:
        raise CollectorUnavailable("PAPER_INPUTS_SAME_FINANCIAL_SOURCE_REQUIRED")
    origin = source._origin  # noqa: SLF001 -- The source owns this financial lifetime.
    if len(origin.bound) != 1:
        raise CollectorUnavailable("PAPER_INPUTS_SAME_FINANCIAL_SOURCE_REQUIRED")
    binding = origin.bound[0]
    if (
        origin.closed[0]
        or binding.runtime() is not parts.runtime
        or binding.paper() is None
        or origin.store is not parts.runtime.require_configuration_store()
        or origin.clock is not parts.clock
    ):
        raise CollectorUnavailable("PAPER_INPUTS_SAME_FINANCIAL_SOURCE_REQUIRED")
    funding = origin.funding
    funding.require_source(origin.market, origin.keys)
    return source, origin, funding


def _moment(parts: NativePaperInputParts, observed_mono_ns: int) -> int:
    repository = parts.runtime.require_started_repository()
    now = RepositoryClock(repository).now_utc_ns()
    age = parts.clock.monotonic_ns() - observed_mono_ns
    if now is None or age < 0 or age > now:
        raise CollectorUnavailable("PAPER_INPUTS_OWNED_OBSERVATION_TIME_REQUIRED")
    return now - age


def _known(values: tuple[bool | None, ...]) -> bool | None:
    return False if False in values else True if all(value is True for value in values) else None


def _paper_local_operating(
    parts: NativePaperInputParts, account: PaperAccountState
) -> VenueOperatingFacts | None:
    """PAPER-LOCAL-OPERATING-EVIDENCE-20261125: local execution, never venue permissions.

    Only the PAPER collector calls this with its captured PAPER account. The bound
    write port is the keyless local simulator and the same physical PAPER Store;
    its health says nothing about an exchange account or a LIVE write route.
    """
    execution = None if parts.local_execution is None else parts.local_execution()
    if execution is None:
        return None
    execution._current()  # noqa: SLF001 -- Actual execution lifetime on the owning loop.
    _source, origin, _funding = _financial_owner(parts)
    runtime = parts.runtime
    paper = origin.bound[0].paper()
    venue = execution._engine._writes  # noqa: SLF001 -- Inspect the actual write destination.
    if (
        execution._runtime is not runtime  # noqa: SLF001
        or execution._financial is not _source  # noqa: SLF001
        or not isinstance(venue, PaperVenue)
        or venue.scope.book is not RiskBook.PAPER
        or venue.scope.venue_id is not account.venue_id
        or paper is None
        or paper is not runtime._paper  # noqa: SLF001 -- The runtime owns this physical Store.
        or venue.store is not paper
        or venue.financial_store is not paper
    ):
        return None
    snapshot = runtime.require_configuration_store().health_snapshot()
    if (
        snapshot is None
        or snapshot[0] is not parts.clock
        or snapshot[1] is not origin.core
        or snapshot[3] is not runtime._writer  # noqa: SLF001 -- Actual PAPER Writer resource.
        or snapshot[4] is None
    ):
        return None
    healthy = _known((*snapshot[2], *snapshot[4]))
    events, market = execution._events, execution._market  # noqa: SLF001 -- Retained local feed/observation Tasks.
    running = execution.started and all(
        task is not None and not task.done() for task in (events, market)
    )
    degraded = None if healthy is None else not healthy or execution.observation_error is not None
    return VenueOperatingFacts(
        as_of_utc_ns=account.as_of_utc_ns,
        venue_id=account.venue_id,
        network_down=not running,
        exchange_degraded=degraded,
        exchange_inconsistent=not account.reconciled,
        reconciliation=ReconciliationStatus.CLEAN if account.reconciled is True else None,
        unknown_position_symbols=(),
        clock_usable=RepositoryClock(runtime.require_started_repository()).now_utc_ns() is not None,
        # The checked destination is the keyless local PAPER port, not an exchange key.
        withdrawal_permission_detected=False,
        live_lock_passed=None,
    )


@dataclass(frozen=True, slots=True)
class _FastUseCapture:
    """Same original read and allocations; census/scalar work waits for an entry read."""

    captured: NativePaperSourceRead
    bounds: PaperFastUseBounds


class _NativePorts:
    _state: NativePaperInputState

    def __init__(self, parts: NativePaperInputParts) -> None:
        self.parts = parts
        self.accounts: ContextVar[tuple[PaperAccountState, ...]] = ContextVar(
            "paper_input_accounts"
        )
        self.depths: ContextVar[Mapping[InstrumentKey, DepthSample | None]] = ContextVar(
            "paper_input_depths"
        )
        self.fast_uses: ContextVar[tuple[asyncio.Task[object], _FastUseCapture | None]] = (
            ContextVar("paper_input_fast_use")
        )

    async def refresh(
        self, keys: tuple[InstrumentKey, ...]
    ) -> Mapping[InstrumentKey, DepthSample | None]:
        state = self._state
        if state.closed[0]:
            raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
        parts = state.parts
        if type(keys) is not tuple or any(
            type(key) is not InstrumentKey or key not in parts.keys for key in keys
        ):
            raise CollectorUnavailable("PAPER_INPUTS_UNREGISTERED_BOOK_KEY")
        deadline = parts.clock.monotonic_ns() + parts.settings.get(EXEC_REPORT_WAIT_MS) * NS_PER_MS
        terms = policy_terms_from_settings(parts.settings)
        instruments = OwnedInstruments(state.repository.market_source())
        depths: dict[InstrumentKey, DepthSample | None] = {}
        for key in keys:
            await parts.quotes.refresh(key)
            if state.closed[0]:
                raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
            _context(parts)
            await state.funding.refresh(
                key, deadline_ns=deadline, max_age_ns=terms.max_guard_age_ns
            )
            if state.closed[0]:
                raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
            context = _context(parts)
            try:
                reading = await context.source["_hub"].depth_snapshot(key.symbol, _DEPTH_LIMIT)
            except MarketRestError:
                if state.closed[0]:
                    raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED") from None
                _context(parts)
                depths[key] = None
                continue
            if state.closed[0]:
                raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
            _context(parts)
            spec = instruments.instrument(key)
            depths[key] = (
                None
                if spec is None
                else depth_sample(
                    key.symbol,
                    _moment(parts, reading.taken_mono_ns),
                    reading.snapshot.bids,
                    reading.snapshot.asks,
                    bids_whole=len(reading.snapshot.bids) < reading.limit,
                    asks_whole=len(reading.snapshot.asks) < reading.limit,
                    band_fraction=DEPTH_BAND_FRACTION,
                    contract_size=spec.contract_size,
                    contract_value=spec.contract_value,
                )
            )
        return depths

    def fast_use(self, book: RiskBook) -> FastBookUse | None:
        """Only the current collection's same-capture read; absence stays unknown."""
        if self._state.closed[0]:
            raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
        scope = self.fast_uses.get(None)
        if (
            book is not RiskBook.PAPER
            or scope is None
            or scope[0] is not asyncio.current_task()
            or scope[1] is None
        ):
            return None
        original = scope[1]
        try:
            census = paper_fast_native_census(original.captured, bounds=original.bounds)
            return paper_fast_book_use(
                original.captured.source, census=census, bounds=original.bounds
            )
        except PaperFastUseUnavailableError:
            # An unavailable exact scalar/census is UNKNOWN at this entry-only boundary.
            return None

    def quote(self, key: InstrumentKey) -> MarketQuote | None:
        state = self._state
        if state.closed[0]:
            raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
        parts = state.parts
        return parts.quotes.quote(key)

    def funding(self, key: InstrumentKey) -> FundingSample | None:
        state = self._state
        if state.closed[0]:
            raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
        age = policy_terms_from_settings(state.parts.settings).max_guard_age_ns
        cut = state.funding.capture(max_age_ns=age)
        state.funding.validate(cut, max_age_ns=age)
        row = next((row for row in cut.forecasts if row.key == key), None)
        return (
            None
            if row is None
            else FundingSample(
                symbol=key.symbol,
                venue=key.segment,
                predicted_rate=row.predicted_rate,
                last_rate=row.last_rate,
                as_of_utc_ns=row.utc_ns,
            )
        )

    async def depth(self, key: InstrumentKey) -> DepthSample | None:
        state = self._state
        if state.closed[0]:
            raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
        parts = state.parts
        _context(parts)
        return state.depths.get().get(key)

    def closed_bars(
        self, key: InstrumentKey, timeframe: Timeframe, limit: int
    ) -> tuple[Candle, ...]:
        state = self._state
        if state.closed[0]:
            raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
        parts = state.parts
        _context(parts)
        series = parts.market._series(key.symbol, timeframe)  # noqa: SLF001 -- Bound native candle read.
        return () if series is None or series.key != key else series.closed[-limit:]

    def completeness(self, _key: InstrumentKey, _timeframe: Timeframe) -> SeriesCompleteness | None:
        state = self._state
        if state.closed[0]:
            raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
        parts = state.parts
        _context(parts)
        # Original OwnedSeries currently has no observed time. Do not restamp history.
        return None

    def segments(self, _group: object) -> None:
        state = self._state
        if state.closed[0]:
            raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
        parts = state.parts
        _context(parts)

    def as_of_utc_ns(self) -> None:
        state = self._state
        if state.closed[0]:
            raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
        parts = state.parts
        _context(parts)

    def account(self, _book: RiskBook, _venue: VenueId) -> None:
        raise CollectorUnavailable("PAPER_INPUTS_COMPLETE_NATIVE_ACCOUNT_CUT_REQUIRED")

    def operating(self, venue: VenueId) -> VenueOperatingFacts | None:
        state = self._state
        if state.closed[0]:
            raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
        parts = state.parts
        _context(parts)
        account = next((row for row in state.accounts.get() if row.venue_id is venue), None)
        if account is None:
            return None
        return _paper_local_operating(parts, account)

    def activation(self, _venue: VenueId) -> None:
        state = self._state
        if state.closed[0]:
            raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
        parts = state.parts
        _context(parts)


class _Operating:
    _state: NativePaperInputState

    def __init__(self, parts: NativePaperInputParts) -> None:
        self.parts = parts

    def operating(self) -> OperatingFacts | None:
        state = self._state
        if state.closed[0]:
            raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
        parts = state.parts
        _source, origin, funding = _financial_owner(parts)
        if funding is not state.funding:
            raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_FUNDING_OWNER_REQUIRED")
        store = parts.runtime.require_configuration_store()
        snapshot = store.health_snapshot()
        if (
            snapshot is None
            or snapshot[0] is not parts.clock
            or snapshot[1] is not origin.core
            or snapshot[3] is not parts.runtime._writer  # noqa: SLF001 -- Actual runtime journal Writer.
            or snapshot[4] is None
        ):
            return None
        now = RepositoryClock(state.repository).now_utc_ns()
        if now is None:
            return None
        ai = parts.ai_health.facts()
        return OperatingFacts(
            as_of_utc_ns=now,
            ai_available=ai.ai_available,
            db_ok=_known((snapshot[2][0], snapshot[4][0])),
            audit_ok=_known((snapshot[2][1], snapshot[4][1])),
            malformed_ai_response=ai.malformed_ai_response,
        )

    def global_quality(self) -> GlobalQuality:
        state = self._state
        if state.closed[0]:
            raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
        parts = state.parts
        context = _context(parts)
        verdict = context.source["_hub"].view.global_verdict()
        return GlobalQuality.of(verdict, as_of_utc_ns=_moment(parts, verdict.as_of_mono_ns))


class _Ceilings:
    def __init__(self, parts: NativePaperInputParts) -> None:
        self.parts = parts

    def ceilings(self) -> CeilingView:
        _context(self.parts)
        return self.parts.policy.ceilings

    def guard_snapshot(self, _canary: object, _other: object) -> NoReturn:
        raise GuardUnavailable("native PAPER guard is the original collector's same-cut GR1")


class _RefreshingCollector(RiskCollector):
    _state: NativePaperInputState
    _plan_reads: ContextVar[PlanResourceReadCell | None] | None = None

    async def _capture_native_paper(
        self, book: RiskBook, expected: AdmissionStamp
    ) -> PaperNativeProjection | None:
        state = self._state
        if book is not RiskBook.PAPER:
            return None
        repository = state.repository
        bounds = state.parts.fast_use_bounds
        plan_read = None if self._plan_reads is None else self._plan_reads.get(None)
        maximum = (
            plan_read.max_receipts
            if plan_read is not None
            else None
            if bounds is None
            else bounds.max_journal_entries
        )
        captured = (
            None
            if maximum is None
            else await repository.capture_source_read_async(
                expected,
                max_receipts=maximum,
                deadline_ns=None if plan_read is None else plan_read.deadline_ns,
            )
        )
        if plan_read is not None:
            plan_read.captured = captured
            plan_read.publish()
        source = (
            await repository.capture_source_async(expected) if captured is None else captured.source
        )
        _require(state.repository is repository, "native PAPER collector owner changed")
        current = repository.read(book)
        _require(
            current is not None and current.stamp == expected,
            "native PAPER book moved during source capture",
        )
        scope = state.ports.fast_uses.get(None)
        if scope is not None and scope[0] is asyncio.current_task():
            original = (
                None if bounds is None or captured is None else _FastUseCapture(captured, bounds)
            )
            state.ports.fast_uses.set((scope[0], original))
        projection = native_paper_projection(source)
        _require(
            {row.venue_id for row in projection.accounts} <= set(self._venues),
            "native PAPER source lacks configured venue read ports",
        )
        return projection

    async def _read(
        self,
        book: RiskBook,
        keys: tuple[InstrumentKey, ...],
        accounts: tuple[AccountState | PaperAccountState, ...],
    ) -> _Read:
        state = self._state
        if state.closed[0]:
            raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
        ports = state.ports
        if book is not RiskBook.PAPER or any(
            type(account) is not PaperAccountState for account in accounts
        ):
            raise CollectorUnavailable("PAPER_INPUTS_COMPLETE_NATIVE_ACCOUNT_CUT_REQUIRED")
        account_token = state.accounts.set(cast("tuple[PaperAccountState, ...]", accounts))
        try:
            depth_token = state.depths.set(await ports.refresh(keys))
            try:
                if state.closed[0]:
                    raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
                return await super()._read(book, keys, accounts)
            finally:
                state.depths.reset(depth_token)
        finally:
            state.accounts.reset(account_token)


class NativePaperInputs:
    """A PreviewSource facade whose retained scope covers the entire original collect."""

    def __init__(self, parts: NativePaperInputParts) -> None:
        context = _context(parts)
        repository = parts.runtime.require_started_repository()
        if (
            parts.runtime._settings is not parts.settings  # noqa: SLF001 -- One construction-time configuration join.
            or parts.runtime._open_policy is not parts.policy  # noqa: SLF001
            or parts.quotes._source is not parts.market  # noqa: SLF001
            or type(parts.keys) is not tuple
            or any(type(key) is not InstrumentKey for key in parts.keys)
            or len(parts.keys) != len(set(parts.keys))
            or set(parts.keys) != {row.profile.key for row in parts.policy.instruments}
        ):
            raise CollectorUnavailable("PAPER_INPUTS_SAME_CONFIGURATION_REQUIRED")
        if (
            context.repository_owner is not repository
            or context.source.get("_hub") is not parts.quotes._hub  # noqa: SLF001 -- One public quote graph.
            or context.hub.get("_clock") is not parts.clock
        ):
            raise CollectorUnavailable("PAPER_INPUTS_SAME_NATIVE_GRAPH_REQUIRED")
        self.parts = parts
        self.loop = asyncio.get_running_loop()
        self._closed = False
        pending: dict[asyncio.Future[None], asyncio.Task[object]] = {}
        self._pending = MappingProxyType(pending)
        self.ports = _NativePorts(parts)
        instruments = OwnedInstruments(repository.market_source())
        brackets = SyntheticBrackets(instruments)
        clock = RepositoryClock(repository)
        bound = PaperLeverageBound(
            RiskBook.PAPER, guard=_Ceilings(parts), brackets=brackets, clock=clock
        )
        status = (
            LimitSetStatus.USER_SET
            if any(parts.settings.versions.get(key, 0) != 0 for key in LIMIT_KEYS)
            else LimitSetStatus.REGISTRY_DEFAULT
        )
        configured = repository.paper_configuration(RiskBook.PAPER)
        if type(configured) is not NativePaperConfigurationOwner:
            raise CollectorUnavailable("PAPER_INPUTS_CURRENT_NATIVE_CONFIGURATION_REQUIRED")
        operating = _Operating(parts)
        self.collector = _RefreshingCollector(
            repository,
            venues={
                VenueId.BINANCE: VenueSources(
                    account=self.ports,
                    instruments=instruments,
                    brackets=brackets,
                    fees=configured,
                    candles=self.ports,
                    depth=self.ports,
                    sessions=self.ports,
                    quotes=self.ports,
                    funding=self.ports,
                    status=self.ports,
                )
            },
            operating=operating,
            ai_health=parts.ai_health,
            clock=clock,
            terms=policy_terms_from_settings(parts.settings),
            offline_limits=RiskLimitSet.from_values(parts.settings.values, status=status),
            guards=GuardSources(virtual_leverage={RiskBook.PAPER: bound}),
            stage_a=parts.market.collect_stage_a,
            fast_use=self.ports,
        )
        source, _origin, funding = _financial_owner(parts)
        self._state = NativePaperInputState(
            parts,
            repository,
            self.collector,
            self.ports,
            operating,
            pending,
            self.loop,
            [False],
            source,
            funding,
            self.ports.accounts,
            self.ports.depths,
        )
        self.ports._state = self._state  # noqa: SLF001 -- These private ports share this object's lifetime.
        operating._state = self._state  # noqa: SLF001
        self.collector._state = self._state  # noqa: SLF001
        # SHIM-UNTIL-S17: paper_service (S14) consumes this construction handoff.
        self._construction: NativePaperInputState | None = self._state
        self.risk = RiskEngine(repository, self, release_sha256=risk_release_sha256())
        self._plan_reads: ContextVar[PlanResourceReadCell | None] = ContextVar(
            "paper_plan_resource_read", default=None
        )
        self.collector._plan_reads = self._plan_reads  # noqa: SLF001 -- Same collector-owned cell.

    async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        state = self._state
        if state.closed[0] or asyncio.get_running_loop() is not state.loop:
            raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
        caller = asyncio.current_task()
        if caller is None:
            raise CollectorUnavailable("PAPER_INPUTS_ACTUAL_COLLECT_TASK_REQUIRED")
        pending = state.pending
        scope: asyncio.Future[None] = state.loop.create_future()
        pending[scope] = caller
        fast_token = state.ports.fast_uses.set((caller, None))
        try:
            packet = await state.collector._collect(  # noqa: SLF001 -- Same complete collection.
                intent, expected, offline_guard=None
            )
            observed = self._plan_reads.get(None)
            if observed is not None:
                observed.packet = packet
                observed.publish()
        except (
            BaseException
        ) as error:  # Retain completed original read operands before any observer loses them.
            observed = self._plan_reads.get(None)
            if observed is not None:
                observed.failed(error)
            raise
        else:
            return packet
        finally:
            state.ports.fast_uses.reset(fast_token)
            pending.pop(scope)
            scope.set_result(None)

    def _plan_read_state(self) -> NativePaperInputState:
        state = self._state
        if state.closed[0] or asyncio.get_running_loop() is not state.loop:
            raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
        _context(state.parts)
        return state

    async def plan_feasibility_read(
        self,
        intent: TradeIntent,
        *,
        max_receipts: int,
        deadline_ns: int,
        retain: Callable[[PlanResourceRead], None],
    ) -> PlanResourceRead:
        """Observe the SAME original complete preview, never a second capture/query.

        RiskEngine.feasibility awaits this facade's collect directly. The cell is
        installed before that call; inherited child contexts share its reference,
        so each completed source/packet is retained before any later await/error.
        """
        self._plan_read_state()
        if intent.book is not RiskBook.PAPER:
            raise CollectorUnavailable("PLAN_NATIVE_PAPER_BOOK_REQUIRED")
        cell = PlanResourceReadCell(deadline_ns, max_receipts, retain)
        token = self._plan_reads.set(cell)
        try:
            cell.answer = await self.risk.feasibility(intent)
            return cell.publish()
        except (
            BaseException
        ) as error:  # Original exception/cancellation remains visible with its completed DATA.
            cell.failed(error)
            raise
        finally:
            self._plan_reads.reset(token)

    @staticmethod
    def _plan_read_stamp(state: NativePaperInputState) -> AdmissionStamp:
        before = state.repository.read(RiskBook.PAPER)
        if before is None:
            raise CollectorUnavailable("PLAN_NATIVE_BOOK_UNAVAILABLE")
        return before.stamp

    async def plan_state_read(
        self,
        *,
        max_receipts: int,
        deadline_ns: int,
        retain: Callable[[PlanResourceRead], None],
    ) -> PlanResourceRead:
        """One original native READ for flat, independent of entry market readiness."""
        state = self._plan_read_state()
        caller = asyncio.current_task()
        if caller is None:
            raise CollectorUnavailable("PAPER_INPUTS_ACTUAL_COLLECT_TASK_REQUIRED")
        cell = PlanResourceReadCell(deadline_ns, max_receipts, retain)
        scope: asyncio.Future[None] = state.loop.create_future()
        state.pending[scope] = caller
        try:
            expected = self._plan_read_stamp(state)
            cell.captured = await state.repository.capture_source_read_async(
                expected, max_receipts=max_receipts, deadline_ns=deadline_ns
            )
            return cell.publish()
        except BaseException as error:
            # Native cleanup remains owned; keep completed DATA before propagation.
            cell.failed(error)
            raise
        finally:
            state.pending.pop(scope)
            scope.set_result(None)

    def plan_read_current(self, captured: NativePaperSourceRead) -> bool:
        state = self._plan_read_state()
        return state.repository.source_read_current(captured)

    def plan_now_utc_ns(self) -> int | None:
        state = self._plan_read_state()
        return RepositoryClock(state.repository).now_utc_ns()

    async def quiesce(self) -> None:
        state = self._state
        if asyncio.get_running_loop() is not state.loop:
            raise CollectorUnavailable("PAPER_INPUTS_LOOP_CHANGED")
        state.closed[0] = True
        self._closed = True
        caller = asyncio.current_task()
        pending = state.pending
        if caller in pending.values():
            raise CollectorUnavailable("PAPER_INPUTS_CANNOT_DRAIN_OWN_COLLECT_SCOPE")
        while pending:
            await asyncio.shield(asyncio.gather(*pending))
        # Funding is the existing Source owner's loan, never disposed by this borrower.


def construct_native_paper_inputs(parts: NativePaperInputParts) -> NativePaperInputs:
    return NativePaperInputs(parts)


def require_native_paper_inputs(owner: NativePaperInputs, runtime: object, quotes: object) -> None:
    state = owner._state  # noqa: SLF001 -- The owning preview supplies its lifetime.
    if state.closed[0]:
        raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
    if state.parts.runtime is not runtime or state.parts.quotes is not quotes:
        raise CollectorUnavailable("PAPER_INPUTS_SAME_SERVICE_OWNER_REQUIRED")
