"""One unprofiled own-UID x86 comparison; no target, Root profile or subject retry."""

from __future__ import annotations

# ruff: noqa: INP001, T201 -- Standalone original Linux mechanical diagnostic.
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
    from types import ModuleType

A = Path(__file__).resolve().parent
RESOURCE_NS = 30_000_000_000
NAMESPACE_NS = 2_000_000_000
FAST_SHA = "e45917551c4af0add33c95f7119ca77a529c262bfc3dace65191e298d8d162b5"
FAST_FILENAME = "<original-N1-fast-own-FD-adapter>"
FIXTURE_SHA = "3419b93441f837c37748a5c18d16edee1af8836e243ab5bedb5daaf5aabf08ae"
SYNTHETIC_PAYLOAD = b"x"
KIND_SYMLINK = 2
FAST_EDGE_COUNT = 6
SUBJECT_SHA = "25f5360e062f1661a1d176209cc242141bd87677eef2591a37162f5a812534c9"


def ns() -> int:
    return time.clock_gettime_ns(time.CLOCK_MONOTONIC)


def require(value: object, word: str) -> None:
    if not value:
        raise RuntimeError(word)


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


def load() -> ModuleType:
    path = A / "namespace_mechanics.py"
    require(hashlib.sha256(path.read_bytes()).hexdigest() == SUBJECT_SHA, "Actual subject changed")
    spec = importlib.util.spec_from_file_location("prior_debt_candidate_subject", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Actual candidate subject unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def measure(
    subject: ModuleType, parent: Path, root: Path, geometry: dict[str, Any]
) -> dict[str, Any]:
    whole_started = ns()
    owner = OwnedFastFDs(parent, root, subject)
    primary: BaseException | None = None
    result: dict[str, Any]
    progress = subject.NamespaceProgress()
    phase = "RESOURCE30_PREPARATION"
    prepared = None
    error: BaseException | None = None
    removed = None
    preparation_started = ns()
    preparation_ended = preparation_started
    namespace_started: int | None = None
    namespace_ended: int | None = None
    historical_syncs = None
    try:
        try:
            expected = subject.capture(
                owner.directory, uid=os.getuid(), gid=os.getgid(), active=owner.active
            )
            require(len(expected) == geometry["entry_count"], "Own geometry entry count differs")
            prepared = subject.settle_prior_debt(
                owner.directory,
                expected,
                uid=os.getuid(),
                gid=os.getgid(),
                active=owner.active,
                progress=progress,
            )
            # The same current-source physical recheck precedes the original
            # resource-to-namespace frontier; no extra walk is added inside2.
            prepared.recheck(owner.directory, uid=os.getuid(), gid=os.getgid(), active=owner.active)
            preparation_ended = ns()
            historical_syncs = progress.confirmed_directory_syncs
            owner.active()
            os.timerfd_settime_ns(owner.timer, initial=NAMESPACE_NS, interval=0)
            namespace_started = ns()
            phase = "NAMESPACE2"
            removed = subject.remove_entries(
                owner.directory,
                expected,
                uid=os.getuid(),
                gid=os.getgid(),
                active=owner.active,
                progress=progress,
                prepared=prepared,
            )
        except BaseException as caught:  # noqa: BLE001 -- Measured refusal is data, never fabricated cleanup success.
            error = primary = caught
            if namespace_started is None:
                preparation_ended = ns()
        finally:
            if namespace_started is not None:
                namespace_ended = ns()
        remaining = read_remaining(subject, owner.directory)
        result = {
            "mechanic_state": "COMPLETED" if error is None else "REFUSED_OR_EXPIRED",
            "failed_or_completed_phase": phase,
            "mechanic_error_type": type(error).__name__ if error is not None else None,
            "mechanic_error": str(error) if error is not None else None,
            "mechanic_removed_return": removed,
            "resource_preparation_elapsed_ns": preparation_ended - preparation_started,
            "namespace_subject_elapsed_ns_after_2s_rearm": (
                namespace_ended - namespace_started
                if namespace_started is not None and namespace_ended is not None
                else None
            ),
            "original_resource_bound_ns": RESOURCE_NS,
            "original_namespace_bound_ns": NAMESPACE_NS,
            "historical_directory_syncs_confirmed_before_2": historical_syncs,
            "own_historical_seals_prepared": prepared is not None,
            "original_progress": progress.public(),
            "remaining_entry_count_observed_after": len(remaining),
            "marker_still_present": "uncertainty.json" in remaining,
            "native_prior_pending_durability_settled": False,
            "native_cost_or_Root_profile_or_phase_claim": False,
            "no_subject_retry_or_second_2s_chunk": True,
            "per_operation_counts_or_timings": "NOT_INSTRUMENTED",
            "kernel_W_and_DATA_profile_scope": "OWN_FD_ADAPTER_ONLY_NOT_NATIVE_FULL_CONTEXT",
        }
    except BaseException as caught:
        primary = caught
        raise
    finally:
        owner.close(primary)
    result["whole_own_measurement_elapsed_ns_including_setup_postread_and_FD_retirement"] = (
        ns() - whole_started
    )
    return result


def main() -> None:
    raw = (A / "ANON-GEOMETRY.json").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == FIXTURE_SHA, "Observed geometry fixture changed")
    fixture = json.loads(raw)
    geometry = fixture["geometry"]
    subject = load()
    with tempfile.TemporaryDirectory(prefix="namespace-prior-debt-", dir="/scratch") as temp:
        parent = Path(temp)
        (parent / "r").mkdir()
        (parent / "d/test-runs").mkdir(parents=True)
        (parent / "s/stage").mkdir(parents=True)
        lock = parent / "d/test-runs/.runner.lock"
        lock.write_bytes(b"owned-control-lock")
        lock.chmod(0o600)
        root, ids, _paths = build(parent / "s/stage", geometry)
        shape = shape_report(geometry, ids)
        shape.pop("generated_sorted_sequence_node_ids")
        report = {
            "scope": "OWN_UID_X86_PRIOR_DEBT_CANDIDATE_NOT_NATIVE_ROOT_OR_PHASE",
            "subject_sha256": SUBJECT_SHA,
            "fixture_sha256": FIXTURE_SHA,
            "source_snapshot_metadata_sha256": geometry["snapshot_metadata_sha256"],
            "source_prior_pending_durability": fixture["prior_pending_durability"],
            "actual_uid_gid": [os.getuid(), os.getgid()],
            "actual_nofile_limits": list(resource.getrlimit(resource.RLIMIT_NOFILE)),
            "geometry": shape,
            "measurement": measure(subject, parent, root, geometry),
            "sys_setprofile_or_operation_counting": False,
            "original_fast_AST_and_real_six_edges_lock_timer": True,
            "baseline_V14_retained_not_rerun": True,
            "native_IO_or_cause_attribution": "UNKNOWN",
            "initial_fixture_parent_durability": "UNFLUSHED_OWN_SETUP_NOT_EXACT_NATIVE_DIRTY_SET",
            "fixture_teardown_is_not_subject_continuation": True,
        }
    print("NAMESPACE-PRIOR-DEBT-CANDIDATE " + json.dumps(report, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
