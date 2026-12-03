# Existing deploy tests use namespace imports without a package initializer.
# ruff: noqa: INP001
"""Real start/pidfd and owned-child retirement controls, without IMAGE UID acceptance.

Only the privileged command/root-check boundary is adapted to the test user's
Python fixture. Supervisor.start, fork/exec, pidfd acquisition, signalling, waitpid
and runtime I/O cleanup remain real. No Child or pidfd is fabricated.
"""

from __future__ import annotations

import io
import os
import select
import signal
import socket
import sys
from contextlib import suppress
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from deploy.router import lab_sandbox as sandbox
from deploy.router import supervisor as sup
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path


_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_PROGRAM = (
    "import os,signal;"
    "signal.signal(signal.SIGTERM,signal.SIG_IGN);"
    "os.write(1,b'READY\\n');"
    "signal.pause()"
)


def _fixture_command(spec: sup.ServiceSpec) -> tuple[str, ...]:
    return spec.argv


def restrict_model() -> None:
    sandbox.apply_lab_sandbox(sandbox.LabSandboxPolicy(workload="MODEL_INFERENCE"))


def _finish_children(owner: sup.Supervisor) -> None:
    """Bounded actual cleanup also works when the negative control has no pidfd."""
    for row in owner.services.values():
        child = row.child
        if child is not None:
            descriptor = os.pidfd_open(child.pid)
            try:
                with suppress(ProcessLookupError):
                    os.kill(child.pid, signal.SIGKILL)
                assert select.select([descriptor], [], [], _WAIT_S)[0] == [descriptor]
            finally:
                os.close(descriptor)
    owner._reap(owner.clock.mono_ns())
    assert all(row.child is None and row.retiring_io is None for row in owner.services.values())
    assert all(not row.cleanup_unconfirmed for row in owner.services.values())


@pytest.fixture
def model_owner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[sup.Supervisor]:
    uid = os.geteuid()
    handles = []
    for name in ("run", "logs", "state", "heartbeat"):
        path = tmp_path / name
        path.mkdir(mode=0o700)
        handles.append(sup.SafeDirectory(path, uid))
    run, logs, state, heartbeat = handles
    keys = sup.KeyPayload(bytearray(b"synthetic-model-control\n"))
    argv = (sys.executable, "-I", "-c", _PROGRAM)
    owner = sup.Supervisor(
        tuple(sup.ServiceSpec(name, argv, tmp_path) for name in ("sshd", "core", "lab")),
        clock=sup.NativeClock(),
        keys=keys,
        run=run,
        logs=sup.LogSink(logs, keys, io.StringIO()),
        state=state,
        heartbeat=heartbeat,
        build_utc_ns=0,
        watchdog_poll_s=2,
    )
    # Privilege/IMAGE isolation is a separate control; exercise the real start
    # branch and its actual fork owner without requiring root for this fixture.
    monkeypatch.setattr(sup.ServiceSpec, "command", _fixture_command)
    monkeypatch.setattr(sup, "CORE_UID", uid)
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    input_read, input_write = os.pipe2(os.O_CLOEXEC)
    output_read, output_write = os.pipe2(os.O_CLOEXEC)
    descriptors = (input_read, input_write, output_read, output_write)
    row = owner.services["lab"]
    row.spec = replace(
        row.spec, model_io_fds=(input_read, output_write), lab_sandbox=restrict_model
    )
    try:
        yield owner
    finally:
        try:
            owner._source_migration = None
            owner._model_channel = None
            _finish_children(owner)
            owner.close()
        finally:
            for descriptor in descriptors:
                os.close(descriptor)
            for directory in handles:
                directory.close()


def _start(owner: sup.Supervisor, name: sup._Name) -> sup.Child:
    row = owner.services[name]
    owner.start(row, owner.clock.mono_ns())
    child = row.child
    assert child is not None
    assert select.select([child.log_fd], [], [], _WAIT_S)[0] == [child.log_fd]
    assert os.read(child.log_fd, sup.READ_BYTES) == b"READY\n"
    return child


@pytest.mark.parametrize("name", ["core", "lab", "sshd"])
def test_production_start_retains_only_required_actual_pidfds(
    model_owner: sup.Supervisor, name: sup._Name
) -> None:
    child = _start(model_owner, name)
    if name == "sshd":
        assert child.pid_fd is None
    else:
        assert child.pid_fd is not None
        assert not os.get_inheritable(child.pid_fd)
        assert sup._ModelChannel._alive(child)
        os.kill(child.pid, signal.SIGKILL)
        assert select.select([child.pid_fd], [], [], _WAIT_S)[0] == [child.pid_fd]
        assert not sup._ModelChannel._alive(child)
    model_owner._reap(model_owner.clock.mono_ns())


@pytest.mark.parametrize("reason", ["stop", "source-migration"])
def test_active_lab_retirement_during_quiescence_does_not_request_restart(
    model_owner: sup.Supervisor, reason: str
) -> None:
    core = _start(model_owner, "core")
    lab = _start(model_owner, "lab")
    assert core.pid_fd is not None
    assert lab.pid_fd is not None
    now = model_owner.clock.mono_ns()
    cleanup_deadline = now + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    connection, peer = socket.socketpair()
    with connection, peer:
        # The transport endpoint/peer-auth controls are separate. These are the
        # actual owned children returned by the production start branch above.
        channel = sup._ModelChannel.__new__(sup._ModelChannel)
        channel.owner = model_owner
        session = sup._ModelSession(channel, connection, core, 1, cleanup_deadline)
        session.child = lab
        session.deadline = cleanup_deadline
        session.cleanup_deadline = cleanup_deadline
        session.opening = False
        channel.session = session
        model_owner._model_channel = channel
        if reason == "stop":
            model_owner.stop(now)
            model_owner.tick()
        else:
            # Only the real latch is relevant to this branch; native source
            # migration custody/receipts are exercised by their existing suite.
            migration = sup._SourceMigration.__new__(sup._SourceMigration)
            migration.latched = True
            model_owner._source_migration = migration
            channel.tick(now)
        row = model_owner.services["lab"]
        assert session.retiring
        assert row.child is lab
        assert sup._ModelChannel._alive(lab)
        assert row.kill_at is not None
        assert row.kill_at <= cleanup_deadline
        assert "lab" not in model_owner._requested_restarts
        assert not session.finishing
        assert not session.outgoing
        peer.setblocking(False)  # noqa: FBT003 -- Native socket API.
        with pytest.raises(BlockingIOError):
            peer.recv(1)
        # A stop skips ordinary restart scheduling, but must still enforce the
        # accepted cleanup deadline against this exact child before any ACK.
        channel.tick(cleanup_deadline)
        assert select.select([lab.pid_fd], [], [], _WAIT_S)[0] == [lab.pid_fd]
        assert row.child is lab
        assert not session.finishing
        assert not session.outgoing
