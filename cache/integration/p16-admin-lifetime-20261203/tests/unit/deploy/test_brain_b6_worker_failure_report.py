# ruff: noqa: INP001
"""Real fork/private-log failure reporting, without a Root role or authority fixture.

The controlled worker raises actual OSError with only public synthetic tokens.
The original child entry owns exit/report/log behavior; no parser result or
Root acknowledgement is fabricated. Production UID/drop behavior is not run.
"""

import errno
import json
import os
import select
import signal
import socket
from contextlib import ExitStack
from pathlib import Path

import pytest
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.test_wire import call_request
from tests.unit.deploy import test_brain_spawn_helper as fixture
from tests.unit.deploy.brain_special_status import special_fixture

from trader_safebox.attestd.spawn_profile import load_profiles

PUBLIC_TOKEN = "P7_PUBLIC_SYNTHETIC_NOT_A_SECRET_FAILURE_MESSAGE"


@pytest.mark.parametrize("stage", ["pre_try", "closed_report"])
def test_real_fork_failure_is_reported_after_reap_without_private_text(  # noqa: PLR0915 -- One owned fork/FD/reap/report lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str], stage: str
) -> None:
    expected = special_fixture("S16")
    assert expected.model is not None
    table = load_profiles(
        (Path(__file__).parents[3] / "src/trader_safebox/attestd/data/deciders.toml").read_bytes()
    )
    pid = -1
    pidfd = -1
    reaped = False
    with ExitStack() as owned:
        descriptor = os.open(
            tmp_path / "worker.log", os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600
        )
        log = owned.enter_context(os.fdopen(descriptor, "r+b", buffering=0))
        log.write(("unrelated private log line " + PUBLIC_TOKEN + "\n").encode("ascii"))
        case = fixture.AdmissionCase(
            call_request(model_id=expected.model), table, tmp_path, expected, log_fd=log.fileno()
        )
        listener = owned.enter_context(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
        reader, writer = os.pipe2(os.O_CLOEXEC)
        incoming = owned.enter_context(os.fdopen(reader, "rb", buffering=0))
        outgoing = owned.enter_context(os.fdopen(writer, "wb", buffering=0))

        def fail_worker(
            _role: str,
            _case: fixture.AdmissionCase,
            _listener: socket.socket,
            report: int,
            _proceed: int,
            _finish: int,
            _parent: int,
        ) -> None:
            if stage == "closed_report":
                os.dup2(log.fileno(), 2)
                os.close(log.fileno())
                os.close(report)
            raise PermissionError(errno.EACCES, PUBLIC_TOKEN, PUBLIC_TOKEN)

        monkeypatch.setattr(fixture, "_b6_worker", fail_worker)
        try:
            pid = os.fork()
            if pid == 0:
                os.close(incoming.fileno())
                os.setsid()
                fixture._b6_worker_child(
                    "runner", case, listener, outgoing.fileno(), -1, -1, os.getppid()
                )
                os._exit(125)
            outgoing.close()
            pidfd = os.pidfd_open(pid, 0)
            owned.callback(os.close, pidfd)
            ready = select.select(
                [incoming.fileno(), pidfd], [], [], FUNCTIONAL_JOURNAL_WAIT_MS / 1000
            )[0]
            assert incoming.fileno() in ready
            assert os.read(incoming.fileno(), 1) == b""
            assert select.select([pidfd], [], [], FUNCTIONAL_JOURNAL_WAIT_MS / 1000)[0] == [pidfd]
            found, status = os.waitpid(pid, os.WNOHANG)
            assert found == pid
            reaped = True
            assert os.waitstatus_to_exitcode(status) == 1
            fixture._b6_emit_worker_failures(log.fileno(), "runner", status)
            output = capfd.readouterr()
            assert PUBLIC_TOKEN not in output.out + output.err
            lines = [
                line for line in output.out.splitlines() if line.startswith("B6-WORKER-DIAGNOSTIC ")
            ]
            assert len(lines) == 1
            report = json.loads(lines[0].split(" ", 1)[1])
            assert report["role"] == "runner"
            assert report["wait_status"] == status
            assert len(report["errors"]) == 1
            failure = report["errors"][0]
            assert failure["exception"] == "PermissionError"
            assert failure["errno"] == errno.EACCES
            assert failure["frames"][-1]["function"] == "fail_worker"
            assert failure["frames"][-1]["file"] == Path(__file__).name
            assert set(failure) == {"role", "exception", "errno", "frames", "truncated"}
            assert PUBLIC_TOKEN.encode("ascii") in os.pread(log.fileno(), 8192, 0)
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
                found, _status = os.waitpid(pid, os.WNOHANG)
                assert found == pid
