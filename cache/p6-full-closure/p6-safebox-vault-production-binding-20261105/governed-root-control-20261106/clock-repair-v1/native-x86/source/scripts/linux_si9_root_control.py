"""One governed test-only Root control; no command, path, descriptor or payload API.

This public KAT proves a native UID transition and FIFO custody only. It does not
initialize a vault or establish any production Role, installation or key authority.
"""

import ctypes
import errno
import hashlib
import json
import os
import select
import signal
import stat
import sys
import time
from contextlib import suppress
from pathlib import Path
from typing import Any

FORMAT = "linux-gate.root-control.si9-fd3.v1"
CASE = "si9-fd3"
KAT = b"SI9 public FIFO known-answer fixture v1\n"
MARKER = "LINUX-GATE-RESULT "
SECONDS = 10
REPORT_FD = 4


class ControlError(Exception):
    """A native observation or owned-resource retirement failed."""


def require(condition: object) -> None:
    if not condition:
        raise ControlError("SI9_ROOT_CONTROL_REFUSED")


def protected_hash(path: Path) -> str:
    """Read only the fixed Root-owned snapshot entry, without following a leaf link."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and before.st_uid == 0)
        require(before.st_nlink == 1 and before.st_mode & 0o022 == 0)
        with os.fdopen(os.dup(fd), "rb") as source:
            data = source.read()
        fields = (
            "st_dev",
            "st_ino",
            "st_uid",
            "st_gid",
            "st_mode",
            "st_nlink",
            "st_size",
            "st_mtime_ns",
            "st_ctime_ns",
        )
        identity = tuple(getattr(before, name) for name in fields)
        require(
            all(
                tuple(getattr(state, name) for name in fields) == identity
                for state in (os.fstat(fd), path.lstat())
            )
        )
        return hashlib.sha256(data).hexdigest()
    finally:
        os.close(fd)


def _child(read_fd: int, report_fd: int) -> None:
    """Only a fork of this fixed control enters here; neither FD comes from a caller."""
    fifo = os.dup(read_fd)
    report = os.dup(report_fd)
    os.dup2(fifo, 3)
    os.dup2(report, 4)
    for item in Path("/proc/self/fd").iterdir():
        fd = int(item.name)
        if fd > REPORT_FD:
            with suppress(OSError):  # The directory enumerator may have closed its own FD.
                os.close(fd)
    libc = ctypes.CDLL(None, use_errno=True)
    for capability in range(64):
        result = libc.prctl(24, capability, 0, 0, 0)  # PR_CAPBSET_DROP, before UID drop.
        require(result == 0 or ctypes.get_errno() == errno.EINVAL)
    require(libc.prctl(47, 4, 0, 0, 0) == 0)  # PR_CAP_AMBIENT_CLEAR_ALL.
    os.setgroups([])
    os.setresgid(1010, 1010, 1010)
    os.setresuid(1010, 1010, 1010)
    require(libc.prctl(38, 1, 0, 0, 0) == 0)  # PR_SET_NO_NEW_PRIVS.
    status = dict(
        line.split(":", 1)
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines()
        if ":" in line
    )
    caps = {
        key: int(status[key].strip(), 16)
        for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
    }
    payload = os.read(3, len(KAT) + 1)
    fifo_stat = os.fstat(3)
    public = KAT.rstrip(b"\n").decode("ascii")
    observed = {
        "pid": os.getpid(),
        "uid": list(os.getresuid()),
        "gid": list(os.getresgid()),
        "groups": os.getgroups(),
        "caps": caps,
        "nnp": int(status["NoNewPrivs"].strip()),
        "fd3_fifo": stat.S_ISFIFO(fifo_stat.st_mode),
        "fd3_uid": fifo_stat.st_uid,
        "fd3_gid": fifo_stat.st_gid,
        "fd3_mode": stat.S_IMODE(fifo_stat.st_mode),
        "fd3_nlink": fifo_stat.st_nlink,
        "kat_in_environment": any(public in value for value in os.environ.values()),
        "vault_key_environment_present": any(
            name.startswith("TRADER_VAULT_KEY") for name in os.environ
        ),
        "kat_in_argv": any(public in value for value in sys.argv),
        "kat_sha256": hashlib.sha256(payload).hexdigest(),
    }
    require(os.write(4, json.dumps(observed).encode("ascii")) > 0)
    os.close(4)
    require(os.read(3, 1) == b"")  # The owning parent must close its FIFO writer.
    os.close(3)


def _timer(seconds: int) -> int:
    """Arm once: the kernel owns expiration; no host-clock read or deadline renewal."""
    fd = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
    try:
        os.timerfd_settime_ns(fd, initial=seconds * 1_000_000_000, interval=0)
    except BaseException:
        os.close(fd)
        raise
    return fd


def _ready(fd: int, timer: int) -> None:
    ready, _, _ = select.select([fd, timer], [], [])
    # Never consume expiration: it stays latched across every operation wait.
    require(timer not in ready and fd in ready)


def _wait(pid: int, timer: int) -> int:
    pid_fd = os.pidfd_open(pid)
    try:
        _ready(pid_fd, timer)
        found, status = os.waitpid(pid, os.WNOHANG)
        require(found == pid)
        return status
    finally:
        os.close(pid_fd)


def _contain(pid: int) -> None:
    timer = -1
    try:
        timer = _timer(2)  # Separate existing failure-containment allowance.
        _wait(pid, timer)
    finally:
        try:
            if timer >= 0:
                os.close(timer)
        finally:
            # Even timer/pidfd/close failure cannot bypass a final owned reap attempt.
            # Nonblocking: missing timer support never permits an unbounded wait.
            with suppress(ChildProcessError):
                os.waitpid(pid, os.WNOHANG)


def _retire(fds: tuple[int, ...], pid: int, *, reaped: bool) -> None:
    """Always try all owned retirements; never retry an ambiguous numeric FD close."""
    failure: OSError | ControlError | None = None
    for fd in fds:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError as error:
                failure = failure or error
    if pid > 0 and not reaped:
        try:
            found, _ = os.waitpid(pid, os.WNOHANG)
        except OSError as error:
            failure = failure or error  # No ownership proof: do not kill a possibly reused PID.
        else:
            if found == 0:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass  # Still try to reap the owned child that may have just exited.
                except OSError as error:
                    failure = failure or error
                try:
                    _contain(pid)
                except (OSError, ControlError) as error:
                    failure = failure or error

    if failure is not None:
        raise ControlError("SI9_ROOT_RETIREMENT_UNCONFIRMED") from failure


def run() -> dict[str, Any]:
    require(sys.platform == "linux" and os.getresuid() == (0, 0, 0))
    require(sys.version_info[:3] == (3, 14, 8))
    root = Path(__file__).resolve().parent
    pins = {
        name: protected_hash(root / name) for name in ("linux_si9_root_control.py", "linux_gate.py")
    }
    read_fd = write_fd = report_read = report_write = timer = -1
    pid = 0
    reaped = False
    try:
        require(
            all(
                hasattr(os, name)
                for name in (
                    "timerfd_create",
                    "timerfd_settime_ns",
                    "TFD_CLOEXEC",
                    "TFD_NONBLOCK",
                    "pidfd_open",
                )
            )
        )
        timer = _timer(SECONDS)
        read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
        os.fchown(read_fd, 1010, 1010)
        os.fchmod(read_fd, 0o600)
        report_read, report_write = os.pipe2(os.O_CLOEXEC)
        pid = os.fork()
        if pid == 0:
            code = 1
            try:
                os.close(timer)
                _child(read_fd, report_write)
                code = 0
            finally:
                os._exit(code)
        closing, read_fd = read_fd, -1
        os.close(closing)
        closing, report_write = report_write, -1
        os.close(closing)
        require(os.write(write_fd, KAT) == len(KAT))
        _ready(report_read, timer)
        observed = json.loads(os.read(report_read, 4097))
        closing, write_fd = write_fd, -1
        os.close(closing)
        status = _wait(pid, timer)
        reaped = True
        require(status == 0 and isinstance(observed, dict) and observed.get("pid") == pid)
        require(pins == {name: protected_hash(root / name) for name in pins})
        return {
            "format": FORMAT,
            "case": CASE,
            "source": pins,
            "root_uid": list(os.getresuid()),
            "python_version": ".".join(str(value) for value in sys.version_info[:3]),
            "child": observed,
            "child_pid": pid,
            "wait_status": status,
            "reaped": True,
            "fifo_writer_closed": True,
        }
    finally:
        _retire((read_fd, write_fd, report_read, report_write, timer), pid, reaped=reaped)


def main() -> int:
    require(sys.argv[1:] == [CASE])
    report = run()
    print(MARKER + json.dumps({"root_control": report}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
