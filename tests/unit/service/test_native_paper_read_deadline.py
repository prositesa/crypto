"""Actual native READ bounds restrict observation; they never issue ENTRY authority."""

from __future__ import annotations

import asyncio
import sys
import threading
from dataclasses import replace
from types import MappingProxyType
from typing import TYPE_CHECKING

import pytest

from tests.unit.risk.test_native_paper_prepared_entry import (
    _native_case,
    financial_case,
)
from tests.unit.service.test_native_paper_plans import (
    _construct_isolated_original_source,
    _unissued_inputs,
)
from tests.unit.service.test_paper_runtime import _physical_reaped, _started
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import NativePaperRiskRepository
from trader.store.repos.paper import PaperRepository
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from types import CodeType

    from tests.unit.risk.test_native_paper_prepared_entry import _FinancialCase

# The imported fixture retains the original audited Core rows and 30s functional waits.
__all__ = ["financial_case"]


def test_actual_native_read_default_none_preserves_original_source(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, _, _):
            root = repository._capture_root()
            snapshot = repository.read(RiskBook.PAPER)
            assert snapshot is not None
            source = await repository.capture_source_async(snapshot.stamp)
            assert repository._capture_root() is root
            assert source.reservation_ledger == snapshot.ledger
            assert not repository._works

    asyncio.run(scenario())


def test_actual_native_read_original_bound_returns_same_current_source(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, _, _):
            root = repository._capture_root()
            snapshot = repository.read(RiskBook.PAPER)
            assert snapshot is not None
            deadline = financial_case.clock.clock.monotonic_ns() + 30_000_000_000
            source = await repository.capture_source_async(snapshot.stamp, deadline_ns=deadline)
            assert repository._capture_root() is root
            assert source.reservation_ledger == snapshot.ledger
            assert not repository._works

    asyncio.run(scenario())


@pytest.mark.parametrize("bound", [True, False, -1, "500"])
def test_actual_native_read_invalid_bound_is_refused_before_queue(
    financial_case: _FinancialCase,
    bound: object,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, _, _):
            root = repository._capture_root()
            snapshot = repository.read(RiskBook.PAPER)
            assert snapshot is not None
            with pytest.raises(InvalidCommit, match="restrictive READ horizon required"):
                await repository.capture_source_async(snapshot.stamp, deadline_ns=bound)  # type: ignore[arg-type]
            assert repository._capture_root() is root
            assert not repository._closed
            assert not repository._works

    asyncio.run(scenario())


def test_actual_native_read_expired_bound_is_refused_before_queue(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, _, _):
            root = repository._capture_root()
            snapshot = repository.read(RiskBook.PAPER)
            assert snapshot is not None
            with pytest.raises(InvalidCommit, match="restrictive READ horizon expired"):
                await repository.capture_source_async(snapshot.stamp, deadline_ns=0)
            assert repository._capture_root() is root
            assert not repository._closed
            assert not repository._works

    asyncio.run(scenario())


def test_defining_native_read_original_refuses_preimport_donor_before_binding(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (runtime, repository, engine, _):
            root = repository._capture_root()
            original = vars(NativePaperRiskRepository)["capture_source_async"]
            calls: list[str] = []
            values = _unissued_inputs(runtime, engine, financial_case.source)

            async def donor(*_args: object, **_kwargs: object) -> object:
                calls.append("donor")
                raise AssertionError("unissued READ donor executed")

            type.__setattr__(NativePaperRiskRepository, "capture_source_async", donor)
            try:
                with pytest.raises(RuntimeError, match="PAPER_PLAN_ORIGINAL_READ_REQUIRED"):
                    _construct_isolated_original_source(values)
                assert calls == []
            finally:
                type.__setattr__(NativePaperRiskRepository, "capture_source_async", original)
            assert runtime.require_started_repository() is repository
            assert repository._capture_root() is root
            with pytest.raises(RuntimeError, match="PAPER_PLAN_FINANCIAL_SOURCE_REQUIRED"):
                _construct_isolated_original_source(values)
            assert calls == []

    asyncio.run(scenario())


@pytest.mark.parametrize("loss", ["cancel", "expire", "root"])
def test_actual_held_read_retains_original_work_until_physical_retirement(  # noqa: PLR0915 -- One real worker observation and unconditional monitoring cleanup.
    financial_case: _FinancialCase,
    loss: str,
) -> None:
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, owner in enumerate(tools) if owner is None)
    original = vars(PaperRepository)["_capture_native_work"]
    code = original.__code__
    release = threading.Event()
    notifications: list[tuple[asyncio.AbstractEventLoop, asyncio.Event]] = []

    def started(actual: CodeType, _offset: int) -> None:
        if actual is code:
            loop, entered = notifications[0]
            loop.call_soon_threadsafe(entered.set)
            assert release.wait(30), "actual read worker was not released"

    async def scenario() -> None:  # noqa: PLR0915 -- Preserve the actual held-work and retirement sequence.
        entered = asyncio.Event()
        notifications.append((asyncio.get_running_loop(), entered))
        runtime = NativePaperRuntime(
            financial_case.settings,
            financial_case.store,
            financial_case.clock,
            financial_policy=financial_case.policy,
            financial_source=financial_case.source,
        )
        repository = await _started(runtime)
        root = repository._capture_root()
        snapshot = repository.read(RiskBook.PAPER)
        assert snapshot is not None
        horizon = 500_000_000 if loss == "expire" else 30_000_000_000
        deadline = financial_case.clock.clock.monotonic_ns() + horizon
        operation = asyncio.create_task(
            repository.capture_source_async(snapshot.stamp, deadline_ns=deadline)
        )
        try:
            async with asyncio.timeout(30):
                await entered.wait()
            assert len(repository._works) == 1
            work = next(iter(repository._works))
            capture = repository._works[work]
            assert capture.task is operation
            assert capture.read_deadline_ns == deadline
            assert work._deadline_ns == deadline
            assert not _physical_reaped(runtime)
            if loss == "cancel":
                operation.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await operation
            elif loss == "expire":
                with pytest.raises(TimeoutError):
                    await operation
            else:
                # A REAL financial change of the Root while the read is held (a clock or
                # market publication alone never refuses a READ: PRICE-MOVES-LIMIT-ORDERS-
                # 20261119). Mutant: drop ``books`` from the content comparison -> RED.
                with repository._publication:
                    repository._root = replace(
                        repository._root, books=MappingProxyType(dict(repository._root.books))
                    )
                assert repository._root is not root
            assert repository._works.get(work) is capture
            assert not _physical_reaped(runtime)
            release.set()
            if loss == "root":
                with pytest.raises(InvalidCommit):
                    await operation
            with pytest.raises(InvalidCommit):
                await runtime.close()
            assert _physical_reaped(runtime)
            assert repository._works.get(work) is capture
            assert repository._closed
            assert vars(PaperRepository)["_capture_native_work"] is original
        finally:
            release.set()
            if not operation.done():
                operation.cancel()
                await asyncio.gather(operation, return_exceptions=True)
            if not _physical_reaped(runtime):
                try:
                    await runtime.close()
                except InvalidCommit:
                    assert _physical_reaped(runtime)

    monitor.use_tool_id(tool, "native-paper-read-held-control")
    try:
        assert monitor.register_callback(tool, monitor.events.PY_START, started) is None
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        asyncio.run(scenario())
    finally:
        release.set()
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
    assert tuple(monitor.get_tool(index) for index in range(6)) == tools


def test_long_caller_read_bound_cannot_extend_original_normal_window(  # noqa: PLR0915 -- One actual worker ceiling observation with unconditional cleanup.
    financial_case: _FinancialCase,
) -> None:
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, owner in enumerate(tools) if owner is None)
    original = vars(PaperRepository)["_capture_native_work"]
    code = original.__code__
    release = threading.Event()
    notifications: list[tuple[asyncio.AbstractEventLoop, asyncio.Event]] = []

    def started(actual: CodeType, _offset: int) -> None:
        if actual is code:
            loop, entered = notifications[0]
            loop.call_soon_threadsafe(entered.set)
            assert release.wait(30), "actual read worker was not released"

    async def scenario() -> None:
        entered = asyncio.Event()
        notifications.append((asyncio.get_running_loop(), entered))
        runtime = NativePaperRuntime(
            financial_case.settings,
            financial_case.store,
            financial_case.clock,
            financial_policy=financial_case.policy,
            financial_source=financial_case.source,
        )
        repository = await _started(runtime)
        snapshot = repository.read(RiskBook.PAPER)
        assert snapshot is not None
        normal_window = runtime._read_wait * 1_000_000
        caller_bound = financial_case.clock.clock.monotonic_ns() + normal_window * 2
        operation = asyncio.create_task(
            repository.capture_source_async(snapshot.stamp, deadline_ns=caller_bound)
        )
        try:
            async with asyncio.timeout(30):
                await entered.wait()
            assert len(repository._works) == 1
            work = next(iter(repository._works))
            capture = repository._works[work]
            sampled = financial_case.clock.clock.monotonic_ns()
            assert capture.task is operation
            assert capture.read_deadline_ns == caller_bound
            assert work._deadline_ns is not None
            assert sampled < work._deadline_ns <= sampled + normal_window
            assert work._deadline_ns < caller_bound
            assert not _physical_reaped(runtime)
            operation.cancel()
            with pytest.raises(asyncio.CancelledError):
                await operation
            assert repository._works.get(work) is capture
            assert not _physical_reaped(runtime)
            release.set()
            with pytest.raises(InvalidCommit):
                await runtime.close()
            assert _physical_reaped(runtime)
            assert repository._works.get(work) is capture
            assert repository._closed
        finally:
            release.set()
            if not operation.done():
                operation.cancel()
                await asyncio.gather(operation, return_exceptions=True)
            if not _physical_reaped(runtime):
                try:
                    await runtime.close()
                except InvalidCommit:
                    assert _physical_reaped(runtime)

    monitor.use_tool_id(tool, "native-paper-read-normal-ceiling")
    try:
        assert monitor.register_callback(tool, monitor.events.PY_START, started) is None
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        asyncio.run(scenario())
    finally:
        release.set()
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
    assert vars(PaperRepository)["_capture_native_work"] is original
    assert tuple(monitor.get_tool(index) for index in range(6)) == tools
