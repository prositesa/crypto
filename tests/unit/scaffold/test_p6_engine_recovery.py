"""Original RouterLock recovery stays busy until the original namespace is gone."""

import ast
import base64
import errno
import fcntl
import gzip
import hashlib
import io
import json
import os
import select
import shlex
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from scripts import linux_gate as gate
from scripts import linux_si9_root_control as control

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS


@pytest.mark.parametrize("case", ["present", "absent"])
def test_recovery_lock_record_retains_busy_until_original_scope_is_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """The actual flock and lock record survive a prior recovery-owner crash."""
    run = gate._P6_RETAINED_ENGINE_RUN
    protected = tmp_path / "owned-original"
    protected.mkdir()
    record = {"run": run, "pid": 2**22}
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


@pytest.mark.parametrize(
    "case", ["admitted", "foreign", "live", "no-marker", "evidence-failure", "held"]
)
def test_recovery_takes_only_the_original_existing_lease_without_rewriting_record(  # noqa: PLR0915 -- One lease owner lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    base = tmp_path / "scope"
    base.mkdir()
    marker = base / gate.ROOT_ROLE_FENCE
    marker.write_text(
        json.dumps(
            {"format": "linux-gate.role-uncertainty.v1", "run": gate._P6_RETAINED_ENGINE_RUN},
            sort_keys=True,
            separators=(",", ":"),
        ),
        encoding="ascii",
    )
    marker.chmod(0o444)
    if case == "no-marker":
        marker.unlink()
    record = {
        "run": "foreign--role-" + "a" * 32 if case == "foreign" else gate._P6_RETAINED_ENGINE_RUN,
        "pid": 2**22,
    }
    lock_path = tmp_path / gate.ROUTER_LOCK_NAME
    lock_path.write_text(json.dumps(record), encoding="ascii")
    original = lock_path.read_bytes()
    actual_fstat, actual_stat = os.fstat, os.stat
    timer = control._role_containment_timer()
    held_fd = -1
    checked: list[int] = []

    def adapted(info: os.stat_result) -> Any:
        names = ("st_dev", "st_ino", "st_mode", "st_nlink", "st_size", "st_mtime_ns", "st_ctime_ns")
        return SimpleNamespace(**{name: getattr(info, name) for name in names}, st_uid=0, st_gid=0)

    class Scope:
        run = gate._P6_RETAINED_ENGINE_RUN

        def __init__(self, selected: str) -> None:
            assert selected == self.run
            self.directory = os.open(base, os.O_RDONLY | os.O_DIRECTORY)

        def verify(self) -> None:
            os.fstat(self.directory)

        def close(self) -> None:
            os.close(self.directory)

    def evidence(scope: object, passed_timer: int) -> None:
        assert isinstance(scope, Scope)
        assert passed_timer == timer
        probe = os.open(lock_path, os.O_RDONLY | os.O_CLOEXEC)
        try:
            with pytest.raises(BlockingIOError):
                fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            os.close(probe)
        checked.append(passed_timer)
        if case == "evidence-failure":
            raise gate.InfraError("fixture original evidence failure")

    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "fstat", lambda fd: adapted(actual_fstat(fd)))
            patch.setattr(
                os,
                "stat",
                lambda path, *args, **kwargs: adapted(actual_stat(path, *args, **kwargs)),
            )
            patch.setattr(gate, "_RootRoleScope", Scope)
            patch.setattr(gate, "_p6_recovery_original_evidence", evidence)
            patch.setattr(gate, "group_alive", lambda _record: case == "live")
            if case == "held":
                held_fd = os.open(lock_path, os.O_RDONLY | os.O_CLOEXEC)
                fcntl.flock(held_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if case == "admitted":
                lease = gate.RouterLock.acquire_p6_original_recovery(tmp_path, timer)
                try:
                    assert checked == [timer]
                    assert lock_path.read_bytes() == original
                    with pytest.raises(gate.RouterBusyError):
                        gate.RouterLock.acquire(tmp_path, "another-run")
                finally:
                    lease.preserve()
                with pytest.raises(gate.RouterBusyError):
                    gate.RouterLock.acquire(tmp_path, "another-run")
            else:
                with pytest.raises((gate.RouterBusyError, gate.InfraError)):
                    gate.RouterLock.acquire_p6_original_recovery(tmp_path, timer)
            assert lock_path.read_bytes() == original
    finally:
        if held_fd >= 0:
            os.close(held_fd)
        os.close(timer)


@pytest.mark.parametrize("case", ["valid", "malformed", "held"])
def test_original_advisory_lock_probe_reads_only_public_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], case: str
) -> None:
    record = {
        "run": gate._P6_RETAINED_ENGINE_RUN,
        "pid": 123,
        "pgid": 123,
        "leader_start": 456,
        "other": "not exported",
    }
    path = tmp_path / "runner.lock"
    path.write_bytes(b"{" if case == "malformed" else json.dumps(record).encode("ascii"))
    original = path.read_bytes()
    source = gate._p6_role_lock_metadata_source()
    program = compile(source, "<original-lock-metadata-probe>", "exec")
    actual_open, actual_stat = os.open, os.stat
    held = -1

    def redirected_open(name: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        if os.fspath(name) == f"{gate.ROUTER_RUNS}/{gate.ROUTER_LOCK_NAME}":
            name = path
        return actual_open(name, flags, *args, **kwargs)

    def redirected_stat(name: Any, *args: Any, **kwargs: Any) -> Any:
        if os.fspath(name) == f"{gate.ROUTER_RUNS}/{gate.ROUTER_LOCK_NAME}":
            name = path
        return actual_stat(name, *args, **kwargs)

    try:
        if case == "held":
            held = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with monkeypatch.context() as patch:
            patch.setattr(os, "open", redirected_open)
            patch.setattr(os, "stat", redirected_stat)
            if case == "malformed":
                with pytest.raises(Exception, match="absent or malformed"):
                    exec(program, {})  # noqa: S102 -- Exact original probe compiled above.
            else:
                exec(program, {})  # noqa: S102 -- Exact original probe compiled above.
        output = capsys.readouterr().out.strip()
        if case == "valid":
            metadata = json.loads(output.removeprefix("ROOT-ROLE-LOCK-METADATA "))
            assert metadata == {key: record[key] for key in ("run", "pid", "pgid", "leader_start")}
        elif case == "held":
            assert output == "ROOT-ROLE-LOCK-BUSY"
        else:
            assert not output
        assert path.read_bytes() == original
    finally:
        if held >= 0:
            os.close(held)


@pytest.mark.parametrize("state", ["BUSY", "ABSENT"])
def test_lock_metadata_transport_preserves_advisory_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, state: str
) -> None:
    target = SimpleNamespace(name="test")

    class Link:
        def __init__(self) -> None:
            self.target = target

        def remote(self, command: str, *, cwd: Path) -> tuple[int, str]:
            assert "ROOT-ROLE-LOCK-METADATA" in command
            assert cwd == tmp_path
            return 0, "ROOT-ROLE-LOCK-" + state + "\n"

    monkeypatch.setattr(gate, "router_target", lambda **_kwargs: target)
    monkeypatch.setattr(gate, "check_target", lambda _link, _cwd: None)
    with pytest.raises(gate.InfraError, match="metadata " + state.lower()):
        gate.observe_p6_original_lock(Link(), cwd=tmp_path)  # type: ignore[arg-type]


def test_lock_metadata_transport_reports_bounded_probe_error_without_raw_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = SimpleNamespace(name="test")

    class Link:
        def __init__(self) -> None:
            self.target = target

        def remote(self, command: str, *, cwd: Path) -> tuple[int, str]:
            assert "ROOT-ROLE-LOCK-METADATA" in command
            assert cwd == tmp_path
            return 3, 'Traceback:\n  File "<string>", line 42\nNameError: withheld detail\n'

    monkeypatch.setattr(gate, "router_target", lambda **_kwargs: target)
    monkeypatch.setattr(gate, "check_target", lambda _link, _cwd: None)
    with pytest.raises(gate.InfraError) as caught:
        gate.observe_p6_original_lock(Link(), cwd=tmp_path)  # type: ignore[arg-type]
    assert str(caught.value) == (
        "P6 router lock metadata probe exit 3; type NameError; source line 42"
    )


@pytest.mark.parametrize("case", ["resource-failure", "census-failure"])
def test_recovery_failure_retains_original_record_and_exclusion(  # noqa: PLR0915 -- One failure/lease lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """Exercise actual lease, marker FD and retirement ordering across a bounded failure."""
    base = tmp_path / "scope"
    base.mkdir()
    marker = base / gate.ROOT_ROLE_FENCE
    raw = json.dumps(
        {"format": "linux-gate.role-uncertainty.v1", "run": gate._P6_RETAINED_ENGINE_RUN},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")
    marker.write_bytes(raw)
    marker.chmod(0o444)
    record = {"run": gate._P6_RETAINED_ENGINE_RUN, "pid": 2**22}
    lock_path = tmp_path / gate.ROUTER_LOCK_NAME
    lock_path.write_text(json.dumps(record), encoding="ascii")
    original = lock_path.read_bytes()
    lock_fd = os.open(lock_path, os.O_RDWR | os.O_CLOEXEC)
    fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    lease = gate.RouterLock(lock_fd)
    timer = control._role_containment_timer()
    real_fstat, real_stat = os.fstat, os.stat
    operations: list[str] = []

    def adapted(info: os.stat_result) -> Any:
        names = ("st_dev", "st_ino", "st_mode", "st_nlink", "st_size", "st_mtime_ns", "st_ctime_ns")
        return SimpleNamespace(**{name: getattr(info, name) for name in names}, st_uid=0, st_gid=0)

    class Scope:
        run = gate._P6_RETAINED_ENGINE_RUN

        def __init__(self, selected: str) -> None:
            assert selected == self.run
            self.directory: int | None = os.open(base, os.O_RDONLY | os.O_DIRECTORY)

        def verify(self) -> None:
            assert self.directory is not None
            os.fstat(self.directory)

        def close(self) -> None:
            if self.directory is not None:
                os.close(self.directory)
                self.directory = None

    def cgroup(_scope: object, _timer: int) -> None:
        operations.append("cgroup")
        if case == "resource-failure":
            raise OSError(errno.EBUSY, "actual owned resource refused")

    def census(_scope: object, _run: str, *, timer: int) -> bytes:
        assert timer >= 0
        operations.append("census")
        raise OSError(errno.EIO, "actual census publication failure")

    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "fstat", lambda fd: adapted(real_fstat(fd)))
            patch.setattr(
                os, "stat", lambda path, *args, **kwargs: adapted(real_stat(path, *args, **kwargs))
            )
            patch.setattr(gate, "_RootRoleScope", Scope)
            patch.setattr(gate, "_p6_recovery_original_evidence", lambda *_args: None)
            patch.setattr(
                gate,
                "owner_record",
                lambda: {"pgid": os.getpid(), "leader_start": gate.process_start(os.getpid())},
            )
            patch.setattr(gate.RouterLock, "acquire_p6_original_recovery", lambda *_args: lease)
            patch.setattr(gate, "_p6_recover_original_cgroup", cgroup)
            patch.setattr(gate, "_p6_recover_original_mountpoint", lambda *_args: None)
            patch.setattr(gate, "_p6_engine_fence_cgroup", lambda *_args: None)
            patch.setattr(gate, "_root_role_capture_census", census)
            with pytest.raises(
                OSError, match=r"actual .* failure|actual owned resource refused"
            ) as caught:
                gate._p6_recover_original(timer)
            assert caught.value.errno == (errno.EBUSY if case == "resource-failure" else errno.EIO)
            assert lock_path.read_bytes() == original
            with pytest.raises(gate.RouterBusyError):
                gate.RouterLock.acquire(tmp_path, "another-run")
        assert marker.exists() is (case == "resource-failure")
        assert operations == (["cgroup"] if case == "resource-failure" else ["cgroup", "census"])
    finally:
        os.close(timer)


def test_original_recovery_program_refuses_foreign_lock_before_resource_access(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The compiled standalone source reaches the real flock and rejects a foreign record."""
    import socket  # noqa: PLC0415 -- This native test controls only its process hostname view.

    path = tmp_path / "runner.lock"
    original = b'{"run":"foreign--role-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","pid":1}'
    path.write_bytes(original)
    actual_open = os.open

    def opened(name: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        if os.fspath(name) == f"{gate.ROUTER_RUNS}/{gate.ROUTER_LOCK_NAME}":
            name = path
        return actual_open(name, flags, *args, **kwargs)

    source = gate._p6_original_recovery_program()
    program = compile(source, "<actual-original-recovery>", "exec")
    with monkeypatch.context() as patch:
        patch.setattr(os, "getresuid", lambda: (0, 0, 0))
        patch.setattr(os, "getresgid", lambda: (0, 0, 0))
        patch.setattr(os, "getpgrp", os.getpid)
        patch.setattr(os, "getsid", lambda _pid: os.getpid())
        patch.setattr(socket, "gethostname", lambda: "trader-test")
        patch.setattr(os, "open", opened)
        with pytest.raises(Exception, match="another router test run holds the lock") as caught:
            exec(program, {})  # noqa: S102 -- The compiled fixed recovery program.
    assert type(caught.value).__name__ == "RouterBusyError"
    assert "P6-ORIGINAL-RECOVERY-ERROR" in capsys.readouterr().out
    assert path.read_bytes() == original


@pytest.mark.parametrize(
    "case", ["empty", "populated", "nested", "wrong-docker", "group-debt", "deadline"]
)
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
    if case == "deadline":
        os.timerfd_settime_ns(timer, initial=1, interval=0)
        assert select.select([timer], [], [], FUNCTIONAL_JOURNAL_WAIT_MS / 1000)[0] == [timer]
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


@pytest.mark.parametrize(
    "case", ["retired", "live", "boot-changed", "namespace-changed", "partial-changed"]
)
def test_recovery_binds_actual_bootstrap_retirement_and_original_partial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    base = tmp_path / "original-scope"
    base.mkdir(mode=0o700)
    info = base.stat()
    namespace = gate._root_role_native_namespaces()
    child = subprocess.Popen(
        [sys.executable, "-I", "-c", "import sys; sys.stdin.read(1)"],
        stdin=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        start = gate.process_start(child.pid)
        assert start is not None
        assert os.getpgid(child.pid) == child.pid
        assert os.getsid(child.pid) == child.pid
        boot = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
        owner = {
            "format": "linux-gate.role-bootstrap-owner.v1",
            "run": gate._P6_RETAINED_ENGINE_RUN,
            "dev": info.st_dev,
            "ino": info.st_ino,
            "pid": child.pid,
            "pgid": child.pid,
            "session": child.pid,
            "start_ticks": start,
            "boot_id": "different" if case == "boot-changed" else boot,
            "namespaces": {} if case == "namespace-changed" else namespace,
        }
        if case != "live":
            child.communicate(input=b"x", timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        owner_file = base / "bootstrap-owner.json"
        owner_file.write_text(
            json.dumps(owner, sort_keys=True, separators=(",", ":")), encoding="ascii"
        )
        owner_file.chmod(0o444)
        report = {
            "format": "linux-gate.root-control.p6-native-engine-prerequisite.v1",
            "case": "p6-native-engine-prerequisite",
            "observations": {
                "cleanup": "DEBT",
                "namespace_cleanup": "RETIRED_AFTER_OWNED_DESCENDANTS",
            },
        }
        raw = json.dumps(report, sort_keys=True).encode("ascii")
        partial = base / "p6-engine-prerequisite.partial.json"
        partial.write_bytes(raw if case != "partial-changed" else raw + b" ")
        scope_fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
        timer = control._role_containment_timer()
        real_fstat, real_stat = os.fstat, os.stat

        def adapted(value: os.stat_result) -> Any:
            fields = (
                "st_dev",
                "st_ino",
                "st_mode",
                "st_nlink",
                "st_size",
                "st_mtime_ns",
                "st_ctime_ns",
            )
            return SimpleNamespace(
                **{name: getattr(value, name) for name in fields}, st_uid=0, st_gid=0
            )

        class Scope:
            directory = scope_fd
            run = gate._P6_RETAINED_ENGINE_RUN

            def verify(self) -> None:
                os.fstat(self.directory)

        try:
            with monkeypatch.context() as patch:
                patch.setattr(os, "fstat", lambda fd: adapted(real_fstat(fd)))
                patch.setattr(
                    os,
                    "stat",
                    lambda path, *args, **kwargs: adapted(real_stat(path, *args, **kwargs)),
                )
                patch.setattr(gate, "_P6_RETAINED_ENGINE_CREATION", (info.st_dev, info.st_ino))
                patch.setattr(
                    gate, "_P6_RETAINED_ENGINE_PARTIAL_SHA", hashlib.sha256(raw).hexdigest()
                )
                if case == "retired":
                    gate._p6_recovery_original_evidence(Scope(), timer)  # type: ignore[arg-type]
                else:
                    with pytest.raises(gate.InfraError):
                        gate._p6_recovery_original_evidence(Scope(), timer)  # type: ignore[arg-type]
        finally:
            os.close(timer)
            os.close(scope_fd)
    finally:
        if child.poll() is None:
            child.communicate(input=b"x", timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)


def test_original_recovery_transport_contains_compiled_exact_source_and_one_deadline() -> None:
    command = gate.root_role_original_recovery_command()
    assert len(command) < 32767  # Windows CreateProcess command-line limit.
    arguments = shlex.split(command)
    assert arguments[:6] == ["exec", gate.ROUTER_PYTHON, "-I", "-S", "-B", "-c"]
    bootstrap = ast.parse(arguments[6])
    payloads = [
        node.value
        for node in ast.walk(bootstrap)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) > 1000
    ]
    (payload,) = payloads
    source = gzip.decompress(base64.b64decode(payload, validate=True)).decode("utf-8")
    assert source == gate._p6_original_recovery_program()
    compile(source, "<actual-recovery-program>", "exec")
    clean = gate._p6_recovery_clean_program()
    assert "timer = _p6_existing_timer" in clean
    assert "os.timerfd_settime_ns" not in clean
    assert "os.timerfd_create" not in clean


@pytest.mark.parametrize("case", ["success", "failure", "wrong-run", "wrong-target"])
def test_recovery_transport_keeps_original_result_and_actual_failure_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    target = SimpleNamespace(name="test")
    result = {
        "format": "linux-gate.p6-original-recovery.v1",
        "run": "wrong" if case == "wrong-run" else gate._P6_RETAINED_ENGINE_RUN,
        "recovery_owner": {"pid": 11, "start_ticks": 22, "pgid": 11, "leader_start": 22},
        "namespace_removed": "PROVEN",
        "original_result": "DIAGNOSTIC_NOT_QUALIFYING",
    }
    failure = {
        "type": "ExceptionGroup",
        "message": "cleanup",
        "errors": [
            {"type": "OSError", "message": "group busy", "errno": errno.EBUSY},
            {"type": "OSError", "message": "close failed", "errno": errno.EIO},
        ],
    }

    class Link:
        def __init__(self) -> None:
            self.target = SimpleNamespace(name="test2") if case == "wrong-target" else target

        def remote(self, command: str, *, cwd: Path) -> tuple[int, str]:
            assert command == gate.root_role_original_recovery_command()
            assert cwd == tmp_path
            if case == "failure":
                return 1, "P6-ORIGINAL-RECOVERY-ERROR " + json.dumps(failure) + "\n"
            return 0, "P6-ORIGINAL-RECOVERY " + json.dumps(result) + "\n"

    monkeypatch.setattr(gate, "router_target", lambda **_kwargs: target)
    monkeypatch.setattr(gate, "check_target", lambda _link, _cwd: None)
    if case == "success":
        assert gate.recover_p6_original(Link(), cwd=tmp_path) == result  # type: ignore[arg-type]
    else:
        with pytest.raises((gate.InfraError, gate.UsageError)) as caught:
            gate.recover_p6_original(Link(), cwd=tmp_path)  # type: ignore[arg-type]
        if case == "failure":
            assert "group busy" in str(caught.value)
            assert "close failed" in str(caught.value)


def test_original_recovery_completes_real_owned_fd_and_lease_lifecycle(  # noqa: C901, PLR0915 -- One original recovery transaction.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Use original scope/lock/census/CLEAN with owned DATA files and real Linux FDs."""
    root = tmp_path / "root"
    prefix = root / "scratch" / "linux-gate-installed-role"
    base = prefix / gate._P6_RETAINED_ENGINE_RUN
    base.mkdir(parents=True, mode=0o700)
    prefix.chmod(0o700)
    runs = tmp_path / "runs"
    runs.mkdir()
    cgparent = tmp_path / "cgroup"
    group = cgparent / ("p6-engine-" + gate._P6_RETAINED_ENGINE_RUN[-32:])
    docker = group / "docker"
    docker.mkdir(parents=True, mode=0o755)
    group.chmod(0o700)
    mountpoint = base / "p6-engine-prerequisite-mount"
    mountpoint.mkdir(mode=0o700)
    base_info, parent_info = base.stat(), cgparent.stat()
    group_info, docker_info = group.stat(), docker.stat()
    owner_process = subprocess.Popen(
        [sys.executable, "-I", "-c", "import sys; sys.stdin.read(1)"],
        stdin=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        started = gate.process_start(owner_process.pid)
        assert started is not None
        boot = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
        bootstrap = {
            "format": "linux-gate.role-bootstrap-owner.v1",
            "run": gate._P6_RETAINED_ENGINE_RUN,
            "dev": base_info.st_dev,
            "ino": base_info.st_ino,
            "pid": owner_process.pid,
            "pgid": owner_process.pid,
            "session": owner_process.pid,
            "start_ticks": started,
            "boot_id": boot,
            "namespaces": gate._root_role_native_namespaces(),
        }
        owner_process.communicate(input=b"x", timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        lock_record = {
            "run": gate._P6_RETAINED_ENGINE_RUN,
            "pid": owner_process.pid,
            "pgid": owner_process.pid,
            "leader_start": started,
        }
        lock_path = runs / gate.ROUTER_LOCK_NAME
        lock_path.write_text(json.dumps(lock_record), encoding="ascii")
        original_lock = lock_path.read_bytes()
        parent_id = [parent_info.st_dev, parent_info.st_ino, parent_info.st_mode, 0, 0]
        cgroup_owner = {
            "format": "p6.engine-cgroup-owner.v2",
            "run": gate._P6_RETAINED_ENGINE_RUN,
            "name": group.name,
            "parent": parent_id,
            "parent_components": [],
            "group": [15, 419, 16832, 0, 0],
        }
        cgroup_intent = {
            "format": "p6.engine-cgroup-intent.v2",
            "run": gate._P6_RETAINED_ENGINE_RUN,
            "name": group.name,
            "parent": parent_id,
            "parent_components": [],
        }
        marker = {"format": "linux-gate.role-uncertainty.v1", "run": gate._P6_RETAINED_ENGINE_RUN}
        for name, record in (
            ("bootstrap-owner.json", bootstrap),
            (gate.ROOT_ROLE_FENCE, marker),
            ("p6-engine-cgroup-owner.json", cgroup_owner),
            ("p6-engine-cgroup-intent.json", cgroup_intent),
        ):
            path = base / name
            path.write_text(
                json.dumps(record, sort_keys=True, separators=(",", ":")), encoding="ascii"
            )
            path.chmod(0o444)
        report = {
            "format": "linux-gate.root-control.p6-native-engine-prerequisite.v1",
            "case": "p6-native-engine-prerequisite",
            "observations": {
                "cleanup": "DEBT",
                "namespace_cleanup": "RETIRED_AFTER_OWNED_DESCENDANTS",
            },
        }
        report_raw = json.dumps(report, sort_keys=True).encode("ascii")
        (base / "p6-engine-prerequisite.partial.json").write_bytes(report_raw)
        group_real = (group_info.st_dev, group_info.st_ino)
        docker_real = (docker_info.st_dev, docker_info.st_ino)
        actual_open, actual_fstat, actual_stat = os.open, os.fstat, os.stat
        virtual_files: dict[tuple[int, str], int] = {}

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
            if (info.st_dev, info.st_ino) == group_real:
                value.st_dev, value.st_ino, value.st_mode = 15, 419, 16832
            elif (info.st_dev, info.st_ino) == docker_real:
                value.st_dev, value.st_ino, value.st_mode = 15, 431, 16877
            return value

        def opened(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
            if path == "/":
                return actual_open(root, flags)
            if path == "/sys/fs/cgroup":
                return actual_open(cgparent, flags)
            if path in {"cgroup.procs", "cgroup.events"} and "dir_fd" in kwargs:
                fd = os.memfd_create("cgroup-control", os.MFD_CLOEXEC)
                os.write(fd, b"" if path == "cgroup.procs" else b"populated 0\nfrozen 0\n")
                os.lseek(fd, 0, os.SEEK_SET)
                virtual_files[(kwargs["dir_fd"], path)] = fd
                return fd
            return actual_open(path, flags, *args, **kwargs)

        def fstated(fd: int) -> Any:
            return adapted(actual_fstat(fd))

        def stated(path: Any, *args: Any, **kwargs: Any) -> Any:
            key = (kwargs.get("dir_fd"), path)
            if key in virtual_files:
                return adapted(actual_fstat(virtual_files[key]))
            return adapted(actual_stat(path, *args, **kwargs))

        timer = control._role_containment_timer()
        try:
            with monkeypatch.context() as patch:
                patch.setattr(os, "open", opened)
                patch.setattr(os, "fstat", fstated)
                patch.setattr(os, "stat", stated)
                patch.setattr(os, "getresuid", lambda: (0, 0, 0))
                patch.setattr(os, "getresgid", lambda: (0, 0, 0))
                patch.setattr(os, "getpgrp", os.getpid)
                patch.setattr(gate, "ROUTER_RUNS", str(runs))
                patch.setattr(gate, "ROOT_ROLE_RUNS", str(prefix))
                patch.setattr(
                    gate, "_P6_RETAINED_ENGINE_CREATION", (base_info.st_dev, base_info.st_ino)
                )
                patch.setattr(
                    gate, "_P6_RETAINED_ENGINE_PARTIAL_SHA", hashlib.sha256(report_raw).hexdigest()
                )
                result = gate._p6_recover_original(timer)
            assert result["namespace_removed"] == "PROVEN"
            assert result["original_result"] == "DIAGNOSTIC_NOT_QUALIFYING"
            assert not base.exists()
            assert not group.exists()
            assert lock_path.read_bytes() == original_lock
        finally:
            os.close(timer)
    finally:
        if owner_process.poll() is None:
            owner_process.communicate(input=b"x", timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
