"""Pure FN27 retention planning for verified snapshots; no file or database I/O."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

DEFAULT_CAP_BYTES: Final = 50 * 1024**3
KIND_LIMITS: Final = {
    "RECENT_6H": 4,
    "DAILY": 14,
    "WEEKLY": 8,
    "PRE_ACTIVATION": 5,
}
_ID: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")


class SnapshotKind(StrEnum):
    RECENT_6H = "RECENT_6H"
    DAILY = "DAILY"
    WEEKLY = "WEEKLY"
    PRE_ACTIVATION = "PRE_ACTIVATION"


def _verified_flag(value: object) -> None:
    if type(value) is not bool:
        raise TypeError("completion and quick_check flags must be native booleans")
    if not value:
        raise ValueError("an unverified snapshot is not retention eligible")


@dataclass(frozen=True, slots=True)
class Snapshot:
    snapshot_id: str
    kind: SnapshotKind
    created_utc_ms: int
    size_bytes: int
    complete: bool
    quick_check_ok: bool

    def __post_init__(self) -> None:
        if type(self.snapshot_id) is not str or _ID.fullmatch(self.snapshot_id) is None:
            raise ValueError("snapshot id must be a bounded identifier")
        if type(self.kind) is not SnapshotKind:
            raise TypeError("a native snapshot kind is required")
        if type(self.created_utc_ms) is not int or self.created_utc_ms < 0:
            raise ValueError("created_utc_ms must be a non-negative native integer")
        if type(self.size_bytes) is not int or self.size_bytes <= 0:
            raise ValueError("size_bytes must be a positive native integer")
        _verified_flag(self.complete)
        _verified_flag(self.quick_check_ok)


@dataclass(frozen=True, slots=True)
class RetentionPlan:
    keep: tuple[Snapshot, ...]
    prune: tuple[Snapshot, ...]
    bytes_kept: int

    def __post_init__(self) -> None:
        if type(self.keep) is not tuple or type(self.prune) is not tuple:
            raise TypeError("retention rows must be tuples")
        if any(type(snapshot) is not Snapshot for snapshot in (*self.keep, *self.prune)):
            raise TypeError("every retention row must be a Snapshot")
        if type(self.bytes_kept) is not int or self.bytes_kept < 0:
            raise ValueError("bytes_kept must be a non-negative native integer")
        if self.bytes_kept != sum(snapshot.size_bytes for snapshot in self.keep):
            raise ValueError("bytes_kept does not match the retained snapshots")
        if {snapshot.snapshot_id for snapshot in self.keep} & {
            snapshot.snapshot_id for snapshot in self.prune
        }:
            raise ValueError("a snapshot cannot be both kept and pruned")


def retention_plan(
    snapshots: Sequence[Snapshot], *, cap_bytes: int = DEFAULT_CAP_BYTES
) -> RetentionPlan:
    """Choose safe deletions, always retaining the newest of every kind within the cap."""
    if type(cap_bytes) is not int or cap_bytes <= 0:
        raise ValueError("cap_bytes must be a positive native integer")
    if any(type(snapshot) is not Snapshot for snapshot in snapshots):
        raise TypeError("every snapshot must be a validated Snapshot")
    if len({snapshot.snapshot_id for snapshot in snapshots}) != len(snapshots):
        raise ValueError("duplicate snapshot id")
    kept: list[Snapshot] = []
    pruned: list[Snapshot] = []
    protected: set[str] = set()
    for kind in SnapshotKind:
        rows = sorted(
            (snapshot for snapshot in snapshots if snapshot.kind is kind),
            key=lambda snapshot: (-snapshot.created_utc_ms, snapshot.snapshot_id),
        )
        if not rows:
            continue
        protected.add(rows[0].snapshot_id)
        kept.extend(rows[: KIND_LIMITS[kind.value]])
        pruned.extend(rows[KIND_LIMITS[kind.value] :])
    total = sum(snapshot.size_bytes for snapshot in kept)
    if total > cap_bytes:
        overflow = sorted(
            kept,
            key=lambda snapshot: (snapshot.created_utc_ms, snapshot.snapshot_id),
        )
        for snapshot in overflow:
            if total <= cap_bytes:
                break
            if snapshot.snapshot_id in protected:
                continue
            kept.remove(snapshot)
            pruned.append(snapshot)
            total -= snapshot.size_bytes
    if total > cap_bytes:
        raise ValueError("newest of a kind exceeds the retention cap")
    kept.sort(
        key=lambda snapshot: (
            snapshot.kind.value,
            -snapshot.created_utc_ms,
            snapshot.snapshot_id,
        )
    )
    pruned.sort(key=lambda snapshot: (snapshot.created_utc_ms, snapshot.snapshot_id))
    return RetentionPlan(tuple(kept), tuple(pruned), total)
