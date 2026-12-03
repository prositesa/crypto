"""Real observe cancellation and owner cleanup; no native execution claim.

The pipe stays open until actual control EOF. A delegating observation wrapper
records the exception raised by the original watcher without changing it. No
finish/join mock, pre-made completion/error or private session mutation is used.
The existing descriptor syscall-fault witness remains a separate exact source.
"""

from __future__ import annotations

import asyncio
import os
import socket
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_call_fault import LIMITS, NONBLOCKING, bound, scheduler_turn
from tests.safebox.attestd.test_tool_fault_descriptor_cancellation import _leaves, _Scenario
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox.attestd import call_fault_execution as execution
from trader_safebox.attestd.call_fault_execution import (
    ExecutionHeldError,
    OwnedCallSession,
    ToolFaultExecution,
)
from trader_safebox.attestd.tool_watch import (
    Framing,
    PipeObservation,
    WatchLimits,
    watch_owned_pipe,
)

if TYPE_CHECKING:
    from trader_safebox.attestd.protocol import BoundCall

_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_PRIVATE = "primary-cleanup-private-canary"


class _HeldPipeFactory:
    def __init__(self, *, fail_cleanup: bool) -> None:
        self.fail_cleanup = fail_cleanup
        self.opened = asyncio.Event()
        self.eof = asyncio.Event()
        self.finished = asyncio.Event()
        self.release = asyncio.Event()
        self.control: socket.socket | None = None
        self.owner: asyncio.Task[None] | None = None

    async def open(self, call: BoundCall) -> OwnedCallSession:
        read_fd, write_fd = os.pipe()
        control, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        peer.setblocking(NONBLOCKING)

        async def owner() -> None:
            try:
                # Keep stdout open: observe cannot complete before cancellation.
                assert await asyncio.get_running_loop().sock_recv(peer, 1) == b""
                self.eof.set()
                await self.release.wait()
                if self.fail_cleanup:
                    raise RuntimeError(_PRIVATE)
            finally:
                os.close(write_fd)
                peer.close()
                self.finished.set()

        self.owner = asyncio.create_task(owner())
        self.control = control
        session = OwnedCallSession(
            call,
            read_fd,
            control,
            framing=Framing.JSON_LINES,
            limits=LIMITS,
            completion=self.owner,
        )
        self.opened.set()
        return session

    async def cleanup(self, task: asyncio.Task[object]) -> None:
        self.release.set()
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        if self.control is not None:
            self.control.close()
        if self.owner is not None:
            await asyncio.gather(self.owner, return_exceptions=True)


class _ObservedWatch:
    def __init__(self) -> None:
        self.actual = watch_owned_pipe
        self.cancelled: list[asyncio.CancelledError] = []
        self.seen = asyncio.Event()

    async def watch(
        self,
        fd: int,
        control: socket.socket,
        *,
        framing: Framing,
        limits: WatchLimits,
    ) -> PipeObservation:
        try:
            return await self.actual(fd, control, framing=framing, limits=limits)
        except asyncio.CancelledError as error:
            self.cancelled.append(error)
            self.seen.set()
            raise


def _assert_primary_and_cleanup(
    returned: BaseException,
    observed: _ObservedWatch,
    token: object,
    *,
    fail_cleanup: bool,
) -> None:
    assert len(observed.cancelled) == 1
    original = observed.cancelled[0]
    assert len(original.args) == 1
    assert original.args[0] is token
    leaves = _leaves(returned)
    assert any(error is original for error in leaves)
    failures = [error for error in leaves if isinstance(error, ExecutionHeldError)]
    if fail_cleanup:
        assert len(failures) == 1
        assert str(failures[0]) == "session cleanup failed"
        assert failures[0].__cause__ is None
        assert all(_PRIVATE not in str(error) for error in leaves)
    else:
        assert returned is original
        assert failures == []


def _fd_count() -> int:
    return len(tuple(Path("/proc/self/fd").iterdir()))


async def _primary_scenario(monkeypatch: pytest.MonkeyPatch, *, fail_cleanup: bool) -> None:
    before = _fd_count()
    factory = _HeldPipeFactory(fail_cleanup=fail_cleanup)
    observed = _ObservedWatch()
    monkeypatch.setattr(execution, "watch_owned_pipe", observed.watch)
    task = asyncio.create_task(ToolFaultExecution(factory).execute(bound()))
    token = object()
    try:
        await asyncio.wait_for(factory.opened.wait(), _WAIT_S)
        assert task.cancel(token)
        await asyncio.wait_for(observed.seen.wait(), _WAIT_S)
        await asyncio.wait_for(factory.eof.wait(), _WAIT_S)
        await scheduler_turn()
        assert not task.done()
        assert factory.owner is not None
        assert not factory.owner.done()
        assert not factory.finished.is_set()
        factory.release.set()
        returned: BaseException | None = None
        try:
            await asyncio.wait_for(task, _WAIT_S)
        except (asyncio.CancelledError, BaseExceptionGroup, ExecutionHeldError) as error:
            returned = error
        assert factory.finished.is_set()
        assert factory.owner.done()
        assert not factory.owner.cancelled()
        assert isinstance(factory.owner.exception(), RuntimeError) is fail_cleanup
        assert returned is not None
        _assert_primary_and_cleanup(returned, observed, token, fail_cleanup=fail_cleanup)
    finally:
        await factory.cleanup(task)
        assert _fd_count() == before


@pytest.mark.parametrize("fail_cleanup", [False, True], ids=["clean-owner", "failed-owner"])
def test_observe_cancel_keeps_original_primary_after_real_owner_cleanup(
    monkeypatch: pytest.MonkeyPatch,
    *,
    fail_cleanup: bool,
) -> None:
    asyncio.run(_primary_scenario(monkeypatch, fail_cleanup=fail_cleanup))


class _OwnerFailScenario(_Scenario):
    def __init__(self) -> None:
        super().__init__()
        self.factory.fail_cleanup = True

    def assert_owner_finished_at_return(self) -> None:
        assert self.completed_at_return == [(True, True)]
        assert self.factory.owner is not None
        assert self.factory.owner.done()
        assert not self.factory.owner.cancelled()
        assert isinstance(self.factory.owner.exception(), RuntimeError)
        assert self.pool.snapshot().total == 0
        assert self.writer.data == b""
        assert self.events == []

    def assert_both_original_cancel_and_descriptor_failure(self, returned: BaseException) -> None:
        super().assert_both_original_cancel_and_descriptor_failure(returned)
        leaves = _leaves(returned)
        cleanup = [
            error
            for error in leaves
            if isinstance(error, ExecutionHeldError) and str(error) == "session cleanup failed"
        ]
        assert len(cleanup) == 1
        assert cleanup[0].__cause__ is None
        assert all("cleanup-canary-not-for-output" not in str(error) for error in leaves)


def test_descriptor_failure_keeps_original_cancel_and_real_owner_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asyncio.run(_OwnerFailScenario().exercise(monkeypatch))
