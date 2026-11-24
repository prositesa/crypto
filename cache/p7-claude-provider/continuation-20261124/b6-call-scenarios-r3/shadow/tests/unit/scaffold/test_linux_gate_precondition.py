"""Native precondition census of the installed-role controls (scripts/linux_gate.py S2 and S3;
AGENTS.md lesson 75; Root Q1-Q8 and R1/R2 of 2026-11-09).

Nothing here reaches the router. The census program text runs byte for byte against an in-memory
fake of the Linux calls it makes (os, select, time, ctypes, sys; json, re, stat and errno are the
real ones), and the S2/S3 wiring runs with fakes of the ssh runner, the router-side bookkeeping
and the loaded control module. These are host DATA checks of control flow, never a native census,
a native record or acceptance on trader-test.
"""

import ast
import builtins
import contextlib
import errno
import hashlib
import io
import json
import os
import shlex
import stat
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from typing import Any, cast

import pytest
from scripts import linux_gate as gate
from scripts import linux_si9_root_control as control
from scripts.linux_gate import EXIT_GREEN, EXIT_INFRA, RouterJob, RouterLink, RouterTarget

LABEL = "L1"
KEY = "c" * 64
TARGET = RouterTarget("root@172.31.0.3", 22, "")


def _forged_target(host: object, port: object, *, name: str = "test") -> RouterTarget:
    """A target the closed selector's constructor refuses (Root 2026-11-09), built field by field
    so the S2 census's own literal-target check is still exercised on it (defence in depth)."""
    target = object.__new__(RouterTarget)
    for field_name, value in (("host", host), ("port", port), ("identity", ""), ("name", name)):
        object.__setattr__(target, field_name, value)
    return target


PREFIX = f"export PATH={gate.ROUTER_SYSTEM_PATH} && "
TEST_CONTAINER = f"{gate.TARGET_MARKER}trader-test 0\n"
CASES = (
    control.ROLE_CASE,
    control.METADATA_CASE,
    control.ADV12_CASE,
    "cli-installed",
    "core-trade",
    "core-trade-portal",
    gate.BRAIN_CLI_NATIVE_CASE,
    gate.BRAIN_CLI_APPROVED_NATIVE_CASE,
)
PACKED = ("scripts/linux_gate.py", "scripts/linux_si9_root_control.py")
SELF_PID = 4242
BOOT = "6b1f2a40-0d5e-4c55-9a4e-2f1d4b7c9e10"
NAMESPACES = {"mnt": 4026531841, "pid": 4026531836, "user": 4026531837}
PROC_MAGIC, NS_MAGIC = 0x9FA0, 0x6E736673
O_RDONLY, O_WRONLY, O_RDWR, O_CREAT, O_EXCL = 0, 0o1, 0o2, 0o100, 0o200
O_TRUNC, O_APPEND, O_NONBLOCK = 0o1000, 0o2000, 0o4000
O_DIRECTORY, O_NOFOLLOW, O_CLOEXEC = 0o200000, 0o400000, 0o2000000
WRITES = O_WRONLY | O_RDWR | O_CREAT | O_EXCL | O_TRUNC | O_APPEND
FULL_CAPS = (1 << 41) - 1
# The os surface of the census program and of the unchanged namespace observer it calls.
ALLOWED_OS = frozenset(
    {
        "close", "fstat", "getegid", "geteuid", "getgroups", "getpid", "getresgid", "getresuid",
        "listdir", "listxattr", "open", "read", "stat", "timerfd_create", "timerfd_settime_ns",
        "uname",
    }
)  # fmt: skip
HEALTHY_ROLE = {
    "adv12_mounts": "ABSENT",
    "adv12_production": "ABSENT",
    "caps_drop": "PRESENT",
    "caps_required": "PRESENT",
    "container": "TRADER_TEST",
    "credentials": "ROOT",
    "data_acl": "ABSENT",
    "data_search_capped": "DENIED",
    "groups": "ROOT_ONLY",
    "markers": "ABSENT",
    "prefix_metadata": "ABSENT",
    "prefix_parents": "ROOT_SAFE",
    "prefixes": "ABSENT",
    "uids_adv12": "ABSENT",
    "uids_role": "ABSENT",
}
NONCE = "L1--role-" + "a" * 32


def _status(uid: int, caps: int = FULL_CAPS) -> bytes:
    lines = [
        "Name:\tpython3",
        f"Uid:\t{uid}\t{uid}\t{uid}\t{uid}",
        "CapInh:\t0000000000000000",
        f"CapPrm:\t{caps:016x}",
        f"CapEff:\t{caps:016x}",
        f"CapBnd:\t{caps:016x}",
        "CapAmb:\t0000000000000000",
        "NoNewPrivs:\t0",
    ]
    return ("\n".join(lines) + "\n").encode("ascii")


MOUNTINFO = (
    b"22 1 0:21 / / rw,relatime - overlay overlay rw\n"
    b"35 22 259:3 / /data rw,relatime - ext4 /dev/nvme1n1 rw\n"
)


# --- an in-memory trader-test as the census program sees it ----------------------------------


@dataclass
class Node:
    kind: str  # "d", "f" or "l"
    mode: int
    uid: int = 0
    gid: int = 0
    dev: int = 27
    ino: int = 0
    data: bytes = b""
    target: "Node | None" = None
    fs: int = 0
    path: str = "/"
    children: dict[str, "Node"] = field(default_factory=dict)

    def stat(self) -> SimpleNamespace:
        kind = {"d": stat.S_IFDIR, "f": stat.S_IFREG, "l": stat.S_IFLNK}[self.kind]
        return SimpleNamespace(
            st_dev=self.dev,
            st_ino=self.ino,
            st_mode=kind | self.mode,
            st_uid=self.uid,
            st_gid=self.gid,
            st_nlink=1,
            st_size=len(self.data),
        )


class _Storage:
    magic = 0


class _CLong:
    @staticmethod
    def from_buffer(storage: _Storage) -> SimpleNamespace:
        return SimpleNamespace(value=storage.magic)


class FakeLinux:
    """One filesystem tree, an fd table, the process credentials and fault hooks."""

    def __init__(self) -> None:
        self.inodes = 100
        self.root = Node("d", 0o755, dev=1, ino=2)
        self.fds: dict[int, Node | None] = {}  # None: the census timer
        self.offsets: dict[int, int] = {}
        self.next_fd = 3
        self.closes: list[int] = []
        self.calls: list[str] = []
        self.stats: list[str] = []
        self.opened: list[tuple[str, int]] = []
        self.expired = False
        self.uid = self.gid = 0
        self.groups = [0]
        self.nodename, self.machine = "trader-test", "aarch64"
        self.acl: tuple[str, ...] = ()
        self.xattr_error: int | None = None
        self.stat_errors: dict[str, int] = {}
        self.open_errors: dict[str, int] = {}
        self.read_errors: dict[str, int] = {}
        self.listdir_errors: dict[str, int] = {}
        self.close_fault: Callable[[str], bool] = lambda _path: False
        self._build()

    # --- the tree -------------------------------------------------------------------------

    def add(self, path: str, node: Node) -> Node:
        above, _, name = path.rpartition("/")
        parent = self.node(above or "/")
        self.inodes += 1
        node.ino = node.ino or self.inodes
        node.path = path
        parent.children[name] = node
        return node

    def directory(self, path: str, mode: int = 0o755, **kw: Any) -> Node:
        return self.add(path, Node("d", mode, **kw))

    def file(self, path: str, data: bytes, mode: int = 0o444, **kw: Any) -> Node:
        return self.add(path, Node("f", mode, data=data, **kw))

    def directories(self, path: str, mode: int) -> Node:
        """mkdir -p: missing ancestors of a fixture path (on Linux the S3 run root is
        tmp_path, /scratch/basetemp/<test>/runs) become root-owned 0755 directories; the leaf
        keeps its own mode. Existing ancestors are left unchanged."""
        parts = [part for part in path.split("/") if part]
        node = self.root
        for index, part in enumerate(parts[:-1], 1):
            if part not in node.children:
                self.directory("/" + "/".join(parts[:index]))
            node = node.children[part]
        return self.directory(path, mode)

    def node(self, path: str) -> Node:
        node = self.root
        for part in [part for part in path.split("/") if part]:
            node = node.children[part]
        return node

    def remove(self, path: str) -> None:
        above, _, name = path.rpartition("/")
        del self.node(above or "/").children[name]

    def _build(self) -> None:
        for path in ("/usr", "/usr/local", "/usr/local/lib", "/opt", "/run"):
            self.directory(path)
        self.directory("/data", 0o750, uid=1000, gid=1000)
        self.directory("/scratch")
        self.directories(gate.ROOT_ROLE_RUNS, 0o700)
        proc = {"dev": 3, "fs": PROC_MAGIC}
        self.directory("/proc", 0o555, **proc)
        self.directory("/proc/self", 0o555, **proc)
        self.file("/proc/self/status", _status(0), **proc)
        self.file("/proc/self/mountinfo", MOUNTINFO, **proc)
        for path in ("/proc/sys", "/proc/sys/kernel", "/proc/sys/kernel/random"):
            self.directory(path, 0o555, **proc)
        self.file("/proc/sys/kernel/random/boot_id", (BOOT + "\n").encode("ascii"), **proc)
        self.directory("/proc/1", 0o555, **proc)
        self.file("/proc/1/status", _status(0), **proc)
        self.directory(f"/proc/{SELF_PID}", 0o555, **proc)
        self.file(f"/proc/{SELF_PID}/status", _status(0), **proc)
        self.directory(f"/proc/{SELF_PID}/ns", 0o511, **proc)
        for name, ino in NAMESPACES.items():
            target = Node("f", 0o444, dev=4, ino=ino, fs=NS_MAGIC, path=f"ns:{name}")
            self.add(f"/proc/{SELF_PID}/ns/{name}", Node("l", 0o777, dev=3, target=target))

    def nonce(self, name: str = NONCE, *, marker: bool = False, mode: int = 0o700) -> Node:
        found = self.directory(f"{gate.ROOT_ROLE_RUNS}/{name}", mode)
        if marker:
            self.file(f"{gate.ROOT_ROLE_RUNS}/{name}/uncertainty.json", b"{}")
        return found

    # --- the os module ----------------------------------------------------------------------

    def _full(self, name: str, dir_fd: int | None) -> str:
        if name.startswith("/"):
            return name
        parent = self.fds[dir_fd] if dir_fd is not None else None
        assert parent is not None, name
        return parent.path.rstrip("/") + "/" + name

    def _resolve(self, name: str, dir_fd: int | None, *, follow: bool) -> Node:
        if name.startswith("/"):
            node, parts = self.root, [part for part in name.split("/") if part]
        else:
            start = self.fds[dir_fd] if dir_fd is not None else None
            assert start is not None, name
            node, parts = start, name.split("/")
        for part in parts[:-1]:
            child = node.children.get(part)
            if child is not None and child.kind == "l":
                child = child.target  # The kernel follows an intermediate link.
            if child is None:
                raise FileNotFoundError(errno.ENOENT, name)
            if child.kind != "d":
                raise NotADirectoryError(errno.ENOTDIR, name)
            node = child
        if not parts:
            return node
        leaf = node.children.get(parts[-1])
        if leaf is not None and follow and leaf.kind == "l":
            leaf = leaf.target
        if leaf is None:
            raise FileNotFoundError(errno.ENOENT, name)
        return leaf

    def _fd(self, node: Node | None) -> int:
        fd, self.next_fd = self.next_fd, self.next_fd + 1
        self.fds[fd] = node
        self.offsets[fd] = 0
        return fd

    def os_open(
        self, name: str, flags: int, mode: int = 0o777, *, dir_fd: int | None = None
    ) -> int:
        del mode
        full = self._full(name, dir_fd)
        self.opened.append((full, flags))
        if full in self.open_errors:
            raise OSError(self.open_errors[full], full)
        node = self._resolve(name, dir_fd, follow=False)
        if node.kind == "l":
            if flags & O_NOFOLLOW:
                raise OSError(errno.ELOOP, full)
            if node.target is None:
                raise FileNotFoundError(errno.ENOENT, full)
            node = node.target
        if flags & O_DIRECTORY and node.kind != "d":
            raise NotADirectoryError(errno.ENOTDIR, full)
        return self._fd(node)

    def os_read(self, fd: int, size: int) -> bytes:
        node = self.fds[fd]
        assert node is not None
        if node.path in self.read_errors:
            raise OSError(self.read_errors[node.path], node.path)
        offset = self.offsets[fd]
        chunk = node.data[offset : offset + size]
        self.offsets[fd] = offset + len(chunk)
        return chunk

    def os_close(self, fd: int) -> None:
        self.closes.append(fd)
        if fd not in self.fds:
            raise OSError(errno.EBADF, "close")
        node = self.fds.pop(fd)
        self.offsets.pop(fd, None)
        path = "timer" if node is None else node.path
        if self.close_fault(path):
            raise OSError(errno.EIO, f"close {path}")  # Linux has closed it anyway.

    def os_stat(
        self, name: str, *, dir_fd: int | None = None, follow_symlinks: bool = True
    ) -> SimpleNamespace:
        full = self._full(name, dir_fd)
        self.stats.append(full)
        if full in self.stat_errors:
            raise OSError(self.stat_errors[full], full)
        return self._resolve(name, dir_fd, follow=follow_symlinks).stat()

    def os_fstat(self, fd: int) -> SimpleNamespace:
        node = self.fds[fd]
        assert node is not None
        return node.stat()

    def os_listdir(self, target: int | str) -> list[str]:
        if isinstance(target, int):
            node = self.fds[target]
            assert node is not None
        else:
            node = self._resolve(target, None, follow=True)
        if node.path in self.listdir_errors:
            raise OSError(self.listdir_errors[node.path], node.path)
        return list(reversed(node.children))  # The program must sort where order matters.

    def os_listxattr(self, path: str, *, follow_symlinks: bool = True) -> list[str]:
        assert (path, follow_symlinks) == ("/data", False)
        if self.xattr_error is not None:
            raise OSError(self.xattr_error, path)
        return list(self.acl)

    def os_timerfd_create(self, _clock: int, *, flags: int) -> int:
        assert flags
        return self._fd(None)

    def os_timerfd_settime_ns(self, fd: int, *, initial: int, interval: int) -> None:
        assert self.fds[fd] is None
        assert (initial, interval) == (2000000000, 0)

    def module(self) -> SimpleNamespace:
        functions: dict[str, Callable[..., Any]] = {
            "open": self.os_open,
            "read": self.os_read,
            "close": self.os_close,
            "stat": self.os_stat,
            "fstat": self.os_fstat,
            "listdir": self.os_listdir,
            "listxattr": self.os_listxattr,
            "timerfd_create": self.os_timerfd_create,
            "timerfd_settime_ns": self.os_timerfd_settime_ns,
            "getresuid": lambda: (self.uid, self.uid, self.uid),
            "getresgid": lambda: (self.gid, self.gid, self.gid),
            "getgroups": lambda: list(self.groups),
            "geteuid": lambda: self.uid,
            "getegid": lambda: self.gid,
            "getpid": lambda: SELF_PID,
            "uname": lambda: SimpleNamespace(nodename=self.nodename, machine=self.machine),
        }

        def recorded(name: str, function: Callable[..., Any]) -> Callable[..., Any]:
            def call(*args: Any, **kwargs: Any) -> Any:
                self.calls.append(name)
                return function(*args, **kwargs)

            return call

        return SimpleNamespace(
            **{name: recorded(name, function) for name, function in functions.items()},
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
        )

    def select(self, readable: list[int], _w: list[int], _x: list[int], _t: int) -> tuple[Any, ...]:
        return [fd for fd in readable if self.fds.get(fd, 0) is None and self.expired], [], []

    def fstatfs(self, fd: int, storage: _Storage) -> int:
        node = self.fds[fd]
        assert node is not None
        storage.magic = node.fs
        return 0

    def modules(self, argv: Sequence[str]) -> dict[str, Any]:
        return {
            "os": self.module(),
            "select": SimpleNamespace(select=self.select),
            "time": SimpleNamespace(CLOCK_MONOTONIC=1),
            "sys": SimpleNamespace(argv=["-c", *argv]),
            "ctypes": SimpleNamespace(
                CDLL=lambda _name, **_options: SimpleNamespace(fstatfs=self.fstatfs),
                sizeof=lambda _kind: 8,
                c_long=_CLong,
                create_string_buffer=lambda _size: _Storage(),
                byref=lambda value: value,
            ),
        }


def _builtins(linux: FakeLinux, argv: Sequence[str]) -> dict[str, Any]:
    modules = linux.modules(argv)
    real_import = builtins.__import__

    def imported(name: str, *args: Any, **kwargs: Any) -> Any:
        return modules[name] if name in modules else real_import(name, *args, **kwargs)

    return {**vars(builtins), "__import__": imported}


def run_program(linux: FakeLinux, argv: Sequence[str] = ("role", "test")) -> tuple[str, str]:
    """The exact S2 ssh program text; its stdout and the SystemExit word it ended with."""
    code = compile(gate._PRECONDITION_CENSUS_PROGRAM, "<census-program>", "exec")
    out = io.StringIO()
    word = ""
    with contextlib.redirect_stdout(out):
        try:
            exec(code, {"__name__": "__census__", "__builtins__": _builtins(linux, argv)})  # noqa: S102
        except SystemExit as stopped:
            word = str(stopped.code)
    return out.getvalue(), word


def census_scope(linux: FakeLinux) -> dict[str, Any]:
    """The exact S3 census text (definitions only) with the fake os surface."""
    scope: dict[str, Any] = {"__name__": "__census__", "__builtins__": _builtins(linux, ())}
    exec(compile(gate._PRECONDITION_CENSUS_TEXT, "<census-text>", "exec"), scope)  # noqa: S102
    return scope


def role_census(linux: FakeLinux) -> dict[str, Any]:
    out, word = run_program(linux)
    assert word == "", out
    [line] = [row for row in out.splitlines() if row.startswith(gate.PRECONDITION_MARKER)]
    raw = line.removeprefix(gate.PRECONDITION_MARKER).encode("ascii")
    return gate.precondition_census_problems("role", raw)


def control_census(linux: FakeLinux) -> dict[str, Any]:
    return dict(census_scope(linux)["_precondition_census"]("control"))


def _closed_once(linux: FakeLinux) -> None:
    """Every descriptor was closed and none twice (an ambiguous number is never closed again)."""
    assert linux.fds == {}
    assert len(linux.closes) == len(set(linux.closes))


def _causes(error: BaseException | None) -> list[BaseException]:
    found: list[BaseException] = []
    while error is not None:
        found.append(error)
        error = error.__cause__
    return found


# --- static: the program, its literals, the command and the declarations ---------------------


def _census_function() -> ast.FunctionDef:
    tree = ast.parse(gate._PRECONDITION_CENSUS_SOURCE)
    [function] = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_precondition_census"
    ]
    return function


def _literal(name: str) -> Any:
    for node in ast.walk(_census_function()):
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == name
        ):
            return ast.literal_eval(node.value)
    raise AssertionError(name)


def test_census_program_is_read_only_by_its_ast() -> None:
    function = _census_function()
    imports = {
        alias.name for node in ast.walk(function) if isinstance(node, ast.Import)
        for alias in node.names
    }  # fmt: skip
    assert imports == {"errno", "os", "re", "select", "stat", "time"}
    used = {
        node.attr
        for node in ast.walk(function)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "os"
        and not node.attr.isupper()
    }
    assert used <= ALLOWED_OS - {"fstat", "getpid"}
    flags = {
        node.attr
        for node in ast.walk(function)
        if isinstance(node, ast.Attribute) and node.attr.startswith("O_")
    }
    assert flags == {"O_RDONLY", "O_DIRECTORY", "O_NOFOLLOW", "O_CLOEXEC"}
    names = {node.id for node in ast.walk(function) if isinstance(node, ast.Name)}
    assert not names & {"open", "exec", "eval", "getattr", "subprocess", "shutil", "pathlib"}
    markers = [
        node
        for node in ast.walk(function)
        if isinstance(node, ast.Call)
        and any(
            isinstance(arg, ast.Constant) and arg.value == "uncertainty.json" for arg in node.args
        )
    ]
    assert [ast.unparse(call.func) for call in markers] == ["lstat"]  # lstat only, never opened
    assert gate._PRECONDITION_CENSUS_TEXT.startswith(gate._ROOT_NATIVE_NAMESPACE_SOURCE)
    assert gate._PRECONDITION_CENSUS_PROGRAM.startswith(gate._PRECONDITION_CENSUS_TEXT)
    digest = hashlib.sha256(gate._PRECONDITION_CENSUS_TEXT.encode("utf-8")).hexdigest()
    assert digest == gate.PRECONDITION_CENSUS_SHA256


def test_census_literals_equal_the_owners_constants() -> None:
    walk = _literal("walk")
    parents = ("/usr/local/lib", "/opt", "/run")
    ancestors = [
        "/" + "/".join(parent.split("/")[1:index])
        for parent in parents
        for index in range(1, parent.count("/") + 2)
    ]
    assert list(walk) == list(dict.fromkeys(ancestors))
    assert _literal("prefixes") == control.ROLE_PREFIXES
    assert _literal("metadata_prefix") == control.METADATA_PREFIX
    assert _literal("production") == control.ADV12_PRODUCTION
    assert _literal("role_runs") == gate.ROOT_ROLE_RUNS
    calls = [node for node in ast.walk(_census_function()) if isinstance(node, ast.Call)]
    sets = [
        ast.literal_eval(call.args[0]) for call in calls if ast.unparse(call.func) == "frozenset"
    ]
    assert {control.ROLE_UID} in sets
    assert set(control.ADV12_UIDS) in sets
    [nonce] = [call for call in calls if ast.unparse(call.func) == "re.compile"]
    assert "^" + ast.literal_eval(nonce.args[0]) + "$" == gate._ROOT_ROLE_RUN_RE.pattern
    fields = _literal("role_fields")
    assert set(fields) == gate._PRECONDITION_ROLE_FIELDS
    assert len(fields) == len(set(fields))
    assert gate.ROOT_ROLE_FENCE == "uncertainty.json"
    # The mount point escapes are the supervisor _proc_mount_path grammar, read by AST.
    supervisor = ast.parse((gate.ROOT / "deploy/router/supervisor.py").read_text(encoding="utf-8"))
    [mount_path] = [
        node
        for node in supervisor.body
        if isinstance(node, ast.FunctionDef) and node.name == "_proc_mount_path"
    ]
    escapes = mount_path.body[0]
    assert isinstance(escapes, ast.Assign)
    assert _literal("escapes") == ast.literal_eval(escapes.value)


def test_census_command_is_fixed_and_fits_the_windows_command_line() -> None:
    argv = shlex.split(gate.target_census_command("role"))
    assert argv[:6] == ["exec", gate.ROUTER_PYTHON, "-I", "-S", "-B", "-c"]
    assert argv[6] == gate._PRECONDITION_CENSUS_PROGRAM
    assert argv[7:] == ["role", "test"]
    for purpose in ("control", "run", "", "role x"):
        with pytest.raises(gate.UsageError):
            gate.target_census_command(purpose)
    assert "'" not in gate._PRECONDITION_CENSUS_PROGRAM
    compile(gate._PRECONDITION_CENSUS_PROGRAM, "<census-program>", "exec")
    ssh = gate.ssh_argv(TARGET, "ssh", gate.remote_command(gate.target_census_command("role")))
    assert len(subprocess.list2cmdline(ssh)) < 32000


@pytest.mark.parametrize("target", ["test", "test2", "test3"])
def test_s2_census_binds_the_selected_closed_endpoint_and_native_hostname(
    tmp_path: Path, target: str
) -> None:
    """Read-only census DATA only: selected endpoint and expected native hostname agree."""
    linux = FakeLinux()
    linux.nodename = gate.target_hostname(target)
    calls: list[list[str]] = []

    def runner(
        argv: Sequence[str], *, cwd: Path, timeout_s: int, log: Path | None = None
    ) -> tuple[int, str]:
        del cwd, log
        assert timeout_s > 0
        calls.append(list(argv))
        words = shlex.split(list(argv)[-1].removeprefix(PREFIX))
        assert words[6] == gate._PRECONDITION_CENSUS_PROGRAM
        assert words[7:] == ["role", target]
        output, word = run_program(linux, words[7:])
        assert word == ""
        return 0, output

    endpoint = RouterTarget(gate.ROUTER_TEST_TARGETS[target][0], 22, "", target)
    link = RouterLink(endpoint, "ssh", "scp", runner)
    record, _digest = gate.remote_precondition_census(
        link,
        tmp_path,
        case="cli-installed",
        target=target,
        declare=lambda: gate._precondition_declared_role(
            "cli-installed", {PACKED[1]: Path(control.__file__).read_bytes()}
        ),
        bind=dict,
        evidence=tmp_path / gate.PRECONDITION_EVIDENCE,
    )
    assert len(calls) == 1  # No mkrun, upload, start or cleanup command was sent.
    assert record["target"] == {"host": endpoint.host, "port": endpoint.port}
    assert (record["verdict"], record["refusals"]) == ("ADMITTED", [])
    assert record["census"]["words"]["container"] == "TRADER_TEST"
    assert record["census"]["raw"]["container"]["nodename"] == endpoint.hostname
    _closed_once(linux)


@pytest.mark.parametrize(
    ("selected", "host", "port", "named"),
    [
        ("test2", "root@172.31.0.3", 22, "test2"),
        ("test3", "root@172.31.0.4", 22, "test3"),
        ("test2", "root@172.31.0.4", 22, "test3"),
        ("test4", "root@172.31.0.4", 22, "test4"),
        ("test2", "root@172.31.0.2", 22, "test2"),
        ("test2", "root@172.31.0.9", 22, "test2"),
        ("test2", "root@trader-test2", 22, "test2"),
        ("test2", "root@172.31.0.4", True, "test2"),
        ("test2", "root@172.31.0.4", 2222, "test2"),
    ],
)
def test_s2_mismatched_unknown_or_product_endpoint_refuses_before_remote(
    tmp_path: Path, selected: str, host: str, port: object, named: str
) -> None:
    calls: list[str] = []

    def runner(
        argv: Sequence[str], *, cwd: Path, timeout_s: int, log: Path | None = None
    ) -> tuple[int, str]:
        del argv, cwd, timeout_s, log
        calls.append("remote")
        raise AssertionError("mismatched endpoint reached remote")

    link = RouterLink(_forged_target(host, port, name=named), "ssh", "scp", runner)
    evidence = tmp_path / gate.PRECONDITION_EVIDENCE
    with pytest.raises(gate.PreconditionRefusedError) as failed:
        gate.remote_precondition_census(
            link,
            tmp_path,
            case="cli-installed",
            target=selected,
            declare=lambda: gate._precondition_declared_role(
                "cli-installed", {PACKED[1]: Path(control.__file__).read_bytes()}
            ),
            bind=dict,
            evidence=evidence,
        )
    assert failed.value.words == ("TARGET",)
    assert calls == []
    record = json.loads(evidence.read_text(encoding="utf-8"))
    assert (record["verdict"], record["refusals"], record["census"]) == (
        "REFUSED",
        ["TARGET"],
        None,
    )


@pytest.mark.parametrize("purpose", ["role", "control"])
@pytest.mark.parametrize(
    ("target", "answered", "word"),
    [
        ("test", "trader-test", "TRADER_TEST"),
        ("test2", "trader-test2", "TRADER_TEST"),
        ("test3", "trader-test3", "TRADER_TEST"),
        ("test2", "trader-test", "OTHER"),
        ("test2", "trader-test3", "OTHER"),
        ("test3", "trader-test2", "OTHER"),
        ("test2", "trader-vps", "OTHER"),
    ],
)
def test_census_container_word_is_bound_to_one_selected_hostname(
    purpose: str, target: str, answered: str, word: str
) -> None:
    """Exact census text on declared Linux DATA; never a native acceptance claim."""
    linux = FakeLinux()
    linux.nodename = answered
    if purpose == "role":
        output, refused = run_program(linux, (purpose, target))
        assert refused == ""
        raw = output.removeprefix(gate.PRECONDITION_MARKER).strip().encode("ascii")
        record = gate.precondition_census_problems(purpose, raw)
    else:
        record = census_scope(linux)["_precondition_census"](purpose, target)
    assert record["words"]["container"] == word
    assert record["raw"]["container"]["nodename"] == answered
    _closed_once(linux)


def _oracle_data_parent_words() -> set[str]:
    tree = ast.parse((gate.ROOT / control.ADV12_SOURCE).read_text(encoding="utf-8"))
    [entry] = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_root_adv12_controls"
    ]
    return {
        str(value.value)
        for node in ast.walk(entry)
        if isinstance(node, ast.Dict)
        for key, value in zip(node.keys, node.values, strict=True)
        if isinstance(key, ast.Constant)
        and key.value == "data_parent"
        and isinstance(value, ast.Constant)
    }


def test_declarations_are_closed_literals_read_from_the_packed_bytes() -> None:
    assert (
        set(control.ROLE_PRECONDITIONS)
        == {*CASES, gate.BRAIN_COMPOSED_NATIVE_CASE}
        == gate._ROOT_ROLE_CASES
    )
    source = Path(control.__file__).read_bytes()
    [node] = [
        node
        for node in ast.parse(source).body
        if isinstance(node, ast.Assign)
        and [getattr(target, "id", None) for target in node.targets] == ["ROLE_PRECONDITIONS"]
    ]
    assert isinstance(node.value, ast.Call)
    table = node.value.args[0]
    assert isinstance(table, ast.Dict)
    assert all(isinstance(key, ast.Constant) and type(key.value) is str for key in table.keys)
    packed = gate._precondition_declaration(source)
    loaded = gate._precondition_table(control.ROLE_PRECONDITIONS)
    assert packed == loaded
    assert gate._precondition_declaration_sha256(packed) == gate._precondition_declaration_sha256(
        loaded
    )
    adv12 = loaded[control.ADV12_CASE]
    assert set(adv12["data_search_capped"]) == _oracle_data_parent_words() == {"DENIED"}
    assert adv12["adv12_production"] == adv12["adv12_mounts"] == {"ABSENT"}
    # Root Q6: CHOWN/KILL for every installed case, the uid/bounding drops only where used.
    assert all(loaded[case]["caps_required"] == {"PRESENT"} for case in CASES)
    assert {
        case for case in (*CASES, gate.BRAIN_COMPOSED_NATIVE_CASE) if "caps_drop" in loaded[case]
    } == {
        control.ROLE_CASE,
        control.ADV12_CASE,
        gate.BRAIN_CLI_NATIVE_CASE,
        "core-trade",
        "core-trade-portal",
        gate.BRAIN_CLI_APPROVED_NATIVE_CASE,
        gate.BRAIN_COMPOSED_NATIVE_CASE,
    }
    declared, digest = gate._precondition_declared_role(control.ADV12_CASE, {PACKED[1]: source})
    assert declared["markers"] == {"ABSENT"}
    assert digest == gate._precondition_declaration_sha256(loaded)


def test_every_dispatched_root_case_is_declared_or_refused_before_its_effects() -> None:
    """Lesson 75 / Root Q8: every Root case _root_role_case dispatches has a declaration row (S2
    before mkrun, S3 before the fence) or refuses at both sites; none is skipped. The release
    case (PR201) has no reviewed declaration yet, so it is outside the declared set."""
    source = Path(gate.__file__).read_text(encoding="utf-8")
    [node] = [
        node
        for node in ast.parse(source).body
        if isinstance(node, ast.FunctionDef) and node.name == "_root_role_case"
    ]
    dispatched: set[str] = set()
    for compare in ast.walk(node):
        if isinstance(compare, ast.Compare) and ast.unparse(compare.left) == "case":
            [right] = compare.comparators
            value: object = (
                right.value
                if isinstance(right, ast.Constant)
                else getattr(gate, ast.unparse(right))
            )
            assert isinstance(value, str)
            dispatched.add(value)
    assert dispatched == {*CASES, gate.BRAIN_COMPOSED_NATIVE_CASE, gate.RELEASE_NATIVE_CASE}
    assert set(control.ROLE_PRECONDITIONS) == gate._ROOT_ROLE_CASES
    assert dispatched - {gate.RELEASE_NATIVE_CASE} == gate._ROOT_ROLE_CASES


def _mutated(old: str, new: str) -> bytes:
    text = Path(control.__file__).read_text(encoding="utf-8")
    assert text.count(old) >= 1
    return text.replace(old, new, 1).encode("utf-8")


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('"sbox-installed-role": (', "ROLE_CASE: ("),
        ("types.MappingProxyType(\n    {", "types.MappingProxyType(\n    x=1, *[{"),
        ('("caps_drop", ("PRESENT",)),', '("free_space", ("PRESENT",)),'),
        ('("caps_drop", ("PRESENT",)),', '("caps_drop", ("PLENTY",)),'),
        (
            '("caps_drop", ("PRESENT",)),',
            '("caps_drop", ("PRESENT",)), ("caps_drop", ("ABSENT",)),',
        ),
        ("ROLE_PRECONDITIONS = types", "ROLE_PRECONDITIONS = {}\nROLE_PRECONDITIONS = types"),
        ('("credentials", ("ROOT",)),', '("credentials", (ROOT_WORD,)),'),
        ("ROLE_PRECONDITIONS = types", "OTHER_NAME = types"),
    ],
)
def test_declaration_extraction_refuses_every_non_literal_form(old: str, new: str) -> None:
    mutated = _mutated(old, new)
    with pytest.raises(gate.PreconditionRefusedError) as refused:
        gate._precondition_declared_role(control.ROLE_CASE, {PACKED[1]: mutated})
    assert refused.value.words == ("DECLARATION",)


def test_ship_mode_is_record_only_with_the_native_readers_named() -> None:
    assert isinstance(gate._PRECONDITION_ENFORCED, frozenset)
    assert not gate._PRECONDITION_ENFORCED  # Root Q5: no automatic enforcement
    native = {"adv12_production", "prefix_parents", "uids_adv12", "uids_role"}
    assert native == gate._PRECONDITION_NATIVE_FIELDS
    assert set(gate.PRECONDITION_FIELDS) == {"role", "control"}
    assert gate.PRECONDITION_FIELDS["role"] == gate.PRECONDITION_FIELDS["control"] | {"markers"}
    assert set(gate.PRECONDITION_WORDS) == set(gate._PRECONDITION_REFUSAL)
    assert set(gate.PRECONDITION_WORDS) == gate.PRECONDITION_FIELDS["role"]


def test_control_module_top_level_is_definitions_only() -> None:
    tree = ast.parse(Path(control.__file__).read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.If):
            assert ast.unparse(node.test) == "__name__ == '__main__'"
            continue
        if isinstance(node, ast.Expr):
            assert isinstance(node.value, ast.Constant)
            continue
        assert isinstance(
            node, (ast.Import, ast.ImportFrom, ast.Assign, ast.FunctionDef, ast.ClassDef)
        ), ast.unparse(node)


def _segment(name: str) -> str:
    source = Path(gate.__file__).read_text(encoding="utf-8")
    [node] = [
        node
        for node in ast.parse(source).body
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name == name
    ]
    segment = ast.get_source_segment(source, node)
    assert segment is not None
    return hashlib.sha256(segment.encode("utf-8")).hexdigest()


def _call_order(function: str) -> list[str]:
    source = Path(gate.__file__).read_text(encoding="utf-8")
    [node] = [
        node
        for node in ast.parse(source).body
        if isinstance(node, ast.FunctionDef) and node.name == function
    ]
    calls = sorted(
        (call for call in ast.walk(node) if isinstance(call, ast.Call)),
        key=lambda call: (call.lineno, call.col_offset),
    )
    return [ast.unparse(call.func) for call in calls]


def test_s1_is_untouched_and_s2_s3_sit_before_their_effects() -> None:
    # Root Q8: the ordinary router run (S1) is not part of this lease; its code at 8e96edfe4.
    # Train56 integration: S1 is now main's closed-target-selector code (PR206) byte for byte
    # (_router_run, target_answer_problems, check_target), and router_main is main's with this
    # lease's one sbox-installed-adv12 dispatch name, as before.
    # p6-version (PR201; coordinator decision 2026-11-19, option B): router_main is train56's
    # (634f39a2) plus exactly one name, RELEASE_NATIVE_CASE, in its closed root-control
    # dispatch set; nothing else changed.
    # d856 freeze: the run these segments were frozen for is RETIRED (.cache/p6-full-closure/
    # claude-si9-operating-inventory-20261109/native-adv12-d856-retire/retire-report.json:
    # verdict RETIRED, retained [], root_census_ack_sha256 b47d7131...).
    assert {
        name: _segment(name)
        for name in (
            "_router_run",
            "router_main",
            "target_command",
            "target_answer_problems",
            "check_target",
        )
    } == {
        "_router_run": "4ed0d002a22da1cd2a47d32dbf3921cd75e0684a55be6ea1422c86a516fbd4a4",
        "router_main": "83afb1eb6d7dbeb953c6b95d80afc60127bdabdde8f9feed51026cfc8fcb34af",
        "target_command": "13ee5a0df51e9388769f5d271d90cd17b205715655b61fb24f08ae2eaa00ba6d",
        "target_answer_problems": (
            "4eb4278c1e2fcaffa3db79908e38c486332804ed875d54d58191a125c799f06c"
        ),
        "check_target": "3043cd6bfc48060f98e9c790743f11c6d69d3d38eb724a31ddd4fde3dce8ef09",
    }
    s2 = _call_order("_router_role_run")
    # PR201: the pack is written inside _release_public_pack (its write_pack over the immutable
    # public Git objects), so that call holds the pack-writing position of this order.
    assert "write_pack" in _call_order("_release_public_pack")
    assert "write_pack" not in s2
    order = [
        "_brain_cli_approved_preflight",
        "_public_source_metadata",
        "check_target",
        "_release_public_pack",
        "validate_root_role_run",
        "remote_precondition_census",
        "root_role_mkrun_command",
    ]
    assert [s2.index(name) for name in order] == sorted(s2.index(name) for name in order)
    source = Path(gate.__file__).read_text(encoding="utf-8")
    [run] = [
        node
        for node in ast.parse(source).body
        if isinstance(node, ast.FunctionDef) and node.name == "_router_role_run"
    ]
    guarded = {
        ast.unparse(call.func)
        for block in ast.walk(run)
        if isinstance(block, ast.Try)
        for call in ast.walk(block)
        if isinstance(call, ast.Call)
    }
    assert "remote_precondition_census" not in guarded  # A refusal has no CLEAN or guard row.
    s3 = _call_order("router_role_inner_main")
    # PR201: the installed-role run moved into _root_role_case (one dispatch per closed case),
    # so that call holds the run's position after the fence.
    assert "module.run_installed_role" in _call_order("_root_role_case")
    assert "module.run_installed_role" not in s3
    order = [
        "RouterLock.acquire",
        "_root_role_module",
        "_root_role_precondition_census",
        "_RootRoleFence",
        "_root_role_case",
    ]
    assert [s3.index(name) for name in order] == sorted(s3.index(name) for name in order)
    assert s3.count("_root_role_precondition_census") == 1
    for owner, callee in (
        ("_router_role_run", "remote_precondition_census"),
        ("router_role_inner_main", "_root_role_precondition_census"),
    ):
        [function] = [
            node
            for node in ast.parse(source).body
            if isinstance(node, ast.FunctionDef) and node.name == owner
        ]
        [call] = [
            node
            for node in ast.walk(function)
            if isinstance(node, ast.Call) and ast.unparse(node.func) == callee
        ]
        assert [ast.unparse(kw.value) for kw in call.keywords if kw.arg == "target"] == [
            "job.target"
        ]


# --- the program on a fake trader-test ------------------------------------------------------


def test_healthy_role_and_control_census_are_read_only_and_closed() -> None:
    linux = FakeLinux()
    census = role_census(linux)
    assert census["words"] == HEALTHY_ROLE
    assert census["raw"]["role_runs"] == {"nonces": 0, "marked": 0, "residue": 0, "foreign": 0}
    assert set(linux.calls) <= ALLOWED_OS
    assert not [flags for _path, flags in linux.opened if flags & WRITES]
    regular = [path for path, flags in linux.opened if not flags & O_DIRECTORY]
    assert all(path.startswith("/proc/") for path in regular), regular  # fixed records only
    assert not [path for path in linux.stats if path.endswith("uncertainty.json")]
    _closed_once(linux)
    declared = gate._precondition_table(control.ROLE_PRECONDITIONS)
    for case in CASES:
        with_markers = {**declared[case], "markers": frozenset({"ABSENT"})}
        assert gate.precondition_refusals(with_markers, census["words"]) == []
    linux = FakeLinux()
    inner = control_census(linux)
    assert inner["purpose"] == "control"
    assert inner["words"] == {k: v for k, v in HEALTHY_ROLE.items() if k != "markers"}
    assert "role_runs" not in inner["raw"]
    assert inner["raw"]["container"] == census["raw"]["container"]
    raw = gate._role_canonical(inner)
    assert gate.precondition_census_problems("control", raw) == inner
    assert len(raw) <= gate.PRECONDITION_CENSUS_LIMIT
    _closed_once(linux)


@pytest.mark.parametrize(
    ("path", "change"),
    [
        ("/usr/local", "symlink"),
        ("/usr/local", 0o775),
        ("/usr", 0o757),
        ("/", 0o775),
        ("/usr/local", "gid"),
        ("/usr", "uid"),
        ("/usr/local/lib", "missing"),
    ],
)
def test_prefix_parent_symlink_group_other_write_or_foreign_ancestor_is_unsafe(
    path: str, change: object
) -> None:
    linux = FakeLinux()
    node = linux.node(path)
    if change == "symlink":
        linux.directory("/elsewhere")
        linux.directory("/elsewhere/lib")
        linux.remove(path)
        linux.add(path, Node("l", 0o777, target=linux.node("/elsewhere")))
    elif change == "missing":
        linux.remove(path)
    elif change == "gid":
        node.gid = 50
    elif change == "uid":
        node.uid = 1000
    else:
        assert isinstance(change, int)
        node.mode = change
    census = role_census(linux)
    assert census["words"]["prefix_parents"] == "UNSAFE"
    assert gate.precondition_refusals(
        {"prefix_parents": frozenset({"ROOT_SAFE"})}, census["words"]
    ) == ["ANCESTOR:prefix_parents"]
    if change == "symlink":
        # Root Q4: no lstat ever resolves through the unmeasured link.
        assert not [seen for seen in linux.stats if seen.startswith("/usr/local/")]
        assert census["raw"]["paths"]["/usr/local/lib"] == "UNSAMPLED"
        assert census["raw"]["prefixes"]["/usr/local/lib/trader-vps"] == "UNSAMPLED"
        assert census["words"]["prefixes"] == "UNSAMPLED"
    _closed_once(linux)


def test_an_unreadable_prefix_parent_stays_unmeasured_never_absent() -> None:
    linux = FakeLinux()
    linux.stat_errors["/usr/local"] = errno.EACCES
    census = role_census(linux)
    assert census["words"]["prefix_parents"] == "EACCES"
    assert census["raw"]["paths"]["/usr/local/lib"] == "UNSAMPLED"
    assert gate.precondition_refusals(
        {"prefix_parents": frozenset({"ROOT_SAFE"})}, census["words"]
    ) == ["UNMEASURED:prefix_parents"]


def _marker_setup(linux: FakeLinux, setup: str) -> None:
    runs = gate.ROOT_ROLE_RUNS
    actions: dict[str, Callable[[], object]] = {
        "nonce-symlink": lambda: linux.add(
            f"{runs}/{NONCE}", Node("l", 0o777, target=linux.node("/opt"))
        ),
        "nonce-0755": lambda: linux.nonce(mode=0o755),
        "nonce-1000": lambda: setattr(linux.nonce(), "uid", 1000),
        "nonce-file": lambda: linux.file(f"{runs}/{NONCE}", b"x", mode=0o700),
        "parent-0755": lambda: setattr(linux.node(runs), "mode", 0o755),
        "scratch-missing": lambda: linux.remove("/scratch"),
        "scratch-group-write": lambda: setattr(linux.node("/scratch"), "mode", 0o775),
        "parent-missing": lambda: linux.remove(runs),
        # a marker beside a marker-free residue
        "marker": lambda: (linux.nonce(marker=True), linux.nonce("L2--role-" + "b" * 32)),
        "residue": linux.nonce,
        "foreign-name": lambda: linux.directory(f"{runs}/not-a-nonce"),
        "marker-eacces": lambda: (
            linux.nonce(),
            linux.stat_errors.update({f"{runs}/{NONCE}/uncertainty.json": errno.EACCES}),
        ),
    }
    actions[setup]()


@pytest.mark.parametrize(
    ("setup", "word"),
    [
        ("nonce-symlink", "UNSAFE"),
        ("nonce-0755", "UNSAFE"),
        ("nonce-1000", "UNSAFE"),
        ("nonce-file", "UNSAFE"),
        ("parent-0755", "UNSAFE"),
        ("scratch-missing", "UNSAFE"),
        ("scratch-group-write", "UNSAFE"),
        ("parent-missing", "ABSENT"),
        ("marker", "PRESENT"),
        ("residue", "ABSENT"),
        ("foreign-name", "ABSENT"),
        ("marker-eacces", "EACCES"),
    ],
)
def test_markers_of_every_nonce(setup: str, word: str) -> None:
    linux = FakeLinux()
    _marker_setup(linux, setup)
    census = role_census(linux)
    assert census["words"]["markers"] == word
    counts = census["raw"]["role_runs"]
    if setup == "marker":
        assert counts == {"nonces": 2, "marked": 1, "residue": 1, "foreign": 0}
    if setup == "residue":
        # Root Q4: a marker-free namespace is a recorded count, never a refusal word.
        assert counts == {"nonces": 1, "marked": 0, "residue": 1, "foreign": 0}
    if setup == "foreign-name":
        assert counts["foreign"] == 1
    _closed_once(linux)


def test_adv12_production_and_mounts_never_read_eacces_as_absent() -> None:
    linux = FakeLinux()
    linux.stat_errors["/data/si"] = errno.EACCES
    census = role_census(linux)
    assert census["words"]["adv12_production"] == "EACCES"
    assert census["raw"]["adv12"]["production"] == ["ABSENT", "EACCES", "ABSENT"]
    linux = FakeLinux()
    linux.open_errors["/proc/self/mountinfo"] = errno.EACCES
    census = role_census(linux)
    assert census["words"]["adv12_mounts"] == "EACCES"
    refusals = gate.precondition_refusals(
        {"adv12_mounts": frozenset({"ABSENT"}), "adv12_production": frozenset({"ABSENT"})},
        {"adv12_mounts": "EACCES", "adv12_production": "EACCES"},
    )
    assert refusals == ["UNMEASURED:adv12_mounts", "UNMEASURED:adv12_production"]


@pytest.mark.parametrize(
    ("change", "production", "mounts"),
    [
        ("sb-present", "PRESENT", "ABSENT"),
        ("si-mounted", "ABSENT", "PRESENT"),
        ("escaped-other-path", "ABSENT", "ABSENT"),
        ("unknown-escape", "ABSENT", "REFUSED"),
        ("short-line", "ABSENT", "REFUSED"),
        ("no-separator", "ABSENT", "REFUSED"),
        ("oversize", "ABSENT", "REFUSED"),
    ],
)
def test_adv12_production_and_mount_words(change: str, production: str, mounts: str) -> None:
    linux = FakeLinux()
    table = linux.node("/proc/self/mountinfo")
    line = {
        "si-mounted": b"40 35 259:3 /x /data/si rw - ext4 /dev/nvme1n1 rw\n",
        "escaped-other-path": b"40 35 259:3 /x /data/sb\\040x rw - ext4 /dev/nvme1n1 rw\n",
        "unknown-escape": b"40 35 259:3 /x /data/sb\\999 rw - ext4 /dev/nvme1n1 rw\n",
        "short-line": b"40 35 259:3 /x /data/sb rw\n",
        "no-separator": b"40 35 259:3 /x /data/sb rw shared:1 ext4 /dev/nvme1n1 rw\n",
    }.get(change, b"")
    table.data += line
    if change == "oversize":
        table.data += b"#" * (1024 * 1024)
    if change == "sb-present":
        linux.directory("/data/sb")
    census = role_census(linux)
    assert (census["words"]["adv12_production"], census["words"]["adv12_mounts"]) == (
        production,
        mounts,
    )
    _closed_once(linux)


@pytest.mark.parametrize(
    ("change", "role", "adv12"),
    [
        ("exited", "ABSENT", "ABSENT"),
        ("esrch", "ESRCH", "ESRCH"),
        ("malformed", "REFUSED", "REFUSED"),
        ("non-ascii", "REFUSED", "REFUSED"),
        ("live-1011", "ABSENT", "PRESENT"),
        ("live-1010", "PRESENT", "PRESENT"),
    ],
)
def test_uid_words_follow_the_role_uid_preabsence_rule(change: str, role: str, adv12: str) -> None:
    linux = FakeLinux()
    linux.directory("/proc/77", 0o555, dev=3, fs=PROC_MAGIC)
    status = linux.file("/proc/77/status", _status(1000), dev=3, fs=PROC_MAGIC)
    if change == "exited":
        linux.remove("/proc/77/status")  # Only an exited process is skipped.
    elif change == "esrch":
        linux.read_errors["/proc/77/status"] = errno.ESRCH
    elif change == "malformed":
        status.data = b"Uid:\t0\t0\n"
    elif change == "non-ascii":
        status.data = ("Uid:\t" + chr(0x660) + "\t0\t0\t0\n").encode()  # a non-ASCII digit
    else:
        status.data = _status(int(change.rpartition("-")[2]))
    census = role_census(linux)
    assert (census["words"]["uids_role"], census["words"]["uids_adv12"]) == (role, adv12)
    _closed_once(linux)


@pytest.mark.parametrize(
    ("change", "words"),
    [
        ("no-kill", {"caps_required": "ABSENT", "caps_drop": "PRESENT"}),
        ("no-setpcap", {"caps_required": "PRESENT", "caps_drop": "ABSENT"}),
        ("duplicate", {"caps_required": "REFUSED", "caps_drop": "REFUSED"}),
        ("data-eacces", {"data_acl": "EACCES", "data_search_capped": "EACCES"}),
        ("data-missing", {"data_acl": "NO_PATH", "data_search_capped": "ABSENT"}),
        ("acl", {"data_acl": "PRESENT", "data_search_capped": "ACL_UNMODELED"}),
        ("no-xattr", {"data_acl": "UNSUPPORTED", "data_search_capped": "DENIED"}),
        ("data-other-search", {"data_acl": "ABSENT", "data_search_capped": "GRANTED"}),
        ("groups", {"groups": "OTHER", "data_search_capped": "GRANTED"}),
        ("not-root", {"credentials": "NOT_ROOT"}),
        ("product", {"container": "OTHER"}),
    ],
)
def test_capability_data_and_identity_words(change: str, words: dict[str, str]) -> None:
    linux = FakeLinux()
    status = linux.node("/proc/self/status")
    if change == "no-kill":
        status.data = _status(0, FULL_CAPS & ~(1 << 5))
    elif change == "no-setpcap":
        status.data = _status(0, FULL_CAPS & ~(1 << 8))
    elif change == "duplicate":
        status.data += b"CapEff:\t0\n"
    elif change == "data-eacces":
        linux.stat_errors["/data"] = errno.EACCES
    elif change == "data-missing":
        linux.remove("/data")
    elif change == "acl":
        linux.acl = ("system.posix_acl_access",)
    elif change == "no-xattr":
        linux.xattr_error = errno.EOPNOTSUPP
    elif change == "data-other-search":
        linux.node("/data").mode = 0o751
    elif change == "groups":
        linux.groups = [0, 1000]
    elif change == "not-root":
        linux.uid = 1000
    else:
        linux.nodename = "trader-vps"
    census = role_census(linux)
    assert {name: census["words"][name] for name in words} == words


def test_timer_and_arguments_are_closed_program_words() -> None:
    linux = FakeLinux()
    linux.expired = True
    assert run_program(linux) == ("", "LINUX_GATE_CENSUS_REFUSED:TIMER")
    _closed_once(linux)
    for argv in (
        (),
        ("role",),
        ("control", "test"),
        ("run", "test"),
        ("role", "x"),
        ("role", "trader-test2"),
        ("role", "test2", "extra"),
    ):
        linux = FakeLinux()
        assert run_program(linux, argv) == ("", "LINUX_GATE_CENSUS_REFUSED:ARGUMENTS")
        assert linux.calls == []


# --- R1: a close failure anywhere is FD_RETIREMENT, never an errno word ----------------------

R1_CASES = {
    # case: (close fault, simultaneous reader failure, purposes it can reach)
    "early-proc": ("/proc/sys/kernel/random/boot_id", "read", ("role", "control")),
    "status-proc": ("/proc/self/status", "read", ("role", "control")),
    "uid-proc": ("/proc/1/status", "read", ("role", "control")),
    "child": (f"{gate.ROOT_ROLE_RUNS}/{NONCE}", "marker", ("role",)),
    "base": (gate.ROOT_ROLE_RUNS, "listdir", ("role",)),
    "final": ("timer", "data", ("role", "control")),
    "namespace": (f"/proc/{SELF_PID}/ns", "ns-time", ("role", "control")),
}


def _r1_linux(case: str) -> FakeLinux:
    path, reader, _purposes = R1_CASES[case]
    linux = FakeLinux()
    linux.nonce()
    linux.close_fault = lambda closing: closing == path
    if reader == "read":
        linux.read_errors[path] = errno.EIO
    elif reader == "marker":
        linux.stat_errors[f"{path}/uncertainty.json"] = errno.EACCES
    elif reader == "listdir":
        linux.listdir_errors[path] = errno.EIO
    elif reader == "ns-time":
        linux.stat_errors[f"{path}/time"] = errno.EACCES  # the observer's own reader fails too
    else:
        linux.stat_errors["/data"] = errno.EACCES
    return linux


@pytest.mark.parametrize("case", sorted(R1_CASES))
def test_r1_every_close_failure_ends_the_program_as_fd_retirement(case: str) -> None:
    linux = _r1_linux(case)
    out, word = run_program(linux)
    assert (out, word) == ("", "LINUX_GATE_CENSUS_REFUSED:FD_RETIREMENT")
    _closed_once(linux)  # every other known descriptor closed, none closed again
    if "control" not in R1_CASES[case][2]:
        return
    linux = _r1_linux(case)
    scope = census_scope(linux)
    with pytest.raises(scope["CensusUnretired"]) as unretired:
        scope["_precondition_census"]("control")
    assert any(  # the original close error is kept as the cause
        isinstance(cause, OSError) and cause.errno == errno.EIO and "close" in str(cause)
        for cause in _causes(unretired.value)
    )
    _closed_once(linux)


# --- S2: the census before the remote mkrun -------------------------------------------------


def _report(head: str) -> dict[str, Any]:
    return {
        "format": "linux-gate.root-control.sbox-installed-role.v1",
        "case": "sbox-installed-role",
        "root_uid": [0, 0, 0],
        "root_gid": [0, 0, 0],
        "root_pid": 123,
        "machine": "aarch64",
        "python_version": "3.14.8",
        "source_head": head,
        "source_sha256": "b" * 64,
        "source_files": 10,
        "package_files": 2,
        "payload_files": 7,
        "oracle_ast_sha256": control.ROLE_ORACLE_AST_SHA256,
        "oracle_assertions": 18,
        "oracle_wait_status": 0,
        "source_before_after_held": True,
        "cleanup": "COMPLETE",
        "removed_prefixes": list(reversed(control.ROLE_PREFIXES)),
        "runtime_fixture_precreated": True,
        "product_runtime_creation_accepted": False,
        "slot_or_initialization_accepted": False,
        "final_arm_image_accepted": False,
    }


def _module(**overrides: Any) -> SimpleNamespace:
    """The loaded control as S3 sees it: its real table and constants, recorded fake readers."""
    calls: list[tuple[str, object]] = []

    def role_parent(path: Path) -> int:
        calls.append(("parent", str(path)))
        return 900 + len(calls)

    def role_close(fds: tuple[int, ...]) -> None:
        calls.append(("close", fds))

    def uid_preabsence(uids: frozenset[int] = frozenset({control.ROLE_UID})) -> None:
        calls.append(("uids", len(uids)))

    def run_installed_role(**kwargs: bool) -> dict[str, Any]:
        calls.append(("run_installed_role", kwargs))
        return {}

    module = SimpleNamespace(
        ROLE_PRECONDITIONS=control.ROLE_PRECONDITIONS,
        ROLE_UID=control.ROLE_UID,
        ADV12_UIDS=control.ADV12_UIDS,
        ControlError=control.ControlError,
        _role_parent=role_parent,
        _role_close=role_close,
        _role_uid_preabsence=uid_preabsence,
        _adv12_production_words=lambda: ["ABSENT", "ABSENT", "ABSENT"],
        run_installed_role=run_installed_role,
        calls=calls,
    )
    module.__dict__.update(overrides)
    return module


def _program_seam(linux: FakeLinux) -> Callable[[], tuple[Any, Any, Any]]:
    scope = census_scope(linux)
    return lambda: (scope["_precondition_census"], scope["CensusExpired"], scope["CensusUnretired"])


class _Router:
    """Answers check_target, the census, mkrun and START as trader-test would; records kinds."""

    def __init__(self, census: tuple[int, str] | Exception) -> None:
        self.census = census
        self.kinds: list[str] = []
        self.result: dict[str, Any] | None = None
        self.start: Callable[[str], str] = lambda _run: ""

    def __call__(
        self, argv: Sequence[str], *, cwd: Path, timeout_s: int, log: Path | None = None
    ) -> tuple[int, str]:
        del cwd
        assert timeout_s > 0
        command = list(argv)[-1].removeprefix(PREFIX)
        if command == gate.target_command():
            self.kinds.append("probe")
            return 0, TEST_CONTAINER
        words = shlex.split(command)
        if words[6] == gate._PRECONDITION_CENSUS_PROGRAM:
            self.kinds.append("census")
            assert words[7:] == ["role", "test"]
            if isinstance(self.census, Exception):
                raise self.census
            return self.census
        if words[6] == gate._ROOT_ROLE_MKRUN:
            self.kinds.append("mkrun")
            body = {"dev": 27, "format": "linux-gate.role-staging.v1", "ino": 99, "run": words[7]}
            return 0, gate._role_canonical(body).decode("ascii") + "\n"
        assert words[6] == gate._ROOT_ROLE_START
        self.kinds.append("start")
        output = self.start(words[7])
        if log is not None:
            log.write_text(output, encoding="utf-8")
        return 0, output


@dataclass
class _S2:
    router: _Router
    run_dir: Path
    link: RouterLink
    head: str


def _packed_git_objects() -> tuple[bytes, bytes, dict[str, bytes]]:
    """Git object DATA of the PACKED files (the router tests' _public_metadata_data pattern):
    ls-tree and ls-files --stage records with the actual blob OIDs, and those blobs."""
    tree, index, blobs = bytearray(), bytearray(), {}
    for name in PACKED:
        data = (gate.ROOT / name).read_bytes()
        oid = hashlib.sha1(
            b"blob " + str(len(data)).encode("ascii") + b"\0" + data, usedforsecurity=False
        ).hexdigest()
        tree.extend(f"100644 blob {oid}\t{name}\0".encode("ascii"))
        index.extend(f"100644 {oid} 0\t{name}\0".encode("ascii"))
        blobs[oid] = data
    return bytes(tree), bytes(index), blobs


@pytest.fixture
def s2(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> _S2:
    """The real _router_role_run and router_role_main with the pack of the two control files;
    the courier payload, upload, fetch and CLEAN are recorded fakes, and the host Git inputs
    are closed DATA (the router tests' seam): a Docker leg runs on a snapshot without .git.
    The composed courier packs the immutable public Git objects (PR201): the metadata commands
    and the cat-file blob reads of the PACKED files are answered from the same closed DATA."""
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    head = "a" * 40
    tree, index, blobs = _packed_git_objects()
    git: dict[tuple[str, ...], bytes] = {
        ("rev-parse", "HEAD"): (head + "\n").encode("ascii"),
        ("rev-parse", head + "^{tree}"): ("b" * 40 + "\n").encode("ascii"),
        ("ls-tree", "-r", "--full-tree", "-z", head): tree,
        ("ls-files", "--stage", "-z"): index,
        ("ls-files", "--cached", "--ignored", "--exclude-standard", "-z"): b"",
        ("ls-files", "--others", "--exclude-standard", "-z"): b"",
    }

    def git_data(*arguments: str) -> bytes:
        if len(arguments) == 3 and arguments[:2] == ("cat-file", "blob") and arguments[2] in blobs:
            return blobs[arguments[2]]
        if arguments not in git:
            raise AssertionError("UNEXPECTED_UNIT_GIT_DATA_REQUEST")
        return git[arguments]

    router = _Router((0, "Warning: notice\n" + run_program(FakeLinux())[0]))

    def courier(
        _staging: Path, pack: Path, _cache: Path, *, metadata: bool = False
    ) -> dict[str, Any]:
        del metadata
        return {
            "binding_sha256": "e" * 64,
            "source_pack_sha256": hashlib.sha256(pack.read_bytes()).hexdigest(),
            "head": head,
            "source_sha256": "b" * 64,
            "source_files": 10,
            "package_files": 2,
        }

    def fetch(_link: RouterLink, _run: str, _run_dir: Path) -> dict[str, Any]:
        if router.result is None:
            raise gate.InfraError("DATA no result")
        return router.result

    def cleanup(_link: RouterLink, _run: str, _creation: object, _run_dir: Path) -> bool:
        router.kinds.append("clean")
        return True

    monkeypatch.setattr(gate, "_role_git_bytes", git_data)
    monkeypatch.setattr(gate, "snapshot_files", lambda _root: list(PACKED))
    monkeypatch.setattr(gate, "venv_key", lambda _root: KEY)
    monkeypatch.setattr(gate, "_root_role_cache", lambda: tmp_path / "cache")
    monkeypatch.setattr(gate, "new_run_directory", lambda *_args: run_dir)
    monkeypatch.setattr(gate, "_role_prepare_courier", courier)
    monkeypatch.setattr(gate, "_root_role_upload", lambda *_args: router.kinds.append("upload"))
    monkeypatch.setattr(gate, "_root_role_fetch", fetch)
    monkeypatch.setattr(gate, "_root_role_host_cleanup", cleanup)
    return _S2(router, run_dir, RouterLink(TARGET, "ssh", "scp", router), head)


def _control(module: SimpleNamespace) -> "gate._InstalledRoleControl":
    return cast("gate._InstalledRoleControl", module)


def _s3_record(
    case: str, run: str, linux: FakeLinux | None = None, *, target: str = "test"
) -> tuple[dict[str, Any], str]:
    """The real S3 producer with the fake census and module; its record and printed line."""
    out = io.StringIO()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(gate, "_precondition_census_program", _program_seam(linux or FakeLinux()))
        with contextlib.redirect_stdout(out):
            record = gate._root_role_precondition_census(
                run, case, _control(_module()), target=target
            )
    return record, out.getvalue()


@pytest.mark.parametrize("target", ["test", "test2", "test3"])
def test_s3_record_census_uses_its_selected_target(target: str) -> None:
    """The real S3 record producer forwards selection through its census DATA seam."""
    linux = FakeLinux()
    linux.nodename = gate.target_hostname(target)
    record, _line = _s3_record(control.ROLE_CASE, NONCE, linux, target=target)
    assert record["census"]["words"]["container"] == "TRADER_TEST"
    assert record["census"]["raw"]["container"]["nodename"] == linux.nodename
    assert record["recorded_refusals"] == []
    _closed_once(linux)


def _healthy_start(s2: _S2) -> None:
    def start(run: str) -> str:
        record, line = _s3_record(control.ROLE_CASE, run)
        s2.router.result = {
            "complete": True,
            "machine": "aarch64",
            "root_control": _report(s2.head),
            "steps": {name: {"exit": 0} for name in ("snapshot", "root-control", "snapshot-after")},
            "root_control_source": {
                name: hashlib.sha256((gate.ROOT / "scripts" / name).read_bytes()).hexdigest()
                for name in ("linux_gate.py", "linux_si9_root_control.py")
            },
            "precondition_census": record,
        }
        return line

    s2.router.start = start


def _main(s2: _S2, case: str = control.ROLE_CASE) -> tuple[int, dict[str, Any]]:
    code = gate.router_role_main(
        LABEL,
        RouterJob(
            "pytest",
            "B"
            if case
            in {
                gate.BRAIN_CLI_NATIVE_CASE,
                gate.BRAIN_CLI_APPROVED_NATIVE_CASE,
                "core-trade",
                "core-trade-portal",
            }
            else "A",
            (),
            case,
        ),
        s2.link,
    )
    summary = json.loads((s2.run_dir / "summary.json").read_text(encoding="utf-8"))
    return code, summary


def _record(s2: _S2) -> dict[str, Any]:
    raw = (s2.run_dir / gate.PRECONDITION_EVIDENCE).read_bytes()
    record = json.loads(raw)
    assert raw == gate._role_canonical(record) + b"\n"
    assert len(raw) <= gate.PRECONDITION_RECORD_LIMIT
    return dict(record)


def test_positive_control_admits_records_and_keeps_the_green_verdict(s2: _S2) -> None:
    _healthy_start(s2)
    code, summary = _main(s2)
    assert code == EXIT_GREEN
    assert s2.router.kinds == ["probe", "census", "mkrun", "upload", "start", "clean"]
    record = _record(s2)
    assert (record["verdict"], record["mode"], record["refusals"], record["recorded_refusals"]) == (
        "ADMITTED",
        "RECORD_ONLY",
        [],
        [],
    )
    assert record["target"] == {"host": "root@172.31.0.3", "port": 22}
    assert record["binding"]["head"] == s2.head
    assert (
        record["binding"]["linux_gate_sha256"]
        == hashlib.sha256((gate.ROOT / PACKED[0]).read_bytes()).hexdigest()
    )
    assert summary["verdict"] == "GREEN"
    assert summary["findings"] == []
    assert summary["qualification"] == "INSTALLED_ARM_MAINTENANCE_COMPONENT_ONLY"
    assert (
        summary["precondition_census_before_mkrun"]["sha256"]
        == hashlib.sha256((s2.run_dir / gate.PRECONDITION_EVIDENCE).read_bytes()).hexdigest()
    )
    assert summary["precondition_census_comparison"] == {
        "state": "CONSISTENT_FOR_ROOT_REVIEW",
        "reasons": [],
    }
    assert summary["precondition_census"]["verdict"] == "ADMITTED"
    assert (s2.run_dir / "source-guard.json").is_file()


def test_r2_record_only_binding_and_declaration_failures_stay_green_and_unqualified(
    s2: _S2, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_git = gate._role_git_bytes
    real_binding = gate._precondition_binding_role
    binding_active = False

    def binding(run: str, case: str, inputs: Any, source: Any) -> dict[str, Any]:
        nonlocal binding_active
        binding_active = True
        try:
            return real_binding(run, case, inputs, source)
        finally:
            binding_active = False

    def git(*arguments: str) -> bytes:
        # Only the S2 binding's tree read fails: the composed courier reads the same tree
        # first, in its public source metadata, before any pack exists (PR201).
        if binding_active and arguments[-1].endswith("^{tree}"):
            raise gate.InfraError("DATA tree unavailable")
        return real_git(*arguments)

    def declaration(_source: bytes) -> dict[str, dict[str, frozenset[str]]]:
        raise ValueError("DATA malformed packed declaration")

    monkeypatch.setattr(gate, "_role_git_bytes", git)
    monkeypatch.setattr(gate, "_precondition_binding_role", binding)
    monkeypatch.setattr(gate, "_precondition_declaration", declaration)
    _healthy_start(s2)
    code, summary = _main(s2)
    record = _record(s2)
    assert (record["verdict"], record["refusals"]) == ("ADMITTED", [])
    assert record["recorded_refusals"] == ["BINDING", "DECLARATION"]
    assert (record["binding"], record["declaration_sha256"]) == (None, None)
    assert code == EXIT_GREEN
    assert (summary["verdict"], summary["findings"]) == ("GREEN", [])
    assert s2.router.kinds == ["probe", "census", "mkrun", "upload", "start", "clean"]
    comparison = summary["precondition_census_comparison"]
    assert comparison["state"] == "UNQUALIFIED"
    assert {"S2_RECORDED", "BINDING", "DECLARATION"} <= set(comparison["reasons"])
    assert summary["precondition_census_before_mkrun"]["recorded_refusals"] == [
        "BINDING",
        "DECLARATION",
    ]


@pytest.mark.parametrize(
    ("answer", "recorded"),
    [
        (gate.InfraError("DATA ssh failed"), ["TRANSPORT"]),
        ((0, "LINUX-GATE-CENSUS {not json}\n"), ["OUTPUT"]),
        ((1, "LINUX_GATE_CENSUS_REFUSED:TIMER\n"), ["TIMER"]),
        ((1, "LINUX_GATE_CENSUS_REFUSED:REFUSED\n"), ["REFUSED"]),
        ((1, "LINUX_GATE_CENSUS_REFUSED:SIZE\n"), ["SIZE"]),
        ((1, "LINUX_GATE_CENSUS_REFUSED:EVERYTHING\n"), ["OUTPUT"]),
    ],
)
def test_s2_record_only_transport_grammar_and_program_words_are_admitted(
    s2: _S2, answer: tuple[int, str] | Exception, recorded: list[str]
) -> None:
    s2.router.census = answer
    _healthy_start(s2)
    code, summary = _main(s2)
    record = _record(s2)
    assert (record["verdict"], record["refusals"], record["recorded_refusals"]) == (
        "ADMITTED",
        [],
        recorded,
    )
    assert record["census"] is None
    assert (code, summary["verdict"], summary["findings"]) == (EXIT_GREEN, "GREEN", [])
    assert "mkrun" in s2.router.kinds
    assert summary["precondition_census_comparison"]["state"] == "UNQUALIFIED"


def test_s2_record_only_field_words_are_recorded_and_the_run_proceeds(s2: _S2) -> None:
    linux = FakeLinux()
    linux.nonce(marker=True)
    linux.node("/data").mode = 0o751
    s2.router.census = (0, run_program(linux)[0])
    _healthy_start(s2)
    code, summary = _main(s2, control.ROLE_CASE)
    record = _record(s2)
    assert record["recorded_refusals"] == ["MARKER:markers"]
    assert (record["verdict"], code, summary["findings"]) == ("ADMITTED", EXIT_GREEN, [])
    assert "mkrun" in s2.router.kinds


def _refused_before_mkrun(s2: _S2, case: str, words: list[str]) -> dict[str, Any]:
    code, summary = _main(s2, case)
    assert code == EXIT_INFRA
    assert "mkrun" not in s2.router.kinds
    assert not {"upload", "start", "clean"} & set(s2.router.kinds)
    assert not (s2.run_dir / "creation.json").exists()
    assert not (s2.run_dir / "source-guard.json").exists()
    record = _record(s2)
    assert (record["verdict"], record["refusals"]) == ("REFUSED", words)
    assert summary["verdict"] == "INFRA"
    assert summary["error_class"] == "PreconditionRefusedError"
    assert summary["precondition_refusals"] == words
    assert summary["precondition_census_before_mkrun"]["verdict"] == "REFUSED"
    return record


@pytest.mark.parametrize(
    "target",
    [
        _forged_target("root@172.31.0.4", 22),
        _forged_target("root@172.31.0.3", 2222),
        _forged_target("root@172.31.0.3", port=True),  # a bool is never the int port 22
        _forged_target("trader@172.31.0.3", 22),
    ],
)
def test_s2_sends_the_census_only_to_the_literal_root_3_on_int_port_22(
    s2: _S2, target: RouterTarget
) -> None:
    with pytest.raises(gate.UsageError):  # The closed selector refuses it at construction.
        RouterTarget(target.host, target.port, "")
    s2.link = RouterLink(target, "ssh", "scp", s2.router)
    _refused_before_mkrun(s2, control.ADV12_CASE, ["TARGET"])
    assert s2.router.kinds == ["probe"]  # the unchanged check_target only; no census sent


@pytest.mark.parametrize("case", sorted(R1_CASES))
def test_r1_s2_fd_retirement_refuses_before_mkrun_even_record_only(s2: _S2, case: str) -> None:
    out, word = run_program(_r1_linux(case))
    s2.router.census = (1, out + word + "\n")
    _refused_before_mkrun(s2, control.ROLE_CASE, ["FD_RETIREMENT"])
    assert s2.router.kinds == ["probe", "census"]


def test_s2_an_enforced_triple_refuses_before_mkrun_only_when_switched(
    s2: _S2, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ENFORCING (patched switch, never shipped): the reviewed triple refuses its field."""
    linux = FakeLinux()
    linux.nonce(marker=True)
    s2.router.census = (0, run_program(linux)[0])
    monkeypatch.setattr(
        gate, "_PRECONDITION_ENFORCED", frozenset({("role", control.ADV12_CASE, "markers")})
    )
    record = _refused_before_mkrun(s2, control.ADV12_CASE, ["MARKER:markers"])
    assert (record["mode"], record["enforced"]) == ("ENFORCING", ["markers"])


def test_s2_record_write_failure_refuses_before_mkrun(s2: _S2) -> None:
    (s2.run_dir / gate.PRECONDITION_EVIDENCE).write_bytes(b"older")  # O_EXCL: never replaced
    code, summary = _main(s2)
    assert code == EXIT_INFRA
    assert s2.router.kinds == ["probe", "census"]
    assert summary["error_class"] == "FileExistsError"
    assert (s2.run_dir / gate.PRECONDITION_EVIDENCE).read_bytes() == b"older"


def test_infra_without_any_record_keeps_todays_summary(
    s2: _S2, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refused(*_args: object) -> None:
        raise gate.InfraError("DATA target refused")

    monkeypatch.setattr(gate, "check_target", refused)
    code, summary = _main(s2)
    assert code == EXIT_INFRA
    assert summary == {
        "verdict": "INFRA",
        "qualification": "UNQUALIFIED",
        "error_class": "InfraError",
        "native_case": control.ROLE_CASE,
        "pytest_leg_accepted": False,
        "phase_accepted": False,
        # Train56: since the closed selector (PR206) an INFRA result names its source and container.
        "head": gate.git_head(),
        "target": gate.target_record(TARGET),
    }


def test_s2_release_case_without_a_declaration_refuses_before_mkrun(
    s2: _S2, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The release case reaches the S2 site with its pack and courier inputs (both DATA fakes
    here: the role pack writer and the recorded courier) and refuses there: no census is sent,
    no record is written and no router effect follows. A skipped census would reach mkrun."""
    real_pack = gate._release_public_pack

    def pack(
        staging: Path, path: Path, label: str, _job: RouterJob, *, all_public: bool = False
    ) -> tuple[dict[str, Any], Any, dict[str, bytes]]:
        del all_public
        return real_pack(
            staging, path, label, RouterJob("pytest", "A", (), control.ROLE_CASE), all_public=True
        )

    def inputs(
        staging: Path, path: Path, _job: RouterJob, _sealed: object, _captured: object
    ) -> dict[str, Any]:
        return gate._role_prepare_courier(staging, path, gate._root_role_cache())

    monkeypatch.setattr(gate, "_release_public_pack", pack)
    monkeypatch.setattr(gate, "_role_courier_inputs", inputs)
    code, summary = _main(s2, gate.RELEASE_NATIVE_CASE)
    assert code == EXIT_INFRA
    assert s2.router.kinds == ["probe"]
    assert not (s2.run_dir / gate.PRECONDITION_EVIDENCE).exists()
    assert (summary["verdict"], summary["error_class"], summary["native_case"]) == (
        "INFRA",
        "PreconditionRefusedError",
        gate.RELEASE_NATIVE_CASE,
    )
    assert summary["precondition_refusals"] == ["DECLARATION"]


# --- S3: the census of the control process before the fence ---------------------------------


@dataclass
class _S3:
    events: list[str]
    module: SimpleNamespace
    run: str


def _default_target_machine(expected: str) -> list[str]:
    """Train56: since the closed selector (PR206) the router-side target check names the job
    target's host name; the default target's container answers it with no problem."""
    assert expected == "trader-test"
    return []


def _cli_fixture_run(events: list[str]) -> dict[str, Any]:
    events.append("run_cli_install")
    return {}


def _brain_cli_approved_fixture_run(events: list[str]) -> dict[str, Any]:
    events.append("run_brain_cli_approved_install")
    return {}


def _brain_cli_fixture_run(events: list[str]) -> dict[str, Any]:
    events.append("run_brain_cli_install")
    return {}


def _core_trade_fixture_run(events: list[str]) -> dict[str, object]:
    """Bookkeeping simulation only; this deliberately is not a native report."""
    events.append("run_core_trade")
    return {"unit_dispatch_only": True}


def _trade_portal_fixture_run(events: list[str]) -> dict[str, object]:
    """Dispatch bookkeeping only; no native/UID acceptance."""
    events.append("run_trade_portal")
    return {"unit_dispatch_only": True}


def _fixture_retirement_label(
    *,
    metadata: bool,
    cli: bool,
    brain_cli: bool,
    core_trade: bool,
    trade_portal: bool,
    brain_cli_approved: bool = False,
) -> str:
    if brain_cli_approved:
        return "retire brain_cli_approved=True"
    if trade_portal:
        return "retire trade_portal=True"
    if core_trade:
        return "retire core_trade=True"
    if brain_cli:
        return "retire brain_cli=True"
    return f"retire cli={cli}" if cli else f"retire metadata={metadata}"


@pytest.fixture
def s3_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Callable[..., _S3]:
    """router_role_inner_main with recorded fakes of its router-side bookkeeping."""

    def build(case: str, module: SimpleNamespace, linux: FakeLinux | None = None) -> _S3:
        run = "L1--role-" + "d" * 32
        runs = tmp_path / "runs"
        work = runs / run / "source" / "work"
        (work / "scripts").mkdir(parents=True)
        packed = (
            *PACKED,
            *{
                "core-trade": ("scripts/linux_core_trade_control.py",),
                "core-trade-portal": (
                    "scripts/linux_trade_portal_control.py",
                    "scripts/linux_trade_portal_data.py",
                ),
                "cli-installed": ("scripts/linux_cli_install_control.py",),
            }.get(case, ()),
        )
        for name in packed:
            (work / name).write_bytes((gate.ROOT / name).read_bytes())
        events: list[str] = []

        class Scope:
            directory = 7

            def close(self) -> None:
                events.append("scope")

        class Fence:
            def __init__(self, _scope: object, _run: str) -> None:
                events.append("fence")

            def retire(
                self,
                _scope: object,
                *,
                metadata: bool = False,
                cli: bool = False,
                brain_cli: bool = False,
                brain_cli_approved: bool = False,
                core_trade: bool = False,
                trade_portal: bool = False,
            ) -> None:
                events.append(
                    _fixture_retirement_label(
                        metadata=metadata,
                        cli=cli,
                        brain_cli=brain_cli,
                        brain_cli_approved=brain_cli_approved,
                        core_trade=core_trade,
                        trade_portal=trade_portal,
                    )
                )

        def retire(fence: object, lock: object, _scope: object, _run: str) -> None:
            events.append(f"inner-retire fence={fence is not None} lock={lock is not None}")

        def runner(**kwargs: bool) -> dict[str, Any]:
            events.append("run_installed_role")
            return {"kwargs": kwargs}

        module.run_installed_role = runner
        module.run_cli_install = partial(_cli_fixture_run, events)

        module.run_brain_cli_install = partial(_brain_cli_fixture_run, events)
        module.run_brain_cli_approved_install = partial(_brain_cli_approved_fixture_run, events)

        monkeypatch.setattr(
            gate,
            "_core_trade_control_module",
            lambda: SimpleNamespace(run=partial(_core_trade_fixture_run, events)),
        )
        monkeypatch.setattr(
            gate,
            "_trade_portal_control_module",
            lambda: SimpleNamespace(run=partial(_trade_portal_fixture_run, events)),
        )
        monkeypatch.setattr(gate, "ROOT_ROLE_RUNS", str(runs))
        monkeypatch.setattr(gate, "ROOT", work)
        monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0), raising=False)
        monkeypatch.setattr(os, "getpgrp", os.getpid, raising=False)
        monkeypatch.setattr(os, "uname", lambda: SimpleNamespace(machine="aarch64"), raising=False)
        for flag in ("O_NOFOLLOW", "O_CLOEXEC"):
            if not hasattr(os, flag):
                monkeypatch.setattr(os, flag, 0, raising=False)

        monkeypatch.setattr(gate, "this_target_problems", _default_target_machine)
        monkeypatch.setattr(
            gate,
            "load_job",
            lambda _path: (
                RouterJob(
                    "pytest",
                    {
                        "cli-installed": "B",
                        "core-trade": "B",
                        "core-trade-portal": "B",
                        gate.BRAIN_CLI_NATIVE_CASE: "B",
                        gate.BRAIN_CLI_APPROVED_NATIVE_CASE: "B",
                    }.get(case, "A"),
                    (),
                    case,
                ),
                2,
                KEY,
            ),
        )
        monkeypatch.setattr(gate, "process_start", lambda _pid: 123)
        monkeypatch.setattr(gate, "_RootRoleScope", lambda _run: Scope())
        monkeypatch.setattr(gate, "_root_role_initial_owner", lambda *_a: events.append("owner"))
        monkeypatch.setattr(gate, "_root_role_publish_owner", lambda *_a: events.append("publish"))
        lock = SimpleNamespace(stale=False)

        def acquire(*_args: object) -> SimpleNamespace:
            events.append("lock")
            return lock

        def load() -> SimpleNamespace:
            events.append("module")
            return module

        monkeypatch.setattr(gate.RouterLock, "acquire", acquire)
        monkeypatch.setattr(gate, "_RootRoleFence", Fence)
        monkeypatch.setattr(gate, "_root_role_inner_retire", retire)
        monkeypatch.setattr(gate, "_root_role_module", load)
        monkeypatch.setattr(gate, "_root_role_namespace_census", lambda _run: b"{}")
        monkeypatch.setattr(
            gate, "_precondition_census_program", _program_seam(linux or FakeLinux())
        )
        return _S3(events, module, run)

    return build


def _printed(capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    lines = [
        line.removeprefix(gate.PRECONDITION_RECORD_LINE)
        for line in capsys.readouterr().out.splitlines()
        if line.startswith(gate.PRECONDITION_RECORD_LINE)
    ]
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert lines[0].encode("ascii") == gate._role_canonical(record)
    assert len(lines[0]) <= gate.PRECONDITION_RECORD_LIMIT
    return dict(record)


def _refused_before_the_fence(
    env: _S3, capsys: pytest.CaptureFixture[str], words: list[str]
) -> tuple[dict[str, Any], gate.PreconditionRefusedError]:
    with pytest.raises(gate.PreconditionRefusedError) as refused:
        gate.router_role_inner_main(env.run)
    assert list(refused.value.words) == words
    record = _printed(capsys)
    assert (record["verdict"], record["refusals"]) == ("REFUSED", words)
    assert "fence" not in env.events
    assert "run_installed_role" not in env.events  # no prefix, no child, no layout
    assert "run_cli_install" not in env.events
    assert "run_brain_cli_install" not in env.events
    assert "run_brain_cli_approved_install" not in env.events
    assert env.events[-1] == "inner-retire fence=False lock=True"  # the lock is released
    assert env.events.index("module") < env.events.index("inner-retire fence=False lock=True")
    return record, refused.value


def test_s3_positive_control_runs_the_census_before_the_fence(
    s3_env: Callable[..., _S3], capsys: pytest.CaptureFixture[str]
) -> None:
    env = s3_env(control.ADV12_CASE, _module())
    assert gate.router_role_inner_main(env.run) == EXIT_GREEN
    assert env.events[:4] == ["owner", "publish", "lock", "module"]
    assert env.events.index("module") < env.events.index("fence")
    assert env.events.index("fence") < env.events.index("run_installed_role")
    record = _printed(capsys)
    assert (record["verdict"], record["refusals"], record["recorded_refusals"]) == (
        "ADMITTED",
        [],
        [],
    )
    assert record["native"]["prefix_parents"] == "ROOT_SAFE"
    assert (
        record["linux_gate_sha256"]
        == hashlib.sha256((gate.ROOT / PACKED[0]).read_bytes()).hexdigest()
    )
    result = json.loads(
        (Path(gate.ROOT_ROLE_RUNS) / env.run / gate.ROUTER_RESULT).read_text("utf-8")
    )
    assert result["precondition_census"] == record


@pytest.mark.parametrize(
    ("case", "override", "words"),
    [
        (control.ROLE_CASE, "parent-refused", ["ANCESTOR:prefix_parents"]),
        ("cli-installed", "parent-refused", ["ANCESTOR:prefix_parents"]),
        (control.ROLE_CASE, "parent-eloop", ["UNMEASURED:prefix_parents"]),
        (control.ROLE_CASE, "parent-missing", ["ANCESTOR:prefix_parents"]),
        (control.ROLE_CASE, "uid-live", ["UID_LIVE:uids_role"]),
        (control.METADATA_CASE, "uid-esrch", ["UNMEASURED:uids_role"]),
        (control.ADV12_CASE, "uid-live", ["UID_LIVE:uids_adv12"]),
        (control.ADV12_CASE, "production-present", ["DATA_METADATA:adv12_production"]),
        (control.ADV12_CASE, "production-eacces", ["UNMEASURED:adv12_production"]),
        (control.ADV12_CASE, "declaration", ["DECLARATION"]),
        (control.ROLE_CASE, "parent-close", ["FD_RETIREMENT"]),
        (control.ADV12_CASE, "unexpected", ["REFUSED"]),
    ],
)
def test_s3_mandatory_refusals_happen_before_the_fence(
    s3_env: Callable[..., _S3],
    capsys: pytest.CaptureFixture[str],
    case: str,
    override: str,
    words: list[str],
) -> None:
    def raises(error: BaseException) -> Callable[..., Any]:
        def call(*_args: object) -> Any:
            raise error

        return call

    refused = control.ControlError("SI9_ROOT_CONTROL_REFUSED")
    table: dict[str, dict[str, Any]] = {
        "parent-refused": {"_role_parent": raises(refused)},
        "parent-eloop": {"_role_parent": raises(OSError(errno.ELOOP, "/usr"))},
        "parent-missing": {"_role_parent": raises(FileNotFoundError(errno.ENOENT, "/opt"))},
        "uid-live": {"_role_uid_preabsence": raises(refused)},
        "uid-esrch": {"_role_uid_preabsence": raises(ProcessLookupError(errno.ESRCH, "1"))},
        "production-present": {"_adv12_production_words": lambda: ["ABSENT", "PRESENT", "ABSENT"]},
        "production-eacces": {"_adv12_production_words": lambda: ["EACCES", "ABSENT", "ABSENT"]},
        "declaration": {"ROLE_PRECONDITIONS": {control.ADV12_CASE: (("caps_drop", ("LOTS",)),)}},
        "parent-close": {
            "_role_close": raises(control.ControlError("SBOX_ROLE_FD_RETIREMENT_UNCONFIRMED"))
        },
        "unexpected": {"_adv12_production_words": raises(RuntimeError("DATA reader bug"))},
    }
    env = s3_env(case, _module(**table[override]))
    record, _error = _refused_before_the_fence(env, capsys, words)
    if override == "production-present":
        assert record["native"]["adv12_production_paths"] == ["ABSENT", "PRESENT", "ABSENT"]


def test_s3_release_case_without_a_declaration_refuses_before_the_fence(
    s3_env: Callable[..., _S3], capsys: pytest.CaptureFixture[str]
) -> None:
    env = s3_env(gate.RELEASE_NATIVE_CASE, _module())
    with pytest.raises(gate.PreconditionRefusedError) as refused:
        gate.router_role_inner_main(env.run)
    assert refused.value.words == ("DECLARATION",)
    # No census record, no fence, no prefix or child; the lock is released by the finally.
    assert env.events == [
        "owner",
        "publish",
        "lock",
        "module",
        "inner-retire fence=False lock=True",
    ]
    assert gate.PRECONDITION_RECORD_LINE not in capsys.readouterr().out
    assert not (Path(gate.ROOT_ROLE_RUNS) / env.run / gate.ROUTER_RESULT).exists()


# Every native reader call in _root_role_native_words order (three prefix parents).
NATIVE_ORDER = ("prefix_parents",) * 3 + ("uids_role", "uids_adv12", "adv12_production")


def _native_spies(failing: frozenset[str], **overrides: Any) -> tuple[SimpleNamespace, list[str]]:
    """The loaded control with spied native readers: each records its field, and the reader of a
    field in ``failing`` raises the OSError a pathlib close failure surfaces as."""
    calls: list[str] = []

    def called(name: str) -> None:
        calls.append(name)
        if name in failing:
            raise OSError(errno.EIO, "close")

    def role_parent(_path: Path) -> int:
        called("prefix_parents")
        return 901

    def uid_preabsence(uids: frozenset[int] = frozenset({control.ROLE_UID})) -> None:
        names = {frozenset({control.ROLE_UID}): "uids_role", control.ADV12_UIDS: "uids_adv12"}
        called(names[uids])

    def production() -> list[str]:
        called("adv12_production")
        return ["ABSENT", "ABSENT", "ABSENT"]

    module = _module(
        _role_parent=role_parent,
        _role_uid_preabsence=uid_preabsence,
        _adv12_production_words=production,
        **overrides,
    )
    return module, calls


@pytest.mark.parametrize(
    ("case", "table"),
    [(case, "shipped") for case in CASES] + [(control.ROLE_CASE, "no-prefix-parents")],
)
def test_s3_reads_only_the_declared_native_fields(
    s3_env: Callable[..., _S3], capsys: pytest.CaptureFixture[str], case: str, table: str
) -> None:
    """Only a declared field can refuse, so an undeclared reader is never called: its word is
    UNSAMPLED (never ABSENT), and the readers of undeclared fields here would raise a close
    OSError if they were called (and adv12_production's would refuse the run as REFUSED)."""
    rows = dict(control.ROLE_PRECONDITIONS)
    if table == "no-prefix-parents":
        rows[case] = tuple(row for row in rows[case] if row[0] != "prefix_parents")
    declared = frozenset(dict(rows[case])) & gate._PRECONDITION_NATIVE_FIELDS
    undeclared = gate._PRECONDITION_NATIVE_FIELDS - declared
    assert declared
    assert undeclared
    module, calls = _native_spies(undeclared, ROLE_PRECONDITIONS=rows)
    env = s3_env(case, module)
    assert gate.router_role_inner_main(env.run) == EXIT_GREEN
    record = _printed(capsys)
    assert calls == [name for name in NATIVE_ORDER if name in declared]
    assert {name: record["native"][name] for name in undeclared} == dict.fromkeys(
        undeclared, "UNSAMPLED"
    )
    assert {record["native"][name] for name in declared} <= {"ROOT_SAFE", "ABSENT"}
    assert ("adv12_production_paths" in record["native"]) == ("adv12_production" in declared)
    assert (record["verdict"], record["refusals"], record["recorded_refusals"]) == (
        "ADMITTED",
        [],
        [],
    )
    assert env.events.index("module") < env.events.index("fence")
    expected_run = (
        "run_trade_portal"
        if case == "core-trade-portal"
        else "run_core_trade"
        if case == "core-trade"
        else "run_brain_cli_approved_install"
        if case == gate.BRAIN_CLI_APPROVED_NATIVE_CASE
        else "run_brain_cli_install"
        if case == gate.BRAIN_CLI_NATIVE_CASE
        else "run_cli_install"
        if case == "cli-installed"
        else "run_installed_role"
    )
    assert env.events.index("fence") < env.events.index(expected_run)
    if case == "core-trade-portal":
        assert env.events.count("run_trade_portal") == 1
        assert env.events.count("retire trade_portal=True") == 1
    if case == "core-trade":
        assert env.events.count("run_core_trade") == 1
        assert env.events.count("retire core_trade=True") == 1
    if case == "cli-installed":
        assert env.events.count("run_cli_install") == 1
        assert env.events.count("retire cli=True") == 1


@pytest.mark.parametrize(
    ("case", "name"),
    [
        (control.ROLE_CASE, "uids_role"),
        (control.METADATA_CASE, "uids_role"),
        (control.ADV12_CASE, "uids_adv12"),
    ],
)
def test_s3_a_declared_uid_reader_oserror_refuses_before_the_fence(
    s3_env: Callable[..., _S3], capsys: pytest.CaptureFixture[str], case: str, name: str
) -> None:
    """A declared uid reader's OSError (a pathlib close failure included) is UNMEASURED and
    refuses before the fence, in RECORD_ONLY too."""
    module, calls = _native_spies(frozenset({name}))
    env = s3_env(case, module)
    record, _error = _refused_before_the_fence(env, capsys, [f"UNMEASURED:{name}"])
    assert record["native"][name] == errno.errorcode[errno.EIO]
    assert calls.count(name) == 1


class _BindingOs:
    """gate.os during S3: the real os with one injected fault on the descriptor of one bound
    source (open, read or close). The real descriptor is always closed first; a close fault only
    reports failure after it. Closes of bound descriptors and any re-close are recorded."""

    def __init__(self, source: str, fault: str) -> None:
        self.source = source
        self.fault = fault
        self.live: dict[int, str] = {}
        self.retired: set[int] = set()
        self.opened: list[str] = []
        self.closed: list[str] = []
        self.reclosed: list[int] = []

    def __getattr__(self, name: str) -> Any:
        return getattr(os, name)

    def open(self, path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        posix = str(path).replace("\\", "/")
        name = next((name for name in PACKED if posix.endswith("/" + name)), None)
        if name == self.source and self.fault == "open":
            raise PermissionError(errno.EACCES, "open")
        fd: int = os.open(path, flags, *args, **kwargs)
        self.retired.discard(fd)
        if name is not None:
            self.live[fd] = name
            self.opened.append(name)
        return fd

    def read(self, fd: int, size: int) -> bytes:
        if self.live.get(fd) == self.source and self.fault in {"read", "read-close"}:
            raise OSError(errno.EIO, "read")
        return os.read(fd, size)

    def close(self, fd: int) -> None:
        if fd in self.retired:
            self.reclosed.append(fd)  # an ambiguous descriptor number closed again
        name = self.live.pop(fd, None)
        os.close(fd)
        if name is None:
            return
        self.retired.add(fd)
        self.closed.append(name)
        if name == self.source and self.fault in {"close", "read-close"}:
            raise OSError(errno.EIO, "close")


def test_s3_binding_reads_each_source_through_one_owned_descriptor(
    s3_env: Callable[..., _S3],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Positive control of the seam: no fault, both sources hashed through gate.os, each
    descriptor closed once, the digests equal to the exact bytes."""
    env = s3_env(control.ROLE_CASE, _module())
    binding = _BindingOs(PACKED[0], "none")
    monkeypatch.setattr(gate, "os", binding)
    assert gate.router_role_inner_main(env.run) == EXIT_GREEN
    record = _printed(capsys)
    assert (record["verdict"], record["recorded_refusals"]) == ("ADMITTED", [])
    assert binding.opened == binding.closed == list(PACKED)
    assert (binding.live, binding.reclosed) == ({}, [])
    assert [record["linux_gate_sha256"], record["control_sha256"]] == [
        hashlib.sha256((gate.ROOT / name).read_bytes()).hexdigest() for name in PACKED
    ]


@pytest.mark.parametrize("source", PACKED)
@pytest.mark.parametrize("fault", ["close", "read-close"])
def test_r1_s3_binding_close_failure_refuses_before_the_fence(
    s3_env: Callable[..., _S3],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    source: str,
    fault: str,
) -> None:
    """A failed close of the binding read is FD_RETIREMENT, never the record-only BINDING: it
    refuses before the fence in RECORD_ONLY, the descriptor is not closed again, the close error
    is the cause and a read error that came first stays its context."""
    env = s3_env(control.ROLE_CASE, _module())
    binding = _BindingOs(source, fault)
    monkeypatch.setattr(gate, "os", binding)
    record, error = _refused_before_the_fence(env, capsys, ["FD_RETIREMENT"])
    assert (record["mode"], record["recorded_refusals"]) == ("RECORD_ONLY", [])
    assert (record["declared"], record["native"]) == (None, None)
    reached = list(PACKED[: PACKED.index(source) + 1])
    assert binding.opened == binding.closed == reached
    assert (binding.live, binding.reclosed) == ({}, [])
    closing = [cause for cause in _causes(error) if isinstance(cause, OSError)]
    assert [(cause.errno, cause.strerror) for cause in closing] == [(errno.EIO, "close")]
    context = closing[0].__context__
    if fault == "read-close":
        assert isinstance(context, OSError)
        assert (context.errno, context.strerror) == (errno.EIO, "read")
    else:
        assert context is None


@pytest.mark.parametrize("source", PACKED)
@pytest.mark.parametrize("fault", ["open", "read"])
def test_r2_s3_binding_open_or_read_failure_stays_record_only(
    s3_env: Callable[..., _S3],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    source: str,
    fault: str,
) -> None:
    """An open or read failure of the binding (no close failure) is the record-only BINDING:
    ADMITTED, the fence and the role run proceed, every opened descriptor closed once."""
    env = s3_env(control.ROLE_CASE, _module())
    binding = _BindingOs(source, fault)
    monkeypatch.setattr(gate, "os", binding)
    assert gate.router_role_inner_main(env.run) == EXIT_GREEN
    record = _printed(capsys)
    assert (record["verdict"], record["refusals"], record["recorded_refusals"]) == (
        "ADMITTED",
        [],
        ["BINDING"],
    )
    assert record["control_sha256"] is None
    assert "fence" in env.events
    assert "run_installed_role" in env.events
    end = PACKED.index(source) + (fault == "read")
    assert binding.opened == binding.closed == list(PACKED[:end])
    assert (binding.live, binding.reclosed) == ({}, [])


@pytest.mark.parametrize("case", ["early-proc", "status-proc", "uid-proc", "final", "namespace"])
def test_r1_s3_fd_retirement_refuses_before_the_fence_even_record_only(
    s3_env: Callable[..., _S3], capsys: pytest.CaptureFixture[str], case: str
) -> None:
    env = s3_env(control.ADV12_CASE, _module(), _r1_linux(case))
    _, error = _refused_before_the_fence(env, capsys, ["FD_RETIREMENT"])
    causes = _causes(error)
    assert any(type(cause).__name__ == "CensusUnretired" for cause in causes)
    original = [cause for cause in causes if isinstance(cause, OSError)]
    assert original  # the original close error is kept as the cause
    assert original[0].errno == errno.EIO
    assert "close" in str(original[0])


def test_s3_census_program_words_are_recorded_only(
    s3_env: Callable[..., _S3], capsys: pytest.CaptureFixture[str]
) -> None:
    """R2: a census-program refusal word in S3 is recorded; the original run proceeds."""
    linux = FakeLinux()
    linux.node("/data").mode = 0o751  # capped Root could search /data: GRANTED, not DENIED
    linux.node("/proc/self/status").data = _status(0, FULL_CAPS & ~(1 << 5))
    env = s3_env(control.ADV12_CASE, _module(), linux)
    assert gate.router_role_inner_main(env.run) == EXIT_GREEN
    record = _printed(capsys)
    assert record["refusals"] == []
    assert record["recorded_refusals"] == [
        "MISMATCH:caps_required",
        "DATA_METADATA:data_search_capped",
    ]
    assert "run_installed_role" in env.events


def test_s3_census_program_timer_is_recorded_only(
    s3_env: Callable[..., _S3], capsys: pytest.CaptureFixture[str]
) -> None:
    linux = FakeLinux()
    linux.expired = True
    env = s3_env(control.ROLE_CASE, _module(), linux)
    assert gate.router_role_inner_main(env.run) == EXIT_GREEN
    record = _printed(capsys)
    assert (record["census"], record["recorded_refusals"], record["refusals"]) == (
        None,
        ["TIMER"],
        [],
    )


def test_s3_real_role_parent_reader_on_the_fake_tree(monkeypatch: pytest.MonkeyPatch) -> None:
    """The control module's own _role_parent/_role_close (byte-identical) against the fake os:
    a symlinked or group/other-writable ancestor refuses, a healthy chain is ROOT_SAFE."""

    def parent(path: Path) -> int:
        # The real reader; a POSIX path keeps its literal allow-set check on a Windows host too.
        return control._role_parent(cast("Path", PurePosixPath(path.as_posix())))

    def words(linux: FakeLinux) -> dict[str, Any]:
        monkeypatch.setattr(control, "os", linux.module())
        module = _module(_role_parent=parent, _role_close=control._role_close)
        return gate._root_role_native_words(_control(module), frozenset({"prefix_parents"}))

    linux = FakeLinux()
    assert words(linux)["prefix_parents"] == "ROOT_SAFE"
    _closed_once(linux)
    linux = FakeLinux()
    linux.node("/usr").mode = 0o775
    assert words(linux)["prefix_parents"] == "UNSAFE"
    _closed_once(linux)
    linux = FakeLinux()
    linux.directory("/elsewhere")
    linux.directory("/elsewhere/lib")
    linux.remove("/usr/local")
    linux.add("/usr/local", Node("l", 0o777, target=linux.node("/elsewhere")))
    assert words(linux)["prefix_parents"] == errno.errorcode[errno.ELOOP]  # ELOOP on Linux
    _closed_once(linux)
    linux = FakeLinux()
    linux.close_fault = lambda path: path == "/usr/local/lib"
    with pytest.raises(gate.PreconditionRefusedError) as refused:
        words(linux)
    assert refused.value.words == ("FD_RETIREMENT",)
    assert len(linux.closes) == len(set(linux.closes))


# --- the S2/S3 comparison never grades the run ----------------------------------------------


def test_comparison_is_data_only_and_never_raises(tmp_path: Path) -> None:
    run, case = "L1--role-" + "d" * 32, control.ROLE_CASE
    assert gate._precondition_comparison(tmp_path, run, case, {}) == {
        "state": "UNQUALIFIED",
        "reasons": ["S2_RECORD", "S3_RECORD"],
    }
    (tmp_path / gate.PRECONDITION_EVIDENCE).write_bytes(b"[" * 5000)
    (tmp_path / "root-role.log").write_text(gate.PRECONDITION_RECORD_LINE + "[" * 5000, "utf-8")
    assert gate._precondition_comparison(tmp_path, run, case, {"precondition_census": {}}) == {
        "state": "UNQUALIFIED",
        "reasons": ["S2_RECORD", "S3_RECORD"],
    }
    assert gate._precondition_infra(tmp_path, OSError("x")) == {
        "precondition_census_before_mkrun": {
            "file": gate.PRECONDITION_EVIDENCE,
            "sha256": hashlib.sha256(b"[" * 5000).hexdigest(),
            "verdict": "UNREADABLE",
        }
    }


def test_unchanged_host_cleanup_sends_no_census(tmp_path: Path) -> None:
    router = _Router((0, ""))
    kinds: list[str] = []

    def runner(
        argv: Sequence[str], *, cwd: Path, timeout_s: int, log: Path | None = None
    ) -> tuple[int, str]:
        command = list(argv)[-1].removeprefix(PREFIX)
        if command == gate.target_command():
            return router(argv, cwd=cwd, timeout_s=timeout_s, log=log)
        kinds.append("clean" if shlex.split(command)[6] == gate._ROOT_ROLE_CLEAN else "other")
        return 0, "ROOT-ROLE-NAMESPACE-REMOVED\n"

    link = RouterLink(TARGET, "ssh", "scp", runner)
    creation = {"dev": 27, "ino": 99}
    assert gate._root_role_host_cleanup(link, "L1--role-" + "d" * 32, creation, tmp_path)
    assert (router.kinds, kinds) == (["probe"], ["clean"])


def test_linux_gate_precondition_pins_its_subject_constants() -> None:
    assert EXIT_GREEN == 0
    assert EXIT_INFRA == 3
    assert gate.RELEASE_NATIVE_CASE == "release-native-observe-hold"
    assert gate.PRECONDITION_RECORD_LINE == "LINUX-GATE-PRECONDITION-RECORD "
    assert control.ADV12_CASE == "sbox-installed-adv12"
    assert control.ADV12_PRODUCTION == ("/data/sb", "/data/si", "/data/si-out")
    assert control.METADATA_CASE == "sbox-installed-metadata"
    assert control.METADATA_PREFIX == "/run/trader-sbox-channel"
    assert control.ROLE_CASE == "sbox-installed-role"
    assert control.ROLE_PREFIXES == (
        "/usr/local/lib/trader-vps",
        "/opt/wheels",
        "/opt/bootstrap",
        "/opt/sbox-bootstrap",
        "/run/sbox-local",
        "/run/trader-image-control",
    )
    assert control.ROLE_UID == 1010
    assert gate.PRECONDITION_CENSUS_LIMIT == 4096
    assert gate.PRECONDITION_EVIDENCE == "precondition-census.json"
    assert gate.PRECONDITION_RECORD_LIMIT == 8192
    assert gate.ROOT_ROLE_RUNS == "/scratch/linux-gate-installed-role"
    assert gate.ROUTER_PYTHON == "/usr/local/bin/python3.14"
    assert gate.ROUTER_SYSTEM_PATH == "/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin"
    assert gate.TARGET_MARKER == "LINUX-GATE-TARGET "
    assert (
        frozenset(
            {
                1010,
                1011,
                1012,
                1013,
                1201,
                1202,
                1203,
                1204,
                1205,
                1206,
                1210,
                1221,
                1222,
                1223,
                1224,
                1225,
                1226,
            }
        )
        == control.ADV12_UIDS
    )
    assert dict(control.ROLE_PRECONDITIONS) == {
        "core-trade": (
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
        ),
        "core-trade-portal": (
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
        ),
        "brain-cli-installed": (
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
            ("prefixes", ("ABSENT",)),
        ),
        "brain-cli-approved-installed": (
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
            ("prefixes", ("ABSENT",)),
        ),
        "brain-b6-composed": (
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
        ),
        "cli-installed": (
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
        ),
        "sbox-installed-role": (
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
            ("prefixes", ("ABSENT",)),
            ("uids_role", ("ABSENT",)),
        ),
        "sbox-installed-metadata": (
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_metadata", ("ABSENT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
            ("prefixes", ("ABSENT",)),
            ("uids_role", ("ABSENT",)),
        ),
        "sbox-installed-adv12": (
            ("adv12_mounts", ("ABSENT",)),
            ("adv12_production", ("ABSENT",)),
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("data_acl", ("ABSENT", "UNSUPPORTED")),
            ("data_search_capped", ("DENIED",)),
            ("groups", ("ROOT_ONLY",)),
            ("prefix_parents", ("ROOT_SAFE",)),
            ("prefixes", ("ABSENT",)),
            ("uids_adv12", ("ABSENT",)),
        ),
    }
    assert dict(gate.PRECONDITION_WORDS) == {
        "adv12_mounts": frozenset({"ABSENT", "PRESENT"}),
        "adv12_production": frozenset({"ABSENT", "PRESENT"}),
        "caps_drop": frozenset({"ABSENT", "PRESENT"}),
        "caps_required": frozenset({"ABSENT", "PRESENT"}),
        "container": frozenset({"OTHER", "TRADER_TEST"}),
        "credentials": frozenset({"NOT_ROOT", "ROOT"}),
        "data_acl": frozenset({"ABSENT", "NO_PATH", "PRESENT", "UNSUPPORTED"}),
        "data_search_capped": frozenset(
            {"ABSENT", "ACL_UNMODELED", "DENIED", "GRANTED", "NOT_DIR"}
        ),
        "groups": frozenset({"OTHER", "ROOT_ONLY"}),
        "markers": frozenset({"ABSENT", "PRESENT"}),
        "prefix_metadata": frozenset({"ABSENT", "PRESENT"}),
        "prefix_parents": frozenset({"ROOT_SAFE", "UNSAFE"}),
        "prefixes": frozenset({"ABSENT", "PRESENT"}),
        "uids_adv12": frozenset({"ABSENT", "LIVE_OR_MALFORMED", "PRESENT"}),
        "uids_role": frozenset({"ABSENT", "LIVE_OR_MALFORMED", "PRESENT"}),
    }
    assert (
        gate.PRECONDITION_CENSUS_SHA256
        == "dd8e03dc1100e17c45021d7baba42f121da81f4583051aef31c4bbc24eb83e9c"
    )


def test_brain_cli_s3_uses_declared_native_readers_then_one_closed_runner(
    s3_env: Callable[..., _S3], capsys: pytest.CaptureFixture[str]
) -> None:
    """Mutant: dispatch the brain case before its declaration/census or twice."""
    env = s3_env("brain-cli-installed", _module())
    assert gate.router_role_inner_main(env.run) == EXIT_GREEN
    record = _printed(capsys)
    assert record["case"] == "brain-cli-installed"
    assert env.events.count("run_brain_cli_install") == 1
    assert env.events.count("retire brain_cli=True") == 1
    assert (
        env.events.index("module")
        < env.events.index("fence")
        < env.events.index("run_brain_cli_install")
    )


def test_brain_cli_missing_declaration_refuses_before_any_fence_or_child(
    s3_env: Callable[..., _S3], capsys: pytest.CaptureFixture[str]
) -> None:
    """Mutant: omit the new case's mandatory S3 declaration check."""
    table = dict(control.ROLE_PRECONDITIONS)
    del table["brain-cli-installed"]
    env = s3_env("brain-cli-installed", _module(ROLE_PRECONDITIONS=table))
    _record, refused = _refused_before_the_fence(env, capsys, ["DECLARATION"])
    assert refused.words == ("DECLARATION",)


def test_approved_brain_cli_s3_declares_then_runs_one_original_runner(
    s3_env: Callable[..., _S3], capsys: pytest.CaptureFixture[str]
) -> None:
    env = s3_env("brain-cli-approved-installed", _module())
    assert gate.router_role_inner_main(env.run) == EXIT_GREEN
    record = _printed(capsys)
    assert record["case"] == "brain-cli-approved-installed"
    assert env.events.count("run_brain_cli_approved_install") == 1
    assert env.events.count("retire brain_cli_approved=True") == 1
    assert (
        env.events.index("module")
        < env.events.index("fence")
        < env.events.index("run_brain_cli_approved_install")
    )


def test_approved_brain_cli_missing_declaration_refuses_before_fence(
    s3_env: Callable[..., _S3], capsys: pytest.CaptureFixture[str]
) -> None:
    table = dict(control.ROLE_PRECONDITIONS)
    del table["brain-cli-approved-installed"]
    env = s3_env("brain-cli-approved-installed", _module(ROLE_PRECONDITIONS=table))
    _, refused = _refused_before_the_fence(env, capsys, ["DECLARATION"])
    assert refused.words == ("DECLARATION",)
