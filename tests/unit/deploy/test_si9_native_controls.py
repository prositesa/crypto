# Standalone deploy test namespace, matching existing deploy tests.
# ruff: noqa: INP001
"""SI9 route A: the native ADV-12 controls of the governed installed-role Root harness.

``scripts/linux_si9_root_control.py`` (case ``sbox-installed-adv12``) executes exactly the
source-pinned top-level ``_adv12_*`` functions and ``_root_adv12_controls`` below
(``ADV12_ORACLE_AST_SHA256``) in its closed namespace, as Root on trader-test after it installed
the governed IMAGE cohort: first still uncapped (the literal /data/sb, /data/si and /data/si-out
absence words, the /data parent cofactor and the mount census, Root ACK Q1-Q3), then with
CAP_DAC_OVERRIDE and CAP_DAC_READ_SEARCH dropped, inside one fresh owned layout of its protected
run. The layout is a plain directory: nothing here
is the RouterOS /data/sb or /data/si mount, a slot, initialization, end-to-end Root init (route B
only), production key custody or phase acceptance. No private key byte is ever read by this code.
The ordinary tests at the end are DATA only.
"""

from __future__ import annotations

import ast
import ctypes
import errno
import importlib.util
import json
import os
import select
import signal
import stat
import sys
import types
from pathlib import Path
from typing import Any, cast

import pytest

ROOT = Path(__file__).resolve().parents[3]
# DATA placeholders only: the governed Root harness replaces both in its closed exec namespace
# with the fresh owned layout of one protected run. No ordinary test calls the native oracle.
LAYOUT = Path("/nonexistent-si9-adv12-layout")
LAYOUT_IDENTITY = (-1, -1)


def _adv12_drain(reader: int, limit: int) -> bytes:
    """One owned pipe read to EOF within ``limit`` bytes; the outer harness timer bounds it."""
    output = bytearray()
    while block := os.read(reader, limit + 1 - len(output)):
        output.extend(block)
        assert len(output) <= limit
    return bytes(output)


def _adv12_stat(directory: int, name: str) -> tuple[int, ...]:
    """The 9-field no-follow identity of one named entry."""
    info = os.stat(name, dir_fd=directory, follow_symlinks=False)
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _adv12_entries(fd: int) -> list[str]:
    """The sorted names of one held directory descriptor (never its possibly replaced path)."""
    return sorted(os.listdir(fd))


def _adv12_descriptors() -> list[int]:
    """This process's open descriptors; the listing's own transient descriptor is closed again."""
    found: list[int] = []
    for name in os.listdir("/proc/self/fd"):  # noqa: PTH208 -- Descriptor numbers, not paths.
        try:
            os.fstat(int(name))
        except OSError as error:
            if error.errno != errno.EBADF:
                raise
            continue
        found.append(int(name))
    return sorted(found)


def _adv12_open(directory: int | None, name: str) -> int:
    """A held no-follow directory descriptor whose name still names the same inode."""
    fd = os.open(
        name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
    )
    try:
        info = os.fstat(fd)
        named = os.stat(name, dir_fd=directory, follow_symlinks=False)
        assert stat.S_ISDIR(info.st_mode)
        assert (info.st_dev, info.st_ino) == (named.st_dev, named.st_ino)
    except BaseException:
        os.close(fd)
        raise
    return fd


def _adv12_mkdir(directory: int, name: str) -> int:
    """A fresh empty Root 0755 layout directory (the owner's BASE_MODE), held."""
    os.mkdir(name, 0o700, dir_fd=directory)
    fd = _adv12_open(directory, name)
    os.fchmod(fd, 0o755)
    info = os.fstat(fd)
    assert (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (0, 0, 0o755)
    assert _adv12_entries(fd) == []
    return fd


def _adv12_bytes(directory: int, name: str) -> bytes:
    """A public identity record or export, read whole; never called on a private key."""
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=directory)
    try:
        info = os.fstat(fd)
        assert stat.S_ISREG(info.st_mode)
        assert 0 < info.st_size <= 1024
        raw = os.pread(fd, 1025, 0)
        assert len(raw) == info.st_size
        return raw
    finally:
        os.close(fd)


def _adv12_custody(directory: int, name: str) -> list[object]:
    """Root's lstat custody row: [uid, gid, mode, entries] or [uid, gid, mode, nlink, size]."""
    info = os.stat(name, dir_fd=directory, follow_symlinks=False)
    row: list[object] = [info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)]
    if stat.S_ISDIR(info.st_mode):
        held = _adv12_open(directory, name)
        try:
            row.append(_adv12_entries(held))
        finally:
            os.close(held)
    elif stat.S_ISREG(info.st_mode):
        row.extend((info.st_nlink, info.st_size))
    else:
        row.append("NOT_REGULAR")
    return row


def _adv12_absent(path: Path) -> str:
    """A literal production path observed by lstat only: ABSENT, PRESENT or the errno word."""
    try:
        path.lstat()
    except FileNotFoundError:
        return "ABSENT"
    except OSError as error:
        return errno.errorcode.get(error.errno or 0, "UNKNOWN")
    return "PRESENT"


def _adv12_parent(path: Path) -> tuple[str, list[int]]:
    """The literal production parent's DAC cofactor, by its own lstat metadata only.

    The search answer of this process's ids WITHOUT the two DAC capabilities, in the kernel's
    owner, group, other order, and the measured [uid, gid, mode] row (printed, never pinned).
    """
    info = path.lstat()
    assert stat.S_ISDIR(info.st_mode)
    if info.st_uid == os.geteuid():
        bit = stat.S_IXUSR
    elif info.st_gid == os.getegid() or info.st_gid in os.getgroups():
        bit = stat.S_IXGRP
    else:
        bit = stat.S_IXOTH
    word = "GRANTED" if info.st_mode & bit else "DENIED"
    return word, [info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)]


def _adv12_mounts(kernel: types.ModuleType) -> tuple[bytes, list[str]]:
    """This process's whole mount table and the installed kernel's own sbox/workshop census.

    The IMAGE folds an OSError or SupervisorError of either census into UNRESTORED; here it is
    the separate word REFUSED, so an unmounted answer is never inferred from a refusal.
    """
    fd = os.open("/proc/self/mountinfo", os.O_RDONLY | os.O_CLOEXEC)
    try:
        table = _adv12_drain(fd, 1 << 20)
    finally:
        os.close(fd)
    words: list[str] = []
    for census in (kernel.sbox_mount_observation, kernel.workshop_mount_observation):
        try:
            words.append("MOUNTED" if census() else "UNMOUNTED")
        except (OSError, kernel.SupervisorError):
            words.append("REFUSED")
    return table, words


def _adv12_public(value: object) -> str:
    """A derived public key as one word: the report never carries key material."""
    if (
        type(value) is str
        and len(value) == 64
        and set(value) <= set("0123456789abcdef")
        and value != "0" * 64
    ):
        return "HEX64_NONZERO"
    return "REFUSED"


def _adv12_step(kernel: types.ModuleType, origin: int, label: str, value: object) -> None:
    """One bounded progress line of words and integers, written before the step is asserted."""
    elapsed = (kernel.NativeClock.mono_ns() - origin) // 1_000_000
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    sys.stdout.write("ADV12-OBSERVED " + label + " " + str(elapsed) + "ms " + text[:4096] + "\n")
    sys.stdout.flush()


def _adv12_caps() -> dict[str, int]:
    """The five capability sets and NoNewPrivs of this process, from /proc/self/status."""
    wanted = ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb", "NoNewPrivs")
    rows: dict[str, int] = {}
    for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition(":")
        if key in wanted:
            assert key not in rows
            rows[key] = int(value.strip(), 16)
    assert set(rows) == set(wanted)
    return rows


def _adv12_dac_bits() -> list[int]:
    """Bits 1 and 2 (CAP_DAC_OVERRIDE, CAP_DAC_READ_SEARCH) of Inh, Prm, Eff, Bnd and Amb."""
    caps = _adv12_caps()
    return [caps[key] & 0b110 for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")]


def _adv12_drop_dac() -> list[int]:
    """Drop ONLY the two DAC capabilities: bounding set first, then E/P/I, then ambient."""
    libc = ctypes.CDLL(None, use_errno=True)
    for capability in (1, 2):
        assert libc.prctl(24, capability, 0, 0, 0) == 0  # PR_CAPBSET_DROP, while SETPCAP holds
    header = (ctypes.c_uint32 * 2)(0x20080522, 0)  # _LINUX_CAPABILITY_VERSION_3, this process
    data = (ctypes.c_uint32 * 6)()
    assert libc.capget(header, data) == 0
    for index in (0, 1, 2):  # effective, permitted and inheritable of capabilities 0-31
        data[index] &= 0xFFFFFFF9
    assert libc.capset(header, data) == 0
    assert libc.prctl(47, 4, 0, 0, 0) == 0  # PR_CAP_AMBIENT_CLEAR_ALL
    bits = _adv12_dac_bits()
    assert bits == [0, 0, 0, 0, 0]
    return bits


def _adv12_image() -> tuple[types.ModuleType, types.ModuleType, types.ModuleType]:
    """The exact installed IMAGE bytes (equal to the governed source), its kernel and state."""
    path = Path("/usr/local/lib/trader-vps/supervisor_image.py")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        assert stat.S_ISREG(info.st_mode)
        assert (info.st_uid, info.st_gid, info.st_nlink, stat.S_IMODE(info.st_mode)) == (
            0,
            0,
            1,
            0o644,
        )
        chunks: list[bytes] = []
        while chunk := os.read(fd, 65536):
            chunks.append(chunk)
        raw = b"".join(chunks)
        assert len(raw) == info.st_size
    finally:
        os.close(fd)
    assert raw == (ROOT / "deploy/router/supervisor_image.py").read_bytes()
    for module in ("adv12_keyowner.py", "safebox_state.py"):
        assert (path.parent / module).read_bytes() == (ROOT / "deploy/router" / module).read_bytes()
    name = "_si9_adv12_installed_image"
    assert name not in sys.modules
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    image = importlib.util.module_from_spec(spec)
    sys.modules[name] = image
    exec(compile(raw, str(path), "exec"), image.__dict__)  # noqa: S102 -- Exact installed IMAGE bytes.
    kernel: types.ModuleType = image.load_kernel()
    state: types.ModuleType = image._image_module(
        image.LIB / "safebox_state.py", "_si9_adv12_state"
    )
    return image, kernel, state


def _adv12_owner(image: types.ModuleType) -> types.ModuleType:
    """A fresh installed key-owner module whose ONLY redirected literals are SB, SI and SI_OUT."""
    owner: types.ModuleType = image._image_module(image.ADV12_KEYOWNER, "_si9_adv12_keyowner")
    data = LAYOUT / "data"
    owner.__dict__.update(SB=data / "sb", SI=data / "si", SI_OUT=data / "si-out")
    return owner


def _adv12_recorder(kernel: types.ModuleType) -> types.SimpleNamespace:
    """The real kernel surface the owner uses, recording each declaration and spawn keyword."""
    spawns: list[list[str]] = []
    forks: list[list[str]] = []
    handed: list[list[int]] = []

    def declare(name: str, argv: tuple[str, ...], cwd: Path) -> object:
        spawns.append([name, "keygen" if "generate()" in argv[-1] else "derive"])
        return kernel.ServiceSpec(name, argv, cwd)

    def spawn(*arguments: object, **options: object) -> object:
        private = options.get("private_read")
        if type(private) is int:
            info = os.fstat(private)
            handed.append([info.st_dev, info.st_ino, stat.S_IMODE(info.st_mode)])
        forks.append(sorted(options))
        return kernel._fork_exec(*arguments, **options)

    return types.SimpleNamespace(
        ServiceSpec=declare,
        _fork_exec=spawn,
        NativeClock=kernel.NativeClock,
        PRIVATE_READ_FD=kernel.PRIVATE_READ_FD,
        SupervisorError=kernel.SupervisorError,
        spawns=spawns,
        forks=forks,
        handed=handed,
    )


def _adv12_paths(  # noqa: PLR0915 -- One fixed fork-only observer lifetime.
    uid: int, base: int, probes: tuple[tuple[str, str, str], ...]
) -> dict[str, object]:
    """A fork (no exec) dropped to ``uid`` with fd 3 = ``base``: the DAC answer of each probe.

    The retained ``base`` descriptor only scopes the leaf DAC proof; it is never production
    parent or mount authority. Each probe opens freshly by name relative to it, never an inherited
    Root descriptor, and an opened entry is closed at once without a read.
    """
    reader, writer = os.pipe()
    pid = os.fork()
    if pid == 0:
        status = 1
        try:
            high = max(base, writer, 4) + 1  # Above both originals: 3 and 4 never alias them.
            os.dup2(base, high)
            os.dup2(writer, high + 1)
            os.dup2(high, 3)
            os.dup2(high + 1, 4)
            for fd in _adv12_descriptors():
                if fd > 4:
                    os.close(fd)
            libc = ctypes.CDLL(None, use_errno=True)
            for capability in range(64):
                result = libc.prctl(24, capability, 0, 0, 0)  # PR_CAPBSET_DROP
                assert result == 0 or ctypes.get_errno() == errno.EINVAL
            assert libc.prctl(47, 4, 0, 0, 0) == 0  # PR_CAP_AMBIENT_CLEAR_ALL
            os.setgroups([])
            os.setresgid(uid, uid, uid)
            os.setresuid(uid, uid, uid)
            assert libc.prctl(38, 1, 0, 0, 0) == 0  # PR_SET_NO_NEW_PRIVS
            report: dict[str, object] = {}
            for label, kind, relative in probes:
                try:
                    if kind == "stat":
                        os.stat(relative, dir_fd=3, follow_symlinks=False)
                    else:
                        extra = os.O_DIRECTORY if kind == "directory" else os.O_NONBLOCK
                        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | extra
                        os.close(os.open(relative, flags, dir_fd=3))  # Opened, never read.
                    report[label] = "OK"
                except OSError as error:
                    report[label] = errno.errorcode.get(error.errno or 0, "UNKNOWN")
            caps = _adv12_caps()
            report.update(
                uid=list(os.getresuid()),
                gid=list(os.getresgid()),
                groups=os.getgroups(),
                caps=[caps[key] for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")],
                nnp=caps["NoNewPrivs"],
                fds=_adv12_descriptors(),
            )
            encoded = json.dumps(report, sort_keys=True).encode("ascii")
            assert len(encoded) <= 4096
            assert os.write(4, encoded) == len(encoded)
            status = 0
        finally:
            os._exit(status)
    os.close(writer)
    try:
        raw = _adv12_drain(reader, 4096)
    finally:
        os.close(reader)
    found, waited = os.waitpid(pid, 0)
    assert found == pid
    assert os.waitstatus_to_exitcode(waited) == 0
    seen: dict[str, object] = json.loads(raw)
    return seen


def _adv12_observe(
    uids: tuple[int, ...], base: int, probes: tuple[tuple[str, str, str], ...]
) -> tuple[dict[str, object], list[object]]:
    """Every observer's probe words, and the distinct observer process rows (one expected)."""
    words: dict[str, object] = {}
    rows: dict[str, object] = {}
    for uid in uids:
        seen = _adv12_paths(uid, base, probes)
        words[str(uid)] = [seen[label] for label, _kind, _relative in probes]
        same = seen["uid"] == [uid, uid, uid] and seen["gid"] == [uid, uid, uid]
        row = {
            "caps": seen["caps"],
            "fds": seen["fds"],
            "groups": seen["groups"],
            "identity": "OBSERVER_UID_GID" if same else "DIFFERS",
            "nnp": seen["nnp"],
        }
        rows[json.dumps(row, sort_keys=True)] = row
    return words, [rows[key] for key in sorted(rows)]


def _adv12_fd7(
    kernel: types.ModuleType, private: int, cwd: Path, key: tuple[int, ...]
) -> dict[str, object]:
    """A fixed literal observer as 1210 through the real ``_fork_exec(private_read=)`` seam.

    It reports its descriptor set, each descriptor's type, owner, mode, size, inode and access
    mode, its ids, capabilities and NoNewPrivs, and the errno of opening the key by name. It
    never reads a key byte; the inode and FIFO comparisons are folded into words here.
    """
    program = r"""
import errno, fcntl, json, os, stat
fds = []
for name in os.listdir('/proc/self/fd'):
    try:
        os.fstat(int(name))
    except OSError as error:
        if error.errno != errno.EBADF:
            raise
        continue
    fds.append(int(name))
rows = {}
for fd in sorted(fds):
    info = os.fstat(fd)
    rows[str(fd)] = [stat.S_IFMT(info.st_mode), info.st_uid, info.st_gid,
                     stat.S_IMODE(info.st_mode), info.st_size, info.st_dev, info.st_ino,
                     fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE]
status = {}
with open('/proc/self/status', encoding='utf-8') as source:
    for line in source:
        key, _, value = line.partition(':')
        status[key] = value.strip()
try:
    os.close(os.open('bench.key', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC))
    opened = 'OK'
except OSError as error:
    opened = errno.errorcode.get(error.errno, 'UNKNOWN')
caps = [int(status[key], 16) for key in ('CapInh', 'CapPrm', 'CapEff', 'CapBnd', 'CapAmb')]
report = {'fds': sorted(fds), 'rows': rows, 'open_by_name': opened,
          'uid': list(os.getresuid()), 'gid': list(os.getresgid()), 'groups': os.getgroups(),
          'caps': caps, 'nnp': int(status['NoNewPrivs'])}
os.write(1, json.dumps(report, sort_keys=True).encode('ascii'))
"""
    argv = ("/opt/sbox-bootstrap/venv/bin/python", "-I", "-B", "-c", program)
    spec = kernel.ServiceSpec("bench", argv, cwd)
    child = kernel._fork_exec(
        spec.command(), spec.cwd, spec.environment(), None, track_pidfd=True, private_read=private
    )
    output = bytearray()
    reaped = False
    status = -1
    deadline = kernel.NativeClock.mono_ns() + 60 * 1_000_000_000
    try:
        while True:
            remaining = deadline - kernel.NativeClock.mono_ns()
            assert remaining > 0
            if not select.select([child.log_fd], [], [], remaining / 1_000_000_000)[0]:
                continue
            try:
                block = os.read(child.log_fd, 4097 - len(output))
            except BlockingIOError:
                continue
            if not block:
                break
            output.extend(block)
            assert len(output) <= 4096
        found, status = os.waitpid(child.pid, 0)
        assert found == child.pid
        reaped = True
    finally:
        if not reaped:
            os.kill(child.pid, signal.SIGKILL)  # Still this process's unreaped child.
            os.waitpid(child.pid, 0)
        os.close(child.log_fd)
        os.close(child.pid_fd)
    report = json.loads(bytes(output))
    rows = report["rows"]
    empty = [0, 0, 0, 0, 0, 0, 0, -1]
    zero, one, two, seven = (rows.get(str(fd), empty) for fd in (0, 1, 2, 7))
    return {
        "exit": os.waitstatus_to_exitcode(status),
        "fds": report["fds"],
        "fd0": "CHR" if stat.S_ISCHR(zero[0]) else "OTHER",
        "fd1_fd2": "SAME_FIFO" if stat.S_ISFIFO(one[0]) and one[5:7] == two[5:7] else "DIFFERS",
        "fd7": [
            "REG" if stat.S_ISREG(seven[0]) else "OTHER",
            seven[1],
            seven[2],
            seven[3],
            seven[4],
            "O_RDONLY" if seven[7] == os.O_RDONLY else "OTHER",
            "BENCH_KEY" if seven[5:7] == [key[0], key[1]] else "OTHER",
        ],
        "open_by_name": report["open_by_name"],
        "uid": report["uid"],
        "gid": report["gid"],
        "groups": report["groups"],
        "caps": report["caps"],
        "nnp": report["nnp"],
    }


def _adv12_exec(
    words: tuple[str, ...], environment: dict[str, str], *, fd3: bool
) -> tuple[int, list[str]]:
    """The installed IMAGE CLI as capped Root: fds 0/1 /dev/null, 2 a pipe, 3 /dev/null or none."""
    reader, writer = os.pipe()
    pid = os.fork()
    if pid == 0:
        try:
            source = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
            sink = os.open("/dev/null", os.O_WRONLY | os.O_CLOEXEC)
            high = max(source, sink, writer, 3) + 1  # Above every original: 0-3 never alias.
            os.dup2(source, high)
            os.dup2(sink, high + 1)
            os.dup2(writer, high + 2)
            os.dup2(high, 0)
            os.dup2(high + 1, 1)
            os.dup2(high + 2, 2)
            if fd3:
                os.dup2(high, 3)  # An explicit read-only non-FIFO: never a key, never unset.
            keep = 3 if fd3 else 2
            for fd in _adv12_descriptors():
                if fd > keep:
                    os.close(fd)
            python = "/usr/local/bin/python3.14"
            image = "/usr/local/lib/trader-vps/supervisor_image.py"
            os.execve(python, (python, "-I", "-B", image, *words), environment)  # noqa: S606 -- Fixed installed IMAGE CLI.
        finally:
            os._exit(127)
    os.close(writer)
    try:
        output = _adv12_drain(reader, 4096)
    finally:
        os.close(reader)
    found, status = os.waitpid(pid, 0)
    assert found == pid
    return os.waitstatus_to_exitcode(status), output.decode("utf-8", "replace").splitlines()


def _adv12_retire(directory: int, name: str, expected: tuple[int, ...]) -> None:
    """Exact-name retirement of one recorded entry by identity: no walk, read or adoption."""
    actual = _adv12_stat(directory, name)
    if stat.S_ISDIR(expected[2]):
        assert actual[:5] == expected[:5]  # Removing children changes only nlink and times.
        os.rmdir(name, dir_fd=directory)
    else:
        assert actual == expected
        os.unlink(name, dir_fd=directory)
    os.fsync(directory)


def _adv12_unwind(plan: list[tuple[int, str, tuple[int, ...]]]) -> None:
    """Exact recorded names only, newest first; the first refusal keeps the rest retained."""
    while plan:
        _adv12_retire(*plan[-1])
        plan.pop()


def _adv12_failed(kernel: types.ModuleType, origin: int, error: BaseException) -> None:
    """One bounded line: error class, failing oracle line, fixed owner word; never args/paths."""
    source = _adv12_failed.__code__.co_filename  # The compiled oracle source, never a caller path.
    line = 0
    trace = error.__traceback__
    while trace is not None:
        if trace.tb_frame.f_code.co_filename == source:
            line = trace.tb_lineno
        trace = trace.tb_next
    word = getattr(error, "word", "")
    closed = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")  # A closed alphabet, never isupper().
    fixed = word if type(word) is str and 0 < len(word) <= 64 and set(word) <= closed else ""
    _adv12_step(kernel, origin, "FAILED", [type(error).__name__, line, fixed])


def _adv12_sbgk(
    image: types.ModuleType,
    kernel: types.ModuleType,
    state: types.ModuleType,
    data: int,
    held: list[int],
    plan: list[tuple[int, str, tuple[int, ...]]],
) -> tuple[dict[str, object], str]:
    """C-SB-ADV12-1 first start, custody, deny matrix and restart, and the C-SB-ADV12-3 bite."""
    sb = _adv12_mkdir(data, "sb")
    held.append(sb)
    plan.append((data, "sb", _adv12_stat(data, "sb")))
    owner = _adv12_owner(image)
    recorder = _adv12_recorder(kernel)
    public = owner.ensure_identity(recorder, state, "sbgk", generate=True)
    first = {"key": _adv12_public(public), "spawns": recorder.spawns, "forks": recorder.forks}
    keys = _adv12_open(sb, "keys")
    held.append(keys)
    directory = _adv12_open(keys, "sbgk")
    held.append(directory)
    trust = _adv12_open(sb, "trust")
    held.append(trust)
    # Recorded as soon as known, before any read: a later failure unwinds exactly these names.
    key = _adv12_stat(directory, "sbgk.key")
    entry = _adv12_stat(trust, "sbgk.identity")
    folder = _adv12_stat(keys, "sbgk")
    plan.extend(
        (
            (sb, "keys", _adv12_stat(sb, "keys")),
            (keys, "sbgk", folder),
            (directory, "sbgk.key", key),
            (sb, "trust", _adv12_stat(sb, "trust")),
            (trust, "sbgk.identity", entry),
        )
    )
    record = _adv12_bytes(trust, "sbgk.identity")
    encoded = owner.encode_identity(owner.owner("sbgk"), public)
    custody = {
        "sb": _adv12_custody(data, "sb"),
        "keys": _adv12_custody(sb, "keys"),
        "keys/sbgk": _adv12_custody(keys, "sbgk"),
        "sbgk.key": _adv12_custody(directory, "sbgk.key"),
        "trust": _adv12_custody(sb, "trust"),
        "sbgk.identity": [
            *_adv12_custody(trust, "sbgk.identity"),
            "ENCODED" if record == encoded else "DIFFERS",
        ],
    }
    try:
        opened = os.open(
            "sbgk.key", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=directory
        )
    except PermissionError as error:
        bite = errno.errorcode.get(error.errno or 0, "UNKNOWN")
    else:
        os.close(opened)  # Never read: an opened private key is a refusal, not evidence.
        bite = "OK"
    probes = (
        ("open_key", "open", "keys/sbgk/sbgk.key"),
        ("stat_key", "stat", "keys/sbgk/sbgk.key"),
        ("list_keys", "directory", "keys"),
        ("open_identity", "open", "trust/sbgk.identity"),
    )
    observers, process = _adv12_observe((1000, 1010, 1011, 1012, 1013), sb, probes)
    owner = _adv12_owner(image)
    recorder = _adv12_recorder(kernel)
    again = owner.ensure_identity(recorder, state, "sbgk", generate=True)
    same_record = (
        _adv12_stat(trust, "sbgk.identity") == entry
        and _adv12_bytes(trust, "sbgk.identity") == record
    )
    restart = {
        "key": "SAME" if again == public else "CHANGED",
        "spawns": recorder.spawns,
        "forks": recorder.forks,
        "key_identity": "UNCHANGED" if _adv12_stat(directory, "sbgk.key") == key else "CHANGED",
        "key_directory": "UNCHANGED" if _adv12_stat(keys, "sbgk")[:5] == folder[:5] else "CHANGED",
        "identity_record": "UNCHANGED" if same_record else "CHANGED",
    }
    observed: dict[str, object] = {
        "first_start": first,
        "custody": custody,
        "probes": [label for label, _kind, _relative in probes],
        "observers": observers,
        "observer_process": process,
        "restart": restart,
    }
    return observed, bite


def _adv12_bench(  # noqa: PLR0915 -- One fixed workshop owner lifetime in the layout.
    image: types.ModuleType,
    kernel: types.ModuleType,
    state: types.ModuleType,
    data: int,
    held: list[int],
    plan: list[tuple[int, str, tuple[int, ...]]],
) -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    """C-SB-ADV12-4 FD7 custody, C-WS-ADV12-1 first start/export/restart, C-WS-ADV12-3."""
    si = _adv12_mkdir(data, "si")
    held.append(si)
    plan.append((data, "si", _adv12_stat(data, "si")))
    si_out = _adv12_mkdir(data, "si-out")
    held.append(si_out)
    plan.append((data, "si-out", _adv12_stat(data, "si-out")))
    owner = _adv12_owner(image)
    recorder = _adv12_recorder(kernel)
    public = owner.workshop_first_start(recorder, state)
    keys = _adv12_open(si, "keys")
    held.append(keys)
    directory = _adv12_open(keys, "bench")
    held.append(directory)
    # Recorded as soon as known, before any read: a later failure unwinds exactly these names.
    key = _adv12_stat(directory, "bench.key")
    entry = _adv12_stat(keys, "bench.identity")
    exported = _adv12_stat(si_out, "bench.identity")
    bench = _adv12_stat(keys, "bench")
    owned = _adv12_stat(si, "keys")
    plan.append((si_out, "bench.identity", exported))
    rows = [
        (directory, "bench.key", key),
        (keys, "bench", bench),
        (keys, "bench.identity", entry),
        (si, "keys", owned),
    ]
    plan.extend(reversed(rows))  # A failure before C-WS-ADV12-3 unwinds them, leaves first.
    record = _adv12_bytes(keys, "bench.identity")
    export = _adv12_bytes(si_out, "bench.identity")
    encoded = owner.encode_identity(owner.owner("bench"), public)
    custody = {
        "keys": _adv12_custody(si, "keys"),
        "keys/bench": _adv12_custody(keys, "bench"),
        "bench.key": _adv12_custody(directory, "bench.key"),
        "bench.identity": [
            *_adv12_custody(keys, "bench.identity"),
            "ENCODED" if record == encoded else "DIFFERS",
        ],
    }
    handed = "BENCH_KEY_0400" if recorder.handed == [[key[0], key[1], 0o400]] else "DIFFERS"
    spawns, forks = recorder.spawns, recorder.forks
    private = os.open(
        "bench.key", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=directory
    )
    try:
        fd7 = _adv12_fd7(kernel, private, LAYOUT / "data/si/keys/bench", key)
    finally:
        os.close(private)
    probes = (
        ("open_key", "open", "keys/bench/bench.key"),
        ("stat_key", "stat", "keys/bench/bench.key"),
        ("open_identity", "open", "keys/bench.identity"),
    )
    uids = (*range(1201, 1207), *range(1221, 1227), 1210)
    observers, process = _adv12_observe(uids, si, probes)
    custodian = {
        "spawns": spawns,
        "forks": forks,
        "derive_private_read": handed,
        "custody": custody,
        "root_open_bench_key": "OK",
        "fd7_observer": fd7,
        "probes": [label for label, _kind, _relative in probes],
        "observers": observers,
        "observer_process": process,
    }
    first = {
        "key": _adv12_public(public),
        "export": [
            *_adv12_custody(si_out, "bench.identity"),
            "EQUALS_OWNER_RECORD" if export == record else "DIFFERS",
        ],
        "si_out_entries": _adv12_entries(si_out),
    }
    owner = _adv12_owner(image)
    recorder = _adv12_recorder(kernel)
    again = owner.workshop_first_start(recorder, state)
    same_record = (
        _adv12_stat(keys, "bench.identity") == entry
        and _adv12_bytes(keys, "bench.identity") == record
    )
    same_export = (
        _adv12_stat(si_out, "bench.identity") == exported
        and _adv12_bytes(si_out, "bench.identity") == export
    )
    restart = {
        "key": "SAME" if again == public else "CHANGED",
        "spawns": recorder.spawns,
        "forks": recorder.forks,
        "key_identity": "UNCHANGED" if _adv12_stat(directory, "bench.key") == key else "CHANGED",
        "identity_record": "UNCHANGED" if same_record else "CHANGED",
        "export": "UNCHANGED" if same_export else "CHANGED",
    }
    setup: dict[str, object] = {
        "grade": "ROUTE_A_SETUP_COMPONENT_ONLY",
        "first_start": first,
        "restart": restart,
    }
    # C-WS-ADV12-3: an emptied plain si directory stands for an emptied mount root.
    for row in rows:  # The original order; each leaves the unwind plan once known retired.
        _adv12_retire(*row)
        plan.remove(row)
    owner = _adv12_owner(image)
    recorder = _adv12_recorder(kernel)
    word = "NO_HOLD"
    try:
        owner.workshop_first_start(recorder, state)
    except owner.KeyOwnerHold as hold:
        word = str(hold.word)
    same_export = (
        _adv12_stat(si_out, "bench.identity") == exported
        and _adv12_bytes(si_out, "bench.identity") == export
    )
    frozen = {
        "word": word,
        "spawns": recorder.spawns,
        "forks": recorder.forks,
        "si_entries": _adv12_entries(si),
        "export": "UNCHANGED" if same_export else "CHANGED",
        "si_out_entries": _adv12_entries(si_out),
    }
    return custodian, setup, frozen


def _root_adv12_controls(report_fd: int) -> None:  # noqa: PLR0915 -- One fixed native lifetime.
    """The single native entry: route A component controls, then exact-name layout retirement."""
    assert sys.platform == "linux"
    assert os.getresuid() == (0, 0, 0)
    assert os.getresgid() == (0, 0, 0)
    image, kernel, state = _adv12_image()
    origin = kernel.NativeClock.mono_ns()
    initial = _adv12_caps()
    dac = "PRESENT" if (initial["CapBnd"] | initial["CapEff"]) & 0b110 else "ABSENT"
    production = (Path("/data/sb"), Path("/data/si"), Path("/data/si-out"))
    # Uncapped Root, before the drop and before every effect: genuine metadata absence of the
    # literal production paths, the /data parent's DAC cofactor and the actual mount census.
    uncapped = [_adv12_absent(path) for path in production]
    cofactor, parent_row = _adv12_parent(Path("/data"))
    mounts = _adv12_mounts(kernel)
    _adv12_step(
        kernel,
        origin,
        "ROOT_UNCAPPED",
        {
            "literals": uncapped,
            "data_parent": [cofactor, *parent_row],
            "groups": os.getgroups(),
            "mount_census": mounts[1],
        },
    )
    assert uncapped == ["ABSENT", "ABSENT", "ABSENT"]  # FileNotFoundError only, never EACCES.
    after_drop = _adv12_drop_dac()
    _adv12_step(kernel, origin, "ROOT_DAC", {"initial": dac, "after_drop": after_drop})
    layout = _adv12_open(None, str(LAYOUT))
    held = [layout]
    observations: dict[str, object] = {}
    plan: list[tuple[int, str, tuple[int, ...]]] = []
    try:
        meta = os.fstat(layout)
        assert (meta.st_dev, meta.st_ino) == LAYOUT_IDENTITY
        assert (meta.st_uid, meta.st_gid, stat.S_IMODE(meta.st_mode)) == (0, 0, 0o700)
        assert _adv12_entries(layout) == []
        data = _adv12_mkdir(layout, "data")
        held.append(data)
        before = _adv12_stat(layout, "data")
        plan.append((layout, "data", before))
        # C-SB-ADV12-2 (2a): no base directory is a missing identity before any effect.
        owner = _adv12_owner(image)
        recorder = _adv12_recorder(kernel)
        word = "NO_HOLD"
        try:
            owner.ensure_identity(recorder, state, "sbgk", generate=True)
        except owner.KeyOwnerHold as hold:
            word = str(hold.word)
        unchanged = _adv12_stat(layout, "data") == before
        owner_level = {
            "word": word,
            "spawns": recorder.spawns,
            "forks": recorder.forks,
            "data_entries": _adv12_entries(data),
            "data_identity": "UNCHANGED" if unchanged else "CHANGED",
        }
        sbgk, bite = _adv12_sbgk(image, kernel, state, data, held, plan)
        observations["C-SB-ADV12-1"] = sbgk
        _adv12_step(kernel, origin, "C-SB-ADV12-1", sbgk)
        assert observations["C-SB-ADV12-1"] == {
            "first_start": {
                "key": "HEX64_NONZERO",
                "spawns": [["sbgk", "keygen"], ["sbgk", "derive"]],
                "forks": [["track_pidfd"], ["track_pidfd"]],
            },
            "custody": {
                "sb": [0, 0, 493, ["keys", "trust"]],
                "keys": [0, 0, 457, ["sbgk"]],
                "keys/sbgk": [0, 1011, 488, ["sbgk.key"]],
                "sbgk.key": [1011, 1011, 384, 1, 32],
                "trust": [0, 0, 448, ["sbgk.identity"]],
                "sbgk.identity": [0, 0, 256, 1, 149, "ENCODED"],
            },
            "probes": ["open_key", "stat_key", "list_keys", "open_identity"],
            "observers": {
                "1000": ["EACCES", "EACCES", "EACCES", "EACCES"],
                "1010": ["EACCES", "EACCES", "EACCES", "EACCES"],
                "1011": ["OK", "OK", "EACCES", "EACCES"],
                "1012": ["EACCES", "EACCES", "EACCES", "EACCES"],
                "1013": ["EACCES", "EACCES", "EACCES", "EACCES"],
            },
            "observer_process": [
                {
                    "caps": [0, 0, 0, 0, 0],
                    "fds": [0, 1, 2, 3, 4],
                    "groups": [],
                    "identity": "OBSERVER_UID_GID",
                    "nnp": 1,
                }
            ],
            "restart": {
                "key": "SAME",
                "spawns": [["sbgk", "derive"]],
                "forks": [["track_pidfd"]],
                "key_identity": "UNCHANGED",
                "key_directory": "UNCHANGED",
                "identity_record": "UNCHANGED",
            },
        }
        # C-SB-ADV12-2 (2b): the real unmounted --serve-sbox gate on trader-test's own procfs.
        environment = {
            "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "HOME": "/",
        }
        literal = _adv12_absent(Path("/data/sb"))
        prepared = _adv12_exec(("--prepare-role", "sbox"), environment, fd3=False)
        served = _adv12_exec(("--serve-sbox",), environment, fd3=True)
        served_mounts = _adv12_mounts(kernel)
        observations["C-SB-ADV12-2"] = {
            "owner_level": owner_level,
            "serve_sbox": {
                "prepare_exit": prepared[0],
                "exit": served[0],
                "stderr": served[1],
                "fd3": "DEV_NULL_RDONLY",
                "literal_data_sb": {
                    "uncapped_before_drop": uncapped[0],
                    "capped": [literal, _adv12_absent(Path("/data/sb"))],
                },
            },
            "data_parent": cofactor,
            "mount_census": {
                "uncapped_before_drop": mounts[1],
                "capped_after_serve": served_mounts[1],
            },
            "mount_table": "UNCHANGED" if served_mounts[0] == mounts[0] else "CHANGED",
            "route_b_mounted_contrast": "OPEN",
        }
        _adv12_step(kernel, origin, "C-SB-ADV12-2", observations["C-SB-ADV12-2"])
        # The capped words are the measured trader-test answers under a parent that capped Root
        # cannot search (EACCES, DENIED); absence is proven only by the uncapped words.
        assert observations["C-SB-ADV12-2"] == {
            "owner_level": {
                "word": "MISSING_IDENTITY",
                "spawns": [],
                "forks": [],
                "data_entries": [],
                "data_identity": "UNCHANGED",
            },
            "serve_sbox": {
                "prepare_exit": 0,
                "exit": 78,
                "stderr": ["SBOX_UNRESTORED_MOUNT", "IMAGE operation refused"],
                "fd3": "DEV_NULL_RDONLY",
                "literal_data_sb": {
                    "uncapped_before_drop": "ABSENT",
                    "capped": ["EACCES", "EACCES"],
                },
            },
            "data_parent": "DENIED",
            "mount_census": {
                "uncapped_before_drop": ["UNMOUNTED", "UNMOUNTED"],
                "capped_after_serve": ["UNMOUNTED", "UNMOUNTED"],
            },
            "mount_table": "UNCHANGED",
            "route_b_mounted_contrast": "OPEN",
        }
        custodian, setup, frozen = _adv12_bench(image, kernel, state, data, held, plan)
        observations["C-SB-ADV12-4"] = custodian
        _adv12_step(kernel, origin, "C-SB-ADV12-4", custodian)
        assert observations["C-SB-ADV12-4"] == {
            "spawns": [["bench", "keygen"], ["bench", "derive"]],
            "forks": [["track_pidfd"], ["private_read", "track_pidfd"]],
            "derive_private_read": "BENCH_KEY_0400",
            "custody": {
                "keys": [0, 0, 448, ["bench", "bench.identity"]],
                "keys/bench": [0, 0, 448, ["bench.key"]],
                "bench.key": [0, 0, 256, 1, 32],
                "bench.identity": [0, 0, 256, 1, 154, "ENCODED"],
            },
            "root_open_bench_key": "OK",
            "fd7_observer": {
                "exit": 0,
                "fds": [0, 1, 2, 7],
                "fd0": "CHR",
                "fd1_fd2": "SAME_FIFO",
                "fd7": ["REG", 0, 0, 256, 32, "O_RDONLY", "BENCH_KEY"],
                "open_by_name": "EACCES",
                "uid": [1210, 1210, 1210],
                "gid": [1210, 1210, 1210],
                "groups": [],
                "caps": [0, 0, 0, 0, 0],
                "nnp": 1,
            },
            "probes": ["open_key", "stat_key", "open_identity"],
            "observers": {
                "1201": ["EACCES", "EACCES", "EACCES"],
                "1202": ["EACCES", "EACCES", "EACCES"],
                "1203": ["EACCES", "EACCES", "EACCES"],
                "1204": ["EACCES", "EACCES", "EACCES"],
                "1205": ["EACCES", "EACCES", "EACCES"],
                "1206": ["EACCES", "EACCES", "EACCES"],
                "1221": ["EACCES", "EACCES", "EACCES"],
                "1222": ["EACCES", "EACCES", "EACCES"],
                "1223": ["EACCES", "EACCES", "EACCES"],
                "1224": ["EACCES", "EACCES", "EACCES"],
                "1225": ["EACCES", "EACCES", "EACCES"],
                "1226": ["EACCES", "EACCES", "EACCES"],
                "1210": ["EACCES", "EACCES", "EACCES"],
            },
            "observer_process": [
                {
                    "caps": [0, 0, 0, 0, 0],
                    "fds": [0, 1, 2, 3, 4],
                    "groups": [],
                    "identity": "OBSERVER_UID_GID",
                    "nnp": 1,
                }
            ],
        }
        observations["C-WS-ADV12-1"] = setup
        _adv12_step(kernel, origin, "C-WS-ADV12-1", setup)
        assert observations["C-WS-ADV12-1"] == {
            "grade": "ROUTE_A_SETUP_COMPONENT_ONLY",
            "first_start": {
                "key": "HEX64_NONZERO",
                "export": [0, 0, 292, 1, 154, "EQUALS_OWNER_RECORD"],
                "si_out_entries": ["bench.identity"],
            },
            "restart": {
                "key": "SAME",
                "spawns": [["bench", "derive"]],
                "forks": [["private_read", "track_pidfd"]],
                "key_identity": "UNCHANGED",
                "identity_record": "UNCHANGED",
                "export": "UNCHANGED",
            },
        }
        observations["C-WS-ADV12-3"] = frozen
        _adv12_step(kernel, origin, "C-WS-ADV12-3", frozen)
        assert observations["C-WS-ADV12-3"] == {
            "word": "FROZEN_KEY_MISSING",
            "spawns": [],
            "forks": [],
            "si_entries": [],
            "export": "UNCHANGED",
            "si_out_entries": ["bench.identity"],
        }
        # C-WS-ADV12-5: the variable name alone refuses, before every mount or kernel step.
        placeholder = "PUBLIC-SI9-ROUTE-A-NOT-A-KEY"
        literals = [_adv12_absent(Path("/data/si")), _adv12_absent(Path("/data/si-out"))]
        variants: tuple[tuple[str, dict[str, str]], ...] = (
            ("vault_key", {"TRADER_VAULT_KEY": placeholder}),
            ("vault_key_next", {"TRADER_VAULT_KEY_NEXT": placeholder}),
            ("no_key_counter", {}),
        )
        runs: dict[str, object] = {}
        prepares: list[int] = []
        lines: list[str] = []
        for label, extra in variants:
            prepares.append(_adv12_exec(("--prepare-role", "workshop"), environment, fd3=False)[0])
            code, output = _adv12_exec(("--serve-workshop",), environment | extra, fd3=False)
            runs[label] = [code, output]
            lines.extend(output)
        workshop_mounts = _adv12_mounts(kernel)
        observations["C-WS-ADV12-5"] = {
            **runs,
            "prepare_exits": prepares,
            "literal_data_si": {
                "uncapped_before_drop": uncapped[1],
                "capped": [literals[0], _adv12_absent(Path("/data/si"))],
            },
            "literal_data_si_out": {
                "uncapped_before_drop": uncapped[2],
                "capped": [literals[1], _adv12_absent(Path("/data/si-out"))],
            },
            "mount_census": workshop_mounts[1],
            "mount_table": "UNCHANGED" if workshop_mounts[0] == mounts[0] else "CHANGED",
            "placeholder_reported": any(placeholder in line for line in lines),
        }
        _adv12_step(kernel, origin, "C-WS-ADV12-5", observations["C-WS-ADV12-5"])
        assert observations["C-WS-ADV12-5"] == {
            "vault_key": [78, ["WORKSHOP_VAULT_KEY_REFUSED"]],
            "vault_key_next": [78, ["WORKSHOP_VAULT_KEY_REFUSED"]],
            "no_key_counter": [78, ["WORKSHOP_UNRESTORED_MOUNT"]],
            "prepare_exits": [0, 0, 0],
            "literal_data_si": {"uncapped_before_drop": "ABSENT", "capped": ["EACCES", "EACCES"]},
            "literal_data_si_out": {
                "uncapped_before_drop": "ABSENT",
                "capped": ["EACCES", "EACCES"],
            },
            "mount_census": ["UNMOUNTED", "UNMOUNTED"],
            "mount_table": "UNCHANGED",
            "placeholder_reported": False,
        }
        # Exact recorded names only, leaves first; any foreign or changed entry stays retained.
        _adv12_unwind(plan)
        assert _adv12_entries(layout) == []
        observations["C-SB-ADV12-3"] = {
            "dropped": ["CAP_DAC_OVERRIDE", "CAP_DAC_READ_SEARCH"],
            "after_drop": after_drop,
            "at_end": _adv12_dac_bits(),
            "sbgk_key_open": bite,
        }
        _adv12_step(kernel, origin, "C-SB-ADV12-3", observations["C-SB-ADV12-3"])
        assert observations["C-SB-ADV12-3"] == {
            "dropped": ["CAP_DAC_OVERRIDE", "CAP_DAC_READ_SEARCH"],
            "after_drop": [0, 0, 0, 0, 0],
            "at_end": [0, 0, 0, 0, 0],
            "sbgk_key_open": "EACCES",
        }
    except BaseException as error:
        # Before os._exit: one bounded diagnostic, then this child's own recorded names only,
        # through the still-held parent fds; an unrecorded or changed entry stays retained.
        try:
            _adv12_failed(kernel, origin, error)
        finally:
            try:
                _adv12_unwind(plan)
            finally:
                _adv12_step(kernel, origin, "UNWIND", {"retained_rows": len(plan)})
        raise
    finally:
        for fd in reversed(held):
            os.close(fd)
    receipt = {
        "format": "linux-gate.adv12-observations.v1",
        "root_initial_dac_caps": dac,
        "observations": observations,
    }
    raw = json.dumps(receipt, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    encoded = raw.encode("ascii")
    assert len(encoded) <= 4096
    assert os.write(report_fd, encoded) == len(encoded)


# --- ordinary DATA tests ----------------------------------------------------------------------

_CONTROLS = (
    "C-SB-ADV12-1",
    "C-SB-ADV12-2",
    "C-SB-ADV12-3",
    "C-SB-ADV12-4",
    "C-WS-ADV12-1",
    "C-WS-ADV12-3",
    "C-WS-ADV12-5",
)


def _oracle_tree() -> ast.Module:
    return ast.parse(Path(__file__).read_text(encoding="utf-8"))


def _oracle_literals() -> dict[str, Any]:
    """Each control's closed literal, from the native entry's own ``observations[id] ==``."""
    entry = next(
        node
        for node in _oracle_tree().body
        if isinstance(node, ast.FunctionDef) and node.name == "_root_adv12_controls"
    )
    found: dict[str, Any] = {}
    for node in ast.walk(entry):
        if (
            isinstance(node, ast.Assert)
            and isinstance(node.test, ast.Compare)
            and isinstance(node.test.left, ast.Subscript)
            and isinstance(node.test.left.value, ast.Name)
            and node.test.left.value.id == "observations"
            and isinstance(node.test.left.slice, ast.Constant)
            and isinstance(node.test.ops[0], ast.Eq)
        ):
            control = str(node.test.left.slice.value)
            assert control not in found
            found[control] = ast.literal_eval(node.test.comparators[0])
    return found


def _module_literal(path: Path, name: str) -> object:
    """One module-level literal of an IMAGE source, read statically (never imported)."""
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.AnnAssign) and ast.unparse(node.target) == name and node.value:
            return ast.literal_eval(node.value)
        if isinstance(node, ast.Assign) and [ast.unparse(item) for item in node.targets] == [name]:
            return ast.literal_eval(node.value)
    raise AssertionError(name)


def test_native_literals_follow_the_kernel_and_owner_rows_and_fit_the_receipt_bound() -> None:
    """Static DATA: the oracle's FD7/words follow the IMAGE literals and the kernel keeps no Part B
    service row; no native fact."""
    owner = ROOT / "deploy/router/adv12_keyowner.py"
    assert _module_literal(owner, "SBGK_UID") == 1011
    assert _module_literal(owner, "BENCH_UID") == 1210
    assert _module_literal(owner, "PRIVATE_READ_FD") == 7
    assert _module_literal(owner, "PYTHON") == "/opt/sbox-bootstrap/venv/bin/python"
    kernel = ROOT / "deploy/router/supervisor.py"
    assert _module_literal(kernel, "PRIVATE_READ_FD") == 7
    rows = next(
        node.value
        for node in ast.parse(kernel.read_text(encoding="utf-8")).body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == "_UIDS"
    )
    assert isinstance(rows, ast.Dict)
    literal = {
        ast.literal_eval(key): ast.literal_eval(value)
        for key, value in zip(rows.keys, rows.values, strict=True)
        if isinstance(key, ast.Constant) and isinstance(value, ast.Constant)
    }
    # P6S-16 (1a2c2d1983) removed Part B: the kernel declares no sbgk 1011 or bench 1210 row and
    # the IMAGE has no such user. The oracle's 1011/1210 observers below therefore follow no IMAGE
    # row; the ADV-12 native case retires with route B (P6S-18, after P6S-27).
    assert literal["sbox"] == 1010
    assert "sbgk" not in literal
    assert "bench" not in literal
    observations = _oracle_literals()
    assert tuple(sorted(observations)) == _CONTROLS
    assert observations["C-SB-ADV12-1"]["observers"]["1011"] == ["OK", "OK", "EACCES", "EACCES"]
    assert set(observations["C-SB-ADV12-4"]["observers"]) == {
        str(uid) for uid in (*range(1201, 1207), *range(1221, 1227), 1210)
    }
    assert observations["C-SB-ADV12-4"]["fd7_observer"]["fds"] == [0, 1, 2, 7]
    # Q1: absence only from the uncapped words; a capped word is pinned as measured and is
    # never ABSENT under the DENIED cofactor; a REFUSED census never stands for UNMOUNTED.
    sbox, workshop = observations["C-SB-ADV12-2"], observations["C-WS-ADV12-5"]
    literals = (
        sbox["serve_sbox"]["literal_data_sb"],
        workshop["literal_data_si"],
        workshop["literal_data_si_out"],
    )
    for row in literals:
        assert set(row) == {"uncapped_before_drop", "capped"}
        assert row["uncapped_before_drop"] == "ABSENT"
        assert row["capped"] == ["EACCES", "EACCES"]
    assert sbox["data_parent"] == "DENIED"
    census = [
        *sbox["mount_census"]["uncapped_before_drop"],
        *sbox["mount_census"]["capped_after_serve"],
    ]
    assert census + workshop["mount_census"] == ["UNMOUNTED"] * 6
    assert sbox["mount_table"] == workshop["mount_table"] == "UNCHANGED"
    for dac in ("PRESENT", "ABSENT"):
        receipt = {
            "format": "linux-gate.adv12-observations.v1",
            "root_initial_dac_caps": dac,
            "observations": observations,
        }
        raw = json.dumps(receipt, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        assert len(raw.encode("ascii")) <= 4096  # One atomic write below the checked capacity.


def test_native_oracle_functions_are_plain_uncollected_and_have_no_entry() -> None:
    tree = _oracle_tree()
    native = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and (node.name.startswith("_adv12_") or node.name == "_root_adv12_controls")
    ]
    assert native
    assert all(not node.decorator_list for node in native)
    assert not any(node.name.startswith("test_") for node in native)
    assert not any(
        isinstance(node, ast.If) and "__main__" in ast.unparse(node.test) for node in tree.body
    )
    observer = next(
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and [ast.unparse(item) for item in node.targets] == ["program"]
    )
    assert isinstance(observer, ast.Constant)
    assert isinstance(observer.value, str)
    # The FD7 observer only fstat()s and fcntl()s its descriptors: it never reads a key byte.
    assert "read(" not in observer.value
    assert "fcntl.F_GETFL" in observer.value


def _native_entry() -> ast.FunctionDef:
    return next(
        node
        for node in _oracle_tree().body
        if isinstance(node, ast.FunctionDef) and node.name == "_root_adv12_controls"
    )


def test_native_entry_proves_uncapped_absence_before_the_drop_and_unwinds_before_exit() -> None:
    """Static DATA (lesson 75, Q3/Q4): preconditions first, own exact names unwound on failure."""
    entry = _native_entry()
    body = [ast.unparse(node) for node in entry.body]
    drop = body.index("after_drop = _adv12_drop_dac()")
    for statement in (
        "uncapped = [_adv12_absent(path) for path in production]",
        "cofactor, parent_row = _adv12_parent(Path('/data'))",
        "mounts = _adv12_mounts(kernel)",
        "assert uncapped == ['ABSENT', 'ABSENT', 'ABSENT']",
        "plan: list[tuple[int, str, tuple[int, ...]]] = []",
    ):
        assert statement in body
    first = min(
        body.index(statement)
        for statement in body
        if statement.startswith(("uncapped =", "cofactor,", "mounts ="))
    )
    assert first < body.index("assert uncapped == ['ABSENT', 'ABSENT', 'ABSENT']") < drop
    assert body.index("layout = _adv12_open(None, str(LAYOUT))") > drop
    (trial,) = [node for node in entry.body if isinstance(node, ast.Try)]
    # The plan exists before the first recorded effect, so the handler can always unwind it.
    assert drop < body.index("plan: list[tuple[int, str, tuple[int, ...]]] = []")
    assert body.index("plan: list[tuple[int, str, tuple[int, ...]]] = []") < entry.body.index(trial)
    (handler,) = trial.handlers
    assert handler.type is not None
    assert ast.unparse(handler.type) == "BaseException"
    last = handler.body[-1]
    assert isinstance(last, ast.Raise)
    assert last.exc is None  # The original failure still ends the child nonzero.
    calls = sorted(
        (node for node in ast.walk(handler) if isinstance(node, ast.Call)),
        key=lambda node: (node.lineno, node.col_offset),
    )
    names = [ast.unparse(node.func) for node in calls]
    assert [name for name in names if name.startswith("_adv12_")] == [
        "_adv12_failed",
        "_adv12_unwind",
        "_adv12_step",
    ]
    assert [ast.unparse(node) for node in trial.finalbody] == [
        "for fd in reversed(held):\n    os.close(fd)"
    ]


@pytest.mark.parametrize("name", ["_adv12_sbgk", "_adv12_bench"])
def test_layout_rows_are_recorded_before_the_first_byte_read(name: str) -> None:
    """Static DATA (Root Q4): after the last create/open only stats and bookkeeping precede the
    first byte read, every row is recorded before that read and the plan never grows after it,
    so a failed read unwinds every created name."""
    function = next(
        node
        for node in _oracle_tree().body
        if isinstance(node, ast.FunctionDef) and node.name == name
    )
    body = function.body[1:]  # After the docstring.

    def calls(node: ast.AST) -> set[str]:
        return {ast.unparse(call.func) for call in ast.walk(node) if isinstance(call, ast.Call)}

    first_read = next(index for index, node in enumerate(body) if "_adv12_bytes" in calls(node))
    effects = {"_adv12_mkdir", "_adv12_open", "owner.ensure_identity", "owner.workshop_first_start"}
    last_effect = max(
        index for index, node in enumerate(body[:first_read]) if calls(node) & effects
    )
    recorded = [
        index
        for index, node in enumerate(body[:first_read])
        if calls(node) & {"plan.append", "plan.extend"}
    ]
    assert recorded
    assert max(recorded) > last_effect
    bookkeeping = {"_adv12_stat", "plan.append", "plan.extend", "reversed", "held.append"}
    for node in body[last_effect + 1 : first_read]:
        assert calls(node) <= bookkeeping, ast.unparse(node)
    growth = {"plan.append", "plan.extend", "plan.insert"}
    later = [ast.unparse(node) for node in body[first_read:] if calls(node) & growth]
    assert later == []  # After the first byte read the plan only shrinks.


def test_unwind_retires_newest_first_and_keeps_every_row_from_the_first_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DATA rows only: a row leaves the plan after its retirement returned, never before."""
    retired: list[tuple[int, str, tuple[int, ...]]] = []

    def retire(directory: int, name: str, expected: tuple[int, ...]) -> None:
        if name == "changed":
            raise AssertionError  # DATA stand-in for a changed recorded identity.
        retired.append((directory, name, expected))

    monkeypatch.setitem(globals(), "_adv12_retire", retire)
    plan: list[tuple[int, str, tuple[int, ...]]] = [
        (3, "data", (1,)),
        (4, "changed", (2,)),
        (5, "keys", (3,)),
        (6, "leaf", (4,)),
    ]
    with pytest.raises(AssertionError):
        _adv12_unwind(plan)
    assert retired == [(6, "leaf", (4,)), (5, "keys", (3,))]
    assert plan == [(3, "data", (1,)), (4, "changed", (2,))]  # Retained, never skipped past.
    plan.pop()
    _adv12_unwind(plan)
    assert retired == [(6, "leaf", (4,)), (5, "keys", (3,)), (3, "data", (1,))]
    assert plan == []


class _DataHoldError(Exception):
    """DATA stand-in for an owner refusal: a word plus a payload that must never be printed."""

    def __init__(self, word: object) -> None:
        super().__init__("PRIVATE PAYLOAD /data/sb")
        self.word = word


def _data_kernel() -> types.ModuleType:
    clock = types.SimpleNamespace(mono_ns=lambda: 7_000_000)
    return cast("types.ModuleType", types.SimpleNamespace(NativeClock=clock))


def _data_hold(word: object) -> None:
    raise _DataHoldError(word)


@pytest.mark.parametrize(
    ("word", "fixed"),
    [
        ("MISSING_IDENTITY", "MISSING_IDENTITY"),
        ("lower_case", ""),
        ("A" * 65, ""),
        ("A" * 64, "A" * 64),
        ("SBOX /DATA/SB", ""),
        ("SBOX-KEY", ""),
        ("ÄRGER", ""),
        ("", ""),
        (7, ""),
        (None, ""),
    ],
)
def test_failed_line_carries_only_class_oracle_line_and_a_closed_word(
    capsys: pytest.CaptureFixture[str], word: object, fixed: str
) -> None:
    caught: BaseException | None = None
    try:
        _data_hold(word)
    except _DataHoldError as error:
        caught = error
    assert caught is not None
    trace = caught.__traceback__
    assert trace is not None
    while trace.tb_next is not None:  # The innermost frame of this one source file.
        trace = trace.tb_next
    line = trace.tb_lineno
    source = Path(__file__).read_text(encoding="utf-8").splitlines()
    assert source[line - 1].strip() == "raise _DataHoldError(word)"
    _adv12_failed(_data_kernel(), 2_000_000, caught)
    printed = capsys.readouterr().out
    expected = json.dumps(["_DataHoldError", line, fixed], separators=(",", ":"))
    assert printed == "ADV12-OBSERVED FAILED 5ms " + expected + "\n"
    assert "PRIVATE" not in printed
    assert "/data" not in printed


def test_failed_line_names_the_innermost_oracle_frame(capsys: pytest.CaptureFixture[str]) -> None:
    info = types.SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_uid=0, st_gid=0)
    caught: BaseException | None = None
    try:
        _adv12_parent(cast("Path", types.SimpleNamespace(lstat=lambda: info)))
    except AssertionError as error:
        caught = error
    assert caught is not None
    _adv12_failed(_data_kernel(), 0, caught)
    kind, line, fixed = json.loads(capsys.readouterr().out.split(" ", 3)[3])
    assert (kind, fixed) == ("AssertionError", "")
    source = Path(__file__).read_text(encoding="utf-8").splitlines()
    assert source[line - 1].strip() == "assert stat.S_ISDIR(info.st_mode)"


@pytest.mark.parametrize(
    ("owner", "group", "groups", "mode", "word"),
    [
        (0, 0, [], 0o700, "GRANTED"),
        (1000, 0, [], 0o750, "GRANTED"),
        (1000, 1000, [1000], 0o710, "GRANTED"),
        (1000, 1000, [], 0o701, "GRANTED"),
        (1000, 1000, [], 0o770, "DENIED"),
        (0, 1000, [], 0o077, "DENIED"),
        (1000, 0, [], 0o707, "DENIED"),
    ],
)
def test_parent_cofactor_follows_the_kernel_owner_group_other_order(
    monkeypatch: pytest.MonkeyPatch,
    owner: int,
    group: int,
    groups: list[int],
    mode: int,
    word: str,
) -> None:
    """DATA ids and metadata only (Root 0/0 without DAC caps); never a native /data fact."""
    ids = types.SimpleNamespace(geteuid=lambda: 0, getegid=lambda: 0, getgroups=lambda: groups)
    monkeypatch.setitem(globals(), "os", ids)
    info = types.SimpleNamespace(st_mode=stat.S_IFDIR | mode, st_uid=owner, st_gid=group)
    path = cast("Path", types.SimpleNamespace(lstat=lambda: info))
    assert _adv12_parent(path) == (word, [owner, group, mode])


class _DataRefusalError(Exception):
    """DATA stand-in for the kernel's SupervisorError."""


def _data_census(outcome: bool | BaseException) -> Any:
    def observe() -> bool:
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    return observe


@pytest.mark.parametrize(
    ("sbox", "workshop", "words"),
    [
        (True, False, ["MOUNTED", "UNMOUNTED"]),
        (False, False, ["UNMOUNTED", "UNMOUNTED"]),
        (OSError(errno.EACCES, "DATA"), False, ["REFUSED", "UNMOUNTED"]),
        (False, _DataRefusalError("DATA"), ["UNMOUNTED", "REFUSED"]),
    ],
)
def test_mount_census_reads_the_whole_table_and_keeps_refused_distinct_from_unmounted(
    monkeypatch: pytest.MonkeyPatch,
    sbox: bool | BaseException,
    workshop: bool | BaseException,
    words: list[str],
) -> None:
    """Q3: the IMAGE's UNRESTORED folding is split; REFUSED never qualifies as UNMOUNTED."""
    events: list[tuple[object, ...]] = []

    def opened(path: str, flags: int) -> int:
        events.append(("open", path, flags))
        return 41

    def drained(fd: int, limit: int) -> bytes:
        events.append(("drain", fd, limit))
        return b"DATA MOUNT TABLE"

    def closed(fd: int) -> None:
        events.append(("close", fd))

    fake = types.SimpleNamespace(O_RDONLY=1, O_CLOEXEC=2, open=opened, close=closed)
    monkeypatch.setitem(globals(), "os", fake)
    monkeypatch.setitem(globals(), "_adv12_drain", drained)
    kernel = types.SimpleNamespace(
        SupervisorError=_DataRefusalError,
        sbox_mount_observation=_data_census(sbox),
        workshop_mount_observation=_data_census(workshop),
    )
    table, census = _adv12_mounts(cast("types.ModuleType", kernel))
    assert (table, census) == (b"DATA MOUNT TABLE", words)
    assert events == [
        ("open", "/proc/self/mountinfo", 3),
        ("drain", 41, 1 << 20),
        ("close", 41),
    ]


def test_mount_census_never_folds_an_unknown_error(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = types.SimpleNamespace(O_RDONLY=0, O_CLOEXEC=0, open=lambda *_: 41, close=lambda _: None)
    monkeypatch.setitem(globals(), "os", fake)
    monkeypatch.setitem(globals(), "_adv12_drain", lambda *_: b"DATA")
    kernel = types.SimpleNamespace(
        SupervisorError=_DataRefusalError,
        sbox_mount_observation=_data_census(RuntimeError("DATA")),
        workshop_mount_observation=_data_census(outcome=False),
    )
    with pytest.raises(RuntimeError):
        _adv12_mounts(cast("types.ModuleType", kernel))
