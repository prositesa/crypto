"""The private engine cgroup exposes only its already owned subtree."""

from __future__ import annotations

import ctypes
import errno
import io
import os
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from scripts import linux_p6_engine_probe as probe

if TYPE_CHECKING:
    from collections.abc import Callable


@pytest.mark.parametrize("case", ["owned", "sibling", "wrongfs", "nonroot", "flags", "reopen"])
def test_engine_binds_owned_subtree_when_fresh_cgroup_mount_is_busy(  # noqa: C901, PLR0915 -- Exercise the full child transaction.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """Run the real child sequence with test-only namespace/mount seams."""
    group = tmp_path / "owned"
    group.mkdir()
    (group / "cgroup.procs").write_bytes(b"")
    sibling = tmp_path / "sibling"
    sibling.mkdir()
    (sibling / "sentinel").write_bytes(b"untouched")
    owned_fd = os.open(group, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    sibling_fd = os.open(sibling, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    mountpoint = tmp_path / "private"
    mountpoint.mkdir()
    info = mountpoint.stat()
    states = {probe._NEWNS: 0, probe._NEWNET: 0, probe._NEWCGROUP: 0}
    calls: list[tuple[str, tuple[object, ...]]] = []
    membership_reads = 0
    original_stat, original_open, path_open = Path.stat, os.open, Path.open
    original_fstatvfs = os.fstatvfs

    class Function:
        argtypes: object = None
        restype: object = None

        def __init__(self, operation: Callable[..., int] | None = None) -> None:
            self.operation = operation

        def __call__(self, *args: Any) -> int:
            return 0 if self.operation is None else self.operation(*args)

    def fstatfs(_fd: int, target: Any) -> int:
        ctypes.cast(target, ctypes.POINTER(ctypes.c_long))[0] = (
            0 if case == "wrongfs" else 0x63677270
        )
        return 0

    libc = SimpleNamespace(
        unshare=Function(), mount=Function(), umount2=Function(), fstatfs=Function(fstatfs)
    )

    def fake_stat(path: Path, *args: Any, **kwargs: Any) -> Any:
        names = {
            "/proc/self/ns/mnt": probe._NEWNS,
            "/proc/self/ns/net": probe._NEWNET,
            "/proc/self/ns/cgroup": probe._NEWCGROUP,
        }
        if str(path) in names:
            return SimpleNamespace(st_dev=7, st_ino=states[names[str(path)]] + 1)
        return original_stat(path, *args, **kwargs)

    def fake_open(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        if path == "/sys/fs/cgroup":
            return os.dup(sibling_fd if case == "sibling" else owned_fd)
        return original_open(path, flags, *args, **kwargs)

    def fake_path_open(path: Path, *args: Any, **kwargs: Any) -> Any:
        nonlocal membership_reads
        if str(path) == "/proc/self/cgroup":
            membership_reads += 1
            if case == "nonroot" and membership_reads > 1:
                return io.BytesIO(b"0::/other\n")
            return io.BytesIO(b"0::/\n")
        return path_open(path, *args, **kwargs)

    def fake_fstatvfs(fd: int) -> Any:
        if os.fstat(fd).st_ino == group.stat().st_ino:
            flags = os.ST_NOSUID | os.ST_NODEV | os.ST_NOEXEC
            return SimpleNamespace(f_flag=0 if case == "flags" else flags)
        return original_fstatvfs(fd)

    def syscall(_libc: Any, name: str, *args: object) -> None:
        calls.append((name, args))
        if name == "unshare":
            states[int(args[0])] += 1  # type: ignore[call-overload]
        if (
            case == "reopen"
            and name == "mount"
            and args[0] == os.fsencode(f"/proc/self/fd/{owned_fd}")
        ):
            raise OSError(errno.EINVAL, "inherited pre-namespace mount view")
        if name == "mount" and args[0] == b"cgroup2":
            raise OSError(errno.EBUSY, "synthetic fresh cgroup mount")

    def stop_after_verified(_control: Any) -> Any:
        raise probe.ProbeError("fixture stopped after private cgroup verification")

    monkeypatch.setattr(Path, "stat", fake_stat)
    monkeypatch.setattr(Path, "open", fake_path_open)
    monkeypatch.setattr(os, "open", fake_open)
    monkeypatch.setattr(os, "fstatvfs", fake_fstatvfs)
    monkeypatch.setattr(ctypes, "CDLL", lambda *_args, **_kwargs: libc)
    monkeypatch.setattr(probe, "_syscall", syscall)
    monkeypatch.setattr(probe, "_egress", lambda: {"state": "RESPONSE", "http_status": 200})
    monkeypatch.setattr(probe, "_cgroup", lambda: {"state": "PRESENT", "controllers": []})
    monkeypatch.setattr(probe, "_load_artifacts", stop_after_verified)
    try:
        result = probe.child(
            ModuleType("control"), 1, mountpoint, (info.st_dev, info.st_ino), -1, -1, owned_fd
        )
        if case in {"owned", "reopen"}:
            assert result.get("private_cgroup") == "CREATED", result.get("failure")
            assert (
                result["failure"]["message"] == "fixture stopped after private cgroup verification"
            )
        else:
            assert "private_cgroup" not in result
            assert result["failure"]["type"] == "ProbeError"
            expected = {
                "sibling": "private cgroup bind identity differs from owned group",
                "wrongfs": "private cgroup bind filesystem differs from cgroup2",
                "nonroot": "private cgroup root unavailable",
                "flags": "private cgroup bind mount flags unavailable",
            }
            assert result["failure"]["message"] == expected[case]
        assert result["engine"] == "NOT_ATTEMPTED"
        assert result["namespace_cleanup"] == "PENDING_OWNED_DESCENDANT_RETIREMENT"
        source = os.fsencode(f"/proc/self/fd/{owned_fd}")
        assert ("mount", (source, b"/sys/fs/cgroup", None, probe._MS_BIND, None)) in calls
        assert not any(name == "mount" and args[0] == b"cgroup2" for name, args in calls)
        assert (sibling / "sentinel").read_bytes() == b"untouched"
    finally:
        os.close(sibling_fd)
        os.close(owned_fd)
