"""Real owned EOF/FD lifecycle at the existing production wait/cancel ports.

Direct AF_UNIX pairs retain actual tester PID/UID/GID: they are low-level DATA,
not authenticated Root/Core/CLI acceptance. The only grant seam in caller tests
is explicitly synthetic, as in the retained execution fixtures; no getuid/stat,
Root peer, STATUS receipt, signed-in result or cleanup observation is forged.
Decoder observers call the actual decoder unchanged and only coordinate when a
real received frame has been decoded. No sleep or production deadline is added.
"""

from __future__ import annotations

import asyncio
import os
import signal
import socket
import struct
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_execution import (
    ACCOUNT,
    Accounts,
    Charter,
    Pipes,
    bound,
    synthetic_binding,
)
from tests.safebox.attestd.test_helper_client import frame, terminal
from tests.safebox.attestd.test_slots import profiles
from trader_safebox.attestd import execution
from trader_safebox.attestd import helper_client as owner
from trader_safebox.attestd.server import ExecutedCall
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader_safebox.attestd.spawn_profile import LaunchProfile


def _client(*, milliseconds: int = 1000) -> owner.HelperClient:
    # Explicit finite fixture input, never a new runtime fallback/grace budget.
    return owner.HelperClient(
        SystemClock(), frame_timeout_ms=milliseconds, cleanup_timeout_ms=milliseconds
    )


@contextmanager
def _pair() -> Iterator[tuple[socket.socket, socket.socket]]:
    left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    left.settimeout(0.0)
    right.settimeout(0.0)
    try:
        assert left.getsockopt(
            socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")
        ) == right.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        native = struct.unpack(
            "3i", left.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        )
        assert native == (os.getpid(), os.geteuid(), os.getegid())
        yield left, right
    finally:
        left.close()
        right.close()


def _seen_terminal(monkeypatch: pytest.MonkeyPatch) -> asyncio.Event:
    seen = asyncio.Event()
    actual = owner.decode_terminal

    def observe(value: dict[str, object]) -> owner.TerminalReceipt:
        try:
            return actual(value)
        finally:
            seen.set()  # Scheduling only: no decoder return, bytes or fact altered.

    monkeypatch.setattr(owner, "decode_terminal", observe)
    return seen


async def _seen(event: asyncio.Event, client: owner.HelperClient) -> None:
    async with asyncio.timeout(client.cleanup_timeout_ms / 1000):
        await event.wait()


async def _dispose(session: owner.HelperSession, peer: socket.socket) -> None:
    peer.close()
    # Fixture teardown never treats failure as cleanup evidence. The operation
    # assertions above retain held/unknown state; this merely closes owned IO.
    with suppress(owner.HelperError, OSError, asyncio.CancelledError):
        await session.close()


def _complete(session: owner.HelperSession) -> bool:
    # Fresh read of real mutable owner state across awaits, no supplied flag.
    return session._complete


async def _read_owned(connection: socket.socket, size: int) -> bytes:
    data = bytearray()
    while len(data) < size:
        chunk = await asyncio.get_running_loop().sock_recv(connection, size - len(data))
        assert chunk
        data.extend(chunk)
    return bytes(data)


def _fd_count() -> int:
    return len(tuple(Path("/proc/self/fd").iterdir()))


def _raw_status(mode: str) -> int:
    pid = os.fork()
    if pid == 0:
        if mode == "signal":
            os.kill(os.getpid(), signal.SIGKILL)
        os._exit(7)
    actual_pid, status = os.waitpid(pid, 0)
    assert actual_pid == pid
    assert type(status) is int
    assert os.WIFEXITED(status) or os.WIFSIGNALED(status)
    return status


def test_terminal_frame_alone_remains_pending_until_real_peer_eof(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        with _pair() as (left, right):
            client = _client()
            session = owner.HelperSession(client, left, (), 1000)
            decoded = _seen_terminal(monkeypatch)
            waiter = asyncio.create_task(session.wait())
            try:
                await asyncio.get_running_loop().sock_sendall(right, frame(terminal()))
                await _seen(decoded, client)
                assert not _complete(session)
                assert session._waiter is not None
                assert not session._waiter.done()
                right.shutdown(socket.SHUT_WR)  # Actual same-socket peer EOF.
                receipt = await waiter
                assert receipt.wait_status == 0
                assert _complete(session)
                assert not client._held
            finally:
                await _dispose(session, right)
                await asyncio.gather(waiter, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["exit", "signal"])
def test_closed_terminal_returns_exact_raw_receipt_once(mode: str) -> None:
    raw = _raw_status(mode)  # Real owned child waitpid, not a cooked exit-code oracle.

    async def run() -> None:
        with _pair() as (left, right):
            client = _client()
            session = owner.HelperSession(client, left, (), 1000)
            try:
                await asyncio.get_running_loop().sock_sendall(right, frame(terminal(status=raw)))
                right.shutdown(socket.SHUT_WR)
                first = await session.wait()
                waiter = session._waiter
                second = await session.wait()
                assert first is second
                assert session._waiter is waiter
                assert first.wait_status == raw
                assert (first.exit_code, first.signal) == (
                    (7, None) if mode == "exit" else (None, signal.SIGKILL)
                )
                assert _complete(session)
                assert not client._held
            finally:
                await _dispose(session, right)

    asyncio.run(run())


@pytest.mark.parametrize("extra", ["bytes", "rights", "truncated-rights"])
def test_trailing_data_or_rights_closes_received_fds_and_holds(extra: str) -> None:
    async def run() -> None:
        with _pair() as (left, right):
            read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
            client = _client()
            session = owner.HelperSession(client, left, (), 1000)
            try:
                before = _fd_count()
                await asyncio.get_running_loop().sock_sendall(right, frame(terminal()))
                if extra == "bytes":
                    await asyncio.get_running_loop().sock_sendall(right, b"unexpected")
                else:
                    copies = (
                        1 if extra == "rights" else owner._RIGHTS_CAP // struct.calcsize("i") + 1
                    )
                    rights = struct.pack(f"{copies}i", *([read_fd] * copies))
                    assert (
                        right.sendmsg([b"!"], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, rights)]) == 1
                    )
                right.shutdown(socket.SHUT_WR)
                with pytest.raises(owner.HelperError):
                    await session.wait()
                assert not _complete(session)
                assert client._held
                assert _fd_count() == before  # Any installed received rights were disposed.
            finally:
                await _dispose(session, right)
                os.close(read_fd)
                os.close(write_fd)

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["timeout", "caller-cancel", "cleanup-failed"])
def test_terminal_eof_timeout_or_waiter_cancel_preserves_held_debt(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    async def run() -> None:
        with _pair() as (left, right):
            client = _client(milliseconds=50)  # Narrow fixture input within existing ceilings.
            session = owner.HelperSession(client, left, (), 50)
            decoded = _seen_terminal(monkeypatch)
            waiter = asyncio.create_task(session.wait())
            try:
                packet = terminal()
                if fault == "cleanup-failed":
                    packet = {
                        "type": "helper.failure",
                        "version": 1,
                        "code": "CLEANUP_FAILED",
                        "cleanup": "FAILED",
                        "wait_status": 0,
                        "peak_rss_bytes": 1,
                    }
                await asyncio.get_running_loop().sock_sendall(right, frame(packet))
                await _seen(decoded, client)
                if fault == "caller-cancel":
                    assert not _complete(session)
                    actual_waiter = session._waiter
                    assert actual_waiter is not None
                    waiter.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await waiter
                    assert session._waiter is actual_waiter
                    assert not actual_waiter.cancelled()
                    with pytest.raises(owner.HelperError):
                        await session.wait()  # Same single reader must time out without EOF.
                else:
                    with pytest.raises(owner.HelperError):
                        await waiter
                assert not _complete(session)
                assert client._held
            finally:
                await _dispose(session, right)
                await asyncio.gather(waiter, return_exceptions=True)

    asyncio.run(run())


def test_cancel_sends_one_control_and_waits_for_terminal_plus_eof(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        with _pair() as (left, right):
            client = _client()
            session = owner.HelperSession(client, left, (), 1000)
            decoded = _seen_terminal(monkeypatch)
            first = asyncio.create_task(session.cancel_and_wait())
            second = asyncio.create_task(session.cancel_and_wait())
            try:
                assert await asyncio.get_running_loop().sock_recv(right, 1) == b"C"
                await asyncio.get_running_loop().sock_sendall(
                    right, frame(terminal(status=int(signal.SIGTERM), reason="CANCELLED"))
                )
                await _seen(decoded, client)
                assert not _complete(session)
                with pytest.raises(BlockingIOError):
                    right.recv(1)  # No duplicate control byte.
                actual_waiter = session._waiter
                right.shutdown(socket.SHUT_WR)
                receipts = await asyncio.gather(first, second)
                assert receipts[0] is receipts[1]
                assert receipts[0].reason == "CANCELLED"
                assert receipts[0].signal == signal.SIGTERM
                assert session._waiter is actual_waiter
                assert _complete(session)
                assert not client._held
            finally:
                await _dispose(session, right)
                await asyncio.gather(first, second, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("closure", ["closed", "open", "trailing", "rights"])
def test_typed_refusal_requires_same_closed_stream_before_no_child_classification(
    monkeypatch: pytest.MonkeyPatch, closure: str
) -> None:
    async def run() -> None:
        with _pair() as (left, right):
            client = _client(milliseconds=50)

            async def connected(_deadline: int) -> socket.socket:
                return left  # Explicit low-level DATA grant seam, never Root auth proof.

            monkeypatch.setattr(client, "_connect", connected)
            read_fd, write_fd = os.pipe2(os.O_CLOEXEC)

            async def peer() -> None:
                loop = asyncio.get_running_loop()
                async with asyncio.timeout(client.frame_timeout_ms / 1000):
                    assert await _read_owned(right, 4) == (2).to_bytes(4, "big")
                    assert await _read_owned(right, 2) == b"{}"
                await loop.sock_sendall(
                    right,
                    b"F"
                    + frame(
                        {
                            "type": "helper.refusal",
                            "version": 1,
                            "code": "PROFILE_HELD",
                            "cleanup": "COMPLETE",
                        }
                    ),
                )
                if closure == "trailing":
                    await loop.sock_sendall(right, b"!")
                elif closure == "rights":
                    assert (
                        right.sendmsg(
                            [b"!"],
                            [(socket.SOL_SOCKET, socket.SCM_RIGHTS, struct.pack("i", read_fd))],
                        )
                        == 1
                    )
                if closure != "open":
                    right.shutdown(socket.SHUT_WR)

            worker = asyncio.create_task(peer())
            before = _fd_count()
            try:
                with pytest.raises(owner.HelperError) as caught:
                    await client._grant(b"{}", owner.HandoffKind.CALL, 50)
                if closure == "closed":
                    assert type(caught.value) is owner.HelperRefusalError
                    assert caught.value.code == "PROFILE_HELD"
                    assert caught.value.cleanup == "COMPLETE"
                    assert not client._held
                else:
                    assert not isinstance(caught.value, owner.HelperRefusalError)
                    assert client._held
                await worker
                assert _fd_count() == before - 1  # _grant disposed its owned connection.
            finally:
                right.close()
                await asyncio.gather(worker, return_exceptions=True)
                left.close()
                os.close(read_fd)
                os.close(write_fd)

    asyncio.run(run())


async def _execution_caller(monkeypatch: pytest.MonkeyPatch) -> None:
    pipes = Pipes()
    monkeypatch.setattr(pipes.helper, "start_call", pipes.grant)
    adapter = execution.HelperExecution(
        profiles(), pipes.helper, pipes.clock, charter=Charter(), accounts=Accounts()
    )
    decoded = _seen_terminal(monkeypatch)
    release = asyncio.Event()

    async def peer() -> None:
        pipes.input = await asyncio.to_thread(pipes.read_input)
        os.write(pipes.all[3], b"actual stdout")
        os.write(pipes.all[5], b"actual stderr")
        os.close(pipes.all[3])
        os.close(pipes.all[5])
        await asyncio.get_running_loop().sock_sendall(pipes.right, frame(terminal()))
        await release.wait()
        with suppress(OSError):
            pipes.right.shutdown(socket.SHUT_WR)  # Old caller may already have wrongly closed.

    root = asyncio.create_task(peer())
    work = asyncio.create_task(adapter.execute(bound()))
    try:
        await _seen(decoded, pipes.helper)
        assert not pipes.session._complete
        release.set()
        result = await work
        assert type(result) is ExecutedCall
        assert result.exit_code == 0
        assert result.drained.stdout == b"actual stdout"
        assert result.drained.stderr == b"actual stderr"
        assert result.rendered is not None
        assert pipes.input == result.rendered.prompt
        assert not pipes.helper._held
    finally:
        release.set()
        await asyncio.gather(root, work, return_exceptions=True)
        pipes.close()


async def _signin_caller(monkeypatch: pytest.MonkeyPatch) -> None:
    with _pair() as (left, right):
        master, slave = os.openpty()
        client = _client()
        session = owner.HelperSession(client, left, (master,), 1000)
        profile = profiles().for_peer(1131)
        binding = synthetic_binding(profile)

        async def login(
            selected: LaunchProfile,
            account: execution.AccountBinding | None = None,
            *,
            accounts: execution.AccountBindingPort | None = None,
        ) -> owner.HelperSession:
            assert selected == profile
            assert account == binding
            assert isinstance(accounts, Accounts)
            return session  # Same explicit DATA native-grant seam as retained tests.

        monkeypatch.setattr(client, "start_login", login)
        process = await execution.HelperSignInPort(client, accounts=Accounts(binding)).start(
            profile, ACCOUNT
        )
        decoded = _seen_terminal(monkeypatch)
        waiter = asyncio.create_task(process.wait())
        try:
            os.write(slave, b"owned challenge")
            assert await process.read(64) == b"owned challenge"
            await process.write(b"DATA-CODE\n")
            assert os.read(slave, 64) == b"DATA-CODE\n"
            await asyncio.get_running_loop().sock_sendall(right, frame(terminal()))
            await _seen(decoded, client)
            assert not _complete(session)
            right.shutdown(socket.SHUT_WR)
            assert await waiter == 0
            await process.close()
            assert not client._held
        finally:
            right.close()
            with suppress(owner.HelperError, OSError, asyncio.CancelledError):
                await process.close()
            await asyncio.gather(waiter, return_exceptions=True)
            owner._close((master, slave))


@pytest.mark.parametrize("port", ["execution", "signin"])
def test_real_execution_and_signin_ports_cannot_finish_on_receipt_only(
    monkeypatch: pytest.MonkeyPatch, port: str
) -> None:
    asyncio.run(
        _execution_caller(monkeypatch) if port == "execution" else _signin_caller(monkeypatch)
    )
