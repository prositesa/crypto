"""Reusable retained-job owner over ORIGINAL native financial callbacks, facts DATA.

No new financial facade is imported. Actual FULL SQL/RAM/outbox oracles and
physical pool join precede disposal of the real native Store fixture.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Event, Thread, current_thread
from typing import TYPE_CHECKING

import pytest

from tests.unit.execution.test_native_oms_outcome import (
    assert_current,
    financial_count,
    native_fill_rig,
    partial,
)
from tests.unit.execution.test_oms import outbox
from tests.unit.execution.test_oms_fills import fill_count
from tests.unit.execution.test_order_table import native
from trader.execution.oms import FillTransition, OrderOutcomeTransition
from trader.sys.service.retained_job import RetainedJob
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_machine import OrderState

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.execution.test_native_oms_outcome import NativeFillRig
    from trader.store.connection import WriterConnection
    from trader_domain.exec_machine import OrderEvidence


def native_directory(tmp_path: Path) -> Path:
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    return directory


def assert_retained(
    owner: RetainedJob[FillTransition | OrderOutcomeTransition], *, running: bool
) -> None:
    assert owner.pending is running
    assert owner.uncollected
    assert owner.last_error is None
    assert not owner.release_ready


async def leave_and_collect(
    owner: RetainedJob[FillTransition | OrderOutcomeTransition],
    current: NativeFillRig,
    evidence: OrderEvidence,
    action: str,
    stop: str,
    deadline_ms: int,
    release: Event,
) -> FillTransition | OrderOutcomeTransition:
    store = current.risk.runtime
    original_root = current.risk.durable.repository._root
    deadline = store.clock.monotonic_ns() + deadline_ms * 1_000_000
    operation = current.publisher.fill if action == "fill" else current.publisher.outcome

    async def method() -> FillTransition | OrderOutcomeTransition | None:
        owner.start(
            lambda: operation(current.fill.dispatch.key, current.fill.order, evidence),
            deadline_ns=deadline,
        )
        return await owner.collect(deadline_ns=deadline)

    progress: list[str] = []
    pending = asyncio.create_task(method())
    asyncio.get_running_loop().call_soon(progress.append, "control yielded")
    try:
        if stop == "cancel":
            await asyncio.sleep(0)
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
        else:
            async with asyncio.timeout(1):
                with pytest.raises(TimeoutError):
                    await pending
        assert progress == ["control yielded"]
        assert_retained(owner, running=True)
        assert not store._closed
        assert current.risk.durable.repository._root is original_root
        held = owner._native
        assert held is not None
        with pytest.raises(RuntimeError, match="UNCOLLECTED"):
            await method()
        async with asyncio.timeout(1):
            with pytest.raises(TimeoutError):
                await owner.close(deadline_ns=deadline)
        assert owner._native is held
        assert not store._closed
        async with owner._collect_lock:
            cleanup = asyncio.create_task(owner.quiesce())
            await asyncio.sleep(0.06)
            assert not cleanup.done()
            release.set()
            await asyncio.wrap_future(held)
            assert_retained(owner, running=False)
        result = await cleanup
        assert isinstance(result, (FillTransition, OrderOutcomeTransition))
        assert owner.release_ready
        assert await owner.close(deadline_ns=deadline) is None
        return result
    finally:
        release.set()
        held = owner._native
        if held is not None:
            await asyncio.wrap_future(held)
        await owner.close(deadline_ns=deadline)


@pytest.mark.parametrize("action", ["fill", "outcome"])
@pytest.mark.parametrize("stop", ["deadline", "cancel"])
@pytest.mark.parametrize(("report_ms", "deadline_ms"), [(25, 10_000), (40_000, 25)])
def test_held_real_writer_keeps_one_original_job_after_caller_leaves_and_drains_before_release(
    tmp_path: Path,
    action: str,
    stop: str,
    report_ms: int,
    deadline_ms: int,
) -> None:
    with native_fill_rig(native_directory(tmp_path)) as current:
        store = current.risk.runtime
        writer = current.fill.journal.owner
        before, events = financial_count(current), outbox(current.fill)
        evidence = (
            partial(current)
            if action == "fill"
            else native(current.fill.order, OrderStatus.CANCELED, Decimal(0), exchange_ms=1200)
        )
        entered, release = Event(), Event()

        def hold(_writer: WriterConnection) -> None:
            entered.set()
            assert release.wait(15), "test must release actual held writer"

        with ThreadPoolExecutor(max_workers=1) as blocker:
            blocked = blocker.submit(writer.call, hold)
            assert entered.wait(5)
            owners: list[RetainedJob[FillTransition | OrderOutcomeTransition]] = []

            async def case() -> FillTransition | OrderOutcomeTransition:
                owner = RetainedJob[FillTransition | OrderOutcomeTransition](
                    store.clock, wait_ms=report_ms
                )
                owners.append(owner)
                return await leave_and_collect(
                    owner,
                    current,
                    evidence,
                    action,
                    stop,
                    deadline_ms,
                    release,
                )

            try:
                result = asyncio.run(case())
            finally:
                release.set()
                blocked.result(timeout=10)
                for owner in owners:
                    owner._pool.shutdown(wait=True, cancel_futures=False)  # Actual physical reap.
        assert not result.duplicate
        assert result.order.state is (
            OrderState.PARTIALLY_FILLED if action == "fill" else OrderState.CANCELED
        )
        assert financial_count(current) == before + 1
        assert len(outbox(current.fill)) == len(events) + 1
        assert fill_count(current.fill) == int(action == "fill")
        assert_current(current)
        assert not store._closed


def test_reap_cancellation_retains_real_financial_callback_and_joins_its_thread(
    tmp_path: Path,
) -> None:
    with native_fill_rig(native_directory(tmp_path)) as current:
        entered, release = Event(), Event()
        workers: list[Thread] = []
        before = financial_count(current)

        def block(_writer: WriterConnection) -> None:
            entered.set()
            assert release.wait(3)

        def original() -> FillTransition:
            workers.append(current_thread())
            return current.publisher.fill(
                current.fill.dispatch.key, current.fill.order, partial(current)
            )

        async def case() -> None:
            loop = asyncio.get_running_loop()
            blocker = loop.run_in_executor(None, current.risk.runtime.core_writer.call, block)
            owner = RetainedJob[FillTransition](current.risk.runtime.clock, wait_ms=100)
            try:
                assert await asyncio.to_thread(entered.wait, 3)
                owner.start(
                    original, deadline_ns=current.risk.runtime.clock.monotonic_ns() + 1_000_000_000
                )
                native = owner._native
                closing = asyncio.create_task(owner.reap())
                await asyncio.sleep(0)
                closing.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await closing
                before_reap = owner.physical_reaped
                assert not before_reap
                assert owner._native is native
                with pytest.raises(RuntimeError, match="RETAINED_CLOSED_OR_FAILED"):
                    owner.start(original, deadline_ns=1_000_000_000)
                progress = []
                for tick in range(5):
                    await asyncio.sleep(0)
                    progress.append(tick)
                assert progress == list(range(5))
                release.set()
                await blocker
                await owner.reap()
                assert owner.physical_reaped
                assert owner.release_ready
                assert workers
                assert all(not worker.is_alive() for worker in workers)
            finally:
                release.set()
                await blocker
                await owner.reap()

        asyncio.run(case())
        assert financial_count(current) == before + 1
        assert fill_count(current.fill) == 1
        assert_current(current)
