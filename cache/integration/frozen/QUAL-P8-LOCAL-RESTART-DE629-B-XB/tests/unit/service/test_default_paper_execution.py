"""Genuine native Service/Hub/primary owner; only external peers supply DATA."""

from __future__ import annotations

import asyncio
import json
import sys
from contextlib import AsyncExitStack, asynccontextmanager, contextmanager, nullcontext
from types import FunctionType
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.paper_brain_policy import healthy_external_brain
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
from tests.unit.service.test_default_paper_bootstrap import _join_startup_witness_task
from trader.config.settings import Settings
from trader.execution import dispatch as original_dispatch
from trader.execution.engine import ExecEngine, ExecStatus
from trader.execution.intake import IntakeResult
from trader.execution.settings_writes import SettingsVerdict
from trader.marketdata.session import MarketHub
from trader.risk.native_paper import NativePaperRiskRepository
from trader.risk.paper_config import NativePaperConfigurationOwner
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.migrate import paper_database_settings
from trader.store.repos.events import read_events
from trader.store.repos.paper import PaperRepository
from trader.store.repos.paper_risk import PAPER_RISK_EVENT_KIND, PaperRiskEvent
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import paper_financial_source
from trader.sys.service.paper_clock import NativePaperClockBundle
from trader.sys.service.paper_execution import NativePaperExecution, NativePaperExecutionUnavailable
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader.sys.service.paper_service import (
    NativePaperService,
    NativePaperServiceRecoveryHeldError,
)
from trader.sys.service.retained_job import RetainedJob
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import OrderState
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import plain_object
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
    from pathlib import Path
    from threading import Event

    from trader.store.connection import WriterConnection


@asynccontextmanager
async def _owner_case(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    declared: bool = False,
    two_keys: bool = False,
    healthy_brain: bool = False,
) -> AsyncIterator[tuple[NativePaperService, NativePaperExecution]]:
    with loopback_rig() as rig, peer.LoopbackStreams() as streams:
        assert isinstance(rig.clock, SystemClock)
        async with (
            input_cases._offloop_actual_core(tmp_path, rig.clock) as (settings, store, _core),
            service_cases._public(rig, streams, monkeypatch) as (source, parts, wiring),
            (
                healthy_external_brain(tmp_path, settings, monkeypatch)
                if healthy_brain
                else nullcontext()
            ) as ai_health,
        ):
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
                    ai_health=ai_health,
                )
                async with AsyncExitStack() as market_peers:
                    primary: BaseException | None = None
                    try:
                        with (
                            _extra_key_startup_marks(rig, monkeypatch)
                            if two_keys
                            else nullcontext()
                        ):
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
                        market_peers.enter_context(
                            _genuine_market_peer(initial, service) if declared else nullcontext()
                        )
                        market_peers.enter_context(
                            _extra_key_market(initial, monkeypatch) if two_keys else nullcontext()
                        )
                        yield service, owner
                    except BaseException as error:
                        primary = error
                        raise
                    finally:
                        try:
                            await service.close()
                        except BaseException as cleanup:
                            if primary is not None and cleanup is not primary:
                                raise BaseExceptionGroup(
                                    "owner body and service retirement", [primary, cleanup]
                                ) from None
                            raise


@contextmanager
def _extra_key_profile(rig: object) -> Iterator[None]:
    """ETHUSDT's settled funding history: the same USD-M schedule and prints as BTCUSDT.

    The exchange settles every USD-M perpetual at the same times, so ETH's history is the
    BTC route's own rows with the symbol replaced; its stream mark's next funding time is
    BTC's (``_eth_shares_btc_funding``). Two independently drawn anchors could never meet
    the funding forecast's period rule.
    """
    from tests.unit.binance_read.rig import LoopbackRig  # noqa: PLC0415

    assert type(rig) is LoopbackRig
    path = "/fapi/v1/fundingRate"
    previous = rig.futures.routes[path]

    def funding(message: Recorded) -> Reply:
        reply = previous(message)
        if message.query.get("symbol") != "ETHUSDT":
            return reply
        rows = json.loads(reply.body)
        assert {row["symbol"] for row in rows} == {"BTCUSDT"}
        return json_reply([{**row, "symbol": "ETHUSDT"} for row in rows])

    rig.futures.route(path, funding)
    try:
        yield
    finally:
        rig.futures.route(path, previous)


def _eth_shares_btc_funding(wires: list[str], eth_mark: dict[str, object]) -> list[str]:
    """Every mark array carries ETHUSDT with BTCUSDT's next funding time, as the exchange does.

    A missing ETH row (the base peer's array holds BTC only) gets ``eth_mark`` at the frame's
    event time; a present one keeps its own prices. BTC's row is never changed.
    """
    output: list[str] = []
    for wire in wires:
        document = json.loads(wire)
        if document["stream"] not in ("!markPrice@arr@1s", "!markPrice@arr"):
            output.append(wire)
            continue
        rows = document["data"]
        btc = [row for row in rows if (row["s"], row["st"]) == ("BTCUSDT", 1)]
        assert len(btc) == 1
        eth = [row for row in rows if (row["s"], row["st"]) == ("ETHUSDT", 1)]
        if not eth:
            rows.append({**eth_mark, "E": btc[0]["E"]})
            eth = rows[-1:]
        for row in eth:
            row["T"] = btc[0]["T"]
        output.append(json.dumps(document))
    return output


@contextmanager
def _extra_key_startup_marks(
    initial_rig: object, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """ETHUSDT's stream mark during service.start(), before the declared peer is installed.

    The base loopback peer's mark array holds BTCUSDT only; the exchange's holds every listed
    contract. The funding bootstrap of each selected key needs that key's published stream
    mark, so the second key is added to the array here (removed before the declared peer,
    whose own expansion supplies it afterwards).
    """
    from tests.unit.binance_read.rig import LoopbackRig  # noqa: PLC0415

    assert type(initial_rig) is LoopbackRig
    _top, eth_mark = actor_cases._declared_universe_payloads(initial_rig.futures.server_time_ms())[
        "ETHUSDT", 1
    ]
    original = peer.synthetic_frame

    def frame(name: str, now: int, counter: int) -> str | None:
        wire = original(name, now, counter)
        if wire is None:
            return None
        return _eth_shares_btc_funding([wire], eth_mark)[0]

    with monkeypatch.context() as mutation:
        mutation.setattr(peer, "synthetic_frame", frame)
        yield


@contextmanager
def _extra_key_market(
    initial: initial_cases.InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """What the declared peer does not serve for the second key: its 24h statistics and
    BTC's funding schedule on its stream mark.

    Since the declared peer serves every watched key (ETHUSDT included) with one book, diff
    stream, bookTicker, aggregate row, kline and REST history sharing one id sequence, this
    helper no longer serves ETH depth, klines or stream frames of its own: a second, offset
    id sequence desynchronised ETH's book (MD-30.BOOK_DESYNC) and left its candles missing.
    """
    rig = initial[0]
    path = "/fapi/v1/ticker/24hr"
    previous = rig.futures.routes[path]
    _top, mark = actor_cases._declared_universe_payloads(rig.futures.server_time_ms())["ETHUSDT", 1]
    original_frames = peer.synthetic_frames

    def statistics(message: Recorded) -> Reply:
        if message.query.get("symbol") != "ETHUSDT":
            return previous(message)
        now = rig.futures.server_time_ms()
        return json_reply(
            {
                "symbol": "ETHUSDT",
                "quoteVolume": "1000000000",
                "lastPrice": str(mark["p"]),
                "openTime": now - 86400000,
                "closeTime": now,
            }
        )

    def frames(names: list[str], now: int, counters: dict[str, int]) -> list[str]:
        return _eth_shares_btc_funding(original_frames(names, now, counters), mark)

    with monkeypatch.context() as mutation:
        rig.futures.route(path, statistics)
        mutation.setattr(peer, "synthetic_frames", frames)
        try:
            yield
        finally:
            rig.futures.route(path, previous)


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


def _actual_new_intent(
    owner: NativePaperExecution, *, risk_fraction: str | None = None
) -> TradeIntent:
    document = plain_object(on_book(entry_case(), RiskBook.PAPER)[0])
    if risk_fraction is not None:
        # Native PAPER costs include stop slippage: 1.50 USD buys less than one BTC lot.
        # Positive callers request 3 USD of risk; the original limits still size the order.
        document["sizing"] = {"basis": "RISK_FRACTION", "value": risk_fraction}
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
                with pytest.raises(
                    NativePaperExecutionUnavailable, match="PAPER_EXECUTION_SELECTED_KEYS_REQUIRED"
                ):
                    NativePaperExecution(
                        owner._runtime, owner._preview, owner._bundle, owner._financial, owner._hub
                    )
                assert not owner._hub.running
            finally:
                object.__setattr__(parts, "keys", original)
            assert service.execution == (False, 0)

    run_async(scenario())


def test_actual_service_primary_submit_has_original_answer_and_unchanged_parent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True, healthy_brain=True) as (
            service,
            owner,
        ):
            await service.start_execution()
            intent = _actual_new_intent(owner, risk_fraction="0.0003")
            initial_risk = owner._repository.read(RiskBook.PAPER)
            assert initial_risk is not None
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
            current_risk = owner._repository.read(RiskBook.PAPER)
            assert current_risk is not None
            assert current_risk.stamp.revision > initial_risk.stamp.revision
            for observed in current_risk.states:
                assert observed.day.start_equity is not None
                assert observed.ledger.total_hwm_nav is not None
                # First opening fees remain attached to the open quantity; a later
                # partial exit, not this opening, recognizes its actual net result.
                assert observed.day.realized_net.fraction == 0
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
        async with _owner_case(tmp_path, monkeypatch, declared=True, healthy_brain=True) as (
            service,
            owner,
        ):
            await service.start_execution()
            intent = _actual_new_intent(owner, risk_fraction="0.0003")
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


def test_issued_request_ledger_retains_actual_pending_work(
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
                    (retained,) = ledger
                    assert not retained.done()
                    assert owner.pending == 1
                    assert service.execution == (True, 1)
                finally:
                    release.set()
                    await observer
                assert not ledger
                assert owner._requests is ledger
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
            primary: BaseException | None = None
            observer_retrieved = False
            try:
                gate_entered = await asyncio.to_thread(
                    entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                )
                if not gate_entered and observer.done():
                    observer_retrieved = True
                    observer.result()
                assert gate_entered
                observer.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await observer
                observer_retrieved = True
                ledger = owner._requests
                seen_ledger.append(ledger)
                assert len(ledger) == 1
                retained = next(iter(ledger))
            except BaseException as error:
                primary = error
                raise
            finally:
                release.set()
                if not observer_retrieved:
                    await _retire_request_observer(observer, primary)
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
        with pytest.raises(RuntimeError) as closed:
            await _detached_failure_scenario(tmp_path, monkeypatch, failure, ledgers)
        assert closed.value is failure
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


@asynccontextmanager
async def _reopened_recovery_service(
    initial: initial_cases.InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[NativePaperService]:
    """Original public graph over the retained Settings and reopened same Core files."""
    rig, streams, settings, store = initial
    async with service_cases._public(rig, streams, monkeypatch) as (source, parts, wiring):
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
    retired: asyncio.CancelledError | None = None
    async with AsyncExitStack() as contexts:
        service, owner = await contexts.enter_async_context(
            _owner_case(directory, monkeypatch, declared=True, healthy_brain=True)
        )
        await service.start_execution()
        intent = _actual_new_intent(owner, risk_fraction="0.0003")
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
        settings = owner._runtime._settings
        directory = settings.bootstrap.data_path()
        files = (
            core_database_settings(directory).path,
            paper_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).path,
        )
        saved.update(
            settings=settings,
            database_ids=tuple(
                (str(path), path.stat().st_dev, path.stat().st_ino) for path in files
            ),
            key=key,
            order=order,
            owner=owner,
            record=owner._records.record(key),
            machine=owner._repository.machine_snapshot(),
            events=await _actual_system_events(owner),
        )
        with _actual_retirement_returns(service, owner) as returned:
            # Only original Service teardown may report this retained cancellation.
            with pytest.raises(asyncio.CancelledError) as closed:
                await contexts.aclose()
            retired = closed.value
    assert retired is not None
    assert any(isinstance(error, asyncio.CancelledError) for error in _exception_leaves(retired))
    prior_owner = saved["owner"]
    assert type(prior_owner) is NativePaperExecution
    assert prior_owner._closing is not None
    assert prior_owner._closing.done()
    assert not prior_owner._requests

    assert [label for label, _value in returned] == [
        "execution",
        "hub",
        "contexts",
        "clock",
        "runtime",
    ]
    job = service._runtime_job
    assert type(job) is RetainedJob
    assert job.physical_reaped
    errors = prior_owner._closing.result()
    assert len(errors) == 1
    assert type(errors[0]) is asyncio.CancelledError
    assert returned[0][1] is errors
    retirement = service._retirement
    assert retirement is not None
    assert retirement.done()
    assert retirement.cancelled()
    # shield cancels its outer Future without consuming the inner Task's error.
    # This first result() retrieves the exact error; repeated reads need not do so.
    with pytest.raises(asyncio.CancelledError) as original:
        retirement.result()
    assert original.value is errors[0]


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
    initial: initial_cases.InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    state: str,
    saved: dict[str, object],
) -> None:
    failure = (
        pytest.raises(NativePaperServiceRecoveryHeldError) if state == "SENT" else nullcontext()
    )
    with failure:
        async with _reopened_recovery_service(initial, monkeypatch) as service:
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
    settings = saved["settings"]
    assert type(settings) is Settings
    directory = settings.bootstrap.data_path()
    files = (
        core_database_settings(directory).path,
        paper_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).path,
    )
    with loopback_rig() as rig, peer.LoopbackStreams() as streams:
        store = ExecutionStoreRuntime(rig.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        try:
            # Reopen outside asyncio with no fresh paths, bootstrap writes or configuration seed.
            store.open_writer(
                core_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
                wait_for_dead_holder=True,
            )
            assert (
                tuple((str(path), path.stat().st_dev, path.stat().st_ino) for path in files)
                == saved["database_ids"]
            )
            initial = rig, streams, settings, store
            run_async(_resume_original_service_files(initial, monkeypatch, state, saved))
        finally:
            store.close()


@contextmanager
def _fail_original_recovery(
    service: NativePaperService, failure: RuntimeError
) -> Iterator[list[NativePaperExecution]]:
    """Fail the actual retained recovery Task at its original ExecEngine.resume start."""
    code = ExecEngine.resume.__code__
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, value in enumerate(before) if value is None)
    found: list[NativePaperExecution] = []

    def entered(actual: object, _offset: int) -> None:
        assert actual is code
        staged = service._staged_inputs
        assert staged is not None
        owner = staged[2]
        task = asyncio.current_task()
        assert task is not None
        assert task is owner._recovery
        assert any(task is item for item in owner._requests)
        found.append(owner)
        raise failure

    monitor.use_tool_id(tool, "failed-original-recovery-task")
    previous = monitor.register_callback(tool, monitor.events.PY_START, entered)
    local = monitor.get_local_events(tool, code)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield found
    finally:
        monitor.set_local_events(tool, code, local)
        monitor.register_callback(tool, monitor.events.PY_START, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


async def _failed_recovery_scenario(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: RuntimeError,
    owners: list[NativePaperExecution],
) -> None:
    async with _unstarted_recovery_service(tmp_path, monkeypatch) as service:
        with (
            _fail_original_recovery(service, failure) as found,
            pytest.raises(RuntimeError) as started,
        ):
            await service.start()
        assert started.value is failure
        owners.extend(found)
        assert service.runtime is None
        assert service.preview_inputs is None


def test_failed_original_pre_s9_recovery_drains_the_original_task(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        failure = RuntimeError("actual original pre-S9 recovery failure")
        found: list[NativePaperExecution] = []
        with pytest.raises(BaseExceptionGroup) as retired:
            await _failed_recovery_scenario(tmp_path, monkeypatch, failure, found)
        assert failure in tuple(_exception_leaves(retired.value))
        assert len(found) == 1
        owner = found[0]
        recovery = owner._recovery
        assert recovery is not None
        assert recovery.exception() is failure
        closing = owner._closing
        assert closing is not None
        assert closing.done()
        assert closing.result() == (failure,)
        assert not owner._requests

    run_async(scenario())


async def _paper_order_rows(owner: NativePaperExecution) -> int:
    paper = owner._runtime._paper
    assert paper is not None

    def read(writer: WriterConnection) -> int:
        assert writer is paper.owner._writer
        ((count,),) = writer.query("SELECT COUNT(*) FROM paper_order")
        assert type(count) is int
        return count

    rows: int = await paper.owner.run(read)
    return rows


def test_unstarted_execution_refuses_every_entry_before_any_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, owner):
            assert not owner.started
            intent = _actual_new_intent(owner)
            key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
            deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            before = await _paper_order_rows(owner)
            machine = owner._repository.machine_snapshot()
            entries: tuple[Callable[..., Awaitable[object]], ...] = (
                owner.submit,
                owner.evaluate,
                owner.prepare_settings,
            )
            for entry in entries:
                with pytest.raises(
                    NativePaperExecutionUnavailable,
                    match="PAPER_EXECUTION_ORIGINAL_MANUAL_REQUEST_REQUIRED",
                ):
                    await entry(intent, deadline_ns=deadline)
                assert not owner._requests
            assert await _paper_order_rows(owner) == before
            assert owner._records.record(key) is None
            assert owner._repository.machine_snapshot() == machine
            assert owner._last_market is None
            assert not owner._hub.running
            assert service.execution == (False, 0)

    run_async(scenario())


def test_released_original_recovery_refuses_a_second_recovery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, owner):
            # Service start ran the one original pre-S9 recovery and released it.
            recovery = owner._recovery
            assert recovery is not None
            assert recovery.done()
            assert recovery not in owner._requests
            with pytest.raises(
                NativePaperExecutionUnavailable,
                match="PAPER_EXECUTION_ORIGINAL_RECOVERY_TASK_REQUIRED",
            ):
                await owner.recover_before_s9()
            assert owner._recovery is recovery
            assert not owner._requests
            assert service.execution == (False, 0)

    run_async(scenario())


def test_closed_execution_refuses_entries_and_keeps_its_retirement_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (_service, owner):
            intent = _actual_new_intent(owner)
            deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            await owner.close()
            closing = owner._closing
            assert closing is not None
            assert closing.done()
            result = closing.result()
            with pytest.raises(NativePaperExecutionUnavailable, match="PAPER_EXECUTION_CLOSED"):
                owner.state()
            with pytest.raises(NativePaperExecutionUnavailable, match="PAPER_EXECUTION_CLOSED"):
                await owner.submit(intent, deadline_ns=deadline)
            with pytest.raises(NativePaperExecutionUnavailable, match="PAPER_EXECUTION_CLOSED"):
                await owner.recover_before_s9()
            with pytest.raises(NativePaperExecutionUnavailable, match="PAPER_EXECUTION_CLOSED"):
                await owner.start()
            assert owner._startup is None
            assert not owner._requests
            assert owner.pending == 0
            assert owner.observation_error is None
            assert await owner.drain() is result
            assert owner._closing is closing
            assert not owner._hub.running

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


def test_default_paper_execution_pins_its_subject_constants() -> None:
    assert OrderState.CREATED.value == "CREATED"
    assert OrderState.SENT.value == "SENT"
    assert PAPER_RISK_EVENT_KIND == "PAPER_RISK_PUBLICATION_V2"
    assert WriteOperation.LEVERAGE.value == "LEVERAGE"


async def _retire_request_observer[T](
    observer: asyncio.Task[T], primary: BaseException | None
) -> None:
    failures: list[BaseException] = []
    cancelled_here = not observer.done()
    if cancelled_here:
        observer.cancel()
    await _join_startup_witness_task(observer, failures, cancelled_expected=cancelled_here)
    secondary = [error for error in failures if error is not primary]
    if secondary:
        if primary is not None:
            secondary.insert(0, primary)
        raise BaseExceptionGroup("request observer cleanup", secondary) from None


def test_actual_market_writer_wait_does_not_hold_execution_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The original Writer pause must not retain a facade lock across I/O."""

    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            await service.start_execution()
            with _pause_request_market(owner) as (entered, release):
                intent = _actual_new_intent(owner)
                deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                observer = asyncio.create_task(service.evaluate(intent, deadline_ns=deadline))
                try:
                    assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    assert not owner._lock.locked()
                finally:
                    release.set()
                    await observer

    run_async(scenario())


def test_actual_requests_keep_fifo_after_waiting_observer_is_cancelled(  # noqa: PLR0915 -- One genuine owner lifecycle.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- Preserve order and physical release in one lifetime.
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            await service.start_execution()
            original = type(owner._intake).evaluate
            code = original.__code__
            monitor = sys.monitoring
            tool = next(index for index in range(6) if monitor.get_tool(index) is None)
            seen: list[asyncio.Task[object]] = []

            def entered_intake(actual: object, _offset: int) -> None:
                task = asyncio.current_task()
                if actual is code and task in owner._requests:
                    assert task is not None
                    seen.append(task)

            monitor.use_tool_id(tool, "actual-paper-intake-order")
            previous = monitor.register_callback(tool, monitor.events.PY_START, entered_intake)
            local = monitor.get_local_events(tool, code)
            monitor.set_local_events(tool, code, monitor.events.PY_START)
            try:
                with _pause_request_market(owner) as (entered, release):
                    intent = _actual_new_intent(owner)
                    deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                    first = asyncio.create_task(service.evaluate(intent, deadline_ns=deadline))
                    second = third = None
                    try:
                        assert await asyncio.to_thread(
                            entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                        )
                        (first_owned,) = owner._requests
                        second = asyncio.create_task(service.evaluate(intent, deadline_ns=deadline))
                        await asyncio.sleep(0)
                        await asyncio.sleep(0)
                        (second_owned,) = owner._requests - {first_owned}
                        second.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await second
                        third = asyncio.create_task(service.evaluate(intent, deadline_ns=deadline))
                        await asyncio.sleep(0)
                        await asyncio.sleep(0)
                        (third_owned,) = owner._requests - {first_owned, second_owned}
                        assert not second_owned.done()
                        assert not third_owned.done()
                    finally:
                        release.set()
                        first_result = await first
                        if third is not None:
                            third_result = await third
                    second_result = await asyncio.shield(second_owned)
                    assert isinstance(second_result, IntakeResult)
                    assert seen == [first_owned, second_owned, third_owned]
                    assert not first_result.replayed
                    assert second_result.replayed
                    assert third_result.replayed
                    assert first_result.answer is not None
                    assert first_result.answer is second_result.answer is third_result.answer
            finally:
                monitor.set_local_events(tool, code, local)
                monitor.register_callback(tool, monitor.events.PY_START, previous)
                monitor.free_tool_id(tool)
                assert type(owner._intake).evaluate is original

    run_async(scenario())


def test_cancelled_waiting_operation_does_not_release_live_predecessor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch, declared=True) as (service, owner):
            await service.start_execution()
            with _pause_request_market(owner) as (entered, release):
                intent = _actual_new_intent(owner)
                deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                first = asyncio.create_task(service.evaluate(intent, deadline_ns=deadline))
                waiting = third = None
                try:
                    assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    waiting = asyncio.create_task(owner._evaluate(intent, deadline))
                    await asyncio.sleep(0)
                    third = asyncio.create_task(service.evaluate(intent, deadline_ns=deadline))
                    await asyncio.sleep(0)
                    await asyncio.sleep(0)
                    waiting.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await waiting
                    await asyncio.sleep(0)
                    assert not third.done()
                    assert owner.pending == 2
                finally:
                    release.set()
                    await first
                    if third is not None:
                        await third

    run_async(scenario())
