"""Real ordinary Linux I/O/FD controls for the new native-case driver only.

No UID/capability/Bound/issuer mock; these tests carry no native/default credit.
"""

from __future__ import annotations

import errno
import os
import socket
import threading
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import default_ca_native_controls as control

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


@contextmanager
def _server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reply: bytes) -> Iterator[list[bytes]]:
    path = tmp_path / "control.sock"
    received: list[bytes] = []
    failures: list[BaseException] = []
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.settimeout(WAIT)
    listener.bind(str(path))
    listener.listen(1)
    monkeypatch.setattr(control, "CONTROL", path)

    def serve() -> None:
        try:
            channel, _ = listener.accept()
            with channel:
                channel.settimeout(WAIT)
                request = bytearray()
                while not request.endswith(b"\n"):
                    raw = channel.recv(4096)
                    if not raw:
                        raise EOFError("actual request EOF")  # noqa: TRY301 -- Actual bounded socket peer fixture.
                    request.extend(raw)
                received.append(bytes(request))
                try:
                    channel.sendall(reply)
                except BrokenPipeError:
                    # The genuine oversized-reply refusal closes the client.
                    if len(reply) <= control.CONTROL_LIMIT:
                        raise
        except BaseException as error:  # noqa: BLE001 -- Preserve actual worker failures for the main test.
            failures.append(error)

    worker = threading.Thread(target=serve)
    worker.start()
    try:
        yield received
    finally:
        listener.close()
        worker.join(2 * WAIT)
        assert not worker.is_alive()
        assert not failures


def test_original_control_status_real_socket(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _server(
        tmp_path, monkeypatch, b'{"services":{"portal":{"state":"WAITING","pid":null}}}\n'
    ) as received:
        assert control._control({"verb": "status"}) == {
            "services": {"portal": {"state": "WAITING", "pid": None}}
        }
    assert received == [b'{"verb":"status"}\n']


def test_original_control_reply_eof_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with (
        _server(tmp_path, monkeypatch, b'{"services":'),
        pytest.raises(control.NativeControlRefusedError, match="SUPERVISOR_REPLY_EOF"),
    ):
        control._control({"verb": "status"})


def test_original_control_reply_byte_cap_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with (
        _server(tmp_path, monkeypatch, b"x" * (control.CONTROL_LIMIT + 1)),
        pytest.raises(control.NativeControlRefusedError, match="SUPERVISOR_REPLY_LIMIT"),
    ):
        control._control({"verb": "status"})


def test_original_control_extra_frame_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with (
        _server(tmp_path, monkeypatch, b"{}\n{}\n"),
        pytest.raises(ValueError, match="Extra data"),
    ):
        control._control({"verb": "status"})


def _closed(descriptor: int) -> None:
    with pytest.raises(OSError, match="Bad file descriptor") as rejected:
        os.fstat(descriptor)
    assert rejected.value.errno == errno.EBADF


def test_native_driver_independent_real_fd_cleanup_keeps_primary() -> None:
    reader, writer = os.pipe2(os.O_CLOEXEC)
    primary = ValueError("original initiating failure")
    attempted: list[str] = []

    def first() -> None:
        attempted.append("reader")
        os.close(reader)
        raise OSError(errno.EIO, "declared close failure after actual retirement")

    def second() -> None:
        attempted.append("writer")
        os.close(writer)

    with pytest.raises(ValueError, match="original initiating failure") as rejected:
        control.close_all((first, second), primary)
    assert rejected.value is primary
    assert isinstance(primary.__cause__, BaseExceptionGroup)
    assert attempted == ["reader", "writer"]
    _closed(reader)
    _closed(writer)


def test_native_driver_real_fd_cleanup_healthy() -> None:
    reader, writer = os.pipe2(os.O_CLOEXEC)
    control.close_all((lambda: os.close(reader), lambda: os.close(writer)), None)
    _closed(reader)
    _closed(writer)
