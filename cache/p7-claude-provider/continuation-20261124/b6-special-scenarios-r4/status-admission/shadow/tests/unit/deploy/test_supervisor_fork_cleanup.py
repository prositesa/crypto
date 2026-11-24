"""Real own-child/FD mechanics; no Root, role or UID acceptance."""

from __future__ import annotations

# ruff: noqa: INP001 -- Existing standalone deployment test namespace.
import errno
import fcntl
import importlib.util
import os
import select
import signal
import sys
from contextlib import suppress
from typing import TYPE_CHECKING

import pytest
from deploy.router import supervisor as kernel
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from pathlib import Path


def opened_fds(owned: list[int]) -> set[int]:
    result = set()
    for fd in owned:
        try:
            os.fstat(fd)
        except OSError as error:
            if error.errno != errno.EBADF:
                raise
        else:
            result.add(fd)
    return result


@pytest.mark.parametrize("fault", ["healthy", "cleanup", "body-and-cleanup"])
def test_spawn_transfers_after_cleanup_or_retires_its_actual_child(  # noqa: C901, PLR0915 -- One real fork/FD observation and bounded fixture retirement lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    parent = os.getpid()
    assert signal.getsignal(signal.SIGCHLD) == signal.SIG_DFL
    owned: list[int] = []
    pipes: list[tuple[int, int]] = []
    pidfds: list[int] = []
    births: list[int] = []
    anchors: list[int] = []
    attempts: list[int] = []
    body = OSError(errno.EIO, "declared nonblocking I/O failure")
    cleanup = OSError(errno.EIO, "declared temporary close failure")
    fired = False
    real_pipe, real_open, real_dup = os.pipe2, os.open, fcntl.fcntl
    real_pidfd, real_fork = os.pidfd_open, os.fork
    real_close, real_blocking = os.close, os.set_blocking

    def pipe(flags: int) -> tuple[int, int]:
        pair = real_pipe(flags)
        if os.getpid() == parent:
            pipes.append(pair)
            owned.extend(pair)
        return pair

    def opened(path: str, flags: int) -> int:
        fd = real_open(path, flags)
        if os.getpid() == parent and path == "/dev/null":
            owned.append(fd)
        return fd

    def duplicate(fd: int, command: int, argument: int) -> int:
        result = real_dup(fd, command, argument)
        if os.getpid() == parent and command == fcntl.F_DUPFD_CLOEXEC:
            owned.append(result)
        return result

    def pidfd(pid: int, flags: int = 0) -> int:
        fd = real_pidfd(pid, flags)
        if os.getpid() == parent:
            owned.append(fd)
            pidfds.append(fd)
        return fd

    def fork() -> int:
        pid = real_fork()
        if pid > 0:
            births.append(pid)
            try:
                anchors.append(real_pidfd(pid, 0))
            except OSError:
                # This direct fork return is still our unreaped child; the
                # production caller has not received its numeric PID yet.
                with suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGKILL)
                with suppress(ChildProcessError):
                    os.waitpid(pid, 0)
                raise
        return pid

    def blocking(fd: int, value: bool) -> None:
        real_blocking(fd, value)
        if os.getpid() == parent and fault == "body-and-cleanup":
            raise body

    def close(fd: int) -> None:
        nonlocal fired
        ours = os.getpid() == parent and fd in owned
        if ours:
            attempts.append(fd)
        real_close(fd)
        if ours and fault != "healthy" and not fired:
            target = pipes[0][0 if fault == "body-and-cleanup" else 1]
            if fd == target:
                fired = True
                raise cleanup

    child: kernel.Child | None = None
    caught: OSError | None = None
    remaining: set[int] = set()
    unreaped = False
    ready = b""
    try:
        with monkeypatch.context() as patch:
            for name, operation in (
                ("pipe2", pipe),
                ("open", opened),
                ("pidfd_open", pidfd),
                ("fork", fork),
                ("set_blocking", blocking),
                ("close", close),
            ):
                patch.setattr(os, name, operation)
            patch.setattr(fcntl, "fcntl", duplicate)
            try:
                child = kernel._fork_exec(
                    (
                        sys.executable,
                        "-I",
                        "-B",
                        "-c",
                        "import os,signal; os.write(1,b'READY'); signal.pause()",
                    ),
                    tmp_path,
                    {},
                    None,
                    track_pidfd=True,
                )
            except OSError as error:
                caught = error
            remaining = opened_fds(owned)
            for anchor in anchors:
                try:
                    os.waitid(os.P_PIDFD, anchor, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                except ChildProcessError:
                    pass
                else:
                    unreaped = True
            if fault == "healthy" and pipes[0][0] in remaining:
                readable, _, _ = select.select(
                    [pipes[0][0]], [], [], FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                )
                if readable:
                    ready = os.read(pipes[0][0], 5)
    finally:
        # Only these recorded direct fork returns and real allocated FDs are ours.
        for anchor in anchors:
            with suppress(ProcessLookupError):
                signal.pidfd_send_signal(anchor, signal.SIGKILL)
            with suppress(ChildProcessError):
                os.waitid(os.P_PIDFD, anchor, os.WEXITED)
            real_close(anchor)
        for fd in owned:
            with suppress(OSError):
                real_close(fd)

    assert len(births) == 1
    if fault == "healthy":
        assert caught is None
        assert child is not None
        assert child.pid == births[0]
        assert child.log_fd == pipes[0][0]
        assert child.pid_fd == pidfds[0]
        assert remaining == {pipes[0][0], pidfds[0]}
        assert set(attempts) == set(owned) - remaining
        assert ready == b"READY"
    else:
        assert caught is (body if fault == "body-and-cleanup" else cleanup)
        assert not remaining
        assert not unreaped
        assert set(attempts) == set(owned)
        assert len(attempts) == len(owned)


def test_uncertain_actual_fd_holds_further_spawn_until_owner_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Isolate a permanent real-resource debt in its own subject module lifetime."""
    name = "test_fork_cleanup_debt_subject"
    spec = importlib.util.spec_from_file_location(name, kernel.__file__)
    assert spec is not None
    assert spec.loader is not None
    subject = importlib.util.module_from_spec(spec)
    sys.modules[name] = subject
    spec.loader.exec_module(subject)
    reader, writer = os.pipe2(os.O_CLOEXEC)
    actual_close = os.close
    failure = OSError(errno.EIO, "declared close did not prove FD retirement")
    child: kernel.Child | None = None

    def close(fd: int) -> None:
        if fd == writer:
            raise failure  # Real descriptor deliberately stays open.
        actual_close(fd)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "close", close)
            with pytest.raises(
                OSError, match="declared close did not prove FD retirement"
            ) as caught:
                subject._close_spawn_owned([writer, reader])
            assert caught.value is failure
            assert opened_fds([reader, writer]) == {writer}
            assert vars(failure)["spawn_cleanup_unconfirmed"] == (("fd", writer),)
        with pytest.raises(subject.SupervisorError, match="native spawn cleanup unconfirmed"):
            child = subject._fork_exec(
                (sys.executable, "-I", "-B", "-c", "pass"),
                tmp_path,
                {},
                None,
                track_pidfd=True,
            )
    finally:
        if child is not None and child.pid_fd is not None:
            with suppress(ProcessLookupError):
                signal.pidfd_send_signal(child.pid_fd, signal.SIGKILL)
            with suppress(ChildProcessError):
                os.waitid(os.P_PIDFD, child.pid_fd, os.WEXITED)
            actual_close(child.pid_fd)
            actual_close(child.log_fd)
        for fd in (reader, writer):
            with suppress(OSError):
                actual_close(fd)
        del sys.modules[name]
