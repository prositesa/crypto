
import fcntl, hashlib, importlib.util, json, os, select, stat, sys, time, re
from typing import Any, Self, cast
from pathlib import Path

RUN = "DIAG-P5-H3-KEYED-E99601-NATIVE--role-39bad6e1fc1e28d9959fb2e39eddbcd3"
BASE = Path("/scratch/linux-gate-installed-role") / RUN
DEV, INO, PID, BIRTH = 21, 27792857, 19408, 42383809
BOOT = "bf5edb1e-b251-441e-b85f-64aefc464634"
NS = {
    "format": "linux-gate.native-namespace-view.v1",
    "mandatory": {
        "mnt": {"dev": 4, "ino": 4026533562},
        "pid": {"dev": 4, "ino": 4026533564},
        "user": {"dev": 4, "ino": 4026533389},
    },
    "time_interface": {
        "paths": ["ns/time", "ns/time_for_children", "timens_offsets"],
        "state": "LSTAT_ABSENT",
    },
}
PINS = {
    "binding.json": "c7126ef3d5d40962def56ecfcf305e58198ec70aac475458c335d8e16bd970e0",
    "role-payload.json": "dea21d7f7a6f7738b1a999a3c90dbeb08ab799005d780251795560817c1bf265",
}
PACK = "fca3465e7e5316b2ae2f23fbedcb7e859487d87c3218e8980c776636f066a3bb"
PAYLOAD = "e8c64acf51e9cf91e0d76cad11a117da348503d90adb10b98e3f1255ced8efa4"
EXTRACT_MODES = {'source': 420, 'payload': 292}

def _native_namespace_view():
    """Fixed native self view. Metadata only; outer Root/birth/boot checks remain mandatory."""
    import ctypes
    import errno
    import os
    import re
    import stat

    held = []
    directories = []
    proc_magic, ns_magic = 0x9FA0, 0x6E736673

    def refuse():
        raise ValueError("NATIVE_NAMESPACE_VIEW_REFUSED")

    def identity(meta):
        return (meta.st_dev, meta.st_ino, meta.st_mode, meta.st_uid, meta.st_gid)

    def filesystem(fd, expected):
        library = ctypes.CDLL(None, use_errno=True)
        storage = ctypes.create_string_buffer(256)
        if (ctypes.sizeof(ctypes.c_long) != 8
                or library.fstatfs(fd, ctypes.byref(storage)) != 0
                or ctypes.c_long.from_buffer(storage).value != expected):
            refuse()

    def directory(name, parent=None):
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        fd = os.open(name, flags) if parent is None else os.open(name, flags, dir_fd=parent)
        held.append(fd)
        filesystem(fd, proc_magic)
        before = os.fstat(fd)
        named = os.stat(name, follow_symlinks=False) if parent is None else os.stat(
            name, dir_fd=parent, follow_symlinks=False)
        if not stat.S_ISDIR(before.st_mode) or identity(before) != identity(named):
            refuse()
        directories.append((fd, name, parent, identity(before)))
        return fd

    def check_directories():
        for fd, name, parent, expected in directories:
            named = os.stat(name, follow_symlinks=False) if parent is None else os.stat(
                name, dir_fd=parent, follow_symlinks=False)
            if identity(os.fstat(fd)) != expected or identity(named) != expected:
                refuse()

    def link_identity(parent, name):
        before = os.stat(name, dir_fd=parent, follow_symlinks=False)
        if not stat.S_ISLNK(before.st_mode):
            refuse()
        fd = os.open(name, os.O_RDONLY | os.O_CLOEXEC, dir_fd=parent)
        held.append(fd)
        filesystem(fd, ns_magic)
        native = os.fstat(fd)
        if not stat.S_ISREG(native.st_mode) or native.st_dev < 0 or native.st_ino <= 0:
            refuse()
        named = os.stat(name, dir_fd=parent)
        if ((native.st_dev, native.st_ino) != (named.st_dev, named.st_ino)
                or identity(before) != identity(os.stat(name, dir_fd=parent, follow_symlinks=False))
                or identity(native) != identity(os.fstat(fd))):
            refuse()
        return {"dev": native.st_dev, "ino": native.st_ino}

    def missing(parent, name):
        try:
            os.stat(name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError as error:
            if error.errno != errno.ENOENT:
                raise
            return True
        return False

    def offsets(parent):
        fd = os.open("timens_offsets", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC |
                     os.O_NONBLOCK, dir_fd=parent)
        held.append(fd)
        filesystem(fd, proc_magic)
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            refuse()
        raw = bytearray()
        while len(raw) <= 4096:
            piece = os.read(fd, min(4097 - len(raw), 4096))
            if not piece:
                break
            raw.extend(piece)
        if (len(raw) > 4096 or identity(before) != identity(os.fstat(fd))
                or identity(before) != identity(os.stat("timens_offsets", dir_fd=parent,
                                                        follow_symlinks=False))):
            refuse()
        result = {}
        for line in raw.decode("ascii").splitlines():
            parts = line.split()
            if (len(parts) != 3 or parts[0] not in {"monotonic", "boottime"}
                    or parts[0] in result or re.fullmatch(r"-?(?:0|[1-9][0-9]*)", parts[1]) is None
                    or re.fullmatch(r"(?:0|[1-9][0-9]*)", parts[2]) is None):
                refuse()
            seconds, nanoseconds = int(parts[1]), int(parts[2])
            if not 0 <= nanoseconds < 1000000000:
                refuse()
            result[parts[0]] = {"seconds": seconds, "nanoseconds": nanoseconds}
        if set(result) != {"monotonic", "boottime"}:
            refuse()
        return result

    try:
        proc = directory("/proc")
        process = directory(str(os.getpid()), proc)
        ns = directory("ns", process)
        mandatory = {name: link_identity(ns, name) for name in ("pid", "user", "mnt")}
        absent = (missing(ns, "time"), missing(ns, "time_for_children"),
                  missing(process, "timens_offsets"))
        if all(absent):
            time_view = {"state": "LSTAT_ABSENT", "paths": ["ns/time", "ns/time_for_children",
                                                            "timens_offsets"]}
        elif any(absent):
            refuse()
        else:
            current, children = link_identity(ns, "time"), link_identity(ns, "time_for_children")
            if current != children:
                refuse()
            time_view = {"state": "OBSERVED", "time": current, "time_for_children": children,
                         "offsets": offsets(process)}
        check_directories()
        if mandatory != {name: link_identity(ns, name) for name in ("pid", "user", "mnt")}:
            refuse()
        final_absent = (missing(ns, "time"), missing(ns, "time_for_children"),
                        missing(process, "timens_offsets"))
        if final_absent != absent:
            refuse()
        if not any(absent):
            if (time_view["time"] != link_identity(ns, "time")
                    or time_view["time_for_children"] != link_identity(ns, "time_for_children")
                    or time_view["offsets"] != offsets(process)):
                refuse()
        check_directories()
        result = {"format": "linux-gate.native-namespace-view.v1", "mandatory": mandatory,
                  "time_interface": time_view}
    finally:
        failure = None
        for fd in reversed(held):
            try:
                os.close(fd)
            except OSError as error:
                failure = failure or error
        if failure is not None:
            raise ValueError("NATIVE_NAMESPACE_FD_RETIREMENT_UNCONFIRMED") from failure
    return result


class InfraError(Exception): pass

class UsageError(Exception): pass

class ControlError(Exception): pass

ROOT_ROLE_RUNS='/scratch/linux-gate-installed-role'
ROOT_ROLE_MODE=448
ROLE_UID=1010
PROC_UID_FIELDS=4
ROLE_FILE_MODE=0o444
_ROOT_ROLE_RUN_RE=re.compile('^[A-Za-z0-9][A-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}$')

def validate_root_role_run(run: str) -> str:
    """Only the closed installed-role courier uses a nonce-named protected directory."""
    if _ROOT_ROLE_RUN_RE.fullmatch(run) is None:
        raise UsageError("invalid installed-role run name")
    return run


class _RootRoleScope:
    """Read-only native custody of the fixed protected nonce namespace."""

    def __init__(self, run: str) -> None:
        validate_root_role_run(run)
        self.run = run
        self.fds: list[int] = []
        self.edges: list[tuple[int, str, int]] = []
        self.directory: int | None = None
        try:
            current = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
            self.fds.append(current)
            for name in (None, "scratch", "linux-gate-installed-role", run):
                if name is not None:
                    try:
                        child = os.open(
                            name,
                            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                            dir_fd=current,
                        )
                    except FileNotFoundError:
                        if name == "scratch":
                            raise InfraError("installed-role native ancestor is absent") from None
                        self.verify()
                        return  # Genuine absence under already verified, held Root ancestors.
                    self.fds.append(child)
                    self.edges.append((current, name, child))
                    current = child
                self.check_directory(current, private=name in ("linux-gate-installed-role", run))
            self.directory = current
            self.verify()
        except BaseException:
            self.close()
            raise

    @staticmethod
    def check_directory(fd: int, *, private: bool) -> None:
        meta = os.fstat(fd)
        if (
            not stat.S_ISDIR(meta.st_mode)
            or (meta.st_uid, meta.st_gid) != (0, 0)
            or meta.st_mode & 0o022
        ):
            raise InfraError("installed-role native ancestor is unsafe")
        if private and stat.S_IMODE(meta.st_mode) != ROOT_ROLE_MODE:
            raise InfraError("installed-role private ancestor mode is unsafe")

    def verify(self) -> None:
        if not self.fds:
            raise InfraError("installed-role ancestor scope is retired")
        self.check_directory(self.fds[0], private=False)
        for parent, name, child in self.edges:
            self.check_directory(child, private=name in ("linux-gate-installed-role", self.run))
            before = os.fstat(child)
            after = os.stat(name, dir_fd=parent, follow_symlinks=False)
            fields = ("st_dev", "st_ino", "st_mode", "st_uid", "st_gid")
            if any(getattr(before, key) != getattr(after, key) for key in fields):
                raise InfraError("installed-role native ancestor changed")

    def close(self) -> None:
        closing, self.fds = self.fds, []
        self.directory = None
        failure: OSError | None = None
        for fd in reversed(closing):
            try:
                os.close(fd)
            except OSError as error:
                failure = failure or error
        if failure is not None:
            raise InfraError("installed-role ancestor retirement is unconfirmed") from failure


def _root_role_boot_id(raw: str) -> str:
    """Parse native boot DATA with the original ASCII/strip grammar."""
    if not raw.isascii():
        raise InfraError("installed-role initial native owner binding refused")
    return raw.strip()


def identity(meta: os.stat_result) -> tuple[int, ...]:
    return (
        meta.st_dev,
        meta.st_ino,
        meta.st_mode,
        meta.st_uid,
        meta.st_gid,
        meta.st_nlink,
        meta.st_size,
        meta.st_mtime_ns,
        meta.st_ctime_ns,
    )


def capture_namespace(directory: int, prefix: str = "") -> dict[str, dict[str, Any]]:
    entries: dict[str, dict[str, Any]] = {}
    for name in sorted(os.listdir(directory)):
        if not prefix and name == "namespace-census.json":
            raise InfraError("installed-role namespace census already exists")
        relative = prefix + name
        meta = os.stat(name, dir_fd=directory, follow_symlinks=False)
        if (meta.st_uid, meta.st_gid) != (0, 0):
            raise InfraError("installed-role namespace contains foreign ownership")
        link: str | None = None
        if stat.S_ISDIR(meta.st_mode):
            fd = os.open(
                name,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=directory,
            )
            try:
                if identity(os.fstat(fd)) != identity(meta):
                    raise InfraError("installed-role namespace directory changed")
                entries.update(capture_namespace(fd, relative + "/"))
            finally:
                os.close(fd)
        elif stat.S_ISLNK(meta.st_mode):
            if meta.st_nlink != 1:
                raise InfraError("installed-role namespace link count refused")
            link = os.readlink(name, dir_fd=directory)
        elif not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1:
            raise InfraError("installed-role namespace has unexpected native entries")
        if identity(
            os.stat(name, dir_fd=directory, follow_symlinks=False)
        ) != identity(meta):
            raise InfraError("installed-role namespace changed during capture")
        entries[relative] = {"stat": identity(meta), "link": link}
    return entries


def host_artifact(path: Path, limit: int) -> bytes:
    """Known public fixture files only; refuse links and changing local artifact bytes."""
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or (not 0 < before.st_size <= limit):
        raise InfraError('installed-role artifact identity refused')
    fields = ('st_dev', 'st_ino', 'st_mode', 'st_nlink', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
    with path.open('rb') as stream:
        opened = os.fstat(stream.fileno())
        if any((getattr(before, key) != getattr(opened, key) for key in fields)):
            raise InfraError('installed-role artifact changed before capture')
        data = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
    current = path.lstat()
    if len(data) != before.st_size or any((getattr(before, key) != getattr(state, key) for state in (after, current) for key in fields)):
        raise InfraError('installed-role artifact changed during capture')
    return data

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


def _role_close(fds: tuple[int, ...]) -> None:
    failure: OSError | None = None
    for fd in fds:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError as error:
                failure = failure or error
    if failure is not None:
        raise ControlError("SBOX_ROLE_FD_RETIREMENT_UNCONFIRMED") from failure


def _role_active(timer: int) -> None:
    if select.select([timer], [], [], 0)[0]:
        raise ControlError("SBOX_ROLE_DEADLINE_EXPIRED")


def _role_uid_preabsence(uids: frozenset[int] = frozenset({ROLE_UID})) -> None:
    """No pre-existing process of a fixed UID (default 1010) may act in the handed-off state."""
    for path in Path("/proc").iterdir():
        if not path.name.isdecimal():
            continue
        try:
            text = (path / "status").read_text(encoding="utf-8")
        except FileNotFoundError:
            continue  # A native process exited; no inferred owner or numeric kill.
        # Preserve original ASCII splitlines boundaries; Unicode separators
        # remain process-name DATA or make the whole Uid control row refuse.
        for separator in ("\r", "\v", "\f", "\x1c", "\x1d", "\x1e"):
            text = text.replace(separator, "\n")
        lines = text.split("\n")
        uid_lines = [line for line in lines if line.startswith("Uid:")]
        require(all(line.isascii() for line in uid_lines))
        rows = [line.split()[1:] for line in uid_lines]
        require(len(rows) == 1 and len(rows[0]) == PROC_UID_FIELDS)
        require(all(word.isdecimal() for word in rows[0]))
        require(uids.isdisjoint(int(word) for word in rows[0]))


def _role_parent(path: Path) -> int:
    """Only fixed native Root parents; never create or follow an ancestor."""
    require(str(path) in {"/usr/local/lib", "/opt", "/run"})
    fds: list[int] = []
    result = -1
    try:
        current = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        fds.append(current)
        for part in (None, *path.parts[1:]):
            if part is not None:
                child = os.open(
                    part,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                    dir_fd=current,
                )
                fds.append(child)
                opened = os.fstat(child)
                named = os.stat(part, dir_fd=current, follow_symlinks=False)
                require((opened.st_dev, opened.st_ino) == (named.st_dev, named.st_ino))
                current = child
            meta = os.fstat(current)
            require(stat.S_ISDIR(meta.st_mode) and (meta.st_uid, meta.st_gid) == (0, 0))
            require(meta.st_mode & 0o022 == 0)
        result = fds.pop()
    finally:
        try:
            _role_close(tuple(reversed(fds)))
        except ControlError:
            if result >= 0:
                _role_close((result,))
            raise
    return result


import types
original_data=types.ModuleType('_e996_original_data_read')
exec(compile('import os,stat,json\nfrom pathlib import Path\nBEFORE_NAME=\'trade-portal-data-before.json\'\nBEFORE_MODE=0o444\nMAX_METADATA=128*1024\ndef require(value: object) -> None:\n    if not value:\n        raise RuntimeError("TRADE_PORTAL_DATA_METADATA_REFUSED")\n\n\ndef canonical(value: object) -> bytes:\n    return json.dumps(\n        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False\n    ).encode("ascii")\n\n\ndef _pairs(rows: list[tuple[str, object]]) -> dict[str, object]:\n    result: dict[str, object] = {}\n    for name, value in rows:\n        require(name not in result)\n        result[name] = value\n    return result\n\n\ndef _constant(_text: str) -> object:\n    raise RuntimeError("TRADE_PORTAL_DATA_NONFINITE_REFUSED")\n\n\ndef _record(info: os.stat_result) -> dict[str, int]:\n    return {\n        "dev": info.st_dev,\n        "ino": info.st_ino,\n        "uid": info.st_uid,\n        "gid": info.st_gid,\n        "mode": info.st_mode,\n        "ctime_ns": info.st_ctime_ns,\n    }\n\n\ndef prove_restored(directory: int) -> None:\n    """The fence rechecks actual final /data inode/ownership, not a report approval bit."""\n    fd = os.open(BEFORE_NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)\n    try:\n        info = os.fstat(fd)\n        require(\n            stat.S_ISREG(info.st_mode) and (info.st_uid, info.st_gid, info.st_nlink) == (0, 0, 1)\n        )\n        require(stat.S_IMODE(info.st_mode) == BEFORE_MODE and 0 < info.st_size <= MAX_METADATA)\n        raw = os.read(fd, MAX_METADATA + 1)\n        require(len(raw) == info.st_size and not os.read(fd, 1))\n        require(_record(os.fstat(fd)) == _record(info))\n        document = json.loads(raw, object_pairs_hook=_pairs, parse_constant=_constant)\n        require(raw == canonical(document))\n        before = document["stat"]\n        current = _record(Path("/data").lstat())\n        require(all(current[key] == before[key] for key in ("dev", "ino", "uid", "gid", "mode")))\n        require(not os.listxattr("/data", follow_symlinks=False))\n    finally:\n        os.close(fd)\n','<original-data-read>','exec'),original_data.__dict__)
phase, acked, program, view = sys.argv[1:]


def require(value, word="ORIGINAL_NATIVE_READ_REFUSED"):
    if not value:
        raise RuntimeError("E996_SOURCE_ONLY_REFUSED:" + word)


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def pairs(rows):
    out = {}
    for key, value in rows:
        require(key not in out, "DUPLICATE")
        out[key] = value
    return out


def decode(raw):
    value = json.loads(raw, object_pairs_hook=pairs)
    require(type(value) is dict and canonical(value) == raw, "CANONICAL_RECORD")
    return value


require(phase in {"census", "remaining-delete"} and (phase == "census") == (acked == "-"), "PHASE")
require(
    os.getresuid() == os.getresgid() == (0, 0, 0)
    and os.uname().nodename == "trader-test3"
    and os.uname().machine == "aarch64"
    and sys.version_info[:3] == (3, 14, 8),
    "TARGET",
)


owned = []
scope = None
timer = -1
removed = []
marker_removed = False
namespace_removed = False


def active():
    _role_active(timer)


def close(fd):
    owned.remove(fd)
    os.close(fd)


def read(name, limit=4 * 1024 * 1024):
    active()
    return _role_file_bytes(scope.directory, name, limit)


def group_preabsence():
    # Same fixed-owner proc group/session rejection as original administrative retirement.
    for path in Path("/proc").iterdir():
        active()
        if not path.name.isdecimal():
            continue
        try:
            raw = (path / "stat").read_bytes()
        except (FileNotFoundError, ProcessLookupError):
            continue
        require(len(raw) <= 4096, "PROC_STAT_SIZE")
        fields = raw.rpartition(b") ")[2].split()
        require(len(fields) >= 4 and fields[2].isdigit() and fields[3].isdigit(), "PROC_GROUP_DATA")
        require(PID not in (int(fields[2]), int(fields[3])), "OWNER_GROUP_LIVE")


def owner_dead():
    require(
        _root_role_boot_id(Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii"))
        == BOOT,
        "BOOT",
    )
    require(canonical(_native_namespace_view()) == canonical(NS), "NAMESPACE")
    try:
        fd = os.pidfd_open(PID)
    except ProcessLookupError:
        pass
    else:
        try:
            require(bool(select.select([fd], [], [], 0)[0]), "OWNER_LIVE_OR_REUSED")
        finally:
            os.close(fd)
    group_preabsence()
    _role_uid_preabsence(frozenset({1000, 1001, 1010, 1012}))


def lock_custody():
    require(
        identity(os.fstat(data))
        == identity(data_meta)
        == identity(os.stat("data", dir_fd=root, follow_symlinks=False)),
        "DATA_PARENT_CHANGED",
    )
    require(
        identity(os.fstat(runs))
        == identity(runs_meta)
        == identity(os.stat("test-runs", dir_fd=data, follow_symlinks=False)),
        "LEASE_PARENT_CHANGED",
    )
    require(identity(os.fstat(lock)) == lock_identity, "LEASE_CHANGED")
    require(
        identity(os.stat(".runner.lock", dir_fd=runs, follow_symlinks=False)) == lock_identity,
        "LEASE_REPLACED",
    )
    require(hashlib.sha256(os.pread(lock, 4097, 0)).hexdigest() == lock_hash, "LEASE_DATA_CHANGED")


def source_only_preconditions():
    # Fresh canonical parents and all EIGHT global Role prefixes must be absent.
    for name in (
        "/usr/local/lib/trader-vps", "/opt/wheels", "/opt/bootstrap", "/opt/sbox-bootstrap",
        "/run/sbox-local", "/run/trader-image-control", "/run/trader-sbox-channel",
        "/run/trader-sbox",
    ):
        active()
        fd = _role_parent(Path(name).parent)
        try:
            try:
                os.stat(Path(name).name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                require(False, "ROLE_PREFIX_STILL_PRESENT")
        finally:
            os.close(fd)
    # Original DATA reader is embedded, so Source deletion cannot delete its code.
    names = set(os.listdir(scope.directory))
    if "trade-portal-data-before.json" in names:
        original_data.prove_restored(scope.directory)
    else:
        require(view == "remaining", "ORIGINAL_DATA_RECORD_REQUIRED")
    info = os.fstat(data)
    require(
        (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid)
        == (66304, 27661461, stat.S_IFDIR | 0o750, 1000, 1000),
        "DATA_RESTORED_IDENTITY",
    )
    require(not os.listxattr(data), "DATA_XATTR_CHANGED")


def capture():
    active()
    scope.verify()
    lock_custody()
    owner_dead()
    source_only_preconditions()
    require(
        (os.fstat(scope.directory).st_dev, os.fstat(scope.directory).st_ino) == (DEV, INO),
        "CREATION",
    )
    names = set(os.listdir(scope.directory))
    top = {
        "binding.json",
        "bootstrap-owner.json",
        "owner.json",
        "payload",
        "payload.tar.gz",
        "role-payload.json",
        "snapshot.tar.gz",
        "source",
        "staging.json",
        "uncertainty.json",
        "tmp",
        "prefixes.json",
        "retirement.json",
        "trade-portal-data-before.json",
        *("prefix-" + str(index) + ".json" for index in range(8)),
    }
    require(names == top if view == "full" else names <= top, "SOURCE_ONLY_TOPLEVEL")
    anchors = {
        "staging.json": {
            "format": "linux-gate.role-staging.v1",
            "run": RUN,
            "dev": DEV,
            "ino": INO,
        },
        "bootstrap-owner.json": {
            "format": "linux-gate.role-bootstrap-owner.v1",
            "run": RUN,
            "dev": DEV,
            "ino": INO,
            "pid": PID,
            "pgid": PID,
            "session": PID,
            "start_ticks": BIRTH,
            "boot_id": BOOT,
            "namespaces": NS,
        },
        "owner.json": {"run": RUN, "pid": PID, "pgid": PID, "leader_start": BIRTH},
        "uncertainty.json": {"format": "linux-gate.role-uncertainty.v1", "run": RUN},
    }
    for name, expected in anchors.items():
        if name in names:
            require(decode(read(name, 4096)) == expected, "PRESENT_ORIGINAL_ANCHOR")
    documents = {
        name: host_artifact(BASE / name, 4 * 1024 * 1024) for name in PINS if name in names
    }
    require(
        all(hashlib.sha256(raw).hexdigest() == PINS[name] for name, raw in documents.items()),
        "PRESENT_BINDING_MANIFEST_BYTES",
    )
    binding = decode(documents["binding.json"]) if "binding.json" in documents else None
    expected_files = top - {"source", "payload", "tmp"}
    expected_directories = {"source", "payload", "tmp"}
    sizes = {}
    expected_modes = {}
    if binding is not None:
        require(
            binding["pack_sha256"] == PACK
            and binding["payload_sha256"] == PAYLOAD
            and binding["role_manifest_sha256"] == PINS["role-payload.json"],
            "BINDING",
        )
        for prefix, table in (("source", binding["source"]), ("payload", binding["payload"])):
            for name, row in table.items():
                require(
                    type(name) is str
                    and not name.startswith("/")
                    and "\\" not in name
                    and all(part not in {"", ".", ".."} for part in name.split("/")),
                    "BOUND_PATH",
                )
                relative = prefix + "/" + name
                expected_files.add(relative)
                sizes[relative] = row["size"]
                expected_modes[relative] = EXTRACT_MODES[prefix]
                above = relative.rpartition("/")[0]
                while above:
                    expected_directories.add(above)
                    above = above.rpartition("/")[0]
    entries = capture_namespace(scope.directory)
    require(len(entries) <= 20000, "ENTRY_BOUND")
    if view == "full":
        # Only this failed run's actual Root-owned tmp tree is outside courier hashes.
        for name, row in entries.items():
            if name.startswith("tmp/"):
                (expected_directories if stat.S_ISDIR(row["stat"][2]) else expected_files).add(name)
        require(set(entries) == expected_files | expected_directories, "FULL_BOUND_TREE")
    else:
        require(
            all(
                name in top or name.startswith(("source/", "payload/", "tmp/"))
                for name in entries
            ),
            "REMAINING_LEXICAL_SCOPE",
        )
        # Missing anchors are allowed only in this explicit remaining view. Host
        # must check every row against the immutable real initial census BEFORE
        # Root can ACK this exact new list; the native delete rechecks that digest.
    for name, row in entries.items():
        values = row["stat"]
        require(row["link"] is None and tuple(values[3:5]) == (0, 0), "FOREIGN_SOURCE_ENTRY")
        if stat.S_ISDIR(values[2]):
            require(not values[2] & 0o022, "SOURCE_DIRECTORY")
        else:
            require(stat.S_ISREG(values[2]) and values[5] == 1, "SOURCE_FILE")
            if name in sizes:
                matches = (
                    values[6] == sizes[name] and stat.S_IMODE(values[2]) == expected_modes[name]
                )
                if not matches:
                    # One existing-row metadata observation, then original refusal.
                    # No extra read, contents, clock, source/path value or retry.
                    print(
                        "E996-ADMIN-BOUND-ROW-REFUSAL "
                        + canonical(
                            {
                                "relative_path": name,
                                "actual_mode": oct(stat.S_IMODE(values[2])),
                                "actual_size": values[6],
                                "expected_mode": oct(expected_modes[name]),
                                "expected_size": sizes[name],
                            }
                        ).decode("ascii"),
                        flush=True,
                    )
                require(matches, "BOUND_SOURCE_SIZE_MODE")
    if "uncertainty.json" not in names:
        require(view == "remaining" and not entries, "MARKER_LAST_RESIDUE")
    active()
    scope.verify()
    lock_custody()
    return {
        "format": "p5.e996-source-only-admin-census.v1",
        "view": view,
        "run": RUN,
        "target": "test3",
        "dev": DEV,
        "ino": INO,
        "boot": BOOT,
        "namespaces": NS,
        "pid": PID,
        "birth": BIRTH,
        "root_groups": sorted(set(os.getgroups())),
        "binding_sha256": PINS["binding.json"],
        "pack_sha256": PACK,
        "data_identity": [66304, 27661461, stat.S_IFDIR | 0o750, 1000, 1000],
        "all_role_prefixes_absent": True,
        "kernel_flock": "EXCLUSIVE_ACTUALLY_ACQUIRED",
        "lease_stat": list(lock_identity),
        "lease_sha256": lock_hash,
        "program_sha256": program,
        "entries": entries,
        "original_case_failed": True,
        "native_case_accepted": False,
        "phase_accepted": False,
    }


try:
    timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
    os.timerfd_settime_ns(timer, initial=2000000000, interval=0)
    active()
    scope = _RootRoleScope(RUN)
    require(scope.directory is not None, "OWNED_NAMESPACE_ABSENT")
    # Same public administrative flock pattern as existing P7 disposition: never
    # truncate/rewrite a stale record, break a lock, signal an owner or borrow a PID.
    root = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    owned.append(root)
    data = os.open("data", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=root)
    owned.append(data)
    data_meta = os.fstat(data)
    require(
        stat.S_ISDIR(data_meta.st_mode)
        and (data_meta.st_uid, data_meta.st_gid) == (1000, 1000)
        and not data_meta.st_mode & 0o022,
        "DATA_PARENT",
    )
    runs = os.open(
        "test-runs", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=data
    )
    owned.append(runs)
    runs_meta = os.fstat(runs)
    require(
        stat.S_ISDIR(runs_meta.st_mode)
        and (runs_meta.st_uid, runs_meta.st_gid) in {(0, 0), (1000, 1000)}
        and not runs_meta.st_mode & 0o022,
        "LEASE_PARENT",
    )
    lock = os.open(".runner.lock", os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=runs)
    owned.append(lock)
    lock_meta = os.fstat(lock)
    require(
        stat.S_ISREG(lock_meta.st_mode)
        and lock_meta.st_nlink == 1
        and (lock_meta.st_uid, lock_meta.st_gid) in {(0, 0), (1000, 1000)}
        and not lock_meta.st_mode & 0o022,
        "LEASE",
    )
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    lock_identity = identity(lock_meta)
    lock_hash = hashlib.sha256(os.pread(lock, 4097, 0)).hexdigest()
    state = capture()
    encoded = canonical(state)
    require(len(encoded) <= 16 * 1024 * 1024, "CENSUS_SIZE")
    if phase == "census":
        print("E996-ADMIN-CENSUS " + encoded.decode("ascii"), flush=True)
    else:
        require(hashlib.sha256(encoded).hexdigest() == acked, "ACKED_LIST_CHANGED")
        require(canonical(capture()) == encoded, "FINAL_FULL_RECHECK")
        entries = state["entries"]
        sequence = sorted(
            (name for name in entries if name != "uncertainty.json"),
            key=lambda name: (
                name
                in {
                    "binding.json",
                    "bootstrap-owner.json",
                    "owner.json",
                    "staging.json",
                    "role-payload.json",
                    "trade-portal-data-before.json",
                },
                -name.count("/"),
                name,
            ),
        )
        if "uncertainty.json" in entries:
            sequence.append("uncertainty.json")
        for relative in sequence:
            active()
            scope.verify()
            lock_custody()
            parts = relative.split("/")
            fd = scope.directory
            intermediate = []
            try:
                for part in parts[:-1]:
                    fd = os.open(
                        part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd
                    )
                    owned.append(fd)
                    intermediate.append(fd)
                expected = entries[relative]["stat"]
                current = identity(os.stat(parts[-1], dir_fd=fd, follow_symlinks=False))
                if stat.S_ISDIR(expected[2]):
                    require(tuple(expected[:5]) == current[:5], "DIRECTORY_CHANGED")
                    os.rmdir(parts[-1], dir_fd=fd)
                else:
                    require(tuple(expected) == current, "FILE_CHANGED")
                    os.unlink(parts[-1], dir_fd=fd)
                removed.append(relative)
                if relative == "uncertainty.json":
                    marker_removed = True
                os.fsync(fd)
            finally:
                for child in reversed(intermediate):
                    close(child)
        active()
        scope.verify()
        lock_custody()
        parent, name, _held = scope.edges[-1]
        meta = os.stat(name, dir_fd=parent, follow_symlinks=False)
        require((meta.st_dev, meta.st_ino) == (DEV, INO), "FINAL_CREATION")
        os.rmdir(name, dir_fd=parent)
        namespace_removed = True
        os.fsync(parent)
        lock_custody()
        print(
            "E996-ADMIN-DISPOSED "
            + canonical(
                {
                    "run": RUN,
                    "dev": DEV,
                    "ino": INO,
                    "namespace_removed": True,
                    "census_sha256": acked,
                    "original_case_failed": True,
                    "native_case_accepted": False,
                    "phase_accepted": False,
                }
            ).decode("ascii"),
            flush=True,
        )
finally:
    primary = sys.exception()
    if removed:
        print(
            "E996-ADMIN-PROGRESS "
            + canonical(
                {
                    "removed": removed,
                    "marker_removed": marker_removed,
                    "namespace_removed": namespace_removed,
                    "native_case_accepted": False,
                }
            ).decode("ascii"),
            flush=True,
        )
    errors = []
    if scope is not None:
        try:
            scope.close()
        except BaseException as error:
            errors.append(error)
    for fd in reversed(owned):
        try:
            os.close(fd)
        except OSError as error:
            errors.append(error)
    if timer >= 0:
        try:
            os.close(timer)
        except BaseException as error:
            errors.append(error)
    if errors:
        raise BaseExceptionGroup(
            "E996_ADMIN_FD_RETIREMENT_UNCONFIRMED", ([] if primary is None else [primary]) + errors
        )
