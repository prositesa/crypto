"""Actual a820 review counterexamples. No synthetic authority/receipt/Store rows."""

from __future__ import annotations

import asyncio
import threading
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.service import test_default_paper_execution as execution_cases
from tests.unit.service import test_entry_ttl_lifetime as expiry_cases
from trader.execution.engine import ExecEngine
from trader.marketdata.events import MarketEventKind
from trader.marketdata.feeds import FeedPolicy
from trader.store import core_database_settings
from trader.store.repos.paper_risk import NativePaperPrimaryReadDeadlineError
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import paper_entry_cancel, paper_financial_source
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import OrderState

if TYPE_CHECKING:
    from concurrent.futures import Future
    from pathlib import Path

    from tests.unit.service import test_native_paper_initial_state as initial_cases
    from tests.unit.service.native_paper_market_peer import _CrossingPeer
    from trader.config.settings import Settings
    from trader.execution.system import SystemReport, SystemWrite
    from trader.risk.native_paper import NativePaperMachineSnapshot
    from trader.store.connection import WriterConnection
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.venue_write_binding import WriteOperation

crossing_peer = expiry_cases.crossing_peer
__all__ = ["crossing_peer"]


async def _queue_probe(
    stage: paper_entry_cancel.EntryCancelStage, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = stage.source
    operation = stage.operation
    assert operation is not None
    paper = operation.binding.owners.binding.paper()
    assert paper is not None
    entered, release = threading.Event(), threading.Event()
    blocked: list[Future[None]] = []
    original = paper_financial_source.NativePaperFinancialSource.read_entry_cancel_origin

    def pause(writer: WriterConnection) -> None:
        assert not writer.transaction_active
        entered.set()
        assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

    async def queue_before_result(
        actual: paper_financial_source.NativePaperFinancialSource,
        actor: object,
        key: DispatchKey,
        machine: NativePaperMachineSnapshot,
        *,
        deadline_ns: int,
    ) -> tuple[DispatchRecord, str]:
        result = await original(actual, actor, key, machine, deadline_ns=deadline_ns)
        if actual is source and key == stage.request.dispatch_key:
            blocked.append(paper.owner._submit_work(pause))
        return result

    monkeypatch.setattr(
        paper_financial_source.NativePaperFinancialSource,
        "read_entry_cancel_origin",
        queue_before_result,
    )
    origin = paper_financial_source._CHECK_SOURCE(source)
    clock = stage.actor._owner.clock
    deadline = clock.monotonic_ns() + origin.read_wait_ns
    read = asyncio.create_task(
        source.read_entry_cancel_result(
            stage.actor, stage.request.dispatch_key, deadline_ns=deadline
        )
    )
    try:
        assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        await asyncio.sleep(max(0, deadline - clock.monotonic_ns()) / NS_PER_S)
        # Finite loop scheduling barriers, not a sleep increment or a retry.
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert read.done(), "actual CANCEL result READ exceeded its original queue-wait cap"
        with pytest.raises(TimeoutError):
            await read
        assert not release.is_set()
    finally:
        release.set()
        for native in blocked:
            await asyncio.shield(asyncio.wrap_future(native))
        await paper.owner.run(
            lambda writer: paper_financial_source._economic_barrier(paper, writer)
        )
        await asyncio.gather(read, return_exceptions=True)
    assert paper.owner._write_jobs == 0
    assert any(
        isinstance(error, NativePaperPrimaryReadDeadlineError)
        for error in operation.binding.failures
    )


def test_original_cancel_result_read_bounds_writer_queue_and_drains_owned_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, crossing_peer: _CrossingPeer
) -> None:
    original = paper_entry_cancel._cancel_one
    checked: list[DispatchKey] = []

    async def probe(stage: paper_entry_cancel.EntryCancelStage) -> None:
        await original(stage)
        if stage.expiry is not None:
            await _queue_probe(stage, monkeypatch)
            checked.append(stage.request.dispatch_key)

    monkeypatch.setattr(paper_entry_cancel, "_cancel_one", probe)
    assert crossing_peer.crossed is None
    with pytest.raises((NativePaperPrimaryReadDeadlineError, BaseExceptionGroup)) as actual:
        asyncio.run(
            expiry_cases._actual_expiry(tmp_path, monkeypatch, require_unlocked=True, dormant=True)
        )
    assert all(
        isinstance(item, NativePaperPrimaryReadDeadlineError)
        for item in execution_cases._exception_leaves(actual.value)
    ), "unexpected failure, not the retained original expired READ"
    assert len(checked) == 1


@dataclass(frozen=True)
class _ProgressFiles:
    settings: Settings
    primary: DispatchKey
    cancel: DispatchRecord
    final_quantity: str


async def _cross_current_primary(
    owner: NativePaperExecution, peer: _CrossingPeer, key: DispatchKey
) -> None:
    saved = owner._plans._owned().venue._saved
    assert saved is not None
    matches = tuple(
        (engine, order)
        for engine in saved.transition.state.engines
        for order in engine.orders
        if order.request.dispatch_key == key
    )
    assert len(matches) == 1
    engine, order = matches[0]
    assert order.status.value == "NEW"
    assert order.request.price is not None
    before = owner._hub.view.book(owner._keys[0].symbol, 1)
    assert before is not None
    subscription = owner._hub.subscribe_events(
        (MarketEventKind.TOP,), (owner._keys[0].symbol,), 1, FeedPolicy.CONFLATE_BY_KEY
    )
    try:
        bid, ask = peer.arm(order.request.price, engine.profile.price_tick)
        assert bid < ask < order.request.price
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            while True:
                current = owner._hub.view.book(owner._keys[0].symbol, 1)
                if (
                    current is not None
                    and current.last_update_id > before.last_update_id
                    and current.bids[0][0] == bid
                    and current.asks[0][0] == ask
                ):
                    return
                await subscription.get()
    finally:
        subscription.close()


async def _leave_created_then_real_fill(
    directory: Path,
    monkeypatch: pytest.MonkeyPatch,
    peer: _CrossingPeer,
    interrupted: RuntimeError,
    saved: list[_ProgressFiles],
) -> None:
    expiry_cases._maker_script(monkeypatch)
    async with expiry_cases._original_ai_owner(directory, monkeypatch) as (service, owner, entry):
        original = ExecEngine._system_handoff
        entered = asyncio.Event()

        async def before_tx2(
            engine: ExecEngine,
            operation: WriteOperation,
            request: SystemWrite,
            record: DispatchRecord,
        ) -> SystemReport:
            if engine is owner._engine and record.key.purpose is DispatchPurpose.CANCEL_ENTRY:
                assert owner._records.dispatch_state(record.key) == "CREATED"
                entered.set()
                raise interrupted
            return await original(engine, operation, request, record)

        with monkeypatch.context() as cut:
            cut.setattr(ExecEngine, "_system_handoff", before_tx2)
            terms = expiry_cases._original_terms(owner, entry)
            deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            await service.submit_tool(entry, deadline_ns=deadline, original_entry_terms=terms)
            assert terms.entry_expires_mono_ns is not None
            wait = max(0, terms.entry_expires_mono_ns - owner._clock.monotonic_ns())
            async with asyncio.timeout(wait / NS_PER_S + FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await entered.wait()
            market = owner._market
            assert market is not None
            await asyncio.gather(market, return_exceptions=True)
            assert market.exception() is interrupted
        primary = DispatchKey(entry.intent_id, DispatchPurpose.PRIMARY, 0, 0)
        cancel = DispatchKey(entry.intent_id, DispatchPurpose.CANCEL_ENTRY, 0, 0)
        record = owner._records.record(cancel)
        assert record is not None
        assert owner._records.dispatch_state(cancel) == "CREATED"
        await _cross_current_primary(owner, peer, primary)
        # Actual public evaluate retains its own original request Task and calls
        # the same market/fill/protection path. It grants no second order.
        deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        await service.evaluate(entry, deadline_ns=deadline)
        current = owner._records.order(primary)
        assert current is not None
        assert current.state in {OrderState.PARTIALLY_FILLED, OrderState.FILLED}
        assert current.cumulative_quantity > 0
        assert owner._records.dispatch_state(cancel) == "CREATED"
        saved.append(
            _ProgressFiles(
                owner._runtime._settings, primary, record, str(current.cumulative_quantity)
            )
        )


async def _resume_progress_files(
    saved: _ProgressFiles,
    initial: initial_cases.InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with execution_cases._reopened_recovery_service(initial, monkeypatch) as service:
        assert await service.start() is service.runtime
        owner = service._execution
        assert owner is not None
        assert owner._records.record(saved.cancel.key) == saved.cancel
        assert owner._records.dispatch_state(saved.cancel.key) == "NOT_SENT"
        current = owner._records.order(saved.primary)
        assert current is not None
        assert str(current.cumulative_quantity) == saved.final_quantity


def test_created_cancel_bookkeeping_survives_actual_primary_progress_before_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, crossing_peer: _CrossingPeer
) -> None:
    interrupted = RuntimeError("original cancel before TX2")
    images: list[_ProgressFiles] = []
    with pytest.raises((RuntimeError, BaseExceptionGroup)) as actual:
        asyncio.run(
            _leave_created_then_real_fill(tmp_path, monkeypatch, crossing_peer, interrupted, images)
        )
    assert len(images) == 1
    assert all(error is interrupted for error in execution_cases._exception_leaves(actual.value))
    saved = images[0]
    with loopback_rig() as rig, peer.LoopbackStreams() as streams:
        store = ExecutionStoreRuntime(rig.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        try:
            store.open_writer(
                core_database_settings(
                    saved.settings.bootstrap.data_path(), busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                ),
                wait_for_dead_holder=True,
            )
            asyncio.run(
                _resume_progress_files(saved, (rig, streams, saved.settings, store), monkeypatch)
            )
        finally:
            store.close()
