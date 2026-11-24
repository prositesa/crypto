"""Closed namespace metadata contracts. Fake ports are DATA, never Root authority.

The separate native self test observes the current Linux process only. It proves
neither Root credentials nor installed-role, target clock or cleanup acceptance.
"""

import builtins
import ctypes
import errno
import os
import stat
import sys
from types import SimpleNamespace
from typing import Any

import pytest
from scripts import linux_gate as gate


class NamespaceData:
    """Synthetic syscall ports for the exact fixed observer, not a native proof."""

    def __init__(self, *, absent: set[str] | None = None) -> None:
        self.absent = set() if absent is None else set(absent)
        self.fds: dict[int, str] = {}
        self.closed: list[int] = []
        self.position: dict[int, int] = {}
        self.payload = b"monotonic 0 0\nboottime 0 0\n"
        self.denied: str | None = None
        self.changed: str | None = None
        self.wrong_fs = False
        self.close_failure = False
        self.time_inode = 30
        self.child_time_inode = 30
        self.paths = {
            "/proc": 1,
            "123": 2,
            "ns": 3,
            "pid": 10,
            "user": 11,
            "mnt": 12,
            "time": 30,
            "time_for_children": 30,
            "timens_offsets": 40,
        }

    def meta(self, name: str, *, follow: bool = True) -> SimpleNamespace:
        if name == self.denied:
            raise PermissionError(errno.EACCES, "DATA refusal")
        if name in self.absent:
            raise FileNotFoundError(errno.ENOENT, "DATA absent")
        inode = self.paths[name]
        if name == "time":
            inode = self.time_inode
        elif name == "time_for_children":
            inode = self.child_time_inode
        if self.changed == name and follow:
            inode += 1
        directory = name in {"/proc", "123", "ns"}
        link = name in {"pid", "user", "mnt", "time", "time_for_children"}
        mode = stat.S_IFDIR | 0o755 if directory else stat.S_IFREG | 0o444
        if link and not follow:
            mode = stat.S_IFLNK | 0o777
        return SimpleNamespace(
            st_dev=2 if link and follow else 1,
            st_ino=inode,
            st_mode=mode,
            st_uid=1000,
            st_gid=1000,
            st_nlink=1,
        )

    def open(self, name: str, _flags: int, **_kwargs: Any) -> int:
        self.meta(name)
        fd = 100 + len(self.fds)
        self.fds[fd] = name
        self.position[fd] = 0
        return fd

    def fstat(self, fd: int) -> SimpleNamespace:
        name = self.fds[fd]
        saved = self.changed
        self.changed = None
        try:
            return self.meta(name)
        finally:
            self.changed = saved

    def read(self, fd: int, count: int) -> bytes:
        assert self.fds[fd] == "timens_offsets"
        start = self.position[fd]
        self.position[fd] += count
        return self.payload[start : start + count]

    def close(self, fd: int) -> None:
        assert fd not in self.closed
        self.closed.append(fd)
        if self.close_failure and len(self.closed) == 1:
            raise OSError(errno.EIO, "DATA close uncertainty")

    def fstatfs(self, fd: int, pointer: Any) -> int:
        name = self.fds[fd]
        magic = (
            0x6E736673 if name in {"pid", "user", "mnt", "time", "time_for_children"} else 0x9FA0
        )
        ctypes.c_long.from_buffer(pointer._obj).value = 0 if self.wrong_fs else magic
        return 0

    def observe(self, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
        native_import = builtins.__import__
        ports = SimpleNamespace(
            open=self.open,
            stat=lambda name, **kw: self.meta(name, follow=kw.get("follow_symlinks", True)),
            fstat=self.fstat,
            read=self.read,
            close=self.close,
            getpid=lambda: 123,
            O_RDONLY=os.O_RDONLY,
            O_DIRECTORY=os.O_DIRECTORY,
            O_NOFOLLOW=os.O_NOFOLLOW,
            O_CLOEXEC=os.O_CLOEXEC,
            O_NONBLOCK=os.O_NONBLOCK,
        )
        ffi = SimpleNamespace(
            CDLL=lambda *_a, **_kw: SimpleNamespace(fstatfs=self.fstatfs),
            create_string_buffer=ctypes.create_string_buffer,
            c_long=ctypes.c_long,
            sizeof=ctypes.sizeof,
            byref=ctypes.byref,
        )

        def imported(name: str, *args: Any, **kwargs: Any) -> Any:
            if name == "os":
                return ports
            if name == "ctypes":
                return ffi
            return native_import(name, *args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(builtins, "__import__", imported)
            return gate._root_role_native_namespaces()


def test_data_observed_view_contains_actual_pairs_and_offsets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = NamespaceData()
    view = data.observe(monkeypatch)
    assert set(view) == {"format", "mandatory", "time_interface"}
    assert view["mandatory"] == {
        "pid": {"dev": 2, "ino": 10},
        "user": {"dev": 2, "ino": 11},
        "mnt": {"dev": 2, "ino": 12},
    }
    assert view["time_interface"] == {
        "state": "OBSERVED",
        "time": {"dev": 2, "ino": 30},
        "time_for_children": {"dev": 2, "ino": 30},
        "offsets": {
            "monotonic": {"seconds": 0, "nanoseconds": 0},
            "boottime": {"seconds": 0, "nanoseconds": 0},
        },
    }
    assert len(data.closed) == len(data.fds)


def test_all_three_lstat_absent_is_only_unavailable_interface_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = NamespaceData(absent={"time", "time_for_children", "timens_offsets"})
    view = data.observe(monkeypatch)
    assert view["time_interface"] == {
        "state": "LSTAT_ABSENT",
        "paths": ["ns/time", "ns/time_for_children", "timens_offsets"],
    }
    assert not {"CONFIG_TIME_NS", "global_clock", "clock_approved", "healthy"} & set(view)
    assert len(data.closed) == len(data.fds)


@pytest.mark.parametrize(
    "absent", [{"time"}, {"time_for_children"}, {"timens_offsets"}, {"time", "time_for_children"}]
)
def test_partial_time_interfaces_refuse_without_success(
    monkeypatch: pytest.MonkeyPatch, absent: set[str]
) -> None:
    data = NamespaceData(absent=absent)
    with pytest.raises(ValueError, match="NATIVE_NAMESPACE_VIEW_REFUSED"):
        data.observe(monkeypatch)
    assert len(data.closed) == len(data.fds)


@pytest.mark.parametrize(
    "name", ["pid", "user", "mnt", "time", "time_for_children", "timens_offsets"]
)
def test_permission_denial_never_becomes_absence(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    data = NamespaceData()
    data.denied = name
    with pytest.raises(PermissionError):
        data.observe(monkeypatch)
    assert len(data.closed) == len(data.fds)


@pytest.mark.parametrize("name", ["pid", "user", "mnt", "time", "time_for_children"])
def test_named_target_replacement_refuses(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    data = NamespaceData()
    data.changed = name
    with pytest.raises(ValueError, match="NATIVE_NAMESPACE_VIEW_REFUSED"):
        data.observe(monkeypatch)
    assert len(data.closed) == len(data.fds)


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"monotonic 0 0\n",
        b"monotonic 0 0\nmonotonic 0 0\n",
        b"monotonic 0 -1\nboottime 0 0\n",
        b"monotonic 0 1000000000\nboottime 0 0\n",
        b"unknown 0 0\nboottime 0 0\n",
        b"monotonic +1 0\nboottime 0 0\n",
    ],
)
def test_malformed_offsets_refuse(monkeypatch: pytest.MonkeyPatch, raw: bytes) -> None:
    data = NamespaceData()
    data.payload = raw
    with pytest.raises(ValueError, match="NATIVE_NAMESPACE_VIEW_REFUSED"):
        data.observe(monkeypatch)
    assert len(data.closed) == len(data.fds)


def test_wrong_native_filesystem_refuses(monkeypatch: pytest.MonkeyPatch) -> None:
    data = NamespaceData()
    data.wrong_fs = True
    with pytest.raises(ValueError, match="NATIVE_NAMESPACE_VIEW_REFUSED"):
        data.observe(monkeypatch)
    assert len(data.closed) == len(data.fds)


def test_retirement_error_attempts_all_descriptors_and_never_returns_view(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = NamespaceData()
    data.close_failure = True
    with pytest.raises(ValueError, match="NATIVE_NAMESPACE_FD_RETIREMENT_UNCONFIRMED"):
        data.observe(monkeypatch)
    assert len(data.closed) == len(data.fds)


@pytest.mark.skipif(sys.platform != "linux", reason="native Linux namespace metadata only")
def test_actual_native_self_view_is_metadata_not_root_authority() -> None:
    view = gate._root_role_native_namespaces()
    assert view["format"] == "linux-gate.native-namespace-view.v1"
    assert set(view["mandatory"]) == {"pid", "user", "mnt"}
    for name, pair in view["mandatory"].items():
        native = os.stat("/proc/self/ns/" + name)  # noqa: PTH116 - exact native proc link
        assert pair == {"dev": native.st_dev, "ino": native.st_ino}
    assert view["time_interface"]["state"] in {"OBSERVED", "LSTAT_ABSENT"}
    assert not {"root_approved", "clock_approved", "global_clock", "CONFIG_TIME_NS"} & set(view)


@pytest.mark.parametrize("name", ["pid", "user", "mnt"])
def test_missing_mandatory_namespace_never_returns_partial_view(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    data = NamespaceData(absent={name})
    with pytest.raises(FileNotFoundError):
        data.observe(monkeypatch)
    assert sorted(data.closed) == sorted(data.fds)


def test_distinct_time_and_children_namespaces_refuse(monkeypatch: pytest.MonkeyPatch) -> None:
    data = NamespaceData()
    data.child_time_inode += 1
    with pytest.raises(ValueError, match="NATIVE_NAMESPACE_VIEW_REFUSED"):
        data.observe(monkeypatch)
    assert sorted(data.closed) == sorted(data.fds)


def test_trusted_couriers_and_candidate_share_exact_fixed_observer() -> None:
    import ast  # noqa: PLC0415 - source inspection only

    source = ast.parse(gate._ROOT_NATIVE_NAMESPACE_SOURCE)
    assert len(source.body) == 1
    assert isinstance(source.body[0], ast.FunctionDef)
    assert source.body[0].name == "_native_namespace_view"
    assert gate._ROOT_ROLE_START.startswith(gate._ROOT_NATIVE_NAMESPACE_SOURCE)
    assert gate._ROOT_ROLE_CLEAN.startswith(gate._ROOT_NATIVE_NAMESPACE_SOURCE)
    for courier in (gate._ROOT_ROLE_START, gate._ROOT_ROLE_CLEAN):
        tree = ast.parse(courier)
        assert ast.dump(tree.body[0]) == ast.dump(source.body[0])
        assert any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "_native_namespace_view"
            for node in ast.walk(tree)
        )
