"""Batched namespace helper costs on own synthetic trees; not native/Root evidence."""

from __future__ import annotations

# ruff: noqa: INP001, S101, ANN401 -- Fixed CACHE pytest benchmark, dynamic pinned modules/real syscall adapters.
import ctypes
import errno
import fcntl
import hashlib
import importlib.util
import json
import os
import select
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from types import MethodType, SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from types import ModuleType

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
RESOURCE_NS = 30_000_000_000
NAMESPACE_NS = 2_000_000_000
UID = 1000
PARENT_SWAP_ACTIVE = 6
HELPER_CAPTURE_CALL = 3
REFUSED_EXIT = 3
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
CLOCK = SystemClock()


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Pinned old mechanism unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def modules() -> tuple[ModuleType, ModuleType, ModuleType]:
    assert sys.platform == "linux"
    assert os.getuid() == os.getgid() == UID
    area = Path(__file__).resolve().parent
    pins = {
        "namespace_mechanics.py": (
            "91fe33760a78b36754f558f4b5f21259924eba0657d59a3ecdfb6ff004ebdd13"
        ),
        "native_disposition.py": (
            "15a31889814e861840ace1adaa659c7153e9fcddd4db33c96779dcf85611e979"
        ),
        "native_readonly_probe.py": (
            "364175c3330a08c80804552c7c0f10f411aba5f341fa91eba0d7e7693ff56a41"
        ),
    }
    for name, digest in pins.items():
        assert hashlib.sha256((area / name).read_bytes()).hexdigest() == digest
    return (
        load(area / "namespace_mechanics.py", "old_cost_namespace"),
        load(area / "native_disposition.py", "old_cost_core"),
        load(area / "native_readonly_probe.py", "old_cost_probe"),
    )


def emit(value: dict[str, Any]) -> None:
    sys.stdout.write(
        json.dumps(
            {"scope": "OWN_UID1000_BATCHED_HELPER_CANDIDATE_NOT_NATIVE_OR_EFFECT", **value},
            sort_keys=True,
        )
        + "\n"
    )
    sys.stdout.flush()


class Anchor:
    """Six actual own directory edges and named flock; native open/profile never called."""

    def __init__(self, root: Path, core: ModuleType, probe: ModuleType) -> None:
        root.mkdir()
        self.root = root
        self.fds: list[int] = []
        first = self.own(os.open(root, DIRECTORY))
        dirs: dict[str, int] = {"": first}
        edges = []
        for parent, name, key in (
            ("", "run", "run"),
            ("", "data", "data"),
            ("", "scratch", "scratch"),
            ("scratch", "role", "role"),
            ("role", "stage", "stage"),
            ("data", "test-runs", "runs"),
        ):
            os.mkdir(name, mode=0o700, dir_fd=dirs[parent])
            fd = self.own(os.open(name, DIRECTORY, dir_fd=dirs[parent]))
            edges.append((dirs[parent], name, fd))
            dirs[key] = fd
        lock = self.own(
            os.open(
                ".runner.lock",
                os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                0o600,
                dir_fd=dirs["runs"],
            )
        )
        os.write(lock, b"OWN UNIT LOCK\n")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        timer = self.own(
            os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
        )
        self.base = dirs["stage"]
        self.path = root / "scratch/role/stage"
        self.owner = SimpleNamespace(
            probe=probe,
            edges=edges,
            namespace_removed=False,
            lock=lock,
            lock_parent=dirs["runs"],
            lock_identity=probe.identity(os.fstat(lock)),
            timer=timer,
        )
        self.owner.association = MethodType(core.FixedDisposition.association, self.owner)
        self.owner.fast = MethodType(core.FixedDisposition.fast, self.owner)
        os.timerfd_settime_ns(timer, initial=RESOURCE_NS, interval=0)
        (self.path / "uncertainty.json").write_bytes(b"OWN UNIT MARKER NOT CASE GREEN")
        (self.path / "uncertainty.json").chmod(0o444)

    def own(self, fd: int) -> int:
        self.fds.append(fd)
        return fd

    def close(self, primary: BaseException | None) -> None:
        failures: list[BaseException] = []
        for fd in reversed(self.fds):
            try:
                os.close(fd)
            except OSError as error:
                failures.append(error)
        if failures:
            if primary is not None:
                prior = primary.__cause__
                raise primary from BaseExceptionGroup(
                    "own anchor close", ([prior] if prior else []) + failures
                )
            raise BaseExceptionGroup("own anchor close", failures)


@contextmanager
def anchored(root: Path, core: ModuleType, probe: ModuleType) -> Iterator[Anchor]:
    value = Anchor(root, core, probe)
    primary: BaseException | None = None
    try:
        yield value
    except BaseException as error:
        primary = error
        raise
    finally:
        value.close(primary)


def filesystem(fd: int) -> dict[str, Any]:
    library = ctypes.CDLL(None, use_errno=True)
    storage = ctypes.create_string_buffer(256)
    if library.fstatfs(fd, ctypes.byref(storage)) != 0:
        raise OSError(ctypes.get_errno(), "own fstatfs failed")
    magic = ctypes.c_ulong.from_buffer(storage).value
    return {
        "observed_f_type_hex": hex(magic),
        "observed_block_size": ctypes.c_long.from_buffer(
            storage, ctypes.sizeof(ctypes.c_long)
        ).value,
        "label": {
            0xEF53: "EXT_FAMILY_NOT_EXT4_ASSERTION",
            0x01021994: "TMPFS",
            0x794C7630: "OVERLAY",
        }.get(magic, "OTHER_UNCLASSIFIED"),
        "mount_or_format_changed": False,
    }


def populate(anchor: Anchor, shape: str) -> tuple[int, str]:
    names = ["uncertainty.json"]
    directories: list[str]
    leaves: list[str]
    if shape == "shallow3131":
        directories, leaves = [], [f"f{index:04d}" for index in range(3130)]
    else:
        branches, depth, files_per_branch = (10, 5, 308) if shape == "nested3131" else (3, 2, 40)
        directories, leaves = [], []
        for branch in range(branches):
            relative = f"b{branch:02d}"
            for level in range(depth):
                if level:
                    relative += f"/d{level}"
                directories.append(relative)
            leaves.extend(relative + f"/f{index:04d}" for index in range(files_per_branch))
    for relative in directories:
        (anchor.path / relative).mkdir(mode=0o700)
    for relative in leaves:
        fd = os.open(
            anchor.path / relative, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600
        )
        os.close(fd)
    names += directories + leaves
    return len(names), hashlib.sha256(json.dumps(sorted(names)).encode()).hexdigest()


class Counts:
    def __init__(self) -> None:
        self.phase = "setup"
        self.totals: dict[str, int] = {}
        self.by_phase: dict[str, dict[str, int]] = {}
        self.confirmed_mutation_returns = 0
        self.confirmed_fsync_returns = 0
        self.mutation_in_flight = False
        self.capture_calls = 0
        self.boundary_capture_ns: int | None = None
        self.failure_phase: str | None = None

    def wrap(self, name: str, function: Callable[..., Any]) -> Callable[..., Any]:
        def call(*args: Any, **kwargs: Any) -> Any:
            self.totals[name] = self.totals.get(name, 0) + 1
            counts = self.by_phase.setdefault(self.phase, {})
            counts[name] = counts.get(name, 0) + 1
            mutation = name in {"unlink", "rmdir"}
            if mutation:
                self.mutation_in_flight = True
            result = function(*args, **kwargs)
            if mutation:
                self.confirmed_mutation_returns += 1
                self.mutation_in_flight = False
            if name == "fsync":
                self.confirmed_fsync_returns += 1
            return result

        return call


@contextmanager
def counted(namespace: ModuleType, counts: Counts, *, enabled: bool) -> Iterator[None]:
    if not enabled:
        yield
        return
    original_capture = namespace.capture

    def capture(*args: Any, **kwargs: Any) -> Any:
        counts.capture_calls += 1
        previous = counts.phase
        boundary = counts.capture_calls == HELPER_CAPTURE_CALL
        if boundary:
            counts.phase = "helper_boundary_capture"
        started = CLOCK.monotonic_ns()
        try:
            return original_capture(*args, **kwargs)
        except BaseException:
            counts.failure_phase = counts.phase
            raise
        finally:
            if boundary:
                counts.boundary_capture_ns = CLOCK.monotonic_ns() - started
            counts.phase = previous

    with pytest.MonkeyPatch.context() as patch:
        for name in ("open", "close", "stat", "fstat", "listdir", "unlink", "rmdir", "fsync"):
            patch.setattr(os, name, counts.wrap(name, getattr(os, name)))
        patch.setattr(fcntl, "flock", counts.wrap("flock", fcntl.flock))
        patch.setattr(select, "select", counts.wrap("select", select.select))
        patch.setattr(namespace, "capture", capture)
        yield


@pytest.mark.parametrize("shape", ["small127", "shallow3131", "nested3131"])
@pytest.mark.parametrize("window", ["uninstrumented", "counted"])
def test_exact_old_cost(
    modules: tuple[ModuleType, ModuleType, ModuleType], tmp_path: Path, shape: str, window: str
) -> None:
    namespace, core, probe = modules
    with anchored(tmp_path / "own", core, probe) as anchor:
        entries, shape_hash = populate(anchor, shape)
        assert entries == (127 if shape == "small127" else 3131)
        observed_fs = filesystem(anchor.base)
        counts = Counts()
        progress = namespace.NamespaceProgress()
        phase_ns = {}
        removed = None
        reason = None
        with counted(namespace, counts, enabled=window == "counted"):
            os.timerfd_settime_ns(anchor.owner.timer, initial=RESOURCE_NS, interval=0)
            counts.phase = "caller_capture1"
            started = CLOCK.monotonic_ns()
            plan = namespace.capture(anchor.base, uid=UID, gid=UID, active=anchor.owner.fast)
            phase_ns["caller_capture1"] = CLOCK.monotonic_ns() - started
            assert len(plan) == entries
            counts.phase = "caller_capture2"
            started = CLOCK.monotonic_ns()
            assert (
                namespace.capture(anchor.base, uid=UID, gid=UID, active=anchor.owner.fast) == plan
            )
            phase_ns["caller_capture2"] = CLOCK.monotonic_ns() - started
            anchor.owner.fast()
            os.timerfd_settime_ns(anchor.owner.timer, initial=NAMESPACE_NS, interval=0)
            counts.phase = "namespace_remove"
            started = CLOCK.monotonic_ns()
            try:
                removed = namespace.remove_entries(
                    anchor.base,
                    plan,
                    uid=UID,
                    gid=UID,
                    active=anchor.owner.fast,
                    progress=progress,
                )
            except core.DispositionRefusedError as error:
                reason = error.facts["reason"]
            phase_ns["namespace_remove"] = CLOCK.monotonic_ns() - started
        assert reason in {None, "DISPOSITION_DEADLINE"}
        assert (anchor.path / "uncertainty.json").is_file()
        if reason is None:
            assert removed == entries - 1
            assert os.listdir(anchor.base) == ["uncertainty.json"]  # noqa: PTH208 -- Actual held-FD list.
            assert progress.confirmed_mutations == entries - 1
            expected_syncs = {"small127": 7, "shallow3131": 1, "nested3131": 51}
            assert progress.confirmed_directory_syncs == expected_syncs[shape]
            assert progress.complete
            assert not progress.dirty_parents
        emit(
            {
                "control": "BATCHED_COST",
                "shape": shape,
                "window": window,
                "declared_synthetic_entries": entries,
                "synthetic_names_sha256": shape_hash,
                "not_actual_target_geometry": True,
                "filesystem": observed_fs,
                "phase_ns": phase_ns,
                "helper_boundary_capture_ns": counts.boundary_capture_ns,
                "outcome": "COMPLETE" if reason is None else "DEADLINE_REFUSAL",
                "reason": reason,
                "namespace_progress": progress.public(),
                "returned_removed": removed,
                "confirmed_mutation_return_lower_bound": counts.confirmed_mutation_returns
                if window == "counted"
                else None,
                "confirmed_fsync_returns": counts.confirmed_fsync_returns
                if window == "counted"
                else None,
                "mutation_in_flight": counts.mutation_in_flight if window == "counted" else None,
                "failure_locus": counts.failure_phase or (counts.phase if reason else None),
                "syscalls": counts.totals,
                "syscalls_by_phase": counts.by_phase,
                "original_resource_ns": RESOURCE_NS,
                "original_namespace_ns": NAMESPACE_NS,
                "native_timing_or_winner_claim": False,
                "actual_native_router_load": "UNOBSERVED",
            }
        )


def test_boundary_replaced_leaf_refuses_before_delete(
    modules: tuple[ModuleType, ModuleType, ModuleType], tmp_path: Path
) -> None:
    namespace, core, probe = modules
    with anchored(tmp_path / "own", core, probe) as anchor:
        leaf = anchor.path / "leaf"
        leaf.write_bytes(b"old own leaf")
        plan = namespace.capture(anchor.base, uid=UID, gid=UID, active=anchor.owner.fast)
        leaf.rename(tmp_path / "retained-old")
        leaf.write_bytes(b"new own leaf")
        os.timerfd_settime_ns(anchor.owner.timer, initial=NAMESPACE_NS, interval=0)
        with pytest.raises(namespace.NamespaceRefusedError, match="NAMESPACE_PREFLIGHT_CHANGED"):
            namespace.remove_entries(anchor.base, plan, uid=UID, gid=UID, active=anchor.owner.fast)
        assert leaf.read_bytes() == b"new own leaf"
        assert (tmp_path / "retained-old").read_bytes() == b"old own leaf"
        assert (anchor.path / "uncertainty.json").is_file()


def test_parent_swap_in_active_preserves_both_trees(
    modules: tuple[ModuleType, ModuleType, ModuleType], tmp_path: Path
) -> None:
    namespace, core, probe = modules
    with anchored(tmp_path / "own", core, probe) as anchor:
        parent = anchor.path / "folder"
        parent.mkdir()
        (parent / "leaf").write_bytes(b"old own leaf")
        plan = namespace.capture(anchor.base, uid=UID, gid=UID, active=anchor.owner.fast)
        calls = 0

        def active() -> None:
            nonlocal calls
            calls += 1
            anchor.owner.fast()
            if calls == PARENT_SWAP_ACTIVE:
                parent.rename(tmp_path / "retained-parent")
                parent.mkdir()
                (parent / "leaf").write_bytes(b"new own leaf")

        os.timerfd_settime_ns(anchor.owner.timer, initial=NAMESPACE_NS, interval=0)
        with pytest.raises(namespace.NamespaceRefusedError, match="NAMESPACE_PARENT_NAMED_CHANGED"):
            namespace.remove_entries(anchor.base, plan, uid=UID, gid=UID, active=active)
        assert (parent / "leaf").read_bytes() == b"new own leaf"
        assert (tmp_path / "retained-parent/leaf").read_bytes() == b"old own leaf"
        assert (anchor.path / "uncertainty.json").is_file()


def test_actual_original_expired_timer_refuses_no_mutation(
    modules: tuple[ModuleType, ModuleType, ModuleType], tmp_path: Path
) -> None:
    namespace, core, probe = modules
    with anchored(tmp_path / "own", core, probe) as anchor:
        (anchor.path / "leaf").write_bytes(b"own leaf")
        plan = namespace.capture(anchor.base, uid=UID, gid=UID, active=anchor.owner.fast)
        os.timerfd_settime_ns(anchor.owner.timer, initial=NAMESPACE_NS, interval=0)
        assert select.select([anchor.owner.timer], [], [], WAIT_S)[0]
        with pytest.raises(core.DispositionRefusedError, match="DISPOSITION_DEADLINE"):
            namespace.remove_entries(anchor.base, plan, uid=UID, gid=UID, active=anchor.owner.fast)
        assert (anchor.path / "leaf").read_bytes() == b"own leaf"
        assert (anchor.path / "uncertainty.json").is_file()


def test_real_fd_failure_keeps_primary_and_retires_other_fd(
    modules: tuple[ModuleType, ModuleType, ModuleType], tmp_path: Path
) -> None:
    namespace, _core, _probe = modules
    first = ValueError("UNIT_PRIMARY")
    prior = LookupError("UNIT_PRIOR")
    first.__cause__ = prior
    path = tmp_path / "own-file"
    path.write_bytes(b"unit")
    bad, good = os.open(path, os.O_RDONLY), os.open(path, os.O_RDONLY)
    os.close(bad)
    with pytest.raises(ValueError, match="UNIT_PRIMARY") as caught:
        namespace.close_all((bad, good), first)
    assert caught.value is first
    assert isinstance(first.__cause__, BaseExceptionGroup)
    assert first.__cause__.exceptions[0] is prior
    with pytest.raises(OSError, match=r"\[Errno 9\]"):
        os.fstat(good)


def test_last_child_sync_before_parent_rmdir_and_root_before_marker(
    modules: tuple[ModuleType, ModuleType, ModuleType],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    namespace, core, probe = modules
    with anchored(tmp_path / "own", core, probe) as anchor:
        parent = anchor.path / "folder"
        parent.mkdir()
        (parent / "a").write_bytes(b"a")
        (parent / "b").write_bytes(b"b")
        plan = namespace.capture(anchor.base, uid=UID, gid=UID, active=anchor.owner.fast)
        parent_ino, root_ino = parent.stat().st_ino, os.fstat(anchor.base).st_ino
        events: list[tuple[str, int | str]] = []
        real_sync, real_rmdir, real_unlink = os.fsync, os.rmdir, os.unlink

        def sync(fd: int) -> None:
            real_sync(fd)
            events.append(("SYNC", os.fstat(fd).st_ino))

        def rmdir(name: str, *, dir_fd: int | None = None) -> None:
            real_rmdir(name, dir_fd=dir_fd)
            events.append(("RMDIR", name))

        def unlink(name: str, *, dir_fd: int | None = None) -> None:
            real_unlink(name, dir_fd=dir_fd)
            events.append(("UNLINK", name))

        progress = namespace.NamespaceProgress()
        with monkeypatch.context() as patch:
            patch.setattr(os, "fsync", sync)
            patch.setattr(os, "rmdir", rmdir)
            patch.setattr(os, "unlink", unlink)
            os.timerfd_settime_ns(anchor.owner.timer, initial=NAMESPACE_NS, interval=0)
            removed = namespace.remove_entries(
                anchor.base, plan, uid=UID, gid=UID, active=anchor.owner.fast, progress=progress
            )
            assert progress.complete
            assert not progress.public()["pending_durability"]
            anchor.owner.fast()
            os.unlink("uncertainty.json", dir_fd=anchor.base)  # Own UNIT caller marker only.
        assert removed == len(plan) - 1
        assert events == [
            ("UNLINK", "a"),
            ("UNLINK", "b"),
            ("SYNC", parent_ino),
            ("RMDIR", "folder"),
            ("SYNC", root_ino),
            ("UNLINK", "uncertainty.json"),
        ]
        emit({"control": "DIRECTORY_THEN_ROOT_DURABILITY_BEFORE_OWN_UNIT_MARKER", "verified": True})


def test_first_directory_sync_failure_preserves_primary_and_marker(
    modules: tuple[ModuleType, ModuleType, ModuleType],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    namespace, core, probe = modules
    with anchored(tmp_path / "own", core, probe) as anchor:
        (anchor.path / "a").write_bytes(b"a")
        (anchor.path / "b").write_bytes(b"b")
        plan = namespace.capture(anchor.base, uid=UID, gid=UID, active=anchor.owner.fast)
        progress = namespace.NamespaceProgress()
        primary = OSError(errno.EIO, "UNIT_INJECTED_FSYNC_FAILURE")
        prior = LookupError("UNIT_PRIOR_CAUSE")
        primary.__cause__ = prior
        closed: list[BaseException | None] = []
        records: list[dict[str, Any]] = []

        def sync(_fd: int) -> None:
            raise primary  # UNIT failure adapter; preceding owned unlink syscalls are real.

        def execute() -> None:
            namespace.remove_entries(
                anchor.base, plan, uid=UID, gid=UID, active=anchor.owner.fast, progress=progress
            )

        def retain() -> str:
            assert (anchor.path / "uncertainty.json").is_file()
            return "PRESENT_OWN_UNIT_MARKER_NOT_NATIVE_RETENTION_PROOF"

        def emit_record(stage: str, **fields: Any) -> None:
            records.append({"stage": stage, **fields})

        unit = SimpleNamespace(
            execute=execute,
            retain_marker=retain,
            close=closed.append,
            namespace_progress=progress,
            phase="NAMESPACE_ENTRIES_OWN_UNIT",
            namespace_removed=False,
        )
        with monkeypatch.context() as patch:
            patch.setattr(os, "fsync", sync)
            patch.setattr(core, "FixedDisposition", lambda *_args: unit)
            patch.setattr(core, "emit", emit_record)
            os.timerfd_settime_ns(anchor.owner.timer, initial=NAMESPACE_NS, interval=0)
            assert core.run(probe, namespace, {}, {}) == REFUSED_EXIT
        assert closed == [primary]
        assert primary.__cause__ is prior
        assert records[0]["stage"] == "PARTIAL_OR_REFUSED"
        assert records[0]["namespace_progress"] == {
            "confirmed_mutation_return_lower_bound": 2,
            "confirmed_directory_syncs": 0,
            "in_flight": "DIRECTORY_FSYNC",
            "pending_durability": True,
            "all_required_directory_syncs_confirmed": False,
        }
        assert records[0]["retention_error"] is None
        assert (anchor.path / "uncertainty.json").is_file()
        emit(
            {
                "control": "INJECTED_FIRST_FSYNC_ERROR_REAL_OWN_UNLINKS_PRIMARY_CAUSE_MARKER",
                "verified": True,
            }
        )


def test_named_parent_swap_at_directory_sync_boundary_refuses(
    modules: tuple[ModuleType, ModuleType, ModuleType],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    namespace, core, probe = modules
    with anchored(tmp_path / "own", core, probe) as anchor:
        parent = anchor.path / "folder"
        parent.mkdir()
        (parent / "a").write_bytes(b"a")
        (parent / "b").write_bytes(b"b")
        plan = namespace.capture(anchor.base, uid=UID, gid=UID, active=anchor.owner.fast)
        progress = namespace.NamespaceProgress()
        calls = []
        real_sync = os.fsync
        swapped = False

        def sync(fd: int) -> None:
            calls.append(fd)
            real_sync(fd)

        def active() -> None:
            nonlocal swapped
            anchor.owner.fast()
            if progress.confirmed_mutations == len(plan) - 2 and not swapped:
                parent.rename(tmp_path / "retained-old-parent")
                parent.mkdir()
                (parent / "new").write_bytes(b"foreign-to-plan-own-unit")
                swapped = True

        with monkeypatch.context() as patch:
            patch.setattr(os, "fsync", sync)
            os.timerfd_settime_ns(anchor.owner.timer, initial=NAMESPACE_NS, interval=0)
            with pytest.raises(
                namespace.NamespaceRefusedError, match="NAMESPACE_PARENT_NAMED_CHANGED"
            ):
                namespace.remove_entries(
                    anchor.base, plan, uid=UID, gid=UID, active=active, progress=progress
                )
        assert swapped
        assert not calls
        assert (parent / "new").read_bytes() == b"foreign-to-plan-own-unit"
        assert list((tmp_path / "retained-old-parent").iterdir()) == []
        assert progress.public()["pending_durability"]
        assert not progress.complete
        assert (anchor.path / "uncertainty.json").is_file()
        emit({"control": "NAMED_PARENT_SWAP_BEFORE_DELAYED_FSYNC_REFUSED", "verified": True})


def test_original_timer_expires_at_directory_sync_boundary_without_flush(
    modules: tuple[ModuleType, ModuleType, ModuleType],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    namespace, core, probe = modules
    with anchored(tmp_path / "own", core, probe) as anchor:
        (anchor.path / "a").write_bytes(b"a")
        (anchor.path / "b").write_bytes(b"b")
        plan = namespace.capture(anchor.base, uid=UID, gid=UID, active=anchor.owner.fast)
        progress = namespace.NamespaceProgress()
        calls = []
        real_sync = os.fsync
        waited = False

        def sync(fd: int) -> None:
            calls.append(fd)
            real_sync(fd)

        def active() -> None:
            nonlocal waited
            if progress.confirmed_mutations == len(plan) - 1 and not waited:
                assert select.select([anchor.owner.timer], [], [], WAIT_S)[0]
                waited = True
            anchor.owner.fast()

        with monkeypatch.context() as patch:
            patch.setattr(os, "fsync", sync)
            os.timerfd_settime_ns(anchor.owner.timer, initial=NAMESPACE_NS, interval=0)
            with pytest.raises(core.DispositionRefusedError, match="DISPOSITION_DEADLINE"):
                namespace.remove_entries(
                    anchor.base, plan, uid=UID, gid=UID, active=active, progress=progress
                )
        assert waited
        assert not calls
        assert progress.confirmed_mutations == len(plan) - 1
        assert progress.public()["pending_durability"]
        assert not progress.complete
        assert (anchor.path / "uncertainty.json").is_file()
        emit({"control": "ORIGINAL_TIMER_NATURAL_EXPIRY_BEFORE_DIRECTORY_FSYNC", "verified": True})
