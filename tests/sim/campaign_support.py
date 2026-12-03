"""E19 physical default PAPER campaign seams, never a vendor or OS attestation.

Only the public loopback peers and the explicitly labelled Brain policy backend supply
external DATA. Actual bootstrap, Risk, ExecEngine, DbJournal, receiver, Guard and Store run.
This first slice is flat IOC/idempotence/reopen coverage, not the complete RC/EX campaign.
"""

from __future__ import annotations

import asyncio
import sys
import traceback
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.fake_exchange import error_reply
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.service import test_default_paper_execution as execution_cases
from tests.unit.service import test_default_paper_full_path as full_cases
from tests.unit.service import test_native_paper_inputs as input_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from trader.adapters.base.transport import httpx2_transport, stdlib_transport
from trader.adapters.base.transport.wire import prepare_request
from trader.execution import dispatch as native_dispatch
from trader.execution.engine import ExecStatus
from trader.execution.settings_writes import SettingsVerdict
from trader.marketdata.events import MarketEventKind
from trader.marketdata.feeds import FeedPolicy
from trader.risk.engine import RiskEngine
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.migrate import paper_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, NS_PER_S, SystemClock
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import OrderState
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook, TimeInForce, TradeIntent

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator
    from pathlib import Path

    import pytest

    from tests.unit.binance_read.fake_exchange import Recorded, Reply
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.adapters.base.transport.model import HttpRequest, TransportSettings
    from trader.adapters.base.transport.wire import PreparedRequest
    from trader.execution.dispatch import NativeResult, NativeWrite
    from trader.marketdata.events import EventSubscription
    from trader.risk.native_paper import NativePaperMachineSnapshot
    from trader.store.repos.paper import _NativeFlatHistory
    from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader.sys.service.paper_service import NativePaperService
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.exec_machine import OrderRecord
    from trader_domain.risk_ports import GateAnswer
    from trader_domain.venue_ports import DispatchToken, VenueWrites
    from trader_domain.venue_write_binding import WriteOperation

MAX_HTTP_OBSERVATIONS = 4096
CONCURRENT_DISPATCHES = 20  # PLAN E11: twenty identical concurrent intents.
BOOK_GAP_ID_STEP = 1_000_000  # External update IDs, never time or a production budget.
CAMPAIGN_EVENT_QUEUE = 128


@contextmanager
def _original_fault_trace(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Expose an actual collection exception before its unchanged public fault verdict."""
    original = RiskEngine._evaluate_fault
    original_write = native_dispatch._write

    def observed(engine: RiskEngine, intent: TradeIntent, stage: str) -> GateAnswer:
        failure = sys.exception()
        if failure is not None:
            traceback.print_exception(failure, limit=30)
        return original(engine, intent, stage)

    async def observed_write(
        writes: VenueWrites,
        operation: WriteOperation,
        token: DispatchToken,
        command: NativeWrite,
        deadline_ns: int,
    ) -> NativeResult:
        try:
            return await original_write(writes, operation, token, command, deadline_ns)
        except Exception:
            if token.key.purpose is DispatchPurpose.CANCEL_ENTRY:
                traceback.print_exc(limit=30)
            raise

    with monkeypatch.context() as faults:
        faults.setattr(RiskEngine, "_evaluate_fault", observed)
        faults.setattr(native_dispatch, "_write", observed_write)
        yield


@dataclass
class HttpTrace:
    rows: list[tuple[str, str]]
    dropped: int = 0


@contextmanager
def observe_http(monkeypatch: pytest.MonkeyPatch) -> Iterator[HttpTrace]:
    """Observe both real transports, including session preparation, without query/body DATA."""
    trace = HttpTrace([])

    def observed(
        request: HttpRequest, settings: TransportSettings, *, keep_alive: bool = False
    ) -> PreparedRequest:
        if len(trace.rows) < MAX_HTTP_OBSERVATIONS:
            trace.rows.append((request.method.value, request.origin))
        else:
            trace.dropped += 1
        return prepare_request(request, settings, keep_alive=keep_alive)

    with monkeypatch.context() as patch:
        patch.setattr(httpx2_transport, "prepare_request", observed)
        patch.setattr(stdlib_transport, "prepare_request", observed)
        yield trace


def assert_public_loopback_only(trace: HttpTrace) -> None:
    assert trace.rows
    assert trace.dropped == 0
    assert all(method == "GET" for method, _origin in trace.rows)
    assert all(urlsplit(origin).hostname == "127.0.0.1" for _method, origin in trace.rows)


@dataclass(frozen=True)
class Environment:
    initial: InitialInputs
    trace: HttpTrace
    exchange: actor_cases._DeclaredNativeExchange


@dataclass(frozen=True)
class Campaign:
    initial: InitialInputs
    bootstrap: ProductionExecutionBootstrap
    service: NativePaperService
    execution: NativePaperExecution
    runtime: NativePaperRuntime

    def deadline(self) -> int:
        return self.initial[0].clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


@dataclass(frozen=True)
class Terminal:
    intent: TradeIntent
    key: DispatchKey
    record: DispatchRecord
    order: OrderRecord
    machine: NativePaperMachineSnapshot
    history: _NativeFlatHistory


@asynccontextmanager
async def environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[Environment]:
    with (
        observe_http(monkeypatch) as trace,
        _original_fault_trace(monkeypatch),
        loopback_rig() as rig,
        peer.LoopbackStreams() as streams,
    ):
        assert isinstance(rig.clock, SystemClock)
        peer.serve_rest(rig)
        async with input_cases._offloop_actual_core(tmp_path, rig.clock) as (
            settings,
            store,
            _core,
        ):
            exchange = actor_cases._declared_native_exchange(rig.futures.server_time_ms())
            yield Environment((rig, streams, settings, store), trace, exchange)
    assert_public_loopback_only(trace)


@asynccontextmanager
async def started(
    initial: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    *,
    exchange: actor_cases._DeclaredNativeExchange | None = None,
) -> AsyncIterator[Campaign]:
    rig, _streams, _settings, _store = initial
    with full_cases._one_listed_contract(rig):
        async with full_cases._default_runtime(initial, monkeypatch) as (bootstrap, _public):
            with full_cases._startup_primary_peer(bootstrap, initial, exchange=exchange):
                runtime = await bootstrap.start_paper()
                assert runtime is not None
                service = bootstrap.paper_service_for_admin()
                assert service is not None
                execution = service._execution
                assert execution is not None
                assert runtime is service.runtime
                try:
                    yield Campaign(initial, bootstrap, service, execution, runtime)
                except BaseException:
                    # Retirement may fail separately; retain the actual scenario error first.
                    traceback.print_exc(limit=30)
                    if execution._last_error is not None:
                        traceback.print_exception(execution._last_error, limit=30)
                    raise
    assert runtime._primary_physical_reaped()
    assert not execution._requests
    assert bootstrap.workers_retired
    assert bootstrap.disposal_ready


@asynccontextmanager
async def reopened(actual: Environment, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Campaign]:
    rig, streams, settings, old_store = actual.initial
    directory = settings.bootstrap.data_path()
    paths = (
        core_database_settings(directory).path,
        paper_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).path,
    )
    before = tuple((path.stat().st_dev, path.stat().st_ino) for path in paths)
    await asyncio.to_thread(old_store.close)
    store = ExecutionStoreRuntime(rig.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        await asyncio.to_thread(
            store.open_writer,
            core_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            wait_for_dead_holder=True,
        )
        async with started(
            (rig, streams, settings, store), monkeypatch, exchange=actual.exchange
        ) as case:
            assert tuple((path.stat().st_dev, path.stat().st_ino) for path in paths) == before
            yield case
    finally:
        await asyncio.to_thread(store.close)
    assert tuple((path.stat().st_dev, path.stat().st_ino) for path in paths) == before


async def assert_flat_and_audited(case: Campaign) -> _NativeFlatHistory:
    paper = case.runtime._paper
    assert paper is not None
    history = await paper.native_flat_history()
    assert history.latest
    for saved in history.latest:
        assert saved is not None
        assert all(engine.quantity == 0 for engine in saved.transition.state.engines)
        assert all(not engine.fills for engine in saved.transition.state.engines)
    core = case.initial[3].core_writer
    core_head = await core.run(lambda writer: AuditLog(writer, core.clock).verify())
    paper_head = await paper.owner.run(lambda writer: AuditLog(writer, paper.owner.clock).verify())
    assert core_head.database_name == "core.db"
    assert paper_head.database_name == "paper.db"
    assert paper_head.sequence > 0
    debts = await case.execution._financial.primary_effect_debts(
        case.execution._records, deadline_ns=case.deadline()
    )
    tail = case.execution._operation_tail
    sys.stdout.write(f"DIAG_T18_DEBTS_FIRST {tail is not None and not tail.done()} {debts!r}\n")
    if debts:
        # DIAG only: join the actual FIFO turn (f756672d8e), then read the same debts again.
        async with case.execution._operation_turn():
            pass
        joined = await case.execution._financial.primary_effect_debts(
            case.execution._records, deadline_ns=case.deadline()
        )
        sys.stdout.write(f"DIAG_T18_DEBTS_AFTER_TURN_JOIN {joined!r}\n")
    assert debts == (), debts
    assert not case.execution._requests
    return history


async def submit_ioc(case: Campaign) -> Terminal:
    # Same genuine positive sizing as the current default fixture: Risk still sizes/clips.
    intent = execution_cases._actual_new_intent(case.execution, risk_fraction="0.0003")
    document = intent.model_dump(mode="json")
    document["time_in_force"] = TimeInForce("IOC")
    intent = TradeIntent.model_validate_json(canonical_bytes(document), strict=True)
    # One first caller deadline covers settings, submit and terminal wait.
    deadline = case.deadline()
    setting = await case.bootstrap.prepare_paper_settings(intent, deadline_ns=deadline)
    assert setting.verdict is SettingsVerdict.READY
    assert setting.code is None
    report = await case.bootstrap.submit_paper(intent, deadline_ns=deadline)
    assert report.code is None
    assert report.order_state is not None
    assert report.order_state.value == "ACKED"
    clock = case.initial[0].clock
    assert isinstance(clock, SystemClock)
    terminal = await full_cases._actual_ioc_terminal(clock, case.service, intent, report, deadline)
    key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    record = case.execution._records.record(key)
    assert record is not None
    assert record.client_id == terminal.client_id == report.client_id
    assert record.scope.book is RiskBook.PAPER
    history = await assert_flat_and_audited(case)
    full_cases._assert_actual_ioc_terminal_saved(history, terminal)
    machine = case.runtime.require_started_repository().machine_snapshot()
    primary_keys = [
        item for item, _raw in machine.dispatches if item.purpose is DispatchPurpose.PRIMARY
    ]
    assert primary_keys == [key]
    return Terminal(intent, key, record, terminal, machine, history)


async def assert_same_primary(case: Campaign, terminal: Terminal) -> None:
    record = case.execution._records.record(terminal.key)
    order = case.execution._records.order(terminal.key)
    assert record == terminal.record
    assert order is not None
    assert order.client_id == terminal.order.client_id
    assert order.order_id == terminal.order.order_id
    assert order.state is not None
    assert order.state.value == "EXPIRED"
    assert order.cumulative_quantity == 0
    machine = case.runtime.require_started_repository().machine_snapshot()
    assert machine.dispatches == terminal.machine.dispatches
    assert machine.orders == terminal.machine.orders
    assert machine.dispatch_states == terminal.machine.dispatch_states
    history = await assert_flat_and_audited(case)
    full_cases._assert_actual_ioc_terminal_saved(history, order)
    actual_orders = tuple(
        item
        for saved in history.latest
        if saved is not None
        for engine in saved.transition.state.engines
        for item in engine.orders
    )
    assert len(actual_orders) == 1
    assert actual_orders[0].request.client_id == terminal.order.client_id


async def fresh_ioc_race(case: Campaign) -> Terminal:
    """RC-FT20: all twenty callers enter before the first dispatch has completed."""
    intent = execution_cases._actual_new_intent(case.execution, risk_fraction="0.0003")
    document = intent.model_dump(mode="json")
    document["time_in_force"] = TimeInForce("IOC")
    intent = TradeIntent.model_validate_json(canonical_bytes(document), strict=True)
    settings_deadline = case.deadline()
    settings = await case.bootstrap.prepare_paper_settings(intent, deadline_ns=settings_deadline)
    assert settings.verdict is SettingsVerdict.READY
    assert settings.code is None
    before = case.runtime.require_started_repository().machine_snapshot()
    assert not any(key.purpose is DispatchPurpose.PRIMARY for key, _raw in before.dispatches)
    assert not any(key.purpose is DispatchPurpose.PRIMARY for key, _raw in before.orders)
    assert not any(key.purpose is DispatchPurpose.PRIMARY for key, _state in before.dispatch_states)
    deadline = case.deadline()
    reports = await asyncio.gather(
        *(
            case.bootstrap.submit_paper(intent, deadline_ns=deadline)
            for _ in range(CONCURRENT_DISPATCHES)
        )
    )
    accepted = [report for report in reports if report.status is ExecStatus.RECORDED]
    duplicates = [report for report in reports if report.status is ExecStatus.DUPLICATE]
    assert len(accepted) == 1
    assert len(duplicates) == CONCURRENT_DISPATCHES - 1
    assert all(report.code is RiskCode("RISK.DUPLICATE_INTENT") for report in duplicates)
    report = accepted[0]
    assert report.code is None
    assert report.order_state is OrderState.ACKED
    assert report.client_id is not None
    clock = case.initial[0].clock
    assert isinstance(clock, SystemClock)
    # The twenty completed submits keep their original shared send deadline. This is
    # a new read-only terminal/debt observation, with its own functional caller wait.
    order = await full_cases._actual_ioc_terminal(
        clock, case.service, intent, report, case.deadline()
    )
    key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    record = case.execution._records.record(key)
    assert record is not None
    assert record.client_id == report.client_id == order.client_id
    assert record.scope.book is RiskBook.PAPER
    history = await assert_flat_and_audited(case)
    full_cases._assert_actual_ioc_terminal_saved(history, order)
    machine = case.runtime.require_started_repository().machine_snapshot()
    assert [key for key, _raw in machine.dispatches if key.purpose is DispatchPurpose.PRIMARY] == [
        key
    ]
    return Terminal(intent, key, record, order, machine, history)


@dataclass(frozen=True)
class RestingEntry:
    intent: TradeIntent
    key: DispatchKey
    record: DispatchRecord
    order: OrderRecord


async def submit_resting_entry(case: Campaign) -> RestingEntry:
    """EX-T18's actual zero-fill working entry, accepted through default PAPER."""
    intent = execution_cases._actual_new_intent(case.execution, risk_fraction="0.0003")
    assert intent.time_in_force is TimeInForce("GTC")
    deadline = case.deadline()
    setting = await case.bootstrap.prepare_paper_settings(intent, deadline_ns=deadline)
    assert setting.verdict is SettingsVerdict.READY
    assert setting.code is None
    report = await case.bootstrap.submit_paper(intent, deadline_ns=deadline)
    assert report.status is ExecStatus.RECORDED
    assert report.code is None
    assert report.order_state is OrderState.ACKED
    key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    record = case.execution._records.record(key)
    order = case.execution._records.order(key)
    assert record is not None
    assert order is not None
    assert record.client_id == order.client_id == report.client_id
    assert order.order_id is not None
    assert order.state is OrderState.ACKED
    assert order.cumulative_quantity == 0
    # A working entry can still owe verification; require closure after its actual cancel.
    paper = case.runtime._paper
    assert paper is not None
    history = await paper.native_flat_history()
    assert history.latest
    assert history.financial is not None
    for saved in history.latest:
        assert saved is not None
        assert all(
            engine.quantity == 0 and not engine.fills for engine in saved.transition.state.engines
        )
    return RestingEntry(intent, key, record, order)


@contextmanager
def external_book_gap(actual: Environment) -> Iterator[list[str]]:
    """RC-FT28: real pu-chain break; actual loopback503 prevents a snapshot repair.

    Only the declared external exchange's IDs and REST response change. Recovery
    keeps the advanced external IDs; rolling them backwards would manufacture a
    different stale-feed failure. No Store/Root/receipt/Clock is written here.
    """
    rig = actual.initial[0]
    path = "/fapi/v1/depth"
    previous = rig.futures.routes[path]
    requests: list[str] = []

    def unavailable(message: Recorded) -> Reply:
        if message.query.get("symbol") != "BTCUSDT":
            return previous(message)
        assert message.method == "GET"
        requests.append(message.path)
        return error_reply(503, -1000, "SYNTHETIC RC-FT28 depth resync unavailable")

    rig.futures.route(path, unavailable)
    # The original peer emits this higher pu, while the real Hub still holds
    # the prior chain. It detects GAP itself and performs the real failed GET.
    actual.exchange.books["BTCUSDT", 1].baseline += BOOK_GAP_ID_STEP
    try:
        yield requests
    finally:
        rig.futures.route(path, previous)
        assert rig.futures.routes[path] is previous


def campaign_events(case: Campaign) -> EventSubscription:
    return case.execution._hub.subscribe_events(
        {MarketEventKind.TOP, MarketEventKind.VERDICT, MarketEventKind.HEALTH},
        {"BTCUSDT"},
        CAMPAIGN_EVENT_QUEUE,
        FeedPolicy.CONFLATE_BY_KEY,
    )


async def wait_missing_book(case: Campaign, events: EventSubscription, deadline_ns: int) -> None:
    """Wait on actual Hub events, never spin or drive a matching/quality operation."""
    clock = case.initial[0].clock
    async with asyncio.timeout((deadline_ns - clock.monotonic_ns()) / NS_PER_S):
        while True:
            verdict = case.execution._hub.view.verdict("BTCUSDT")
            if (
                not verdict.gate_open
                and case.execution._hub.view.book("BTCUSDT", None) is None
                and RiskCode("NTC.MISSING_ORDER_BOOK").value
                in {code.value for code in verdict.ntc_codes}
            ):
                return
            await events.get()


async def wait_entry_canceled(
    case: Campaign, entry: RestingEntry, events: EventSubscription, deadline_ns: int
) -> OrderRecord:
    """EX-T18: original automatic owner must cancel; reads never cause progress."""
    clock = case.initial[0].clock
    async with asyncio.timeout((deadline_ns - clock.monotonic_ns()) / NS_PER_S):
        while True:
            order = case.execution._records.order(entry.key)
            assert order is not None
            assert order.client_id == entry.order.client_id
            assert order.order_id == entry.order.order_id
            assert order.cumulative_quantity == 0
            if order.state is OrderState.CANCELED:
                # CANCELED is visible before this owner's terminal QUERY/FULL.
                # Join its original operation; perform no I/O while holding the lock.
                tail = case.execution._operation_tail
                pending = tail is not None and not tail.done()
                locked = case.execution._lock.locked()
                sys.stdout.write(f"DIAG_T18_CANCELED_SEEN {locked} {pending}\n")
                async with case.execution._lock:
                    pass
                tail = case.execution._operation_tail
                pending = tail is not None and not tail.done()
                sys.stdout.write(f"DIAG_T18_AFTER_LOCK_JOIN {pending}\n")
                return order
            await events.get()
