"""Linux wrong actual peer/deadline controls; no Root or setup success is simulated."""

from __future__ import annotations

# ruff: noqa: INP001 -- Existing standalone deployment test namespace.
import fcntl
import json
import os
import socket
import struct
import threading
from typing import TYPE_CHECKING

import pytest
from deploy.router import safebox_state, sbox_release, sbox_tls_control, supervisor
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from pathlib import Path

WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def test_wrong_actual_uid_peer_never_receives_csr_or_metadata_descriptors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if os.getresuid() == (1010, 1010, 1010):
        pytest.skip("This control requires an actual peer other than UID1010")
    address = tmp_path / "root.sock"
    monkeypatch.setattr(safebox_state, "ADDRESS", str(address))
    exchange = sbox_tls_control.NativeTlsExchange(
        supervisor, safebox_state, sbox_release, lambda: {"pid": os.getpid()}
    )
    descriptors = tuple(os.memfd_create("public-metadata", os.MFD_CLOEXEC) for _ in range(3))
    try:
        for descriptor in descriptors:
            os.write(descriptor, b"synthetic public metadata DATA")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(address))
            listener.listen(1)
            listener.settimeout(WAIT)
            with pytest.raises(
                safebox_state.ImportControlError, match="import native daemon refused"
            ):
                exchange.initialize(
                    {"operation": "tls.initialize"},
                    descriptors,
                    deadline_ns=supervisor.NativeClock.mono_ns()
                    + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                )
            connection, _ = listener.accept()
            with connection:
                connection.settimeout(WAIT)
                raw, rights, _, _ = connection.recvmsg(128, socket.CMSG_SPACE(12))
                assert raw == b""
                assert rights == []
            for descriptor in descriptors:
                assert os.pread(descriptor, 64, 0) == b"synthetic public metadata DATA"
                assert fcntl.fcntl(descriptor, fcntl.F_GETFD) & fcntl.FD_CLOEXEC
    finally:
        for descriptor in descriptors:
            os.close(descriptor)


def test_expired_tls_action_has_no_connection_and_creates_no_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    address = tmp_path / "root.sock"
    monkeypatch.setattr(safebox_state, "ADDRESS", str(address))
    exchange = sbox_tls_control.NativeTlsExchange(
        supervisor, safebox_state, sbox_release, lambda: {"pid": os.getpid()}
    )
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(address))
        listener.listen(1)
        listener.setblocking(False)  # noqa: FBT003 -- Native socket API.
        with pytest.raises(sbox_tls_control.TlsControlError, match="TLS_CONTROL_DEADLINE"):
            exchange.initialize(
                {"operation": "tls.initialize"},
                (4, 5, 6),
                deadline_ns=supervisor.NativeClock.mono_ns(),
            )
        with pytest.raises(BlockingIOError):
            listener.accept()
    assert sorted(path.name for path in tmp_path.iterdir()) == ["root.sock"]


def test_non_root_native_entry_never_imports_vault_or_creates_tls_files() -> None:
    if os.getresuid() == (0, 0, 0):
        pytest.skip("This negative requires an actual non-Root process")
    with pytest.raises(sbox_tls_control.TlsControlError, match="TLS_CONTROL_ROOT_REQUIRED"):
        sbox_tls_control.initialize(deadline_ns=supervisor.NativeClock.mono_ns())


def receive_tls_data(
    listener: socket.socket,
    received: bytearray,
    rights: list[int],
    errors: list[BaseException],
) -> None:
    try:
        connection, _ = listener.accept()
        with connection:
            connection.settimeout(WAIT)
            while len(received) <= 1024:
                chunk, ancillary, _, _ = connection.recvmsg(
                    256, socket.CMSG_SPACE(12), socket.MSG_CMSG_CLOEXEC
                )
                for level, kind, payload in ancillary:
                    assert (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS)
                    for (descriptor,) in struct.iter_unpack("i", payload):
                        rights.append(descriptor)
                        os.close(descriptor)
                if not chunk:
                    break
                received.extend(chunk)
                if len(received) >= 4 and len(received) == 4 + int.from_bytes(received[:4], "big"):
                    body = json.dumps(
                        {"v": 1, "verb": "vault", "payload": {"seen": 1}},
                        sort_keys=True,
                        separators=(",", ":"),
                    ).encode("ascii")
                    connection.sendall(len(body).to_bytes(4, "big") + body)
                    break
    except BaseException as error:  # noqa: BLE001 -- A bounded joined component thread exposes its own failure.
        errors.append(error)


@pytest.mark.parametrize("expired", [True, False])
def test_data_tls_peer_authentication_cannot_spend_the_descriptor_send_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, expired: bool
) -> None:
    """Real AF_UNIX bytes/rights with declared peer/clock DATA; no native UID1010 claim."""
    current = [supervisor.NativeClock.mono_ns()]
    deadline = current[0] + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    address = tmp_path / "tls-deadline.sock"
    received = bytearray()
    rights: list[int] = []
    errors: list[BaseException] = []

    def peer(_channel: socket.socket, _role: object) -> tuple[int, int]:
        if expired:
            current[0] = deadline
        return os.getpid(), 7  # Explicit peer-birth DATA; actual UID controls stay separate.

    monkeypatch.setattr(supervisor.NativeClock, "mono_ns", lambda: current[0])
    monkeypatch.setattr(safebox_state, "ADDRESS", str(address))
    monkeypatch.setattr(safebox_state, "_peer", peer)
    exchange = sbox_tls_control.NativeTlsExchange(
        supervisor, safebox_state, sbox_release, lambda: {"pid": os.getpid()}
    )
    descriptors = tuple(
        os.memfd_create("public-TLS-deadline-DATA", os.MFD_CLOEXEC) for _ in range(3)
    )
    worker: threading.Thread | None = None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(address))
            listener.listen(1)
            listener.settimeout(WAIT)
            worker = threading.Thread(
                target=receive_tls_data, args=(listener, received, rights, errors), daemon=True
            )
            worker.start()
            if expired:
                with pytest.raises(sbox_tls_control.TlsControlError, match="TLS_CONTROL_DEADLINE"):
                    exchange.initialize(
                        {"operation": "tls.initialize"}, descriptors, deadline_ns=deadline
                    )
            else:
                assert exchange.initialize(
                    {"operation": "tls.initialize"}, descriptors, deadline_ns=deadline
                ) == {"seen": 1}
            worker.join(WAIT)
            assert not worker.is_alive()
            if expired:
                assert not received
                assert not rights
            else:
                assert len(received) > 4
                assert len(rights) == 3
            assert not errors
    finally:
        for descriptor in descriptors:
            os.close(descriptor)
        if worker is not None:
            worker.join(WAIT)
