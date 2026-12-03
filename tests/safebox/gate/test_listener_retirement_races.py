"""Real listener-thread and socket lifetimes with explicitly synthetic peer identity.

These component witnesses do not claim PA-2 kernel identity or native acceptance.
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
from trader_safebox.gate.server import (
    HANDSHAKE_SLOTS,
    Listener,
    ListenerRetirementError,
    ServerError,
)
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from trader_safebox.gate.admission import AcceptedConnection

_WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_UNCONFIRMED = (ServerError, "listener retirement unconfirmed")


def retirement_leaves(error: BaseException | None) -> list[tuple[type[BaseException], str]]:
    """The exact type and text of each original leaf a listener stop wrapped."""
    assert isinstance(error, ListenerRetirementError)
    return [(type(leaf), str(leaf)) for leaf in error.exceptions]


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
        assert retirement_leaves(results[0]) == [_UNCONFIRMED]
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


def test_stop_handles_worker_registered_before_its_real_start(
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
        # Exactly the unconfirmed leaf: never a RuntimeError of joining the unstarted worker.
        assert retirement_leaves(results[0]) == [_UNCONFIRMED]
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


def test_root_maintenance_retains_owner_while_worker_is_unretired(tmp_path: Path) -> None:
    from tests.safebox.test_unrestored_root_runtime import maintenance  # noqa: PLC0415 -- Existing real pathname owner fixture.

    path = tmp_path / "root.sock"
    listener = maintenance(path)
    entered, release = threading.Event(), threading.Event()

    def handler(_lease: AcceptedConnection) -> None:
        entered.set()
        assert release.wait(_WAIT)

    listener.start_root_maintenance(SystemClock())
    listener._handler = handler
    owner = listener._maintenance_owner
    original = path.stat()
    client, accepted = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    policy = listener._admission.policy.peers[0]
    lease = listener._admission._reserve(accepted, policy, os.getpid())
    worker: threading.Thread | None = None
    try:
        listener._spawn(lease)
        worker = listener._live[lease]
        assert entered.wait(_WAIT)
        with pytest.raises(ListenerRetirementError) as caught:
            listener.stop()
        assert retirement_leaves(caught.value) == [_UNCONFIRMED]
        assert path.stat().st_ino == original.st_ino
        os.fstat(owner.lock)
        assert worker.is_alive()
    finally:
        release.set()
        if worker is not None:
            join(worker)
        client.close()
        if not lease.closed:
            lease.close()
        listener.stop()
    assert not path.exists()


@pytest.mark.parametrize("kind", ["handshake", "worker"])
def test_failed_thread_start_retires_actual_socket_and_admission(
    monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    listener = new_listener(lambda _lease: None)
    client, accepted = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    policy = listener._admission.policy.peers[1120]
    lease = (
        None if kind == "handshake" else listener._admission._reserve(accepted, policy, os.getpid())
    )
    original_start = threading.Thread.start

    def fail_start(thread: threading.Thread) -> None:
        if thread.name in {"sbox-hello-attest.sock", "sbox-conn-attest.sock"}:
            raise OSError("public thread birth failure")
        original_start(thread)

    def start_owner() -> None:
        if lease is None:
            listener._handshake(accepted)
        else:
            listener._spawn(lease)

    monkeypatch.setattr(threading.Thread, "start", fail_start)
    try:
        with pytest.raises(OSError, match="public thread birth failure"):
            start_owner()
        assert accepted.fileno() == -1
        assert listener.connection_count == 0
        assert listener._live == {}
        assert listener._handshake_live == {}
        assert listener._starting == {}
        permits = 0
        try:
            for _ in range(HANDSHAKE_SLOTS):
                assert listener._handshakes.acquire(blocking=False)
                permits += 1
            assert not listener._handshakes.acquire(blocking=False)
        finally:
            for _ in range(permits):
                listener._handshakes.release()
    finally:
        client.close()
        if lease is not None and not lease.closed:
            lease.close()
        accepted.close()
        listener.stop()


def test_error_after_actual_worker_birth_keeps_owner_until_retirement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entered, release = threading.Event(), threading.Event()

    def handler(_lease: AcceptedConnection) -> None:
        entered.set()
        assert release.wait(_WAIT)

    listener = new_listener(handler)
    client, accepted = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    policy = listener._admission.policy.peers[1120]
    lease = listener._admission._reserve(accepted, policy, os.getpid())
    workers: list[threading.Thread] = []
    original_start = threading.Thread.start

    def fail_after_birth(thread: threading.Thread) -> None:
        original_start(thread)
        if thread.name == "sbox-conn-attest.sock":
            workers.append(thread)
            assert entered.wait(_WAIT)
            raise OSError("public partial worker start")

    monkeypatch.setattr(threading.Thread, "start", fail_after_birth)
    try:
        with pytest.raises(OSError, match="public partial worker start"):
            listener._spawn(lease)
        assert len(workers) == 1
        assert listener._live.get(lease) is workers[0]
        assert workers[0].is_alive()
        assert lease.stopped
    finally:
        release.set()
        if workers:
            join(workers[0])
        client.close()
        if not lease.closed:
            lease.close()
        listener.stop()
    assert listener.connection_count == 0


def _contains_failure(error: BaseException, target: BaseException) -> bool:
    if error is target:
        return True
    if isinstance(error, BaseExceptionGroup):
        return any(_contains_failure(item, target) for item in error.exceptions)
    return error.__cause__ is not None and _contains_failure(error.__cause__, target)


def test_maintenance_partial_accept_start_keeps_owner_until_worker_retires(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.safebox.test_unrestored_root_runtime import maintenance  # noqa: PLC0415 -- Existing Root owner fixture.

    path = tmp_path / "root.sock"
    listener = maintenance(path)
    entered, release = threading.Event(), threading.Event()
    client, accepted = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    worker: list[threading.Thread] = []
    leases: list[AcceptedConnection] = []
    primary = OSError("public partial maintenance start")
    original_start = threading.Thread.start

    def handler(_lease: AcceptedConnection) -> None:
        entered.set()
        assert release.wait(_WAIT)

    def fail_after_birth(thread: threading.Thread) -> None:
        original_start(thread)
        if thread.name != "sbox-maintenance-root":
            return
        listener._handler = handler
        policy = listener._admission.policy.peers[0]
        lease = listener._admission._reserve(accepted, policy, os.getpid())
        leases.append(lease)
        listener._spawn(lease)
        worker.append(listener._live[lease])
        assert entered.wait(_WAIT)
        raise primary

    monkeypatch.setattr(threading.Thread, "start", fail_after_birth)
    try:
        with pytest.raises((OSError, BaseExceptionGroup)) as caught:
            listener.start_root_maintenance(SystemClock())
        assert _contains_failure(caught.value, primary)
        assert len(worker) == 1
        assert worker[0].is_alive()
        assert path.is_socket()
        os.fstat(listener._maintenance_owner.lock)
    finally:
        release.set()
        if worker:
            join(worker[0])
        if listener._thread is not None and listener._thread.ident is not None:
            join(listener._thread)
        client.close()
        if leases:
            if not leases[0].closed:
                leases[0].close()
        else:
            accepted.close()
        listener.stop()
    assert not path.exists()


def test_maintenance_socket_close_failure_still_retires_its_worker(
    tmp_path: Path,
) -> None:
    from tests.safebox.test_unrestored_root_runtime import maintenance  # noqa: PLC0415 -- Existing Root owner fixture.

    path = tmp_path / "root.sock"
    listener = maintenance(path)
    listener.start_root_maintenance(SystemClock())
    entered = threading.Event()
    client, accepted = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    policy = listener._admission.policy.peers[0]
    lease = listener._admission._reserve(accepted, policy, os.getpid())
    original_socket = listener._socket
    assert original_socket is not None
    captured_socket = original_socket
    primary = OSError("public close uncertainty")

    def handler(real_lease: AcceptedConnection) -> None:
        entered.set()
        with suppress(OSError, ValueError):
            real_lease.receive(1, _WAIT)

    class CloseAfterEffect:
        def close(self) -> None:
            captured_socket.close()
            raise primary

    listener._handler = handler
    worker: threading.Thread | None = None
    try:
        listener._spawn(lease)
        worker = listener._live[lease]
        assert entered.wait(_WAIT)
        listener._socket = CloseAfterEffect()  # type: ignore[assignment]  # Only inject after the actual close syscall.
        with pytest.raises((OSError, BaseExceptionGroup)) as caught:
            listener.stop()
        assert _contains_failure(caught.value, primary)
        assert not worker.is_alive()
        assert lease.closed
        assert path.is_socket()
        os.fstat(listener._maintenance_owner.lock)
    finally:
        listener._socket = original_socket
        lease.shutdown()
        if worker is not None:
            join(worker)
        client.close()
        if not lease.closed:
            lease.close()
        if listener._listener_close_error is primary:
            with pytest.raises(ListenerRetirementError) as repeated:
                listener.stop()
            assert repeated.value.exceptions == (primary,)  # The same retained leaf (identity).
            # This fixture injected the error only after its real socket close.
            assert original_socket.fileno() == -1
            listener._maintenance_owner.close()
        else:
            listener.stop()
    assert not path.exists()


def test_concurrent_stops_keep_one_actual_maintenance_owner(tmp_path: Path) -> None:
    from tests.safebox.test_unrestored_root_runtime import maintenance  # noqa: PLC0415 -- Existing Root owner fixture.

    path = tmp_path / "root.sock"
    listener = maintenance(path)
    listener.start_root_maintenance(SystemClock())
    original_socket = listener._socket
    assert original_socket is not None
    captured_socket = original_socket
    entered, release, closed = threading.Event(), threading.Event(), threading.Event()
    client, accepted = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    policy = listener._admission.policy.peers[0]
    lease = listener._admission._reserve(accepted, policy, os.getpid())
    calls: list[int] = []
    first: list[BaseException | None] = []
    second: list[BaseException | None] = []

    def handler(_lease: AcceptedConnection) -> None:
        entered.set()
        assert release.wait(_WAIT)

    class ObservedClose:
        def close(self) -> None:
            calls.append(1)
            captured_socket.close()
            closed.set()

    listener._handler = handler
    worker: threading.Thread | None = None
    stoppers: list[threading.Thread] = []
    try:
        listener._spawn(lease)
        worker = listener._live[lease]
        assert entered.wait(_WAIT)
        listener._socket = ObservedClose()  # type: ignore[assignment]  # Real close with a test-owned observation.
        stoppers.append(stopping(listener, first))
        assert closed.wait(_WAIT)
        stoppers.append(stopping(listener, second))
        for thread in stoppers:
            join(thread)
        assert calls == [1]
        assert len(first) == len(second) == 1
        assert retirement_leaves(first[0]) == [_UNCONFIRMED]
        # The waiting stop re-raises the owner's retained retirement, or refuses at its own
        # deadline ("listener stop still running"); either way its one leaf is a ServerError.
        assert [kind for kind, _text in retirement_leaves(second[0])] == [ServerError]
        assert worker.is_alive()
        assert path.is_socket()
        os.fstat(listener._maintenance_owner.lock)
    finally:
        release.set()
        if worker is not None:
            join(worker)
        for thread in stoppers:
            join(thread)
        client.close()
        if not lease.closed:
            lease.close()
        listener._socket = original_socket
        listener.stop()
    assert not path.exists()
