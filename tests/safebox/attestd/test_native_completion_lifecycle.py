"""TEST-ONLY lifecycle BEFORE on exact server30e; no product repair.

Reuse the real HelperExecution/pipe/terminal/EOF/close and admitted handler.
The inherited explicit account/grant fixture is DATA, not native Root authority.
Scheduler barriers observe actual cancellation and owned-resource cleanup.
"""

from __future__ import annotations

import asyncio
import errno
import os
import signal
import socket
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal, TypedDict, Unpack

import pytest

from tests.safebox.attestd.test_answer import MESSAGE, codex
from tests.safebox.attestd.test_helper_client import frame, terminal
from tests.safebox.attestd.test_native_completion_cancellation import _HandlerCase, _terminal_peer
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox.attestd.server import ServiceRefusedError

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable, Iterable

    from tests.safebox.attestd.test_execution import Pipes
    from trader_safebox.wire import AttestFrame

_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _fd_count() -> int:
    return len(tuple(Path("/proc/self/fd").iterdir()))


async def _scheduler_barrier() -> None:
    reached = asyncio.Event()
    asyncio.get_running_loop().call_soon(reached.set)
    await reached.wait()


def _leaves(error: BaseException) -> tuple[BaseException, ...]:
    if isinstance(error, BaseExceptionGroup):
        return tuple(leaf for child in error.exceptions for leaf in _leaves(child))
    return (error,)


class _CleanupAttestation:
    def __init__(self, *, fail: bool = False) -> None:
        self.entered, self.cleaning, self.release = (
            asyncio.Event(),
            asyncio.Event(),
            asyncio.Event(),
        )
        self.interrupted, self.finished = asyncio.Event(), asyncio.Event()
        self.original: asyncio.CancelledError | None = None
        self.cleanup_error = OSError(errno.EIO, "declared escaping attestation cleanup fault")
        self.fail = fail

    async def submit(self, _value: AttestFrame) -> bool:
        self.entered.set()
        try:
            await asyncio.Event().wait()
            raise AssertionError("finish requires actual task cancellation")
        except asyncio.CancelledError as original:
            self.original = original
            self.cleaning.set()
            try:
                await self.release.wait()
            except asyncio.CancelledError:
                self.interrupted.set()
                raise
            self.finished.set()
            if self.fail:
                # An actual escaping group, not the ordinary OSError classified
                # by _executed_with_terminal as a CLI_ERROR refusal.
                raise BaseExceptionGroup(
                    "attestation cancellation and cleanup", [original, self.cleanup_error]
                ) from None
            raise


class _WaitOptions(TypedDict, total=False):
    timeout: float | None
    return_when: Literal["FIRST_COMPLETED", "FIRST_EXCEPTION", "ALL_COMPLETED"]


class _WaitTrace:
    def __init__(self) -> None:
        self.handler: asyncio.Task[None] | None = None
        self.cancelled: list[asyncio.CancelledError] = []
        self.actual = asyncio.wait

    async def wait[T](
        self,
        futures: Iterable[asyncio.Future[T]],
        **options: Unpack[_WaitOptions],
    ) -> tuple[set[asyncio.Future[T]], set[asyncio.Future[T]]]:
        try:
            return await self.actual(futures, **options)
        except asyncio.CancelledError as error:
            if asyncio.current_task() is self.handler:
                self.cancelled.append(error)
            raise


@dataclass
class _Running:
    case: _HandlerCase
    writer: asyncio.StreamWriter
    peer: socket.socket
    helper: asyncio.Task[None]
    handler: asyncio.Task[None]
    trace: _WaitTrace

    async def assert_post_close(self, sink: _CleanupAttestation) -> None:
        await sink.entered.wait()
        assert len(self.case.observed.returned) == 1
        assert self.case.observed.returned[0].terminal_receipt is not None
        assert self.case.pipes.session.connection.fileno() == -1
        assert self.case.pipes.session._owned == ()
        assert self.case.pool.snapshot().total == 1
        assert self.peer.fileno() >= 0

    async def read_reply(self) -> tuple[bytes, list[int]]:
        self.writer.close()
        await self.writer.wait_closed()
        data, descriptors = bytearray(), []
        while True:
            chunk, received, _flags, _address = socket.recv_fds(self.peer, 1 << 16, 4)
            descriptors.extend(received)
            if not chunk:
                return bytes(data), descriptors
            data.extend(chunk)


@asynccontextmanager
async def _running(
    monkeypatch: pytest.MonkeyPatch,
    sink: _CleanupAttestation | _AckAttestation | None,
    *,
    peer: Callable[[Pipes], Awaitable[None]] = _terminal_peer,
) -> AsyncIterator[_Running]:
    case = _HandlerCase(monkeypatch)
    if sink is not None:
        monkeypatch.setattr(case.server, "_attestation", sink)
    left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    right.settimeout(_SECONDS)
    reader, writer = await asyncio.open_unix_connection(sock=left)
    trace = _WaitTrace()
    monkeypatch.setattr(asyncio, "wait", trace.wait)

    async def drive_peer() -> None:
        await peer(case.pipes)

    helper = asyncio.create_task(drive_peer())
    handler = asyncio.create_task(
        case.server._admitted_connection(
            reader,
            writer,
            case.call.profile,
            case.call.request,
        )
    )
    trace.handler = handler
    running = _Running(case, writer, right, helper, handler, trace)
    try:
        async with asyncio.timeout(_SECONDS):
            yield running
    finally:
        if isinstance(sink, _CleanupAttestation):
            sink.release.set()
        if not handler.done():
            handler.cancel()
        if not helper.done():
            helper.cancel()
        await asyncio.gather(handler, helper, return_exceptions=True)
        writer.close()
        await writer.wait_closed()
        right.close()
        case.pipes.close()


def test_repeated_handler_cancel_joins_child_cleanup_before_releasing_original_slot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        sink = _CleanupAttestation()
        async with _running(monkeypatch, sink) as live:
            await live.assert_post_close(sink)
            live.handler.cancel("first_handler_cancel")
            await sink.cleaning.wait()
            assert len(live.trace.cancelled) == 1
            first = live.trace.cancelled[0]
            assert not live.handler.done()
            live.handler.cancel("second_handler_cancel")
            await _scheduler_barrier()
            assert not sink.interrupted.is_set(), (
                "repeated handler cancel interrupted owned child cleanup"
            )
            assert not sink.finished.is_set()
            assert not live.handler.done()
            assert live.case.pool.snapshot().total == 1
            sink.release.set()
            with pytest.raises(asyncio.CancelledError) as cancelled:
                await live.handler
            assert cancelled.value is first
            assert sink.finished.is_set()
            assert live.case.pool.snapshot().total == 0
            await live.helper

    asyncio.run(run())


def test_actual_escaping_child_cleanup_group_retains_both_original_error_identities(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        sink = _CleanupAttestation(fail=True)
        async with _running(monkeypatch, sink) as live:
            await live.assert_post_close(sink)
            live.handler.cancel("handler_cancel_before_cleanup_error")
            await sink.cleaning.wait()
            assert len(live.trace.cancelled) == 1
            first = live.trace.cancelled[0]
            assert not live.handler.done()
            assert live.case.pool.snapshot().total == 1
            sink.release.set()
            error: BaseException | None = None
            try:
                await live.handler
            except BaseException as observed:  # noqa: BLE001 -- The test inspects the actual escaping aggregate.
                error = observed
            assert sink.finished.is_set()
            assert live.case.pool.snapshot().total == 0
            assert isinstance(error, BaseExceptionGroup), (
                "actual child cleanup failure was discarded"
            )
            leaves = _leaves(error)
            assert any(item is first for item in leaves)
            assert any(item is sink.cleanup_error for item in leaves)
            assert any(item is sink.original for item in leaves)
            await live.helper

    asyncio.run(run())


async def _cancelled_terminal_peer(pipes: Pipes, ready: asyncio.Event) -> None:
    pipes.input = await pipes.read_input_async()
    os.write(pipes.all[3], codex(MESSAGE).encode("ascii"))
    os.close(pipes.all[3])
    os.close(pipes.all[5])
    ready.set()
    assert await asyncio.get_running_loop().sock_recv(pipes.right, 1) == b"C"
    await asyncio.get_running_loop().sock_sendall(
        pipes.right,
        frame(terminal(status=signal.SIGTERM, reason="CANCELLED")),
    )
    pipes.right.shutdown(socket.SHUT_WR)


def test_actual_peer_eof_before_executed_return_does_not_fabricate_completion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        ready = asyncio.Event()

        async def peer(pipes: Pipes) -> None:
            await _cancelled_terminal_peer(pipes, ready)

        async with _running(monkeypatch, None, peer=peer) as live:
            await ready.wait()
            assert live.case.observed.returned == []
            live.peer.shutdown(socket.SHUT_WR)
            with pytest.raises(ServiceRefusedError, match="peer closed or sent another frame"):
                await live.handler
            await live.helper
            assert live.case.observed.returned == []
            assert live.case.pipes.session.connection.fileno() == -1
            assert live.case.pool.snapshot().total == 0
            body, descriptors = await live.read_reply()
            try:
                assert body == b""
                assert descriptors == []
            finally:
                for descriptor in descriptors:
                    os.close(descriptor)

    asyncio.run(run())


class _AckAttestation:
    async def submit(self, _value: AttestFrame) -> bool:
        return True


class _PartialSend:
    def __init__(self) -> None:
        self.sent = asyncio.Event()
        self.prefix: bytes | None = None
        self.cancelled: asyncio.CancelledError | None = None
        self.calls = 0

    async def send(
        self,
        writer: asyncio.StreamWriter,
        reply: tuple[bytes, int | None],
        _timeout_ms: int,
    ) -> None:
        self.calls += 1
        body, descriptor = reply
        assert descriptor is not None
        self.prefix = (len(body).to_bytes(4, "big") + body)[:1]
        writer.write(self.prefix)
        await writer.drain()
        self.sent.set()
        try:
            await asyncio.Event().wait()
            raise AssertionError("the interrupted transport cannot finish a partial frame")
        except asyncio.CancelledError as error:
            self.cancelled = error
            raise


def test_cancel_during_actual_partial_send_does_not_append_second_completion_frame(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        before = _fd_count()
        partial = _PartialSend()
        async with _running(monkeypatch, _AckAttestation()) as live:
            monkeypatch.setattr(live.case.server, "_send", partial.send)
            await partial.sent.wait()
            live.handler.cancel("cancel_after_actual_reply_prefix")
            with pytest.raises(asyncio.CancelledError) as cancelled:
                await live.handler
            assert cancelled.value is partial.cancelled
            await live.helper
            assert partial.calls == 1
            assert live.case.pool.snapshot().total == 0
            body, descriptors = await live.read_reply()
            try:
                assert body == partial.prefix
                assert descriptors == []
            finally:
                for descriptor in descriptors:
                    os.close(descriptor)
        assert _fd_count() == before

    asyncio.run(run())
