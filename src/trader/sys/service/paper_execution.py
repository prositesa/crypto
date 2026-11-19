"""The service-owned, keyless PAPER primary and paired MARKET lifetime.

Construction links original actors only. ``start`` opens the SAME native Hub;
all financial observations use the original Source writer, outside collection.
"""

from __future__ import annotations

import asyncio
import weakref
from types import FunctionType, MethodType
from typing import TYPE_CHECKING, Never

from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.admin.ctl.paper_clock_binding import native_paper_market_bundle_values
from trader.config.keys import EXEC_REPORT_WAIT_MS, REGISTERED_KEYS
from trader.execution.engine import ExecEngine, ExecTiming
from trader.execution.intake import IntentIntake, OccupiedInstruments
from trader.marketdata.events import EventSubscription, MarketEventKind
from trader.marketdata.feeds import FeedClosedError, FeedPolicy
from trader.marketdata.session import MarketHub
from trader.risk.memory_store import InvalidCommit
from trader.sys.power.boot import read_boot_id
from trader.sys.service import paper_inputs
from trader.sys.service.paper_contract_prices import NativePaperContractPrices
from trader.sys.service.paper_entry import NativePaperEntryAdmission
from trader.sys.service.paper_entry_publication import NativePaperEntryPublication
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialSource,
    NativePaperFinancialUnavailableError,
)
from trader.sys.service.paper_inputs import NativePaperInputs
from trader.sys.service.paper_order_records import NativePaperOrderRecords
from trader.sys.service.paper_plans import NativePaperPlans
from trader.sys.service.paper_settings import NativePaperSettings
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import NEW_TRADE_ACTIONS, IntentOrigin, RiskBook, TradeIntent
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine
    from types import CellType, CodeType
    from typing import Protocol, TypeGuard

    from trader.config.settings import Settings
    from trader.execution.engine import ExecutionReport
    from trader.execution.intake import IntakeResult
    from trader.execution.settings_writes import SettingsOutcome
    from trader.execution.system import SystemLedger
    from trader.risk.engine import RiskEngine
    from trader.sys.service.paper_clock import NativePaperClockBundle
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.exec_machine import LocalEvidence, OrderEvidence, OrderRecord
    from trader_domain.market_quality import SymbolVerdict
    from trader_domain.paper_ports import PaperSaved
    from trader_domain.venues import InstrumentKey

    _ExecutionRole = tuple[
        FunctionType,
        CodeType,
        dict[str, object],
        tuple[CellType, ...] | None,
        tuple[tuple[CellType, object], ...],
        tuple[object, ...] | None,
        dict[str, object] | None,
        tuple[tuple[str, object], ...],
        str,
    ]
    _HeldExecution = tuple[_ExecutionRole, ...]
    _DefinitionRole = tuple[
        FunctionType,
        CodeType,
        dict[str, object],
        tuple[CellType, ...] | None,
        tuple[object, ...],
        tuple[object, ...] | None,
        dict[str, object] | None,
        tuple[tuple[str, object], ...],
    ]

    class _ResumeFunction(Protocol):
        __code__: CodeType
        __globals__: dict[str, object]
        __closure__: tuple[CellType, ...] | None
        __defaults__: tuple[object, ...] | None
        __kwdefaults__: dict[str, object] | None

        def __call__(
            self,
            held: _HeldExecution,
            owner: NativePaperExecution,
            *,
            retiring: bool,
            error: type[InvalidCommit],
        ) -> None: ...

    _ResumeExecution = tuple[_ResumeFunction, CodeType, dict[str, object], type[InvalidCommit]]

    _CleanupErrors = tuple[type[BaseExceptionGroup[BaseException]], tuple[type[BaseException], ...]]


_RETIREMENT_ANCHOR = object()

_ISSUED: weakref.WeakKeyDictionary[
    NativePaperExecution, tuple[weakref.ReferenceType[object] | None, ...]
] = weakref.WeakKeyDictionary()


class NativePaperExecutionUnavailable(InvalidCommit):
    """Original ownership or actual public inputs do not permit this operation."""


def _original_system_ledger(records: NativePaperOrderRecords) -> SystemLedger:
    _execution_metadata()
    _require_object(records, NativePaperOrderRecords)
    return records.system_ledger()


def _hold_system_ledger(
    _verified: object,
) -> Callable[[NativePaperOrderRecords], SystemLedger]:
    operations: list[FunctionType] = []
    for value in (_original_system_ledger, _execution_metadata):
        candidate: object = value
        if type(candidate) is not FunctionType:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_SYSTEM_DEFINITION_CHANGED")
        operations.append(candidate)
    roles: tuple[_DefinitionRole, ...] = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
            tuple((fn.__kwdefaults__ or {}).items()),
        )
        for fn in operations
    )
    operation, guard = operations
    native_len, native_zip = len, zip
    error = NativePaperExecutionUnavailable

    def original(records: NativePaperOrderRecords) -> SystemLedger:
        for fn, code, home, cells, values, defaults, keywords, items in roles:
            if (
                fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or native_len(fn.__closure__ or ()) != native_len(values)
                or native_len(fn.__kwdefaults__ or {}) != native_len(items)
            ):
                raise error("PAPER_EXECUTION_SYSTEM_DEFINITION_CHANGED")
            for cell, expected in native_zip(cells or (), values, strict=True):
                if cell.cell_contents is not expected:
                    raise error("PAPER_EXECUTION_SYSTEM_DEFINITION_CHANGED")
            if keywords is not None:
                for name, expected in items:
                    if keywords.get(name) is not expected:
                        raise error("PAPER_EXECUTION_SYSTEM_DEFINITION_CHANGED")
        guard()
        result: SystemLedger = operation(records)
        return result

    return original


def _registered(settings: Settings, name: str) -> int:
    rows = tuple(key for key in REGISTERED_KEYS if key.name == name)
    if len(rows) != 1:
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_REGISTERED_KEY_REQUIRED")
    value = settings.get(rows[0])
    if type(value) is not int or value <= 0:
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_REGISTERED_WAIT_REQUIRED")
    return value


class _UnavailableLegacySettlement:
    def acknowledge(self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence) -> Never:
        del key, order, evidence
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_NATIVE_SETTLEMENT_REQUIRED")

    def outcome(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence
    ) -> Never:
        del key, order, evidence
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_NATIVE_SETTLEMENT_REQUIRED")


class _NativeUncertainty:
    def __init__(self, owner: NativePaperExecution, bundle: NativePaperClockBundle) -> None:
        self._owner = weakref.ref(owner)
        self._bundle = bundle

    def uncertainty_ns(self) -> int | None:
        _execution_metadata()
        _require_object(self, _NativeUncertainty)
        reference = self._owner
        if type(reference) is not weakref.ReferenceType:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_WEAK_OWNER_REQUIRED")
        owner = reference()
        if owner is None:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_UNCERTAINTY_OWNER_RETIRED")
        _owner_current(owner, retiring=True)
        values = native_paper_market_bundle_values(self._bundle)
        if values["_clock"] is None:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_NATIVE_CLOCK_REQUIRED")
        estimate = self._bundle.exchange_time.estimate()
        return estimate.uncertainty_ns if estimate.usable_for_signing else None


class _NativeOccupancy:
    def __init__(self, owner: NativePaperExecution, records: NativePaperOrderRecords) -> None:
        self._owner = weakref.ref(owner)
        self._records = records

    def occupied(self, _intent: TradeIntent) -> OccupiedInstruments:
        _execution_metadata()
        _require_object(self, _NativeOccupancy)
        reference = self._owner
        if type(reference) is not weakref.ReferenceType:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_WEAK_OWNER_REQUIRED")
        owner = reference()
        if owner is None:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_OCCUPANCY_OWNER_RETIRED")
        _owner_current(owner, retiring=True)
        owners: dict[InstrumentKey, IntentOrigin] = {}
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

    _startup: asyncio.Task[None] | None
    _recovery: asyncio.Task[tuple[ExecutionReport, ...]] | None

    def __init__(
        self,
        runtime: NativePaperRuntime,
        preview: NativePaperInputs,
        bundle: NativePaperClockBundle,
        financial: NativePaperFinancialSource,
        hub: MarketHub,
    ) -> None:
        system_ledger = _hold_system_ledger(_execution_metadata())
        if type(self) is not NativePaperExecution or self in _ISSUED:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_OWNER_REQUIRED")
        _require_object(preview, NativePaperInputs)
        _require_object(financial, NativePaperFinancialSource)
        _require_object(hub, MarketHub)
        parts = _selected_parts(preview)
        paper_inputs.require_native_paper_inputs(preview, runtime, parts.quotes)
        source, origin, _funding, _methods = paper_inputs._financial_owner(parts)  # noqa: SLF001 -- Exact original native owner association.
        if source is not financial or parts.runtime is not runtime:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_SAME_SOURCE_REQUIRED")
        values = native_paper_market_bundle_values(bundle)
        if (
            values["_runtime"] is not runtime
            or values["_repository"] is not preview.risk._repository  # noqa: SLF001 -- Exact original native owner association.
            or values["_clock"] is not parts.clock
            or parts.market._hub_required() is not hub  # noqa: SLF001 -- Exact original native owner association.
            or parts.market._bundle is not bundle  # noqa: SLF001 -- Exact original native owner association.
        ):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_SAME_MARKET_REQUIRED")
        self._runtime, self._preview = runtime, preview
        self._bundle, self._financial, self._hub = bundle, financial, hub
        self._parts, self._origin, self._parts_anchor = (
            parts,
            origin,
            MethodType(_selected_parts, parts),
        )
        self._repository = preview.risk._repository  # noqa: SLF001 -- Exact original native owner association.
        self._loop = asyncio.get_running_loop()
        self._clock, self._keys = parts.clock, parts.keys
        self._wait_ns = _registered(parts.settings, EXEC_REPORT_WAIT_MS.name) * NS_PER_MS
        self._lock = asyncio.Lock()
        self._wake = asyncio.Event()
        self._subscription: EventSubscription | None = None
        self._startup = self._recovery = None
        self._events: asyncio.Task[None] | None = None
        self._market: asyncio.Task[None] | None = None
        self._closing: asyncio.Task[tuple[BaseException, ...]] | None = None
        self._requests: set[asyncio.Task[object]] = set()
        self._dirty, self._observed_dirty = 0, -1
        self._last_error: BaseException | None = None
        self._last_market: PaperSaved | None = None
        self._started, self._closed, self._bound = False, False, False
        self._intake = IntentIntake(preview.risk)
        self._plans = NativePaperPlans(
            runtime=runtime,
            financial=financial,
            clock_bundle=bundle,
            market=parts.market,
            intake=self._intake,
            scope=VenueScope(
                book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
            ),
        )
        publication = NativePaperEntryPublication(
            runtime=runtime, risk=preview.risk, plans=self._plans
        )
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
        self._occupancy = _NativeOccupancy(self, self._records)
        self._uncertainty = _NativeUncertainty(self, bundle)
        self._engine = ExecEngine(
            clock=parts.clock,
            journal=self._records,
            writes=self._plans._owned().venue,  # noqa: SLF001 -- Exact original native owner association.
            rows=WRITE_TABLE,
            admission=self._admission,
            plans=self._plans,
            uncertainty=self._uncertainty,
            orders=self._records,
            oms=refusal,
            outcomes=refusal,
            occupancy=self._occupancy,
            intake=self._intake,
            timing=timing,
            boot_id=read_boot_id(),
            settlement=self._records,
            system=system_ledger(self._records),
        )
        self._engine.bind_order_machine(self._records)
        self._records.bind_engine(self._engine)
        self._settings = NativePaperSettings(
            runtime=runtime, records=self._records, plans=self._plans
        )
        NativePaperFinancialSource.bind_entry(financial, self._records, self._plans, self._prices)
        self._bound = True
        _ISSUED[self] = (
            *tuple(
                weakref.ref(value)
                for value in (
                    runtime,
                    preview,
                    bundle,
                    financial,
                    hub,
                    self._plans,
                    self._records,
                    self._engine,
                    self._settings,
                    self._prices,
                    self._intake,
                    self._admission,
                    self._occupancy,
                    self._uncertainty,
                    self._lock,
                    self._wake,
                    self._parts_anchor,
                    self._requests,
                )
            ),
            None,
            None,
        )

    def _current(self, *, retiring: bool = False) -> None:
        if type(self) is not NativePaperExecution or asyncio.get_running_loop() is not self._loop:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_LOOP_REQUIRED")
        expected = _ISSUED.get(self)
        values = (
            self._runtime,
            self._preview,
            self._bundle,
            self._financial,
            self._hub,
            self._plans,
            self._records,
            self._engine,
            self._settings,
            self._prices,
            self._intake,
            self._admission,
            self._occupancy,
            self._uncertainty,
            self._lock,
            self._wake,
            self._parts_anchor,
            self._requests,
            self._subscription,
        )
        if (
            expected is None
            or len(expected) != len(values) + 1
            or any(
                (None if reference is None else reference()) is not value
                for reference, value in zip(expected[:-1], values, strict=True)
            )
        ):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_UNISSUED_OWNER")
        if self._closed and not retiring:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_CLOSED")
        parts = self._parts
        anchor: object = self._parts_anchor
        if (
            type(anchor) is not MethodType
            or anchor.__func__ is not _selected_parts
            or anchor.__self__ is not parts
        ):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_PARTS_REQUIRED")
        _require_object(self._financial, NativePaperFinancialSource)
        _require_object(self._hub, MarketHub)
        _require_object(self._preview, NativePaperInputs)
        paper_inputs.require_native_paper_inputs(self._preview, self._runtime, parts.quotes)
        if (
            self._preview.parts is not parts
            or self._preview.risk._repository is not self._repository  # noqa: SLF001 -- Exact original native owner association.
            or self._preview.risk._source is not self._preview  # noqa: SLF001 -- Exact original native owner association.
            or parts.market._hub_required() is not self._hub  # noqa: SLF001 -- Exact original native owner association.
            or parts.clock is not self._clock
            or parts.keys is not self._keys
            or self._intake._risk_gate is not self._preview.risk  # noqa: SLF001 -- Exact original native owner association.
        ):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_GRAPH_CHANGED")
        source, origin, _funding, _methods = paper_inputs._financial_owner(parts)  # noqa: SLF001 -- Exact original native owner association.
        if source is not self._financial or origin is not self._origin:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_SOURCE_CHANGED")
        if (
            type(self._uncertainty._owner) is not weakref.ReferenceType  # noqa: SLF001 -- Native weak owner before call.
            or type(self._occupancy._owner) is not weakref.ReferenceType  # noqa: SLF001 -- Native weak owner before call.
            or self._uncertainty._bundle is not self._bundle  # noqa: SLF001 -- Exact owned adapter binding.
            or self._occupancy._records is not self._records  # noqa: SLF001 -- Exact owned adapter binding.
            or self._uncertainty._owner() is not self  # noqa: SLF001 -- Exact weak adapter owner.
            or self._occupancy._owner() is not self  # noqa: SLF001 -- Exact weak adapter owner.
        ):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ADAPTER_OWNER_CHANGED")
        native_paper_market_bundle_values(self._bundle)

    async def _recover_before_s9(self) -> None:
        """Retain original journal recovery without starting public market operations."""
        held = _hold_execution_definition()
        candidate: object = _execution_resume
        if not _is_resume_function(candidate):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        guard: _ResumeExecution = (
            candidate,
            candidate.__code__,
            candidate.__globals__,
            NativePaperExecutionUnavailable,
        )
        resume, code, home, error = guard
        if (
            resume.__code__ is not code
            or resume.__globals__ is not home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        resume(held, self, retiring=False, error=error)
        if self._recovery is None:
            if self._requests:
                raise error("PAPER_EXECUTION_ORIGINAL_RECOVERY_TASK_REQUIRED")
            self._recovery = self._loop.create_task(ExecEngine.resume(self._engine))
            self._requests.add(self._recovery)
            self._recovery.add_done_callback(_task_finished)
        elif not any(task is self._recovery for task in self._requests):
            raise error("PAPER_EXECUTION_ORIGINAL_RECOVERY_TASK_REQUIRED")
        recovery = self._recovery
        await asyncio.shield(recovery)
        resume, code, home, error = guard
        if (
            resume.__code__ is not code
            or resume.__globals__ is not home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        resume(held, self, retiring=False, error=error)
        if self._recovery is not recovery:
            raise error("PAPER_EXECUTION_ORIGINAL_RECOVERY_TASK_REQUIRED")
        self._requests.discard(recovery)

    async def start(self) -> None:
        held = _hold_execution_definition()
        candidate: object = _execution_resume
        if not _is_resume_function(candidate):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        guard: _ResumeExecution = (
            candidate,
            candidate.__code__,
            candidate.__globals__,
            NativePaperExecutionUnavailable,
        )
        resume, resume_code, resume_home, error = guard
        if (
            resume.__code__ is not resume_code
            or resume.__globals__ is not resume_home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        resume(held, self, retiring=False, error=error)
        if self._startup is None:
            self._startup = self._loop.create_task(self._start(held, guard))
            self._startup.add_done_callback(_task_finished)
        await asyncio.shield(self._startup)
        resume, resume_code, resume_home, error = guard
        if (
            resume.__code__ is not resume_code
            or resume.__globals__ is not resume_home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        resume(held, self, retiring=False, error=error)

    async def _start(self, held: _HeldExecution, guard: _ResumeExecution) -> None:
        resume, resume_code, resume_home, error = guard
        if (
            resume.__code__ is not resume_code
            or resume.__globals__ is not resume_home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        resume(held, self, retiring=False, error=error)
        deadline = self._clock.monotonic_ns() + self._wait_ns
        await self._hub.start()
        resume, resume_code, resume_home, error = guard
        if (
            resume.__code__ is not resume_code
            or resume.__globals__ is not resume_home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        resume(held, self, retiring=True, error=error)
        closed_after_start: tuple[object, ...] = (self._closed,)
        if closed_after_start[0]:
            return
        remaining = deadline - self._clock.monotonic_ns()
        if remaining <= 0:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_START_DEADLINE")
        ready = await self._hub.wait_until_ready(remaining / 1_000_000_000)
        resume, resume_code, resume_home, error = guard
        if (
            resume.__code__ is not resume_code
            or resume.__globals__ is not resume_home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        resume(held, self, retiring=True, error=error)
        closed_after_ready: tuple[object, ...] = (self._closed,)
        if closed_after_ready[0]:
            return
        if not ready.ready:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_NATIVE_HUB_UNAVAILABLE")
        await self._start_market(deadline, held, guard)

    async def _start_market(
        self, deadline: int, held: _HeldExecution, guard: _ResumeExecution
    ) -> None:
        resume, resume_code, resume_home, error = guard
        result = self._hub.watch(tuple(key.symbol for key in self._keys))
        if (
            result.unknown
            or result.not_trading
            or result.over_limit
            or {*result.added, *result.already} != {key.symbol for key in self._keys}
        ):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ALL_SELECTED_KEYS_REQUIRED")
        kinds = (
            MarketEventKind.TOP,
            MarketEventKind.MARK,
            MarketEventKind.UNIVERSE,
            MarketEventKind.INVALIDATED,
            MarketEventKind.HEALTH,
        )
        self._subscription = self._hub.subscribe_events(
            kinds,
            tuple(key.symbol for key in self._keys),
            len(self._keys) * 4 + 3,
            FeedPolicy.CONFLATE_BY_KEY,
        )
        _ISSUED[self] = (*_ISSUED[self][:-2], weakref.ref(self._subscription), _ISSUED[self][-1])
        self._events = self._loop.create_task(self._read_events(held, guard))
        self._events.add_done_callback(_task_finished)
        await self._wait_public_keys(deadline, held, guard)
        closed_after_keys: tuple[object, ...] = (self._closed,)
        if closed_after_keys[0]:
            return
        async with self._lock:
            if (
                resume.__code__ is not resume_code
                or resume.__globals__ is not resume_home
                or resume.__closure__ is not None
                or resume.__defaults__ is not None
                or resume.__kwdefaults__ is not None
            ):
                raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
            resume(held, self, retiring=True, error=error)
            closed_before_initial_market: tuple[object, ...] = (self._closed,)
            if closed_before_initial_market[0]:
                return
            await self._observe_market(deadline, held, guard)
        resume, resume_code, resume_home, error = guard
        if (
            resume.__code__ is not resume_code
            or resume.__globals__ is not resume_home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        resume(held, self, retiring=True, error=error)
        closed_after_initial_market: tuple[object, ...] = (self._closed,)
        if closed_after_initial_market[0]:
            return
        self._started = True
        self._market = self._loop.create_task(self._market_events(held, guard))
        self._market.add_done_callback(_task_finished)
        if self._dirty != self._observed_dirty:
            self._wake.set()

    async def _wait_public_keys(
        self, deadline_ns: int, held: _HeldExecution, guard: _ResumeExecution
    ) -> None:
        resume, resume_code, resume_home, error = guard
        while not self._closed:
            if (
                resume.__code__ is not resume_code
                or resume.__globals__ is not resume_home
                or resume.__closure__ is not None
                or resume.__defaults__ is not None
                or resume.__kwdefaults__ is not None
            ):
                raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
            resume(held, self, retiring=False, error=error)
            if self._last_error is not None:
                raise NativePaperExecutionUnavailable(
                    "PAPER_EXECUTION_PUBLIC_OBSERVATION_UNAVAILABLE"
                ) from self._last_error
            if all(
                (verdict := _optional_verdict(self._hub.view.verdict(key.symbol))) is not None
                and verdict.gate_open
                for key in self._keys
            ):
                return
            remaining = deadline_ns - self._clock.monotonic_ns()
            if remaining <= 0:
                raise NativePaperExecutionUnavailable("PAPER_EXECUTION_PUBLIC_KEYS_UNAVAILABLE")
            async with asyncio.timeout(remaining / 1_000_000_000):
                await self._wake.wait()
            self._wake.clear()

    async def _read_events(self, held: _HeldExecution, guard: _ResumeExecution) -> None:
        resume, resume_code, resume_home, error = guard
        if (
            resume.__code__ is not resume_code
            or resume.__globals__ is not resume_home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        resume(held, self, retiring=True, error=error)
        subscription = self._subscription
        if subscription is None:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_EVENT_SUBSCRIPTION_REQUIRED")
        while not self._closed:
            try:
                event = await subscription.get()
            except FeedClosedError:
                if not self._closed:
                    self._last_error = NativePaperExecutionUnavailable(
                        "PAPER_EXECUTION_FEED_CLOSED"
                    )
                    self._wake.set()
                return
            resume, resume_code, resume_home, error = guard
            if (
                resume.__code__ is not resume_code
                or resume.__globals__ is not resume_home
                or resume.__closure__ is not None
                or resume.__defaults__ is not None
                or resume.__kwdefaults__ is not None
            ):
                raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
            resume(held, self, retiring=True, error=error)
            closed_after_event: tuple[object, ...] = (self._closed,)
            if closed_after_event[0]:
                return
            counters = subscription.counters
            if counters.dropped or counters.rejected:
                self._last_error = NativePaperExecutionUnavailable("PAPER_EXECUTION_EVENT_LOSS")
            if event.kind not in (
                MarketEventKind.TOP,
                MarketEventKind.MARK,
                MarketEventKind.UNIVERSE,
                MarketEventKind.INVALIDATED,
                MarketEventKind.HEALTH,
            ):
                continue
            self._dirty += 1
            self._wake.set()

    async def _market_events(self, held: _HeldExecution, guard: _ResumeExecution) -> None:
        resume, resume_code, resume_home, error = guard
        while not self._closed:
            await self._wake.wait()
            self._wake.clear()
            closed_after_wake: tuple[object, ...] = (self._closed,)
            if closed_after_wake[0]:
                return
            async with self._lock:
                if (
                    resume.__code__ is not resume_code
                    or resume.__globals__ is not resume_home
                    or resume.__closure__ is not None
                    or resume.__defaults__ is not None
                    or resume.__kwdefaults__ is not None
                ):
                    raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
                resume(held, self, retiring=True, error=error)
                closed_before_market: tuple[object, ...] = (self._closed,)
                if closed_before_market[0]:
                    return
                if self._dirty == self._observed_dirty:
                    continue
                try:
                    await self._observe_market(
                        self._clock.monotonic_ns() + self._wait_ns, held, guard
                    )
                except (NativePaperFinancialUnavailableError, TimeoutError) as failure:
                    self._last_error = failure
                except BaseException as failure:
                    self._last_error = failure
                    raise

    async def _observe_market(
        self, deadline_ns: int, held: _HeldExecution, guard: _ResumeExecution
    ) -> None:
        resume, resume_code, resume_home, error = guard
        if (
            resume.__code__ is not resume_code
            or resume.__globals__ is not resume_home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        resume(held, self, retiring=True, error=error)
        dirty = self._dirty
        snapshot = self._repository.machine_snapshot()
        if not snapshot.orders and not snapshot.dispatches and not snapshot.dispatch_states:
            result = await NativePaperFinancialSource.observe_flat_market(
                self._financial, self._runtime, deadline_ns=deadline_ns
            )
        else:
            result = await NativePaperFinancialSource.refresh_market(
                self._financial, self._runtime, deadline_ns=deadline_ns
            )
        resume, resume_code, resume_home, error = guard
        if (
            resume.__code__ is not resume_code
            or resume.__globals__ is not resume_home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        resume(held, self, retiring=True, error=error)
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
            or intent.action not in NEW_TRADE_ACTIONS
            or intent.instrument_key not in self._keys
            or type(deadline_ns) is not int
            or deadline_ns <= self._clock.monotonic_ns()
        ):
            raise NativePaperExecutionUnavailable(
                "PAPER_EXECUTION_ORIGINAL_MANUAL_REQUEST_REQUIRED"
            )
        subscription = self._subscription
        if self._events is not None and self._events.done() and not self._closed:
            error = self._events.exception()
            if error is not None:
                raise NativePaperExecutionUnavailable(
                    "PAPER_EXECUTION_EVENT_READER_FAILED"
                ) from error
        if (
            subscription is None
            or subscription.closed
            or subscription.counters.dropped
            or subscription.counters.rejected
        ):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_PUBLIC_OBSERVATION_UNAVAILABLE")

    async def _retain[T](self, operation: Coroutine[object, object, T]) -> T:
        requests = self._requests
        task = self._loop.create_task(operation)
        requests.add(task)
        # Observe logging only. The SAME ledger retains the actual Task/result
        # until the waiting caller receives it or physical retirement drains it.
        task.add_done_callback(_task_finished)
        try:
            result = await asyncio.shield(task)
        except asyncio.CancelledError:
            raise
        except BaseException:
            if task.done():
                requests.discard(task)
            raise
        else:
            requests.discard(task)
            return result

    async def submit(self, intent: TradeIntent, *, deadline_ns: int) -> ExecutionReport:
        held = _hold_execution_definition()
        candidate: object = _execution_resume
        if not _is_resume_function(candidate):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        guard: _ResumeExecution = (
            candidate,
            candidate.__code__,
            candidate.__globals__,
            NativePaperExecutionUnavailable,
        )
        resume, resume_code, resume_home, error = guard
        if (
            resume.__code__ is not resume_code
            or resume.__globals__ is not resume_home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        resume(held, self, retiring=False, error=error)
        NativePaperExecution._admit(self, intent, deadline_ns)
        if intent.action not in NEW_TRADE_ACTIONS:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ENTRY_REQUIRED")
        return await self._retain(self._submit(intent, deadline_ns, held, guard))

    async def _submit(
        self, intent: TradeIntent, deadline_ns: int, held: _HeldExecution, guard: _ResumeExecution
    ) -> ExecutionReport:
        resume, resume_code, resume_home, error = guard
        async with self._lock:
            if (
                resume.__code__ is not resume_code
                or resume.__globals__ is not resume_home
                or resume.__closure__ is not None
                or resume.__defaults__ is not None
                or resume.__kwdefaults__ is not None
            ):
                raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
            resume(held, self, retiring=False, error=error)
            NativePaperExecution._admit(self, intent, deadline_ns)
            await self._observe_market(deadline_ns, held, guard)
            resume, resume_code, resume_home, error = guard
            if (
                resume.__code__ is not resume_code
                or resume.__globals__ is not resume_home
                or resume.__closure__ is not None
                or resume.__defaults__ is not None
                or resume.__kwdefaults__ is not None
            ):
                raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
            resume(held, self, retiring=True, error=error)
            await self._intake.evaluate(intent, self._occupancy.occupied(intent))
            resume, resume_code, resume_home, error = guard
            if (
                resume.__code__ is not resume_code
                or resume.__globals__ is not resume_home
                or resume.__closure__ is not None
                or resume.__defaults__ is not None
                or resume.__kwdefaults__ is not None
            ):
                raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
            resume(held, self, retiring=True, error=error)
            return await self._engine.submit(intent, deadline_ns=deadline_ns)

    async def evaluate(self, intent: TradeIntent, *, deadline_ns: int) -> IntakeResult:
        held = _hold_execution_definition()
        candidate: object = _execution_resume
        if not _is_resume_function(candidate):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        guard: _ResumeExecution = (
            candidate,
            candidate.__code__,
            candidate.__globals__,
            NativePaperExecutionUnavailable,
        )
        resume, resume_code, resume_home, error = guard
        if (
            resume.__code__ is not resume_code
            or resume.__globals__ is not resume_home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        resume(held, self, retiring=False, error=error)
        NativePaperExecution._admit(self, intent, deadline_ns)
        return await self._retain(self._evaluate(intent, deadline_ns, held, guard))

    async def _evaluate(
        self, intent: TradeIntent, deadline_ns: int, held: _HeldExecution, guard: _ResumeExecution
    ) -> IntakeResult:
        resume, resume_code, resume_home, error = guard
        async with self._lock:
            if (
                resume.__code__ is not resume_code
                or resume.__globals__ is not resume_home
                or resume.__closure__ is not None
                or resume.__defaults__ is not None
                or resume.__kwdefaults__ is not None
            ):
                raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
            resume(held, self, retiring=False, error=error)
            NativePaperExecution._admit(self, intent, deadline_ns)
            await self._observe_market(deadline_ns, held, guard)
            resume, resume_code, resume_home, error = guard
            if (
                resume.__code__ is not resume_code
                or resume.__globals__ is not resume_home
                or resume.__closure__ is not None
                or resume.__defaults__ is not None
                or resume.__kwdefaults__ is not None
            ):
                raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
            resume(held, self, retiring=True, error=error)
            return await self._intake.evaluate(intent, self._occupancy.occupied(intent))

    async def prepare_settings(self, intent: TradeIntent, *, deadline_ns: int) -> SettingsOutcome:
        held = _hold_execution_definition()
        candidate: object = _execution_resume
        if not _is_resume_function(candidate):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        guard: _ResumeExecution = (
            candidate,
            candidate.__code__,
            candidate.__globals__,
            NativePaperExecutionUnavailable,
        )
        resume, resume_code, resume_home, error = guard
        if (
            resume.__code__ is not resume_code
            or resume.__globals__ is not resume_home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        resume(held, self, retiring=False, error=error)
        NativePaperExecution._admit(self, intent, deadline_ns)
        return await self._retain(self._prepare_settings(intent, deadline_ns, held, guard))

    async def _prepare_settings(
        self, intent: TradeIntent, deadline_ns: int, held: _HeldExecution, guard: _ResumeExecution
    ) -> SettingsOutcome:
        resume, resume_code, resume_home, error = guard
        async with self._lock:
            if (
                resume.__code__ is not resume_code
                or resume.__globals__ is not resume_home
                or resume.__closure__ is not None
                or resume.__defaults__ is not None
                or resume.__kwdefaults__ is not None
            ):
                raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
            resume(held, self, retiring=False, error=error)
            NativePaperExecution._admit(self, intent, deadline_ns)
            await self._observe_market(deadline_ns, held, guard)
            resume, resume_code, resume_home, error = guard
            if (
                resume.__code__ is not resume_code
                or resume.__globals__ is not resume_home
                or resume.__closure__ is not None
                or resume.__defaults__ is not None
                or resume.__kwdefaults__ is not None
            ):
                raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
            resume(held, self, retiring=True, error=error)
            await self._intake.evaluate(intent, self._occupancy.occupied(intent))
            resume, resume_code, resume_home, error = guard
            if (
                resume.__code__ is not resume_code
                or resume.__globals__ is not resume_home
                or resume.__closure__ is not None
                or resume.__defaults__ is not None
                or resume.__kwdefaults__ is not None
            ):
                raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
            resume(held, self, retiring=True, error=error)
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
    def observation_error(self) -> str | None:
        _owner_current(self, retiring=True)
        return None if self._last_error is None else type(self._last_error).__name__

    @property
    def pending(self) -> int:
        _owner_current(self, retiring=True)
        reference = _ISSUED[self][-1]
        retirement = None if reference is None else reference()
        return sum(task is not retirement and not task.done() for task in self._requests)

    async def close(self) -> None:
        held = _hold_execution_definition()
        candidate: object = _execution_resume
        if not _is_resume_function(candidate):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        guard: _ResumeExecution = (
            candidate,
            candidate.__code__,
            candidate.__globals__,
            NativePaperExecutionUnavailable,
        )
        resume, resume_code, resume_home, error = guard
        if (
            resume.__code__ is not resume_code
            or resume.__globals__ is not resume_home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        resume(held, self, retiring=True, error=error)
        native_group = BaseExceptionGroup
        errors = await NativePaperExecution._drain(self)
        if errors:
            raise native_group("PAPER execution retained operation failures", errors)

    async def _drain(self) -> tuple[BaseException, ...]:
        """Return prior errors only after this owner's original physical retirement."""
        held = _hold_execution_definition()
        candidate: object = _execution_resume
        if not _is_resume_function(candidate):
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        guard: _ResumeExecution = (
            candidate,
            candidate.__code__,
            candidate.__globals__,
            NativePaperExecutionUnavailable,
        )
        resume, resume_code, resume_home, error = guard
        if (
            resume.__code__ is not resume_code
            or resume.__globals__ is not resume_home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        resume(held, self, retiring=True, error=error)
        issued = _ISSUED[self]
        reference = issued[-1]
        storage = object.__getattribute__(self, "__dict__")
        anchored = storage.get(_RETIREMENT_ANCHOR)
        changed = False
        if reference is None:
            if anchored is not None:
                raise error("PAPER_EXECUTION_ORIGINAL_RETIREMENT_TASK_REQUIRED")
            changed = self._closing is not None
            self._closed = True
            start: asyncio.Future[None] = self._loop.create_future()
            closing = self._loop.create_task(
                NativePaperExecution._close(self, held, guard, self._requests, start)
            )
            # The already-issued row owns this exact Task, before any callback
            # or awaited retirement. The existing requests set retains its work.
            _ISSUED[self] = (*issued[:-1], weakref.ref(closing))
            storage[_RETIREMENT_ANCHOR] = closing
            self._requests.add(closing)
            if not changed:
                self._closing = closing
            closing.add_done_callback(_task_finished)
            start.set_result(None)
        else:
            retained = reference()
            if type(retained) is not asyncio.Task or anchored is not retained:
                raise error("PAPER_EXECUTION_ORIGINAL_RETIREMENT_TASK_REQUIRED")
            closing = retained
            changed = self._closing is not closing
        result: tuple[BaseException, ...] = await asyncio.shield(closing)
        resume, resume_code, resume_home, error = guard
        if (
            resume.__code__ is not resume_code
            or resume.__globals__ is not resume_home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        resume(held, self, retiring=True, error=error)
        reference = _ISSUED[self][-1]
        if (
            changed
            or self._closing is not closing
            or object.__getattribute__(self, "__dict__") is not storage
            or storage.get(_RETIREMENT_ANCHOR) is not closing
            or reference is None
            or reference() is not closing
        ):
            raise error("PAPER_EXECUTION_ORIGINAL_RETIREMENT_TASK_REQUIRED")
        return result

    async def _close(
        self,
        held: _HeldExecution,
        guard: _ResumeExecution,
        requests: set[asyncio.Task[object]],
        start: asyncio.Future[None],
    ) -> tuple[BaseException, ...]:
        resume, resume_code, resume_home, error = guard
        errors: list[BaseException] = []
        cleanup_guard, cleanup_code, cleanup_home = held[2][:3]
        if (
            resume.__code__ is not resume_code
            or resume.__globals__ is not resume_home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        resume(held, self, retiring=True, error=error)
        await asyncio.shield(start)
        resume, resume_code, resume_home, error = guard
        if (
            resume.__code__ is not resume_code
            or resume.__globals__ is not resume_home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        resume(held, self, retiring=True, error=error)
        retirement = _execution_retirement_task(self)
        native_isinstance, native_base, native_tuple = isinstance, BaseException, tuple
        original_exception = _exception_test(native_isinstance, native_base)

        failure_types: _CleanupErrors = (
            BaseExceptionGroup,
            (Exception, SystemExit, KeyboardInterrupt),
        )
        native_group = failure_types[0]
        self._wake.set()
        if self._subscription is not None:
            self._subscription.close()
        tasks = tuple(
            dict.fromkeys(
                task
                for task in (self._startup, self._events, self._market, *requests)
                if task is not None and task is not retirement
            )
        )
        if tasks:
            outcomes = await asyncio.gather(
                *(asyncio.shield(task) for task in tasks), return_exceptions=True
            )
            errors.extend(value for value in outcomes if original_exception(value))
        if (
            cleanup_guard.__code__ is not cleanup_code
            or cleanup_guard.__globals__ is not cleanup_home
            or cleanup_guard.__closure__ is not None
            or cleanup_guard.__defaults__ is not None
            or cleanup_guard.__kwdefaults__ is not None
        ):
            if errors:
                raise native_group(
                    "PAPER execution metadata and retained failures",
                    [*errors, error("PAPER_EXECUTION_RETAINED_CLEANUP_CHANGED")],
                )
            raise error("PAPER_EXECUTION_RETAINED_CLEANUP_CHANGED")
        cleanup_guard(held, self, guard, errors, failure_types)
        if (
            self._recovery is not None
            or self._startup is not None
            or any(task is not retirement for task in requests)
        ):
            try:
                await NativePaperFinancialSource.quiesce_economic(self._financial)
            except native_base as failure:
                if errors:
                    raise native_group(
                        "PAPER execution physical retirement held", [*errors, failure]
                    ) from None
                raise
        cleanup_current: list[FunctionType] = [cleanup_guard]
        if (
            cleanup_current[0].__code__ is not cleanup_code
            or cleanup_current[0].__globals__ is not cleanup_home
            or cleanup_current[0].__closure__ is not None
            or cleanup_current[0].__defaults__ is not None
            or cleanup_current[0].__kwdefaults__ is not None
        ):
            if errors:
                raise native_group(
                    "PAPER execution metadata and retained failures",
                    [*errors, error("PAPER_EXECUTION_RETAINED_CLEANUP_CHANGED")],
                )
            raise error("PAPER_EXECUTION_RETAINED_CLEANUP_CHANGED")
        cleanup_guard(held, self, guard, errors, failure_types)
        requests.clear()
        self._admission.close()
        self._settings.close()
        self._prices.close()
        return native_tuple(errors)


def _execution_cleanup_resume(
    held: _HeldExecution,
    owner: NativePaperExecution,
    guard: _ResumeExecution,
    errors: list[BaseException],
    failure_types: _CleanupErrors,
) -> None:
    resume, code, home, error = guard
    native_group, native_catches = failure_types
    failure: BaseException
    try:
        if (
            resume.__code__ is not code
            or resume.__globals__ is not home
            or resume.__closure__ is not None
            or resume.__defaults__ is not None
            or resume.__kwdefaults__ is not None
        ):
            failure = error("PAPER_EXECUTION_RETAINED_RESUME_CHANGED")
        else:
            resume(held, owner, retiring=True, error=error)
            return
    except native_catches as caught:
        failure = caught
    if errors:
        raise native_group("PAPER execution metadata and retained failures", [*errors, failure])
    raise failure


def _execution_resume(
    held: _HeldExecution,
    owner: NativePaperExecution,
    *,
    retiring: bool,
    error: type[InvalidCommit],
) -> None:
    for fn, code, home, cells, pairs, defaults, keywords, items, name in held:
        if (
            fn.__code__ is not code
            or fn.__globals__ is not home
            or fn.__closure__ is not cells
            or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not keywords
            or home.get(name) is not fn
        ):
            raise error("PAPER_EXECUTION_RETAINED_DEFINITION_CHANGED")
        for cell, expected in pairs:
            if cell.cell_contents is not expected:
                raise error("PAPER_EXECUTION_RETAINED_DEFINITION_CHANGED")
        if keywords is not None:
            if keywords.__len__() != items.__len__():
                raise error("PAPER_EXECUTION_RETAINED_DEFINITION_CHANGED")
            for keyword, expected in items:
                if keywords.get(keyword) is not expected:
                    raise error("PAPER_EXECUTION_RETAINED_DEFINITION_CHANGED")
    held[1][0]()
    held[0][0](owner, retiring=retiring)


def _execution_retirement_task(owner: NativePaperExecution) -> asyncio.Task[object]:
    _owner_current(owner, retiring=True)
    retirement = asyncio.current_task()
    reference = _ISSUED[owner][-1]
    if retirement is None or reference is None or reference() is not retirement:
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_RETIREMENT_TASK_REQUIRED")
    return retirement


def _exception_test(
    native_isinstance: Callable[[object, type[BaseException]], bool],
    native_base: type[BaseException],
) -> Callable[[object], TypeGuard[BaseException]]:
    def original_exception(value: object) -> TypeGuard[BaseException]:
        return native_isinstance(value, native_base)

    return original_exception


def _is_resume_function(value: object) -> TypeGuard[_ResumeFunction]:
    return type(value) is FunctionType


def _optional_verdict(value: SymbolVerdict | None) -> SymbolVerdict | None:
    return value


def _hold_execution_definition() -> _HeldExecution:
    roles: list[_ExecutionRole] = []
    for name, candidate in (
        ("_owner_current", _owner_current),
        ("_execution_metadata", _execution_metadata),
        ("_execution_cleanup_resume", _execution_cleanup_resume),
    ):
        value: object = candidate
        if type(value) is not FunctionType:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_RETAINED_DEFINITION_CHANGED")
        roles.append(
            (
                value,
                value.__code__,
                value.__globals__,
                value.__closure__,
                tuple((cell, cell.cell_contents) for cell in value.__closure__ or ()),
                value.__defaults__,
                value.__kwdefaults__,
                tuple((value.__kwdefaults__ or {}).items()),
                name,
            )
        )
    return tuple(roles)


def _selected_parts(preview: NativePaperInputs) -> paper_inputs.NativePaperInputParts:
    parts = preview.parts
    if not parts.keys:
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_SELECTED_KEYS_REQUIRED")
    return parts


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
    NativePaperExecution._current(owner, retiring=retiring)  # noqa: SLF001 -- Exact original native owner association.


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
    NativePaperExecution._current(owner, retiring=retiring)  # noqa: SLF001 -- Exact original native owner association.
    if (
        owner._runtime is not runtime  # noqa: SLF001 -- Exact original native owner association.
        or owner._preview is not preview  # noqa: SLF001 -- Exact original native owner association.
        or owner._bundle is not bundle  # noqa: SLF001 -- Exact original native owner association.
        or owner._financial is not financial  # noqa: SLF001 -- Exact original native owner association.
        or owner._hub is not hub  # noqa: SLF001 -- Exact original native owner association.
    ):
        raise NativePaperExecutionUnavailable("PAPER_EXECUTION_FOREIGN_SERVICE_OWNER")


def _execution_state(owner: NativePaperExecution) -> tuple[bool, int]:
    _owner_current(owner)
    return owner._started, sum(not task.done() for task in owner._requests)  # noqa: SLF001 -- Detached state, no owner export.


def _execution_definition() -> tuple[_DefinitionRole, ...]:
    classes = (
        NativePaperExecution,
        _UnavailableLegacySettlement,
        _NativeUncertainty,
        _NativeOccupancy,
        NativePaperPlans,
        NativePaperEntryPublication,
        NativePaperEntryAdmission,
        NativePaperOrderRecords,
        NativePaperContractPrices,
        NativePaperSettings,
        IntentIntake,
        ExecEngine,
        MarketHub,
        NativePaperFinancialSource,
        NativePaperInputs,
        paper_inputs.NativePaperInputParts,
        EventSubscription,
    )
    functions: list[FunctionType] = []
    for kind in classes:
        for member in vars(kind).values():
            candidate: object = (
                member.fget
                if type(member) is property
                else member.__func__
                if type(member) in (staticmethod, classmethod)
                else member
            )
            if type(candidate) is FunctionType:
                functions.append(candidate)
    module_functions = [member for member in globals().values() if type(member) is FunctionType]
    roles: list[_DefinitionRole] = []
    for value in (
        *functions,
        *module_functions,
        paper_inputs._financial_owner,  # noqa: SLF001 -- Exact original native owner association.
        paper_inputs.require_native_paper_inputs,
    ):
        actual: object = value
        if type(actual) is not FunctionType:
            raise NativePaperExecutionUnavailable("PAPER_EXECUTION_ORIGINAL_DEFINITION_REQUIRED")
        roles.append(
            (
                actual,
                actual.__code__,
                actual.__globals__,
                actual.__closure__,
                tuple(cell.cell_contents for cell in actual.__closure__ or ()),
                actual.__defaults__,
                actual.__kwdefaults__,
                tuple((actual.__kwdefaults__ or {}).items()),
            )
        )
    return tuple(roles)


def _make_execution_metadata() -> Callable[[], object]:
    namespace = globals()
    roles = _execution_definition()
    absent = object()
    names = tuple(
        name
        for name in namespace
        if not name.startswith("__") and name not in {"_execution_metadata", "_EXECUTION_API"}
    )
    primitive_names = (
        "BaseException",
        "BaseExceptionGroup",
        "Exception",
        "SystemExit",
        "KeyboardInterrupt",
        "TimeoutError",
        "all",
        "any",
        "classmethod",
        "dict",
        "globals",
        "int",
        "isinstance",
        "len",
        "object",
        "property",
        "set",
        "staticmethod",
        "str",
        "sum",
        "tuple",
        "type",
        "vars",
        "zip",
    )
    bindings = tuple((name, namespace.get(name, absent)) for name in (*names, *primitive_names))
    classes = (
        NativePaperExecution,
        _UnavailableLegacySettlement,
        _NativeUncertainty,
        _NativeOccupancy,
        NativePaperPlans,
        NativePaperEntryPublication,
        NativePaperEntryAdmission,
        NativePaperOrderRecords,
        NativePaperContractPrices,
        NativePaperSettings,
        IntentIntake,
        ExecEngine,
        MarketHub,
        NativePaperFinancialSource,
        NativePaperInputs,
        paper_inputs.NativePaperInputParts,
        EventSubscription,
    )
    layouts = tuple(
        (
            kind,
            kind.__mro__,
            tuple(vars(kind).items())
            + tuple(
                (name, vars(kind).get(name, absent))
                for name in (
                    "__dict__",
                    "__getattribute__",
                    "__getattr__",
                    "__new__",
                    "__setattr__",
                    "__delattr__",
                    "__hash__",
                    "__eq__",
                )
            ),
        )
        for kind in classes
    )
    dependency_classes = (
        (vars(paper_inputs), "NativePaperInputParts", paper_inputs.NativePaperInputParts),
    )
    dependency_functions = (
        (vars(paper_inputs), "_financial_owner", paper_inputs._financial_owner),  # noqa: SLF001 -- Original defining input owner.
        (
            vars(paper_inputs),
            "require_native_paper_inputs",
            paper_inputs.require_native_paper_inputs,
        ),
    )
    native_any, native_len, native_zip, native_vars = any, len, zip, vars
    error = NativePaperExecutionUnavailable

    def current() -> None:
        if native_any(namespace.get(name, absent) is not value for name, value in bindings):
            raise error("PAPER_EXECUTION_ORIGINAL_DEFINITION_REQUIRED")
        if native_any(
            scope.get(name) is not original for scope, name, original in dependency_classes
        ):
            raise error("PAPER_EXECUTION_ORIGINAL_CLASS_REQUIRED")
        if native_any(home.get(name) is not fn for home, name, fn in dependency_functions):
            raise error("PAPER_EXECUTION_ORIGINAL_INPUT_HELPER_REQUIRED")
        if native_any(
            kind.__mro__ != mro
            or native_any(
                native_vars(kind).get(name, absent) is not original for name, original in slots
            )
            for kind, mro, slots in layouts
        ):
            raise error("PAPER_EXECUTION_ORIGINAL_CLASS_REQUIRED")
        if native_any(
            fn.__code__ is not code
            or fn.__globals__ is not home
            or fn.__closure__ is not cells
            or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not keywords
            or native_len(fn.__closure__ or ()) != native_len(values)
            or native_any(
                cell.cell_contents is not value
                for cell, value in native_zip(fn.__closure__ or (), values, strict=True)
            )
            or native_len(fn.__kwdefaults__ or {}) != native_len(items)
            or native_any((fn.__kwdefaults__ or {}).get(name) is not value for name, value in items)
            for fn, code, home, cells, values, defaults, keywords, items in roles
        ):
            raise error("PAPER_EXECUTION_ORIGINAL_DEFINITION_REQUIRED")

    current_code, current_home, current_cells = (
        current.__code__,
        current.__globals__,
        current.__closure__,
    )
    current_values = tuple(cell.cell_contents for cell in current_cells or ())

    def checked() -> object:
        if (
            current.__code__ is not current_code
            or current.__globals__ is not current_home
            or current.__closure__ is not current_cells
            or current.__defaults__ is not None
            or current.__kwdefaults__ is not None
        ):
            raise error("PAPER_EXECUTION_ORIGINAL_CHECKER_REQUIRED")
        for cell, expected in native_zip(current_cells or (), current_values, strict=True):
            if cell.cell_contents is not expected:
                raise error("PAPER_EXECUTION_ORIGINAL_CHECKER_REQUIRED")
        current()
        return None

    return checked


_execution_metadata = _make_execution_metadata()


_EXECUTION_API = (
    ("construct", _construct_execution),
    ("start", NativePaperExecution.start),
    ("recover", vars(NativePaperExecution)["_recover_before_s9"]),
    ("close", NativePaperExecution.close),
    ("drain", vars(NativePaperExecution)["_drain"]),
    ("require", _require_execution),
    ("state", _execution_state),
    ("submit", NativePaperExecution.submit),
    ("evaluate", NativePaperExecution.evaluate),
    ("prepare_settings", NativePaperExecution.prepare_settings),
)
