# Existing deploy controls use the original standalone namespace.
# ruff: noqa: INP001
"""Actual original-child hook/NNP/filter/exec controls; no UID/IMAGE admission claim.

The existing fixture adapts only the privileged command/root boundary. All
Supervisor.start, fork, four borrowed FDs, pidfd, syscalls, exec and reap are real.
"""

from __future__ import annotations

import ctypes
import errno
import json
import os
import select
import sys
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from deploy.router import lab_sandbox as sandbox
from deploy.router import supervisor as sup
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.deploy.test_lab_job_fds import (
    JobIo,
    limits,
    line,
    restrict_job,
)
from tests.unit.deploy.test_lab_job_fds import job_io as job_io  # noqa: PLC0414 -- Original actual-FD fixture.
from tests.unit.deploy.test_model_worker_supervisor import model_owner as model_owner  # noqa: PLC0414 -- The original real-child fixture.

if TYPE_CHECKING:
    from pathlib import Path

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
AFTER_EXEC = r"""
import ctypes,errno,json,os,socket
libc=ctypes.CDLL(None,use_errno=True)
libc.prctl.restype=ctypes.c_int
assert libc.prctl(ctypes.c_int(39),ctypes.c_ulong(0),ctypes.c_ulong(0),
                  ctypes.c_ulong(0),ctypes.c_ulong(0)) == 1
assert os.read(8,128) == b'original-job'
assert os.read(9,128) == b'original-recipe'
denied=0
for family in (socket.AF_INET,socket.AF_INET6):
    try:
        item=socket.socket(family,socket.SOCK_STREAM)
    except OSError as error:
        assert error.errno == errno.EPERM
        denied+=1
    else:
        item.close()
        raise AssertionError('new network socket permitted')
try:
    pair=socket.socketpair()
except OSError as error:
    assert error.errno == errno.EPERM
    denied+=1
else:
    for item in pair:item.close()
    raise AssertionError('new AF_UNIX socketpair permitted')
a,b=os.fstat(2),os.fstat(11)
assert (a.st_dev,a.st_ino)==(b.st_dev,b.st_ino)
os.write(10,(json.dumps({'actual_nnp':True,'denied':denied,'inherited_io':True})+'\n').encode())
os.write(2,b'ACTUAL_SANDBOX_STDERR\n')
"""
MODEL_EXEC = r"""
import ctypes,errno,fcntl,os,socket,stat
libc=ctypes.CDLL(None,use_errno=True)
libc.prctl.restype=ctypes.c_int
assert libc.prctl(ctypes.c_int(39),ctypes.c_ulong(0),ctypes.c_ulong(0),
                  ctypes.c_ulong(0),ctypes.c_ulong(0)) == 1
for fd,direction in ((8,os.O_RDONLY),(9,os.O_WRONLY)):
    assert stat.S_ISFIFO(os.fstat(fd).st_mode)
    assert fcntl.fcntl(fd,fcntl.F_GETFL)&os.O_ACCMODE == direction
for family in (socket.AF_INET,socket.AF_INET6,socket.AF_UNIX):
    try: item=socket.socket(family,socket.SOCK_STREAM)
    except OSError as error: assert error.errno == errno.EPERM
    else: item.close();raise AssertionError('socket permitted')
try: pair=socket.socketpair()
except OSError as error: assert error.errno == errno.EPERM
else:
    for item in pair:item.close()
    raise AssertionError('socketpair permitted')
os.write(1,b'MODEL_NNP_AND_NONET_OK\n')
"""


def deny_install_then_apply() -> None:
    """A real prior child filter refuses the actual production install syscall."""
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl.restype = ctypes.c_int
    number = sandbox._native_abi().seccomp
    instructions = (sandbox._SockFilter * 4)(
        sandbox._SockFilter(0x20, 0, 0, 0),
        sandbox._SockFilter(0x15, 0, 1, number),
        sandbox._SockFilter(0x06, 0, 0, 0x00050000 | errno.EACCES),
        sandbox._SockFilter(0x06, 0, 0, 0x7FFF0000),
    )
    program = sandbox._SockFprog(len(instructions), instructions)
    assert (
        libc.prctl(
            ctypes.c_int(22),
            ctypes.c_ulong(2),
            ctypes.byref(program),
            ctypes.c_ulong(0),
            ctypes.c_ulong(0),
        )
        == 0
    )
    restrict_job()


def terminal(owner: sup.Supervisor, child: sup.Child) -> int:
    assert child.pid_fd is not None
    assert select.select([child.pid_fd], [], [], WAIT_S)[0]
    result = os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
    assert result is not None
    assert result.si_code == os.CLD_EXITED
    owner._reap(owner.clock.mono_ns())
    row = owner.services["lab"]
    assert row.child is None
    assert row.retiring_io is None
    assert not row.cleanup_unconfirmed
    return result.si_status


def launch(
    owner: sup.Supervisor,
    io: JobIo,
    program: str,
    *,
    fail_install: bool = False,
) -> sup.Child:
    compile(program, "<actual Lab sandbox after-exec control>", "exec")
    row = owner.services["lab"]
    row.spec = replace(
        row.spec,
        argv=(sys.executable, "-I", "-B", "-c", program),
        nproc=1,
        model_io_fds=None,
        lab_job_fds=io.descriptors,
        lab_limits=limits(),
        lab_sandbox=deny_install_then_apply if fail_install else restrict_job,
    )
    owner.start(row, owner.clock.mono_ns())
    child = row.child
    assert child is not None
    assert child.pid_fd is not None
    return child


def test_original_start_installs_real_nnp_and_filter_before_exec(
    model_owner: sup.Supervisor,
    job_io: JobIo,
) -> None:
    child = launch(model_owner, job_io, AFTER_EXEC)
    assert json.loads(line(job_io.output)) == {
        "actual_nnp": True,
        "denied": 3,
        "inherited_io": True,
    }
    assert line(job_io.stderr) == b"ACTUAL_SANDBOX_STDERR\n"
    assert terminal(model_owner, child) == 0


def test_actual_install_failure_reaches_original_stderr_and_never_executes(
    model_owner: sup.Supervisor,
    job_io: JobIo,
) -> None:
    program = "import os;os.write(10,b'EXEC_REACHED\\n')"
    child = launch(model_owner, job_io, program, fail_install=True)
    assert line(job_io.stderr) == b"LAB_JOB_START_FAILED LabSandboxError\n"
    assert terminal(model_owner, child) == 127
    assert not select.select([job_io.output], [], [], 0)[0]


def test_two_fifo_model_start_requires_real_nnp_and_denies_all_socket_families(
    model_owner: sup.Supervisor,
) -> None:
    compile(MODEL_EXEC, "<actual two-FIFO model syscall control>", "exec")
    row = model_owner.services["lab"]
    row.spec = replace(row.spec, argv=(sys.executable, "-I", "-B", "-c", MODEL_EXEC))
    model_owner.start(row, model_owner.clock.mono_ns())
    child = row.child
    assert child is not None
    assert child.pid_fd is not None
    assert line(child.log_fd) == b"MODEL_NNP_AND_NONET_OK\n"
    assert terminal(model_owner, child) == 0


def test_four_fd_launch_requires_the_trusted_policy_before_any_fork(
    tmp_path: Path,
    job_io: JobIo,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse_fork() -> int:
        pytest.fail("an unprotected BACKTEST reached the original fork")

    monkeypatch.setattr(os, "fork", refuse_fork)
    with pytest.raises(sup.SupervisorError, match="trusted Lab syscall callable"):
        sup._fork_exec(
            (sys.executable, "-I", "-c", "pass"),
            tmp_path,
            {},
            None,
            lab_job_fds=job_io.descriptors,
        )
