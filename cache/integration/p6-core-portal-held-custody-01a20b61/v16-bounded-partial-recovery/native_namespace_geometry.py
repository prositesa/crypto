"""Read-only namespace geometry and restored-DATA metadata; no retirement authority."""

from __future__ import annotations

# ruff: noqa: INP001, ANN401 -- CACHE adapters to the original reviewed native modules.
import errno
import hashlib
import json
import os
import resource
import stat
import time
from collections import Counter
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

MARKER = "uncertainty.json"
KIND_DIRECTORY, KIND_REGULAR, KIND_SYMLINK = 0, 1, 2


def require(value: object, word: str) -> None:
    if not value:
        raise ValueError(word)


def canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def observe_namespace(
    namespace: Any,
    directory: int,
    *,
    uid: int,
    gid: int,
    active: Callable[[], None],
) -> dict[str, Any]:
    """Use the ORIGINAL N1 capture; expose topology only, never captured names or payloads."""
    active()
    before = namespace.identity(os.fstat(directory))
    require(
        stat.S_ISDIR(before[2]) and (before[3], before[4]) == (uid, gid),
        "GEOMETRY_ROOT_PROFILE_CHANGED",
    )
    snapshot = namespace.capture(directory, uid=uid, gid=gid, active=active)
    active()
    after = namespace.identity(os.fstat(directory))
    require(after == before, "GEOMETRY_ROOT_CHANGED_DURING_CAPTURE")
    names = sorted(snapshot)
    ids = {name: index for index, name in enumerate(names, start=1)}
    nodes: list[list[int]] = []
    widths: Counter[int] = Counter()
    depths: Counter[int] = Counter()
    kinds: Counter[int] = Counter()
    for name in names:
        active()
        parent = name.rpartition("/")[0]
        parent_id = ids[parent] if parent else 0
        mode = snapshot[name][2]
        if stat.S_ISDIR(mode):
            kind = KIND_DIRECTORY
        elif stat.S_ISREG(mode):
            kind = KIND_REGULAR
        else:
            require(stat.S_ISLNK(mode), "ORIGINAL_CAPTURE_RETURNED_UNKNOWN_KIND")
            kind = KIND_SYMLINK
        depth = name.count("/") + 1
        nodes.append([ids[name], parent_id, kind, depth])
        widths[parent_id] += 1
        depths[depth] += 1
        kinds[kind] += 1
    directories = [0, *(node[0] for node in nodes if node[2] == KIND_DIRECTORY)]
    removal = [
        ids[name]
        for name in sorted(snapshot, key=lambda name: (-name.count("/"), name))
        if name != MARKER
    ]
    digest = hashlib.sha256(canonical([[name, list(snapshot[name])] for name in names])).hexdigest()
    active()
    require(namespace.identity(os.fstat(directory)) == before, "GEOMETRY_ROOT_CHANGED")
    return {
        "state": "OBSERVED_AT_READ_ORIGINAL_CAPTURE_GUARDS",
        "root_stat": list(before),
        "entry_count": len(snapshot),
        "snapshot_metadata_sha256": digest,
        "hash_domain": "canonical_ASCII_sorted_relative_name_and_stat9_rows_NO_payload",
        "root_node_id": 0,
        "node_columns": ["id", "parent_id", "kind", "depth"],
        "kind_codes": {
            "directory": KIND_DIRECTORY,
            "regular": KIND_REGULAR,
            "symlink": KIND_SYMLINK,
        },
        "nodes": nodes,
        "directory_direct_widths": [[node, widths[node]] for node in directories],
        "depth_histogram": [[depth, depths[depth]] for depth in sorted(depths)],
        "kind_counts": [[kind, kinds[kind]] for kind in sorted(kinds)],
        "original_sorted_removal_sequence_excluding_marker": removal,
        "marker_present": MARKER in snapshot,
        "marker_node_id": ids.get(MARKER),
        "relative_filenames_or_symlink_targets_output": False,
        "snapshot_is_not_a_deletion_or_durability_census": True,
    }


def observe_restored_data(
    core: Any,
    root: int,
    data: int,
    basis: Mapping[str, Any],
    *,
    active: Callable[[], None],
) -> dict[str, Any]:
    """Original public data_before record, same DATA FD and original legacy inventory."""
    require(
        basis["disposition"] == "LEGACY"
        and basis["reader_witness"] is None
        and basis["xattr_names"] == [],
        "ORIGINAL_LEGACY_DATA_BASIS_CHANGED",
    )
    old = basis["stat"]
    expected = core.DataBefore(
        old["dev"],
        old["ino"],
        old["uid"],
        old["gid"],
        old["mode"],
        basis["entry_count"],
        basis["entry_metadata_sha256"],
        tuple(basis["xattr_names"]),
    )
    active()
    before = core.identity(os.fstat(data))
    named = core.identity(os.stat("data", dir_fd=root, follow_symlinks=False))
    require(before == named, "RESTORED_DATA_NAMED_HELD_CHANGED")
    require(
        before[:5] == (expected.dev, expected.ino, expected.mode, expected.uid, expected.gid),
        "RESTORED_DATA_ATTRIBUTES_OR_BIRTH_CHANGED",
    )
    legacy = core.recheck_legacy(data, expected, {}, active=active)
    active()
    after = core.identity(os.fstat(data))
    require(
        after == before == core.identity(os.stat("data", dir_fd=root, follow_symlinks=False)),
        "RESTORED_DATA_CHANGED_DURING_READ",
    )
    return {
        "state": "OBSERVED_RESTORED_ATTRIBUTES_AND_ORIGINAL_LEGACY_HASH",
        "stat_before": list(before),
        "stat_after": list(after),
        "legacy": legacy,
        "payload_read": False,
        "metadata_write": False,
    }


def _fd_count(active: Callable[[], None]) -> dict[str, Any]:
    names = os.listdir("/proc/self/fd")  # noqa: PTH208 -- Transient numeric kernel FD enumeration, no target resolution.
    observed = closed = 0
    unknown: list[dict[str, int | None]] = []
    for name in names:
        active()
        require(name.isdecimal(), "OWN_FD_ENUMERATION_NOT_NUMERIC")
        try:
            os.fstat(int(name))
        except OSError as error:
            if error.errno == errno.EBADF:
                closed += 1  # Includes the closed directory enumerator, not an open-FD claim.
            else:
                unknown.append({"errno": error.errno})
        else:
            observed += 1
    return {
        "open_fd_observed_count": observed,
        "enumerated_then_closed_count": closed,
        "unknown_reads": unknown,
        "scope": "OWN_NUMERIC_FDS_AT_READ_NOT_ATOMIC_OR_PEAK_NO_TARGETS",
    }


def observe_limits(*, active: Callable[[], None]) -> dict[str, Any]:
    active()
    started = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
    limits = resource.getrlimit(resource.RLIMIT_NOFILE)
    fds = _fd_count(active)
    try:
        load: dict[str, Any] = {"state": "OBSERVED_AT_READ", "values": list(os.getloadavg())}
    except (OSError, NotImplementedError) as error:
        load = {
            "state": "UNOBSERVED",
            "error_type": type(error).__name__,
            "errno": getattr(error, "errno", None),
        }
    active()
    ended = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
    return {
        "read_started_monotonic_ns": started,
        "read_ended_monotonic_ns": ended,
        "RLIMIT_NOFILE": {
            "soft": limits[0],
            "hard": limits[1],
            "infinity_constant": resource.RLIM_INFINITY,
        },
        "fd_counts": fds,
        "public_load": load,
        "no_peak_or_cost_causality_claim": True,
    }
