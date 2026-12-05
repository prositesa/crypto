# ruff: noqa: INP001
"""Actual original children/FDs; no Ollama profile or native admission claim."""

from __future__ import annotations

import errno
import os
import signal
from contextlib import suppress
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

import pytest
from deploy.router import supervisor as kernel
from tests.unit.deploy.test_supervisor import runtime as _original_runtime

runtime = _original_runtime


def test_abort_pidfd_fault_retains_actual_reap_and_still_reaps_another_original_child(  # noqa: C901, PLR0915 -- One actual process/FD-fault lifetime, matching original native cleanup controls.
    runtime: kernel.Supervisor,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A closed-then-faulted FD is reused, proving no retry can close its new owner."""
    children: list[int] = []
    pidfds: list[int] = []
    real_close = os.close
    sentinel: int | None = None
    sentinel_identity: tuple[int, int] | None = None
    attempts = 0
    failure = OSError(errno.EIO, "actual pidfd close fault")
    try:
        for _ in range(2):
            pid = os.fork()
            if pid == 0:
                os._exit(0)
            children.append(pid)
            pidfds.append(os.pidfd_open(pid, 0))
        # Cleanup metadata only. Every PID/FD belongs to an actual original child;
        # no process identity, profile or successful native observation is invented.
        native = kernel._RuntimeGroup()
        native.descendants.update(zip(children, pidfds, strict=True))
        runtime.services["sshd"].installation_group = native
        first = pidfds[0]

        def close(descriptor: int) -> None:
            nonlocal sentinel, sentinel_identity, attempts
            if descriptor != first:
                real_close(descriptor)
                return
            attempts += 1
            if attempts != 1:
                raise AssertionError("uncertain pidfd number was retried")
            real_close(descriptor)
            fresh = os.open(tmp_path / "new-fd-owner", os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
            if fresh != first:
                os.dup2(fresh, first, inheritable=False)
                real_close(fresh)
            sentinel = first
            info = os.fstat(first)
            sentinel_identity = info.st_dev, info.st_ino
            raise failure

        with monkeypatch.context() as patch:
            patch.setattr(os, "close", close)
            with pytest.raises(OSError, match="actual pidfd close fault") as caught:
                runtime._abort()
            assert caught.value is failure
            assert set(native.reaped_statuses) == set(children)
            assert native.cleanup_error is failure
            debt = native.retiring_pidfds[children[0]]
            assert (debt.pid, debt.status, debt.descriptor) == (
                children[0],
                native.reaped_statuses[children[0]],
                first,
            )
            assert debt.attempted
            assert not debt.closed
            assert debt.error is failure
            assert not native.descendants
            runtime._ollama_consumed(children[0], native.reaped_statuses[children[0]])
            assert attempts == 1
            assert sentinel is not None
            info = os.fstat(sentinel)
            assert (info.st_dev, info.st_ino) == sentinel_identity
            for pid in children:
                with pytest.raises(ChildProcessError):
                    os.waitpid(pid, os.WNOHANG)
        pidfds.clear()  # Actual hook attempted/closed both; uncertain first is now sentinel.
    finally:
        # Native parenthood is rechecked before any emergency numeric cleanup.
        for pid in children:
            try:
                os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            except ChildProcessError:
                continue
            with suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        if sentinel is not None:
            real_close(sentinel)
        for descriptor in pidfds:
            if descriptor != sentinel:
                try:
                    real_close(descriptor)
                except OSError as error:
                    if error.errno != errno.EBADF:
                        raise
