"""The private engine cgroup exposes only its already owned subtree."""

from __future__ import annotations

import ctypes
import errno
import io
import json
import os
import socket
import tempfile
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from scripts import linux_p6_engine_probe as probe

if TYPE_CHECKING:
    from collections.abc import Callable


@pytest.mark.parametrize(
    "case",
    [
        "owned",
        "sibling",
        "wrongfs",
        "nonroot",
        "flags",
        "reopen",
        "parent_changed",
        "group_changed",
        "reopenwrongfs",
        "socket",
        "vfs_config",
        "runtime_exists",
        "runtime_mode",
    ],
)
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
    mountpoint = tmp_path / ("private-" + "x" * 100 if case == "socket" else "private")
    mountpoint.mkdir()
    info = mountpoint.stat()
    states = {probe._NEWNS: 0, probe._NEWNET: 0, probe._NEWCGROUP: 0}
    calls: list[tuple[str, tuple[object, ...]]] = []
    membership_reads = 0
    original_stat, original_open, path_open = Path.stat, os.open, Path.open
    original_mkdir = Path.mkdir
    socket_home = tempfile.TemporaryDirectory(prefix="p6sock-")
    daemon_arguments: list[tuple[str, ...]] = []
    daemon_configs: list[object] = []
    original_fstat, original_os_stat, original_lstat = os.fstat, os.stat, os.lstat
    root_opens = 0
    filesystem_checks = 0
    bound_identities: list[tuple[int, int]] = []
    parent_info = tmp_path.stat()
    parent_identity = (parent_info.st_dev, parent_info.st_ino, parent_info.st_mode, 0, 0)
    original_fstatvfs = os.fstatvfs

    class Function:
        argtypes: object = None
        restype: object = None

        def __init__(self, operation: Callable[..., int] | None = None) -> None:
            self.operation = operation

        def __call__(self, *args: Any) -> int:
            return 0 if self.operation is None else self.operation(*args)

    def fstatfs(_fd: int, target: Any) -> int:
        nonlocal filesystem_checks
        filesystem_checks += 1
        ctypes.cast(target, ctypes.POINTER(ctypes.c_long))[0] = (
            0
            if (case == "wrongfs" and filesystem_checks == 2)
            or (case == "reopenwrongfs" and filesystem_checks == 1)
            else 0x63677270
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
        if str(path) == "/run/p6-engine":
            return root_owned(original_stat(Path(socket_home.name) / "p6-engine", *args, **kwargs))
        return original_stat(path, *args, **kwargs)

    def fake_open(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        nonlocal root_opens
        if path == "/sys/fs/cgroup":
            root_opens += 1
            assert states[probe._NEWNS] == 1
            if root_opens == 1:
                return original_open(tmp_path, flags)
            return os.dup(sibling_fd if case == "sibling" else owned_fd)
        if path == group.name and case == "group_changed":
            return os.dup(sibling_fd)
        return original_open(path, flags, *args, **kwargs)

    def root_owned(info: os.stat_result) -> os.stat_result:
        values = list(info)
        values[4:6] = [0, 0]
        return os.stat_result(values)

    def fake_fstat(fd: int) -> os.stat_result:
        return root_owned(original_fstat(fd))

    def fake_os_stat(path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        info = original_os_stat(path, *args, **kwargs)
        return root_owned(info) if kwargs.get("dir_fd") is not None else info

    def fake_lstat(path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        if os.fspath(path) == "/run/p6-engine":
            return root_owned(original_lstat(Path(socket_home.name) / "p6-engine", *args, **kwargs))
        return original_lstat(path, *args, **kwargs)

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
        if name == "mount" and args[3] == probe._MS_BIND:
            source = args[0]
            assert isinstance(source, bytes)
            fd = int(os.fsdecode(source).rsplit("/", 1)[1])
            info = original_fstat(fd)
            bound_identities.append((info.st_dev, info.st_ino))
        if (
            case == "reopen"
            and name == "mount"
            and args[0] == os.fsencode(f"/proc/self/fd/{owned_fd}")
        ):
            raise OSError(errno.EINVAL, "inherited pre-namespace mount view")
        if name == "mount" and args[0] == b"cgroup2":
            raise OSError(errno.EBUSY, "synthetic fresh cgroup mount")

    def stop_after_verified(_control: Any) -> Any:
        if case in {"socket", "vfs_config", "runtime_exists", "runtime_mode"}:
            return SimpleNamespace(
                unpack_engine=lambda *_args: None, copy_buildx=lambda *_args: None
            )
        raise probe.ProbeError("fixture stopped after private cgroup verification")

    def private_mkdir(path: Path, *args: Any, **kwargs: Any) -> None:
        if str(path) == "/run/p6-engine":
            path = Path(socket_home.name) / "p6-engine"
            if case == "runtime_mode":
                kwargs["mode"] = 0o755
        original_mkdir(path, *args, **kwargs)

    def socket_daemon(_timer: int, _program: Path, arguments: tuple[str, ...], _env: Any) -> Any:
        daemon_arguments.append(arguments)
        if case == "vfs_config":
            config = next(
                arg.removeprefix("--config-file=")
                for arg in arguments
                if arg.startswith("--config-file=")
            )
            daemon_configs.append(json.loads(Path(config).read_text(encoding="utf-8")))
        endpoint = next(
            arg.removeprefix("--host=unix://") for arg in arguments if arg.startswith("--host=")
        )
        target = endpoint
        if endpoint == "/run/p6-engine/engine.sock":
            target = str(Path(socket_home.name) / "p6-engine" / "engine.sock")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(target)
        Path(target).unlink()
        raise probe.ProbeError("actual socket bind completed")

    monkeypatch.setattr(Path, "stat", fake_stat)
    monkeypatch.setattr(Path, "mkdir", private_mkdir)
    monkeypatch.setattr(Path, "open", fake_path_open)
    monkeypatch.setattr(os, "open", fake_open)
    monkeypatch.setattr(os, "fstat", fake_fstat)
    monkeypatch.setattr(os, "stat", fake_os_stat)
    monkeypatch.setattr(os, "lstat", fake_lstat)
    monkeypatch.setattr(os, "fstatvfs", fake_fstatvfs)
    monkeypatch.setattr(ctypes, "CDLL", lambda *_args, **_kwargs: libc)
    monkeypatch.setattr(probe, "_syscall", syscall)
    monkeypatch.setattr(probe, "_egress", lambda: {"state": "RESPONSE", "http_status": 200})
    monkeypatch.setattr(probe, "_cgroup", lambda: {"state": "PRESENT", "controllers": []})
    monkeypatch.setattr(probe, "_load_artifacts", stop_after_verified)
    if case in {"socket", "vfs_config", "runtime_exists", "runtime_mode"}:
        monkeypatch.setattr(probe, "_Daemon", socket_daemon)
    if case == "runtime_exists":
        original_mkdir(Path(socket_home.name) / "p6-engine")
    try:
        control = ModuleType("control")
        control.__dict__["_role_active"] = lambda _timer: None
        if case == "parent_changed":
            parent_identity = (parent_identity[0], parent_identity[1] + 1, *parent_identity[2:])
        result = probe.child(
            control,
            1,
            mountpoint,
            (info.st_dev, info.st_ino),
            -1,
            -1,
            owned_fd,
            ((), group.name, parent_identity),
        )
        if case in {"socket", "vfs_config", "runtime_exists", "runtime_mode"}:
            assert result.get("private_cgroup") == "CREATED", result.get("failure")
            if case in {"socket", "vfs_config"}:
                assert result["failure"]["message"] == "actual socket bind completed"
                assert "--host=unix:///run/p6-engine/engine.sock" in daemon_arguments[0]
                assert "--exec-root=/run/p6-engine/exec" in daemon_arguments[0]
                assert "--pidfile=/run/p6-engine/daemon.pid" in daemon_arguments[0]
                if case == "vfs_config":
                    assert daemon_configs == [
                        {
                            "features": {"containerd-snapshotter": False},
                            "storage-driver": "vfs",
                            "cgroup-parent": "/",
                        }
                    ]
            else:
                assert not daemon_arguments
                expected_type = "FileExistsError" if case == "runtime_exists" else "ProbeError"
                assert result["failure"]["type"] == expected_type
        elif case in {"owned", "reopen"}:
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
                "parent_changed": "reopened cgroup parent identity differs",
                "group_changed": "reopened cgroup identity differs from owned group",
                "reopenwrongfs": "reopened cgroup filesystem differs from cgroup2",
            }
            assert result["failure"]["message"] == expected[case]
        assert result["engine"] == "NOT_ATTEMPTED"
        binds = [args for name, args in calls if name == "mount" and args[3] == probe._MS_BIND]
        if case in {"parent_changed", "group_changed", "reopenwrongfs"}:
            assert not binds
        else:
            assert result["namespace_cleanup"] == "PENDING_OWNED_DESCENDANT_RETIREMENT"
            assert len(binds) == 1
            assert binds[0][0] != os.fsencode(f"/proc/self/fd/{owned_fd}")
            group_info = group.stat()
            assert bound_identities == [(group_info.st_dev, group_info.st_ino)]
        assert not any(name == "mount" and args[0] == b"cgroup2" for name, args in calls)
        assert (sibling / "sentinel").read_bytes() == b"untouched"
    finally:
        os.close(sibling_fd)
        os.close(owned_fd)
        socket_home.cleanup()
