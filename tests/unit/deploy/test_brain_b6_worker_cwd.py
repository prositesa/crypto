# ruff: noqa: INP001
"""Actual inaccessible-cwd regression at an ordinary UID1000 worker boundary.

The drop adapter retains UID1000 and makes its own inherited cwd unreadable.
The original worker and original process guard run, then an intentional stop
prevents any privileged role/audit body. This never supplies a native Root ACK.
"""

import errno
import json
import os
import select
import signal
import socket
import sys
from contextlib import ExitStack
from pathlib import Path
from types import ModuleType

import pytest
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.test_wire import call_request
from tests.unit.deploy import test_brain_spawn_helper as fixture
from tests.unit.deploy.brain_special_status import special_fixture

from trader_harness.supervisor.startup import guard_process
from trader_safebox.attestd.spawn_profile import load_profiles

UID = 1000
PUBLIC_TOKEN = "B6_PUBLIC_UNIT_CWD_DENIED_NOT_PRIVATE_TEXT"
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC


class OrdinaryCwdBoundaryReachedError(RuntimeError):
    """Intentional nonzero unit stop before privileged role/audit construction."""


def _observe(  # noqa: PLR0915 -- One actual own fork/session/FD/private-log/reap lifetime.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    role: str,
    *,
    deny_reset: bool = False,
) -> None:
    assert os.getresuid() == os.getresgid() == (UID, UID, UID)
    before = fixture._fd_set()
    private = tmp_path / "private-cwd"
    private.mkdir(mode=0o700)
    expected = special_fixture("S16")
    assert expected.model is not None
    profiles = load_profiles(
        (Path(__file__).parents[3] / "src/trader_safebox/attestd/data/deciders.toml").read_bytes()
    )
    real_chdir = os.chdir
    original_guard = guard_process
    pid = pidfd = -1
    reaped = False
    with ExitStack() as owned:
        log = owned.enter_context((tmp_path / "worker.log").open("x+b", buffering=0))
        os.fchmod(log.fileno(), 0o600)
        incoming_fd, outgoing_fd = os.pipe2(os.O_CLOEXEC)
        incoming = owned.enter_context(os.fdopen(incoming_fd, "rb", buffering=0))
        outgoing = owned.enter_context(os.fdopen(outgoing_fd, "wb", buffering=0))
        go_read, go_write = os.pipe2(os.O_CLOEXEC)
        proceed = owned.enter_context(os.fdopen(go_read, "rb", buffering=0))
        owned.enter_context(os.fdopen(go_write, "wb", buffering=0))
        finish_read, finish_write = os.pipe2(os.O_CLOEXEC)
        finish = owned.enter_context(os.fdopen(finish_read, "rb", buffering=0))
        owned.enter_context(os.fdopen(finish_write, "wb", buffering=0))
        listener = owned.enter_context(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
        case = fixture.AdmissionCase(
            call_request(model_id=expected.model), profiles, tmp_path, expected, log_fd=log.fileno()
        )

        def ordinary_drop(_role: str, parent: int) -> None:
            assert os.getresuid() == os.getresgid() == (UID, UID, UID)
            assert os.getppid() == parent
            os.setsid()
            real_chdir(private)
            private.chmod(0)
            with pytest.raises(PermissionError) as denied:
                os.open(".", DIRECTORY)
            assert denied.value.errno == errno.EACCES
            assert os.write(outgoing_fd, b"E") == 1

        def guard_probe() -> None:
            original_guard()
            descriptor = os.open(".", DIRECTORY)
            try:
                held, root = os.fstat(descriptor), Path("/").stat()
                assert (held.st_dev, held.st_ino) == (root.st_dev, root.st_ino)
            finally:
                os.close(descriptor)
            assert os.getresuid() == os.getresgid() == (UID, UID, UID)
            assert os.write(outgoing_fd, b"S") == 1
            raise OrdinaryCwdBoundaryReachedError

        def refuse_reset(path: str | Path) -> None:
            if path == "/":
                raise PermissionError(errno.EACCES, PUBLIC_TOKEN)
            real_chdir(path)

        custody = ModuleType("b6_ordinary_cwd_drop_adapter")
        custody.__dict__["_b6_worker_drop"] = ordinary_drop
        monkeypatch.setitem(sys.modules, "_governed_installed_role_control", custody)
        monkeypatch.setattr(fixture, "guard_process", guard_probe)
        try:
            pid = os.fork()
            if pid == 0:
                if deny_reset:
                    monkeypatch.setattr(os, "chdir", refuse_reset)
                fixture._b6_worker_child(
                    role,
                    case,
                    listener,
                    outgoing_fd,
                    proceed.fileno(),
                    finish.fileno(),
                    os.getppid(),
                )
                os._exit(125)
            outgoing.close()
            pidfd = os.pidfd_open(pid, 0)
            owned.callback(os.close, pidfd)
            assert select.select([pidfd], [], [], FUNCTIONAL_JOURNAL_WAIT_MS / 1000)[0] == [pidfd]
            found, status = os.waitpid(pid, os.WNOHANG)
            assert found == pid
            reaped = True
            assert os.waitstatus_to_exitcode(status) == 1  # Intentional stop; never Root success.
            assert os.read(incoming.fileno(), 64) == (b"E" if deny_reset else b"ES")
            assert private.stat().st_mode & 0o777 == 0
            fixture._b6_emit_worker_failures(log.fileno(), role, status)
            output = capfd.readouterr()
            assert PUBLIC_TOKEN not in output.out + output.err
            lines = [
                line for line in output.out.splitlines() if line.startswith("B6-WORKER-DIAGNOSTIC ")
            ]
            assert len(lines) == 1
            report = json.loads(lines[0].split(" ", 1)[1])
            assert report["wait_status"] == status
            assert report["role"] == role
            assert len(report["errors"]) == 1
            failure = report["errors"][0]
            assert failure["exception"] == (
                "PermissionError" if deny_reset else "OrdinaryCwdBoundaryReachedError"
            )
            if deny_reset:
                assert failure["errno"] == errno.EACCES
                assert failure["frames"][-1]["function"] == "refuse_reset"
        finally:
            if pid > 0 and not reaped:
                if pidfd >= 0:
                    signal.pidfd_send_signal(pidfd, signal.SIGKILL)
                else:
                    os.kill(pid, signal.SIGKILL)
                    pidfd = os.pidfd_open(pid, 0)
                    owned.callback(os.close, pidfd)
                assert select.select([pidfd], [], [], FUNCTIONAL_JOURNAL_WAIT_MS / 1000)[0] == [
                    pidfd
                ]
                assert os.waitpid(pid, os.WNOHANG)[0] == pid
            private.chmod(0o700)
    assert fixture._fd_set() == before


@pytest.mark.parametrize("role", ["attestd", "runner"])
def test_actual_worker_leaves_unreadable_cwd_before_original_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str], role: str
) -> None:
    _observe(tmp_path, monkeypatch, capfd, role)


def test_refused_cwd_reset_stays_nonzero_before_guard_or_audit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    _observe(tmp_path, monkeypatch, capfd, "attestd", deny_reset=True)
