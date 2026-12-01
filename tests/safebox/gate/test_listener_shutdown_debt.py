"""Real listener shutdown debt; socketpair roles below are declared synthetic UID DATA.

The real native peer/PA-2 admission and installed deployment remain separate evidence.
"""

from __future__ import annotations

import os
import socket
import threading
from contextlib import suppress
from typing import TYPE_CHECKING

import pytest

from tests.safebox.gate.fakes import Events
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox.gate.admission import AcceptedConnection
from trader_safebox.gate.server import Listener
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from pathlib import Path

_WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def contains(error: BaseException, target: BaseException) -> bool:
    if error is target:
        return True
    if isinstance(error, BaseExceptionGroup):
        return any(contains(item, target) for item in error.exceptions)
    return error.__cause__ is not None and contains(error.__cause__, target)


def test_first_shutdown_error_does_not_skip_second_live_lease(  # noqa: C901, PLR0915 -- Own both native socketpairs and every partial-start cleanup.
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ready: dict[AcceptedConnection, threading.Event] = {}

    def handler(lease: AcceptedConnection) -> None:
        ready[lease].set()
        with suppress(OSError, ValueError):
            lease.receive(1, _WAIT)

    listener = Listener(
        "attest.sock",
        "\0listener-shutdown-debt",
        handler=handler,
        events=Events(),
        clock=SystemClock(),
    )
    policy = listener._admission.policy.peers[1120]
    pairs: list[tuple[socket.socket, AcceptedConnection, threading.Thread]] = []
    owned: list[tuple[socket.socket, AcceptedConnection]] = []
    original = AcceptedConnection.shutdown
    primary = OSError("public first shutdown debt")
    second_shutdown = threading.Event()
    try:
        for _ in range(2):
            client, server = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                lease = listener._admission._reserve(server, policy, os.getpid())
            except BaseException:
                client.close()
                server.close()
                raise
            owned.append((client, lease))
            ready[lease] = threading.Event()
            listener._spawn(lease)
            pairs.append((client, lease, listener._live[lease]))
        for _client, lease, _thread in pairs:
            assert ready[lease].wait(_WAIT)
        first, second = pairs[0][1], pairs[1][1]

        def injected(lease: AcceptedConnection) -> None:
            original(lease)  # The actual socket shutdown happens before the reported error.
            if lease is first:
                raise primary
            if lease is second:
                second_shutdown.set()

        monkeypatch.setattr(AcceptedConnection, "shutdown", injected)
        with pytest.raises((OSError, BaseExceptionGroup)) as caught:
            listener.stop()
        assert contains(caught.value, primary)
        assert second_shutdown.is_set()
        for _client, lease, worker in pairs:
            assert not worker.is_alive()
            assert lease.closed
        assert listener.connection_count == 0
    finally:
        monkeypatch.setattr(AcceptedConnection, "shutdown", original)
        for _client, lease in owned:
            original(lease)
        for client, lease in owned:
            found_worker = next((item[2] for item in pairs if item[1] is lease), None)
            if found_worker is None:
                found_worker = listener._live.get(lease)
            if found_worker is not None and found_worker.ident is not None:
                found_worker.join(_WAIT)
                assert not found_worker.is_alive()
            client.close()
            if not lease.closed:
                lease.close()
        listener.stop()


def test_maintenance_keeps_its_owner_when_shutdown_reports_debt(  # noqa: PLR0915 -- Own root listener and socketpair on every path.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.safebox.test_unrestored_root_runtime import maintenance  # noqa: PLC0415 -- Existing owned root.sock fixture.

    path = tmp_path / "root.sock"
    listener = maintenance(path)
    listener.start_root_maintenance(SystemClock())
    original = AcceptedConnection.shutdown
    primary = OSError("public maintenance shutdown debt")
    entered = threading.Event()
    client: socket.socket | None = None
    accepted: socket.socket | None = None
    lease: AcceptedConnection | None = None
    worker: threading.Thread | None = None

    def handler(real_lease: AcceptedConnection) -> None:
        entered.set()
        with suppress(OSError, ValueError):
            real_lease.receive(1, _WAIT)

    def injected(real_lease: AcceptedConnection) -> None:
        original(real_lease)
        if real_lease is lease:
            raise primary

    try:
        owner = listener._maintenance_owner
        inode = path.stat().st_ino
        client, accepted = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        policy = listener._admission.policy.peers[0]
        lease = listener._admission._reserve(accepted, policy, os.getpid())
        listener._handler = handler
        listener._spawn(lease)
        worker = listener._live[lease]
        assert entered.wait(_WAIT)
        monkeypatch.setattr(AcceptedConnection, "shutdown", injected)
        with pytest.raises((OSError, BaseExceptionGroup)) as caught:
            listener.stop()
        assert contains(caught.value, primary)
        assert not worker.is_alive()
        assert lease.closed
        assert path.stat().st_ino == inode
        os.fstat(owner.lock)
    finally:
        monkeypatch.setattr(AcceptedConnection, "shutdown", original)
        if lease is not None:
            original(lease)
            if worker is None:
                worker = listener._live.get(lease)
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
        listener.stop()
    assert not path.exists()
