# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""Syscall metadata DATA for the fixed public boot reader, not native Root proof.

The real production parser/fs checker and Root-process guard execute against
explicit synthetic ports. Target Root/Role/IMAGE acceptance remains separate.
"""

from __future__ import annotations

import ctypes
import os
import stat
from types import SimpleNamespace
from typing import Any

import pytest
from deploy.router import supervisor as kernel

BOOT = b"12345678-1234-1234-1234-123456789abc\n"
PID = 41


class BootMetadataData:
    def __init__(self) -> None:
        self.uid, self.gid = 65534, 65534
        self.process_uid = 0
        self.mode = stat.S_IFREG | 0o444
        self.links = 1
        self.payload = BOOT
        self.read_done = False
        self.changed: str | None = None
        self.named_replacement = False
        self.wrong_fs = False
        self.terminal = False
        self.namespace = "pid:[4026531836]"
        self.opened: list[int] = []
        self.closed: list[int] = []
        self.view_closed = False

    def metadata(self, fd: int, *, named: bool = False) -> os.stat_result:
        uid, gid, mode, inode, dev = self.uid, self.gid, self.mode, 777, 32
        links = self.links
        if fd != 14:
            uid, gid, mode, inode = self.process_uid if fd == 20 else 0, 0, stat.S_IFDIR | 0o555, fd
        elif self.read_done:
            if self.changed == "uid":
                uid += 1
            elif self.changed == "gid":
                gid += 1
            elif self.changed == "mode":
                mode = stat.S_IFREG | 0o400
            elif self.changed == "ino":
                inode += 1
            elif self.changed == "dev":
                dev += 1
            elif self.changed == "nlink":
                links += 1
        if named and fd == 14 and self.named_replacement:
            inode += 1
        return os.stat_result((mode, inode, dev, links, uid, gid, 0, 0, 0, 0))

    def open(self, name: str, flags: int, *, dir_fd: int) -> int:
        expected = {"sys": (10, 11), "kernel": (11, 12), "random": (12, 13), "boot_id": (13, 14)}
        parent, fd = expected[name]
        assert dir_fd == parent
        assert flags & os.O_NOFOLLOW
        assert flags & os.O_CLOEXEC
        self.opened.append(fd)
        return fd

    def process(self, root: int, name: str, flags: int) -> int:
        assert root == 10
        assert name == str(PID)
        assert flags & os.O_DIRECTORY
        self.opened.append(20)
        return 20

    def named(self, name: str, *, dir_fd: int, follow_symlinks: bool) -> os.stat_result:
        assert follow_symlinks is False
        expected = {"sys": (10, 11), "kernel": (11, 12), "random": (12, 13), "boot_id": (13, 14)}
        parent, fd = expected[name]
        assert dir_fd == parent
        return self.metadata(fd, named=True)

    def read(self, fd: int, count: int) -> bytes:
        assert fd == 14
        assert count == 38
        self.read_done = True
        return self.payload[:count]

    def readlink(self, name: str, *, dir_fd: int) -> str:
        assert name == f"{PID}/ns/pid"
        assert dir_fd == 10
        return self.namespace

    def pidfd(self, pid: int) -> int:
        assert pid == PID
        self.opened.append(30)
        return 30

    def close(self, fd: int) -> None:
        assert fd not in self.closed
        self.closed.append(fd)

    def fs(self, fd: int, pointer: Any) -> int:
        assert fd in self.opened
        ctypes.c_long.from_buffer(pointer._obj).value = 0 if self.wrong_fs else 0x9FA0
        return 0

    def observe(self, monkeypatch: pytest.MonkeyPatch) -> tuple[str, int, int, int, str]:
        def close_view() -> None:
            assert self.view_closed is False
            self.view_closed = True

        view = SimpleNamespace(fd=10, pid=PID, check=lambda: None, close=close_view)
        ports = SimpleNamespace(
            geteuid=lambda: 0,
            open=self.open,
            fstat=self.metadata,
            stat=self.named,
            read=self.read,
            readlink=self.readlink,
            close=self.close,
            O_RDONLY=os.O_RDONLY,
            O_NONBLOCK=os.O_NONBLOCK,
            O_NOFOLLOW=os.O_NOFOLLOW,
            O_CLOEXEC=os.O_CLOEXEC,
            O_DIRECTORY=os.O_DIRECTORY,
        )
        ffi = SimpleNamespace(
            CDLL=lambda *_a, **_kw: SimpleNamespace(fstatfs=self.fs),
            create_string_buffer=ctypes.create_string_buffer,
            sizeof=ctypes.sizeof,
            c_long=ctypes.c_long,
            byref=ctypes.byref,
        )
        with monkeypatch.context() as ports_patch:
            ports_patch.setattr(kernel, "os", ports)
            ports_patch.setattr(kernel, "ctypes", ffi)
            ports_patch.setattr(kernel, "_ProcCensus", lambda: view)
            ports_patch.setattr(kernel, "_proc_open_beneath", self.process)
            ports_patch.setattr(kernel, "_proc_group_record", lambda _pid: (2, PID, PID, 999))
            ports_patch.setattr(kernel, "_owned_pidfd", self.pidfd)
            ports_patch.setattr(
                kernel,
                "select",
                SimpleNamespace(select=lambda *_args: ([30] if self.terminal else [], [], [])),
            )
            return kernel.image_role_identity(PID)

    def retired(self) -> None:
        assert self.closed == list(reversed(self.opened))
        assert self.view_closed is True


@pytest.mark.parametrize(("uid", "gid"), [(0, 0), (65534, 65534), (100000, 100001)])
def test_data_public_kernel_owner_is_observed_not_root_authority(
    monkeypatch: pytest.MonkeyPatch, uid: int, gid: int
) -> None:
    data = BootMetadataData()
    data.uid, data.gid = uid, gid
    assert data.observe(monkeypatch) == (BOOT[:-1].decode("ascii"), PID, 999, 2, data.namespace)
    data.retired()


@pytest.mark.parametrize("process_uid", [1000, 1010, 65534])
def test_data_actual_process_directory_still_requires_root(
    monkeypatch: pytest.MonkeyPatch, process_uid: int
) -> None:
    data = BootMetadataData()
    data.process_uid = process_uid
    with pytest.raises(kernel.SupervisorError, match="IMAGE role owner refused"):
        data.observe(monkeypatch)
    assert data.opened == [20]
    assert data.read_done is False
    data.retired()


@pytest.mark.parametrize("changed", ["uid", "gid", "mode", "ino", "dev", "nlink"])
def test_data_public_metadata_must_remain_identical_through_read(
    monkeypatch: pytest.MonkeyPatch, changed: str
) -> None:
    data = BootMetadataData()
    data.changed = changed
    with pytest.raises(kernel.SupervisorError, match="IMAGE role boot file changed"):
        data.observe(monkeypatch)
    data.retired()


@pytest.mark.parametrize(
    "mode",
    [
        stat.S_IFREG | 0o644,
        stat.S_IFREG | 0o555,
        stat.S_IFREG | 0o444 | stat.S_ISUID,
        stat.S_IFDIR | 0o444,
        stat.S_IFLNK | 0o444,
        stat.S_IFREG,
    ],
)
def test_data_wrong_public_file_type_or_permissions_refuse(
    monkeypatch: pytest.MonkeyPatch, mode: int
) -> None:
    data = BootMetadataData()
    data.mode = mode
    with pytest.raises(kernel.SupervisorError, match="IMAGE role boot file refused"):
        data.observe(monkeypatch)
    assert data.read_done is False
    data.retired()


@pytest.mark.parametrize("links", [0, 2])
def test_data_public_file_must_be_single_link(monkeypatch: pytest.MonkeyPatch, links: int) -> None:
    data = BootMetadataData()
    data.links = links
    with pytest.raises(kernel.SupervisorError, match="IMAGE role boot file refused"):
        data.observe(monkeypatch)
    data.retired()


def test_data_native_procfs_magic_is_still_mandatory(monkeypatch: pytest.MonkeyPatch) -> None:
    data = BootMetadataData()
    data.wrong_fs = True
    with pytest.raises(kernel.SupervisorError, match="requires native procfs"):
        data.observe(monkeypatch)
    assert data.read_done is False
    data.retired()


def test_data_named_public_inode_replacement_refuses(monkeypatch: pytest.MonkeyPatch) -> None:
    data = BootMetadataData()
    data.named_replacement = True
    with pytest.raises(kernel.SupervisorError, match="IMAGE role boot file changed"):
        data.observe(monkeypatch)
    data.retired()


@pytest.mark.parametrize("payload", [b"", b"not-a-uuid\n", BOOT[:-1], BOOT + b"x"])
def test_data_boot_uuid_remains_bounded_and_canonical(
    monkeypatch: pytest.MonkeyPatch, payload: bytes
) -> None:
    data = BootMetadataData()
    data.payload = payload
    with pytest.raises(kernel.SupervisorError, match="IMAGE role boot identity refused"):
        data.observe(monkeypatch)
    data.retired()


def test_data_terminal_pidfd_cannot_become_live_role(monkeypatch: pytest.MonkeyPatch) -> None:
    data = BootMetadataData()
    data.terminal = True
    with pytest.raises(kernel.ImageRoleNotLiveError, match="not live"):
        data.observe(monkeypatch)
    data.retired()


@pytest.mark.parametrize("namespace", ["", "user:[1]", "pid:[x]"])
def test_data_namespace_grammar_is_not_relaxed(
    monkeypatch: pytest.MonkeyPatch, namespace: str
) -> None:
    data = BootMetadataData()
    data.namespace = namespace
    with pytest.raises(kernel.SupervisorError, match="IMAGE role namespace refused"):
        data.observe(monkeypatch)
    data.retired()
