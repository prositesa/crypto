"""Linux-only parser/DATA guards and actual FD/flock controls; no SSH or role cleanup.

DATA rows below test validation only. They are never a bootstrap/birth/retirement
proof, and the fixed remote main/RootScope/cleanup is never invoked by this file.
"""

from __future__ import annotations

import ast
import copy
import errno
import fcntl
import importlib.util
import json
import os
import stat
import sys
import time
import types
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).with_name("support") / "grok_original_data_workflow"


@pytest.fixture
def tools(tmp_path: Path) -> Any:
    folder = tmp_path / "workflow"
    folder.mkdir()
    for name in ("qualify.py", "run_with_receipt.py"):
        (folder / name).write_bytes((FIXTURES / (name + ".txt")).read_bytes())
    spec = importlib.util.spec_from_file_location(
        "grok_original_data_qualify", folder / "qualify.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def remote(tools: Any) -> Any:
    module = types.ModuleType("grok_original_data_remote_controls")
    sys.modules[module.__name__] = module
    exec(  # noqa: S102 -- Fixed candidate definitions; the remote main is not invoked.
        compile(tools.GROK_ORIGINAL_PROGRAM, "<fixed-recovery-control>", "exec"), module.__dict__
    )
    return module


@pytest.fixture
def native_timer(remote: Any) -> Any:
    descriptor = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
    os.timerfd_settime_ns(descriptor, initial=2_000_000_000, interval=0)
    remote.timer = descriptor
    try:
        yield descriptor
    finally:
        os.close(descriptor)


def _args(tmp_path: Path) -> list[str]:
    return [
        str(tmp_path),
        "NEW-GROK-DATA",
        "--leg",
        "B",
        "--target",
        "test3",
        "--recover-grok-original-data",
    ]


def test_only_fixed_data_operation_is_selected(tools: Any, tmp_path: Path) -> None:
    args = tools.options(_args(tmp_path))
    assert args.recover_grok_original_data
    assert args.leg == "B"
    assert args.target == "test3"
    assert args.native_case is None
    assert not args.dependency_resolve
    assert args.selectors == []


@pytest.mark.parametrize(("index", "value"), [(3, "A"), (5, "test"), (5, "test2"), (5, "x86")])
def test_wrong_leg_or_target_refused(tools: Any, tmp_path: Path, index: int, value: str) -> None:
    values = _args(tmp_path)
    values[index] = value
    with pytest.raises(SystemExit, match="2"):
        tools.options(values)


@pytest.mark.parametrize(
    "extra",
    [
        ["--"],
        ["--", "tests/unit/test_other.py"],
        ["--diagnostic"],
        ["--show-passing-output"],
        ["--base", "a" * 40],
        ["--router-reason", "other"],
        ["--native-case", "grok-private-tree-1.0.52"],
        ["--focused-proof", "OLD"],
        ["--recover-native", "OLD"],
        ["--admit-native-recovery", "OLD"],
        ["--native-batch", "other.json"],
        ["--join-native-batch"],
        ["--browser-case", "portal-claude"],
        ["--final-delta", "other.json"],
        ["--join-final-delta", "other.json"],
        ["--dependency-resolve"],
        ["--resolver-image", "sha256:" + "a" * 64],
        ["--cleanup-path", "/foreign"],
    ],
)
def test_other_operations_selectors_or_free_cleanup_inputs_refused(
    tools: Any, tmp_path: Path, extra: list[str]
) -> None:
    with pytest.raises(SystemExit, match="2"):
        tools.options(_args(tmp_path) + extra)


def test_original_label_is_not_reused(tools: Any, tmp_path: Path) -> None:
    values = _args(tmp_path)
    values[1] = tools.GROK_ORIGINAL_LABEL
    with pytest.raises(SystemExit, match="2"):
        tools.options(values)


def _documents() -> list[dict[str, Any]]:
    return json.loads((FIXTURES / "original-documents.json").read_bytes())


def test_actual_original_metadata_satisfies_closed_data_contract(tools: Any) -> None:
    tools.grok_original_documents(*_documents())


@pytest.mark.parametrize(
    ("document", "path", "value"),
    [
        (0, ("target",), "test2"),
        (0, ("native_case",), "ollama-model-store"),
        (0, ("exit",), 3.0),
        (1, ("exit",), True),
        (2, ("dev",), 27.0),
        (2, ("dev",), True),
        (2, ("ino",), 27674307.0),
        (2, ("run",), "OTHER--role-" + "a" * 32),
        (3, ("inputs", "source_files"), 3070.0),
        (3, ("inputs", "sidecar_files"), True),
        (4, ("target", "host"), "root@production"),
        (5, ("global_runtime_period_closed",), False),
        (5, ("namespace_removed",), True),
        (5, ("proof", "standalone_start_has_process_spawn"), True),
        (5, ("proof", "only_execve_line"), 451),
        (5, ("proof", "ino"), 99),
    ],
)
def test_changed_original_association_or_numeric_alias_refused(
    tools: Any, document: int, path: tuple[str, ...], value: Any
) -> None:
    docs = _documents()
    target = docs[document]
    for name in path[:-1]:
        target = target[name]
    target[path[-1]] = value
    with pytest.raises(tools.receipt.ReceiptRefusedError, match="GROK_ORIGINAL_DATA"):
        tools.grok_original_documents(*docs)


def _owner(remote: Any) -> dict[str, Any]:
    return {
        "format": "linux-gate.role-bootstrap-owner.v1",
        "run": remote.run,
        "dev": 27,
        "ino": 27674307,
        "pid": 100,
        "pgid": 100,
        "session": 100,
        "start_ticks": 1,
        "boot_id": remote.ORIGINAL_BOOT,
        "namespaces": copy.deepcopy(remote.ORIGINAL_NAMESPACES),
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("dev", 27.0),
        ("ino", True),
        ("pid", 1.0),
        ("run", "foreign"),
        ("boot_id", "foreign"),
        ("pgid", 101),
        ("start_ticks", 0),
    ],
)
def test_owner_data_schema_and_domain_refuse_changed_inputs(
    remote: Any, field: str, value: Any
) -> None:
    body = _owner(remote)
    body[field] = value
    with pytest.raises(remote.InfraError, match="GROK_ORIGINAL_DATA"):
        remote.grok_owner_fields(body)


def test_mountinfo_refuses_same_root_and_nested_mounts(remote: Any) -> None:
    # Pure DATA parser, not a mount/probe or patched OS/clock.
    for suffix in ("", "/source/work"):
        raw = (
            "1 2 0:1 / "
            + remote.ROOT_ROLE_RUNS
            + "/"
            + remote.run
            + suffix
            + " rw - tmpfs tmpfs rw\n"
        ).encode()
        with pytest.raises(remote.InfraError, match="MOUNT_RETAINED"):
            remote.grok_validate_mountinfo(raw)


def _snapshot() -> dict[str, Any]:
    # Synthetic protocol DATA only; never a physical creation or original birth census.
    return {
        "source/job.json": {"stat": [27, 10, stat.S_IFREG | 0o644, 0, 0, 1, 2, 3, 4], "link": None}
    }


@pytest.mark.parametrize(
    "mutation",
    ["foreign_path", "device", "uid", "hardlink", "symlink", "writable", "float", "fifo"],
)
def test_capture_boundary_rejects_foreign_or_unsafe_data(remote: Any, mutation: str) -> None:
    rows = _snapshot()
    row = rows["source/job.json"]
    if mutation == "foreign_path":
        rows["foreign"] = copy.deepcopy(row)
    elif mutation == "device":
        row["stat"][0] = 999
    elif mutation == "uid":
        row["stat"][3] = 1000
    elif mutation == "hardlink":
        row["stat"][5] = 2
    elif mutation == "symlink":
        row["link"] = "/foreign"
    elif mutation == "writable":
        row["stat"][2] |= 0o002
    elif mutation == "float":
        row["stat"][0] = 27.0
    else:
        row["stat"][2] = stat.S_IFIFO | 0o600
    with pytest.raises(remote.InfraError, match="GROK_ORIGINAL_DATA"):
        remote.grok_validate_snapshot(rows, {"source/job.json"})


def _lock_file(tmp_path: Path, remote: Any) -> tuple[Path, int, bytes]:
    path = tmp_path / remote.ROUTER_LOCK_NAME
    raw = json.dumps({"run": remote.run, "pid": os.getpid(), **remote.owner_record()}).encode()
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600)
    os.write(descriptor, raw)
    os.fsync(descriptor)
    return path, descriptor, raw


def test_actual_busy_flock_refuses_without_record_change(
    remote: Any, native_timer: Any, tmp_path: Path
) -> None:
    path, descriptor, raw = _lock_file(tmp_path, remote)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(remote.RouterBusyError):
            remote.RouterLock.acquire_grok_original_recovery(tmp_path, native_timer)
        assert path.read_bytes() == raw
    finally:
        os.close(descriptor)


def test_expired_original_timer_refuses_before_owner_or_cleanup(
    remote: Any, native_timer: Any, tmp_path: Path
) -> None:
    path, descriptor, raw = _lock_file(tmp_path, remote)
    try:
        os.timerfd_settime_ns(native_timer, flags=os.TFD_TIMER_ABSTIME, initial=1, interval=0)
        with pytest.raises(SystemExit, match="ROOT_ROLE_CLEANUP_UNCONFIRMED"):
            remote.RouterLock.acquire_grok_original_recovery(tmp_path, native_timer)
        assert path.read_bytes() == raw
    finally:
        os.close(descriptor)


def test_changed_record_is_refused_by_actual_fd_recheck(
    remote: Any, native_timer: Any, tmp_path: Path
) -> None:
    assert remote.timer == native_timer
    path, descriptor, raw = _lock_file(tmp_path, remote)
    try:
        lock = remote.RouterLock(descriptor)
        before = remote.identity(os.fstat(descriptor))
        remote.grok_lock_check(lock, tmp_path, before, raw)
        os.pwrite(descriptor, b"CHANGED", 0)
        os.fsync(descriptor)
        with pytest.raises(remote.InfraError, match=r"LOCK_.*CHANGED"):
            remote.grok_lock_check(lock, tmp_path, before, raw)
        assert path.read_bytes().startswith(b"CHANGED")
    finally:
        os.close(descriptor)


def test_original_preserve_unlocks_and_closes_without_truncating(
    remote: Any, tmp_path: Path
) -> None:
    path, descriptor, raw = _lock_file(tmp_path, remote)
    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    remote.RouterLock(descriptor).preserve()
    assert path.read_bytes() == raw
    with pytest.raises(OSError, match=os.strerror(errno.EBADF)):
        os.fstat(descriptor)


def test_actual_live_group_refuses_even_under_free_flock(
    remote: Any, native_timer: Any, tmp_path: Path
) -> None:
    path, descriptor, raw = _lock_file(tmp_path, remote)
    try:
        assert remote.group_alive(json.loads(raw))
        with pytest.raises(remote.RouterBusyError):
            remote.RouterLock.acquire_grok_original_recovery(tmp_path, native_timer)
        assert path.read_bytes() == raw
    finally:
        os.close(descriptor)


def test_foreign_record_is_never_replaced(remote: Any, native_timer: Any, tmp_path: Path) -> None:
    path, descriptor, raw = _lock_file(tmp_path, remote)
    try:
        foreign = json.loads(raw)
        foreign["run"] = "FOREIGN-OWNER"
        data = json.dumps(foreign).encode()
        os.ftruncate(descriptor, 0)
        os.write(descriptor, data)
        os.fsync(descriptor)
        with pytest.raises(remote.InfraError, match="LOCK_FOREIGN_RECORD"):
            remote.RouterLock.acquire_grok_original_recovery(tmp_path, native_timer)
        assert path.read_bytes() == data
    finally:
        os.close(descriptor)


def test_fixed_program_has_no_signal_spawn_or_original_census_authority(tools: Any) -> None:
    tree = ast.parse(tools.GROK_ORIGINAL_PROGRAM)
    forbidden = {
        "os.kill",
        "os.killpg",
        "os.fork",
        "os.posix_spawn",
        "subprocess.Popen",
        "shutil.rmtree",
    }
    calls = {ast.unparse(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
    assert not calls & forbidden
    assert "linux-gate.role-namespace-census.v1" not in tools.GROK_ORIGINAL_PROGRAM


def test_original_preserve_retains_actual_close_fault_once(
    remote: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, descriptor, raw = _lock_file(tmp_path, remote)
    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    marker = OSError(errno.EIO, "owned test close completed but acknowledgement failed")
    calls = []

    class CloseFault:
        def __getattr__(self, name: str) -> Any:
            return getattr(os, name)

        def close(self, candidate: int) -> None:
            calls.append(candidate)
            os.close(candidate)
            raise marker

    monkeypatch.setattr(remote, "os", CloseFault())
    with pytest.raises(BaseExceptionGroup, match="P6 recovery lease retirement") as raised:
        remote.RouterLock(descriptor).preserve()
    assert raised.value.exceptions == (marker,)
    assert calls == [descriptor]
    assert path.read_bytes() == raw
    with pytest.raises(OSError, match=os.strerror(errno.EBADF)):
        os.fstat(descriptor)


@pytest.mark.parametrize("replacement", [False, True])
def test_changed_owner_bytes_or_named_inode_refused_from_actual_file(
    remote: Any, tmp_path: Path, replacement: bool
) -> None:
    owner = tmp_path / "bootstrap-owner.json"
    owner.write_bytes(b"original public owner record")
    before_raw = owner.read_bytes()
    before = remote.identity(owner.stat())
    remote.grok_require_same_owner(before_raw, before, before_raw, before)
    if replacement:
        other = tmp_path / "replacement"
        other.write_bytes(before_raw)
        other.replace(owner)
    else:
        owner.write_bytes(b"changed public owner record")
    after_raw = owner.read_bytes()
    after = remote.identity(owner.stat())
    with pytest.raises(remote.InfraError, match="OWNER_CHANGED"):
        remote.grok_require_same_owner(before_raw, before, after_raw, after)
    assert owner.read_bytes() == after_raw
