# Standalone IMAGE namespace.
# ruff: noqa: INP001
"""Public native proc observation and explicit syscall DATA, never Root admission."""

import errno
import os
import stat
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from deploy.router import safebox_state as state


class ProcData:
    """Project public kernel ownership on real held descriptors; no Root facts minted."""

    def __init__(self, *, mapped_uid: int = 65534) -> None:
        self.mapped_uid = mapped_uid
        self.opened: dict[int, str] = {}
        self.closed: list[int] = []
        self.observed: list[int] = []
        self.reads: list[int] = []
        self.fstat_calls: dict[str, int] = {}
        self.named_replacement: str | None = None
        self.owner_change: str | None = None
        self.bad_mode: str | None = None
        self.boot_links = 1
        self.bad_filesystem = False
        self.bad_data: bytes | None = None
        self.close_failure = False
        self.private_uid: int | None = None
        self._open, self._stat, self._fstat = os.open, os.stat, os.fstat
        self._lstat = os.lstat
        self._read, self._close, self._native = os.read, os.close, state._native_proc

    def projected(self, info: os.stat_result, name: str, *, named: bool) -> os.stat_result:
        values = {
            field: getattr(info, field)
            for field in (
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
        }
        if name in {"/proc", "sys", "kernel", "random", "boot_id"}:
            values["st_uid"] = values["st_gid"] = self.mapped_uid
        elif self.private_uid is not None:
            values["st_uid"] = self.private_uid
        if name == "boot_id":
            values["st_nlink"] = self.boot_links
        if named and name == self.named_replacement:
            values["st_ino"] += 1
        if name == self.owner_change and not named and self.fstat_calls.get(name, 0) > 1:
            values["st_uid"] += 1
        if name == self.bad_mode:
            values["st_mode"] = stat.S_IFREG | 0o600 if name == "boot_id" else stat.S_IFDIR | 0o777
        return cast("os.stat_result", SimpleNamespace(**values))

    def open(self, path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        descriptor = self._open(path, flags, *args, **kwargs)
        self.opened[descriptor] = str(path)
        return descriptor

    def fstat(self, descriptor: int) -> os.stat_result:
        name = self.opened.get(descriptor, "")
        self.fstat_calls[name] = self.fstat_calls.get(name, 0) + 1
        return self.projected(self._fstat(descriptor), name, named=False)

    def named(self, path: Any, **kwargs: Any) -> os.stat_result:
        return self.projected(self._stat(path, **kwargs), str(path), named=True)

    def lstat(self, path: Any, **kwargs: Any) -> os.stat_result:
        return self.projected(self._lstat(path, **kwargs), str(path), named=True)

    def read(self, descriptor: int, count: int) -> bytes:
        self.reads.append(descriptor)
        if self.bad_data is not None and self.opened.get(descriptor) == "boot_id":
            return self.bad_data
        return self._read(descriptor, count)

    def close(self, descriptor: int) -> None:
        self.closed.append(descriptor)
        self._close(descriptor)
        if self.close_failure and len(self.closed) == 1:
            raise OSError("injected DATA close uncertainty")

    def native(self, descriptor: int) -> None:
        self.observed.append(descriptor)
        self._native(descriptor)
        if self.bad_filesystem and self.opened.get(descriptor) == "boot_id":
            raise state.ImportControlError("DATA foreign filesystem refused")

    def install(self, patch: pytest.MonkeyPatch) -> None:
        patch.setattr(os, "open", self.open)
        patch.setattr(os, "fstat", self.fstat)
        patch.setattr(os, "stat", self.named)
        patch.setattr(os, "lstat", self.lstat)
        patch.setattr(os, "read", self.read)
        patch.setattr(os, "close", self.close)
        patch.setattr(state, "_native_proc", self.native)

    def boot(self, monkeypatch: pytest.MonkeyPatch) -> str:
        with monkeypatch.context() as patch:
            self.install(patch)
            root = self.open("/proc", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
            try:
                return state._boot_identity(root)
            finally:
                self.close(root)

    def retired(self) -> None:
        assert len(self.closed) == len(set(self.closed))
        assert set(self.closed) == set(self.opened)
        for descriptor in self.opened:
            with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]") as caught:
                self._fstat(descriptor)
            assert caught.value.errno == errno.EBADF


def test_actual_native_public_boot_is_not_root_or_import_authority() -> None:
    descriptor = os.open("/proc", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        observed = state._boot_identity(descriptor)
        assert (
            observed == Path("/proc/sys/kernel/random/boot_id").read_bytes().decode("ascii").strip()
        )
        assert os.fstat(descriptor).st_ino == Path("/proc").stat().st_ino
    finally:
        os.close(descriptor)


@pytest.mark.parametrize("mapped_uid", [0, 65534])
def test_observed_public_owner_mapping_is_not_a_fixed_root_uid(
    monkeypatch: pytest.MonkeyPatch, mapped_uid: int
) -> None:
    data = ProcData(mapped_uid=mapped_uid)
    assert (
        data.boot(monkeypatch)
        == Path("/proc/sys/kernel/random/boot_id").read_bytes().decode("ascii").strip()
    )
    assert len(data.opened) == 5
    assert set(data.observed) == set(data.opened)
    data.retired()


@pytest.mark.parametrize("name", ["/proc", "sys", "kernel", "random", "boot_id"])
def test_replaced_public_name_refuses_and_retires_descriptors(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    data = ProcData()
    data.named_replacement = name
    with pytest.raises(state.ImportControlError, match="changed"):
        data.boot(monkeypatch)
    assert name in data.opened.values()
    data.retired()


@pytest.mark.parametrize("name", ["/proc", "sys", "kernel", "random", "boot_id"])
def test_observed_public_owner_cannot_change_during_capture(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    data = ProcData()
    data.owner_change = name
    with pytest.raises(state.ImportControlError, match="changed"):
        data.boot(monkeypatch)
    assert "boot_id" in data.opened.values()
    assert data.fstat_calls[name] >= 2
    data.retired()


@pytest.mark.parametrize("name", ["/proc", "sys", "kernel", "random", "boot_id"])
def test_writable_or_wrong_public_mode_refuses(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    data = ProcData()
    data.bad_mode = name
    with pytest.raises(state.ImportControlError, match="refused"):
        data.boot(monkeypatch)
    assert name in data.opened.values()
    data.retired()


@pytest.mark.parametrize("count", [0, 2])
def test_boot_file_requires_single_native_link(monkeypatch: pytest.MonkeyPatch, count: int) -> None:
    data = ProcData()
    data.boot_links = count
    with pytest.raises(state.ImportControlError, match="boot file refused"):
        data.boot(monkeypatch)
    assert "boot_id" in data.opened.values()
    data.retired()


@pytest.mark.parametrize("raw", [b"", b"0" * 36 + b"\n", b"{}", b"x" * 129])
def test_boot_uuid_requires_exact_bounded_canonical_kernel_value(
    monkeypatch: pytest.MonkeyPatch, raw: bytes
) -> None:
    data = ProcData()
    data.bad_data = raw
    with pytest.raises(state.ImportControlError, match="boot identity refused"):
        data.boot(monkeypatch)
    assert any(data.opened[descriptor] == "boot_id" for descriptor in data.reads)
    data.retired()


def test_foreign_filesystem_never_becomes_mapped_kernel_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = ProcData()
    data.bad_filesystem = True
    with pytest.raises(state.ImportControlError, match="foreign filesystem refused"):
        data.boot(monkeypatch)
    assert any(data.opened[descriptor] == "boot_id" for descriptor in data.observed)
    data.retired()


def test_close_uncertainty_attempts_all_fds_and_never_returns_boot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = ProcData()
    data.close_failure = True
    with pytest.raises(state.ImportControlError, match="cleanup unconfirmed"):
        data.boot(monkeypatch)
    assert len(data.opened) == 5
    data.retired()


def test_public_mapping_never_relaxes_actual_private_root_process_custody(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = ProcData()
    data.private_uid = 123
    with monkeypatch.context() as patch:
        data.install(patch)
        with pytest.raises(state.ImportControlError, match="own process refused"):
            state._stamp(os.getpid(), state.ROOT_UID)
    assert str(os.getpid()) in data.opened.values()
    data.retired()
