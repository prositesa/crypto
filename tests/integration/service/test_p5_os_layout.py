"""Original CSB10 kernel witness, called by the sealed sbox-installed-role control.

The slot protocol is deferred to Part B by SIMPLIFY-SI-20261126.
This CSB10 helper creates no slot or activation and changes no OS/network policy.
This module has no pytest test or skip. Only the existing Root control on the
original test3 container invokes ``root_csb10_bind_844`` for native credit.
"""

from __future__ import annotations

import ctypes
import errno
import json
import os
import select
import socket
import sys
from contextlib import ExitStack
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from types import ModuleType

SBWEB_UID = 1012
PORT = 844
RECEIPT_LIMIT = 4096
CAP_FIELDS = ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")


class _Children(Protocol):
    def retire(self, timer: int) -> None: ...


def _functional_wait_seconds(control: ModuleType) -> int:
    """Use the original test budget from the same Root-sealed source snapshot."""
    path = Path(__file__).resolve().parents[2] / "support/journal_wait.py"
    namespace: dict[str, object] = {"__builtins__": __builtins__}
    raw = control._role_source_data(path)
    exec(compile(raw, str(path), "exec"), namespace)  # noqa: S102 -- Fixed original functional-budget module in the sealed source.
    value = namespace["FUNCTIONAL_JOURNAL_WAIT_MS"]
    assert type(value) is int
    assert value > 0
    assert value % 1000 == 0
    return value // 1000


def _close(descriptors: list[int]) -> None:
    failures: list[OSError] = []
    for index in range(len(descriptors)):
        descriptor, descriptors[index] = descriptors[index], -1
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except OSError as error:
                failures.append(error)
    if failures:
        raise ExceptionGroup("CSB10 descriptor retirement", failures)


def _retire(control: ModuleType, owner: _Children, seconds: int) -> None:
    """Original RoleChildren owns every child; a distinct bounded cleanup wait."""
    timer = -1
    try:
        timer = control._timer(seconds)
    finally:
        try:
            owner.retire(timer)
        finally:
            if timer >= 0:
                os.close(timer)


def _root_bind_close() -> tuple[str, int]:
    # Wildcard bind checks the original port on every IPv4 interface, not a
    # replacement port or a preoccupied listener masquerading as EACCES.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("0.0.0.0", PORT))  # noqa: S104 -- Bind-only probe; no listener.
        actual: tuple[str, int] = listener.getsockname()
    assert actual == ("0.0.0.0", PORT)  # noqa: S104 -- Same fixed-port kernel probe.
    return actual


def _wait_child(control: ModuleType, pid: int, timer: int, outer_timer: int) -> int:
    """Wait on both unchanged timers and the real retained child's pidfd."""
    pid_fd = os.pidfd_open(pid)
    try:
        ready, _, _ = select.select([pid_fd, timer, outer_timer], [], [])
        control._role_active(outer_timer)
        control._role_active(timer)
        assert pid_fd in ready
        found, status = os.waitpid(pid, os.WNOHANG)
        assert found == pid
        return status
    finally:
        os.close(pid_fd)


def _child(report: int) -> None:
    """One fixed fork; never exec a caller command and never spawn descendants."""
    os.setsid()
    os.dup2(report, 3, inheritable=False)
    for entry in Path("/proc/self/fd").iterdir():
        descriptor = int(entry.name)
        if descriptor > 3:
            try:
                os.close(descriptor)
            except OSError as error:
                # The proc directory enumerator may have closed its own FD.
                if error.errno != errno.EBADF:
                    raise
    libc = ctypes.CDLL(None, use_errno=True)
    for capability in range(64):
        result = libc.prctl(24, capability, 0, 0, 0)  # PR_CAPBSET_DROP before UID drop.
        assert result == 0 or ctypes.get_errno() == errno.EINVAL
    assert libc.prctl(47, 4, 0, 0, 0) == 0  # PR_CAP_AMBIENT_CLEAR_ALL.
    os.setgroups([])
    os.setresgid(SBWEB_UID, SBWEB_UID, SBWEB_UID)
    os.setresuid(SBWEB_UID, SBWEB_UID, SBWEB_UID)

    class Header(ctypes.Structure):
        _fields_ = [("version", ctypes.c_uint32), ("pid", ctypes.c_int)]

    class Data(ctypes.Structure):
        _fields_ = [
            ("effective", ctypes.c_uint32),
            ("permitted", ctypes.c_uint32),
            ("inheritable", ctypes.c_uint32),
        ]

    header = Header(0x20080522, 0)  # Linux capability ABI v3, current process.
    data = (Data * 2)()
    assert libc.capset(ctypes.byref(header), ctypes.byref(data)) == 0
    assert libc.prctl(38, 1, 0, 0, 0) == 0  # PR_SET_NO_NEW_PRIVS.
    with Path("/proc/self/status").open("rb") as source:
        raw = source.read(65537)
    assert len(raw) <= 65536
    status = dict(line.split(b":", 1) for line in raw.splitlines() if b":" in line)
    caps = {name: int(status[name.encode("ascii")].strip(), 16) for name in CAP_FIELDS}
    assert list(os.getresuid()) == [SBWEB_UID] * 3
    assert list(os.getresgid()) == [SBWEB_UID] * 3
    assert os.getgroups() == []
    assert all(value == 0 for value in caps.values())
    assert status[b"NoNewPrivs"].strip() == b"1"
    failure: int | None = 0
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        try:
            listener.bind(("0.0.0.0", PORT))  # noqa: S104 -- Bind-only permission probe.
        except OSError as error:
            failure = error.errno
    assert failure is not None
    receipt = {
        "pid": os.getpid(),
        "sid": os.getsid(0),
        "uid": list(os.getresuid()),
        "gid": list(os.getresgid()),
        "groups": os.getgroups(),
        "caps": caps,
        "nnp": int(status[b"NoNewPrivs"].strip()),
        "bind_errno": failure,
    }
    encoded = json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode("utf-8")
    assert len(encoded) <= RECEIPT_LIMIT
    assert os.write(3, encoded) == len(encoded)
    os.close(3)


def root_csb10_bind_844(  # noqa: PLR0915 -- One complete kernel/process lifetime.
    control: ModuleType, outer_timer: int
) -> dict[str, object]:
    """Actual Root -> free port -> caps0 UID1012 refusal; no sysctl/role changes."""
    assert sys.platform == "linux"
    assert os.uname().machine == "aarch64"
    assert socket.gethostname() == "trader-test3"
    assert os.getresuid() == (0, 0, 0)
    assert os.getresgid() == (0, 0, 0)
    control._role_active(outer_timer)
    seconds = _functional_wait_seconds(control)
    with ExitStack() as resources:
        timer = control._timer(seconds)
        resources.callback(os.close, timer)
        owner = control._RoleChildren()
        resources.callback(_retire, control, owner, seconds)
        control._role_uid_preabsence(frozenset({SBWEB_UID}))
        control._role_active(outer_timer)
        control._role_active(timer)
        before = _root_bind_close()  # Closed BEFORE the non-root process is forked.
        descriptors = list(os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK))
        resources.callback(_close, descriptors)
        pid = os.fork()
        if pid == 0:
            code = 1
            try:
                _child(descriptors[1])
                code = 0
            finally:
                os._exit(code)
        closing, descriptors[1] = descriptors[1], -1
        os.close(closing)
        assert _wait_child(control, pid, timer, outer_timer) == 0
        raw = os.read(descriptors[0], RECEIPT_LIMIT + 1)
        assert 0 < len(raw) <= RECEIPT_LIMIT
        assert os.read(descriptors[0], 1) == b""
        child = json.loads(raw)
        assert type(child) is dict
        assert child["pid"] == pid
        assert child["sid"] == pid
        assert child["uid"] == [SBWEB_UID] * 3
        assert child["gid"] == [SBWEB_UID] * 3
        assert child["groups"] == []
        assert child["caps"] == dict.fromkeys(CAP_FIELDS, 0)
        assert child["nnp"] == 1
        assert child["bind_errno"] in (errno.EACCES, errno.EPERM), (
            "CSB10: original port844 was free, but actual caps0 UID1012 bind was "
            f"not denied by permissions (errno={child['bind_errno']}); no policy changed"
        )
        control._role_uid_preabsence(frozenset({SBWEB_UID}))
        control._role_active(outer_timer)
        control._role_active(timer)
        after = _root_bind_close()
        result: dict[str, object] = {
            "case": "CSB10",
            "target": socket.gethostname(),
            "port": PORT,
            "root_before": before,
            "child": child,
            "root_after": after,
        }
        control._role_active(timer)
        control._role_active(outer_timer)
    return result
