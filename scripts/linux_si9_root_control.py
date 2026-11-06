"""One governed test-only Root control; no command, path, descriptor or payload API.

This public KAT proves a native UID transition and FIFO custody only. It does not
initialize a vault or establish any production Role, installation or key authority.
"""

import ctypes
import errno
import fnmatch
import hashlib
import json
import os
import select
import signal
import stat
import sys
import time
from contextlib import suppress
from pathlib import Path, PurePosixPath
from typing import Any, cast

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


# This second purpose uses DATA identity, never a provider/account/approval declaration.
ROLE_CASE = "sbox-installed-role"
ROLE_PAYLOAD_FORMAT = "linux-gate.sbox-role-payload.v1"
ROLE_FORMAT = "linux-gate.root-control.sbox-installed-role.v1"
ROLE_SECONDS = 180
ROLE_PAYLOAD_NAMES = frozenset(
    {
        "safebox.lock",
        "source.json",
        "trader_safebox_bootstrap-0-py3-none-any.whl",
        "cffi-2.1.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.whl",
        "cryptography-50.0.2-cp311-abi3-manylinux_2_34_aarch64.whl",
        "pycparser-3.0-py3-none-any.whl",
        "websockets-17.2-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl",
    }
)
ROLE_LIBRARY_MODES = {
    "supervisor.py": 0o644,
    "supervisor_image.py": 0o644,
    "brain_spawn_helper.py": 0o644,
    "brain_root_policy.py": 0o644,
    "brain_release.py": 0o644,
    "brain_account_operations.py": 0o644,
    "brain_account_homes.py": 0o555,
    "brain_clock_probe.py": 0o555,
    "brain_startup.py": 0o644,
    "brain_runtime_policy.py": 0o644,
    "brain_startup_coordinator.py": 0o644,
}
ROLE_REQUIRED_SOURCE = frozenset(
    {
        "scripts/linux_gate.py",
        "scripts/linux_si9_root_control.py",
        "scripts/deploy/build_sbox_bootstrap.py",
        "deploy/router/release_manifest.py",
        "deps/locks/safebox.lock",
        "deploy/router/Dockerfile",
        "tests/unit/deploy/test_safebox_role.py",
        "src/trader_safebox/__init__.py",
        "src/trader_safebox/bootstrap.py",
        "src/trader_safebox/sbx.py",
        "src/trader_safebox/data/MANIFEST.toml",
        *("deploy/router/" + name for name in ROLE_LIBRARY_MODES),
    }
)

# Finite test-courier bounds, not product SOURCE/SIZE or financial limits.
ROLE_MANIFEST_LIMIT = 2 * 1024 * 1024
ROLE_ARTIFACT_LIMIT = 32 * 1024 * 1024
ROLE_FILE_COUNT_LIMIT = 20_000
ROLE_FILE_MODE = 0o444


def _role_hex(value: object, size: int = 64) -> bool:
    return type(value) is str and len(value) == size and all(c in "0123456789abcdef" for c in value)


def _role_source_name(value: object) -> bool:
    if (
        type(value) is not str
        or not value
        or not value.isprintable()
        or "\\" in value
        or "\x00" in value
    ):
        return False
    parts = value.split("/")
    if any(part in {"", ".", "..", ".cache", ".git", "__pycache__"} for part in parts):
        return False
    if PurePosixPath(value).is_absolute():
        return False
    # These names never enter the original governed source snapshot either.
    return not any(
        fnmatch.fnmatchcase(parts[-1].lower(), pattern)
        for pattern in (
            ".env",
            ".env.*",
            "*.pem",
            "*.key",
            "bootstrap.toml",
            "tokens.[jtyic]*",
        )
    )


def _role_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


def role_payload_document(raw: bytes) -> dict[str, Any]:
    """Strict finite DATA codec; no positive Root/runtime authority is accepted here."""
    require(type(raw) is bytes and 0 < len(raw) <= ROLE_MANIFEST_LIMIT)
    try:
        body = json.loads(raw, object_pairs_hook=_role_pairs)
    except (ValueError, UnicodeError) as error:
        raise ControlError("SBOX_ROLE_PAYLOAD_INVALID") from error
    require(
        type(body) is dict
        and set(body)
        == {
            "format",
            "head",
            "source_archive_sha256",
            "source_files",
            "source_sha256",
            "artifacts",
        }
    )
    require(body["format"] == ROLE_PAYLOAD_FORMAT)
    require(_role_hex(body["head"], 40) and _role_hex(body["source_archive_sha256"]))
    sources, artifacts = body["source_files"], body["artifacts"]
    require(type(sources) is dict and 0 < len(sources) <= ROLE_FILE_COUNT_LIMIT)
    require(set(sources) >= ROLE_REQUIRED_SOURCE)
    require(all(_role_source_name(name) and _role_hex(pin) for name, pin in sources.items()))
    source_bytes = json.dumps(sources, sort_keys=True, separators=(",", ":")).encode("ascii")
    require(body["source_sha256"] == hashlib.sha256(source_bytes).hexdigest())
    require(type(artifacts) is dict and set(artifacts) == ROLE_PAYLOAD_NAMES)
    for row in artifacts.values():
        require(type(row) is dict and set(row) == {"sha256", "size"})
        require(_role_hex(row["sha256"]))
        require(type(row["size"]) is int and 0 < row["size"] <= ROLE_ARTIFACT_LIMIT)
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )
    require(raw == canonical)
    return cast("dict[str, Any]", body)


def _role_file_bytes(directory_fd: int, name: str, limit: int) -> bytes:
    """Capture a fixed Root-owned single-link file once, with held-FD/path checks."""
    require(name and "/" not in name and "\\" not in name and name not in {".", ".."})
    fd = os.open(
        name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory_fd
    )
    try:
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and before.st_uid == 0 and before.st_gid == 0)
        require(before.st_nlink == 1 and stat.S_IMODE(before.st_mode) == ROLE_FILE_MODE)
        require(0 <= before.st_size <= limit)
        chunks: list[bytes] = []
        count = 0
        while True:
            block = os.read(fd, min(65536, limit + 1 - count))
            if not block:
                break
            chunks.append(block)
            count += len(block)
            require(count <= limit)
        fields = (
            "st_dev",
            "st_ino",
            "st_mode",
            "st_uid",
            "st_gid",
            "st_nlink",
            "st_size",
            "st_mtime_ns",
            "st_ctime_ns",
        )
        identity = tuple(getattr(before, key) for key in fields)
        require(
            all(
                tuple(getattr(info, key) for key in fields) == identity
                for info in (
                    os.fstat(fd),
                    os.stat(name, dir_fd=directory_fd, follow_symlinks=False),
                )
            )
        )
        require(count == before.st_size)
        return b"".join(chunks)
    finally:
        os.close(fd)


class _OwnedPrefix:
    """One freshly created directory, never adoption of an existing global prefix.

    The closed Root entry verifies its native ancestors first. Same-UID tests may
    exercise this private resource primitive; that is not a Root authority fact.
    """

    def __init__(self, parent_fd: int, name: str) -> None:
        require(name not in {"", ".", ".."} and "/" not in name and "\\" not in name)
        self.parent_fd = os.dup(parent_fd)
        self.name = name
        self.fd = -1
        self.created = False
        self.root_attributes: tuple[int, int, int] | None = None
        self.identity: tuple[int, int] | None = None
        self.entries: dict[str, tuple[tuple[int, ...], str | None]] | None = None

    def create(self) -> None:
        require(not self.created and self.fd < 0)
        os.mkdir(self.name, mode=0o700, dir_fd=self.parent_fd)
        self.created = True
        info = os.stat(self.name, dir_fd=self.parent_fd, follow_symlinks=False)
        self.identity = (info.st_dev, info.st_ino)
        self.fd = os.open(
            self.name,
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=self.parent_fd,
        )
        self._check_root()

    def _check_root(self) -> None:
        require(self.created and self.fd >= 0 and self.identity is not None)
        actual = os.fstat(self.fd)
        current = os.stat(self.name, dir_fd=self.parent_fd, follow_symlinks=False)
        require(stat.S_ISDIR(actual.st_mode) and stat.S_ISDIR(current.st_mode))
        require((actual.st_dev, actual.st_ino) == self.identity)
        require((current.st_dev, current.st_ino) == self.identity)
        if self.root_attributes is not None:
            require((actual.st_mode, actual.st_uid, actual.st_gid) == self.root_attributes)
            require((current.st_mode, current.st_uid, current.st_gid) == self.root_attributes)

    @staticmethod
    def _identity(info: os.stat_result) -> tuple[int, ...]:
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

    def _walk(
        self, directory: int, prefix: str = ""
    ) -> dict[str, tuple[tuple[int, ...], str | None]]:
        result: dict[str, tuple[tuple[int, ...], str | None]] = {}
        for name in sorted(os.listdir(directory)):
            require(name not in {"", ".", ".."} and "/" not in name)
            relative = prefix + name
            before = os.stat(name, dir_fd=directory, follow_symlinks=False)
            identity = self._identity(before)
            digest: str | None = None
            if stat.S_ISDIR(before.st_mode):
                fd = os.open(
                    name,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                    dir_fd=directory,
                )
                try:
                    require(self._identity(os.fstat(fd)) == identity)
                    result.update(self._walk(fd, relative + "/"))
                finally:
                    os.close(fd)
            elif stat.S_ISREG(before.st_mode):
                require(before.st_nlink == 1 and before.st_size <= ROLE_ARTIFACT_LIMIT)
                fd = os.open(
                    name,
                    os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                    dir_fd=directory,
                )
                try:
                    require(self._identity(os.fstat(fd)) == identity)
                    checksum = hashlib.sha256()
                    while block := os.read(fd, 65536):
                        checksum.update(block)
                    require(self._identity(os.fstat(fd)) == identity)
                    digest = checksum.hexdigest()
                finally:
                    os.close(fd)
            elif stat.S_ISLNK(before.st_mode):
                require(before.st_nlink == 1)
                digest = os.readlink(name, dir_fd=directory)
            else:
                raise ControlError("SBOX_ROLE_UNEXPECTED_PREFIX_ENTRY")
            require(
                self._identity(os.stat(name, dir_fd=directory, follow_symlinks=False)) == identity
            )
            result[relative] = (identity, digest)
            require(len(result) <= ROLE_FILE_COUNT_LIMIT)
        return result

    def seal(self) -> None:
        """Only after the closed, trusted owning installer/Role child has been reaped."""
        self._check_root()
        require(self.entries is None)
        self.entries = self._walk(self.fd)
        info = os.fstat(self.fd)
        self.root_attributes = (info.st_mode, info.st_uid, info.st_gid)

    def remove(self) -> None:
        """Precheck the whole census; a foreign replacement/entry is left untouched."""
        self._check_root()
        entries = self.entries
        if entries is None:
            raise ControlError("SBOX_ROLE_PREFIX_NOT_SEALED")
        require(self._walk(self.fd) == entries)
        for relative in sorted(entries, key=lambda value: (-value.count("/"), value)):
            parts = relative.split("/")
            parent = os.dup(self.fd)
            try:
                for part in parts[:-1]:
                    child = os.open(
                        part,
                        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                        dir_fd=parent,
                    )
                    os.close(parent)
                    parent = child
                expected = entries[relative][0]
                actual = self._identity(os.stat(parts[-1], dir_fd=parent, follow_symlinks=False))
                # Removing our children changes directory timestamps/link counts.
                if stat.S_ISDIR(expected[2]):
                    require(actual[:5] == expected[:5])
                    os.rmdir(parts[-1], dir_fd=parent)
                else:
                    require(actual == expected)
                    os.unlink(parts[-1], dir_fd=parent)
                os.fsync(parent)
            finally:
                os.close(parent)
        self._check_root()
        os.rmdir(self.name, dir_fd=self.parent_fd)
        os.fsync(self.parent_fd)
        self.created = False

    def close(self) -> None:
        failure: OSError | None = None
        for field in ("fd", "parent_fd"):
            fd = getattr(self, field)
            setattr(self, field, -1)  # Never retry an ambiguous numeric close.
            if fd >= 0:
                try:
                    os.close(fd)
                except OSError as error:
                    failure = failure or error
        if failure is not None:
            raise ControlError("SBOX_ROLE_PREFIX_FD_RETIREMENT_UNCONFIRMED") from failure


class _RoleChildren:
    """Exclusive single-thread control process, owning only descendants it starts.

    Native waitpid proves every signalled PID is still this process's unreaped
    child. Subreaping exposes escaped descendant sessions without group guesses.
    Unavailable census or unfinished retirement is an explicit refusal.
    """

    def __init__(self) -> None:
        require(sys.platform == "linux")
        self.pid = os.getpid()
        self.previous = ctypes.c_int()
        self.enabled = False
        self.libc = ctypes.CDLL(None, use_errno=True)
        require(self.libc.prctl(37, ctypes.byref(self.previous), 0, 0, 0) == 0)
        require({path.name for path in Path("/proc/self/task").iterdir()} == {str(self.pid)})
        require(not self.children())
        require(self.libc.prctl(36, 1, 0, 0, 0) == 0)
        self.enabled = True

    def children(self) -> set[int]:
        require(os.getpid() == self.pid)
        raw = Path(f"/proc/self/task/{self.pid}/children").read_text(encoding="ascii")
        words = raw.split()
        require(all(word.isascii() and word.isdecimal() and int(word) > 0 for word in words))
        require(len(words) == len(set(words)))
        return {int(word) for word in words}

    def _signal_children(self) -> tuple[bool, OSError | ControlError | None]:
        live = False
        failure: OSError | ControlError | None = None
        for pid in self.children():
            try:
                found, _ = os.waitpid(pid, os.WNOHANG)
                if found == 0:
                    # The unreaped child PID cannot be reused between these calls.
                    os.kill(pid, signal.SIGKILL)
                    live = True
                else:
                    require(found == pid)
            except ProcessLookupError:
                live = True  # Still-owned exited children must be reaped next turn.
            except (OSError, ControlError) as error:
                failure = failure or error
        return live, failure

    def retire(self) -> None:
        """Always reap direct children; killing their parents adopts deeper descendants."""
        require(self.enabled and os.getpid() == self.pid)
        timer = -1
        failure: OSError | ControlError | None = None
        try:
            timer = _timer(2)  # Existing separate failure-containment allowance.
        except OSError as error:
            failure = error  # Still attempt actual owned kills and nonblocking reaps.
        try:
            while True:
                live, observed_failure = self._signal_children()
                failure = failure or observed_failure
                try:
                    result = os.waitid(os.P_ALL, 0, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                except ChildProcessError:
                    require(not self.children())
                    break
                if result is not None:
                    found, _ = os.waitpid(result.si_pid, os.WNOHANG)
                    require(found == result.si_pid)
                    continue
                # Never consume expiration, renew the operation, or wait without a bound.
                if timer < 0 or select.select([timer], [], [], 0)[0]:
                    raise ControlError("SBOX_ROLE_CHILD_RETIREMENT_UNCONFIRMED") from failure
                if not live:
                    require(bool(self.children()))
        finally:
            if timer >= 0:
                os.close(timer)
        if failure is not None:
            raise ControlError("SBOX_ROLE_CHILD_RETIREMENT_UNCONFIRMED") from failure
        require(self.libc.prctl(36, self.previous.value, 0, 0, 0) == 0)
        self.enabled = False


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
