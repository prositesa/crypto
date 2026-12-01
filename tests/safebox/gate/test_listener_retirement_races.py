"""Real listener-thread and socket lifetimes with explicitly synthetic peer identity.

These component witnesses do not claim PA-2 kernel identity or native acceptance.
"""

from __future__ import annotations

import os
import socket
import threading
from contextlib import suppress
from typing import TYPE_CHECKING

from tests.safebox.gate.fakes import Events
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox.gate.server import Listener, ServerError
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Callable

    import pytest

    from trader_safebox.gate.admission import AcceptedConnection

_WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def join(thread: threading.Thread) -> None:
    thread.join(_WAIT)
    assert not thread.is_alive()


def stopping(listener: Listener, result: list[BaseException | None]) -> threading.Thread:
    def run() -> None:
        try:
            listener.stop()
        except BaseException as error:  # noqa: BLE001 -- Return the real owner error to the witness.
            result.append(error)
        else:
            result.append(None)

    thread = threading.Thread(target=run, name="listener-test-stop")
    thread.start()
    return thread


def new_listener(handler: Callable[[AcceptedConnection], None]) -> Listener:
    return Listener(
        "attest.sock",
        "\0listener-retirement-component",
        handler=handler,
        events=Events(),
        clock=SystemClock(),
    )


def test_stop_cannot_report_clean_while_a_handshake_can_still_spawn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entered, release, handled = threading.Event(), threading.Event(), threading.Event()
    leases: list[AcceptedConnection] = []
    handshakes: list[threading.Thread] = []
    results: list[BaseException | None] = []
    listener = new_listener(lambda _lease: handled.set())
    client, accepted = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    policy = listener._admission.policy.peers[1120]
    original_start = threading.Thread.start

    def accept(raw: socket.socket) -> AcceptedConnection:
        entered.set()
        assert release.wait(_WAIT)
        lease = listener._admission._reserve(raw, policy, os.getpid())
        leases.append(lease)
        return lease

    def track_start(thread: threading.Thread) -> None:
        if thread.name == "sbox-hello-attest.sock":
            handshakes.append(thread)
        original_start(thread)

    monkeypatch.setattr(listener._admission, "accept", accept)
    monkeypatch.setattr(threading.Thread, "start", track_start)
    stopper: threading.Thread | None = None
    try:
        listener._handshake(accepted)
        assert entered.wait(_WAIT)
        assert len(handshakes) == 1
        assert handshakes[0].is_alive()
        stopper = stopping(listener, results)
        join(stopper)
        assert len(results) == 1
        assert isinstance(results[0], ServerError)
        assert handshakes[0].is_alive()
    finally:
        release.set()
        if handshakes:
            join(handshakes[0])
        if stopper is not None:
            join(stopper)
        client.close()
        if leases:
            if not leases[0].closed:
                leases[0].close()
        else:
            accepted.close()
        with suppress(ServerError):
            listener.stop()
    assert not handled.is_set()
    assert listener.connection_count == 0


def test_stop_handles_worker_registered_before_its_real_start(  # noqa: PLR0915 -- Own both real worker/start lifetimes.
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entered, release, handled = threading.Event(), threading.Event(), threading.Event()
    results: list[BaseException | None] = []
    spawn_errors: list[BaseException] = []
    listener = new_listener(lambda _lease: handled.set())
    client, accepted = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    policy = listener._admission.policy.peers[1120]
    lease = listener._admission._reserve(accepted, policy, os.getpid())
    original_start = threading.Thread.start
    workers: list[threading.Thread] = []

    def delayed_start(thread: threading.Thread) -> None:
        if thread.name == "sbox-conn-attest.sock":
            workers.append(thread)
            entered.set()
            assert release.wait(_WAIT)
        original_start(thread)

    def spawn() -> None:
        try:
            listener._spawn(lease)
        except BaseException as error:  # noqa: BLE001 -- Preserve the real spawn failure for the witness.
            spawn_errors.append(error)

    monkeypatch.setattr(threading.Thread, "start", delayed_start)
    spawner = threading.Thread(target=spawn, name="listener-test-spawn")
    stopper: threading.Thread | None = None
    try:
        spawner.start()
        assert entered.wait(_WAIT)
        assert len(workers) == 1
        assert listener._live.get(lease) is workers[0]
        assert workers[0].ident is None
        stopper = stopping(listener, results)
        join(stopper)
        assert len(results) == 1
        assert isinstance(results[0], ServerError)
        assert not isinstance(results[0], RuntimeError)
    finally:
        release.set()
        if spawner.ident is not None:
            join(spawner)
        if workers and workers[0].ident is not None:
            join(workers[0])
        if stopper is not None:
            join(stopper)
        client.close()
        if not lease.closed:
            lease.close()
        with suppress(ServerError):
            listener.stop()
    assert spawn_errors == []
    assert not handled.is_set()
    assert listener.connection_count == 0
