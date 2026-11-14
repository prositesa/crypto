"""Real native PAPER preview inputs owned by the existing service lifetime.

Collection reads one native financial cut through the original RiskCollector.
Public refresh happens only after its original reduction classification. Missing
observations stay unknown; this module neither publishes finance nor grants entry.
"""

from __future__ import annotations

import asyncio
from contextvars import ContextVar
from dataclasses import dataclass
from functools import wraps
from types import FunctionType, MappingProxyType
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
)
from trader.risk.paper_config import NativePaperConfigurationOwner
from trader.risk.paper_leverage import PaperLeverageBound
from trader.risk.paper_prepared import _RuntimeMetadata
from trader.store.repos.paper import _NATIVE_FLAT_PORTS_CANONICAL
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import paper_financial_source, paper_runtime
from trader.sys.service.paper_funding import NativePaperFunding
from trader_domain.clock import NS_PER_MS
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
    from collections.abc import Callable, Coroutine, Mapping
    from typing import Any

    from trader.admin.ctl.market_source import _ContractSourceContext
    from trader.config.settings import Settings
    from trader.risk.inputs import MarketQuote, _Read
    from trader.risk.memory_store import AdmissionStamp
    from trader.risk.native_paper import NativePaperRiskRepository, NativeQuoteInputs
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader_domain.candles import Candle, Timeframe
    from trader_domain.clock import SystemClock
    from trader_domain.guard_wire import CeilingView
    from trader_domain.paper_financial import PaperFinancialPolicy
    from trader_domain.risk_inputs import AccountState, DepthSample, SeriesCompleteness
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


def _runtime_call(runtime: NativePaperRuntime, name: str) -> object:
    metadata = vars(paper_runtime)["_NATIVE_PAPER_PREPARATION_METADATA"]
    _RuntimeMetadata.check(metadata)
    if type(runtime) is not metadata.runtime.cls:
        raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_RUNTIME_REQUIRED")
    fields = metadata.storage.__get__(runtime, metadata.runtime.cls)
    fn = dict(metadata.runtime.slots).get(name)
    if type(fn) is not FunctionType or name in fields:
        raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_RUNTIME_REQUIRED")
    return cast("object", fn(runtime))


def _quote_operation(parts: NativePaperInputParts, name: str) -> FunctionType:
    ports = vars(paper_financial_source)["_NATIVE_FLAT_SOURCE_PORTS"]
    _NATIVE_FLAT_PORTS_CANONICAL(ports)
    roles = tuple.__getitem__(ports, 4)
    for label, fn, code, home, bound in roles:
        kind = tuple.__getitem__(ports, 0)
        if (
            type(fn) is not FunctionType
            or fn.__code__ is not code
            or fn.__globals__ is not home
            or (vars(kind).get(label) if bound else home.get(label)) is not fn
        ):
            raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_SOURCE_REQUIRED")
    selector = next(fn for label, fn, *_ in roles if label == "_native_quote_operation")
    gateway = selector("_native_market_quote_operation")
    repository = _runtime_call(parts.runtime, "require_started_repository")
    return cast("FunctionType", gateway(repository, parts.quotes, name))


def _context(parts: NativePaperInputParts) -> _ContractSourceContext:
    _quote_operation(parts, "quote")
    metadata = vars(paper_runtime)["_NATIVE_PAPER_PREPARATION_METADATA"]
    _RuntimeMetadata.check(metadata)
    raw = metadata.storage.__get__(parts.runtime, metadata.runtime.cls)
    if (
        raw.get("_settings") is not parts.settings
        or raw.get("_open_policy") is not parts.policy
        or object.__getattribute__(parts.quotes, "_source") is not parts.market
        or type(parts.keys) is not tuple
        or any(type(key) is not InstrumentKey for key in parts.keys)
        or len(parts.keys) != len(set(parts.keys))
        or set(parts.keys) != {row.profile.key for row in parts.policy.instruments}
    ):
        raise CollectorUnavailable("PAPER_INPUTS_SAME_CONFIGURATION_REQUIRED")
    fn, code, home = vars(market_source)["_CONTRACT_SOURCE_CONTEXT_ROLE"]
    if (
        vars(market_source).get("_CONTRACT_SOURCE_CONTEXT") is not fn
        or fn.__code__ is not code
        or fn.__globals__ is not home
    ):
        raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_SOURCE_REQUIRED")
    context = fn(parts.market)
    if (
        context is None
        or context.repository_owner
        is not _runtime_call(parts.runtime, "require_started_repository")
        or context.source.get("_hub") is not object.__getattribute__(parts.quotes, "_hub")
        or context.hub.get("_clock") is not parts.clock
        or not context.current()
    ):
        raise CollectorUnavailable("PAPER_INPUTS_SAME_NATIVE_GRAPH_REQUIRED")
    return cast("_ContractSourceContext", context)


def _moment(parts: NativePaperInputParts, observed_mono_ns: int) -> int:
    repository = cast(
        "NativePaperRiskRepository", _runtime_call(parts.runtime, "require_started_repository")
    )
    now = RepositoryClock(repository).now_utc_ns()
    age = parts.clock.monotonic_ns() - observed_mono_ns
    if now is None or age < 0 or age > now:
        raise CollectorUnavailable("PAPER_INPUTS_OWNED_OBSERVATION_TIME_REQUIRED")
    return now - age


def _known(values: tuple[bool | None, ...]) -> bool | None:
    return False if False in values else True if all(value is True for value in values) else None


class _NativePorts:
    def __init__(self, parts: NativePaperInputParts) -> None:
        self.parts = parts
        self.accounts: ContextVar[tuple[PaperAccountState, ...]] = ContextVar(
            "paper_input_accounts"
        )
        self.funding_owners = {key: NativePaperFunding(parts.market, (key,)) for key in parts.keys}
        self.depths: ContextVar[Mapping[InstrumentKey, DepthSample | None]] = ContextVar(
            "paper_input_depths"
        )

    async def refresh(
        self, keys: tuple[InstrumentKey, ...]
    ) -> Mapping[InstrumentKey, DepthSample | None]:
        parts = self.parts
        _context(parts)
        if type(keys) is not tuple or any(
            type(key) is not InstrumentKey or key not in self.funding_owners for key in keys
        ):
            raise CollectorUnavailable("PAPER_INPUTS_UNREGISTERED_BOOK_KEY")
        deadline = parts.clock.monotonic_ns() + parts.settings.get(EXEC_REPORT_WAIT_MS) * NS_PER_MS
        terms = policy_terms_from_settings(parts.settings)
        repository = cast(
            "NativePaperRiskRepository", _runtime_call(parts.runtime, "require_started_repository")
        )
        instruments = OwnedInstruments(repository.market_source())
        depths: dict[InstrumentKey, DepthSample | None] = {}
        for key in keys:
            await _quote_operation(parts, "refresh")(parts.quotes, key)
            _context(parts)
            await self.funding_owners[key].refresh(
                key, deadline_ns=deadline, max_age_ns=terms.max_guard_age_ns
            )
            context = _context(parts)
            hub = context.source["_hub"]
            reading = await hub.depth_snapshot(key.symbol, _DEPTH_LIMIT)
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
        return cast(
            "MarketQuote | None", _quote_operation(self.parts, "quote")(self.parts.quotes, key)
        )

    def funding(self, key: InstrumentKey) -> FundingSample | None:
        _context(self.parts)
        owner = self.funding_owners.get(key)
        if owner is None:
            return None
        age = policy_terms_from_settings(self.parts.settings).max_guard_age_ns
        cut = owner.capture(max_age_ns=age)
        owner.validate(cut, max_age_ns=age)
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
        _context(self.parts)
        return self.depths.get().get(key)

    def closed_bars(
        self, key: InstrumentKey, timeframe: Timeframe, limit: int
    ) -> tuple[Candle, ...]:
        _context(self.parts)
        series = vars(market_source)["_STAGE_A_SERIES_NATIVE"](
            self.parts.market, key.symbol, timeframe
        )
        return () if series is None or series.key != key else series.closed[-limit:]

    def completeness(self, _key: InstrumentKey, _timeframe: Timeframe) -> SeriesCompleteness | None:
        _context(self.parts)
        # Original OwnedSeries currently has no observed time. Do not restamp history.
        return None

    def segments(self, _group: object) -> None:
        _context(self.parts)

    def as_of_utc_ns(self) -> None:
        _context(self.parts)

    def account(self, _book: RiskBook, _venue: VenueId) -> None:
        raise CollectorUnavailable("PAPER_INPUTS_COMPLETE_NATIVE_ACCOUNT_CUT_REQUIRED")

    def operating(self, venue: VenueId) -> VenueOperatingFacts | None:
        _context(self.parts)
        account = next((row for row in self.accounts.get() if row.venue_id is venue), None)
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
            clock_usable=RepositoryClock(
                cast(
                    "NativePaperRiskRepository",
                    _runtime_call(self.parts.runtime, "require_started_repository"),
                )
            ).now_utc_ns()
            is not None,
            withdrawal_permission_detected=None,
            live_lock_passed=None,
        )

    def activation(self, _venue: VenueId) -> None:
        _context(self.parts)


class _Operating:
    def __init__(self, parts: NativePaperInputParts) -> None:
        self.parts = parts

    def operating(self) -> OperatingFacts | None:
        context = _context(self.parts)
        store = _runtime_call(self.parts.runtime, "require_configuration_store")
        if type(store) is not ExecutionStoreRuntime:
            return None
        snapshot = ExecutionStoreRuntime.health_snapshot(store)
        metadata = vars(paper_runtime)["_NATIVE_PAPER_PREPARATION_METADATA"]
        _RuntimeMetadata.check(metadata)
        raw = metadata.storage.__get__(self.parts.runtime, metadata.runtime.cls)
        if (
            snapshot is None
            or snapshot[0] is not self.parts.clock
            or snapshot[3] is not raw.get("_writer")
            or snapshot[4] is None
            or context.repository_owner is not raw.get("repository")
        ):
            return None
        now = RepositoryClock(
            cast("NativePaperRiskRepository", context.repository_owner)
        ).now_utc_ns()
        return (
            None
            if now is None
            else OperatingFacts(
                as_of_utc_ns=now,
                ai_available=None,
                db_ok=_known((snapshot[2][0], snapshot[4][0])),
                audit_ok=_known((snapshot[2][1], snapshot[4][1])),
                malformed_ai_response=None,
            )
        )

    def global_quality(self) -> GlobalQuality:
        context = _context(self.parts)
        verdict = context.source["_hub"].view.global_verdict()
        return GlobalQuality.of(verdict, as_of_utc_ns=_moment(self.parts, verdict.as_of_mono_ns))


class _Ceilings:
    def __init__(self, parts: NativePaperInputParts) -> None:
        self.parts = parts

    def ceilings(self) -> CeilingView:
        _context(self.parts)
        return self.parts.policy.ceilings

    def guard_snapshot(self, _canary: object, _other: object) -> NoReturn:
        raise GuardUnavailable("native PAPER guard is the original collector's same-cut GR1")


_ORIGINAL_READ = vars(RiskCollector)["_read"]
_ORIGINAL_COLLECT = vars(RiskCollector)["_collect"]


class _RefreshingCollector(RiskCollector):
    async def _read(
        self,
        book: RiskBook,
        keys: tuple[InstrumentKey, ...],
        accounts: tuple[AccountState | PaperAccountState, ...],
    ) -> _Read:
        _check_definition()
        ports = cast("_NativePorts", self._venues[VenueId.BINANCE].quotes)
        if book is not RiskBook.PAPER or any(
            type(account) is not PaperAccountState for account in accounts
        ):
            raise CollectorUnavailable("PAPER_INPUTS_COMPLETE_NATIVE_ACCOUNT_CUT_REQUIRED")
        account_token = ports.accounts.set(cast("tuple[PaperAccountState, ...]", accounts))
        try:
            depth_token = ports.depths.set(await ports.refresh(keys))
            try:
                _check_definition()
                return cast("_Read", await _ORIGINAL_READ(self, book, keys, accounts))
            finally:
                ports.depths.reset(depth_token)
        finally:
            ports.accounts.reset(account_token)


def _preserve_native_collection(
    operation: Callable[
        [NativePaperInputs, TradeIntent, AdmissionStamp], Coroutine[Any, Any, PreviewPacket]
    ],
) -> Callable[[NativePaperInputs, TradeIntent, AdmissionStamp], Coroutine[Any, Any, PreviewPacket]]:
    """Authenticate only this scope and the original collector before classification.

    Entry-only ports are checked by _read after the original reduction branch.
    Their unavailability or replacement cannot close an existing reduction.
    """
    original = _ORIGINAL_COLLECT
    collector_kind, collector_base = _RefreshingCollector, RiskCollector
    collector_mro = collector_kind.__mro__
    storage = vars(collector_base)["__dict__"]
    absent = object()
    mandatory = ("_capture_native_paper", "_reduction_moment")
    dispatcher = vars(collector_kind)["_read"]
    core_slots = tuple(
        (kind, name, vars(kind).get(name, absent))
        for kind in (collector_kind, collector_base)
        for name in (*mandatory, "_read", "__getattribute__", "__getattr__")
    )
    home = original.__globals__
    core_bindings = tuple(
        (home, name, home[name])
        for name in ("classify_effect", "_inputs", "reservation_views", "_require", "venue_of")
    )
    functions = (
        original,
        operation,
        dispatcher,
        *(vars(collector_base)[name] for name in mandatory),
        *(fn for _, _, fn in core_bindings),
    )
    if any(type(fn) is not FunctionType for fn in functions):
        raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_COLLECT_REQUIRED")
    roles = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in functions
    )
    # Borrow the Runtime producer's already-issued storage metadata at defining
    # completion. No nominated callback or entry graph is read before classify.
    runtime_metadata = vars(paper_runtime)["_NATIVE_PAPER_PREPARATION_METADATA"]
    _RuntimeMetadata.check(runtime_metadata)
    runtime_kind, runtime_storage = runtime_metadata.runtime.cls, runtime_metadata.storage
    namespace = globals()

    @wraps(operation)
    async def collect(
        owner: NativePaperInputs, intent: TradeIntent, expected: AdmissionStamp
    ) -> PreviewPacket:
        if (
            type(owner) is not NativePaperInputs
            or namespace.get("_ORIGINAL_COLLECT") is not original
            or any(scope.get(name) is not fn for scope, name, fn in core_bindings)
            or any(vars(kind).get(name, absent) is not value for kind, name, value in core_slots)
            or any(
                fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                for fn, code, home, cells, values, defaults, keywords in roles
            )
        ):
            raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_COLLECT_REQUIRED")
        collector = object.__getattribute__(owner, "collector")
        parts = object.__getattribute__(owner, "parts")
        if type(collector) is not collector_kind or collector_kind.__mro__ != collector_mro:
            raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_COLLECT_REQUIRED")
        fields = storage.__get__(collector, collector_base)
        if (
            vars(paper_runtime).get("_NATIVE_PAPER_PREPARATION_METADATA") is not runtime_metadata
            or vars(paper_runtime).get("NativePaperRuntime") is not runtime_kind
            or type(parts.runtime) is not runtime_kind
            or vars(runtime_kind).get("__dict__") is not runtime_storage
        ):
            raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_COLLECT_REQUIRED")
        runtime_fields = runtime_storage.__get__(parts.runtime, runtime_kind)
        if (
            any(name in fields for name in (*mandatory, "_read"))
            or type(fields.get("_venues")) is not MappingProxyType
            or fields.get("_native_paper_reader") is not None
            or fields.get("_repository") is not runtime_fields.get("repository")
            or fields.get("_repository") is not runtime_fields.get("_startup_result")
        ):
            raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_COLLECT_REQUIRED")
        return cast("PreviewPacket", await operation(owner, intent, expected))

    return collect


class NativePaperInputs:
    """A PreviewSource facade whose retained scope covers the entire original collect."""

    def __init__(self, parts: NativePaperInputParts) -> None:
        _check_definition()
        if type(parts) is not NativePaperInputParts:
            raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_PARTS_REQUIRED")
        _context(parts)
        self.parts = parts
        self.loop = asyncio.get_running_loop()
        self._closed = False
        self._pending: dict[asyncio.Future[None], asyncio.Task[object]] = {}
        repository = cast(
            "NativePaperRiskRepository", _runtime_call(parts.runtime, "require_started_repository")
        )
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
            operating=_Operating(parts),
            clock=clock,
            terms=policy_terms_from_settings(parts.settings),
            offline_limits=RiskLimitSet.from_values(parts.settings.values, status=status),
            guards=GuardSources(virtual_leverage={RiskBook.PAPER: bound}),
            stage_a=parts.market.collect_stage_a,
        )
        self.risk = RiskEngine(repository, self, release_sha256=risk_release_sha256())

    @_preserve_native_collection
    async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        if self._closed or asyncio.get_running_loop() is not self.loop:
            raise CollectorUnavailable("PAPER_INPUTS_LIFETIME_ENDED")
        caller = asyncio.current_task()
        if caller is None:
            raise CollectorUnavailable("PAPER_INPUTS_ACTUAL_COLLECT_TASK_REQUIRED")
        scope: asyncio.Future[None] = self.loop.create_future()
        self._pending[scope] = caller
        try:
            return cast(
                "PreviewPacket",
                await _ORIGINAL_COLLECT(self.collector, intent, expected, offline_guard=None),
            )
        finally:
            self._pending.pop(scope)
            scope.set_result(None)

    async def quiesce(self) -> None:
        _check_definition()
        if asyncio.get_running_loop() is not self.loop:
            raise CollectorUnavailable("PAPER_INPUTS_LOOP_CHANGED")
        self._closed = True
        caller = asyncio.current_task()
        if caller in self._pending.values():
            raise CollectorUnavailable("PAPER_INPUTS_CANNOT_DRAIN_OWN_COLLECT_SCOPE")
        while self._pending:
            await asyncio.shield(asyncio.gather(*self._pending))
        for owner in self.ports.funding_owners.values():
            owner.close()


def construct_native_paper_inputs(parts: NativePaperInputParts) -> NativePaperInputs:
    _check_definition()
    if type(parts) is not NativePaperInputParts:
        raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_PARTS_REQUIRED")
    return NativePaperInputs(parts)


def require_native_paper_inputs(owner: NativePaperInputs, runtime: object, quotes: object) -> None:
    _check_definition()
    if (
        type(owner) is not NativePaperInputs
        or owner.parts.runtime is not runtime
        or owner.parts.quotes is not quotes
    ):
        raise CollectorUnavailable("PAPER_INPUTS_SAME_SERVICE_OWNER_REQUIRED")
    _runtime_call(owner.parts.runtime, "require_started_repository")


def _complete_inputs_definition() -> Callable[[], None]:
    """Finite defining metadata of these new callbacks, never an authority registry."""
    namespace = globals()
    classes = (
        NativePaperInputParts,
        _NativePorts,
        _Operating,
        _Ceilings,
        _RefreshingCollector,
        NativePaperInputs,
    )
    class_bindings = tuple((kind.__name__, kind) for kind in classes)
    layouts = tuple((kind, kind.__mro__, tuple(vars(kind).items())) for kind in classes)
    functions = tuple(
        (name, fn)
        for name, fn in tuple(namespace.items())
        if type(fn) is FunctionType
        and (fn.__globals__ is namespace or name in ("_ORIGINAL_READ", "_ORIGINAL_COLLECT"))
    )
    roles = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in (
            *(fn for _, fn in functions),
            *(fn for kind in classes for fn in vars(kind).values() if type(fn) is FunctionType),
        )
    )

    def current() -> None:
        if (
            namespace.get("_check_definition") is not current
            or any(namespace.get(name) is not fn for name, fn in functions)
            or any(namespace.get(name) is not kind for name, kind in class_bindings)
            or any(
                kind.__mro__ != mro
                or len(vars(kind)) != len(slots)
                or any(vars(kind).get(name) is not value for name, value in slots)
                for kind, mro, slots in layouts
            )
            or any(
                fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
                for fn, code, home, cells, values, defaults, keywords in roles
            )
        ):
            raise CollectorUnavailable("PAPER_INPUTS_ORIGINAL_DEFINITION_REQUIRED")

    return current


_check_definition = _complete_inputs_definition()
