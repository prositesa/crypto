"""The closed d856 retirement program (scripts/linux_gate.py ``_ROOT_ROLE_RETIRE``) run byte for
byte on the host against an in-memory fake of the Linux calls it makes.

Only the modules the program imports for native effects (os, select, time, ctypes) and the
fixed /proc reads are fakes; json, re, stat and errno are the real ones. hashlib passes every
digest through except one: the fixture binding.json stands in for the real one, so only its
sha256 is mapped onto the production BINDING_SHA pin (as the laptop tests substitute only the
raw-log pin). These are host checks of the program's own control flow (which effect it records
when, in which order it removes, which word it prints and that the unchanged CLEAN accepts its
namespace census), never a native census, deletion or acceptance on trader-test.
"""

import builtins
import contextlib
import errno
import hashlib
import io
import json
import stat
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from scripts import linux_gate as gate

if TYPE_CHECKING:
    from collections.abc import Callable

RUN = gate._RETIRE_RUN
BOOT = "6b1f2a40-0d5e-4c55-9a4e-2f1d4b7c9e10"
SELF_PID = 4242
OWNER_PID = 777
PROC_MAGIC, NS_MAGIC = 0x9FA0, 0x6E736673
O_RDONLY, O_WRONLY, O_CREAT, O_EXCL = 0, 0o1, 0o100, 0o200
O_NONBLOCK, O_DIRECTORY, O_NOFOLLOW, O_CLOEXEC = 0o4000, 0o200000, 0o400000, 0o2000000
NAMESPACES = {"mnt": 4026531841, "pid": 4026531836, "user": 4026531837}
VIEW = {
    "format": "linux-gate.native-namespace-view.v1",
    "mandatory": {name: {"dev": 4, "ino": ino} for name, ino in NAMESPACES.items()},
    "time_interface": {
        "paths": ["ns/time", "ns/time_for_children", "timens_offsets"],
        "state": "LSTAT_ABSENT",
    },
}
BASE = f"/scratch/linux-gate-installed-role/{RUN}"
ORDER = sorted(gate._RETIRE_TREE, key=lambda value: (-value.count("/"), value))
MUTATIONS = {"create", "write", "unlink", "rmdir"}


def _canonical(document: object) -> bytes:
    return json.dumps(document, sort_keys=True, separators=(",", ":")).encode("ascii")


@dataclass
class Node:
    kind: str  # "d", "f" or "l"
    mode: int
    uid: int = 0
    gid: int = 0
    dev: int = 27
    ino: int = 0
    data: bytes = b""
    text: str = ""
    target: "Node | None" = None
    fs: int = 0
    path: str = ""
    stamp: int = 0
    children: dict[str, "Node"] = field(default_factory=dict)

    def stat(self) -> SimpleNamespace:
        kind = {"d": stat.S_IFDIR, "f": stat.S_IFREG, "l": stat.S_IFLNK}[self.kind]
        links = 2 + sum(child.kind == "d" for child in self.children.values())
        size = {"d": 4096, "f": len(self.data), "l": len(self.text)}[self.kind]
        return SimpleNamespace(
            st_dev=self.dev,
            st_ino=self.ino,
            st_mode=kind | self.mode,
            st_uid=self.uid,
            st_gid=self.gid,
            st_nlink=links if self.kind == "d" else 1,
            st_size=size,
            st_mtime_ns=1794233000000000000 + self.stamp,
            st_ctime_ns=1794233000000000000 + self.stamp,
        )


@dataclass
class Handle:
    kind: str  # "node" or "timer"
    node: Node | None = None
    offset: int = 0


class _Storage:
    magic = 0


class _CLong:
    @staticmethod
    def from_buffer(storage: _Storage) -> SimpleNamespace:
        return SimpleNamespace(value=storage.magic)


class FakeLinux:
    """trader-test as the program sees it: one filesystem tree, an fd table and fault hooks."""

    def __init__(self) -> None:
        self.inodes = 1000
        self.clock = 0
        self.mask = 0o022
        self.fds: dict[int, Handle] = {}
        self.next_fd = 3
        self.expired = False
        self.events: list[tuple[str, str]] = []
        self.opened_files: list[str] = []
        self.uid = 0
        self.fault: Callable[[str, str], bool] = lambda _kind, _path: False
        self.after: Callable[[str, str], None] = lambda _kind, _path: None
        self.fail_timer_close = False
        self.expire_on: tuple[str, str] | None = None
        self.root = Node("d", 0o755, dev=1, ino=2, path="")
        self.binding = _canonical({"pack_sha256": gate._RETIRE_FAILED["source_pack_sha256"]})
        self._build()

    # --- the tree ---------------------------------------------------------------------------

    def add(self, parent: Node, name: str, node: Node) -> Node:
        if not node.ino:
            self.inodes += 1
            node.ino = self.inodes
        node.path = f"{parent.path}/{name}"
        parent.children[name] = node
        self.touch(parent)
        return node

    def touch(self, node: Node) -> None:
        self.clock += 1
        node.stamp = self.clock

    def file(self, parent: Node, name: str, data: bytes, mode: int = 0o444, **kw: Any) -> Node:
        return self.add(parent, name, Node("f", mode, data=data, **kw))

    def _build(self) -> None:
        proc = self.add(self.root, "proc", Node("d", 0o555, dev=3, fs=PROC_MAGIC))
        process = self.add(proc, str(SELF_PID), Node("d", 0o555, dev=3, fs=PROC_MAGIC))
        self.add(proc, "1", Node("d", 0o555, dev=3, fs=PROC_MAGIC))
        ns = self.add(process, "ns", Node("d", 0o511, dev=3, fs=PROC_MAGIC))
        for name, ino in NAMESPACES.items():
            target = Node("f", 0o444, dev=4, ino=ino, fs=NS_MAGIC)
            self.add(ns, name, Node("l", 0o777, dev=3, text=f"{name}:[{ino}]", target=target))
        self.add(self.root, "data", Node("d", 0o700, uid=1000, gid=1000, dev=30))
        scratch = self.add(self.root, "scratch", Node("d", 0o755))
        role = self.add(scratch, "linux-gate-installed-role", Node("d", 0o700))
        base = self.add(role, RUN, Node("d", 0o700, ino=27399923))
        staging = {"format": "linux-gate.role-staging.v1", "run": RUN, "dev": 27, "ino": 27399923}
        owner = {
            "format": "linux-gate.role-bootstrap-owner.v1",
            "run": RUN,
            "dev": 27,
            "ino": 27399923,
            "pid": OWNER_PID,
            "pgid": OWNER_PID,
            "session": OWNER_PID,
            "start_ticks": 12345,
            "boot_id": BOOT,
            "namespaces": VIEW,
        }
        self.file(base, "staging.json", _canonical(staging))
        self.file(base, "bootstrap-owner.json", _canonical(owner))
        self.file(base, "binding.json", self.binding)
        marker = {"format": "linux-gate.role-uncertainty.v1", "run": RUN}
        self.file(base, "uncertainty.json", _canonical(marker))
        pack = self.add(base, "pack", Node("d", 0o755))
        self.file(pack, "module.py", b"VALUE = 1\n", mode=0o644)
        self.add(pack, "current", Node("l", 0o777, text="module.py"))
        for relative in sorted(gate._RETIRE_TREE, key=lambda value: (value.count("/"), value)):
            kind, uid, gid, mode, extra = gate._RETIRE_TREE[relative]
            above, _, name = relative.rpartition("/")
            parent = self.node(f"{BASE}/{above}" if above else BASE)
            data = b"k" * extra if isinstance(extra, int) else b""
            self.add(parent, name, Node(kind, mode, uid=uid, gid=gid, data=data))

    def node(self, path: str) -> Node:
        node = self.root
        for part in path.strip("/").split("/"):
            node = node.children[part]
        return node

    def exists(self, path: str) -> bool:
        try:
            self.node(path)
        except KeyError:
            return False
        return True

    def snapshot(self) -> dict[str, tuple[Any, ...]]:
        found: dict[str, tuple[Any, ...]] = {}

        def walk(node: Node) -> None:
            for child in node.children.values():
                found[child.path] = (*vars(child.stat()).values(), child.data, child.text)
                walk(child)

        walk(self.root)
        return found

    # --- the os module -----------------------------------------------------------------------

    def _walk(self, name: str, dir_fd: int | None) -> tuple[Node, str]:
        if name.startswith("/"):
            node, parts = self.root, [part for part in name.split("/") if part]
        else:
            assert dir_fd is not None, name
            handle = self.fds[dir_fd]
            assert handle.node is not None
            node, parts = handle.node, name.split("/")
        if not parts:
            return node, ""
        for part in parts[:-1]:
            child = node.children.get(part)
            if child is None:
                raise FileNotFoundError(errno.ENOENT, name)
            node = child
        if node.kind != "d":
            raise NotADirectoryError(errno.ENOTDIR, name)
        return node, parts[-1]

    def _lookup(self, name: str, dir_fd: int | None, *, follow: bool) -> Node:
        parent, last = self._walk(name, dir_fd)
        node = parent if not last else parent.children.get(last)
        if node is None:
            raise FileNotFoundError(errno.ENOENT, name)
        if follow and node.kind == "l":
            if node.target is None:
                raise FileNotFoundError(errno.ENOENT, name)
            node = node.target
        return node

    def _handle(self, handle: Handle) -> int:
        fd, self.next_fd = self.next_fd, self.next_fd + 1
        self.fds[fd] = handle
        return fd

    def _node(self, fd: int) -> Node:
        if fd not in self.fds or self.fds[fd].node is None:
            raise OSError(errno.EBADF, "fd")
        return cast_node(self.fds[fd].node)

    def _event(self, kind: str, path: str) -> None:
        self.events.append((kind, path))
        if self.fault(kind, path):
            raise OSError(errno.EIO, f"{kind} {path}")
        if self.expire_on == (kind, path):
            self.expired = True
        self.after(kind, path)

    def os_open(
        self, name: str, flags: int, mode: int = 0o777, *, dir_fd: int | None = None
    ) -> int:
        parent, last = self._walk(name, dir_fd)
        node = parent if not last else parent.children.get(last)
        if node is None:
            if not flags & O_CREAT:
                raise FileNotFoundError(errno.ENOENT, name)
            node = self.add(parent, last, Node("f", mode & ~self.mask & 0o7777, dev=parent.dev))
            self.events.append(("create", node.path))
        elif flags & O_CREAT and flags & O_EXCL:
            raise FileExistsError(errno.EEXIST, name)
        if node.kind == "l":
            if flags & O_NOFOLLOW:
                raise OSError(errno.ELOOP, name)
            node = cast_node(node.target)
        if flags & O_DIRECTORY and node.kind != "d":
            raise NotADirectoryError(errno.ENOTDIR, name)
        if node.kind == "f":
            self.opened_files.append(node.path)
        return self._handle(Handle("node", node))

    def os_stat(
        self, name: str, *, dir_fd: int | None = None, follow_symlinks: bool = True
    ) -> SimpleNamespace:
        return self._lookup(name, dir_fd, follow=follow_symlinks).stat()

    def os_fstat(self, fd: int) -> SimpleNamespace:
        return self._node(fd).stat()

    def os_listdir(self, target: int | str) -> list[str]:
        node = (
            self._node(target)
            if isinstance(target, int)
            else self._lookup(target, None, follow=True)
        )
        if node.kind != "d":
            raise NotADirectoryError(errno.ENOTDIR, str(target))
        return list(reversed(node.children))  # The program must sort for itself.

    def os_close(self, fd: int) -> None:
        if fd not in self.fds:
            raise OSError(errno.EBADF, "close")
        handle = self.fds.pop(fd)
        if handle.kind == "timer" and self.fail_timer_close:
            raise OSError(errno.EIO, "close timer")

    def os_read(self, fd: int, size: int) -> bytes:
        handle = self.fds[fd]
        node = self._node(fd)
        chunk = node.data[handle.offset : handle.offset + size]
        handle.offset += len(chunk)
        return chunk

    def os_pread(self, fd: int, size: int, offset: int) -> bytes:
        return self._node(fd).data[offset : offset + size]

    def os_write(self, fd: int, data: memoryview) -> int:
        node = self._node(fd)
        node.data += bytes(data)
        self.touch(node)
        self._event("write", node.path)
        return len(data)

    def os_fsync(self, fd: int) -> None:
        self._event("fsync", self._node(fd).path)

    def _remove(self, name: str, dir_fd: int, *, directory: bool) -> None:
        parent, last = self._walk(name, dir_fd)
        node = parent.children.get(last)
        if node is None:
            raise FileNotFoundError(errno.ENOENT, name)
        if directory and node.kind != "d":
            raise NotADirectoryError(errno.ENOTDIR, name)
        if directory and node.children:
            raise OSError(errno.ENOTEMPTY, name)
        if not directory and node.kind == "d":
            raise IsADirectoryError(errno.EISDIR, name)
        del parent.children[last]
        self.touch(parent)
        self._event("rmdir" if directory else "unlink", node.path)

    def os_unlink(self, name: str, *, dir_fd: int) -> None:
        self._remove(name, dir_fd, directory=False)

    def os_rmdir(self, name: str, *, dir_fd: int) -> None:
        self._remove(name, dir_fd, directory=True)

    def os_readlink(self, name: str, *, dir_fd: int) -> str:
        node = self._lookup(name, dir_fd, follow=False)
        assert node.kind == "l"
        return node.text

    def os_umask(self, mask: int) -> int:
        previous, self.mask = self.mask, mask
        return previous

    def os_pidfd_open(self, pid: int) -> int:
        raise ProcessLookupError(errno.ESRCH, str(pid))  # Every recorded owner has exited.

    def os_timerfd_create(self, _clock: int, *, flags: int) -> int:
        assert flags
        return self._handle(Handle("timer"))

    def os_timerfd_settime_ns(self, fd: int, *, initial: int, interval: int) -> None:
        assert self.fds[fd].kind == "timer"
        assert (initial, interval) == (2000000000, 0)

    def module(self) -> SimpleNamespace:
        functions = {
            name.removeprefix("os_"): getattr(self, name)
            for name in dir(self)
            if name.startswith("os_")
        }
        return SimpleNamespace(
            **functions,
            O_RDONLY=O_RDONLY,
            O_WRONLY=O_WRONLY,
            O_CREAT=O_CREAT,
            O_EXCL=O_EXCL,
            O_NONBLOCK=O_NONBLOCK,
            O_DIRECTORY=O_DIRECTORY,
            O_NOFOLLOW=O_NOFOLLOW,
            O_CLOEXEC=O_CLOEXEC,
            TFD_CLOEXEC=O_CLOEXEC,
            TFD_NONBLOCK=O_NONBLOCK,
            getresuid=lambda: (self.uid, self.uid, self.uid),
            getresgid=lambda: (self.uid, self.uid, self.uid),
            getgroups=lambda: [0],
            getpid=lambda: SELF_PID,
            listxattr=lambda _path, **_options: [],
        )

    # --- select, time, ctypes, hashlib and the fixed /proc reads -----------------------------

    def select(self, readable: list[int], _w: list[int], _x: list[int], _t: int) -> tuple[Any, ...]:
        ready = [fd for fd in readable if self.fds[fd].kind == "timer" and self.expired]
        return ready, [], []

    def fstatfs(self, fd: int, storage: _Storage) -> int:
        storage.magic = self._node(fd).fs
        return 0

    def sha256(self, data: bytes) -> Any:
        if bytes(data) == self.binding:
            pinned = gate._RETIRE_FAILED["binding_sha256"]
            return SimpleNamespace(hexdigest=lambda: pinned)
        return hashlib.sha256(data)

    def proc_open(self, path: str, mode: str = "r", encoding: str | None = None) -> Any:
        processes = {1: (0, 1), SELF_PID: (1, SELF_PID)}
        if path == "/proc/sys/kernel/random/boot_id":
            assert (mode, encoding) == ("r", "ascii")
            return io.StringIO(BOOT + "\n")
        _, _, pid, name = path.split("/")
        assert mode == "rb"
        parent, group = processes[int(pid)]
        if name == "status":
            return io.BytesIO(b"Name:\tx\nUid:\t0\t0\t0\t0\nGid:\t0\t0\t0\t0\n")
        assert name == "stat"
        return io.BytesIO(f"{pid} (x) S {parent} {group} {group} 0 -1".encode("ascii"))


def cast_node(node: Node | None) -> Node:
    assert node is not None
    return node


def run(linux: FakeLinux, program: str, argv: list[str]) -> tuple[str, str]:
    """Execute the exact program text; the stdout and the SystemExit word it ended with."""
    modules = {
        "os": linux.module(),
        "select": SimpleNamespace(select=linux.select),
        "time": SimpleNamespace(CLOCK_MONOTONIC=1),
        "hashlib": SimpleNamespace(sha256=linux.sha256),
        "sys": SimpleNamespace(argv=["-c", *argv], version_info=(3, 14, 8, "final", 0)),
        "ctypes": SimpleNamespace(
            CDLL=lambda _name, **_options: SimpleNamespace(fstatfs=linux.fstatfs),
            sizeof=lambda _kind: 8,
            c_long=_CLong,
            create_string_buffer=lambda _size: _Storage(),
            byref=lambda value: value,
        ),
    }
    real_import = builtins.__import__

    def imported(name: str, *args: Any, **kwargs: Any) -> Any:
        return modules[name] if name in modules else real_import(name, *args, **kwargs)

    scope_builtins = {**vars(builtins), "__import__": imported, "open": linux.proc_open}
    code = compile(program, "<closed-role-program>", "exec")
    out = io.StringIO()
    word = ""
    with contextlib.redirect_stdout(out):
        try:
            exec(code, {"__name__": "__closed__", "__builtins__": scope_builtins})  # noqa: S102
        except SystemExit as stopped:
            word = str(stopped.code)
    return out.getvalue(), word


def census(linux: FakeLinux) -> str:
    out, word = run(linux, gate._ROOT_ROLE_RETIRE, ["census"])
    assert word == "", out
    [line] = [row for row in out.splitlines() if row.startswith("ROOT-ROLE-RETIRE-CENSUS ")]
    raw = line.removeprefix("ROOT-ROLE-RETIRE-CENSUS ").encode("ascii")
    return hashlib.sha256(raw).hexdigest()


def progress(out: str) -> dict[str, Any]:
    [line] = [row for row in out.splitlines() if row.startswith("ROOT-ROLE-RETIRE-PROGRESS ")]
    return dict(json.loads(line.removeprefix("ROOT-ROLE-RETIRE-PROGRESS ")))


def report(out: str, word: str) -> dict[str, Any]:
    """What the laptop records from this exact router answer."""
    output = out + word + "\n"
    found = gate._retire_router_word(output)
    return gate._retire_progress(output, closed=found is not None and found != "OUTPUT")


@pytest.fixture
def linux() -> FakeLinux:
    return FakeLinux()


def test_the_census_is_read_only_and_never_opens_a_layout_file(linux: FakeLinux) -> None:
    before = linux.snapshot()
    out, word = run(linux, gate._ROOT_ROLE_RETIRE, ["census"])
    assert word == ""
    body = json.loads(out.removeprefix("ROOT-ROLE-RETIRE-CENSUS "))
    assert sorted(body["layout"]) == sorted(gate._RETIRE_TREE)
    assert body["data"] == {
        "acl_access": "ABSENT",
        "acl_default": "ABSENT",
        "gid": 1000,
        "kind": "d",
        "mode": 0o700,
        "uid": 1000,
    }
    assert linux.snapshot() == before
    assert not [kind for kind, _path in linux.events if kind in MUTATIONS]
    assert not [path for path in linux.opened_files if "/adv12/" in path]
    assert linux.fds == {}


def test_retire_removes_the_rows_then_the_census_then_the_marker_and_clean_accepts_it(
    linux: FakeLinux,
) -> None:
    digest = census(linux)
    linux.events.clear()
    out, word = run(linux, gate._ROOT_ROLE_RETIRE, ["retire", digest])
    assert word == "", out
    [line] = out.splitlines()
    done = json.loads(line.removeprefix("ROOT-ROLE-RETIRED "))
    raw = linux.node(f"{BASE}/namespace-census.json").data
    assert done == {
        "format": "linux-gate.role-retired.v1",
        "marker": "REMOVED",
        "namespace_census_sha256": hashlib.sha256(raw).hexdigest(),
        "removed": ORDER,
    }
    entries = json.loads(raw)["entries"]
    assert sorted(entries) == [
        "binding.json",
        "bootstrap-owner.json",
        "pack",
        "pack/current",
        "pack/module.py",
        "staging.json",
    ]
    mutations = [(kind, path) for kind, path in linux.events if kind in MUTATIONS]
    assert mutations[: len(ORDER)] == [
        ("rmdir" if gate._RETIRE_TREE[row][0] == "d" else "unlink", f"{BASE}/{row}")
        for row in ORDER
    ]
    assert mutations[len(ORDER) :] == [
        ("create", f"{BASE}/namespace-census.json"),
        ("write", f"{BASE}/namespace-census.json"),
        ("unlink", f"{BASE}/uncertainty.json"),
    ]
    assert not [path for path in linux.opened_files if "/adv12/" in path]
    assert linux.fds == {}
    clean = [RUN, "27", "27399923", done["namespace_census_sha256"]]
    out, word = run(linux, gate._ROOT_ROLE_CLEAN, clean)
    assert (out, word) == ("ROOT-ROLE-NAMESPACE-REMOVED\n", "")
    assert linux.node("/scratch/linux-gate-installed-role").children == {}


def test_a_census_sha_that_differs_removes_nothing_and_prints_no_progress(
    linux: FakeLinux,
) -> None:
    digest = census(linux)
    before = linux.snapshot()
    other = ("0" if digest[0] != "0" else "1") + digest[1:]
    out, word = run(linux, gate._ROOT_ROLE_RETIRE, ["retire", other])
    assert (out, word) == ("", "ROOT_ROLE_RETIRE_REFUSED:CENSUS_CHANGED")
    assert linux.snapshot() == before
    assert report(out, word) == {"removed": [], "marker": "PRESENT", "namespace_census": "ABSENT"}


def test_a_failed_fsync_after_an_unlink_still_reports_that_removal(linux: FakeLinux) -> None:
    digest = census(linux)
    linux.fault = lambda kind, path: (kind, path) == ("fsync", f"{BASE}/adv12/data/sb/keys/sbgk")
    out, word = run(linux, gate._ROOT_ROLE_RETIRE, ["retire", digest])
    assert word == "ROOT_ROLE_RETIRE_REFUSED:REMOVE_IDENTITY"
    expected = {"marker": "PRESENT", "namespace_census": "ABSENT", "removed": [ORDER[0]]}
    assert progress(out) == expected
    assert report(out, word) == expected
    assert not linux.exists(f"{BASE}/{ORDER[0]}")
    assert all(linux.exists(f"{BASE}/{row}") for row in ORDER[1:])
    assert linux.exists(f"{BASE}/uncertainty.json")
    assert linux.fds == {}


def test_a_failed_fd_retirement_after_success_still_reports_every_removal(
    linux: FakeLinux,
) -> None:
    digest = census(linux)
    linux.fail_timer_close = True
    out, word = run(linux, gate._ROOT_ROLE_RETIRE, ["retire", digest])
    assert word == "ROOT_ROLE_RETIRE_REFUSED:FD_RETIREMENT"
    assert out.splitlines()[0].startswith("ROOT-ROLE-RETIRED ")
    sha = hashlib.sha256(linux.node(f"{BASE}/namespace-census.json").data).hexdigest()
    expected = {"marker": "REMOVED", "namespace_census": sha, "removed": ORDER}
    assert progress(out) == expected
    assert report(out, word) == expected
    assert not linux.exists(f"{BASE}/uncertainty.json")


def test_a_timer_before_the_marker_leaves_the_marker_and_reports_the_census(
    linux: FakeLinux,
) -> None:
    digest = census(linux)
    linux.expire_on = ("write", f"{BASE}/namespace-census.json")
    out, word = run(linux, gate._ROOT_ROLE_RETIRE, ["retire", digest])
    assert word == "ROOT_ROLE_RETIRE_REFUSED:TIMER"
    sha = hashlib.sha256(linux.node(f"{BASE}/namespace-census.json").data).hexdigest()
    expected = {"marker": "PRESENT", "namespace_census": sha, "removed": ORDER}
    assert progress(out) == expected
    assert report(out, word) == expected
    assert linux.exists(f"{BASE}/uncertainty.json")
    assert ("unlink", f"{BASE}/uncertainty.json") not in linux.events
    linux.expired = False  # CLEAN refuses for the marker, not for the spent timer.
    clean = [RUN, "27", "27399923", sha]
    assert run(linux, gate._ROOT_ROLE_CLEAN, clean) == ("", "ROOT_ROLE_CLEANUP_UNCONFIRMED")
    assert linux.exists(f"{BASE}/uncertainty.json")


@pytest.mark.parametrize("entry", ["uid", "group"])
def test_a_foreign_namespace_entry_leaves_the_marker_and_writes_no_census(
    entry: str, linux: FakeLinux
) -> None:
    digest = census(linux)
    base = linux.node(BASE)
    if entry == "uid":
        linux.file(base, "foreign.txt", b"x", mode=0o644, uid=1000)
    else:
        linux.file(linux.node(f"{BASE}/pack"), "shared", b"x", mode=0o644, uid=0, gid=1011)
    out, word = run(linux, gate._ROOT_ROLE_RETIRE, ["retire", digest])
    assert word == "ROOT_ROLE_RETIRE_REFUSED:NAMESPACE_FOREIGN"
    expected = {"marker": "PRESENT", "namespace_census": "ABSENT", "removed": ORDER}
    assert progress(out) == expected
    assert report(out, word) == expected
    assert linux.exists(f"{BASE}/uncertainty.json")
    assert not linux.exists(f"{BASE}/namespace-census.json")


def test_a_failed_fsync_after_the_marker_unlink_reports_the_marker_removed(
    linux: FakeLinux,
) -> None:
    digest = census(linux)
    marker = ("unlink", f"{BASE}/uncertainty.json")
    linux.fault = lambda kind, path: (kind, path) == ("fsync", BASE) and marker in linux.events
    out, word = run(linux, gate._ROOT_ROLE_RETIRE, ["retire", digest])
    assert word == "ROOT_ROLE_RETIRE_REFUSED:MARKER_RETIREMENT"
    sha = hashlib.sha256(linux.node(f"{BASE}/namespace-census.json").data).hexdigest()
    expected = {"marker": "REMOVED", "namespace_census": sha, "removed": ORDER}
    assert progress(out) == expected
    assert report(out, word) == expected
    assert not linux.exists(f"{BASE}/uncertainty.json")


def test_a_failed_census_write_reports_a_created_census_and_keeps_the_marker(
    linux: FakeLinux,
) -> None:
    digest = census(linux)
    linux.fault = lambda kind, path: (kind, path) == ("write", f"{BASE}/namespace-census.json")
    out, word = run(linux, gate._ROOT_ROLE_RETIRE, ["retire", digest])
    assert word == "ROOT_ROLE_RETIRE_REFUSED:NAMESPACE_CENSUS"
    expected = {"marker": "PRESENT", "namespace_census": "CREATED", "removed": ORDER}
    assert progress(out) == expected
    assert report(out, word) == expected
    assert linux.exists(f"{BASE}/uncertainty.json")


def test_a_changed_marker_after_the_rows_keeps_it_and_writes_no_census(linux: FakeLinux) -> None:
    digest = census(linux)

    def touch_marker(kind: str, path: str) -> None:
        if (kind, path) == ("rmdir", f"{BASE}/adv12"):
            linux.touch(linux.node(f"{BASE}/uncertainty.json"))  # Not the census marker row.

    linux.after = touch_marker
    out, word = run(linux, gate._ROOT_ROLE_RETIRE, ["retire", digest])
    assert word == "ROOT_ROLE_RETIRE_REFUSED:MARKER_RETIREMENT"
    expected = {"marker": "PRESENT", "namespace_census": "ABSENT", "removed": ORDER}
    assert progress(out) == expected
    assert linux.exists(f"{BASE}/uncertainty.json")
    assert not linux.exists(f"{BASE}/namespace-census.json")


@pytest.mark.parametrize("uid", [1000, 1011])
def test_a_non_root_process_refuses_before_any_call(uid: int, linux: FakeLinux) -> None:
    linux.uid = uid
    before = linux.snapshot()
    assert run(linux, gate._ROOT_ROLE_RETIRE, ["census"]) == (
        "",
        "ROOT_ROLE_RETIRE_REFUSED:CREDENTIALS",
    )
    assert (linux.events, linux.fds, linux.snapshot()) == ([], {}, before)
