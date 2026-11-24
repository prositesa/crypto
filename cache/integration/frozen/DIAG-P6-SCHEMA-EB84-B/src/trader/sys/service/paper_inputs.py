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
from trader_domain.ai_health import AiHealthPort, UnknownAiHealth
from trader_domain.clock import NS_PER_MS
from trader_domain.paper_financial import native_paper_projection
from trader_domain.risk_inputs import (
    DEPTH_BAND_FRACTION,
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
    from collections.abc import Mapping

    from trader.admin.ctl.market_source import _ContractSourceContext
    from trader.config.settings import Settings
    from trader.risk.inputs import MarketQuote, _Read
    from trader.risk.memory_store import AdmissionStamp
    from trader.risk.native_paper import NativePaperRiskRepository, NativeQuoteInputs
    from trader.sys.service.paper_financial_source import NativePaperFinancialSource, _SourceOrigin
    from trader.sys.service.paper_funding import NativePaperFunding
    from trader.sys.service.paper_runtime import NativePaperRuntime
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
            reading = await context.source["_hub"].depth_snapshot(key.symbol, _DEPTH_LIMIT)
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
        return VenueOperatingFacts(
            as_of_utc_ns=account.as_of_utc_ns,
            venue_id=venue,
            network_down=None,
            exchange_degraded=None,
            exchange_inconsistent=None,
            reconciliation=ReconciliationStatus.CLEAN if account.reconciled is True else None,
            unknown_position_symbols=(),
            clock_usable=RepositoryClock(parts.runtime.require_started_repository()).now_utc_ns()
            is not None,
            withdrawal_permission_detected=None,
            live_lock_passed=None,
        )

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

    async def _capture_native_paper(
        self, book: RiskBook, expected: AdmissionStamp
    ) -> PaperNativeProjection | None:
        state = self._state
        if book is not RiskBook.PAPER:
            return None
        repository = state.repository
        source = await repository.capture_source_async(expected)
        _require(state.repository is repository, "native PAPER collector owner changed")
        current = repository.read(book)
        _require(
            current is not None and current.stamp == expected,
            "native PAPER book moved during source capture",
        )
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
        try:
            return await state.collector._collect(  # noqa: SLF001 -- Preserve the registered collection scope through the complete read.
                intent, expected, offline_guard=None
            )
        finally:
            pending.pop(scope)
            scope.set_result(None)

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
