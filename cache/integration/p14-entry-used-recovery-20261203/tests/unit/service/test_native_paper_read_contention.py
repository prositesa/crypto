"""Two actual native READ lifetimes, without consuming another caller's result.

The existing initial-case fixture supplies synthetic public transport DATA.
Native Work, Runtime, Writer, source bytes and physical retirement are original.
No risk verdict, publication, owner flag or executable grant is supplied here.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import asynccontextmanager, contextmanager
from typing import TYPE_CHECKING

import pytest

from tests.unit.marketdata.support import run_async
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service.test_native_paper_initial_state import physical_census
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import NativePaperWork, NativePaperWorkKind
from trader.risk.paper_prepared import _runtime_processing_wait_ms
from trader.store.repos.paper import PaperRepository
from trader_domain.risk_inputs import NativePaperSourceV2

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator
    from types import CodeType

    from tests.unit.service.test_native_paper_initial_state import InitialInputs

initial_inputs = read_cases.initial_inputs
__all__ = ["initial_inputs"]


class _ReadCaptureError(RuntimeError):
    """Declared READ-body failure; no physical result is supplied."""


@contextmanager
def _failed_original_read(failure: _ReadCaptureError) -> Iterator[list[NativePaperWork]]:
    """Fault the actual saved READ callback without replacing its bound method."""
    code, monitor = PaperRepository._capture_native_work.__code__, sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(before) if name is None)
    issued: list[NativePaperWork] = []

    def started(actual: CodeType, _offset: int) -> None:
        assert actual is code
        work = sys._getframe(1).f_locals["work"]
        assert type(work) is NativePaperWork
        issued.append(work)
        raise failure

    monitor.use_tool_id(tool, "actual-read-capture-error")
    try:
        monitor.register_callback(tool, monitor.events.PY_START, started)
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield issued
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


@asynccontextmanager
async def _read_task_cleanup() -> AsyncIterator[
    tuple[list[asyncio.Task[NativePaperSourceV2]], list[asyncio.Task[NativePaperSourceV2]]]
]:
    original: list[asyncio.Task[NativePaperSourceV2]] = []
    waiting: list[asyncio.Task[NativePaperSourceV2]] = []
    try:
        yield original, waiting
    finally:
        for task in waiting:
            if not task.done():
                task.cancel()
        await asyncio.gather(*original, *waiting, return_exceptions=True)


@contextmanager
def _original_read_work_arguments() -> Iterator[list[tuple[object, object, object]]]:
    """Observe the original constructor's arguments; never replace its Work or body."""
    original, monitor = NativePaperWork.__init__, sys.monitoring
    code = original.__code__
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(before) if name is None)
    observed: list[tuple[object, object, object]] = []

    def started(actual: CodeType, _offset: int) -> None:
        assert actual is code
        fields = sys._getframe(1).f_locals
        observed.append((asyncio.current_task(), fields["self"], fields["read_deadline_ns"]))

    monitor.use_tool_id(tool, "actual-read-work-arguments")
    try:
        monitor.register_callback(tool, monitor.events.PY_START, started)
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield observed
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        assert NativePaperWork.__init__ is original
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


def test_two_actual_reads_keep_original_result_and_one_restrictive_wait_cap(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            _read_task_cleanup() as (originals, waiters),
        ):
            case = active.case
            census = await physical_census(case)
            ready = asyncio.Event()
            deadline = (
                case.paper.owner.clock.monotonic_ns()
                + _runtime_processing_wait_ms(case.runtime) * 1_000_000
            )

            async def second() -> NativePaperSourceV2:
                ready.set()
                return await case.owner.capture_source_async(
                    active.snapshot.stamp, deadline_ns=deadline
                )

            with _original_read_work_arguments() as observed:
                async with read_cases._held_writer(case):
                    first = asyncio.create_task(
                        case.owner.capture_source_async(active.snapshot.stamp)
                    )
                    originals.append(first)
                    original = await read_cases._issued_read(case, first)
                    waiting = asyncio.create_task(second())
                    waiters.append(waiting)
                    await ready.wait()
                    # On the original source this is an actual READ-busy refusal,
                    # before any new terminal field is inspected.
                    assert not waiting.done()
                    assert tuple(case.owner._works) == (original,)
                    assert not first.done()
                first_result, second_result = await asyncio.gather(first, waiting)
            assert first_result is original._physical_result
            assert type(second_result) is NativePaperSourceV2
            assert second_result.reservation_ledger == active.snapshot.ledger
            own = [item for item in observed if item[0] is waiting]
            assert len(own) == 1
            assert own[0][1] is not original
            assert own[0][2] == deadline
            assert not case.owner._closed
            assert not case.owner._works
            assert not case.runtime._job.uncollected
            assert await physical_census(case) == census

    run_async(scenario())


def test_cancelled_waiter_does_not_cancel_or_consume_the_actual_read(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            _read_task_cleanup() as (originals, waiters),
        ):
            case, ready = active.case, asyncio.Event()

            async def second() -> NativePaperSourceV2:
                ready.set()
                return await case.owner.capture_source_async(active.snapshot.stamp)

            async with read_cases._held_writer(case):
                first = asyncio.create_task(case.owner.capture_source_async(active.snapshot.stamp))
                originals.append(first)
                original = await read_cases._issued_read(case, first)
                waiting = asyncio.create_task(second())
                waiters.append(waiting)
                await ready.wait()
                assert not waiting.done()
                waiting.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await waiting
                assert not first.done()
                assert not first.cancelling()
                assert original._read_terminal is not None
                assert not original._read_terminal.cancelled()
                assert not original._read_terminal.done()
            result = await first
            assert result is original._physical_result
            assert original._read_terminal.done()
            assert not case.owner._works
            assert not case.owner._closed

    run_async(scenario())


def test_restrictive_expired_waiter_keeps_original_read_owned(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            _read_task_cleanup() as (originals, _waiters),
        ):
            case = active.case
            async with read_cases._held_writer(case):
                first = asyncio.create_task(case.owner.capture_source_async(active.snapshot.stamp))
                originals.append(first)
                original = await read_cases._issued_read(case, first)
                with pytest.raises(InvalidCommit, match="restrictive READ horizon expired"):
                    await case.owner.capture_source_async(
                        active.snapshot.stamp,
                        deadline_ns=case.paper.owner.clock.monotonic_ns() - 1,
                    )
                assert tuple(case.owner._works) == (original,)
                assert not first.done()
            assert await first is original._physical_result
            assert not case.owner._closed

    run_async(scenario())


def test_cancelled_original_notifies_only_after_actual_late_read_retirement(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            _read_task_cleanup() as (originals, waiters),
        ):
            case, ready = active.case, asyncio.Event()
            waiting: asyncio.Task[NativePaperSourceV2] | None = None

            async def second() -> NativePaperSourceV2:
                ready.set()
                return await case.owner.capture_source_async(active.snapshot.stamp)

            with read_cases._returned_read_gate() as (entered, release):
                first = asyncio.create_task(case.owner.capture_source_async(active.snapshot.stamp))
                originals.append(first)
                try:
                    await read_cases._stage(case, entered, first)
                    original = await read_cases._issued_read(case, first)
                    waiting = asyncio.create_task(second())
                    waiters.append(waiting)
                    await ready.wait()
                    assert not waiting.done()
                    first.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await first
                    assert case.owner._closed
                    assert original in case.owner._works
                    assert original._read_terminal is not None
                    assert not original._read_terminal.done()
                    assert not waiting.done()
                    release.set()
                    await case.runtime.close()
                    assert case.runtime._job.physical_reaped
                    assert original not in case.owner._works
                    assert original._read_terminal.done()
                    with pytest.raises(InvalidCommit, match="source publisher unavailable"):
                        await waiting
                finally:
                    release.set()

    run_async(scenario())


def test_failed_actual_read_keeps_its_debt_and_unnotified_terminal(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    failure = _ReadCaptureError("DECLARED_READ_CAPTURE_FAILURE")

    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            with (
                _failed_original_read(failure) as issued,
                pytest.raises(_ReadCaptureError) as collected,
            ):
                await case.owner.capture_source_async(active.snapshot.stamp)
            assert collected.value is failure
            with pytest.raises(_ReadCaptureError) as retired:
                await case.runtime.close()
            assert retired.value is failure
            assert case.runtime._job.physical_reaped
            (work,) = issued
            assert work._owner is case.owner
            assert work._kind is NativePaperWorkKind.READ
            assert work in case.owner._works
            assert work._physical_result is None
            assert work._physical_commit is None
            assert work._read_terminal is not None
            assert not work._read_terminal.done()
            assert case.owner._closed
            # Preserve the original failure through the actual fixture's teardown.
            raise failure

    with pytest.raises(_ReadCaptureError) as original:
        run_async(scenario())
    assert original.value is failure
