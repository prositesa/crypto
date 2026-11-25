"""One profiled candidate with sync-before-rmdir over anonymous own-UID geometry."""

from __future__ import annotations

# ruff: noqa: INP001, T201, ANN401 -- Standalone Linux diagnostic; actual profile events, never Root authority.
import ast
import fcntl
import hashlib
import importlib.util
import json
import os
import resource
import select
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from types import FrameType, ModuleType

A = Path(__file__).resolve().parent
RESOURCE_NS = 30_000_000_000
NAMESPACE_NS = 2_000_000_000
SUBJECT_SHA = "ac2c0111364ccbf6c8bd1e2a52ab8635caf89ff9edb56198a256aee0c9ae85ca"
FAST_SHA = "e45917551c4af0add33c95f7119ca77a529c262bfc3dace65191e298d8d162b5"
FAST_FILENAME = "<original-N1-fast-own-FD-adapter>"
FIXTURE_SHA = "3419b93441f837c37748a5c18d16edee1af8836e243ab5bedb5daaf5aabf08ae"
SYNTHETIC_PAYLOAD = b"x"
KIND_SYMLINK = 2
FAST_EDGE_COUNT = 6


def ns() -> int:
    return time.clock_gettime_ns(time.CLOCK_MONOTONIC)


def require(value: object, word: str) -> None:
    if not value:
        raise RuntimeError(word)


def load() -> ModuleType:
    path = A / "namespace_mechanics.py"
    require(
        hashlib.sha256(path.read_bytes()).hexdigest() == SUBJECT_SHA, "Original subject changed"
    )
    spec = importlib.util.spec_from_file_location("cost_original_namespace91", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Original subject unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class SyscallProfile:
    """CPython C-events around actual unchanged os calls; no syscall monkeypatch or fake return."""

    def __init__(self, filename: str, ids: dict[str, int]) -> None:
        self.files = {filename: "namespace", FAST_FILENAME: "active_original_fast"}
        self.ids = ids
        self.calls = {
            getattr(os, name): name
            for name in ("open", "close", "stat", "fstat", "listdir", "unlink", "rmdir", "fsync")
        }
        self.calls[fcntl.flock] = "flock"
        self.calls[select.select] = "select"
        self.pending: dict[tuple[int, object], tuple[str, int, int | None]] = {}
        self.counts: Counter[str] = Counter()
        self.errors: Counter[str] = Counter()
        self.elapsed: Counter[str] = Counter()
        self.events: list[list[int | str]] = []
        self.unmatched_events = 0

    def __call__(self, frame: FrameType, event: str, argument: Any) -> None:
        if event not in {"c_call", "c_return", "c_exception"}:
            return
        category = self.files.get(frame.f_code.co_filename)
        if category is None:
            return
        name = self.calls.get(argument)
        if name is None:
            return
        key = id(frame), argument
        if event == "c_call":
            relative = (
                frame.f_locals.get("parent_name")
                if name == "fsync"
                else frame.f_locals.get("relative")
            )
            node = self.ids.get(relative) if isinstance(relative, str) else None
            self.pending[key] = category + "." + name, ns(), node
        else:
            start = self.pending.pop(key, None)
            if start is None:
                self.unmatched_events += 1
                return
            operation, started, node = start
            self.counts[operation] += 1
            self.elapsed[operation] += ns() - started
            if event == "c_exception":
                self.errors[operation] += 1
            elif operation in {"namespace.unlink", "namespace.rmdir", "namespace.fsync"}:
                self.events.append(
                    [operation.removeprefix("namespace."), node if node is not None else -1]
                )

    def report(self) -> dict[str, Any]:
        return {
            "operations": {
                name: {
                    "calls": self.counts[name],
                    "exceptions": self.errors[name],
                    "inclusive_profile_event_ns": self.elapsed[name],
                }
                for name in sorted(self.counts)
            },
            "successful_mutation_and_sync_events": self.events,
            "unmatched_profile_events": self.unmatched_events,
            "pending_profile_events": len(self.pending),
            "timing_scope": "INCLUSIVE_C_EVENT_NS_OVERHEAD_UNISOLATED_NO_CPU_QUEUE_ATTRIBUTION",
        }


def build(parent: Path, geometry: dict[str, Any]) -> tuple[Path, dict[str, int], dict[int, str]]:
    root = parent / "anonymous-namespace"
    root.mkdir(mode=0o700)
    paths: dict[int, str] = {0: ""}
    kinds = {0: 0}
    marker = geometry["marker_node_id"]
    for node, outer, kind, depth in geometry["nodes"]:
        require(
            outer in paths and kinds[outer] == 0, "Observed node parent is not a prior directory"
        )
        leaf = "uncertainty.json" if node == marker else f"n{node:05}"
        relative = paths[outer] + ("/" if paths[outer] else "") + leaf
        require(relative.count("/") + 1 == depth, "Observed depth differs")
        target = root / relative
        if kind == 0:
            target.mkdir(mode=0o700)
        elif kind == 1:
            target.write_bytes(SYNTHETIC_PAYLOAD)
            target.chmod(0o600)
        else:
            require(kind == KIND_SYMLINK, "Unknown captured kind")
            target.symlink_to("synthetic-unread-target")
        paths[node], kinds[node] = relative, kind
    ids = {relative: node for node, relative in paths.items()}
    return root, ids, paths


def shape_report(geometry: dict[str, Any], ids: dict[str, int]) -> dict[str, Any]:
    generated = [
        ids[name]
        for name in sorted(ids, key=lambda name: (-name.count("/"), name))
        if name not in {"", "uncertainty.json"}
    ]
    expected = geometry["original_sorted_removal_sequence_excluding_marker"]
    mismatches = sum(a != b for a, b in zip(generated, expected, strict=True))
    widths: Counter[int] = Counter()
    for _, parent, _, _ in geometry["nodes"]:
        widths[parent] += 1
    directories = [0, *(node for node, _, kind, _ in geometry["nodes"] if kind == 0)]
    return {
        "entry_count": geometry["entry_count"],
        "directories_including_root": len(directories),
        "initially_empty_directory_ids": [node for node in directories if not widths[node]],
        "max_depth": max(node[3] for node in geometry["nodes"]),
        "depth_width_kind_geometry_matched": True,
        "exact_original_sorted_sequence_match": generated == expected,
        "sorted_sequence_position_mismatches": mismatches,
        "sorted_sequence_length": len(generated),
        "generated_sorted_sequence_node_ids": generated,
        "ordering_scope": "EXACT" if generated == expected else "GEOMETRY_ONLY_ORDER_DIFFERS",
        "file_size_blocks_and_native_FS_not_matched": True,
        "synthetic_regular_file_bytes": len(SYNTHETIC_PAYLOAD),
    }


def original_fast_bindings() -> dict[str, Any]:
    raw = (A / "ORIGINAL-FAST.json").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == FAST_SHA, "Original fast extraction changed")
    record = json.loads(raw)
    functions = [
        ast.parse(record[key]).body[0]
        for key in ("require_source", "identity_source", "fast_source")
    ]
    require(
        hashlib.sha256(ast.dump(functions[-1], include_attributes=False).encode()).hexdigest()
        == record["source_fast_AST_sha256"],
        "Original fast AST extraction changed",
    )
    code = ast.fix_missing_locations(ast.Module(body=functions, type_ignores=[]))
    bindings: dict[str, Any] = {"os": os, "select": select, "fcntl": fcntl, "RUN": record["RUN"]}
    exec(compile(code, FAST_FILENAME, "exec"), bindings)  # noqa: S102 -- Only pinned original AST metadata methods, no native open/profile/effect entry.
    return bindings


class OwnedFastFDs:
    """Explicit own-UID real six-edge/lock/timer adapter, never native Root construction."""

    def __init__(self, parent: Path, root: Path, subject: ModuleType) -> None:
        self.opened: list[int] = []
        self.edges: list[tuple[int, str, int]] = []
        self.namespace_removed = False
        self.subject = subject
        bindings = original_fast_bindings()
        self.probe = SimpleNamespace(identity=bindings["identity"])
        self.original_fast = bindings["fast"]
        primary: BaseException | None = None
        try:
            anchor = self.own(os.open(parent, subject.DIRECTORY))
            self.child(anchor, "r")
            data = self.child(anchor, "d")
            scratch = self.child(anchor, "s")
            stage = self.child(scratch, "stage")
            self.directory = self.child(stage, root.name)
            self.lock_parent = self.child(data, "test-runs")
            self.lock = self.own(
                os.open(
                    ".runner.lock",
                    os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
                    dir_fd=self.lock_parent,
                )
            )
            self.lock_identity = self.probe.identity(os.fstat(self.lock))
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.timer = self.own(
                os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
            )
            os.timerfd_settime_ns(self.timer, initial=RESOURCE_NS, interval=0)
            require(len(self.edges) == FAST_EDGE_COUNT, "Real fast edge construction differs")
        except BaseException as error:  # noqa: BLE001 -- Retire every actual owned FD if preparation fails.
            primary = error
        if primary is not None:
            self.close(primary)
            raise primary

    def own(self, descriptor: int) -> int:
        self.opened.append(descriptor)
        return descriptor

    def child(self, parent: int, name: str) -> int:
        descriptor = self.own(os.open(name, self.subject.DIRECTORY, dir_fd=parent))
        self.edges.append((parent, name, descriptor))
        return descriptor

    def active(self) -> None:
        self.original_fast(self)

    def close(self, primary: BaseException | None) -> None:
        descriptors, self.opened = tuple(reversed(self.opened)), []
        self.subject.close_all(descriptors, primary)


def read_remaining(subject: ModuleType, directory: int) -> dict[str, Any]:
    """A fresh read-only timer, never subject retry or another2s mutation chunk."""
    timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
    try:
        os.timerfd_settime_ns(timer, initial=RESOURCE_NS, interval=0)

        def active() -> None:
            require(not select.select([timer], [], [], 0)[0], "OWN_POST_READ_EXPIRED")
            os.fstat(directory)

        result: dict[str, Any] = subject.capture(
            directory, uid=os.getuid(), gid=os.getgid(), active=active
        )
        return result
    finally:
        subject.close_all((timer,), sys.exception())


def measure(
    subject: ModuleType, parent: Path, root: Path, ids: dict[str, int], geometry: dict[str, Any]
) -> dict[str, Any]:
    owner = OwnedFastFDs(parent, root, subject)
    primary: BaseException | None = None
    try:
        expected = subject.capture(
            owner.directory, uid=os.getuid(), gid=os.getgid(), active=owner.active
        )
        require(len(expected) == geometry["entry_count"], "Own fixture entry count differs")
        callback_count = callback_ns = 0

        def active() -> None:
            nonlocal callback_count, callback_ns
            started = ns()
            try:
                owner.active()
            finally:
                callback_count += 1
                callback_ns += ns() - started

        progress = subject.NamespaceProgress()
        observer = SyscallProfile(str(subject.__file__), ids)
        old_profile = sys.getprofile()
        error: BaseException | None = None
        removed = None
        start = ns()
        owner.active()
        os.timerfd_settime_ns(owner.timer, initial=NAMESPACE_NS, interval=0)
        sys.setprofile(observer)
        try:
            removed = subject.remove_entries(
                owner.directory,
                expected,
                uid=os.getuid(),
                gid=os.getgid(),
                active=active,
                progress=progress,
            )
        except BaseException as caught:  # noqa: BLE001 -- Preserve measured baseline failure, not synthesized cleanup success.
            error = caught
        finally:
            sys.setprofile(old_profile)
        ended = ns()
        remaining = read_remaining(subject, owner.directory)
        synced: set[int] = set()
        unsynced_rmdir: list[int] = []
        for operation, node in observer.events:
            if operation == "fsync":
                synced.add(int(node))
            elif operation == "rmdir" and int(node) not in synced:
                unsynced_rmdir.append(int(node))
        return {
            "mechanic_state": "COMPLETED" if error is None else "REFUSED_OR_EXPIRED",
            "mechanic_error_type": type(error).__name__ if error is not None else None,
            "mechanic_error": str(error) if error is not None else None,
            "mechanic_removed_return": removed,
            "wall_ns_including_observer": ended - start,
            "original_namespace_bound_ns": NAMESPACE_NS,
            "active_callback": {
                "calls": callback_count,
                "inclusive_ns": callback_ns,
                "scope": "ORIGINAL_FAST_AST_REAL_OWN_SIX_EDGES_LOCK_TIMER_NO_ROOT_PROFILE",
            },
            "profile": observer.report(),
            "original_progress": progress.public(),
            "remaining_entry_count_observed_after": len(remaining),
            "marker_still_present": "uncertainty.json" in remaining,
            "rmdir_node_ids_without_previous_sync_in_this_diagnostic": unsynced_rmdir,
            "prior_native_pending_durability_settled": False,
            "own_all_remaining_directory_syncs_confirmed": progress.complete,
            "native_cost_or_profile_or_cleanup_success_claim": False,
            "no_subject_retry_or_second_2s_chunk": True,
        }
    except (
        BaseException
    ) as caught:  # Keep infrastructure failure separate from measured mechanic refusal.
        primary = caught
        raise
    finally:
        owner.close(primary)


def main() -> None:
    raw = (A / "ANON-GEOMETRY.json").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == FIXTURE_SHA, "Observed geometry fixture changed")
    fixture = json.loads(raw)
    geometry = fixture["geometry"]
    subject = load()
    with tempfile.TemporaryDirectory(prefix="namespace-cost-", dir="/scratch") as temp:
        parent = Path(temp)
        (parent / "r").mkdir()
        (parent / "d/test-runs").mkdir(parents=True)
        (parent / "s/stage").mkdir(parents=True)
        lock = parent / "d/test-runs/.runner.lock"
        lock.write_bytes(b"owned-control-lock")
        lock.chmod(0o600)
        root, ids, _paths = build(parent / "s/stage", geometry)
        report = {
            "scope": "OWN_UID_X86_CANDIDATE_MEASUREMENT_NOT_NATIVE_ROOT_OR_PHASE",
            "subject_sha256": SUBJECT_SHA,
            "fixture_sha256": FIXTURE_SHA,
            "source_snapshot_metadata_sha256": geometry["snapshot_metadata_sha256"],
            "source_prior_pending_durability": fixture["prior_pending_durability"],
            "actual_uid_gid": [os.getuid(), os.getgid()],
            "actual_nofile_limits": list(resource.getrlimit(resource.RLIMIT_NOFILE)),
            "geometry": shape_report(geometry, ids),
            "measurement": measure(subject, parent, root, ids, geometry),
            "pure_CPU_or_queue_or_native_cause": "UNMEASURED",
            "profile_overhead": "UNISOLATED",
            "fixture_teardown_is_not_subject_continuation": True,
            "initial_fixture_parent_durability": "UNFLUSHED_OWN_SETUP_NOT_EXACT_NATIVE_DIRTY_SET",
        }
        print("NAMESPACE-CANDIDATE " + json.dumps(report, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
