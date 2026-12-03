"""The original stop deadline applies to both actual owned listener workers."""

from __future__ import annotations

import os
import socket
import threading
from contextlib import suppress
from typing import TYPE_CHECKING

from tests.safebox.gate.fakes import Events
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox.gate.server import Listener, ListenerRetirementError, ServerError
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    import pytest

    from trader_safebox.gate.admission import AcceptedConnection

_WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_NS = 1_000_000_000


def test_second_actual_worker_does_not_renew_original_stop_deadline(  # noqa: C901, PLR0915 -- Own both real workers and all fixture cleanup.
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = SystemClock()
    release = threading.Event()
    ready: dict[AcceptedConnection, threading.Event] = {}
    workers: list[threading.Thread] = []
    owned: list[tuple[socket.socket, AcceptedConnection]] = []
    deadline: list[int] = []
    second_timeouts: list[float | None] = []
    stop_errors: list[BaseException] = []

    def handler(lease: AcceptedConnection) -> None:
        ready[lease].set()
        assert release.wait(_WAIT)

    listener = Listener(
        "attest.sock", "\0deadline-component", handler=handler, events=Events(), clock=clock
    )
    original_stop_threads = listener._stop_threads
    original_join = threading.Thread.join

    def capture_deadline(end: int) -> None:
        deadline.append(end)
        original_stop_threads(end)

    def observe_join(thread: threading.Thread, timeout: float | None = None) -> None:
        if len(workers) == 2 and thread is workers[0]:
            original_join(thread, timeout)
            # Synchronize with the actual original deadline; never extend it.
            remaining = max(0, deadline[0] - clock.monotonic_ns()) / _NS
            threading.Event().wait(remaining)
        elif len(workers) == 2 and thread is workers[1]:
            second_timeouts.append(timeout)
            original_join(thread, timeout)
        else:
            original_join(thread, timeout)

    def stop() -> None:
        try:
            listener.stop()
        except BaseException as error:  # noqa: BLE001 -- Preserve the actual stop outcome for the witness.
            stop_errors.append(error)

    stopper: threading.Thread | None = None
    policy = listener._admission.policy.peers[1120]  # Explicit synthetic peer DATA.
    try:
        for _ in range(2):
            client, raw = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                lease = listener._admission._reserve(raw, policy, os.getpid())
            except BaseException:
                client.close()
                raw.close()
                raise
            owned.append((client, lease))
            ready[lease] = threading.Event()
            listener._spawn(lease)
            workers.append(listener._live[lease])
        assert all(ready[lease].wait(_WAIT) for _, lease in owned)
        monkeypatch.setattr(listener, "_stop_threads", capture_deadline)
        monkeypatch.setattr(threading.Thread, "join", observe_join)
        stopper = threading.Thread(target=stop, name="listener-deadline-stop")
        stopper.start()
        stopper.join(_WAIT)
        assert not stopper.is_alive()
        assert len(stop_errors) == 1
        retirement = stop_errors[0]
        assert isinstance(retirement, ListenerRetirementError)
        # The original leaf: both live workers outlived the one original deadline.
        assert [(type(leaf), str(leaf)) for leaf in retirement.exceptions] == [
            (ServerError, "listener retirement unconfirmed")
        ]
        assert len(deadline) == 1
        assert second_timeouts == [0.0]
        assert all(worker.is_alive() for worker in workers)
    finally:
        release.set()
        monkeypatch.setattr(threading.Thread, "join", original_join)
        for worker in workers:
            worker.join(_WAIT)
            assert not worker.is_alive()
        if stopper is not None and stopper.ident is not None:
            stopper.join(_WAIT)
            assert not stopper.is_alive()
        for client, lease in owned:
            client.close()
            if not lease.closed:
                lease.close()
        with suppress(ServerError):
            listener.stop()
