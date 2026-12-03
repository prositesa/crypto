"""Owned ROOT maintenance close debt; the peer UID below is explicitly synthetic DATA."""

from __future__ import annotations

import os
import socket
import threading
from contextlib import suppress
from typing import TYPE_CHECKING

import pytest

from tests.safebox.test_unrestored_root_runtime import maintenance
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox.gate.server import ListenerRetirementError
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from pathlib import Path

    from trader_safebox.gate.admission import AcceptedConnection

_WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def test_maintenance_repeated_stop_retains_the_same_uncertain_close_debt(  # noqa: C901, PLR0915 -- Retire the real fixture's socket, worker and root owner on every path.
    tmp_path: Path,
) -> None:
    path = tmp_path / "root.sock"
    listener = maintenance(path)
    owner = None
    original_socket: socket.socket | None = None
    client: socket.socket | None = None
    accepted: socket.socket | None = None
    lease: AcceptedConnection | None = None
    worker: threading.Thread | None = None
    entered = threading.Event()
    calls: list[int] = []
    primary = OSError("public retained socket close debt")

    def handler(real_lease: AcceptedConnection) -> None:
        entered.set()
        with suppress(OSError, ValueError):
            real_lease.receive(1, _WAIT)

    class CloseAfterEffect:
        def __init__(self, real: socket.socket) -> None:
            self.real = real

        def close(self) -> None:
            calls.append(1)
            if len(calls) > 1:
                raise AssertionError("attempted to close uncertain descriptor twice")
            self.real.close()  # Actual OS close of the owned listener descriptor.
            raise primary  # The caller must retain the uncertainty as visible debt.

    try:
        listener.start_root_maintenance(SystemClock())
        owner = listener._maintenance_owner
        inode = path.stat().st_ino
        original_socket = listener._socket
        assert original_socket is not None
        original_fd = original_socket.fileno()
        client, accepted = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        policy = listener._admission.policy.peers[0]
        lease = listener._admission._reserve(accepted, policy, os.getpid())
        listener._handler = handler
        listener._spawn(lease)
        worker = listener._live[lease]
        assert entered.wait(_WAIT)
        listener._socket = CloseAfterEffect(original_socket)  # type: ignore[assignment]  # One test-owned fault after real close.

        with pytest.raises(ListenerRetirementError) as first:
            listener.stop()
        assert first.value.exceptions == (primary,)  # The original leaf object (identity).
        assert calls == [1]
        assert original_socket.fileno() == -1
        assert not worker.is_alive()
        assert lease.closed
        assert path.stat().st_ino == inode
        os.fstat(owner.lock)

        with pytest.raises(ListenerRetirementError) as second:
            listener.stop()
        assert second.value.exceptions == (primary,)  # The same retained leaf, never re-closed.
        assert calls == [1]
        assert original_fd >= 0
        assert path.stat().st_ino == inode
        os.fstat(owner.lock)
    finally:
        if lease is not None and not lease.closed:
            lease.shutdown()
        if worker is not None and worker.ident is not None:
            worker.join(_WAIT)
            assert not worker.is_alive()
        if client is not None:
            client.close()
        if lease is not None:
            if not lease.closed:
                lease.close()
        elif accepted is not None:
            accepted.close()
        if original_socket is not None:
            listener._socket = original_socket
        if not listener._stopping.is_set() and owner is not None:
            listener.stop()
        elif original_socket is not None and original_socket.fileno() >= 0:
            original_socket.close()
        # The artificial error was raised only after a known successful close.
        # Release this test's real maintenance owner only after both owners retired.
        if listener._thread is not None and listener._thread.ident is not None:
            listener._thread.join(_WAIT)
            assert not listener._thread.is_alive()
        if owner is not None:
            owner.close()
    assert not path.exists()
