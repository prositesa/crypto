"""Linux wrong actual peer/deadline controls; no Root or setup success is simulated."""

from __future__ import annotations

# ruff: noqa: INP001 -- Existing standalone deployment test namespace.
import fcntl
import os
import socket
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
