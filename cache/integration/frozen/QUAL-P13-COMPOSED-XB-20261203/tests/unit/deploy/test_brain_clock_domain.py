# Standalone deploy tests; this directory is an existing namespace, not a package.
# ruff: noqa: INP001
"""Actual libc/openat2 controls and pure IMAGE/Core guard parity.

These tests never mount, create namespaces, invoke a process/provider or accept
synthetic DATA as a native unsupported-kernel proof. Native calls use real files.
"""

from __future__ import annotations

import ast
import ctypes
import errno
import inspect
import os
import sys
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path
    from types import ModuleType

import pytest
from deploy.router import brain_startup_coordinator as image

from trader.sys.service import brain_installation as core

OWNERS = [core, image]


@pytest.mark.parametrize("module", OWNERS, ids=["core", "image"])
def test_actual_native_fstatfs_distinguishes_proc_from_ordinary_fixture_filesystem(
    module: ModuleType, tmp_path: Path
) -> None:
    assert sys.platform == "linux"
    fs_type, _open_at = module._clock_native()
    proc = os.open("/proc", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    ordinary = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        assert fs_type(proc) == 0x9FA0
        assert fs_type(ordinary) != 0x9FA0
    finally:
        os.close(ordinary)
        os.close(proc)


@pytest.mark.parametrize("module", OWNERS, ids=["core", "image"])
def test_actual_native_openat2_reads_owned_file_but_refuses_escape_and_symlink(
    module: ModuleType, tmp_path: Path
) -> None:
    assert sys.platform == "linux"
    _fs_type, open_at = module._clock_native()
    directory = tmp_path / "held"
    directory.mkdir()
    (directory / "owned").write_bytes(b"owned DATA")
    (tmp_path / "outside").write_bytes(b"outside DATA")
    (directory / "linked").symlink_to(directory / "owned")
    parent = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        descriptor = open_at(parent, "owned", os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
        try:
            assert os.read(descriptor, 64) == b"owned DATA"
        finally:
            os.close(descriptor)
        with pytest.raises(OSError, match="native proc path unavailable") as escaped:
            open_at(parent, "../outside", os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
        assert escaped.value.errno == errno.EXDEV
        with pytest.raises(OSError, match="native proc path unavailable") as linked:
            open_at(parent, "linked", os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
        assert linked.value.errno == errno.ELOOP
    finally:
        os.close(parent)


@pytest.mark.parametrize("module", OWNERS, ids=["core", "image"])
def test_synthetic_proc_tree_cannot_be_accepted_even_when_all_time_entries_absent(
    module: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert sys.platform == "linux"
    pid = os.getpid()
    process = tmp_path / str(pid)
    (process / "ns").mkdir(parents=True)
    (tmp_path / "self").symlink_to(str(pid))
    (process / "status").write_text(f"Pid:\t{pid}\nTgid:\t{pid}\n", encoding="utf-8")
    (process / "ns/mnt").symlink_to("mnt:[123]")
    (process / "ns/user").symlink_to("user:[456]")
    (process / "mountinfo").write_text("1 0 0:5 / /proc rw - proc proc rw\n", encoding="utf-8")
    monkeypatch.setattr(module, "_CLOCK_PROC", tmp_path)
    with pytest.raises((core.InstallationUnavailableError, image.InstallationHeldError)):
        module._time_namespace()


@pytest.mark.parametrize("module", OWNERS, ids=["core", "image"])
@pytest.mark.parametrize("machine", ["armv7l", "riscv64", "s390x"])
def test_unknown_abi_refuses_before_loading_libc(
    module: ModuleType, machine: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_library(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("unknown ABI must refuse before any libc load")

    monkeypatch.setattr(os, "uname", lambda: os.uname_result(("Linux", "fixture", "", "", machine)))
    monkeypatch.setattr(ctypes, "CDLL", no_library)
    with pytest.raises(module._ClockDomainError):
        module._clock_native()


@pytest.mark.parametrize("module", OWNERS, ids=["core", "image"])
@pytest.mark.parametrize(
    "fault",
    [
        PermissionError(errno.EPERM, "synthetic denial"),
        OSError(errno.ENOSYS, "synthetic unavailable syscall"),
        ImportError("synthetic missing native backend"),
        AttributeError("synthetic missing native symbol"),
    ],
)
def test_unavailable_native_backend_or_syscall_is_held_and_never_global(
    module: ModuleType, fault: Exception, monkeypatch: pytest.MonkeyPatch
) -> None:
    def denied() -> object:
        raise fault

    monkeypatch.setattr(module, "_clock_native", denied)
    with pytest.raises((core.InstallationUnavailableError, image.InstallationHeldError)):
        module._time_namespace()


@pytest.mark.parametrize("module", OWNERS, ids=["core", "image"])
def test_changed_local_context_after_actual_native_reads_is_held(
    module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative fault injection after genuine proc reads; no namespace change is claimed."""
    native_context = module._clock_context
    seen: list[tuple[object, ...]] = []

    def changes(descriptors: tuple[int, int, int], pid: int, native: object) -> tuple[object, ...]:
        context: tuple[object, ...] = tuple(native_context(descriptors, pid, native))
        seen.append(context)
        return context if len(seen) == 1 else (*context, "synthetic changed context")

    monkeypatch.setattr(module, "_clock_context", changes)
    with pytest.raises((core.InstallationUnavailableError, image.InstallationHeldError)):
        module._time_namespace()
    assert len(seen) == 2


def test_image_projection_syntax_allows_only_exact_explicit_global_literal() -> None:
    # Closed projection DATA only; no protected publisher or approval is exercised.
    assert image._TIME_NAMESPACE.fullmatch("kernel-global") is not None
    assert image._TIME_NAMESPACE.fullmatch("time:[123]") is not None
    for refused in (
        "GLOBAL",
        "kernel-global ",
        "kernel-global\n",
        "kernel-global:boot",
        "time:[0]",
    ):
        assert image._TIME_NAMESPACE.fullmatch(refused) is None


def test_mirrored_guard_functions_have_exact_ast_but_still_need_actual_kernel_control() -> None:
    names = sorted(
        name for name in vars(core) if name.startswith("_clock_") and callable(vars(core)[name])
    )
    assert names
    assert names == sorted(
        name for name in vars(image) if name.startswith("_clock_") and callable(vars(image)[name])
    )
    for name in names:
        left = inspect.getsource(cast("Callable[..., object]", vars(core)[name]))
        right = inspect.getsource(cast("Callable[..., object]", vars(image)[name]))
        assert ast.dump(ast.parse(left), include_attributes=False) == ast.dump(
            ast.parse(right), include_attributes=False
        )
