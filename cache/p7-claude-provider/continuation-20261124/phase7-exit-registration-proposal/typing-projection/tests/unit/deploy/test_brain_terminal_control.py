# ruff: noqa: INP001
"""Actual Linux AF_UNIX transport only; frames DATA, no Root/auth/custody proof."""

from __future__ import annotations

import array
import errno
import os
import socket
import struct
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

import pytest
from deploy.router import brain_spawn_helper as helper


@pytest.fixture
def streams() -> Iterator[tuple[socket.socket, socket.socket]]:
    if sys.platform != "linux":
        pytest.fail("LINUX_NATIVE_REQUIRED: no emulated or skipped transport proof")
    server, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        yield server, peer
    finally:
        server.close()
        peer.close()


def _frame(peer: socket.socket) -> bytes:
    header = peer.recv(4, socket.MSG_WAITALL)
    assert len(header) == 4
    length = struct.unpack(">I", header)[0]
    assert 0 < length <= 8192
    data = peer.recv(length, socket.MSG_WAITALL)
    assert len(data) == length
    return data


def _fds() -> set[int]:
    result = set()
    vanished = 0
    for path in Path("/proc/self/fd").iterdir():
        descriptor = int(path.name)
        try:
            os.fstat(descriptor)
        except OSError as error:
            if error.errno != errno.EBADF:
                raise
            vanished += 1
        else:
            result.add(descriptor)
    assert vanished <= 1
    return result


def test_actual_unread_cancel_close_causes_reset_after_terminal_data(
    streams: tuple[socket.socket, socket.socket],
) -> None:
    server, peer = streams
    peer.sendall(b"C")
    helper._send_frame(server, {"type": "fixture-terminal-DATA"})
    server.close()
    assert _frame(peer) == b'{"type":"fixture-terminal-DATA"}'
    with pytest.raises(ConnectionResetError):
        peer.recv(1)


@pytest.mark.parametrize("control", [b"", b"C"])
@pytest.mark.parametrize("terminal_type", ["fixture-terminal-DATA", "fixture-refusal-DATA"])
def test_actual_queued_control_then_terminal_and_genuine_eof(
    streams: tuple[socket.socket, socket.socket],
    control: bytes,
    terminal_type: str,
) -> None:
    server, peer = streams
    if control:
        peer.sendall(control)
    helper._completed_control_input(server, allow_cancel=True)
    with pytest.raises(BlockingIOError):
        peer.recv(1, socket.MSG_DONTWAIT)  # READ seal did not expose server WRITE EOF.
    helper._send_frame(server, {"type": terminal_type})
    server.close()
    assert _frame(peer) == ('{"type":"' + terminal_type + '"}').encode()
    assert peer.recv(1) == b""


def test_actual_peer_eof_before_terminal_is_valid(
    streams: tuple[socket.socket, socket.socket],
) -> None:
    server, peer = streams
    peer.shutdown(socket.SHUT_WR)
    helper._completed_control_input(server, allow_cancel=False)
    helper._send_frame(server, {"type": "fixture-terminal-DATA"})
    server.close()
    assert _frame(peer) == b'{"type":"fixture-terminal-DATA"}'
    assert peer.recv(1) == b""


@pytest.mark.parametrize("control", [b"X", b"CC", b"CX", b"XC", b"C" * 1024])
def test_actual_queued_invalid_data_survives_read_seal_and_is_refused(
    streams: tuple[socket.socket, socket.socket],
    control: bytes,
) -> None:
    server, peer = streams
    peer.sendall(control)
    with pytest.raises(helper.HelperError):
        helper._completed_control_input(server, allow_cancel=True)
    with pytest.raises(BlockingIOError):
        peer.recv(1, socket.MSG_DONTWAIT)  # No terminal or write EOF before refusal.


@pytest.mark.parametrize("already_consumed", [False, True])
def test_actual_duplicate_after_consumed_cancel_and_refusal_control_are_rejected(
    streams: tuple[socket.socket, socket.socket],
    already_consumed: bool,
) -> None:
    server, peer = streams
    if already_consumed:
        peer.sendall(b"C")
        assert helper._control_reason(server) == "CANCELLED"
    peer.sendall(b"C")
    with pytest.raises(helper.HelperError):
        helper._completed_control_input(server, allow_cancel=False)


@pytest.mark.parametrize("rights_count", [1, 20])
def test_actual_ancillary_rights_or_truncation_are_refused_without_fd_leak(
    streams: tuple[socket.socket, socket.socket],
    rights_count: int,
) -> None:
    server, peer = streams
    read_fd, write_fd = os.pipe()
    try:
        before = _fds()
        rights = array.array("i", [write_fd] * rights_count)
        assert peer.sendmsg([b"C"], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, rights)]) == 1
        with pytest.raises(helper.HelperError):
            helper._completed_control_input(server, allow_cancel=True)
        assert _fds() == before
    finally:
        os.close(read_fd)
        os.close(write_fd)


def test_actual_late_write_after_read_seal_is_rejected_not_swallowed(
    streams: tuple[socket.socket, socket.socket],
) -> None:
    server, peer = streams
    helper._completed_control_input(server, allow_cancel=True)
    with pytest.raises(BrokenPipeError):
        peer.sendall(b"C")
    # An unchanged cancel_and_wait can remain UNKNOWN on this rejected send.
    # This case proves no promise that every cancellation race is closed.
    helper._send_frame(server, {"type": "fixture-terminal-DATA"})
    server.close()
    assert _frame(peer) == b'{"type":"fixture-terminal-DATA"}'
    assert peer.recv(1) == b""
