"""Real proc/FD observations; injected negative bytes and leaf paths are DATA.

No fake UID/stat metadata, native Root/authentication or deployment proof. The
positive path uses the fixed production reader unchanged and no monkeypatch.
"""

from __future__ import annotations

import errno
import os
import re
import sys
from pathlib import Path

import pytest

from trader.sys.service import kernel_boot as boot
from trader_domain.exec_journal import SinkFailureError


def descriptors() -> set[str]:
    return set(os.listdir("/proc/self/fd"))  # noqa: PTH208 -- Native FD census.


def test_actual_fixed_kernel_identity_and_repeated_fd_lifetime() -> None:
    expected = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="utf-8").strip()
    before = descriptors()
    for _ in range(8):
        value = boot.kernel_boot_id()
        assert value == expected
        assert re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", value)
    assert descriptors() == before


@pytest.mark.parametrize("component", ["/", "proc", "sys", "kernel", "random", "boot_id"])
def test_open_failure_closes_every_owned_descriptor(
    component: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_open = os.open
    opened: list[int] = []
    before = descriptors()

    def fail_open(path: str, flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        if path == component:
            raise OSError("injected open failure DATA")
        fd = real_open(path, flags, mode, dir_fd=dir_fd)
        opened.append(fd)
        return fd

    monkeypatch.setattr(os, "open", fail_open)
    with pytest.raises(OSError, match="injected open failure DATA"):
        boot.kernel_boot_id()
    assert descriptors() == before
    for fd in opened:
        with pytest.raises(OSError) as caught:  # noqa: PT011 -- Exact native EBADF below.
            os.fstat(fd)
        assert caught.value.errno == errno.EBADF


@pytest.mark.parametrize("mutation", ["short", "malformed", "extra"])
def test_real_proc_read_with_negative_data_bytes_refused_and_closed(
    mutation: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_read = os.read
    observed: list[tuple[int, bytes]] = []
    before = descriptors()

    def read(fd: int, count: int) -> bytes:
        actual = real_read(fd, count)
        observed.append((count, actual))
        if mutation == "short":
            return actual[:-1]
        if mutation == "malformed":
            return b"!" + actual[1:]
        return actual + b"!"

    monkeypatch.setattr(os, "read", read)
    with pytest.raises(SinkFailureError, match="SAFETY_BOOT_CUSTODY"):
        boot.kernel_boot_id()
    assert len(observed) == 1
    assert observed[0][0] == 38
    assert len(observed[0][1]) == 37
    assert descriptors() == before


@pytest.mark.parametrize("damage", ["mode", "hardlink", "symlink", "directory"])
def test_actual_unsafe_leaf_data_custody_is_refused_without_fd_leak(
    tmp_path: Path, damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    leaf = tmp_path / "leaf"
    leaf.write_bytes(b"550e8400-e29b-41d4-a716-446655440000\n")
    leaf.chmod(0o600)
    if damage == "hardlink":
        os.link(leaf, tmp_path / "alias")
    elif damage == "symlink":
        alias = tmp_path / "alias"
        alias.symlink_to(leaf)
        leaf = alias
    elif damage == "directory":
        leaf = tmp_path
    real_open = os.open
    before = descriptors()

    def open_leaf(path: str, flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        if path == "boot_id":
            return real_open(leaf, flags, mode)
        return real_open(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(os, "open", open_leaf)
    with pytest.raises((SinkFailureError, OSError)):
        boot.kernel_boot_id()
    assert descriptors() == before
    assert leaf.exists()


def test_read_failure_closes_held_leaf_and_walk_fds(monkeypatch: pytest.MonkeyPatch) -> None:
    before = descriptors()

    def read(_fd: int, _count: int) -> bytes:
        raise OSError("injected read failure DATA")

    monkeypatch.setattr(os, "read", read)
    with pytest.raises(OSError, match="injected read failure DATA"):
        boot.kernel_boot_id()
    assert descriptors() == before


def test_non_linux_is_closed_before_any_owned_open(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "negative-DATA-platform")
    before = descriptors()
    with pytest.raises(SinkFailureError, match="SAFETY_LINUX_REQUIRED"):
        boot.kernel_boot_id()
    assert descriptors() == before


def test_actual_target_kernel_walk_has_native_procfs_custody() -> None:
    paths = ("/proc", "/proc/sys", "/proc/sys/kernel", "/proc/sys/kernel/random")
    observed = [(name, Path(name).stat().st_uid, oct(Path(name).stat().st_mode)) for name in paths]
    assert len({uid for _, uid, _ in observed}) == 1, observed
    assert all(int(mode, 8) & 0o022 == 0 for _, _, mode in observed), observed
    for name in paths:
        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW)
        try:
            boot._require_procfs(fd)
        finally:
            os.close(fd)


def test_native_regular_file_cannot_supply_procfs_custody(tmp_path: Path) -> None:
    path = tmp_path / "not-kernel-data"
    path.write_bytes(b"550e8400-e29b-41d4-a716-446655440000\n")
    fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        with pytest.raises(SinkFailureError, match="SAFETY_NATIVE_PROCFS_REQUIRED"):
            boot._require_procfs(fd)
        assert os.fstat(fd).st_size == 37  # Caller still owns this descriptor.
    finally:
        os.close(fd)


def test_closed_native_descriptor_cannot_supply_procfs_custody() -> None:
    fd = os.open("/proc", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW)
    os.close(fd)
    with pytest.raises(SinkFailureError, match="SAFETY_NATIVE_PROCFS_REQUIRED"):
        boot._require_procfs(fd)
