"""Original RouterLock recovery stays busy until the original namespace is gone."""

import errno
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from scripts import linux_gate as gate
from scripts import linux_si9_root_control as control


@pytest.mark.parametrize("case", ["present", "absent"])
def test_recovery_lock_record_retains_busy_until_original_scope_is_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """The actual flock and lock record survive a prior recovery-owner crash."""
    run = gate._P6_RETAINED_ENGINE_RUN
    protected = tmp_path / "owned-original"
    protected.mkdir()
    record = {"run": run, "pid": 2**22, "recovery": "p6-engine-vfs-original.v1"}
    lock_path = tmp_path / gate.ROUTER_LOCK_NAME
    lock_path.write_text(json.dumps(record), encoding="ascii")
    original_bytes = lock_path.read_bytes()

    class Scope:
        def __init__(self, selected: str) -> None:
            assert selected == run
            self.directory = (
                os.open(protected, os.O_RDONLY | os.O_DIRECTORY) if case == "present" else None
            )

        def verify(self) -> None:
            if self.directory is not None:
                os.fstat(self.directory)

        def close(self) -> None:
            if self.directory is not None:
                os.close(self.directory)
                self.directory = None

    monkeypatch.setattr(gate, "_RootRoleScope", Scope)
    if case == "present":
        try:
            unexpected = gate.RouterLock.acquire(tmp_path, "another-run")
        except gate.RouterBusyError:
            pass
        else:
            try:
                pytest.fail("retained recovery scope admitted a competing job")
            finally:
                unexpected.release()
        assert lock_path.read_bytes() == original_bytes
    else:
        lock = gate.RouterLock.acquire(tmp_path, "another-run")
        lock.release()
        assert lock_path.read_bytes() == b""


@pytest.mark.parametrize("case", ["empty", "populated", "nested", "wrong-docker", "group-debt"])
def test_recovery_retires_only_the_actual_empty_owned_cgroups(  # noqa: C901, PLR0915 -- One actual FD and filesystem lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    run = gate._P6_RETAINED_ENGINE_RUN
    base = tmp_path / "original-scope"
    base.mkdir(mode=0o700)
    marker = base / "uncertainty.json"
    marker.write_bytes(b"original uncertainty")
    parent = tmp_path / "delegated"
    group = parent / ("p6-engine-" + run[-32:])
    docker = group / "docker"
    docker.mkdir(parents=True, mode=0o755)
    group.chmod(0o700)
    if case == "nested":
        (docker / "nested.scope").mkdir()
    parent_info = parent.stat()
    parent_id = [parent_info.st_dev, parent_info.st_ino, parent_info.st_mode, 0, 0]
    owner = {
        "format": "p6.engine-cgroup-owner.v2",
        "run": run,
        "name": group.name,
        "parent": parent_id,
        "parent_components": [],
        "group": [15, 419, 16832, 0, 0],
    }
    intent = {
        "format": "p6.engine-cgroup-intent.v2",
        "run": run,
        "name": group.name,
        "parent": parent_id,
        "parent_components": [],
    }
    for filename, record in (
        ("p6-engine-cgroup-owner.json", owner),
        ("p6-engine-cgroup-intent.json", intent),
    ):
        path = base / filename
        path.write_text(json.dumps(record, sort_keys=True, separators=(",", ":")), encoding="ascii")
        path.chmod(0o444)
    scope_fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
    timer = control._role_containment_timer()
    group_real = (group.stat().st_dev, group.stat().st_ino)
    docker_real = (docker.stat().st_dev, docker.stat().st_ino)
    real_open, real_fstat, real_stat, real_rmdir = os.open, os.fstat, os.stat, os.rmdir
    current_kernel: dict[tuple[int, str], int] = {}
    debt = [case == "group-debt"]

    def adapted(info: os.stat_result) -> Any:
        fields = (
            "st_dev",
            "st_ino",
            "st_mode",
            "st_nlink",
            "st_size",
            "st_mtime_ns",
            "st_ctime_ns",
        )
        value = SimpleNamespace(
            **{name: getattr(info, name) for name in fields}, st_uid=0, st_gid=0
        )
        actual = (info.st_dev, info.st_ino)
        if actual == group_real:
            value.st_dev, value.st_ino, value.st_mode = 15, 419, 16832
        elif actual == docker_real:
            value.st_dev, value.st_ino, value.st_mode = (
                15,
                432 if case == "wrong-docker" else 431,
                16877,
            )
        return value

    def opened(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        if path == "/sys/fs/cgroup":
            return real_open(parent, flags)
        if path in {"cgroup.procs", "cgroup.events"} and "dir_fd" in kwargs:
            fd = os.memfd_create("cgroup-control", os.MFD_CLOEXEC)
            data = b"12\n" if case == "populated" and path == "cgroup.procs" else b""
            if path == "cgroup.events":
                data = b"populated 0\nfrozen 0\n"
            os.write(fd, data)
            os.lseek(fd, 0, os.SEEK_SET)
            current_kernel[(kwargs["dir_fd"], path)] = fd
            return fd
        return real_open(path, flags, *args, **kwargs)

    def fstated(fd: int) -> Any:
        return adapted(real_fstat(fd))

    def stated(path: Any, *args: Any, **kwargs: Any) -> Any:
        key = (kwargs.get("dir_fd"), path)
        if key in current_kernel:
            return adapted(real_fstat(current_kernel[key]))
        return adapted(real_stat(path, *args, **kwargs))

    def removed(path: Any, *args: Any, **kwargs: Any) -> None:
        if debt[0] and path == group.name:
            debt[0] = False
            raise OSError(errno.EBUSY, "fixture cgroup retirement debt")
        real_rmdir(path, *args, **kwargs)

    class Scope:
        directory = scope_fd
        run = gate._P6_RETAINED_ENGINE_RUN

        def verify(self) -> None:
            os.fstat(self.directory)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "open", opened)
            patch.setattr(os, "fstat", fstated)
            patch.setattr(os, "stat", stated)
            patch.setattr(os, "rmdir", removed)
            if case == "empty":
                gate._p6_recover_original_cgroup(Scope(), timer)  # type: ignore[arg-type]
            else:
                with pytest.raises((gate.InfraError, OSError)):
                    gate._p6_recover_original_cgroup(Scope(), timer)  # type: ignore[arg-type]
                if case == "group-debt":
                    assert group.is_dir()
                    assert not docker.exists()
                    gate._p6_recover_original_cgroup(Scope(), timer)  # type: ignore[arg-type]
        if case == "empty":
            assert not group.exists()
        elif case == "group-debt":
            assert not group.exists()
            assert not docker.exists()
        else:
            assert docker.is_dir()
        assert marker.read_bytes() == b"original uncertainty"
    finally:
        os.close(timer)
        os.close(scope_fd)


@pytest.mark.parametrize("case", ["empty", "nonempty", "mounted", "changed"])
def test_recovery_retires_only_an_empty_unmounted_owned_mountpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    base = tmp_path / "original-scope"
    base.mkdir(mode=0o700)
    mountpoint = base / "p6-engine-prerequisite-mount"
    mountpoint.mkdir(mode=0o700)
    marker = base / "uncertainty.json"
    marker.write_bytes(b"original uncertainty")
    if case == "nonempty":
        (mountpoint / "keep").write_bytes(b"owned data")
    target = f"{gate.ROOT_ROLE_RUNS}/{gate._P6_RETAINED_ENGINE_RUN}/{mountpoint.name}"
    line = f"20 10 0:1 / {target if case == 'mounted' else '/other'} rw - tmpfs tmpfs rw\n"
    scope_fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
    timer = control._role_containment_timer()
    real_fstat, real_stat, real_path_open = os.fstat, os.stat, Path.open

    def adapted(info: os.stat_result, *, changed: bool = False) -> Any:
        fields = (
            "st_dev",
            "st_ino",
            "st_mode",
            "st_nlink",
            "st_size",
            "st_mtime_ns",
            "st_ctime_ns",
        )
        value = SimpleNamespace(
            **{name: getattr(info, name) for name in fields}, st_uid=0, st_gid=0
        )
        if changed:
            value.st_ino += 1
        return value

    def fstated(fd: int) -> Any:
        return adapted(real_fstat(fd))

    def stated(path: Any, *args: Any, **kwargs: Any) -> Any:
        return adapted(
            real_stat(path, *args, **kwargs),
            changed=case == "changed" and path == mountpoint.name,
        )

    def proc_open(path: Path, *args: Any, **kwargs: Any) -> Any:
        if str(path) == "/proc/self/mountinfo":
            return io.BytesIO(line.encode("ascii"))
        return real_path_open(path, *args, **kwargs)

    class Scope:
        directory = scope_fd
        run = gate._P6_RETAINED_ENGINE_RUN

        def verify(self) -> None:
            os.fstat(self.directory)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "fstat", fstated)
            patch.setattr(os, "stat", stated)
            patch.setattr(Path, "open", proc_open)
            if case == "empty":
                gate._p6_recover_original_mountpoint(Scope(), timer)  # type: ignore[arg-type]
            else:
                with pytest.raises(gate.InfraError):
                    gate._p6_recover_original_mountpoint(Scope(), timer)  # type: ignore[arg-type]
        assert mountpoint.exists() is (case != "empty")
        assert marker.read_bytes() == b"original uncertainty"
    finally:
        os.close(timer)
        os.close(scope_fd)
