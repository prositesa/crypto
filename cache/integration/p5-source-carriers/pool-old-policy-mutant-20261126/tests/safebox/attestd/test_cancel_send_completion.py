"""Native EPIPE/Root-peer sockets; fixed frames DATA, no Root policy/custody proof."""

from __future__ import annotations

import asyncio
import os
import select
import socket
import struct
from contextlib import contextmanager, suppress
from typing import TYPE_CHECKING

import pytest
from scripts.linux_uid_peer_fixture import start_sender

from tests.safebox.attestd.test_helper_client import fd_count, frame, terminal
from trader_safebox.attestd import helper_client as owner
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Iterator


@contextmanager
def root_stream(data: bytes, *, uid: int = 0, closed: bool = True) -> Iterator[socket.socket]:
    address = "\0si5-peer-" + os.urandom(16).hex()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(address)
        listener.listen(1)
        sender = start_sender(uid, address, data, (), 0, finish_write=closed)
        disposed = False
        left, _ = listener.accept()
        try:
            pid = sender.ready()
            assert struct.unpack(
                "3i", left.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
            ) == (pid, uid, uid)
            assert select.select([left], [], [], 5)[0]
            if closed:
                sender.close()  # Actual Root sender closes/reaps; terminal/EOF remain queued.
                disposed = True
            left.settimeout(0.0)
            yield left
        finally:
            left.close()
            if not disposed:
                sender.close()


def client(milliseconds: int = 1000) -> owner.HelperClient:
    return owner.HelperClient(
        SystemClock(), frame_timeout_ms=milliseconds, cleanup_timeout_ms=milliseconds
    )


async def dispose(session: owner.HelperSession) -> None:
    with suppress(owner.HelperError, OSError, asyncio.CancelledError):
        await session.close()


def test_epipe_with_actual_root_terminal_and_eof_uses_same_verifier_once() -> None:
    async def run() -> None:
        with root_stream(frame(terminal())) as left:
            owner.authenticate_root(left)
            with pytest.raises(BrokenPipeError):
                left.send(b"C")  # Native precondition only: no byte accepted by closed peer.
            target = client()
            session = owner.HelperSession(target, left, (), 1000)
            try:
                first = await session.cancel_and_wait()  # Baseline efc605 must fail HERE.
                waiter = session._waiter
                second = await session.cancel_and_wait()
                assert first is second
                assert session._waiter is waiter
                assert waiter is not None
                assert waiter.done()
                assert first.reason == "EXITED"
                assert first.wait_status == 0
                assert session._complete
                assert session._cancel_sent
                assert not target._held
            finally:
                await dispose(session)

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["missing", "trailing", "bad-cleanup", "open", "deadline"])
def test_native_epipe_without_complete_root_proof_remains_held(fault: str) -> None:
    packet = frame(terminal())
    if fault == "missing":
        packet = b""
    elif fault == "trailing":
        packet += b"!"
    elif fault == "bad-cleanup":
        packet = frame(
            {
                "type": "helper.failure",
                "version": 1,
                "code": "CLEANUP_FAILED",
                "cleanup": "FAILED",
                "wait_status": 0,
                "peak_rss_bytes": 1,
            }
        )

    async def run() -> None:
        with root_stream(packet, closed=fault != "open") as left:
            owner.authenticate_root(left)
            if fault == "open":
                left.shutdown(socket.SHUT_WR)  # Native EPIPE; Root WRITE remains open.
            with pytest.raises(BrokenPipeError):
                left.send(b"C")
            target = client(10 if fault in {"open", "deadline"} else 1000)
            session = owner.HelperSession(target, left, (), 1 if fault == "deadline" else 1000)
            try:
                if fault == "deadline":
                    await asyncio.sleep(0.02)  # Real monotonic deadline, no clock substitution.
                    assert owner.now(target.clock) >= session._deadline
                with pytest.raises(owner.HelperError):
                    await session.cancel_and_wait()
                assert not session._complete
                assert session._cancel_sent
                assert target._held
            finally:
                await dispose(session)

    asyncio.run(run())


def test_native_nonroot_peer_cannot_supply_root_completion() -> None:
    with (
        root_stream(frame(terminal()), uid=1000) as left,
        pytest.raises(owner.HelperHeldError, match="root peer"),
    ):
        owner.authenticate_root(left)


def test_epipe_trailing_rights_closes_fds_and_remains_unknown_data_only() -> None:
    # Actual tester socketpair, explicitly NOT Root-auth acceptance; broker has no rights API.
    async def run() -> None:
        left, right = socket.socketpair()
        read_fd, write_fd = os.pipe()
        target = client()
        session = owner.HelperSession(target, left, (), 1000)
        try:
            left.settimeout(0.0)
            right.sendall(frame(terminal()))
            assert (
                right.sendmsg(
                    [b"!"], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, struct.pack("i", read_fd))]
                )
                == 1
            )
            right.shutdown(socket.SHUT_WR)
            left.shutdown(socket.SHUT_WR)  # Actual EPIPE without replacing native IO.
            before = fd_count()
            with pytest.raises(owner.HelperError):
                await session.cancel_and_wait()
            assert not session._complete
            assert target._held
            assert fd_count() == before
        finally:
            right.close()
            await dispose(session)
            left.close()
            os.close(read_fd)
            os.close(write_fd)

    asyncio.run(run())
