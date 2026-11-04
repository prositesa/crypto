"""Real native writer/financial job lifetime; settings, deadlines and exchange facts DATA.

NativeFillRig supplies original FULL Store/OMS/risk/outbox paths. No sender, LIVE
permission or authenticated shim lease is created. Requires actual report-key
registration dependency, never a fabricated positive Registry/Settings seam.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.unit.config.support import row
from tests.unit.execution.test_native_oms_outcome import (
    assert_current,
    financial_count,
    native_fill_rig,
    partial,
)
from tests.unit.execution.test_oms import outbox
from tests.unit.execution.test_oms_fills import fill_count
from tests.unit.execution.test_order_table import native
from tests.unit.service.test_app import settings_at
from trader.config.keys import EXEC_REPORT_WAIT_MS
from trader.config.settings import build_settings
from trader.execution.oms import FillTransition, OmsConflictError, OrderOutcomeTransition
from trader.sys.service.financial_owner import FinancialOwner
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_machine import OrderState

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.execution.test_native_oms_outcome import NativeFillRig
    from trader.config.settings import Settings
    from trader.store.connection import WriterConnection
    from trader_domain.exec_machine import OrderEvidence


def settings(tmp_path: Path, wait_ms: int) -> Settings:
    base = settings_at(tmp_path / "settings-DATA")
    return build_settings(base.bootstrap, (row(EXEC_REPORT_WAIT_MS, str(wait_ms)),))


def native_directory(tmp_path: Path) -> Path:
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    return directory


def assert_empty(owner: FinancialOwner) -> None:
    assert not owner.uncollected
    assert not owner.pending


def assert_retained(owner: FinancialOwner, *, running: bool) -> None:
    assert owner.pending is running
    assert owner.uncollected
    assert owner.last_error is None
    assert not owner.release_ready


async def leave_and_collect(
    owner: FinancialOwner,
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
    method = owner.fill if action == "fill" else owner.outcome
    progress: list[str] = []
    asyncio.get_running_loop().call_soon(progress.append, "control yielded")
    pending = asyncio.create_task(
        method(
            current.fill.dispatch.key,
            current.fill.order,
            evidence,
            deadline_ns=deadline,
        )
    )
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
            await method(
                current.fill.dispatch.key, current.fill.order, evidence, deadline_ns=deadline
            )
        async with asyncio.timeout(1):
            with pytest.raises(TimeoutError):
                await owner.close(deadline_ns=deadline)
        assert owner._native is held
        assert not store._closed
        release.set()
        await asyncio.wrap_future(held)
        assert_retained(owner, running=False)
        result = await owner.close(deadline_ns=deadline)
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
    config = settings(tmp_path, report_ms)
    with native_fill_rig(native_directory(tmp_path)) as current:
        store, financial = current.risk.runtime, current.risk.durable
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
            owners: list[FinancialOwner] = []

            async def case() -> FillTransition | OrderOutcomeTransition:
                owner = FinancialOwner(config, store, financial, current.publisher)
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


def test_worker_failure_is_observed_once_and_prevents_new_admission(tmp_path: Path) -> None:
    config = settings(tmp_path, 2000)
    with native_fill_rig(native_directory(tmp_path)) as current:
        before, events = financial_count(current), outbox(current.fill)
        bad = replace(current.fill.order, quantity=current.fill.order.quantity + Decimal(1))
        owners: list[FinancialOwner] = []

        async def case() -> None:
            owner = FinancialOwner(
                config, current.risk.runtime, current.risk.durable, current.publisher
            )
            owners.append(owner)
            deadline = current.risk.runtime.clock.monotonic_ns() + 10_000_000_000
            try:
                with pytest.raises(OmsConflictError):
                    await owner.fill(
                        current.fill.dispatch.key, bad, partial(current), deadline_ns=deadline
                    )
                assert owner.last_error == "OmsConflictError"
                assert_empty(owner)
                with pytest.raises(RuntimeError, match="FAILED"):
                    await owner.fill(
                        current.fill.dispatch.key,
                        current.fill.order,
                        partial(current),
                        deadline_ns=deadline,
                    )
                assert await owner.close(deadline_ns=deadline) is None
                assert await owner.close(deadline_ns=deadline) is None
                assert owner.release_ready
            finally:
                await owner.close(deadline_ns=deadline)

        try:
            asyncio.run(case())
        finally:
            for owner in owners:
                owner._pool.shutdown(wait=True, cancel_futures=False)
        assert financial_count(current) == before
        assert outbox(current.fill) == events
        assert fill_count(current.fill) == 0
        assert_current(current)


def test_expired_deadline_refuses_before_any_job_or_financial_effect(tmp_path: Path) -> None:
    config = settings(tmp_path, 2000)
    with native_fill_rig(native_directory(tmp_path)) as current:
        before = financial_count(current)
        owners: list[FinancialOwner] = []

        async def case() -> None:
            owner = FinancialOwner(
                config, current.risk.runtime, current.risk.durable, current.publisher
            )
            owners.append(owner)
            now = current.risk.runtime.clock.monotonic_ns()
            try:
                with pytest.raises(TimeoutError, match="DEADLINE_EXPIRED"):
                    await owner.fill(
                        current.fill.dispatch.key,
                        current.fill.order,
                        partial(current),
                        deadline_ns=now,
                    )
                assert_empty(owner)
                assert await owner.close(deadline_ns=now) is None
                assert owner.release_ready
            finally:
                await owner.close(deadline_ns=now)

        try:
            asyncio.run(case())
        finally:
            for owner in owners:
                owner._pool.shutdown(wait=True, cancel_futures=False)
        assert financial_count(current) == before
        assert fill_count(current.fill) == 0
        assert_current(current)


def test_job_expiring_before_worker_start_never_calls_original_publication(tmp_path: Path) -> None:
    config = settings(tmp_path, 2000)
    with native_fill_rig(native_directory(tmp_path)) as current:
        before, events = financial_count(current), outbox(current.fill)
        clock = current.risk.runtime.clock
        assert isinstance(clock, ManualClock)
        release = Event()
        owners: list[FinancialOwner] = []

        def delay_worker() -> None:
            assert release.wait(15), "test must release worker queue DATA barrier"

        async def case() -> None:
            owner = FinancialOwner(
                config, current.risk.runtime, current.risk.durable, current.publisher
            )
            owners.append(owner)
            delayed = owner._pool.submit(delay_worker)
            pending = asyncio.create_task(
                owner.fill(
                    current.fill.dispatch.key,
                    current.fill.order,
                    partial(current),
                    deadline_ns=clock.monotonic_ns() + 100_000_000,
                )
            )
            try:
                await asyncio.sleep(0)
                assert owner.uncollected
                clock.advance_ns(100_000_000)
                release.set()
                with pytest.raises(TimeoutError, match="FINANCIAL_DEADLINE_EXPIRED"):
                    await pending
                assert delayed.done()
                assert owner.last_error == "TimeoutError"
                assert_empty(owner)
                assert await owner.close(deadline_ns=clock.monotonic_ns() + 1_000_000_000) is None
                assert owner.release_ready
            finally:
                release.set()
                await asyncio.gather(pending, return_exceptions=True)
                await owner.close(deadline_ns=clock.monotonic_ns() + 1_000_000_000)

        try:
            asyncio.run(case())
        finally:
            release.set()
            for owner in owners:
                owner._pool.shutdown(wait=True, cancel_futures=False)
        assert financial_count(current) == before
        assert outbox(current.fill) == events
        assert fill_count(current.fill) == 0
        assert_current(current)
