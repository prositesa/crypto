"""Native socket/SCM custody and strict v1 decoding; UID1000 unit tests, not root acceptance."""

from __future__ import annotations

import asyncio
import json
import os
import signal
import socket
import struct
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from trader_safebox.attestd import helper_client as owner
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Iterator


def frame(value: dict[str, object]) -> bytes:
    data = json.dumps(value, separators=(",", ":")).encode("ascii")
    return len(data).to_bytes(4, "big") + data


def terminal(*, status: int = 0, reason: str = "EXITED") -> dict[str, object]:
    return {
        "type": "helper.exit",
        "version": 1,
        "reason": reason,
        "wait_status": status,
        "peak_rss_bytes": 1,
        "cleanup": "COMPLETE",
    }


def client() -> owner.HelperClient:
    return owner.HelperClient(SystemClock(), frame_timeout_ms=1000, cleanup_timeout_ms=1000)


@pytest.fixture
def pair() -> Iterator[tuple[socket.socket, socket.socket]]:
    left, right = socket.socketpair()
    left.settimeout(0.0)
    right.settimeout(0.0)
    try:
        yield left, right
    finally:
        left.close()
        right.close()


def send_rights(connection: socket.socket, marker: bytes, descriptors: tuple[int, ...]) -> None:
    raw = struct.pack(f"{len(descriptors)}i", *descriptors)
    assert connection.sendmsg([marker], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, raw)]) == len(
        marker
    )


def fd_count() -> int:
    return len(list(Path("/proc/self/fd").iterdir()))


def test_native_peercred_nonroot_is_refused_without_sending_any_bytes(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    assert os.geteuid() == 1000
    with pytest.raises(owner.HelperHeldError, match="IMAGE root peer required"):
        owner.authenticate_root(pair[0])
    with pytest.raises(BlockingIOError):
        pair[1].recv(1)


def test_real_raw_waitpid_exit_and_signal_are_not_cooked_exit_codes() -> None:
    for signum in (None, signal.SIGTERM):
        child = os.fork()
        if child == 0:
            if signum is not None:
                os.kill(os.getpid(), signum)
            os._exit(7)
        _, raw = os.waitpid(child, 0)
        result = owner.decode_terminal(terminal(status=raw))
        assert result.wait_status == raw
        assert (result.exit_code, result.signal) == (
            (7, None) if signum is None else (None, signum)
        )


@pytest.mark.parametrize("status", [True, -1, 65536, 0x137F, 0xFFFF, 0x0109])
def test_nonterminal_or_invalid_raw_status_is_refused(status: int) -> None:
    with pytest.raises(owner.HelperError):
        owner.decode_terminal(terminal(status=status))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("version", True),
        ("version", 0),
        ("type", "helper.other"),
        ("cleanup", "FAILED"),
        ("reason", "SUCCESS"),
        ("peak_rss_bytes", True),
        ("peak_rss_bytes", -1),
        ("extra", "ignored"),
    ],
)
def test_terminal_closed_fields_and_types(field: str, value: object) -> None:
    with pytest.raises(owner.HelperError):
        owner.decode_terminal({**terminal(), field: value})


def test_cleanup_failure_remains_typed_and_cannot_be_an_exit() -> None:
    value = {
        "type": "helper.failure",
        "version": 1,
        "code": "CLEANUP_FAILED",
        "cleanup": "FAILED",
        "wait_status": 0,
        "peak_rss_bytes": 1,
    }
    with pytest.raises(owner.HelperFailureError) as caught:
        owner.decode_terminal(value)
    assert caught.value.cleanup == "FAILED"
    assert caught.value.wait_status == 0
    with pytest.raises(owner.HelperError):
        owner.decode_terminal({**value, "cleanup": "COMPLETE"})


def test_real_three_pipe_handoff_is_directional_and_cloexec(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    descriptors = (*os.pipe2(os.O_CLOEXEC), *os.pipe2(os.O_CLOEXEC), *os.pipe2(os.O_CLOEXEC))
    stdin_read, stdin_write, stdout_read, stdout_write, stderr_read, stderr_write = descriptors
    send_rights(pair[1], b"R", (stdin_write, stdout_read, stderr_read))

    async def run() -> tuple[int, ...]:
        clock = SystemClock()
        return await owner.receive_handoff(
            pair[0], owner.HandoffKind.CALL, deadline=owner.now(clock) + 1_000_000_000, clock=clock
        )

    received = asyncio.run(run())
    try:
        assert all(not os.get_inheritable(fd) for fd in received)
        os.write(received[0], b"input")
        assert os.read(stdin_read, 5) == b"input"
        os.write(stdout_write, b"out")
        assert os.read(received[1], 3) == b"out"
        os.write(stderr_write, b"err")
        assert os.read(received[2], 3) == b"err"
    finally:
        owner._close((*descriptors, *received))


@pytest.mark.parametrize(
    "fault", ["wrong_direction", "same_inode", "too_few", "too_many", "wrong_marker"]
)
def test_bad_handoff_closes_every_received_descriptor(
    pair: tuple[socket.socket, socket.socket], fault: str
) -> None:
    descriptors = (*os.pipe2(os.O_CLOEXEC), *os.pipe2(os.O_CLOEXEC), *os.pipe2(os.O_CLOEXEC))
    stdin_read, stdin_write, stdout_read, _, stderr_read, _ = descriptors
    choices = {
        "wrong_direction": (stdin_read, stdout_read, stderr_read),
        "same_inode": (stdin_write, stdin_read, stderr_read),
        "too_few": (stdin_write, stdout_read),
        "too_many": (stdin_write, stdout_read, stderr_read, stdin_read),
        "wrong_marker": (stdin_write, stdout_read, stderr_read),
    }
    before = fd_count()
    send_rights(pair[1], b"P" if fault == "wrong_marker" else b"R", choices[fault])

    async def run() -> None:
        clock = SystemClock()
        with pytest.raises(owner.HelperError):
            await owner.receive_handoff(
                pair[0],
                owner.HandoffKind.CALL,
                deadline=owner.now(clock) + 1_000_000_000,
                clock=clock,
            )

    try:
        asyncio.run(run())
        assert fd_count() == before
    finally:
        owner._close(descriptors)


def test_real_pty_master_accepted_and_slave_refused(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    master, slave = os.openpty()

    async def run() -> None:
        clock = SystemClock()
        for descriptor in (master, slave):
            send_rights(pair[1], b"P", (descriptor,))
            if descriptor == master:
                received = await owner.receive_handoff(
                    pair[0],
                    owner.HandoffKind.PTY,
                    deadline=owner.now(clock) + 1_000_000_000,
                    clock=clock,
                )
                owner._close(received)
            else:
                with pytest.raises((owner.HelperError, OSError)):
                    await owner.receive_handoff(
                        pair[0],
                        owner.HandoffKind.PTY,
                        deadline=owner.now(clock) + 1_000_000_000,
                        clock=clock,
                    )

    try:
        asyncio.run(run())
    finally:
        owner._close((master, slave))


def test_handoff_refusal_is_typed_and_eof_never_succeeds(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    packet = {
        "type": "helper.refusal",
        "version": 1,
        "code": "NOT_SIGNED_IN",
        "cleanup": "COMPLETE",
    }
    pair[1].sendall(b"F" + frame(packet))

    async def run() -> None:
        clock = SystemClock()
        with pytest.raises(owner.HelperRefusalError) as caught:
            await owner.receive_handoff(
                pair[0],
                owner.HandoffKind.CALL,
                deadline=owner.now(clock) + 1_000_000_000,
                clock=clock,
            )
        assert caught.value.code == "NOT_SIGNED_IN"
        pair[1].close()
        with pytest.raises(owner.HelperError):
            await owner.receive_handoff(
                pair[0],
                owner.HandoffKind.CALL,
                deadline=owner.now(clock) + 1_000_000_000,
                clock=clock,
            )

    asyncio.run(run())


def test_session_requires_real_receipt_after_eof_and_latches_unknown_cleanup(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    # Explicit synthetic session seam: ordinary uid1000 is NOT an IMAGE peer.
    native = client()
    session = owner.HelperSession(native, pair[0], (), 1000)
    pair[1].close()

    async def run() -> None:
        with pytest.raises(owner.HelperError):
            await session.wait()
        with pytest.raises(owner.HelperHeldError, match="held"):
            await native._start(b"{}", owner.HandoffKind.CALL, 1000)
        with pytest.raises(owner.HelperHeldError):
            await session.close()

    asyncio.run(run())


def test_cancel_is_one_byte_and_waits_for_complete_cleanup(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    session = owner.HelperSession(client(), pair[0], (), 1000)

    async def root_fixture() -> None:
        assert await asyncio.get_running_loop().sock_recv(pair[1], 1) == b"C"
        await asyncio.get_running_loop().sock_sendall(
            pair[1], frame(terminal(status=signal.SIGTERM, reason="CANCELLED"))
        )
        pair[1].shutdown(socket.SHUT_WR)

    async def run() -> None:
        peer = asyncio.create_task(root_fixture())
        receipt = await session.cancel_and_wait()
        assert receipt.signal == signal.SIGTERM
        await session.close()
        await peer

    asyncio.run(run())


def test_cancel_during_start_finishes_grant_then_waits_for_actual_cleanup(
    pair: tuple[socket.socket, socket.socket], monkeypatch: pytest.MonkeyPatch
) -> None:
    native = client()
    session = owner.HelperSession(native, pair[0], (), 1000)

    async def run() -> None:
        started, release = asyncio.Event(), asyncio.Event()

        async def grant(
            data: bytes, kind: owner.HandoffKind, duration_ms: int
        ) -> owner.HelperSession:
            del data, kind, duration_ms
            started.set()
            await release.wait()
            return session

        async def root_fixture() -> None:
            assert await asyncio.get_running_loop().sock_recv(pair[1], 1) == b"C"
            await asyncio.get_running_loop().sock_sendall(
                pair[1], frame(terminal(reason="CANCELLED"))
            )
            pair[1].shutdown(socket.SHUT_WR)

        monkeypatch.setattr(native, "_grant", grant)
        peer = asyncio.create_task(root_fixture())
        task = asyncio.create_task(native._start(b"{}", owner.HandoffKind.CALL, 1000))
        await started.wait()
        task.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        await peer
        assert session._complete
        assert not native._held
        assert pair[0].fileno() == -1

    asyncio.run(run())


def test_missing_cleanup_receipt_times_out_and_holds_client(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    native = owner.HelperClient(SystemClock(), frame_timeout_ms=1000, cleanup_timeout_ms=10)
    session = owner.HelperSession(native, pair[0], (), 1000)

    async def run() -> None:
        with pytest.raises(owner.HelperHeldError, match="cleanup unconfirmed"):
            await session.cancel_and_wait()
        assert native._held
        with pytest.raises(owner.HelperHeldError):
            await session.close()

    asyncio.run(run())


@pytest.mark.parametrize("payload", [b'{"version":1,"version":1}', b"[]", b"NaN"])
def test_receipt_json_refuses_duplicates_wrong_shape_and_nonfinite(
    pair: tuple[socket.socket, socket.socket], payload: bytes
) -> None:
    pair[1].sendall(len(payload).to_bytes(4, "big") + payload)

    async def run() -> None:
        clock = SystemClock()
        with pytest.raises(owner.HelperError):
            await owner._frame(pair[0], owner.now(clock) + 1_000_000_000, clock)

    asyncio.run(run())
