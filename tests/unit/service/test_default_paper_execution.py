"""Genuine native Service/Hub/primary owner; only external peers supply DATA."""

from __future__ import annotations

import _asyncio
import _thread
import asyncio
import json
import sys
import time
from contextlib import AsyncExitStack, asynccontextmanager, contextmanager, nullcontext, suppress
from types import BuiltinFunctionType, CodeType, FunctionType, MemberDescriptorType
from typing import TYPE_CHECKING, Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.fake_exchange import Recorded, Reply, json_reply
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.marketdata.support import run_async
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.service import test_native_paper_initial_state as initial_cases
from tests.unit.service import test_native_paper_inputs as input_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_service as service_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from trader.adapters.binance.market_client import BinanceMarketClient
from trader.execution import dispatch as original_dispatch
from trader.execution.engine import ExecEngine, ExecStatus
from trader.execution.settings_writes import SettingsVerdict
from trader.marketdata.refresh import UniverseRefresher
from trader.marketdata.session import MarketHub, MarketSession
from trader.marketdata.universe import UniverseTracker, UniverseUpdate
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import NativePaperRiskRepository
from trader.risk.paper_config import NativePaperConfigurationOwner
from trader.store.audit_db import AuditLog
from trader.store.repos.events import read_events
from trader.store.repos.paper import PaperRepository
from trader.store.repos.paper_risk import PAPER_RISK_EVENT_KIND, PaperRiskEvent
from trader.sys.power.boot import read_boot_id
from trader.sys.service import paper_execution, paper_financial_source, paper_service
from trader.sys.service.paper_clock import NativePaperClockBundle
from trader.sys.service.paper_entry import NativePaperEntryAdmission
from trader.sys.service.paper_execution import NativePaperExecution, NativePaperExecutionUnavailable
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader.sys.service.paper_service import (
    NativePaperService,
    NativePaperServiceRecoveryHeldError,
    NativePaperServiceUnavailableError,
)
from trader.sys.service.retained_job import RetainedJob
from trader_domain.candles import parse_timeframe
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import OrderState
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import plain_object
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Iterator
    from pathlib import Path
    from threading import Event

    from trader.store.connection import WriterConnection


class _OriginalUniverseProducerObservation:
    def __init__(self, owner: NativePaperExecution) -> None:
        """Observe original producer DATA; task identities label rows and grant nothing."""
        self.row_limit, self.child_limit = (8, 16)
        self.native_type, self.native_get, self.native_len, self.native_tuple = (
            type,
            object.__getattribute__,
            len,
            tuple,
        )
        self.is_a, self.next_item, self.any_item, self.enumerate_items = (
            isinstance,
            next,
            any,
            enumerate,
        )
        self.dict_get, self.starts, self.reverse = (dict.get, str.startswith, reversed)
        current_task, thread_ident = (
            vars(_asyncio).get("current_task"),
            vars(_thread).get("get_ident"),
        )
        self.current_task: BuiltinFunctionType | None = (
            current_task
            if isinstance(current_task, BuiltinFunctionType) and current_task.__self__ is _asyncio
            else None
        )
        self.thread_ident: BuiltinFunctionType | None = (
            thread_ident
            if isinstance(thread_ident, BuiltinFunctionType) and thread_ident.__self__ is _thread
            else None
        )
        self.loop = asyncio.get_running_loop()
        self.native_lookup = self.current_task is not None and self.thread_ident is not None
        self.loop_thread = (
            self.thread_ident() if self.native_lookup and self.thread_ident is not None else None
        )
        self.hub = self.owned_field(owner, NativePaperExecution, "_hub")
        self.session = self.owned_field(self.hub, MarketHub, "_session")
        self.owner_valid = (
            self.owned_field(owner, NativePaperExecution, "_loop") is self.loop
            and self.native_type(self.session) is MarketSession
        )
        self.task_kind, self.error_kind, self.update_kind = (
            _asyncio.Task,
            MarketRestError,
            UniverseUpdate,
        )
        self.descriptor_kind, self.builtin_kind = (MemberDescriptorType, BuiltinFunctionType)
        self.ready_code = MarketHub.wait_until_ready.__code__
        self.codes = (
            UniverseRefresher.read_once.__code__,
            BinanceMarketClient._fail.__code__,
            UniverseTracker.update.__code__,
            MarketSession._guard.__code__,
        )
        self.names = ("READ_ONCE", "REST_FAILURE", "UPDATE", "JOB_HANDLED")
        self.exception_labels = (
            (MarketRestError, "MarketRestError"),
            (ValueError, "ValueError"),
            (TypeError, "TypeError"),
            (RuntimeError, "RuntimeError"),
            (AssertionError, "AssertionError"),
            (asyncio.CancelledError, "CancelledError"),
        )
        self.fault_labels = self.native_tuple((fault, fault.value) for fault in MarketRestFault)
        self.venues = ((ContractVenue.USD_M, "USD_M"), (ContractVenue.COIN_M, "COIN_M"))
        venue_slot, initial_slot = (
            vars(self.update_kind).get("venue"),
            vars(self.update_kind).get("initial"),
        )
        self.venue_slot = venue_slot if isinstance(venue_slot, MemberDescriptorType) else None
        self.initial_slot = initial_slot if isinstance(initial_slot, MemberDescriptorType) else None
        self.optional_fields = ("http_status", "retry_after_ns", "asked_wait_s", "exchange_code")
        self.rows: list[tuple[int, str, object, tuple[object, ...]]] = []
        self.seen, self.retained, self.invalid = ([0] * 4, [0] * 4, [0] * 4)
        self.paper_tasks: tuple[object, ...] = ()
        self.wait_seen, self.callback_errors, self.snapshot = (0, 0, "NOT_CAPTURED")
        self.monitor, self.emit, self.represent, self.active_exception = (
            sys.monitoring,
            print,
            repr,
            sys.exception,
        )
        (
            self.use_tool,
            self.set_local,
            self.get_local,
            self.set_global,
            self.get_global,
            self.register,
            self.free_tool,
            self.get_tool,
        ) = (
            self.monitor.use_tool_id,
            self.monitor.set_local_events,
            self.monitor.get_local_events,
            self.monitor.set_events,
            self.monitor.get_events,
            self.monitor.register_callback,
            self.monitor.free_tool_id,
            self.monitor.get_tool,
        )
        self.start_event, self.return_event, self.unwind_event, self.handled_event = (
            self.monitor.events.PY_START,
            self.monitor.events.PY_RETURN,
            self.monitor.events.PY_UNWIND,
            self.monitor.events.EXCEPTION_HANDLED,
        )
        self.callback_error_kinds = (
            AttributeError,
            LookupError,
            TypeError,
            ValueError,
            RuntimeError,
        )
        self.output_failure, self.range_items = suppress(BaseException), range
        self.before = self.native_tuple(self.get_tool(index) for index in self.range_items(6))
        self.tool = self.next_item(
            (index for index, value in self.enumerate_items(self.before) if value is None)
        )
        self.local_masks = self.native_tuple(
            (code, self.get_local(self.tool, code)) for code in (*self.codes, self.ready_code)
        )
        self.global_mask = self.get_global(self.tool)
        self.callbacks = (
            (self.start_event, self.entered),
            (self.return_event, self.returned),
            (self.unwind_event, self.unwound),
            (self.handled_event, self.handled),
        )
        self.old_callbacks: list[
            tuple[int, Callable[..., object] | None, Callable[..., object]]
        ] = []
        self.restoration_errors = 0

    def owned_field(self, value: object, kind: type[object], name: str) -> object:
        if self.native_type(value) is not kind:
            return None
        try:
            result: object = self.native_get(value, name)
        except (AttributeError, TypeError):
            return None
        else:
            return result

    def event_task(self) -> object:
        current_task, thread_ident = self.current_task, self.thread_ident
        if not self.native_lookup or thread_ident is None or current_task is None:
            return None
        if thread_ident() != self.loop_thread:
            return None
        found: object = current_task(loop=self.loop)
        return found

    def exception_label(self, error: object) -> str:
        return self.next_item(
            (label for kind, label in self.exception_labels if self.native_type(error) is kind),
            "OTHER_EXCEPTION",
        )

    def rest_failure(self, value: object) -> tuple[object, ...]:
        if self.native_type(value) is not self.error_kind:
            return ("INVALID_ERROR",)
        arguments, fields = (self.native_get(value, "args"), self.native_get(value, "__dict__"))
        if (
            self.native_type(arguments) is not tuple
            or self.native_len(arguments) != 1
            or self.native_type(arguments[0]) is not str
            or (self.native_type(fields) is not dict)
        ):
            return ("INVALID_ERROR_DATA",)
        operation = self.next_item(
            (
                label
                for prefix, label in (
                    ("exchange_info:", "USD_M"),
                    ("coin_m_exchange_info:", "COIN_M"),
                )
                if self.starts(arguments[0], prefix)
            ),
            "OTHER_OPERATION",
        )
        if operation == "OTHER_OPERATION":
            return (operation,)
        if self.any_item(name not in fields for name in ("fault", *self.optional_fields)):
            return ("INVALID_ERROR_FIELDS",)
        fault = self.dict_get(fields, "fault")
        label = self.next_item(
            (name for kind, name in self.fault_labels if fault is kind), "UNKNOWN_FAULT"
        )
        values = self.native_tuple(self.dict_get(fields, name) for name in self.optional_fields)
        if self.any_item(
            value is not None and self.native_type(value) is not int for value in values
        ):
            return ("INVALID_ERROR_FIELDS",)
        return (operation, label, arguments[0], *values)

    def updated(self, value: object) -> tuple[object, ...]:
        if (
            self.native_type(value) is not self.update_kind
            or self.venue_slot is None
            or (self.initial_slot is None)
        ):
            return ("INVALID_UPDATE",)
        venue, initial = (
            self.venue_slot.__get__(value, self.update_kind),
            self.initial_slot.__get__(value, self.update_kind),
        )
        label = self.next_item(
            (name for kind, name in self.venues if venue is kind), "UNKNOWN_VENUE"
        )
        return (label, initial) if initial is True or initial is False else ("INVALID_UPDATE",)

    def record(self, role: int, event: str, value: object) -> None:
        self.seen[role] += 1
        if self.retained[role] == self.row_limit:
            return
        if event != "RETURN":
            data: tuple[object, ...] = (self.exception_label(value),)
        elif role == 0:
            data = (value,) if value is True or value is False else ("INVALID_RETURN",)
        else:
            data = self.rest_failure(value) if role == 1 else self.updated(value)
        if (
            data
            and self.native_type(data[0]) is str
            and data[0]
            in (
                "INVALID_RETURN",
                "INVALID_ERROR",
                "INVALID_ERROR_DATA",
                "INVALID_ERROR_FIELDS",
                "INVALID_UPDATE",
            )
        ):
            self.invalid[role] += 1
        self.rows.append((role, event, self.event_task(), data))
        self.retained[role] += 1

    def entered(self, actual: CodeType, _offset: int) -> None:
        if actual is not self.ready_code:
            return
        self.wait_seen += 1
        if self.wait_seen != 1:
            self.snapshot, self.paper_tasks = ("MULTIPLE_WAITS", ())
            return
        try:
            if not self.owner_valid or self.event_task() is None:
                self.snapshot = "INVALID_OWNER_OR_LOOKUP"
                return
            children = self.native_get(self.session, "_children")
            if (
                self.native_type(children) is not list
                or not 0 < self.native_len(children) <= self.child_limit
            ):
                self.snapshot = "INVALID_CHILDREN"
                return
            copied = self.native_tuple(children)
            if self.any_item(self.native_type(task) is not self.task_kind for task in copied):
                self.snapshot = "INVALID_TASK_KIND"
                return
            self.paper_tasks, self.snapshot = (copied, "CAPTURED_ORIGINAL_CHILDREN")
        except self.callback_error_kinds:
            self.callback_errors += 1
            self.snapshot = "CAPTURE_FAILED"

    def returned(self, actual: CodeType, _offset: int, value: object) -> None:
        role = self.next_item(
            (index for index, code in self.enumerate_items(self.codes[:3]) if actual is code), None
        )
        if role is None:
            return
        try:
            self.record(role, "RETURN", value)
        except self.callback_error_kinds:
            self.callback_errors += 1

    def unwound(self, actual: CodeType, _offset: int, error: BaseException) -> None:
        if actual is not self.codes[0] and actual is not self.codes[2]:
            return
        try:
            self.record(0 if actual is self.codes[0] else 2, "UNWIND", error)
        except self.callback_error_kinds:
            self.callback_errors += 1

    def handled(self, actual: CodeType, _offset: int, error: BaseException) -> None:
        if actual is not self.codes[3]:
            return
        try:
            self.record(3, "HANDLED", error)
        except self.callback_error_kinds:
            self.callback_errors += 1

    def restore(self, operation: object, *arguments: object) -> object:
        try:
            if not callable(operation):
                self.restoration_errors += 1
                return None
            result: object = operation(*arguments)
        except self.callback_error_kinds:
            self.restoration_errors += 1
            return None
        else:
            return result

    def arm(self) -> None:
        self.use_tool(self.tool, "original-universe-producer-data")
        for event, callback in self.callbacks:
            self.old_callbacks.append((event, self.register(self.tool, event, callback), callback))
        self.set_local(self.tool, self.ready_code, self.local_masks[-1][1] | self.start_event)
        for code, old in self.local_masks[:3]:
            self.set_local(self.tool, code, old | self.return_event)
        self.set_global(
            self.tool,
            self.global_mask | self.unwind_event | self.handled_event,
        )

    def close(self, original_failure: BaseException | None) -> None:
        self.restore(self.set_global, self.tool, self.global_mask)
        for code, old in self.local_masks:
            self.restore(self.set_local, self.tool, code, old)
        for event, old_callback, installed in self.reverse(self.old_callbacks):
            displaced = self.restore(self.register, self.tool, event, old_callback)
            if displaced is not installed:
                self.restoration_errors += 1
        if self.restore(self.get_global, self.tool) != self.global_mask:
            self.restoration_errors += 1
        for code, old in self.local_masks:
            if self.restore(self.get_local, self.tool, code) != old:
                self.restoration_errors += 1
        self.restore(self.free_tool, self.tool)
        tool_restored = (
            self.native_tuple(self.get_tool(index) for index in self.range_items(6)) == self.before
        )
        detached = self.native_tuple(
            (
                (
                    self.names[role],
                    event,
                    "PAPER"
                    if self.snapshot == "CAPTURED_ORIGINAL_CHILDREN"
                    and self.any_item((task is owned for owned in self.paper_tasks))
                    else "UNATTRIBUTED",
                    data,
                )
                for role, event, task, data in self.rows
            )
        )
        with self.output_failure:
            self.emit(
                "NATIVE_UNIVERSE_PRODUCERS",
                self.represent(
                    (
                        self.wait_seen,
                        self.snapshot,
                        self.callback_errors,
                        self.native_tuple(self.seen),
                        self.native_tuple(
                            self.seen[i] - self.retained[i] for i in self.range_items(4)
                        ),
                        self.native_tuple(self.invalid),
                        self.restoration_errors,
                        tool_restored,
                        self.native_len(
                            self.native_tuple(row for row in detached if row[2] == "UNATTRIBUTED")
                        ),
                        detached,
                    )
                ),
            )
        if original_failure is None:
            assert not self.restoration_errors
            assert tool_restored


@contextmanager
def _observe_original_universe_producers(owner: NativePaperExecution) -> Iterator[None]:
    observation = _OriginalUniverseProducerObservation(owner)
    try:
        observation.arm()
        yield
    finally:
        observation.close(observation.active_exception())


_DIAG_RIGS: list[object] = []


_DIAG_SOURCES: list[object] = []


def _diag4_ints(value: object) -> dict[str, int]:
    found: dict[str, int] = {}
    if value is None:
        return found
    names = getattr(type(value), "__dataclass_fields__", None)
    if not isinstance(names, dict):
        return found
    for name in names:
        item = getattr(value, name, None)
        if type(item) is int:
            found[name] = item
    return found


def _diag5_field(value: object, name: str) -> object:
    try:
        found: object = object.__getattribute__(value, name)
    except (AttributeError, TypeError):
        return None
    return found


class _Diag5Attribution:
    """DIAG5 / S0 (never merged): unprofiled attribution of the start_execution window.

    One own sys.monitoring tool with LOCAL PY_START/PY_RETURN events only, on fixed original Code
    objects (PY_UNWIND is global-only on 3.14 and is not used: a start whose return never comes is
    counted UNKNOWN). Owners are labelled by identity against the actual public and execution
    hubs/sources, read from the ephemeral entry frame; no frame, argument or value is retained.
    One retained original SystemClock monotonic callable stamps every interval. A 50 ms poller
    reads the existing read-only verdict views; its rows are kept only on change, capped at 800.
    Every observer is retired in disarm(); the subject exception is preserved by the caller.
    """

    ROW_CAP = 800
    FAMILIES = ("resume", "source_complete", "run_pass", "ingest_handle")

    def __init__(self, service: object, owner: NativePaperExecution) -> None:
        from trader.marketdata.book_sync import BookSynchroniser  # noqa: PLC0415
        from trader.marketdata.candle_keeper import CandleKeeper  # noqa: PLC0415
        from trader.marketdata.candle_store import CandleStore  # noqa: PLC0415
        from trader.marketdata.ingest import FrameIngest  # noqa: PLC0415
        from trader.marketdata.publisher import VerdictPublisher  # noqa: PLC0415
        from trader.marketdata.state import MarketStateStore  # noqa: PLC0415
        from trader_domain.market_quality import InputKind  # noqa: PLC0415
        from trader_domain.market_source import _SourceOperations  # noqa: PLC0415

        self.loop_ident = _thread.get_ident()
        self.mono = owner._clock.monotonic_ns  # one retained original SystemClock callable
        self.monitor = sys.monitoring
        self.frame_of = sys._getframe
        self.wait_ns = owner._wait_ns
        self.keys = tuple(key.symbol for key in owner._keys)
        self.loop_lag_kind = InputKind.LOOP_LAG
        exec_hub = owner._hub
        runtime: Any = getattr(service, "market_runtime", None)
        exec_source = getattr(runtime, "native_source", None)
        public_source = _DIAG_SOURCES[-1] if _DIAG_SOURCES else None
        public_hub = _diag5_field(public_source, "_hub")
        self.hubs: tuple[tuple[str, object], ...] = (("exec", exec_hub), ("public", public_hub))
        self.sources = (("exec", exec_source), ("public", public_source))
        self.binding = {
            "exec_source_hub_is_exec_hub": _diag5_field(exec_source, "_hub") is exec_hub,
            "public_hub_present": public_hub is not None,
            "public_hub_is_exec_hub": public_hub is exec_hub,
            "public_source_is_exec_source": public_source is exec_source,
        }
        self.stores = tuple((label, _diag5_field(hub, "_store")) for label, hub in self.hubs)
        self.publishers = tuple(
            (label, _diag5_field(hub, "_publisher")) for label, hub in self.hubs
        )
        self.component_kinds = (
            (MarketStateStore, "store"),
            (VerdictPublisher, "publisher"),
            (CandleStore, "candle_store"),
            (CandleKeeper, "candle_keeper"),
            (BookSynchroniser, "book_sync"),
        )
        self.ops_kind, self.ingest_kind, self.publisher_kind = (
            _SourceOperations,
            FrameIngest,
            VerdictPublisher,
        )
        self.family_codes = (
            paper_execution._execution_resume.__code__,
            _SourceOperations._complete.__code__,
            VerdictPublisher.run_pass.__code__,
            FrameIngest.handle.__code__,
        )
        self.phase_codes = (
            ("hub.start", MarketHub.start.__code__),
            ("hub.wait_until_ready", MarketHub.wait_until_ready.__code__),
            ("execution._start", NativePaperExecution._start.__code__),
            ("execution._start_market", NativePaperExecution._start_market.__code__),
            ("execution._wait_public_keys", NativePaperExecution._wait_public_keys.__code__),
        )
        self.status = "NOT_ARMED"
        self.errors: list[str] = []
        self.tool: int | None = None
        self.preflight: dict[str, object] = {}
        self.first_start: dict[str, int] = {}
        self.start_rows: list[tuple[str, str, int]] = []
        self.phase = 0
        self.key_wait_cpu_ns: int | None = None
        self.stack: list[list[Any]] = []
        self.stats: dict[tuple[str, str, str, int], list[int]] = {}
        self.unknown = [0, 0, 0, 0]
        self.returns_without_start = [0, 0, 0, 0]
        self.other_thread = [0, 0, 0, 0]
        self.max_depth = 0
        self.callback_errors = 0
        self.t0 = self.t1 = 0
        self.cpu0 = self.cpu1 = 0
        self.counters_before: dict[str, dict[str, dict[str, int]]] = {}
        self.counters_after: dict[str, dict[str, dict[str, int]]] = {}
        self.polls, self.max_poll_gap_ns = (0, 0)
        self.last_poll: int | None = None
        self.rows: list[tuple[int, object]] = []
        self.rows_dropped = 0
        self.last_signature: object = None
        self.first_open: int | None = None
        self.lags: list[tuple[int, float]] = []
        self.outcome = "NO_EXCEPTION"

    def note(self, where: str, error: BaseException) -> None:
        if len(self.errors) < 12:
            self.errors.append(f"{where}:{type(error).__name__}:{str(error)[:120]}")

    def hub_counters(self, hub: object) -> dict[str, dict[str, int]]:
        found: dict[str, dict[str, int]] = {}
        if hub is None:
            return found
        for name, field in (
            ("store", "_store"),
            ("clock_sync", "_clock_sync"),
            ("book_sync", "_sync"),
            ("candles", "_candle_store"),
            ("keeper", "_candle_keeper"),
        ):
            try:
                found[name] = _diag4_ints(_diag5_field(_diag5_field(hub, field), "counters"))
            except Exception as error:  # noqa: BLE001 - diagnostic read only
                self.note(f"counters.{name}", error)
        try:
            found["publisher"] = {"passes": int(_diag5_field(_diag5_field(hub, "_publisher"), "passes"))}  # type: ignore[call-overload]
        except Exception as error:  # noqa: BLE001 - diagnostic read only
            self.note("counters.publisher", error)
        return found

    def label_of(self, family: int, slf: object) -> tuple[str, str]:
        if family == 0:
            return ("exec", "-")
        if family == 1:
            if type(slf) is not self.ops_kind:
                return ("?", "?")
            sink = _diag5_field(slf, "_sink")
            hub_label = next((label for label, src in self.sources if src is not None and sink is src), "other")
            component = _diag5_field(slf, "_owner")
            name = next((label for kind, label in self.component_kinds if type(component) is kind), "other")
            return (hub_label, name)
        if family == 2:
            return (next((label for label, pub in self.publishers if pub is not None and slf is pub), "other"), "-")
        store = _diag5_field(slf, "_store") if type(slf) is self.ingest_kind else None
        return (next((label for label, st in self.stores if st is not None and store is st), "other"), "-")

    def started(self, code: CodeType, _offset: int) -> None:
        try:
            if _thread.get_ident() != self.loop_ident:
                for index, original in enumerate(self.family_codes):
                    if code is original:
                        self.other_thread[index] += 1
                return
            now = self.mono()
            for index, original in enumerate(self.family_codes):
                if code is original:
                    slf = self.frame_of(1).f_locals.get("self")
                    hub_label, component = self.label_of(index, slf)
                    self.stack.append([index, hub_label, component, self.phase, now, 0])
                    self.max_depth = max(self.max_depth, len(self.stack))
                    return
            for label, original in self.phase_codes:
                if code is original:
                    slf = self.frame_of(1).f_locals.get("self")
                    hub_label = next((name for name, hub in self.hubs if hub is not None and slf is hub), "-")
                    if len(self.start_rows) < 32:
                        self.start_rows.append((label, hub_label, now))
                    if label not in self.first_start:
                        self.first_start[label] = now
                    if label == "execution._wait_public_keys" and self.phase == 0:
                        self.phase = 1
                        self.key_wait_cpu_ns = time.thread_time_ns()
                    return
        except Exception as error:  # noqa: BLE001 - diagnostic callback
            self.callback_errors += 1
            self.note("started", error)

    def returned(self, code: CodeType, _offset: int, _value: object) -> None:
        try:
            index = next((i for i, original in enumerate(self.family_codes) if code is original), None)
            if index is None:
                return
            if _thread.get_ident() != self.loop_ident:
                return
            now = self.mono()
            stack = self.stack
            if not any(entry[0] == index for entry in stack):
                self.returns_without_start[index] += 1
                return
            while stack[-1][0] != index:
                lost = stack.pop()
                self.unknown[lost[0]] += 1
            family, hub_label, component, phase, began, child = stack.pop()
            duration = now - began
            row = self.stats.setdefault((self.FAMILIES[family], hub_label, component, phase), [0, 0, 0, 0])
            row[0] += 1
            row[1] += duration
            row[2] += duration - child
            row[3] = max(row[3], duration)
            if stack:
                stack[-1][5] += duration
        except Exception as error:  # noqa: BLE001 - diagnostic callback
            self.callback_errors += 1
            self.note("returned", error)

    def arm(self) -> None:
        monitor = self.monitor
        self.counters_before = {label: self.hub_counters(hub) for label, hub in self.hubs}
        start_event, return_event = (monitor.events.PY_START, monitor.events.PY_RETURN)
        try:
            tool = next(i for i in range(6) if monitor.get_tool(i) is None)
            monitor.use_tool_id(tool, "diag5-attribution")
            self.tool = tool
            monitor.register_callback(tool, start_event, self.started)
            monitor.register_callback(tool, return_event, self.returned)
            for code in self.family_codes:
                monitor.set_local_events(tool, code, start_event | return_event)
            for _label, code in self.phase_codes:
                monitor.set_local_events(tool, code, start_event)
            self.preflight = {
                "python": sys.version.split()[0],
                "tool": tool,
                "family_masks_ok": all(
                    monitor.get_local_events(tool, code) == start_event | return_event
                    for code in self.family_codes
                ),
                "phase_masks_ok": all(
                    monitor.get_local_events(tool, code) == start_event for _l, code in self.phase_codes
                ),
                "global_mask": monitor.get_events(tool),
            }
            self.status = "ARMED"
        except Exception as error:  # noqa: BLE001 - diagnostic only
            self.note("arm", error)
            self.status = "ARM_FAILED"
        self.t0 = self.mono()
        self.cpu0 = time.thread_time_ns()

    def disarm(self, subject: BaseException | None) -> None:
        monitor = self.monitor
        self.t1 = self.mono()
        self.cpu1 = time.thread_time_ns()
        if self.tool is not None:
            try:
                for code in self.family_codes:
                    monitor.set_local_events(self.tool, code, 0)
                for _label, code in self.phase_codes:
                    monitor.set_local_events(self.tool, code, 0)
                monitor.register_callback(self.tool, monitor.events.PY_START, None)
                monitor.register_callback(self.tool, monitor.events.PY_RETURN, None)
                monitor.free_tool_id(self.tool)
                self.status = "RETIRED" if self.status == "ARMED" else self.status
            except Exception as error:  # noqa: BLE001 - diagnostic only
                self.note("disarm", error)
        for entry in self.stack:
            self.unknown[entry[0]] += 1
        self.stack.clear()
        self.counters_after = {label: self.hub_counters(hub) for label, hub in self.hubs}
        if subject is not None:
            text = subject.args[0] if subject.args and isinstance(subject.args[0], str) else ""
            self.outcome = f"{type(subject).__name__}:{text[:80]}"

    def global_fields(self, hub: object) -> object:
        if hub is None:
            return None
        view: Any = _diag5_field(hub, "_view")
        verdict = view.global_verdict()
        lag = next((item for item in verdict.inputs if item.kind is self.loop_lag_kind), None)
        return (
            str(verdict.state.value),
            tuple(str(reason.value) for reason in verdict.reasons[:6]),
            None
            if lag is None
            else (str(lag.state.value), lag.number("samples"), lag.number("loop_p99_ms")),
        )

    async def poll(self) -> None:
        exec_hub: Any = self.hubs[0][1]
        public_hub = self.hubs[1][1]
        while True:
            await asyncio.sleep(0.05)
            now = self.mono()
            self.polls += 1
            if self.last_poll is not None:
                self.max_poll_gap_ns = max(self.max_poll_gap_ns, now - self.last_poll)
            self.last_poll = now
            try:
                verdicts = []
                for symbol in self.keys:
                    verdict = exec_hub.view.verdict(symbol)
                    verdicts.append(
                        (
                            symbol,
                            verdict.gate_open is True,
                            str(verdict.state.value),
                            tuple(str(reason.value) for reason in verdict.reasons[:6]),
                        )
                    )
                    if verdict.gate_open is True and self.first_open is None:
                        self.first_open = now
                signature: object = (
                    tuple(verdicts),
                    self.global_fields(exec_hub),
                    self.global_fields(public_hub),
                )
            except Exception as error:  # noqa: BLE001 - diagnostic read only
                signature = ("ERR", type(error).__name__, str(error)[:80])
            if signature != self.last_signature:
                self.last_signature = signature
                if len(self.rows) < self.ROW_CAP:
                    self.rows.append((now, signature))
                else:
                    self.rows_dropped += 1

    async def sample_lag(self) -> None:
        while True:
            began = self.mono()
            await asyncio.sleep(0.05)
            ended = self.mono()
            self.lags.append((ended, (ended - began) / 1e9 - 0.05))

    def report(self) -> None:  # noqa: C901, PLR0912, PLR0915 - one bounded diagnostic print
        emit = print
        wall_ns = self.t1 - self.t0
        start_ns = self.first_start.get("execution._start")
        deadline_ns = None if start_ns is None else start_ns + self.wait_ns
        key_ns = self.first_start.get("execution._wait_public_keys")
        hub_start = next((when for label, hub, when in self.start_rows if label == "hub.start" and hub == "exec"), None)

        def off(value: int | None) -> str:
            if value is None:
                return "never"
            text = f"t0+{(value - self.t0) / 1e9:.3f}s"
            if deadline_ns is not None:
                text += f" (deadline{(value - deadline_ns) / 1e9:+.3f}s)"
            return text

        emit("DIAG5_STATUS", self.status, "outcome", self.outcome, "errors", self.errors,
             "callback_errors", self.callback_errors, flush=True)
        emit("DIAG5_PREFLIGHT", self.preflight, "binding", self.binding, flush=True)
        phase0_wall = (key_ns if key_ns is not None else self.t1) - self.t0
        phase1_wall = 0 if key_ns is None else self.t1 - key_ns
        cpu_key = self.key_wait_cpu_ns
        emit(
            "DIAG5_WINDOW",
            {
                "wall_s": round(wall_ns / 1e9, 3),
                "wait_ns": self.wait_ns,
                "deadline": off(deadline_ns),
                "pre_key_wall_s": round(phase0_wall / 1e9, 3),
                "key_wait_wall_s": round(phase1_wall / 1e9, 3),
                "loop_cpu_s": round((self.cpu1 - self.cpu0) / 1e9, 3),
                "loop_cpu_pre_key_s": None if cpu_key is None else round((cpu_key - self.cpu0) / 1e9, 3),
                "loop_cpu_key_wait_s": None if cpu_key is None else round((self.cpu1 - cpu_key) / 1e9, 3),
                "max_depth": self.max_depth,
                "unknown": dict(zip(self.FAMILIES, self.unknown, strict=True)),
                "returns_without_start": dict(zip(self.FAMILIES, self.returns_without_start, strict=True)),
                "other_thread_starts": dict(zip(self.FAMILIES, self.other_thread, strict=True)),
            },
            flush=True,
        )
        for label, hub, when in self.start_rows:
            emit("DIAG5_PHASE", label, hub, off(when), flush=True)
        walls = (phase0_wall, phase1_wall)
        for (family, hub, component, phase), (count, total, exclusive, longest) in sorted(self.stats.items()):
            wall = walls[phase]
            emit(
                f"DIAG5_FAMILY {family} hub={hub} part={component} phase={'key_wait' if phase else 'pre_key'}"
                f" n={count} sum_s={total / 1e9:.3f} excl_s={exclusive / 1e9:.3f}"
                f" mean_ms={total / count / 1e6:.3f} max_ms={longest / 1e6:.1f}"
                f" incl_per_wall_s={(total / wall) if wall > 0 else 0:.3f}"
                f" excl_per_wall_s={(exclusive / wall) if wall > 0 else 0:.3f}",
                flush=True,
            )
        emit("DIAG5_KEY_FIRST_GATE_OPEN", off(self.first_open), "polls", self.polls,
             "max_poll_gap_s", round(self.max_poll_gap_ns / 1e9, 3), "rows", len(self.rows),
             "rows_dropped", self.rows_dropped, flush=True)
        for when, signature in self.rows:
            emit("DIAG5_VERDICT", off(when), signature, flush=True)
        for label in sorted(set(self.counters_before) | set(self.counters_after)):
            for group in sorted(set(self.counters_before.get(label, {})) | set(self.counters_after.get(label, {}))):
                before = self.counters_before.get(label, {}).get(group, {})
                after = self.counters_after.get(label, {}).get(group, {})
                delta = {name: value - before.get(name, 0) for name, value in after.items() if value != before.get(name, 0)}
                emit("DIAG5_COUNTERS", label, group, "delta", delta, flush=True)
        lags = self.lags

        def summary(rows: list[tuple[int, float]]) -> dict[str, object]:
            values = sorted(lag for _when, lag in rows)
            return {
                "n": len(values),
                "max_s": round(values[-1], 3) if values else None,
                "p99_s": round(values[max(0, -(-99 * len(values) // 100) - 1)], 3) if values else None,
                "over_1_s": sum(1 for lag in values if lag > 1.0),
                "over_2_s": sum(1 for lag in values if lag > 2.0),
            }

        emit(
            "DIAG5_LAG",
            {
                "all": summary(lags),
                "since_exec_hub_start": summary([row for row in lags if hub_start is not None and row[0] >= hub_start]),
                "key_wait": summary([row for row in lags if key_ns is not None and row[0] >= key_ns]),
                "top8": [(off(when), round(lag, 3)) for when, lag in sorted(lags, key=lambda row: -row[1])[:8]],
            },
            flush=True,
        )


@asynccontextmanager
async def _owner_case(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    declared: bool = False,
    two_keys: bool = False,
) -> AsyncIterator[tuple[NativePaperService, NativePaperExecution]]:
    with loopback_rig() as rig, peer.LoopbackStreams() as streams:
        _DIAG_RIGS.append(rig)
        assert isinstance(rig.clock, SystemClock)
        async with (
            input_cases._offloop_actual_core(tmp_path, rig.clock) as (settings, store, _core),
            service_cases._public(rig, streams, monkeypatch) as (source, parts, wiring),
        ):
            _DIAG_SOURCES.append(source)
            with _extra_key_profile(rig) if two_keys else nullcontext():
                service = NativePaperService(
                    settings,
                    store,
                    public_source=source,
                    public_parts=parts,
                    wiring=wiring,
                    keys=(service_cases.BTC, InstrumentKey(ContractVenue.USD_M, "ETHUSDT"))
                    if two_keys
                    else (service_cases.BTC,),
                )
                try:
                    runtime = await service.start()
                    if runtime is None:
                        startup = service._startup
                        assert type(startup) is asyncio.Task
                        runtime = await asyncio.shield(startup)
                        assert service._startup is startup
                    assert type(runtime) is NativePaperRuntime
                    assert service.runtime is runtime
                    owner = service._execution
                    assert type(owner) is NativePaperExecution
                    assert service.preview_inputs is not None
                    preview = service.preview_inputs
                    assert preview is not None
                    assert owner.risk is preview.risk
                    initial = (rig, streams, settings, store)
                    with (
                        _genuine_market_peer(initial, service) if declared else nullcontext(),
                        _extra_key_market(initial, monkeypatch) if two_keys else nullcontext(),
                    ):
                        yield service, owner
                finally:
                    await service.close()


@contextmanager
def _extra_key_profile(rig: object) -> Iterator[None]:
    from tests.unit.binance_read.rig import LoopbackRig  # noqa: PLC0415

    assert type(rig) is LoopbackRig
    path = "/fapi/v1/fundingRate"
    previous = rig.futures.routes[path]
    anchor = rig.futures.server_time_ms() - 60_000

    def funding(message: Recorded) -> Reply:
        if message.query.get("symbol") != "ETHUSDT":
            return previous(message)
        return json_reply(
            [
                {
                    "symbol": "ETHUSDT",
                    "fundingTime": anchor - peer.HOUR_MS,
                    "fundingRate": "0.0001",
                    "rateType": "Regular",
                },
                {
                    "symbol": "ETHUSDT",
                    "fundingTime": anchor,
                    "fundingRate": "0.0001",
                    "rateType": "Regular",
                },
            ]
        )

    rig.futures.route(path, funding)
    try:
        yield
    finally:
        rig.futures.route(path, previous)


@contextmanager
def _extra_key_market(
    initial: initial_cases.InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    rig = initial[0]
    previous = {
        path: rig.futures.routes[path]
        for path in ("/fapi/v1/depth", "/fapi/v1/klines", "/fapi/v1/ticker/24hr")
    }
    top, mark = actor_cases._declared_universe_payloads(rig.futures.server_time_ms())["ETHUSDT", 1]
    update_id = top["u"]
    assert isinstance(update_id, int)
    revision = [int(update_id) + 1_000_000]
    sockets: dict[int, tuple[dict[str, int], int]] = {}
    original_frame, original_frames = peer.synthetic_frame, peer.synthetic_frames
    bid, ask = str(top["b"]), str(top["a"])

    def route(message: Recorded) -> Reply:
        if message.query.get("symbol") != "ETHUSDT":
            return previous[message.path](message)
        now = rig.futures.server_time_ms()
        if message.path.endswith("depth"):
            return json_reply(
                {
                    "lastUpdateId": revision[0],
                    "E": now,
                    "T": now,
                    "bids": [[bid, "100"]],
                    "asks": [[ask, "100"]],
                }
            )
        if message.path.endswith("24hr"):
            return json_reply(
                {
                    "symbol": "ETHUSDT",
                    "quoteVolume": "1000000000",
                    "lastPrice": str(mark["p"]),
                    "openTime": now - 86400000,
                    "closeTime": now,
                }
            )
        frame = parse_timeframe(message.query["interval"])
        assert frame is not None
        width, count = frame.milliseconds, int(message.query["limit"])
        end = int(message.query.get("endTime", str(now)))
        last = (end // width - (0 if "endTime" in message.query else 1)) * width
        return json_reply(
            [
                [
                    tick,
                    bid,
                    ask,
                    bid,
                    bid,
                    "100",
                    tick + width - 1,
                    "100000",
                    10,
                    "50",
                    "50000",
                    "0",
                ]
                for tick in range(last - (count - 1) * width, last + width, width)
            ]
        )

    def frame(name: str, now: int, counter: int) -> str | None:
        if name == "ethusdt@bookTicker":
            return json.dumps(
                {"stream": name, "data": {**top, "u": revision[0], "E": now, "T": now}}
            )
        if name == "ethusdt@depth@100ms":
            prior = sockets[-1][1]
            return json.dumps(
                {
                    "stream": name,
                    "data": {
                        "e": "depthUpdate",
                        "s": "ETHUSDT",
                        "ps": "ETHUSDT",
                        "st": 1,
                        "U": prior + 1,
                        "u": revision[0],
                        "pu": prior,
                        "E": now,
                        "T": now,
                        "b": [],
                        "a": [],
                    },
                }
            )
        if name == "ethusdt@kline_1m":
            opened = (now // 60000 - 1) * 60000
            return json.dumps(
                {
                    "stream": name,
                    "data": {
                        "e": "kline",
                        "E": now,
                        "s": "ETHUSDT",
                        "st": 1,
                        "k": {
                            "t": opened,
                            "T": opened + 59999,
                            "s": "ETHUSDT",
                            "i": "1m",
                            "f": 1,
                            "L": 10,
                            "o": bid,
                            "c": bid,
                            "h": ask,
                            "l": bid,
                            "v": "100",
                            "n": 10,
                            "x": True,
                            "q": "100000",
                            "V": "50",
                            "Q": "50000",
                            "B": "0",
                        },
                    },
                }
            )
        return original_frame(name, now, counter)

    def frames(names: list[str], now: int, counters: dict[str, int]) -> list[str]:
        old = sockets.get(id(counters), (counters, revision[0]))[1]
        sockets[-1] = (counters, old)
        revision[0] += 1
        result = original_frames(names, now, counters)
        sockets[id(counters)] = (counters, revision[0])
        return _same_eth_aggregate(result, revision[0])

    with monkeypatch.context() as mutation:
        for path in previous:
            rig.futures.route(path, route)
        mutation.setattr(peer, "synthetic_frame", frame)
        mutation.setattr(peer, "synthetic_frames", frames)
        try:
            yield
        finally:
            for path, handler in previous.items():
                rig.futures.route(path, handler)


def _same_eth_aggregate(wires: list[str], revision: int) -> list[str]:
    output: list[str] = []
    for wire in wires:
        document = json.loads(wire)
        if document["stream"] == "!bookTicker" and document["data"]["s"] == "ETHUSDT":
            document["data"]["u"] = revision
            output.append(json.dumps(document))
        else:
            output.append(wire)
    return output


def test_service_constructs_same_preview_primary_without_starting_or_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, owner):
            runtime = service.runtime
            market = service.market_runtime
            assert runtime is not None
            assert market is not None
            assert not market.hub.running
            assert not owner.started
            assert service.quote_inputs is not None
            assert service.quote_inputs._cache == {}
            paper = runtime._paper
            assert paper is not None
            before = await paper.native_flat_history()
            assert await service.start() is runtime
            assert service.execution == (owner._started, owner.pending)
            preview = service.preview_inputs
            assert preview is not None
            assert owner.risk is preview.risk
            after_paper = runtime._paper
            assert after_paper is not None
            after = await after_paper.native_flat_history()
            assert after.scopes == before.scopes
            assert after.latest == before.latest
            assert after.financial == before.financial
            assert after.risk == before.risk
            assert after.fingerprint == before.fingerprint

    run_async(scenario())


def test_owner_start_uses_actual_native_hub_and_all_selected_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            await service.start_execution()
            market = service.market_runtime
            assert market is not None
            assert market.hub.running
            assert owner.started
            preview = service.preview_inputs
            assert preview is not None
            assert {key.symbol for key in preview.parts.keys} <= set(market.hub.watched)
            assert owner._subscription is not None
            assert owner._subscription.symbols == frozenset(
                key.symbol for key in preview.parts.keys
            )
            assert service.execution == (owner._started, owner.pending)
            assert owner._records is owner._engine._orders
            assert owner._records is owner._engine._journal
            assert owner._records is owner._engine._settlement
            assert owner._engine._intake is owner._intake
            assert owner._intake._risk_gate is owner.risk

    run_async(scenario())


def test_cancelled_start_observer_retains_actual_hub_task_until_released(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            await owner._lock.acquire()
            original = owner._hub
            observer = asyncio.create_task(service.start_execution())
            try:
                # The original retained startup is registered before its first await.
                await asyncio.sleep(0)
                assert owner._startup is not None
                observer.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await observer
                assert owner._startup is not observer
                assert not owner._startup.cancelled()
                assert original is owner._hub
            finally:
                owner._lock.release()
                await owner.close()
            assert owner._startup.done()
            assert owner.pending == 0

    run_async(scenario())


@pytest.mark.parametrize("damage", ["owner", "hub", "preview"])
def test_foreign_execution_inputs_refuse_before_donated_getter_and_restore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, owner):
            calls: list[str] = []

            class Donor:
                def __getattr__(self, name: str) -> object:
                    calls.append(name)
                    raise AssertionError("foreign getter executed")

            subject: object
            values = (owner._runtime, owner._preview, owner._bundle, owner._financial, owner._hub)
            supplied = list(values)
            if damage == "owner":
                subject = Donor()
            else:
                subject = owner
                supplied[1 if damage == "preview" else 4] = Donor()
            operation = vars(paper_execution)["_require_execution"]
            assert isinstance(operation, FunctionType)
            with pytest.raises(NativePaperExecutionUnavailable):
                operation(subject, *supplied)
            assert calls == []
            assert service.execution == (owner._started, owner.pending)
            preview = service.preview_inputs
            assert preview is not None
            assert owner.risk is preview.risk

    run_async(scenario())


def test_original_market_call_is_outside_read_scope_and_before_intake(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, owner):
            preview = service.preview_inputs
            assert preview is not None
            assert preview._pending == {}
            original = paper_financial_source.NativePaperFinancialSource.observe_flat_market
            assert type(original) is FunctionType
            assert owner._financial is service._financial
            assert owner._repository is owner.risk._repository
            assert owner._plans._owned().risk is owner.risk
            assert owner._plans._owned().source is owner._origin
            repository = owner._repository
            assert isinstance(repository, NativePaperRiskRepository)
            snapshot = repository.machine_snapshot()
            assert not snapshot.orders
            assert not snapshot.dispatches
            assert not snapshot.dispatch_states
            assert owner._repository.read(RiskBook.PAPER) is not None
            assert owner._last_market is None

    run_async(scenario())


@contextmanager
def _genuine_market_peer(
    initial: initial_cases.InitialInputs, service: NativePaperService
) -> Iterator[None]:
    runtime, preview, bundle = service.runtime, service.preview_inputs, service.clock_bundle
    assert runtime is not None
    assert preview is not None
    assert bundle is not None
    financial = service._financial
    assert type(financial) is paper_financial_source.NativePaperFinancialSource
    repository = runtime.require_started_repository()
    paper = runtime._paper
    assert type(paper) is PaperRepository
    origin = paper_financial_source._CHECK_SOURCE(financial)
    case = initial_cases.InitialCase(
        runtime,
        repository,
        paper,
        financial,
        bundle,
        service._inputs.wiring,
        service._inputs.public_source,
        origin.funding,
        [True],
        [False],
    )
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    configured = repository.paper_configuration(RiskBook.PAPER)
    assert type(configured) is NativePaperConfigurationOwner
    actual = read_cases._Active(case, snapshot, configured)
    with (
        actor_cases._declared_history_peer(initial),
        actor_cases._declared_native_streams(actual, initial),
        actor_cases._declared_quote_statistics_peer(initial),
    ):
        yield


def _actual_new_intent(owner: NativePaperExecution) -> TradeIntent:
    document = plain_object(on_book(entry_case(), RiskBook.PAPER)[0])
    document["created_utc_ns"] = owner._clock.now_utc_ns()
    return TradeIntent.model_validate_json(canonical_bytes(document), strict=True)


def test_real_market_observation_precedes_original_intake_and_keeps_same_financial_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            preview, runtime = service.preview_inputs, service.runtime
            assert preview is not None
            assert runtime is not None
            risk = preview.risk
            await service.start_execution()
            deadline = preview.parts.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            intent = _actual_new_intent(owner)
            result = await service.evaluate(intent, deadline_ns=deadline)
            assert result.answer is not None
            assert owner.risk is risk
            assert owner._last_market is not None
            assert owner._last_market.transition.operation == "MARKET"
            assert preview._pending == {}
            assert owner._repository is runtime.require_started_repository()
            assert owner._financial is service._financial
            assert all(task.done() for task in owner._requests)

    run_async(scenario())


@pytest.mark.parametrize("field", ["_hub", "_preview", "_financial"])
def test_same_issued_owner_replacement_refuses_before_donor_and_restores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, owner):
            calls: list[str] = []

            class Donor:
                def __getattr__(self, name: str) -> object:
                    calls.append(name)
                    raise AssertionError("damaged original owner used a donor")

            original = vars(owner)[field]
            try:
                vars(owner)[field] = Donor()
                with pytest.raises(NativePaperExecutionUnavailable):
                    _ = service.execution
                assert calls == []
            finally:
                vars(owner)[field] = original
            preview = service.preview_inputs
            assert preview is not None
            assert owner.risk is preview.risk

    run_async(scenario())


def test_original_constructor_code_donation_refuses_before_body_and_restores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, owner):
            original = paper_execution.NativePaperExecution.__init__
            original_code = original.__code__
            calls: list[bool] = []

            def donor(*_args: object, **_kwargs: object) -> None:
                globals()["_PAPER_EXECUTION_TEST_CALLS"].append(True)

            with monkeypatch.context() as mutation:
                mutation.setitem(vars(paper_execution), "_PAPER_EXECUTION_TEST_CALLS", calls)
                mutation.setattr(original, "__code__", donor.__code__)
                with pytest.raises(NativePaperExecutionUnavailable):
                    _ = service.execution
                assert calls == []
            assert original.__code__ is original_code
            assert service.execution == (owner._started, owner.pending)

    run_async(scenario())


@contextmanager
def _pause_request_market(owner: NativePaperExecution) -> Iterator[tuple[Event, Event]]:
    import threading  # noqa: PLC0415 -- Test-only physical release events.

    original = PaperRepository._capture_native_work
    code = original.__code__
    origin = paper_financial_source._CHECK_SOURCE(owner._financial)
    economic = origin.bound[0].economic
    assert economic is not None
    entered, release = threading.Event(), threading.Event()
    monitor = sys.monitoring
    originals = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(originals) if name is None)
    local = monitor.get_local_events(tool, code)

    def observe(actual: object, _offset: int) -> None:
        if actual is code and not entered.is_set():
            work = sys._getframe(1).f_locals.get("work")
            task = getattr(work, "_task", None)
            assert isinstance(task, asyncio.Task)
            pending = economic.market_pending.get(task)
            if pending is not None and pending.caller in owner._requests:
                entered.set()
                assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

    monitor.use_tool_id(tool, "same-original-request-market-read")
    previous = monitor.register_callback(tool, monitor.events.PY_START, observe)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield entered, release
    finally:
        release.set()
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, monitor.events.PY_START, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == originals
        assert PaperRepository._capture_native_work is original


def test_real_market_observer_cancel_keeps_worker_and_close_until_original_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            preview = service.preview_inputs
            assert preview is not None
            await service.start_execution()
            with _pause_request_market(owner) as (entered, release):
                deadline = (
                    preview.parts.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                )
                intent = _actual_new_intent(owner)
                observer = asyncio.create_task(service.evaluate(intent, deadline_ns=deadline))
                closing = None
                try:
                    assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    observer.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await observer
                    assert owner.pending == 1
                    closing = asyncio.create_task(owner.close())
                    await asyncio.sleep(0)
                    assert not closing.done()
                    assert service.market_runtime is not None
                finally:
                    release.set()
                    if closing is not None:
                        await closing
                assert owner.pending == 0

    run_async(scenario())


@contextmanager
def _original_watch_calls() -> Iterator[list[tuple[str, ...]]]:
    code = MarketHub.watch.__code__
    monitor = sys.monitoring
    original_tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(original_tools) if name is None)
    observed: list[tuple[str, ...]] = []

    def entered(actual: object, _offset: int) -> None:
        if actual is code:
            frame = sys._getframe(1)
            symbols = frame.f_locals.get("symbols")
            if type(symbols) is tuple and all(type(value) is str for value in symbols):
                observed.append(symbols)

    monitor.use_tool_id(tool, "actual-paper-watch-all-selected")
    previous = monitor.register_callback(tool, monitor.events.PY_START, entered)
    local = monitor.get_local_events(tool, code)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield observed
    finally:
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, monitor.events.PY_START, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == original_tools


def test_all_selected_keys_reach_original_watch_without_reference_pair_selection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            preview = service.preview_inputs
            assert preview is not None
            with _original_watch_calls() as calls:
                await service.start_execution()
            expected = tuple(key.symbol for key in preview.parts.keys)
            assert calls == [expected]
            assert service.execution == (owner._started, owner.pending)

    run_async(scenario())


def test_real_events_remain_dirty_while_original_market_lock_is_held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            await service.start_execution()
            await owner._lock.acquire()
            try:
                before = owner._dirty
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    while owner._dirty <= before:
                        await owner._wake.wait()
                        owner._wake.clear()
                assert owner._observed_dirty < owner._dirty
                assert owner._last_market is not None
                assert owner._market is not None
                assert not owner._market.done()
                preview = service.preview_inputs
                assert preview is not None
                assert preview._pending == {}
            finally:
                owner._lock.release()

    run_async(scenario())


async def _service_ingress(
    service: NativePaperService, operation: str, intent: TradeIntent, deadline: int
) -> None:
    if operation == "state":
        _ = service.execution
    elif operation == "start":
        await service.start_execution()
    elif operation == "submit":
        await service.submit(intent, deadline_ns=deadline)
    elif operation == "evaluate":
        await service.evaluate(intent, deadline_ns=deadline)
    else:
        await service.prepare_settings(intent, deadline_ns=deadline)


@pytest.mark.parametrize("operation", ["state", "start", "submit", "evaluate", "settings"])
def test_service_ingress_refuses_owner_helper_donation_before_any_callback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, owner):
            calls: list[bool] = []

            def donor(*_args: object, **_kwargs: object) -> None:
                calls.append(True)

            intent = _actual_new_intent(owner)
            deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            with monkeypatch.context() as mutation:
                mutation.setattr(paper_execution, "_owner_current", donor)
                with pytest.raises(InvalidCommit):
                    await _service_ingress(service, operation, intent, deadline)
                assert calls == []
            assert service.execution == (False, 0)
            preview = service.preview_inputs
            assert preview is not None
            assert preview.risk is owner.risk

    run_async(scenario())


def test_empty_original_selection_refuses_before_hub_start_and_restores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, owner):
            preview = service.preview_inputs
            assert preview is not None
            parts = preview.parts
            original = parts.keys
            try:
                object.__setattr__(parts, "keys", ())
                with pytest.raises(NativePaperExecutionUnavailable):
                    paper_execution._construct_execution(
                        owner._runtime, owner._preview, owner._bundle, owner._financial, owner._hub
                    )
                assert not owner._hub.running
            finally:
                object.__setattr__(parts, "keys", original)
            assert service.execution == (False, 0)

    run_async(scenario())


@pytest.mark.parametrize("replacement", ["subset", "empty"])
def test_all_selected_membership_changes_refuse_and_restore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replacement: str
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, owner):
            original = owner._keys
            owner._keys = original[:-1] if replacement == "subset" else ()
            try:
                with pytest.raises(NativePaperExecutionUnavailable):
                    await service.start_execution()
                assert not owner._hub.running
                assert owner._last_market is None
            finally:
                owner._keys = original
            assert service.execution == (False, 0)

    run_async(scenario())


def test_actual_service_primary_submit_has_original_answer_and_unchanged_parent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            rig = _DIAG_RIGS[-1]
            def exchange_info_seen() -> tuple[int, int]:
                futures, coin_m = getattr(rig, 'futures'), getattr(rig, 'coin_m')
                return (
                    len(futures.requests_for('/fapi/v1/exchangeInfo')),
                    len(coin_m.requests_for('/dapi/v1/exchangeInfo')) if coin_m is not None else -1,
                )

            profile = _Diag5Attribution(service, owner)
            sampler = asyncio.create_task(profile.sample_lag())
            poller = asyncio.create_task(profile.poll())
            seen_before = exchange_info_seen()
            subject: BaseException | None = None
            try:
                with _observe_original_universe_producers(owner):
                    profile.arm()
                    try:
                        await service.start_execution()
                    except BaseException as error:
                        subject = error
                        raise
                    finally:
                        profile.disarm(subject)
            finally:
                poller.cancel()
                sampler.cancel()
                await asyncio.gather(poller, sampler, return_exceptions=True)
                try:
                    profile.report()
                    print('DIAG5_EXCHANGE_INFO', seen_before, exchange_info_seen(), flush=True)
                except Exception as report_error:
                    with suppress(Exception):
                        print('DIAG5_REPORT_ERROR', type(report_error).__name__, str(report_error)[:200], flush=True)
                    if subject is None:
                        raise
            intent = _actual_new_intent(owner)
            deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            report = await service.submit(intent, deadline_ns=deadline)
            held = owner._intake.latest(intent)
            assert held is not None
            assert held.intent is intent
            assert held.answer is not None
            assert held.answer.approval is not None
            held.answer.approval.verify()
            assert report.intent_id == intent.intent_id
            assert report.code is None
            assert owner._engine._plans is owner._plans
            preview = service.preview_inputs
            assert preview is not None
            assert owner._plans._owned().risk is preview.risk
            assert not owner._requests
            preview = service.preview_inputs
            assert preview is not None
            assert preview._pending == {}

    run_async(scenario())


def test_original_settings_preparation_uses_same_retained_intake_parent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            await service.start_execution()
            intent = _actual_new_intent(owner)
            deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            assert owner._engine._system is owner._records.system_ledger()
            key = DispatchKey(intent.intent_id, DispatchPurpose.SETTING_LEVERAGE, 0, 0)
            assert owner._records.record(key) is None
            outcome = await service.prepare_settings(intent, deadline_ns=deadline)
            held = owner._intake.latest(intent)
            assert held is not None
            assert held.answer is not None
            assert held.answer.approval is not None
            held.answer.approval.verify()
            assert outcome.verdict is SettingsVerdict.READY
            assert outcome.writes == (WriteOperation.LEVERAGE,)
            assert outcome.leverage is not None
            assert owner._records.dispatch_state(key) == "OUTCOME"
            assert owner._records.order(key) is None
            record = owner._records.record(key)
            assert record is not None
            assert record.kind is None
            events = await _actual_system_events(owner)
            system_cases._assert_actual_setting_history(events, key, outcome.leverage)
            owners = owner._settings._owners
            assert owners is not None
            assert owners.records is owner._records
            preview = service.preview_inputs
            assert preview is not None
            assert owners.planning.risk is preview.risk
            assert not owner._requests
            preview = service.preview_inputs
            assert preview is not None
            assert preview._pending == {}

    run_async(scenario())


@contextmanager
def _donate_after_original_market(
    owner: NativePaperExecution, monkeypatch: pytest.MonkeyPatch, donor: object
) -> Iterator[list[bool]]:
    original = paper_financial_source.NativePaperFinancialSource.observe_flat_market
    code = original.__code__
    monitor = sys.monitoring
    originals = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(originals) if name is None)
    seen: list[bool] = []

    def returned(actual: object, _offset: int, _value: object) -> None:
        if actual is code and not seen and asyncio.current_task() in owner._requests:
            assert sys._getframe(1).f_locals.get("self") is owner._financial
            monkeypatch.setattr(paper_execution, "_owner_current", donor)
            seen.append(True)

    monitor.use_tool_id(tool, "original-market-helper-donation")
    previous = monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
    local = monitor.get_local_events(tool, code)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        yield seen
    finally:
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, monitor.events.PY_RETURN, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == originals


def test_actual_market_return_refuses_changed_owner_helper_before_donor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            await service.start_execution()
            calls: list[bool] = []

            def donor(*_args: object, **_kwargs: object) -> None:
                calls.append(True)

            intent = _actual_new_intent(owner)
            deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            with (
                monkeypatch.context() as mutation,
                _donate_after_original_market(owner, mutation, donor) as seen,
            ):
                with pytest.raises(NativePaperExecutionUnavailable):
                    await service.evaluate(intent, deadline_ns=deadline)
                assert seen == [True]
                assert calls == []
            assert service.execution == (True, 0)
            assert owner._intake.latest(intent) is None
            preview = service.preview_inputs
            assert preview is not None
            assert preview._pending == {}

    run_async(scenario())


@pytest.mark.parametrize("name", ["vars", "type", "tuple", "all", "sum", "object"])
def test_absent_builtin_alias_refuses_before_original_service_callback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, _owner):
            calls: list[bool] = []

            def donor(*_args: object, **_kwargs: object) -> object:
                calls.append(True)
                raise AssertionError("donated builtin executed")

            assert name not in vars(paper_execution)
            with monkeypatch.context() as mutation:
                mutation.setitem(vars(paper_execution), name, donor)
                with pytest.raises(NativePaperExecutionUnavailable):
                    _ = service.execution
                assert calls == []
            assert name not in vars(paper_execution)
            assert service.execution == (False, 0)

    run_async(scenario())


def test_issued_parts_replacement_refuses_before_its_quotes_property(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, owner):
            calls: list[bool] = []

            class Donor:
                @property
                def quotes(self) -> object:
                    calls.append(True)
                    raise AssertionError("foreign parts quotes read")

            original = owner._parts
            try:
                vars(owner)["_parts"] = Donor()
                with pytest.raises(NativePaperExecutionUnavailable):
                    _ = service.execution
                assert calls == []
            finally:
                owner._parts = original
            assert service.execution == (False, 0)

    run_async(scenario())


def test_issued_request_ledger_swap_refuses_and_retains_actual_pending_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            await service.start_execution()
            with _pause_request_market(owner) as (entered, release):
                intent = _actual_new_intent(owner)
                deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                observer = asyncio.create_task(service.evaluate(intent, deadline_ns=deadline))
                ledger = owner._requests
                try:
                    assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    assert len(ledger) == 1
                    owner._requests = set()
                    with pytest.raises(NativePaperExecutionUnavailable):
                        _ = service.execution
                    assert len(ledger) == 1
                finally:
                    owner._requests = ledger
                    release.set()
                    await observer
                assert not ledger
                assert service.execution == (True, 0)

    run_async(scenario())


def test_actual_subscription_swap_refuses_before_donated_closed_property(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            await service.start_execution()
            original = owner._subscription
            calls: list[bool] = []

            class Donor:
                @property
                def closed(self) -> bool:
                    calls.append(True)
                    raise AssertionError("foreign subscription used")

            try:
                vars(owner)["_subscription"] = Donor()
                with pytest.raises(NativePaperExecutionUnavailable):
                    _ = service.execution
                assert calls == []
            finally:
                owner._subscription = original
            assert service.execution == (True, 0)

    run_async(scenario())


@contextmanager
def _fail_detached_request(
    owner: NativePaperExecution, error: BaseException
) -> Iterator[list[bool]]:
    original = paper_financial_source.NativePaperFinancialSource.observe_flat_market
    code = original.__code__
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(tools) if name is None)
    seen: list[bool] = []

    def returned(actual: object, _offset: int, _value: object) -> None:
        if actual is code and not seen and asyncio.current_task() in owner._requests:
            seen.append(True)
            raise error

    monitor.use_tool_id(tool, "original-detached-request-failure")
    previous = monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
    local = monitor.get_local_events(tool, code)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        yield seen
    finally:
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, monitor.events.PY_RETURN, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == tools


async def _detached_failure_scenario(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: RuntimeError,
    seen_ledger: list[set[asyncio.Task[object]]],
) -> None:
    async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
        await service.start_execution()
        with (
            _pause_request_market(owner) as (entered, release),
            _fail_detached_request(owner, failure) as seen,
        ):
            intent = _actual_new_intent(owner)
            deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            observer = asyncio.create_task(service.evaluate(intent, deadline_ns=deadline))
            try:
                assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                observer.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await observer
                ledger = owner._requests
                seen_ledger.append(ledger)
                assert len(ledger) == 1
                retained = next(iter(ledger))
            finally:
                release.set()
            with pytest.raises(RuntimeError) as actual:
                await asyncio.shield(retained)
            assert actual.value is failure
            assert seen == [True]
            assert retained in ledger
            assert retained.exception() is failure


def test_detached_request_failure_remains_until_original_close_consumes_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        failure = RuntimeError("actual detached original MARKET failure")
        ledgers: list[set[asyncio.Task[object]]] = []
        with pytest.raises(BaseExceptionGroup) as closed:
            await _detached_failure_scenario(tmp_path, monkeypatch, failure, ledgers)
        assert failure in tuple(_exception_leaves(closed.value))
        assert len(ledgers) == 1
        assert not ledgers[0]

    run_async(scenario())


def _exception_leaves(error: BaseException) -> Iterator[BaseException]:
    if isinstance(error, BaseExceptionGroup):
        for value in error.exceptions:
            yield from _exception_leaves(value)
    else:
        yield error


def test_two_actual_selected_keys_start_and_publish_without_subset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True, two_keys=True) as (
            service,
            owner,
        ):
            with _original_watch_calls() as calls:
                await service.start_execution()
            expected = ("BTCUSDT", "ETHUSDT")
            assert calls == [expected]
            assert tuple(key.symbol for key in owner._keys) == expected
            assert set(expected) <= set(owner._hub.watched)
            assert all(owner._hub.view.verdict(symbol).gate_open for symbol in expected)
            assert owner._last_market is not None
            assert owner._last_market.transition.operation == "MARKET"
            assert service.execution == (True, 0)
            preview = service.preview_inputs
            assert preview is not None
            assert owner._intake._risk_gate is preview.risk

    run_async(scenario())


@contextmanager
def _donate_after_original_quiesce(
    owner: NativePaperExecution, mutation: pytest.MonkeyPatch, donor: object
) -> Iterator[list[bool]]:
    original = paper_financial_source.NativePaperFinancialSource.quiesce_economic
    code = original.__code__
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(tools) if name is None)
    seen: list[bool] = []

    def returned(actual: object, _offset: int, _value: object) -> None:
        if (
            actual is code
            and not seen
            and sys._getframe(1).f_locals.get("self") is owner._financial
        ):
            mutation.setattr(NativePaperEntryAdmission, "close", donor)
            seen.append(True)

    monitor.use_tool_id(tool, "original-quiesce-cleanup-donation")
    previous = monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
    local = monitor.get_local_events(tool, code)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        yield seen
    finally:
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, monitor.events.PY_RETURN, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == tools


async def _cleanup_donation_scenario(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, calls: list[bool]
) -> None:
    async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
        await service.start_execution()

        def donor(_self: object) -> None:
            calls.append(True)

        with (
            monkeypatch.context() as mutation,
            _donate_after_original_quiesce(owner, mutation, donor) as seen,
        ):
            with pytest.raises(BaseExceptionGroup):
                await service.close()
            assert seen == [True]
            assert calls == []


def test_post_quiesce_cleanup_donation_refuses_before_original_actor_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        calls: list[bool] = []
        with pytest.raises(BaseExceptionGroup):
            await _cleanup_donation_scenario(tmp_path, monkeypatch, calls)
        assert calls == []

    run_async(scenario())


@contextmanager
def _donate_on_original_gather_outcome(
    failure: BaseException, mutation: pytest.MonkeyPatch, donor: object
) -> Iterator[list[bool]]:
    code = paper_execution.NativePaperExecution._close.__code__
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(tools) if name is None)
    seen: list[bool] = []

    def resumed(actual: object, _line: int) -> None:
        if actual is code and not seen:
            outcomes = sys._getframe(1).f_locals.get("outcomes")
            if type(outcomes) is list and any(value is failure for value in outcomes):
                mutation.setitem(vars(paper_execution), "isinstance", donor)
                seen.append(True)

    monitor.use_tool_id(tool, "original-gather-result-builtin-donation")
    previous = monitor.register_callback(tool, monitor.events.LINE, resumed)
    local = monitor.get_local_events(tool, code)
    try:
        monitor.set_local_events(tool, code, monitor.events.LINE)
        yield seen
    finally:
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, monitor.events.LINE, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == tools


def test_original_gather_builtin_donation_preserves_failure_and_refuses_before_donor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        failure = RuntimeError("actual retained MARKET failure before builtin donation")
        ledgers: list[set[asyncio.Task[object]]] = []
        calls: list[bool] = []

        def donor(*_args: object, **_kwargs: object) -> bool:
            calls.append(True)
            return True

        assert "isinstance" not in vars(paper_execution)
        with (
            monkeypatch.context() as mutation,
            _donate_on_original_gather_outcome(failure, mutation, donor) as seen,
        ):
            with pytest.raises(BaseExceptionGroup) as closed:
                await _detached_failure_scenario(tmp_path, monkeypatch, failure, ledgers)
            leaves = tuple(_exception_leaves(closed.value))
            assert leaves[0] is failure
            assert any(type(value) is NativePaperExecutionUnavailable for value in leaves)
            assert seen == [True]
            assert calls == []
            assert len(ledgers) == 1
            assert len(ledgers[0]) == 1
            assert next(iter(ledgers[0])).exception() is failure
        assert "isinstance" not in vars(paper_execution)
        paper_execution._execution_metadata()
        assert calls == []

    run_async(scenario())


def _market_projection_donor(value: object) -> bool:
    globals()["_PAPER_EXECUTION_MARKET_TEST_CALLS"].append(True)
    return value is not None


@pytest.mark.parametrize("damage", ["alias", "code"])
def test_original_market_projection_refuses_donation_before_service_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    async def scenario() -> None:
        with loopback_rig() as rig, peer.LoopbackStreams() as streams:
            assert isinstance(rig.clock, SystemClock)
            async with (
                input_cases._offloop_actual_core(tmp_path, rig.clock) as (settings, store, _core),
                service_cases._public(rig, streams, monkeypatch) as (source, parts, wiring),
            ):
                service = NativePaperService(
                    settings,
                    store,
                    public_source=source,
                    public_parts=parts,
                    wiring=wiring,
                    keys=(service_cases.BTC,),
                )
                try:
                    original: object = paper_service._execution_market_present
                    assert type(original) is FunctionType
                    original_code = original.__code__
                    calls: list[bool] = []

                    donor: object = _market_projection_donor
                    assert type(donor) is FunctionType
                    assert original.__closure__ is None
                    assert donor.__closure__ is None
                    assert donor.__code__.co_flags == original_code.co_flags
                    with monkeypatch.context() as mutation:
                        mutation.setitem(
                            vars(paper_service), "_PAPER_EXECUTION_MARKET_TEST_CALLS", calls
                        )
                        mutation.setitem(
                            donor.__globals__, "_PAPER_EXECUTION_MARKET_TEST_CALLS", calls
                        )
                        if damage == "alias":
                            mutation.setattr(paper_service, "_execution_market_present", donor)
                        else:
                            mutation.setattr(original, "__code__", donor.__code__)
                        with pytest.raises(NativePaperServiceUnavailableError):
                            await service.start()
                        assert calls == []
                        assert service._startup is None
                        assert service._execution is None
                        assert service._preview_inputs is None
                    assert paper_service._execution_market_present is original
                    assert original.__code__ is original_code
                    runtime = await service.start()
                    assert runtime is not None
                    assert runtime is service.runtime
                    owner = vars(service)["_execution"]
                    assert type(owner) is NativePaperExecution
                    preview = service.preview_inputs
                    assert preview is not None
                    assert owner.risk is preview.risk
                    assert service.execution == (False, 0)
                finally:
                    await service.close()

    run_async(scenario())


async def _actual_system_events(
    owner: NativePaperExecution,
) -> tuple[tuple[str, PaperRiskEvent], ...]:
    paper = owner._runtime._paper
    assert paper is not None
    recorded: list[tuple[tuple[str, PaperRiskEvent], ...]] = []

    def read(writer: WriterConnection) -> tuple[tuple[str, PaperRiskEvent], ...]:
        assert writer is paper.owner._writer
        assert not writer.transaction_active
        AuditLog(writer, paper.owner.clock).verify()
        events = tuple(
            (event.event_id, PaperRiskEvent.model_validate_json(canonical_bytes(event.payload)))
            for event in read_events(writer, after=0, limit=1000)
            if event.kind == PAPER_RISK_EVENT_KIND
        )
        assert events
        recorded.append(events)
        return events

    result: object = await paper.owner.run(read)
    assert len(recorded) == 1
    assert result is recorded[0]
    return recorded[0]


def _system_ledger_donor(_records: object) -> None:
    globals()["_PAPER_EXECUTION_SYSTEM_TEST_CALLS"].append(True)


@contextmanager
def _donate_after_original_boot(
    mutation: pytest.MonkeyPatch, original: FunctionType, donor: FunctionType, damage: str
) -> Iterator[list[bool]]:
    code = read_boot_id.__code__
    constructor = paper_execution.NativePaperExecution.__init__.__code__
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(tools) if name is None)
    seen: list[bool] = []

    def returned(actual: object, _offset: int, value: object) -> None:
        if actual is code and not seen:
            caller = sys._getframe(1).f_back
            if caller is not None and caller.f_code is constructor:
                assert type(value) is str
                assert type(caller.f_locals["self"]) is NativePaperExecution
                if damage == "alias":
                    mutation.setattr(paper_execution, "_original_system_ledger", donor)
                else:
                    mutation.setattr(original, "__code__", donor.__code__)
                seen.append(True)

    monitor.use_tool_id(tool, "original-boot-system-ledger-donation")
    previous = monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
    local = monitor.get_local_events(tool, code)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        yield seen
    finally:
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, monitor.events.PY_RETURN, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == tools


async def _system_boot_donation_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    with loopback_rig() as rig, peer.LoopbackStreams() as streams:
        assert isinstance(rig.clock, SystemClock)
        async with (
            input_cases._offloop_actual_core(tmp_path, rig.clock) as (settings, store, _core),
            service_cases._public(rig, streams, monkeypatch) as (source, parts, wiring),
        ):
            service = NativePaperService(
                settings,
                store,
                public_source=source,
                public_parts=parts,
                wiring=wiring,
                keys=(service_cases.BTC,),
            )
            original: object = paper_execution._original_system_ledger
            donor: object = _system_ledger_donor
            assert type(original) is FunctionType
            assert type(donor) is FunctionType
            original_code = original.__code__
            assert original.__closure__ is None
            assert donor.__closure__ is None
            assert original_code.co_flags == donor.__code__.co_flags
            calls: list[bool] = []
            with monkeypatch.context() as mutation:
                mutation.setitem(original.__globals__, "_PAPER_EXECUTION_SYSTEM_TEST_CALLS", calls)
                mutation.setitem(donor.__globals__, "_PAPER_EXECUTION_SYSTEM_TEST_CALLS", calls)
                with _donate_after_original_boot(mutation, original, donor, damage) as seen:
                    with pytest.raises(NativePaperExecutionUnavailable) as refusal:
                        await service.start()
                    assert seen == [True]
                    assert calls == []
                    startup = vars(service)["_startup"]
                    assert type(startup) is asyncio.Task
                    assert startup.done()
                    assert startup.exception() is refusal.value
                    assert vars(service)["_execution"] is None
            assert paper_execution._original_system_ledger is original
            assert original.__code__ is original_code
            with pytest.raises(NativePaperExecutionUnavailable) as retired:
                await service.close()
            assert retired.value is refusal.value
            assert service._retirement is not None
            assert service._retirement.done()
            assert calls == []


@pytest.mark.parametrize("damage", ["alias", "code"])
def test_original_boot_return_refuses_system_helper_donation_and_restores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    async def scenario() -> None:
        await _system_boot_donation_case(tmp_path / "refused", monkeypatch, damage)
        async with _owner_case(tmp_path / "restored", monkeypatch) as (service, owner):
            assert owner._engine._system is owner._records.system_ledger()
            preview = service.preview_inputs
            assert preview is not None
            assert owner.risk is preview.risk
            assert service.execution == (False, 0)

    run_async(scenario())


@asynccontextmanager
async def _unstarted_recovery_service(
    directory: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[NativePaperService]:
    """Reopen the same real files with a new original Service and public graph."""
    with loopback_rig() as rig, peer.LoopbackStreams() as streams:
        assert type(rig.clock) is SystemClock
        async with (
            input_cases._offloop_actual_core(directory, rig.clock) as (settings, store, _core),
            service_cases._public(rig, streams, monkeypatch) as (source, parts, wiring),
        ):
            service = NativePaperService(
                settings,
                store,
                public_source=source,
                public_parts=parts,
                wiring=wiring,
                keys=(service_cases.BTC,),
            )
            try:
                yield service
            finally:
                await service.close()


@contextmanager
def _stop_original_primary_boundary(
    owner: NativePaperExecution, state: str
) -> Iterator[list[object]]:
    """Cancel the real owned request after TX1 or TX2, without replacing a port."""
    function = ExecEngine._handoff_committed if state == "CREATED" else original_dispatch._write
    code = function.__code__
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, value in enumerate(before) if value is None)
    hits: list[object] = []

    def entered(actual: object, _offset: int) -> None:
        assert actual is code
        task = asyncio.current_task()
        assert task in owner._requests
        hits.append(task)
        assert len(hits) == 1
        raise asyncio.CancelledError

    monitor.use_tool_id(tool, "original-service-restart-boundary")
    previous = monitor.register_callback(tool, monitor.events.PY_START, entered)
    local = monitor.get_local_events(tool, code)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield hits
    finally:
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, monitor.events.PY_START, previous)
        monitor.free_tool_id(tool)
        assert function.__code__ is code
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


@contextmanager
def _observe_original_recovery_order(
    service: NativePaperService,
) -> Iterator[list[tuple[object, object, object]]]:
    """Observe original recovery and S9 entry; no product callback is replaced."""
    resume_code = ExecEngine.resume.__code__
    restore_code = NativePaperRuntime.restore_startup_risk.__code__
    write_code = original_dispatch._write.__code__
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, value in enumerate(before) if value is None)
    rows: list[tuple[object, object, object]] = []

    def entered(actual: object, _offset: int) -> None:
        if actual is write_code:
            raise AssertionError("Original recovery attempted a venue write")
        staged = service._staged_inputs
        assert type(staged) is tuple
        quotes, preview, owner = staged
        assert type(owner) is NativePaperExecution
        assert owner.risk is preview.risk
        assert service.runtime is None
        assert service.clock_bundle is None
        assert service.market_runtime is None
        assert service.quote_inputs is None
        assert service.preview_inputs is None
        assert service.execution is None
        assert not owner._hub.running
        assert not owner.started
        if actual is resume_code:
            assert rows == []
            rows.append((quotes, preview, owner))
        else:
            assert actual is restore_code
            assert len(rows) == 1
            assert all(
                left is right for left, right in zip(rows[0], (quotes, preview, owner), strict=True)
            )
            assert owner._recovery is not None
            assert owner._recovery.done()
            assert not owner._recovery.cancelled()
            owner._recovery.result()

    monitor.use_tool_id(tool, "original-service-recovery-order")
    previous = monitor.register_callback(tool, monitor.events.PY_START, entered)
    locals_before = tuple(
        monitor.get_local_events(tool, code) for code in (resume_code, restore_code, write_code)
    )
    try:
        for code in (resume_code, restore_code, write_code):
            monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield rows
    finally:
        for code, mask in zip((resume_code, restore_code, write_code), locals_before, strict=True):
            monitor.set_local_events(tool, code, mask)
        monitor.register_callback(tool, monitor.events.PY_START, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


def test_original_pre_s9_recovery_keeps_staged_owner_private_until_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _unstarted_recovery_service(tmp_path, monkeypatch) as service:
            with _observe_original_recovery_order(service) as rows:
                runtime = await service.start()
            assert runtime is not None
            assert len(rows) == 1
            quotes, preview, owner = rows[0]
            assert service.quote_inputs is quotes
            assert service.preview_inputs is preview
            assert service._execution is owner
            assert service._staged_inputs is None
            assert service._staged_market is None
            assert service.runtime is runtime
            assert await service.start() is runtime
            assert service._execution is owner
            market = service.market_runtime
            assert market is not None
            assert not market.hub.running

    run_async(scenario())


async def _leave_original_restart_row(
    directory: Path, monkeypatch: pytest.MonkeyPatch, state: str, saved: dict[str, object]
) -> None:
    retired: BaseExceptionGroup | None = None
    try:
        async with _owner_case(directory, monkeypatch, declared=True) as (service, owner):
            await service.start_execution()
            intent = _actual_new_intent(owner)
            key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
            deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            with (
                _stop_original_primary_boundary(owner, state) as hits,
                pytest.raises(asyncio.CancelledError),
            ):
                await service.submit(intent, deadline_ns=deadline)
            assert len(hits) == 1
            assert owner._records.dispatch_state(key) == state
            order = owner._records.order(key)
            assert order is not None
            assert order.state is (OrderState.CREATED if state == "CREATED" else OrderState.SENT)
            saved.update(
                key=key,
                order=order,
                owner=owner,
                record=owner._records.record(key),
                machine=owner._repository.machine_snapshot(),
                events=await _actual_system_events(owner),
            )
    except BaseExceptionGroup as failure:
        retired = failure
    assert retired is not None
    assert any(isinstance(error, asyncio.CancelledError) for error in _exception_leaves(retired))
    prior_owner = saved["owner"]
    assert type(prior_owner) is NativePaperExecution
    assert prior_owner._closing is not None
    assert prior_owner._closing.done()
    assert not prior_owner._requests


async def _check_original_recovery_result(
    owner: NativePaperExecution, state: str, saved: dict[str, object]
) -> None:
    key = saved["key"]
    assert isinstance(key, DispatchKey)
    assert owner is not saved["owner"]
    assert owner._recovery is not None
    assert owner._recovery.done()
    reports = owner._recovery.result()
    assert len(reports) == 1
    assert owner._records.record(key) == saved["record"]
    if state == "CREATED":
        assert reports[0].status is ExecStatus.NOT_SENT
        assert owner._records.dispatch_state(key) == "NOT_SENT"
        rejected = owner._records.order(key)
        assert rejected is not None
        assert rejected.state is OrderState.REJECTED
        journals = tuple(
            event for _, event in await _actual_system_events(owner) if event.operation == "JOURNAL"
        )
        assert journals[-1].risk_codec == "STEP"
        assert journals[-1].order_evidence_json is not None
        assert json.loads(journals[-1].order_evidence_json)["action"] == "RESTART_NO_TX2"
    else:
        assert reports[0].status is ExecStatus.UNKNOWN_OUTCOME
        assert owner._records.dispatch_state(key) == "SENT"
        assert owner._records.order(key) == saved["order"]
        assert owner._repository.machine_snapshot() == saved["machine"]
        assert await _actual_system_events(owner) == saved["events"]
    assert not owner._hub.running
    assert not owner._requests


async def _resume_original_service_files(
    directory: Path, monkeypatch: pytest.MonkeyPatch, state: str, saved: dict[str, object]
) -> None:
    failure = (
        pytest.raises(NativePaperServiceRecoveryHeldError) if state == "SENT" else nullcontext()
    )
    with failure:
        async with _unstarted_recovery_service(directory, monkeypatch) as service:
            with _observe_original_recovery_order(service) as rows:
                if state == "SENT":
                    with pytest.raises(NativePaperServiceRecoveryHeldError):
                        await service.start()
                    staged = service._staged_inputs
                    assert staged is not None
                    owner = staged[2]
                else:
                    assert await service.start() is service.runtime
                    started_owner = service._execution
                    assert started_owner is not None
                    owner = started_owner
            assert len(rows) == 1
            assert rows[0][2] is owner
            await _check_original_recovery_result(owner, state, saved)
            if state == "SENT":
                assert service.runtime is None
                assert service.preview_inputs is None
                assert service.execution is None


@pytest.mark.parametrize("state", ["CREATED", "SENT"])
def test_original_service_recovers_same_file_created_and_holds_sent_before_s9(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, state: str
) -> None:
    saved: dict[str, object] = {}
    run_async(_leave_original_restart_row(tmp_path, monkeypatch, state, saved))
    run_async(_resume_original_service_files(tmp_path, monkeypatch, state, saved))


@contextmanager
def _replace_original_recovery_task(
    service: NativePaperService,
    mutation: str,
    foreign: asyncio.Task[None],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[list[NativePaperExecution], list[asyncio.Task[object]]]]:
    found: list[NativePaperExecution] = []
    tasks: list[asyncio.Task[object]] = []
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, value in enumerate(before) if value is None)
    code = (
        ExecEngine.resume.__code__
        if mutation != "foreign_done"
        else paper_execution._construct_execution.__code__
    )

    def changed(actual: object, _offset: int, *result: object) -> None:
        assert actual is code
        if mutation != "foreign_done":
            staged = service._staged_inputs
            assert staged is not None
            owner = staged[2]
            task = asyncio.current_task()
            assert task is not None
            assert any(task is item for item in owner._requests)
            tasks.append(task)
            if mutation == "running_field":
                owner._recovery = None
            else:
                monkeypatch.setattr(owner, "_recovery", foreign)
        else:
            returned = result[0]
            assert type(returned) is NativePaperExecution
            owner = returned
            monkeypatch.setattr(owner, "_recovery", foreign)
        found.append(owner)

    event = monitor.events.PY_START if mutation != "foreign_done" else monitor.events.PY_RETURN
    monitor.use_tool_id(tool, "original-recovery-task-replacement")
    previous = monitor.register_callback(tool, event, changed)
    local = monitor.get_local_events(tool, code)
    try:
        monitor.set_local_events(tool, code, event)
        yield found, tasks
    finally:
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, event, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


@pytest.mark.parametrize("mutation", ["running_field", "running_caller", "foreign_done"])
def test_original_pre_s9_recovery_refuses_replaced_task_and_drains_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    async def scenario() -> None:
        if mutation == "running_caller":
            foreign = asyncio.current_task()
            assert foreign is not None
        else:
            foreign = asyncio.create_task(asyncio.sleep(0))
            await foreign
        retired: NativePaperExecutionUnavailable | None = None
        found: list[NativePaperExecution] = []
        try:
            async with _unstarted_recovery_service(tmp_path, monkeypatch) as service:
                with (
                    _replace_original_recovery_task(service, mutation, foreign, monkeypatch) as (
                        found,
                        tasks,
                    ),
                    pytest.raises(
                        NativePaperExecutionUnavailable,
                        match="PAPER_EXECUTION_ORIGINAL_RECOVERY_TASK_REQUIRED",
                    ),
                ):
                    await service.start()
                assert len(found) == 1
                if mutation != "foreign_done":
                    assert len(tasks) == 1
                    assert tasks[0].done()
                else:
                    assert tasks == []
                assert service.runtime is None
                assert service.preview_inputs is None
        except NativePaperExecutionUnavailable as failure:
            retired = failure
        assert retired is not None
        assert str(retired) == "PAPER_EXECUTION_ORIGINAL_RECOVERY_TASK_REQUIRED"
        assert len(found) == 1
        assert not found[0]._requests
        assert found[0]._closing is not None
        assert found[0]._closing.done()
        if mutation == "running_caller":
            assert foreign is asyncio.current_task()
            assert not foreign.done()
        else:
            assert foreign.done()
            assert not foreign.cancelled()

    run_async(scenario())


@contextmanager
def _replace_original_staged_market(
    service: NativePaperService, monkeypatch: pytest.MonkeyPatch
) -> Iterator[list[bool]]:
    calls: list[bool] = []
    prior: list[object] = []

    class DonatedMarket:
        @property
        def hub(self) -> object:
            calls.append(True)
            raise AssertionError("Donated staged market getter executed")

    code = paper_execution._construct_execution.__code__
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, value in enumerate(before) if value is None)

    def completed(actual: object, _offset: int, result: object) -> None:
        assert actual is code
        assert type(result) is NativePaperExecution
        prior.append(service._staged_market)
        monkeypatch.setattr(service, "_staged_market", DonatedMarket())

    monitor.use_tool_id(tool, "original-staged-market-getter")
    previous = monitor.register_callback(tool, monitor.events.PY_RETURN, completed)
    local = monitor.get_local_events(tool, code)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        yield calls
    finally:
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, monitor.events.PY_RETURN, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before
        assert len(prior) == 1
        monkeypatch.setattr(service, "_staged_market", prior[0])


def test_original_staged_market_refuses_getter_before_original_hub_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        retired: ValueError | None = None
        try:
            async with _unstarted_recovery_service(tmp_path, monkeypatch) as service:
                with (
                    _replace_original_staged_market(service, monkeypatch) as calls,
                    pytest.raises(
                        ValueError, match="PAPER_SERVICE_ORIGINAL_MARKET_RUNTIME_REQUIRED"
                    ),
                ):
                    await service.start()
                assert calls == []
                assert service.runtime is None
                assert service.preview_inputs is None
        except ValueError as failure:
            retired = failure
        assert retired is not None
        assert str(retired) == "PAPER_SERVICE_ORIGINAL_MARKET_RUNTIME_REQUIRED"

    run_async(scenario())


@contextmanager
def _fail_after_actual_hub_start(
    owner: NativePaperExecution, failure: RuntimeError
) -> Iterator[list[bool]]:
    """Fail the original retained Task only after its real Hub startup returns."""
    code = MarketHub.start.__code__
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(tools) if name is None)
    local = monitor.get_local_events(tool, code)
    seen: list[bool] = []

    def returned(actual: object, _offset: int, _value: object) -> None:
        if actual is code and not seen and sys._getframe(1).f_locals.get("self") is owner._hub:
            seen.append(True)
            raise failure

    monitor.use_tool_id(tool, "failed-original-hub-start-task")
    previous = monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        yield seen
    finally:
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, monitor.events.PY_RETURN, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == tools


@contextmanager
def _actual_retirement_returns(
    service: NativePaperService, owner: NativePaperExecution
) -> Iterator[list[tuple[str, object]]]:
    """Observe only completed original cleanup, never a mutable closed flag."""
    targets = (
        ("execution", NativePaperExecution._close.__code__, owner),
        ("hub", MarketHub.stop.__code__, owner._hub),
        ("contexts", AsyncExitStack.aclose.__code__, service._contexts),
        ("clock", NativePaperClockBundle.quiesce.__code__, service._clock),
        ("runtime", NativePaperRuntime.close.__code__, service._runtime),
    )
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(tools) if name is None)
    local = tuple((code, monitor.get_local_events(tool, code)) for _, code, _ in targets)
    rows: list[tuple[str, object]] = []

    def returned(actual: object, _offset: int, value: object) -> None:
        instance = sys._getframe(1).f_locals.get("self")
        for label, code, expected in targets:
            if actual is code and instance is expected:
                assert len(rows) < len(targets)
                rows.append((label, value))

    monitor.use_tool_id(tool, "actual-native-retirement-returns")
    previous = monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
    try:
        for _label, code, _expected in targets:
            monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        yield rows
    finally:
        for code, events in local:
            monitor.set_local_events(tool, code, events)
        monitor.register_callback(tool, monitor.events.PY_RETURN, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == tools


async def _failed_start_retirement_scenario(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: RuntimeError
) -> None:
    async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
        with (
            _fail_after_actual_hub_start(owner, failure) as seen,
            pytest.raises(RuntimeError) as started,
        ):
            await service.start_execution()
        assert started.value is failure
        assert seen == [True]
        original_start = owner._startup
        assert original_start is not None
        assert original_start.exception() is failure
        with _actual_retirement_returns(service, owner) as returned:
            with pytest.raises(BaseExceptionGroup) as public:
                await owner.close()
            assert tuple(_exception_leaves(public.value)) == (failure,)
            original_close = owner._closing
            assert original_close is not None
            assert original_close.result() == (failure,)
            assert not owner._requests
            with pytest.raises(RuntimeError) as retired:
                await service.close()
            assert retired.value is failure
            assert owner._closing is original_close
        assert [label for label, _value in returned] == [
            "execution",
            "hub",
            "contexts",
            "clock",
            "runtime",
        ]
        assert returned[0][1] == (failure,)
        assert service._runtime_job is not None
        job = service._runtime_job
        assert type(job) is RetainedJob
        assert job.physical_reaped


def test_failed_actual_start_drains_borrowers_and_preserves_original_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        failure = RuntimeError("actual original Hub.start return failure")
        with pytest.raises(RuntimeError) as final:
            await _failed_start_retirement_scenario(tmp_path, monkeypatch, failure)
        assert final.value is failure

    run_async(scenario())


@asynccontextmanager
async def _foreign_close_task(
    *, done: bool
) -> AsyncIterator[tuple[asyncio.Task[None], list[bool]]]:
    leave = asyncio.Event()
    calls: list[bool] = []

    async def foreign() -> None:
        await leave.wait()
        calls.append(True)

    task = asyncio.create_task(foreign())
    try:
        if done:
            leave.set()
            await task
        yield task, calls
    finally:
        leave.set()
        await task


@pytest.mark.parametrize("damage", ["pending", "current", "done"])
def test_original_close_task_survives_live_field_substitution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    async def scenario() -> None:
        async with (
            _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner),
            _foreign_close_task(done=damage == "done") as (foreign_task, calls),
        ):
            await service.start_execution()
            observer = None
            actual_close = None
            try:
                with _pause_request_market(owner) as (entered, release):
                    intent = _actual_new_intent(owner)
                    deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                    pending = asyncio.create_task(service.evaluate(intent, deadline_ns=deadline))
                    try:
                        assert await asyncio.to_thread(
                            entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                        )
                        observer = asyncio.create_task(owner.close())
                        await asyncio.sleep(0)
                        actual_close = owner._closing
                        assert actual_close is not None
                        assert actual_close in owner._requests
                        replacement = (
                            asyncio.current_task() if damage == "current" else foreign_task
                        )
                        assert replacement is not None
                        monkeypatch.setattr(owner, "_closing", replacement)
                        assert not observer.done()
                    finally:
                        release.set()
                    await pending
                    with pytest.raises(
                        NativePaperExecutionUnavailable,
                        match="PAPER_EXECUTION_ORIGINAL_RETIREMENT_TASK_REQUIRED",
                    ):
                        await observer
                assert actual_close.done()
                assert actual_close.result() == ()
                assert not owner._requests
                if damage != "done":
                    assert not foreign_task.done()
                    assert calls == []
            finally:
                if actual_close is not None:
                    monkeypatch.setattr(owner, "_closing", actual_close)
                if observer is not None and not observer.done():
                    await observer
            await owner.close()
            assert owner._closing is actual_close

    run_async(scenario())


def test_cancelled_close_observer_retains_original_drain_task(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            await service.start_execution()
            with _pause_request_market(owner) as (entered, release):
                intent = _actual_new_intent(owner)
                deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                pending = asyncio.create_task(service.evaluate(intent, deadline_ns=deadline))
                try:
                    assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    observer = asyncio.create_task(owner.close())
                    await asyncio.sleep(0)
                    actual_close = owner._closing
                    assert actual_close is not None
                    observer.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await observer
                    assert actual_close in owner._requests
                    assert not actual_close.done()
                    assert not actual_close.cancelled()
                    assert service.market_runtime is not None
                finally:
                    release.set()
                await pending
                await owner.close()
                assert owner._closing is actual_close
                assert actual_close.result() == ()
                assert not owner._requests

    run_async(scenario())


def test_completed_original_close_result_survives_public_field_substitution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (_service, owner):
            await owner.close()
            actual_close = owner._closing
            assert actual_close is not None
            assert actual_close.result() == ()
            assert not owner._requests
            leave = asyncio.Event()
            foreign = asyncio.create_task(leave.wait())
            try:
                monkeypatch.setattr(owner, "_closing", foreign)
                with pytest.raises(
                    NativePaperExecutionUnavailable,
                    match="PAPER_EXECUTION_ORIGINAL_RETIREMENT_TASK_REQUIRED",
                ):
                    await owner.close()
                assert not foreign.done()
                assert actual_close.result() == ()
            finally:
                monkeypatch.setattr(owner, "_closing", actual_close)
                leave.set()
                await foreign
            await owner.close()
            assert owner._closing is actual_close

    run_async(scenario())


def test_default_paper_execution_pins_its_subject_constants() -> None:
    assert OrderState.CREATED.value == "CREATED"
    assert OrderState.SENT.value == "SENT"
    assert PAPER_RISK_EVENT_KIND == "PAPER_RISK_PUBLICATION_V2"
    assert WriteOperation.LEVERAGE.value == "LEVERAGE"
