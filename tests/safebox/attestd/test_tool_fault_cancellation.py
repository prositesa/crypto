"""Actual ToolFault pipe/owner cancellation; UNIT DATA, no native close grant.

Reuse the existing owned PipeFactory and admitted server. Real cleanup and the
original slot are observed; no completed task, status flag or reply is invented.
The old failed cancellation test remains unchanged in test_call_fault.py.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

import pytest

from tests.safebox.attestd.test_call_fault import PipeFactory, bound, scheduler_turn
from tests.safebox.attestd.test_server import MemoryWriter, Sink, packet, request
from tests.safebox.attestd.test_slots import profiles
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox.attestd.call_fault_execution import ExecutionHeldError, ToolFaultExecution
from trader_safebox.attestd.server import AttestServer
from trader_safebox.attestd.slots import SlotPool

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable

    from trader_safebox.attestd.call_fault_execution import OwnedCallSession
    from trader_safebox.attestd.protocol import BoundCall

_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _leaves(error: BaseException) -> tuple[BaseException, ...]:
    if isinstance(error, BaseExceptionGroup):
        return tuple(leaf for child in error.exceptions for leaf in _leaves(child))
    return (error,)


class _Factory(PipeFactory):
    def __init__(self) -> None:
        super().__init__()
        self.work: asyncio.Task[object] | None = None
        self.owner: asyncio.Task[None] | None = None

    async def open(self, call: BoundCall) -> OwnedCallSession:
        self.work = asyncio.current_task()
        session = await super().open(call)
        # The exact transferred fixture cleanup task, never a fabricated completion.
        self.owner = session._completion
        return session


class _ShieldTrace:
    def __init__(self, factory: _Factory) -> None:
        self.factory = factory
        self.actual = asyncio.shield
        self.entered, self.first, self.second = asyncio.Event(), asyncio.Event(), asyncio.Event()
        self.cancelled: list[asyncio.CancelledError] = []

    def shield[T](self, future: asyncio.Future[T] | Awaitable[T]) -> Awaitable[T]:
        original = self.actual(future)
        if future is not self.factory.owner:
            return original

        async def observed() -> T:
            self.entered.set()
            try:
                return await original
            except asyncio.CancelledError as error:
                self.cancelled.append(error)
                (self.first if len(self.cancelled) == 1 else self.second).set()
                raise

        return observed()


@dataclass
class _Running:
    factory: _Factory
    trace: _ShieldTrace
    pool: SlotPool
    writer: MemoryWriter
    handler: asyncio.Task[None]
    events: list[str]
    release: asyncio.Event

    def assert_finished_without_reply(self) -> None:
        assert self.factory.finished.is_set()
        assert self.pool.snapshot().total == 0
        assert self.writer.data == b""
        assert self.events == []


@asynccontextmanager
async def _running(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[_Running]:
    table = profiles()
    profile = table.for_peer(1134)
    factory = _Factory()
    release = asyncio.Event()
    factory.release = release
    trace = _ShieldTrace(factory)
    monkeypatch.setattr(asyncio, "shield", trace.shield)
    pool = SlotPool(table)
    events: list[str] = []
    server = AttestServer(
        table,
        pool,
        execution=ToolFaultExecution(factory),
        attestation=Sink(events),
        frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    reader, writer = asyncio.StreamReader(), MemoryWriter()
    reader.feed_data(packet(request(profile)))
    handler = asyncio.create_task(
        server._admitted_connection(reader, cast("asyncio.StreamWriter", writer), profile)
    )
    try:
        await asyncio.wait_for(trace.entered.wait(), _WAIT_S)
        await asyncio.wait_for(factory.eof.wait(), _WAIT_S)
        yield _Running(factory, trace, pool, writer, handler, events, release)
    finally:
        release.set()
        if not handler.done():
            handler.cancel()
        await asyncio.gather(handler, return_exceptions=True)


def test_one_owned_work_cancel_keeps_its_token_after_actual_owner_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with _running(monkeypatch) as state:
            state.handler.cancel("original caller")
            await asyncio.wait_for(state.trace.first.wait(), _WAIT_S)
            assert state.factory.work is not None
            assert state.factory.work.cancelling() == 1
            assert state.pool.snapshot().total == 1
            assert not state.factory.finished.is_set()
            state.release.set()
            with pytest.raises(asyncio.CancelledError) as caught:
                await asyncio.wait_for(state.handler, _WAIT_S)
            assert caught.value.args == ("original caller",)
            assert len(state.trace.cancelled) == 1
            assert len(state.trace.cancelled[0].args) == 1
            state.assert_finished_without_reply()

    asyncio.run(run())


def test_extra_work_cancel_remains_visible_with_each_original_observed_object(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with _running(monkeypatch) as state:
            state.handler.cancel("original caller")
            await asyncio.wait_for(state.trace.first.wait(), _WAIT_S)
            assert state.factory.work is not None
            foreign = object()
            assert state.factory.work.cancel(foreign)
            await asyncio.wait_for(state.trace.second.wait(), _WAIT_S)
            assert state.factory.work.cancelling() == 2
            assert state.pool.snapshot().total == 1
            assert not state.factory.finished.is_set()
            state.release.set()
            with pytest.raises(BaseExceptionGroup) as caught:
                await asyncio.wait_for(state.handler, _WAIT_S)
            leaves = _leaves(caught.value)
            assert all(
                any(leaf is original for leaf in leaves) for original in state.trace.cancelled
            )
            assert state.trace.cancelled[1].args == (foreign,)
            state.assert_finished_without_reply()

    asyncio.run(run())


def test_cancellation_and_real_owner_cleanup_failure_are_both_visible_and_redacted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with _running(monkeypatch) as state:
            state.factory.fail_cleanup = True
            state.handler.cancel("original caller")
            await asyncio.wait_for(state.trace.first.wait(), _WAIT_S)
            assert state.pool.snapshot().total == 1
            assert not state.factory.finished.is_set()
            state.release.set()
            with pytest.raises(BaseExceptionGroup) as caught:
                await asyncio.wait_for(state.handler, _WAIT_S)
            leaves = _leaves(caught.value)
            assert any(leaf is state.trace.cancelled[0] for leaf in leaves)
            failures = [leaf for leaf in leaves if isinstance(leaf, ExecutionHeldError)]
            assert len(failures) == 1
            assert str(failures[0]) == "session cleanup failed"
            assert failures[0].__cause__ is None
            assert "canary" not in str(caught.value)
            state.assert_finished_without_reply()

    asyncio.run(run())


def test_cancelled_actual_owner_never_returns_a_tool_observation() -> None:
    async def run() -> None:
        factory = _Factory()
        factory.release = asyncio.Event()
        work = asyncio.create_task(ToolFaultExecution(factory).execute(bound()))
        try:
            await asyncio.wait_for(factory.eof.wait(), _WAIT_S)
            await scheduler_turn()
            assert factory.owner is not None
            assert factory.owner.cancel("actual owner stopped")
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(work, _WAIT_S)
            assert factory.finished.is_set()
        finally:
            factory.release.set()
            if not work.done():
                work.cancel()
            await asyncio.gather(work, return_exceptions=True)

    asyncio.run(run())
