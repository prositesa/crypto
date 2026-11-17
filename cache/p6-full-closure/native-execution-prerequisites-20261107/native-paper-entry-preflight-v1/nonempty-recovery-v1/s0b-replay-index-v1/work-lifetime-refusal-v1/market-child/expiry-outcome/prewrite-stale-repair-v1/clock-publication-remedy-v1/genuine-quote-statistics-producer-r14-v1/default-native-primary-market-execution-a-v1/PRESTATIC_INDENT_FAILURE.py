"""The service-owned, keyless PAPER primary and paired MARKET lifetime.

Construction links original actors only. ``start`` opens the SAME native Hub;
all financial observations use the original Source writer, outside collection.
"""

from __future__ import annotations

import asyncio
import weakref
from collections.abc import Callable, Coroutine
from types import FunctionType
from typing import TYPE_CHECKING

from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.admin.ctl.paper_clock_binding import native_paper_market_bundle_values
from trader.config.keys import EXEC_REPORT_WAIT_MS, REGISTERED_KEYS
from trader.execution.engine import ExecEngine, ExecTiming
from trader.execution.intake import IntentIntake, OccupiedInstruments
from trader.marketdata.events import EventSubscription, MarketEventKind
from trader.marketdata.feeds import FeedClosedError, FeedPolicy
from trader.marketdata.session import MarketHub
from trader.risk.memory_store import InvalidCommit
from trader.risk.paper_prepared import _surface
from trader.sys.power.boot import read_boot_id
from trader.sys.service import paper_inputs
from trader.sys.service.paper_contract_prices import NativePaperContractPrices
from trader.sys.service.paper_entry import NativePaperEntryAdmission
from trader.sys.service.paper_entry_publication import NativePaperEntryPublication
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialSource,
    NativePaperFinancialUnavailableError,
)
from trader.sys.service.paper_order_records import NativePaperOrderRecords
from trader.sys.service.paper_plans import NativePaperPlans
from trader.sys.service.paper_settings import NativePaperSettings
from trader.sys.service.paper_inputs import NativePaperInputs
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import ENTRY_ACTIONS, IntentOrigin, RiskBook, TradeIntent
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Awaitable

    from trader.config.settings import Settings
    from trader.risk.engine import RiskEngine
    from trader.execution.engine import ExecutionReport
    from trader.execution.intake import IntakeResult
    from trader.execution.settings_writes import SettingsOutcome
    from trader.sys.service.paper_clock import NativePaperClockBundle
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader_domain.paper_ports import PaperSaved


_ISSUED: weakref.WeakKeyDictionary[NativePaperExecution, tuple[weakref.ReferenceType[object], ...]] = weakref.WeakKeyDictionary()


class NativePaperExecutionUnavailable(InvalidCommit):
    """Original ownership or actual public inputs do not permit this operation."""


def _registered(settings: Settings, name: str) -> int:
    rows = tuple(key for key in REGISTERED_KEYS if key.name == name)
    if len(rows) != 1:
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_REGISTERED_KEY_REQUIRED")
    value = settings.get(rows[0])
    if type(value) is not int or value <= 0:
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_REGISTERED_WAIT_REQUIRED")
    return value


class _UnavailableLegacySettlement:
    def acknowledge(self, *_arguments: object) -> None:
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_NATIVE_SETTLEMENT_REQUIRED")

    def outcome(self, *_arguments: object) -> None:
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_NATIVE_SETTLEMENT_REQUIRED")


class _NativeUncertainty:
    def __init__(self, bundle: NativePaperClockBundle) -> None:
        self._bundle = bundle

    def uncertainty_ns(self) -> int | None:
        _execution_metadata()
        values = native_paper_market_bundle_values(self._bundle)
        if values["_clock"] is None:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_NATIVE_CLOCK_REQUIRED")
        estimate = self._bundle.exchange_time.estimate()
        return estimate.uncertainty_ns if estimate.usable_for_signing else None


class _NativeOccupancy:
    def __init__(self, records: NativePaperOrderRecords) -> None:
        self._records = records

    def occupied(self, _intent: TradeIntent) -> OccupiedInstruments:
        _execution_metadata()
        owners = {}
        for key in self._records.load_keys():
            row = self._records.record(key)
            if row is None:
                raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_RECORD_REQUIRED")
            previous = owners.get(row.instrument)
            origin = IntentOrigin(row.origin.value)
            if previous is not None and previous is not origin:
                raise NativePaperExecutionUnavailable("PAPER_EXECUTION_OCCUPANCY_CONFLICT")
            owners[row.instrument] = origin
        return OccupiedInstruments(owners)


def _task_finished(task: asyncio.Task[object]) -> None:
    if not task.cancelled():
        task.exception()


class NativePaperExecution:
    """One actual service's actors, admission queue and original MARKET worker.

    The owner supplies no Risk or venue substitutes and never changes deadlines.
    Calls remain retained after their observer leaves; ``close`` joins them before
    their Source, Hub, clock or Store may be disposed.
    """

    def __init__(
        self,
        runtime: NativePaperRuntime,
        preview: NativePaperInputs,
        bundle: NativePaperClockBundle,
        financial: NativePaperFinancialSource,
        hub: MarketHub,
    ) -> None:
        _execution_metadata()
        if type(self) is not NativePaperExecution:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_OWNER_REQUIRED")
        _require_object(preview, NativePaperInputs)
        _require_object(financial, NativePaperFinancialSource)
        _require_object(hub, MarketHub)
        parts = preview.parts
        paper_inputs.require_native_paper_inputs(preview, runtime, parts.quotes)
        source, origin, _funding, _methods = paper_inputs._financial_owner(parts)
        if source is not financial or parts.runtime is not runtime:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_SAME_SOURCE_REQUIRED")
        values = native_paper_market_bundle_values(bundle)
        if (
            values["_runtime"] is not runtime
            or values["_repository"] is not preview.risk._repository
            or values["_clock"] is not parts.clock
            or parts.market._hub_required() is not hub
            or parts.market._bundle is not bundle
        ):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_SAME_MARKET_REQUIRED")
        self._runtime, self._preview = runtime, preview
        self._bundle, self._financial, self._hub = bundle, financial, hub
        self._parts, self._origin = parts, origin
        self._repository = preview.risk._repository
        self._loop = asyncio.get_running_loop()
        self._clock = parts.clock
        self._keys = parts.keys
        self._wait_ns = _registered(parts.settings, EXEC_REPORT_WAIT_MS.name) * NS_PER_MS
        self._lock = asyncio.Lock()
        self._wake = asyncio.Event()
        self._subscription: EventSubscription | None = None
        self._startup: asyncio.Task[None] | None = None
        self._events: asyncio.Task[None] | None = None
        self._market: asyncio.Task[None] | None = None
        self._closing: asyncio.Task[None] | None = None
        self._requests: set[asyncio.Task[object]] = set()
        self._dirty = 0
        self._observed_dirty = -1
        self._last_error: BaseException | None = None
        self._last_market: PaperSaved | None = None
        self._started = False
        self._closed = False
        self._bound = False
        self._intake = IntentIntake(preview.risk)
        self._plans = NativePaperPlans(
            runtime=runtime,
            financial=financial,
            clock_bundle=bundle,
            market=parts.market,
            intake=self._intake,
            scope=VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M),
        )
        publication = NativePaperEntryPublication(runtime=runtime, risk=preview.risk, plans=self._plans)
        self._admission = NativePaperEntryAdmission(
            runtime=runtime, risk=preview.risk, publication=publication
        )
        self._records = NativePaperOrderRecords(runtime, self._admission)
        self._prices = NativePaperContractPrices(parts.market, clock_bundle=bundle)
        refusal = _UnavailableLegacySettlement()
        timing = ExecTiming(
            recv_window_write_ms=_registered(parts.settings, "exec.recv_window_write_ms"),
            acceptance_margin_ms=_registered(parts.settings, "exec.acceptance_margin_ms"),
            gate_write_timeout_ms=_registered(parts.settings, "exec.gate.write_timeout_ms"),
            max_clock_uncertainty_ms=bundle.service.policy.max_uncertainty_ms,
        )
        self._engine = ExecEngine(
            clock=parts.clock,
            journal=self._records,
            writes=self._plans._owned().venue,
            rows=WRITE_TABLE,
            admission=self._admission,
            plans=self._plans,
            uncertainty=_NativeUncertainty(bundle),
            orders=self._records,
            oms=refusal,
            outcomes=refusal,
            occupancy=_NativeOccupancy(self._records),
            intake=self._intake,
            timing=timing,
            boot_id=read_boot_id(),
            settlement=self._records,
        )
        self._engine.bind_order_machine(self._records)
        self._records.bind_engine(self._engine)
        self._settings = NativePaperSettings(runtime=runtime, records=self._records, plans=self._plans)
        financial.bind_entry(self._records, self._plans, self._prices)
        self._bound = True
        _ISSUED[self] = tuple(
            weakref.ref(value)
            for value in (runtime, preview, bundle, financial, hub, self._plans, self._records,
                          self._engine, self._settings, self._prices, self._intake, self._admission)
        )

    def _current(self, *, retiring: bool = False) -> None:
        if type(self) is not NativePaperExecution or asyncio.get_running_loop() is not self._loop:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_LOOP_REQUIRED")
        expected = _ISSUED.get(self)
        values = (self._runtime, self._preview, self._bundle, self._financial, self._hub,
                  self._plans, self._records, self._engine, self._settings, self._prices,
                  self._intake, self._admission)
        if expected is None or len(expected) != len(values) or any(
            reference() is not value for reference, value in zip(expected, values, strict=True)
        ):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_UNISSUED_OWNER")
        if self._closed and not retiring:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_CLOSED")
        parts = self._parts
        _require_object(self._financial, NativePaperFinancialSource)
        _require_object(self._hub, MarketHub)
        _require_object(self._preview, NativePaperInputs)
        paper_inputs.require_native_paper_inputs(self._preview, self._runtime, parts.quotes)
        if (
            self._preview.parts is not parts
            or self._preview.risk._repository is not self._repository
            or self._preview.risk._source is not self._preview
            or parts.market._hub_required() is not self._hub
            or parts.clock is not self._clock
            or parts.keys is not self._keys
            or self._intake._risk_gate is not self._preview.risk
        ):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_GRAPH_CHANGED")
        source, origin, _funding, _methods = paper_inputs._financial_owner(parts)
        if source is not self._financial or origin is not self._origin:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_SOURCE_CHANGED")
        native_paper_market_bundle_values(self._bundle)

    async def start(self) -> None:
        _owner_current(self)
        if self._startup is None:
            self._startup = self._loop.create_task(self._start())
            self._startup.add_done_callback(_task_finished)
        await asyncio.shield(self._startup)
        _owner_current(self)

    async def _start(self) -> None:
        _owner_current(self)
        await self._hub.start()
        _owner_current(self)
        ready = await self._hub.wait_until_ready(self._wait_ns / 1_000_000_000)
        _owner_current(self)
        if not ready.ready:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_NATIVE_HUB_UNAVAILABLE")
        result = self._hub.watch(tuple(key.symbol for key in self._keys))
        if (
            result.unknown
            or result.not_trading
            or result.over_limit
            or set((*result.added, *result.already)) != {key.symbol for key in self._keys}
        ):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ALL_SELECTED_KEYS_REQUIRED")
        kinds = tuple(MarketEventKind)
        self._subscription = self._hub.subscribe_events(
            kinds, None, len(self._keys) * 4 + 3, FeedPolicy.CONFLATE_BY_KEY
        )
        self._events = self._loop.create_task(self._read_events())
        self._events.add_done_callback(_task_finished)
        # Watching may require history/BOOK catch-up; actual observation failure
        # is retained. No readiness flag or retry can replace the native result.
        _owner_current(self)
        self._started = True
        self._market = self._loop.create_task(self._market_events())
        self._market.add_done_callback(_task_finished)
        self._dirty += 1
        self._wake.set()

    async def _read_events(self) -> None:
        subscription = self._subscription
        if subscription is None:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_EVENT_SUBSCRIPTION_REQUIRED")
        while not self._closed:
            try:
                await subscription.get()
            except FeedClosedError:
                if not self._closed:
                    self._last_error = NativePaperExecutionUnavailable("PAPER_EXECUTION_FEED_CLOSED")
                    self._wake.set()
                return
            _owner_current(self)
            counters = subscription.counters
            if counters.dropped or counters.rejected:
                self._last_error = NativePaperExecutionUnavailable("PAPER_EXECUTION_EVENT_LOSS")
            self._dirty += 1
            if self._last_error is not None and type(self._last_error) in (
                NativePaperFinancialUnavailableError, TimeoutError
            ):
                self._last_error = None
            self._wake.set()

    async def _market_events(self) -> None:
        while not self._closed:
            await self._wake.wait()
            self._wake.clear()
            if self._closed:
                return
            async with self._lock:
                _owner_current(self)
                if self._last_error is not None:
                    continue
                if self._dirty == self._observed_dirty:
                    continue
                try:
                    await self._observe_market(self._clock.monotonic_ns() + self._wait_ns)
                except (NativePaperFinancialUnavailableError, TimeoutError) as error:
                    self._last_error = error
                except BaseException as error:
                    self._last_error = error
                    raise

    async def _observe_market(self, deadline_ns: int) -> None:
        _owner_current(self, retiring=self._closed)
        dirty = self._dirty
        snapshot = self._repository.machine_snapshot()
        if not snapshot.orders and not snapshot.dispatches and not snapshot.dispatch_states:
            result = await self._financial.observe_flat_market(self._runtime, deadline_ns=deadline_ns)
        else:
            result = await self._financial.refresh_market(self._runtime, deadline_ns=deadline_ns)
        _owner_current(self, retiring=self._closed)
        self._last_market = result
        self._observed_dirty = dirty
        self._last_error = None

    def _admit(self, intent: TradeIntent, deadline_ns: int) -> None:
        _owner_current(self)
        if (
            not self._started
            or type(intent) is not TradeIntent
            or intent.book is not RiskBook.PAPER
            or intent.origin is not IntentOrigin.MANUAL
            or intent.instrument_key not in self._keys
            or type(deadline_ns) is not int
            or deadline_ns <= self._clock.monotonic_ns()
        ):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_MANUAL_REQUEST_REQUIRED")
        subscription = self._subscription
        if subscription is None or subscription.closed:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_PUBLIC_OBSERVATION_UNAVAILABLE")

    async def _retain[T](self, operation: Coroutine[object, object, T]) -> T:
        task = self._loop.create_task(operation)
        self._requests.add(task)
        task.add_done_callback(_task_finished)
        task.add_done_callback(self._requests.discard)
        try:
            return await asyncio.shield(task)
        finally:
            if task.done():
                self._requests.discard(task)

    async def submit(self, intent: TradeIntent, *, deadline_ns: int) -> ExecutionReport:
        _owner_current(self)
        NativePaperExecution._admit(self, intent, deadline_ns)
        if intent.action not in ENTRY_ACTIONS:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ENTRY_REQUIRED")
        return await self._retain(self._submit(intent, deadline_ns))

    async def _submit(self, intent: TradeIntent, deadline_ns: int) -> ExecutionReport:
        async with self._lock:
            _owner_current(self)
        NativePaperExecution._admit(self, intent, deadline_ns)
            await self._observe_market(deadline_ns)
            _owner_current(self)
        NativePaperExecution._admit(self, intent, deadline_ns)
            return await self._engine.submit(intent, deadline_ns=deadline_ns)

    async def evaluate(self, intent: TradeIntent, *, deadline_ns: int) -> IntakeResult:
        _owner_current(self)
        NativePaperExecution._admit(self, intent, deadline_ns)
        return await self._retain(self._evaluate(intent, deadline_ns))

    async def _evaluate(self, intent: TradeIntent, deadline_ns: int) -> IntakeResult:
        async with self._lock:
            _owner_current(self)
        NativePaperExecution._admit(self, intent, deadline_ns)
            await self._observe_market(deadline_ns)
            _owner_current(self)
        NativePaperExecution._admit(self, intent, deadline_ns)
            return await self._intake.evaluate(intent, self._engine._occupancy.occupied(intent))

    async def prepare_settings(self, intent: TradeIntent, *, deadline_ns: int) -> SettingsOutcome:
        _owner_current(self)
        NativePaperExecution._admit(self, intent, deadline_ns)
        return await self._retain(self._prepare_settings(intent, deadline_ns))

    async def _prepare_settings(self, intent: TradeIntent, deadline_ns: int) -> SettingsOutcome:
        async with self._lock:
            _owner_current(self)
        NativePaperExecution._admit(self, intent, deadline_ns)
            await self._observe_market(deadline_ns)
            _owner_current(self)
        NativePaperExecution._admit(self, intent, deadline_ns)
            return await self._settings.prepare(intent, deadline_ns=deadline_ns)

    @property
    def risk(self) -> RiskEngine:
        _owner_current(self)
        return self._preview.risk

    @property
    def started(self) -> bool:
        _owner_current(self)
        return self._started

    @property
    def pending(self) -> int:
        _owner_current(self, retiring=True)
        return sum(not task.done() for task in self._requests)

    async def close(self) -> None:
        _owner_current(self, retiring=True)
        if self._closing is None:
            self._closed = True
            self._closing = self._loop.create_task(self._close())
            self._closing.add_done_callback(_task_finished)
        await asyncio.shield(self._closing)

    async def _close(self) -> None:
        errors: list[BaseException] = []
        self._wake.set()
        if self._subscription is not None:
            self._subscription.close()
        tasks = tuple(
            dict.fromkeys(
                task
                for task in (self._startup, self._events, self._market, *self._requests)
                if task is not None
            )
        )
        if tasks:
            outcomes = await asyncio.gather(*(asyncio.shield(task) for task in tasks), return_exceptions=True)
            errors.extend(value for value in outcomes if isinstance(value, BaseException))
        try:
            await self._financial.quiesce_economic()
        except BaseException as error:
            if errors:
                raise BaseExceptionGroup("PAPER execution physical retirement held", [*errors, error]) from None
            raise
        self._requests.clear()
        self._admission.close()
        self._settings.close()
        self._prices.close()
        if errors:
            raise BaseExceptionGroup("PAPER execution retained operation failures", errors)


def _construct_execution(
    runtime: NativePaperRuntime,
    preview: NativePaperInputs,
    bundle: NativePaperClockBundle,
    financial: NativePaperFinancialSource,
    hub: MarketHub,
) -> NativePaperExecution:
    _execution_metadata()
    return NativePaperExecution(runtime, preview, bundle, financial, hub)



def _require_object(value: object, kind: type[object]) -> None:
    if type(value) is not kind:
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_COLLABORATOR_REQUIRED")
    own = object.__getattribute__(value, "__dict__")
    if type(own) is not dict:
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_STORAGE_REQUIRED")
    for base in kind.__mro__:
        if any(
            name in own and type(member) in (FunctionType, property, staticmethod, classmethod)
            for name, member in vars(base).items()
        ):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_SHADOWED_OPERATION")



def _owner_current(owner: NativePaperExecution, *, retiring: bool = False) -> None:
    _execution_metadata()
    _require_object(owner, NativePaperExecution)
    NativePaperExecution._current(owner, retiring=retiring)

def _require_execution(
    owner: NativePaperExecution,
    runtime: object,
    preview: object,
    bundle: object,
    financial: object,
    hub: object,
    *,
    retiring: bool = False,
) -> None:
    _execution_metadata()
    _require_object(owner, NativePaperExecution)
    NativePaperExecution._current(owner, retiring=retiring)
    if (
        owner._runtime is not runtime or owner._preview is not preview
        or owner._bundle is not bundle or owner._financial is not financial
        or owner._hub is not hub
    ):
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_FOREIGN_SERVICE_OWNER")

def _execution_definition() -> tuple[tuple[object, ...], ...]:
    classes = (
        NativePaperExecution, _UnavailableLegacySettlement, _NativeUncertainty, _NativeOccupancy,
        NativePaperPlans, NativePaperEntryPublication, NativePaperEntryAdmission,
        NativePaperOrderRecords, NativePaperContractPrices, NativePaperSettings, IntentIntake,
        ExecEngine, MarketHub, NativePaperFinancialSource, NativePaperInputs,
    )
    functions = tuple(
        fn for kind in classes for value in vars(kind).values()
        for fn in (value.fget if type(value) is property else value,)
        if type(fn) is FunctionType
    )
    return tuple(
        (fn, fn.__code__, fn.__globals__, fn.__closure__,
         tuple(cell.cell_contents for cell in fn.__closure__ or ()),
         fn.__defaults__, fn.__kwdefaults__, tuple((fn.__kwdefaults__ or {}).items()))
        for fn in (*functions, _registered, _task_finished, _construct_execution,
                   _require_object, _owner_current, _require_execution, paper_inputs._financial_owner,
                   paper_inputs.require_native_paper_inputs)
    )


def _make_execution_metadata() -> Callable[[], None]:
    namespace = globals()
    roles = _execution_definition()
    bindings = tuple(
        (name, value) for name, value in namespace.items()
        if not name.startswith("__") and (type(value) in (type, FunctionType) or name in ("paper_inputs", "_ISSUED"))
    )
    surfaces = tuple(_surface(value) for name, value in bindings if type(value) is type)
    native_any, native_len, native_zip = any, len, zip
    error = NativePaperExecutionUnavailable

    def current() -> None:
        if native_any(namespace.get(name) is not value for name, value in bindings):
            raise error("PAPER_EXECUTION_ORIGINAL_DEFINITION_REQUIRED")
        for surface in surfaces:
            surface.check()
        if native_any(
            fn.__code__ is not code or fn.__globals__ is not home
            or fn.__closure__ is not cells or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not keywords
            or native_len(fn.__closure__ or ()) != native_len(values)
            or native_any(cell.cell_contents is not value for cell, value in native_zip(fn.__closure__ or (), values, strict=True))
            or native_len(fn.__kwdefaults__ or {}) != native_len(items)
            or native_any((fn.__kwdefaults__ or {}).get(name) is not value for name, value in items)
            for fn, code, home, cells, values, defaults, keywords, items in roles
        ):
            raise error("PAPER_EXECUTION_ORIGINAL_DEFINITION_REQUIRED")

    return current


_execution_metadata = _make_execution_metadata()


_EXECUTION_API = (
    ("construct", _construct_execution),
    ("start", NativePaperExecution.start),
    ("close", NativePaperExecution.close),
    ("require", _require_execution),
)
