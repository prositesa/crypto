"""One reversible native test-only /data metadata window, never payload access.

Only the new protected Gate case calls fixed(). The private _owned primitive is
also exercisable over a test-owned temporary directory; it confers no provision
or Root authority. Existing directory entries are observed as metadata only and
never adopted, traversed, opened, hashed as files, changed or removed.
"""

from __future__ import annotations

import array
import ctypes
import errno
import fcntl
import hashlib
import json
import os
import select
import signal
import socket
import stat
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, cast

if TYPE_CHECKING:
    from collections.abc import Callable

MAX_ENTRIES = 256
ENTRY_FIELDS = 6
BEFORE_MODE = 0o444
MAX_METADATA = 128 * 1024
MAX_PROC = 65536
TIMER = 3
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
NAMESPACES = ("user", "mnt", "pid", "net", "ipc", "uts", "cgroup")


def require(value: object) -> None:
    if not value:
        raise RuntimeError("TRADE_PORTAL_DATA_METADATA_REFUSED")


def canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def _pairs(rows: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in rows:
        require(name not in result)
        result[name] = value
    return result


def _constant(_text: str) -> object:
    raise RuntimeError("TRADE_PORTAL_DATA_NONFINITE_REFUSED")


def close_descriptors(
    descriptors: tuple[int, ...],
    *,
    peers: tuple[socket.socket, ...] = (),
    primary: BaseException | None = None,
) -> None:
    """Attempt every actually owned close once, with the initiating error retained."""
    errors: list[OSError] = []
    for descriptor in descriptors:
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except OSError as error:
                errors.append(error)
    for peer in peers:
        try:
            peer.close()
        except OSError as error:
            errors.append(error)
    if errors:
        cleanup = BaseExceptionGroup("data descriptor retirement", errors)
        if primary is not None:
            primary.add_note("DATA_DESCRIPTOR_RETIREMENT_UNCONFIRMED")
            raise primary from cleanup
        raise cleanup


def data_disposition(
    uid: int, gid: int, mode: int, xattr_names: tuple[str, ...]
) -> Literal["ROOT_SAFE", "LEGACY"]:
    require(type(uid) is type(gid) is type(mode) is int)
    require(type(xattr_names) is tuple and not xattr_names)
    if (uid, gid, mode) == (0, 0, stat.S_IFDIR | 0o755):
        return "ROOT_SAFE"
    if (uid, gid, mode) == (1000, 1000, stat.S_IFDIR | 0o750):
        return "LEGACY"
    raise RuntimeError("TRADE_PORTAL_DATA_FOREIGN_METADATA")


def _record(info: os.stat_result) -> dict[str, int]:
    return {
        "dev": info.st_dev,
        "ino": info.st_ino,
        "uid": info.st_uid,
        "gid": info.st_gid,
        "mode": info.st_mode,
        "ctime_ns": info.st_ctime_ns,
    }


def _inventory(fd: int, *, absent_portal: bool = True) -> dict[str, object]:
    """No file payload read/hash. Only no-follow entry metadata and xattr NAMES."""
    before = _record(os.fstat(fd))
    names = sorted(os.listdir(fd))
    require(len(names) <= MAX_ENTRIES and (not absent_portal or "portal" not in names))
    if absent_portal:
        try:
            os.stat("portal", dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise RuntimeError("TRADE_PORTAL_DATA_PORTAL_ALREADY_EXISTS")
    rows: list[list[object]] = []
    for name in names:
        require(name not in {"", ".", ".."} and "/" not in name)
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
        rows.append([name, info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid])
    attrs = sorted(os.listxattr(fd))
    require(_record(os.fstat(fd)) == before)
    return {"stat": before, "xattr_names": attrs, "entries": rows}


def _proc_fields(pid: int) -> dict[str, str]:
    fd = os.open(f"/proc/{pid}/status", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        raw = os.read(fd, MAX_PROC + 1)
        require(len(raw) <= MAX_PROC and not os.read(fd, 1))
    finally:
        os.close(fd)
    keys = {"Uid", "Gid", "Groups", "NoNewPrivs", "CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"}
    fields = {}
    for row in raw.decode("utf-8", "surrogateescape").split("\n"):
        key, separator, value = row.partition(":")
        if key in keys:
            require(bool(separator) and key not in fields and value.isascii())
            fields[key] = value.strip()
    require(fields.keys() == keys)
    return fields


def _has_chown() -> bool:
    return bool(int(_proc_fields(os.getpid())["CapEff"], 16) & 1)


def _drop_reader(parent: int) -> None:
    """Literal metadata-only UID1000; no caller UID/group/command API."""
    libc = ctypes.CDLL(None, use_errno=True)
    os.setsid()
    for capability in range(64):
        code = libc.prctl(24, capability, 0, 0, 0)
        require(code == 0 or ctypes.get_errno() == errno.EINVAL)
    require(libc.prctl(47, 4, 0, 0, 0) == 0)
    os.setgroups([])
    os.setresgid(1000, 1000, 1000)
    os.setresuid(1000, 1000, 1000)
    require(libc.prctl(38, 1, 0, 0, 0) == 0)
    require(libc.prctl(1, signal.SIGKILL, 0, 0, 0) == 0)
    require(os.getppid() == parent)


def _reader_child(channel: int, anchor: int, parent: int) -> None:
    duplicates = [fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 16) for fd in (channel, anchor)]
    for original, target in zip(duplicates, (4, 5), strict=True):
        os.dup2(original, target, inheritable=False)
    for name in os.listdir("/proc/self/fd"):  # noqa: PTH208 -- Transient FD enumerator; no Path resolution.
        fd = int(name)
        if fd not in {0, 1, 2, 4, 5}:
            try:
                os.close(fd)
            except OSError as error:
                require(error.errno == errno.EBADF)  # Transient directory enumerator only.
    _drop_reader(parent)
    peer = socket.socket(fileno=4)
    held = -1
    namespaces: list[int] = []
    try:
        require(peer.send(b"R") == 1 and peer.recv(1) == b"G")
        held = os.open(".", DIR_FLAGS, dir_fd=5)
        document = canonical(_inventory(held))
        require(len(document) <= MAX_METADATA)
        for name in NAMESPACES:
            # Retain each FD immediately so a later open failure cannot lose ownership.
            namespaces.append(os.open("/proc/self/ns/" + name, os.O_RDONLY | os.O_CLOEXEC))  # noqa: PERF401
        rights = array.array("i", [held, *namespaces])
        require(
            peer.sendmsg([document], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, rights)])
            == len(document)
        )
        require(peer.recv(1) == b"A")
    finally:
        close_descriptors((held, *namespaces, 5), peers=(peer,), primary=sys.exception())


def _reader(custody: Any, anchor: int) -> tuple[int, dict[str, object], dict[str, object]]:  # noqa: ANN401, C901, PLR0912, PLR0915 -- One bounded child/SCM-FD lifetime with a single cleanup path.
    """Existing Root child owner/timer governs an actual UID1000 FD handoff."""
    require(custody is not None)
    left = right = None
    pidfd = proc = outgoing = -1
    received: list[int] = []
    try:
        left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        child = os.fork()
        if child == 0:
            try:
                _reader_child(right.fileno(), anchor, os.getppid())
            except BaseException:  # noqa: BLE001 -- A failed fixed child cannot resume the Root broker.
                os._exit(1)
            os._exit(0)
        closing, right = right, None
        closing.close()  # Ownership moves before close; never retry an ambiguous slot.
        pidfd = os.pidfd_open(child, 0)
        custody._ready(left.fileno(), TIMER)  # noqa: SLF001 -- Original protected Root resource owner.
        require(left.recv(1) == b"R")
        proc = os.open("/proc", DIR_FLAGS)
        parent, birth = custody._RoleChildren._record(proc, child)  # noqa: SLF001 -- Original protected Root resource owner.
        require(parent == os.getpid() and birth > 0)
        fields = _proc_fields(child)
        require([int(x) for x in fields["Uid"].split()] == [1000] * 4)
        require([int(x) for x in fields["Gid"].split()] == [1000] * 4)
        require(not fields["Groups"] and fields["NoNewPrivs"] == "1")
        require(all(int(value, 16) == 0 for key, value in fields.items() if key.startswith("Cap")))
        require(os.getsid(child) == child == os.getpgid(child))
        require(custody._RoleChildren._record(proc, child) == (parent, birth))  # noqa: SLF001 -- Original protected Root resource owner.
        require(not select.select([pidfd], [], [], 0)[0])
        require(left.send(b"G") == 1)
        custody._ready(left.fileno(), TIMER)  # noqa: SLF001 -- Original protected Root resource owner.
        body, messages, flags, _address = left.recvmsg(
            MAX_METADATA + 1,
            socket.CMSG_SPACE(array.array("i").itemsize * (1 + len(NAMESPACES))),
            socket.MSG_CMSG_CLOEXEC,
        )
        foreign = False
        for level, kind, value in messages:
            if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                rights = array.array("i")
                whole = len(value) // rights.itemsize * rights.itemsize
                rights.frombytes(value[:whole])
                received.extend(rights)
                foreign = foreign or whole != len(value)
            else:
                foreign = True
        require(not foreign and not flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC))
        require(len(received) == 1 + len(NAMESPACES) and 0 < len(body) <= MAX_METADATA)
        namespace_view = {}
        for name, descriptor in zip(NAMESPACES, received[1:], strict=True):
            child_namespace = os.fstat(descriptor)
            parent_namespace = Path("/proc/self/ns/" + name).stat()
            require(
                (child_namespace.st_dev, child_namespace.st_ino)
                == (parent_namespace.st_dev, parent_namespace.st_ino)
            )
            namespace_view[name] = [child_namespace.st_dev, child_namespace.st_ino]
        result = json.loads(body, object_pairs_hook=_pairs, parse_constant=_constant)
        require(type(result) is dict and set(result) == {"stat", "xattr_names", "entries"})
        require(body == canonical(result))
        require(_record(os.fstat(received[0])) == _record(os.fstat(anchor)) == result["stat"])
        require(left.send(b"A") == 1 and custody._wait(child, TIMER) == 0)  # noqa: SLF001 -- Original protected Root resource owner.
        descriptor = received.pop(0)
        outgoing = descriptor
        return (
            descriptor,
            cast("dict[str, object]", result),
            {
                "pid": child,
                "start_ticks": birth,
                "uid": [1000] * 4,
                "gid": [1000] * 4,
                "groups": [],
                "nnp": 1,
                "session_owned": True,
                "caps": {
                    key: int(value, 16) for key, value in fields.items() if key.startswith("Cap")
                },
                "namespaces": namespace_view,
            },
        )
    finally:
        primary = sys.exception()
        errors = []
        for descriptor in (*received, pidfd, proc):
            if descriptor >= 0:
                try:
                    os.close(descriptor)
                except OSError as error:
                    errors.append(error)
        for peer in (left, right):
            if peer is not None:
                try:
                    peer.close()
                except OSError as error:
                    errors.append(error)
        if outgoing >= 0 and (primary is not None or errors):
            try:
                os.close(outgoing)
            except OSError as error:
                errors.append(error)
        if errors:
            if primary is None:
                raise BaseExceptionGroup("data reader cleanup", errors)
            primary.add_note("DATA_READER_FD_RETIREMENT_UNCONFIRMED")
            raise primary from BaseExceptionGroup("data reader cleanup", errors)


def _root_anchor() -> int:
    """Read-only fixed filesystem Root; no extension of the original three-parent API."""
    descriptor = os.open("/", DIR_FLAGS)
    try:
        held = os.fstat(descriptor)
        named = Path("/").stat(follow_symlinks=False)
        require(stat.S_ISDIR(held.st_mode) and (held.st_uid, held.st_gid) == (0, 0))
        require(held.st_mode & 0o022 == 0)
        require(
            (held.st_dev, held.st_ino, held.st_mode, held.st_uid, held.st_gid)
            == (named.st_dev, named.st_ino, named.st_mode, named.st_uid, named.st_gid)
        )
    except BaseException:
        close_descriptors((descriptor,), primary=sys.exception())
        raise
    else:
        return descriptor


def _capture_parent(parent: int, capture: Callable[[], DataWindow]) -> DataWindow:
    """Mechanical extraction: acquisition stays under fixed()'s unchanged Root guard."""
    value = None
    try:
        value = capture()
    finally:
        try:
            close_descriptors((parent,), primary=sys.exception())
        except BaseException as primary:
            # A successful capture is not published until its parent FD has retired.
            if value is not None:
                try:
                    value.close()
                except BaseException as cleanup:  # noqa: BLE001 -- Preserve any primary while retiring an unpublished capture.
                    primary.add_note("DATA_CAPTURE_RETIREMENT_UNCONFIRMED")
                    raise primary from BaseExceptionGroup("unpublished capture", [cleanup])
            raise
    return value


class DataWindow:
    """One held directory; mutation is only the two explicitly permitted metadata states."""

    def __init__(self) -> None:
        self.parent = self.anchor = self.fd = -1
        self.name = ""
        self.before: dict[str, int] = {}
        self.entries: list[object] = []
        self.disposition: Literal["ROOT_SAFE", "LEGACY"] = "ROOT_SAFE"
        self.reader_witness: dict[str, object] | None = None
        self.custody: Any = None
        self.started = self.restored = False
        self.entries_preserved = False
        self.after: dict[str, int] | None = None

    @classmethod
    def fixed(cls, custody: Any) -> DataWindow:  # noqa: ANN401 -- Original protected dynamically loaded Root owner.
        require(
            sys.platform == "linux" and os.getresuid() == (0,) * 3 and os.getresgid() == (0,) * 3
        )
        parent = _root_anchor()
        return _capture_parent(parent, lambda: cls._owned(parent, "data", custody=custody))

    @classmethod
    def _owned(cls, parent: int, name: str, *, custody: Any = None) -> DataWindow:  # noqa: ANN401 -- Same protected Root owner or an actually owned test directory.
        require(sys.platform == "linux" and os.geteuid() == 0)
        require(name not in {"", ".", ".."} and "/" not in name and "\\" not in name)
        value = cls()
        try:
            value.parent, value.name = os.dup(parent), name
            value.custody = custody
            value.anchor = os.open(
                name, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=value.parent
            )
            before = os.fstat(value.anchor)
            value.disposition = data_disposition(before.st_uid, before.st_gid, before.st_mode, ())
            require(value._named() == _record(before))
            try:
                value.fd = os.open(".", DIR_FLAGS, dir_fd=value.anchor)
            except PermissionError:
                require(value.disposition == "LEGACY")
                value.fd, metadata, value.reader_witness = _reader(custody, value.anchor)
            else:
                metadata = _inventory(value.fd)
            require(metadata["stat"] == _record(before) == value._named())
            raw_attrs = metadata["xattr_names"]
            require(type(raw_attrs) is list and not raw_attrs)
            attrs = cast("list[str]", raw_attrs)
            require(
                data_disposition(before.st_uid, before.st_gid, before.st_mode, tuple(attrs))
                == value.disposition
            )
            raw_entries = metadata["entries"]
            require(type(raw_entries) is list)
            entries = cast("list[list[object]]", raw_entries)
            require(len(entries) <= MAX_ENTRIES)
            require(
                all(
                    type(row) is list
                    and len(row) == ENTRY_FIELDS
                    and type(row[0]) is str
                    and row[0] not in {"", ".", "..", "portal"}
                    and "/" not in row[0]
                    and all(type(number) is int and number >= 0 for number in row[1:])
                    for row in entries
                )
            )
            names = [cast("str", row[0]) for row in entries]
            require(names == sorted(set(names)))
            value.before, value.entries = _record(before), cast("list[object]", entries)
            return value  # noqa: TRY300 -- Keep all capture failures within the common FD retirement boundary.
        except BaseException as primary:
            try:
                value.close()
            except BaseException as cleanup:
                primary.add_note("DATA_WINDOW_CAPTURE_FD_RETIREMENT_UNCONFIRMED")
                raise primary from cleanup
            raise

    def _named(self) -> dict[str, int]:
        return _record(os.stat(self.name, dir_fd=self.parent, follow_symlinks=False))

    def _same_inode(self) -> dict[str, int]:
        require(self.anchor >= 0 and self.fd >= 0)
        current = _record(os.fstat(self.fd))
        require(current == _record(os.fstat(self.anchor)) == self._named())
        require((current["dev"], current["ino"]) == (self.before["dev"], self.before["ino"]))
        require(not os.listxattr(self.fd))
        return current

    def before_record(self) -> dict[str, object]:
        return {
            "stat": self.before,
            "disposition": self.disposition,
            "xattr_names": [],
            "entry_count": len(self.entries),
            "entry_metadata_sha256": hashlib.sha256(canonical(self.entries)).hexdigest(),
            "reader_witness": self.reader_witness,
        }

    def _active(self, timer: int = TIMER) -> None:
        if self.custody is not None:
            self.custody._role_active(timer)  # noqa: SLF001 -- Original protected Root resource owner.

    def active_parent(self) -> int:
        """Duplicate this actual activated inode, never ask the old API to accept /data."""
        self._active()
        require(not self.restored and self.fd >= 0)
        current = self._same_inode()
        require((current["uid"], current["gid"], current["mode"]) == (0, 0, stat.S_IFDIR | 0o755))
        return os.dup(self.fd)

    def activate(self) -> None:
        self._active()
        require(not self.started and not self.restored)
        require(self._same_inode() == self.before)
        if self.disposition == "ROOT_SAFE":
            return
        require(_has_chown())
        self.started = True  # A raised native write can leave a partially changed real inode.
        os.fchown(self.fd, 0, 0)
        self._active()
        os.fchmod(self.fd, 0o755)
        self._active()
        current = self._same_inode()
        require((current["uid"], current["gid"], current["mode"]) == (0, 0, stat.S_IFDIR | 0o755))

    def restore(self, *, timer: int = TIMER) -> None:
        self._active(timer)
        require(not self.restored)
        current = self._same_inode()
        identity = current["uid"], current["gid"], current["mode"]
        original = self.before["uid"], self.before["gid"], self.before["mode"]
        allowed = {original}
        if self.started:
            allowed.update({(0, 0, stat.S_IFDIR | 0o750), (0, 0, stat.S_IFDIR | 0o755)})
        require(identity in allowed)
        # Root can search only after activation; an unchanged legacy directory was never mutated.
        changed_entries = False
        if self.started or self.disposition == "ROOT_SAFE":
            changed_entries = _inventory(self.fd, absent_portal=False)["entries"] != self.entries
        if self.started:
            require(_has_chown())
            # Keep the exact original FD while restoring; never chown a raced named replacement.
            os.fchmod(self.fd, stat.S_IMODE(self.before["mode"]))
            self._active(timer)
            os.fchown(self.fd, self.before["uid"], self.before["gid"])
            self._active(timer)
        after = self._same_inode()
        require((after["uid"], after["gid"], after["mode"]) == original)
        self.after, self.restored = after, True
        self.entries_preserved = not changed_entries
        if changed_entries:
            raise RuntimeError("TRADE_PORTAL_DATA_PREEXISTING_ENTRIES_CHANGED")

    def report(self) -> dict[str, object]:
        require(self.restored and self.entries_preserved)
        after = self.after
        if after is None:
            raise RuntimeError("TRADE_PORTAL_DATA_RESTORE_UNOBSERVED")
        return {
            "before": self.before_record(),
            "after": after,
            "ownership_window_applied": self.started,
            "entries_preserved": True,
            "restored": True,
            "ctime_changed": self.before["ctime_ns"] != after["ctime_ns"],
        }

    def close(self) -> None:
        failures = []
        for name in ("fd", "anchor", "parent"):
            descriptor = getattr(self, name)
            setattr(self, name, -1)  # Never retry an ambiguous numeric close.
            if descriptor >= 0:
                try:
                    os.close(descriptor)
                except OSError as error:
                    failures.append(error)
        if failures:
            raise BaseExceptionGroup("data window descriptors", failures)


AT_EMPTY_PATH = 0x1000
AT_SYMLINK_NOFOLLOW = 0x100


def _chown_held_directory(fd: int) -> None:
    """Native O_PATH target, avoiding a named replacement during fresh-prefix cleanup."""
    libc = ctypes.CDLL(None, use_errno=True)
    call = libc.fchownat
    call.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_int]
    call.restype = ctypes.c_int
    require(call(fd, b"", 0, 0, AT_EMPTY_PATH | AT_SYMLINK_NOFOLLOW) == 0)


def retirement_capabilities() -> None:
    """No metadata effects: invalid FD probe rejects unsupported native libc/kernel ABI."""
    require(sys.platform == "linux" and os.getresuid() == (0,) * 3 and _has_chown())
    libc = ctypes.CDLL(None, use_errno=True)
    call = libc.fchownat
    call.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_int]
    call.restype = ctypes.c_int
    require(call(-1, b"", 0, 0, AT_EMPTY_PATH | AT_SYMLINK_NOFOLLOW) == -1)
    require(ctypes.get_errno() == errno.EBADF)


RETIREMENT_DEPTH_LIMIT = 64
RETIREMENT_ENTRY_LIMIT = 20_000
RETIREMENT_DIRECTORY_MODE = 0o700


def _retirement_identity(info: os.stat_result) -> tuple[int, ...]:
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


def _retirement_require(value: object, word: str) -> None:
    if not value:
        raise RuntimeError("TRADE_PORTAL_PREFIX_" + word)


def _close_retirement_fds(descriptors: list[int], primary: BaseException | None) -> None:
    failures: list[BaseException] = []
    while descriptors:
        descriptor = descriptors.pop()
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except OSError as error:
                failures.append(error)
    if failures:
        if primary is not None:
            prior = primary.__cause__
            raise primary from BaseExceptionGroup(
                "fresh prefix descriptors", ([prior] if prior else []) + failures
            )
        raise BaseExceptionGroup("fresh prefix descriptors", failures)


class _ClosedPrefixLinks:
    """Real names in ONE born prefix; retain O_PATH, never file payloads."""

    def __init__(self, active: Callable[[], None]) -> None:
        self.active = active
        self.rows: dict[tuple[int, int], tuple[int, ...]] = {}
        self.paths: dict[tuple[str, ...], tuple[int, int]] = {}
        self.remaining: dict[tuple[int, int], int] = {}
        self.fds: dict[tuple[int, int], int] = {}
        self.sealed = False

    def add(self, directory: int, name: str, parts: tuple[str, ...], row: tuple[int, ...]) -> None:
        self.active()
        regular = stat.S_ISREG(row[2])
        _retirement_require(regular or (stat.S_ISSOCK(row[2]) and row[5] == 1), "KIND_OR_LINKS")
        key = row[0], row[1]
        _retirement_require(not self.sealed and parts not in self.paths, "PLAN_CHANGED")
        _retirement_require(key not in self.rows or self.rows[key] == row, "ALIAS_METADATA_CHANGED")
        if regular and row[5] > 1 and key not in self.fds:
            descriptor = os.open(name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
            self.fds[key] = descriptor
            _retirement_require(
                _retirement_identity(os.fstat(descriptor)) == row, "ALIAS_HELD_CHANGED"
            )
        self.paths[parts] = key
        self.rows[key] = row
        self.remaining[key] = self.remaining.get(key, 0) + 1

    def seal(self) -> None:
        self.active()
        for key, row in self.rows.items():
            self.active()
            _retirement_require(self.remaining[key] == row[5], "LINKS_NOT_CLOSED_INSIDE_PREFIX")
            if key in self.fds:
                _retirement_require(
                    _retirement_identity(os.fstat(self.fds[key])) == row, "ALIAS_HELD_CHANGED"
                )
        self.sealed = True

    def unlink(
        self, parts: tuple[str, ...], directory: int, name: str, *, check: Callable[[], None]
    ) -> None:
        self.active()
        _retirement_require(self.sealed and parts in self.paths, "LEAF_NOT_PLANNED")
        key = self.paths[parts]
        before = self.rows[key]
        if key not in self.fds:
            self.fds[key] = os.open(
                name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
            )
        descriptor = self.fds[key]
        check()
        named = _retirement_identity(os.stat(name, dir_fd=directory, follow_symlinks=False))
        _retirement_require(
            named == before == _retirement_identity(os.fstat(descriptor)), "LEAF_CHANGED"
        )
        self.active()
        check()
        _retirement_require(
            _retirement_identity(os.stat(name, dir_fd=directory, follow_symlinks=False))
            == before
            == _retirement_identity(os.fstat(descriptor)),
            "LEAF_CHANGED",
        )
        os.unlink(name, dir_fd=directory)
        # Only this confirmed unlink can spend one link; the held inode supplies its new ctime.
        self.remaining[key] -= 1
        del self.paths[parts]
        after = _retirement_identity(os.fstat(descriptor))
        _retirement_require(
            after[:5] == before[:5]
            and after[5] == before[5] - 1
            and after[6:8] == before[6:8]
            and after[5] == self.remaining[key],
            "UNLINK_PROGRESS_UNRESOLVED",
        )
        self.rows[key] = after
        os.fsync(directory)
        if not self.remaining[key]:
            closing = self.fds.pop(key)
            os.close(
                closing
            )  # Consume ownership before an ambiguous close; never retry the number.

    def close(self, primary: BaseException | None = None) -> None:
        descriptors, self.fds = list(self.fds.values()), {}
        _close_retirement_fds(descriptors, primary)


def _retirement_edges(
    edges: list[tuple[int, str, int, tuple[int, ...]]], active: Callable[[], None]
) -> None:
    for parent, name, held, expected in edges:
        active()
        _retirement_require(
            _retirement_identity(os.fstat(held))[:5]
            == _retirement_identity(os.stat(name, dir_fd=parent, follow_symlinks=False))[:5]
            == expected[:5],
            "ANCESTOR_CHANGED",
        )


class _ClosedPrefixTree:
    """Complete metadata plan and held-inode link custody for one caller-owned root FD."""

    def __init__(
        self,
        root: int,
        allowed_uids: frozenset[int],
        *,
        active: Callable[[], None],
        check_root: Callable[[], None],
        prepare: Callable[[int], int] | None,
    ) -> None:
        self.root, self.allowed_uids = root, allowed_uids
        self.active, self.check_root, self.prepare = active, check_root, prepare
        self.device = os.fstat(root).st_dev
        self.plan: dict[tuple[str, ...], tuple[int, ...]] = {}
        self.links = _ClosedPrefixLinks(active)

    def _check_edges(self, edges: list[tuple[int, str, int, tuple[int, ...]]]) -> None:
        self.check_root()
        _retirement_edges(edges, self.active)

    def _child(
        self,
        directory: int,
        name: str,
        path: tuple[str, ...],
        row: tuple[int, ...],
        *,
        removing: bool,
        edges: list[tuple[int, str, int, tuple[int, ...]]],
    ) -> None:
        anchor = child = -1
        try:
            anchor = os.open(
                name,
                os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=directory,
            )
            _retirement_require(_retirement_identity(os.fstat(anchor)) == row, "DIRECTORY_CHANGED")
            child = (
                self.prepare(anchor)
                if self.prepare is not None and not removing
                else os.open(".", DIR_FLAGS, dir_fd=anchor)
            )
            actual = _retirement_identity(os.fstat(child))
            _retirement_require(
                actual[:2] == row[:2] and actual[3] in self.allowed_uids, "DIRECTORY_CHANGED"
            )
            if removing:
                _retirement_require(actual[:5] == self.plan[path][:5], "DIRECTORY_CHANGED")
            else:
                self.plan[path] = actual
            child_edges = [*edges, (directory, name, child, actual)]
            self.walk(child, path, removing=removing, edges=child_edges)
            if removing:
                self.active()
                self._check_edges(child_edges)
                os.rmdir(name, dir_fd=directory)
                os.fsync(directory)
        finally:
            _close_retirement_fds([child, anchor], sys.exception())

    def walk(
        self,
        directory: int,
        parts: tuple[str, ...],
        *,
        removing: bool,
        edges: list[tuple[int, str, int, tuple[int, ...]]],
    ) -> None:
        self.active()
        _retirement_require(len(parts) <= RETIREMENT_DEPTH_LIMIT, "DEPTH_LIMIT")
        names = sorted(os.listdir(directory))
        if removing:
            expected_names = sorted(path[-1] for path in self.plan if path[:-1] == parts)
            _retirement_require(names == expected_names, "DIRECTORY_ENTRIES_CHANGED")
        before_directory = _retirement_identity(os.fstat(directory))
        for name in names:
            self.active()
            _retirement_require(name not in {"", ".", ".."} and "/" not in name, "ENTRY_NAME")
            path = (*parts, name)
            row = _retirement_identity(os.stat(name, dir_fd=directory, follow_symlinks=False))
            _retirement_require(
                row[0] == self.device and row[3] in self.allowed_uids, "DEVICE_OR_UID"
            )
            if stat.S_ISDIR(row[2]):
                self._child(directory, name, path, row, removing=removing, edges=edges)
            elif removing:
                self.links.unlink(path, directory, name, check=lambda: self._check_edges(edges))
            else:
                self.links.add(directory, name, path, row)
                self.plan[path] = row
            _retirement_require(len(self.plan) <= RETIREMENT_ENTRY_LIMIT, "ENTRY_LIMIT")
        self.active()
        if not removing:
            _retirement_require(
                _retirement_identity(os.fstat(directory)) == before_directory, "DIRECTORY_CHANGED"
            )

    def run(self) -> None:
        primary: BaseException | None = None
        try:
            self.check_root()
            self.walk(self.root, (), removing=False, edges=[])
            self.links.seal()
            self.check_root()
            self.walk(self.root, (), removing=True, edges=[])
        except BaseException as error:  # noqa: BLE001 -- Preserve the first filesystem/deadline error through FD retirement.
            primary = error
        finally:
            self.links.close(primary)
        if primary is not None:
            raise primary


def _retire_closed_prefix_fd(
    root: int,
    allowed_uids: frozenset[int],
    *,
    active: Callable[[], None],
    check_root: Callable[[], None],
    prepare: Callable[[int], int] | None = None,
) -> None:
    """Own-FD mechanics: complete closure before unlink; no Root/profile fabrication."""
    active()
    _ClosedPrefixTree(
        root, allowed_uids, active=active, check_root=check_root, prepare=prepare
    ).run()


def _prepare_retirement_directory(anchor: int) -> int:
    current = os.fstat(anchor)
    if (current.st_uid, current.st_gid) != (0, 0):
        _chown_held_directory(anchor)
    child = os.open(".", DIR_FLAGS, dir_fd=anchor)
    try:
        if stat.S_IMODE(os.fstat(child).st_mode) != RETIREMENT_DIRECTORY_MODE:
            os.fchmod(child, 0o700)
    except BaseException as primary:
        _close_retirement_fds([child], primary)
        raise
    return child


def retire_fresh_prefix(prefix: Any, custody: Any, timer: int, original_uid: int) -> None:  # noqa: ANN401 -- One held, freshly born prefix; one metadata-only retirement boundary.
    """Metadata-only deletion of one freshly born, held prefix after ALL children reaped.

    No existing /data entry is visited here. Only successfully born prefixes
    retained by this same protected case are eligible: its original four Graph
    prefixes plus the five literal DEFAULT fixture prefixes in NativeDefaultLayout.
    No payload hashes or own-DATA authenticity census.
    Unknown kind/link/device/UID or named replacement holds the prefix and fence.
    """
    prefix.check_root()
    root = os.fstat(prefix.fd)
    original = (root.st_dev, root.st_ino)
    allowed_uids = {0, original_uid}
    os.fchown(prefix.fd, 0, 0)
    os.fchmod(prefix.fd, 0o700)
    actual = os.fstat(prefix.fd)
    prefix.root_attributes = actual.st_mode, actual.st_uid, actual.st_gid
    prefix.check_root()

    _retire_closed_prefix_fd(
        prefix.fd,
        frozenset(allowed_uids),
        active=lambda: custody._role_active(timer),  # noqa: SLF001 -- Existing native resource timer.
        check_root=prefix.check_root,
        prepare=_prepare_retirement_directory,
    )
    prefix.check_root()
    current = os.stat(prefix.name, dir_fd=prefix.parent_fd, follow_symlinks=False)
    require((current.st_dev, current.st_ino) == original)
    os.rmdir(prefix.name, dir_fd=prefix.parent_fd)
    os.fsync(prefix.parent_fd)
    prefix.created = False


BEFORE_NAME = "trade-portal-data-before.json"


def prove_restored(directory: int) -> None:
    """The fence rechecks actual final /data inode/ownership, not a report approval bit."""
    fd = os.open(BEFORE_NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
    try:
        info = os.fstat(fd)
        require(
            stat.S_ISREG(info.st_mode) and (info.st_uid, info.st_gid, info.st_nlink) == (0, 0, 1)
        )
        require(stat.S_IMODE(info.st_mode) == BEFORE_MODE and 0 < info.st_size <= MAX_METADATA)
        raw = os.read(fd, MAX_METADATA + 1)
        require(len(raw) == info.st_size and not os.read(fd, 1))
        require(_record(os.fstat(fd)) == _record(info))
        document = json.loads(raw, object_pairs_hook=_pairs, parse_constant=_constant)
        require(raw == canonical(document))
        before = document["stat"]
        current = _record(Path("/data").lstat())
        require(all(current[key] == before[key] for key in ("dev", "ino", "uid", "gid", "mode")))
        require(not os.listxattr("/data", follow_symlinks=False))
    finally:
        os.close(fd)
