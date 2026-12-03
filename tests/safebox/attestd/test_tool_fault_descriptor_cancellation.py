"""TEST-ONLY descriptor/cancellation BEFORE on unchanged aaf39b source.

Actual ToolFaultExecution observes NO_TOOL on its owned pipe, leaving the real
control socket borrowed until finish. One close seam first closes that socket,
then obtains real EBADF from its now-invalid handle. This bounded syscall-fault
injection does not prove that a native production close failed. No finish/join
mock, pre-made completion/error, native execution or retirement grant is used.
"""

from __future__ import annotations

import asyncio
import errno
import os
import socket
from pathlib import Path
from typing import TYPE_CHECKING, cast

from tests.safebox.attestd.test_call_fault import PipeFactory, scheduler_turn
from tests.safebox.attestd.test_server import MemoryWriter, Sink, packet, request
from tests.safebox.attestd.test_slots import profiles
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox.attestd.call_fault_execution import ExecutionHeldError, ToolFaultExecution
from trader_safebox.attestd.server import AttestServer
from trader_safebox.attestd.slots import SlotPool

if TYPE_CHECKING:
    import pytest

    from trader_safebox.attestd.call_fault_execution import OwnedCallSession
    from trader_safebox.attestd.protocol import BoundCall

_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


class _Factory(PipeFactory):
    def __init__(self) -> None:
        super().__init__(b"{}")
        self.control: socket.socket | None = None
        self.owner: asyncio.Task[None] | None = None

    async def open(self, call: BoundCall) -> OwnedCallSession:
        session = await super().open(call)
        # Borrow the exact transferred native handles for fault selection only.
        self.control = session._control
        self.owner = session._completion
        return session


class _CloseFault:
    def __init__(self, factory: _Factory) -> None:
        self.factory = factory
        self.actual = socket.socket.close
        self.observed = asyncio.Event()
        self.failures: list[OSError] = []

    def close(self, connection: socket.socket) -> None:
        if connection is not self.factory.control or self.failures:
            self.actual(connection)
            return
        assert connection.fileno() >= 0
        self.actual(connection)
        assert connection.fileno() == -1
        try:
            # -1 comes from this physically closed owned socket. No other FD
            # can be closed/reused by the injected failing syscall.
            os.close(connection.fileno())
        except OSError as error:
            self.failures.append(error)
            self.observed.set()
            raise
        raise AssertionError("the closed owned handle must produce actual EBADF")


def _leaves(error: BaseException) -> tuple[BaseException, ...]:
    if isinstance(error, BaseExceptionGroup):
        return tuple(leaf for child in error.exceptions for leaf in _leaves(child))
    return (error,)


def _fd_count() -> int:
    return len(tuple(Path("/proc/self/fd").iterdir()))


class _Scenario:
    def __init__(self) -> None:
        table = profiles()
        profile = table.for_peer(1134)
        self.pool = SlotPool(table)
        self.events: list[str] = []
        self.factory = _Factory()
        self.release = asyncio.Event()
        self.factory.release = self.release
        self.fault = _CloseFault(self.factory)
        self.server = AttestServer(
            table,
            self.pool,
            execution=ToolFaultExecution(self.factory),
            attestation=Sink(self.events),
            frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        self.profile = profile
        self.reader, self.writer = asyncio.StreamReader(), MemoryWriter()
        self.reader.feed_data(packet(request(profile)))
        self.completed_at_return: list[tuple[bool, bool]] = []
        self.token = object()

    async def admitted(self) -> None:
        try:
            await self.server._admitted_connection(
                self.reader, cast("asyncio.StreamWriter", self.writer), self.profile
            )
        finally:
            self.completed_at_return.append(
                (
                    self.factory.finished.is_set(),
                    self.factory.owner is not None and self.factory.owner.done(),
                )
            )

    def assert_close_failed_and_owner_pending(self) -> None:
        assert len(self.fault.failures) == 1
        assert self.fault.failures[0].errno == errno.EBADF
        assert self.factory.control is not None
        assert self.factory.control.fileno() == -1
        assert self.factory.owner is not None
        assert not self.factory.owner.done()
        assert not self.factory.finished.is_set()
        assert self.pool.snapshot().total == 1
        assert self.writer.data == b""

    def assert_owner_finished_at_return(self) -> None:
        assert self.completed_at_return == [(True, True)]
        assert self.factory.owner is not None
        assert self.factory.owner.done()
        assert not self.factory.owner.cancelled()
        assert self.factory.owner.result() is None
        assert self.pool.snapshot().total == 0
        assert self.writer.data == b""
        assert self.events == []

    def assert_both_original_cancel_and_descriptor_failure(self, returned: BaseException) -> None:
        leaves = _leaves(returned)
        assert any(
            isinstance(error, asyncio.CancelledError)
            and len(error.args) == 1
            and error.args[0] is self.token
            for error in leaves
        )
        descriptor_failures = [
            error
            for error in leaves
            if isinstance(error, ExecutionHeldError)
            and str(error) == "session descriptor cleanup failed"
        ]
        assert len(descriptor_failures) == 1
        assert descriptor_failures[0].__cause__ is None

    async def cleanup(self, task: asyncio.Task[None]) -> None:
        self.release.set()
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        if self.factory.owner is not None:
            await asyncio.gather(self.factory.owner, return_exceptions=True)
        if self.factory.control is not None:
            self.fault.actual(self.factory.control)

    async def exercise(self, monkeypatch: pytest.MonkeyPatch) -> None:
        before = _fd_count()

        def close_owned(connection: socket.socket) -> None:
            self.fault.close(connection)

        with monkeypatch.context() as close_patch:
            close_patch.setattr(socket.socket, "close", close_owned)
            task = asyncio.create_task(self.admitted())
            try:
                await asyncio.wait_for(self.fault.observed.wait(), _WAIT_S)
                await asyncio.wait_for(self.factory.eof.wait(), _WAIT_S)
                self.assert_close_failed_and_owner_pending()
                assert task.cancel(self.token)
                await scheduler_turn()
                await scheduler_turn()
                assert task.cancelling() == 1
                assert not task.done()
                assert not self.factory.finished.is_set()
                assert self.pool.snapshot().total == 1
                self.release.set()
                returned: BaseException | None = None
                try:
                    await asyncio.wait_for(task, _WAIT_S)
                except (asyncio.CancelledError, BaseExceptionGroup, ExecutionHeldError) as error:
                    returned = error
                self.assert_owner_finished_at_return()
                assert returned is not None
                self.assert_both_original_cancel_and_descriptor_failure(returned)
            finally:
                # Restore the one syscall seam before any fallback cleanup.
                close_patch.undo()
                await self.cleanup(task)
                assert _fd_count() == before


def test_owned_descriptor_close_failure_and_original_cancel_both_survive_owner_join(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        await _Scenario().exercise(monkeypatch)

    asyncio.run(run())
