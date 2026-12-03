"""Actual-directory census/pruning controls. Product behavior is Linux-only and UNRUN.

The byte files here are census fixtures, not a claim that SQLite or daily checks completed.
Their original marker codec binds their contents; policy and actual filesystem effects are
checked independently. No extra retention rule or broad incomplete-file cleanup is tested.
"""

from __future__ import annotations

import errno
import hashlib
import os
from threading import Event, Thread
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.store import snapshot_census as census_module
from trader.store.snapshot_census import SnapshotDirectory
from trader.store.snapshots import (
    SnapshotBudget,
    SnapshotCancelledError,
    SnapshotDurabilityError,
    SnapshotError,
)
from trader_domain.backup_model import (
    CheckStatus,
    SnapshotKind,
    SnapshotMarker,
    encode_marker,
    marker_name,
    retention_plan,
    snapshot_name,
)
from trader_domain.clock import NS_PER_MS, ManualClock

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from trader.store.snapshot_census import PruneResult
    from trader_domain.backup_model import RetentionPlan, Snapshot


@pytest.fixture
def root(tmp_path: Path) -> Path:
    directory = tmp_path / "snapshot"
    directory.mkdir(mode=0o700)
    (directory / "recent_6h").mkdir(mode=0o700)
    return directory


def _budget(*, cancellation: Event | None = None) -> SnapshotBudget:
    clock = ManualClock(1_794_443_400_123 * NS_PER_MS)
    return SnapshotBudget(
        clock,
        clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
        Event() if cancellation is None else cancellation,
    )


def _snapshot(root: Path, instant: int, payload: bytes) -> tuple[Path, Path]:
    name = snapshot_name(SnapshotKind.RECENT_6H, instant)
    path = root / "recent_6h" / name
    path.write_bytes(payload)
    path.chmod(0o600)
    marker = SnapshotMarker(
        name,
        SnapshotKind.RECENT_6H,
        instant,
        len(payload),
        hashlib.sha256(payload).hexdigest(),
        CheckStatus.OK,
    )
    complete = path.with_name(marker_name(name))
    complete.write_bytes(encode_marker(marker))
    complete.chmod(0o600)
    return path, complete


def _five(root: Path) -> list[tuple[Path, Path]]:
    return [
        _snapshot(root, index * 21_600_000, f"copy-{index}".encode("ascii")) for index in range(5)
    ]


def _leaves(error: BaseException) -> list[BaseException]:
    if isinstance(error, BaseExceptionGroup):
        return [leaf for child in error.exceptions for leaf in _leaves(child)]
    return [error]


def test_census_and_retention_use_actual_artifacts_and_preserve_newest(root: Path) -> None:
    rows = _five(root)
    with SnapshotDirectory(root, owner_uid=os.geteuid()) as owner:
        result = owner.prune(_budget())
        assert len(result.census.complete) == 5
        assert len(result.kept) == 4
        assert result.removed_paths == (
            "snapshot/recent_6h/core-recent_6h-19700101T000000.000Z.db.complete",
            "snapshot/recent_6h/core-recent_6h-19700101T000000.000Z.db",
        )
        assert not rows[0][0].exists()
        assert not rows[0][1].exists()
        assert all(path.exists() for row in rows[1:] for path in row)
        assert owner.prune_debt is None
        assert len(owner.census(_budget()).complete) == 4


def test_unknown_names_and_directories_are_never_opened_for_content(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _snapshot(root, 0, b"kept")
    unknown = root / "foreign"
    unknown.mkdir(mode=0o700)
    protected = root / "recent_6h" / "bootstrap.blob"
    protected.write_bytes(b"must-not-read")
    protected.chmod(0o600)
    pending = root / "recent_6h" / ".core-recent_6h-19700101T000000.000Z.db.pending"
    pending.write_bytes(b"retained")
    pending.chmod(0o600)
    original = os.open

    def observed(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        assert os.fsdecode(path) not in {"foreign", str(unknown), "bootstrap.blob", pending.name}
        return original(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(os, "open", observed)
    with SnapshotDirectory(root, owner_uid=os.geteuid()) as owner:
        result = owner.prune(_budget())
        assert result.removed_paths == ()
        assert result.census.foreign == (
            "snapshot/foreign/",
            "snapshot/recent_6h/.core-recent_6h-19700101T000000.000Z.db.pending",
            "snapshot/recent_6h/bootstrap.blob",
        )
    assert pending.read_bytes() == b"retained"


def test_refused_marker_incomplete_file_symlink_and_hardlink_are_preserved(root: Path) -> None:
    damaged, marker = _snapshot(root, 0, b"held")
    marker.write_bytes(b"broken-marker")
    incomplete = root / "recent_6h" / "core-recent_6h-19700101T060000.000Z.db"
    incomplete.write_bytes(b"incomplete")
    incomplete.chmod(0o600)
    linked, _ = _snapshot(root, 43_200_000, b"two-names")
    alias = root / "recent_6h" / ".held-alias"
    os.link(linked, alias)
    (root / "daily").symlink_to(root / "recent_6h", target_is_directory=True)
    with SnapshotDirectory(root, owner_uid=os.geteuid()) as owner:
        result = owner.prune(_budget())
        assert result.removed_paths == ()
        assert result.census.incomplete == ("snapshot/recent_6h/" + incomplete.name,)
        assert len(result.census.refused) == 2
        assert "snapshot/daily" in result.census.foreign
        assert all(path.exists() for path in (damaged, marker, incomplete, linked, alias))


def test_marker_read_is_bounded_and_oversized_marker_holds_its_file(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshot, marker = _snapshot(root, 0, b"kept")
    marker.write_bytes(b"x" * 65_538)
    original = os.pread
    reads: list[int] = []

    def observed(fd: int, size: int, offset: int) -> bytes:
        if os.fstat(fd).st_ino == marker.stat().st_ino:
            reads.append(size)
        return original(fd, size, offset)

    monkeypatch.setattr(os, "pread", observed)
    with SnapshotDirectory(root, owner_uid=os.geteuid()) as owner:
        result = owner.prune(_budget())
        assert len(result.census.refused) == 1
        assert result.removed_paths == ()
        assert reads == [65_537]
    assert snapshot.exists()


def test_changed_selected_artifact_refuses_before_any_unlink(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = _five(root)
    original = retention_plan
    unlinks: list[str] = []
    actual_unlink = os.unlink

    def changed(snapshots: Sequence[Snapshot], *, cap_bytes: int) -> RetentionPlan:
        result = original(snapshots, cap_bytes=cap_bytes)
        rows[0][0].write_bytes(b"changed-after-census")
        return result

    def unlink(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes], *, dir_fd: int | None = None
    ) -> None:
        unlinks.append(os.fsdecode(path))
        actual_unlink(path, dir_fd=dir_fd)

    monkeypatch.setattr(census_module, "retention_plan", changed)
    monkeypatch.setattr(os, "unlink", unlink)
    with SnapshotDirectory(root, owner_uid=os.geteuid()) as owner:
        with pytest.raises(SnapshotError, match="identity"):
            owner.prune(_budget())
        assert unlinks == []
        assert owner.prune_debt is None
    assert all(marker.exists() for _, marker in rows)


def test_failed_marker_flush_retains_data_error_and_debt_without_next_mutation(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = _five(root)
    syncs: list[int] = []
    failure = OSError(errno.EIO, "actual directory flush boundary")

    def fsync(fd: int) -> None:
        syncs.append(fd)
        raise failure

    monkeypatch.setattr(os, "fsync", fsync)
    with SnapshotDirectory(root, owner_uid=os.geteuid()) as owner:
        with pytest.raises(SnapshotDurabilityError) as caught:
            owner.prune(_budget())
        assert caught.value.__cause__ is failure
        assert owner.last_error is caught.value
        assert owner.durability_failed
        debt = owner.prune_debt
        assert debt is not None
        assert debt.marker_removed
        assert not debt.marker_synced
        assert not debt.snapshot_removed
        assert not debt.snapshot_synced
        assert len(syncs) == 1
        assert rows[0][0].exists()
        assert not rows[0][1].exists()
        with pytest.raises(SnapshotError, match="poisoned"):
            owner.prune(_budget())
        assert len(syncs) == 1
        assert all(path.exists() for row in rows[1:] for path in row)


def test_cancellation_after_marker_flush_retains_honest_incomplete_file(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows, cancellation = _five(root), Event()
    original = os.fsync
    syncs: list[int] = []

    def fsync(fd: int) -> None:
        original(fd)
        syncs.append(fd)
        cancellation.set()

    monkeypatch.setattr(os, "fsync", fsync)
    with SnapshotDirectory(root, owner_uid=os.geteuid()) as owner:
        with pytest.raises(SnapshotCancelledError) as caught:
            owner.prune(_budget(cancellation=cancellation))
        debt = owner.prune_debt
        assert debt is not None
        assert debt.marker_removed
        assert debt.marker_synced
        assert not debt.snapshot_removed
        assert owner.last_error is caught.value
        assert not owner.durability_failed
        assert rows[0][0].exists()
        assert not rows[0][1].exists()
        assert len(syncs) == 1
        with pytest.raises(SnapshotError, match="unresolved"):
            owner.prune(_budget())


def test_original_kernel_root_lease_excludes_second_census_owner(root: Path) -> None:
    with (
        SnapshotDirectory(root, owner_uid=os.geteuid()),
        pytest.raises(BlockingIOError),
    ):
        SnapshotDirectory(root, owner_uid=os.geteuid())


def test_replaced_root_is_refused_without_traversing_replacement(root: Path) -> None:
    _snapshot(root, 0, b"original")
    with SnapshotDirectory(root, owner_uid=os.geteuid()) as owner:
        root.rename(root.with_name("retained-original"))
        root.mkdir(mode=0o700)
        with pytest.raises(SnapshotError, match="identity"):
            owner.census(_budget())


def test_operation_and_actual_close_errors_both_remain_visible(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = SnapshotDirectory(root, owner_uid=os.geteuid())
    held = owner._root.fd
    original = os.close
    closes: list[int] = []
    primary, cleanup = ValueError("original operation"), OSError(errno.EIO, "close failed")

    def close(fd: int) -> None:
        original(fd)
        closes.append(fd)
        if fd == held:
            raise cleanup

    monkeypatch.setattr(os, "close", close)
    with pytest.raises(BaseExceptionGroup) as caught, owner:
        raise primary
    assert _leaves(caught.value) == [primary, cleanup]
    with pytest.raises(OSError, match="close failed") as retained:
        owner.close()
    assert retained.value is cleanup
    assert closes == [held]


@pytest.mark.parametrize("boundary", ["pread", "close"])
def test_public_census_io_failure_stops_same_owner_prune_before_mutation(
    root: Path, monkeypatch: pytest.MonkeyPatch, boundary: str
) -> None:
    rows = _five(root)
    target = rows[0][0].stat().st_ino
    original_read, original_close = os.pread, os.close
    original_unlink, original_sync = os.unlink, os.fsync
    failure = OSError(errno.EIO, "actual census I/O boundary")
    mutations: list[str] = []
    raised = False

    def pread(fd: int, size: int, offset: int) -> bytes:
        nonlocal raised
        if boundary == "pread" and not raised and os.fstat(fd).st_ino == target:
            raised = True
            raise failure
        return original_read(fd, size, offset)

    def close(fd: int) -> None:
        nonlocal raised
        selected = boundary == "close" and not raised and os.fstat(fd).st_ino == target
        original_close(fd)
        if selected:
            raised = True
            raise failure

    def unlink(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes], *, dir_fd: int | None = None
    ) -> None:
        mutations.append("unlink")
        original_unlink(path, dir_fd=dir_fd)

    def fsync(fd: int) -> None:
        mutations.append("fsync")
        original_sync(fd)

    monkeypatch.setattr(os, "pread", pread)
    monkeypatch.setattr(os, "close", close)
    monkeypatch.setattr(os, "unlink", unlink)
    monkeypatch.setattr(os, "fsync", fsync)
    with SnapshotDirectory(root, owner_uid=os.geteuid()) as owner:
        with pytest.raises(OSError, match="actual census I/O boundary") as caught:
            owner.census(_budget())
        assert caught.value is failure
        assert owner.last_error is failure
        assert owner.durability_failed
        with pytest.raises(SnapshotError, match="poisoned"):
            owner.prune(_budget())
        assert mutations == []
        assert all(path.exists() for row in rows for path in row)


def test_public_census_cancel_plus_close_io_error_retains_group_and_stops_prune(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows, cancellation = _five(root), Event()
    target = rows[0][0].stat().st_ino
    original_read, original_close = os.pread, os.close
    original_unlink, original_sync = os.unlink, os.fsync
    cleanup = OSError(errno.EIO, "actual independent read-FD close failure")
    mutations: list[str] = []
    raised = False

    def pread(fd: int, size: int, offset: int) -> bytes:
        data = original_read(fd, size, offset)
        if os.fstat(fd).st_ino == target:
            cancellation.set()
        return data

    def close(fd: int) -> None:
        nonlocal raised
        selected = not raised and os.fstat(fd).st_ino == target
        original_close(fd)
        if selected:
            raised = True
            raise cleanup

    def unlink(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes], *, dir_fd: int | None = None
    ) -> None:
        mutations.append("unlink")
        original_unlink(path, dir_fd=dir_fd)

    def fsync(fd: int) -> None:
        mutations.append("fsync")
        original_sync(fd)

    monkeypatch.setattr(os, "pread", pread)
    monkeypatch.setattr(os, "close", close)
    monkeypatch.setattr(os, "unlink", unlink)
    monkeypatch.setattr(os, "fsync", fsync)
    with SnapshotDirectory(root, owner_uid=os.geteuid()) as owner:
        with pytest.raises(BaseExceptionGroup) as caught:
            owner.census(_budget(cancellation=cancellation))
        leaves = _leaves(caught.value)
        assert len(leaves) == 2
        assert isinstance(leaves[0], SnapshotCancelledError)
        assert leaves[1] is cleanup
        assert owner.last_error is caught.value
        assert owner.durability_failed
        with pytest.raises(SnapshotError, match="poisoned"):
            owner.prune(_budget())
        assert mutations == []
        assert all(path.exists() for row in rows for path in row)


def test_public_census_ordinary_cancellation_does_not_poison_same_owner(root: Path) -> None:
    _five(root)
    cancellation = Event()
    cancellation.set()
    with SnapshotDirectory(root, owner_uid=os.geteuid()) as owner:
        with pytest.raises(SnapshotCancelledError) as caught:
            owner.census(_budget(cancellation=cancellation))
        assert owner.last_error is caught.value
        assert not owner.durability_failed
        result = owner.prune(_budget())
        assert result.removed_paths == (
            "snapshot/recent_6h/core-recent_6h-19700101T000000.000Z.db.complete",
            "snapshot/recent_6h/core-recent_6h-19700101T000000.000Z.db",
        )


def _refuse_competing_calls(owner: SnapshotDirectory, expected: tuple[str, ...]) -> None:
    with pytest.raises(SnapshotError, match="already active"):
        owner.prune(_budget())
    with pytest.raises(SnapshotError, match="already active"):
        owner.census(_budget())
    with pytest.raises(SnapshotError, match="already active"):
        owner.close()
    assert owner.removed_paths == expected


def test_competing_calls_cannot_change_active_prune_effects_or_close_its_fd(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = _five(root)
    rows.append(_snapshot(root, 108_000_000, b"copy-5"))
    paused, release = Event(), Event()
    original = SnapshotDirectory._prune_one
    original_unlink = os.unlink
    actual_unlinks: list[str] = []
    outcomes: list[PruneResult | BaseException] = []
    wait_s = FUNCTIONAL_JOURNAL_WAIT_MS / 1_000

    def unlink(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes], *, dir_fd: int | None = None
    ) -> None:
        original_unlink(path, dir_fd=dir_fd)
        actual_unlinks.append("snapshot/recent_6h/" + os.fsdecode(path))

    def prune_one(
        owner: SnapshotDirectory,
        row: Snapshot,
        captured: census_module._Census,
        budget: SnapshotBudget,
    ) -> None:
        original(owner, row, captured, budget)
        if row.snapshot_id == rows[0][0].name:
            paused.set()
            if not release.wait(timeout=wait_s):
                raise TimeoutError("causal prune pause was not released")

    monkeypatch.setattr(SnapshotDirectory, "_prune_one", prune_one)
    monkeypatch.setattr(os, "unlink", unlink)
    with SnapshotDirectory(root, owner_uid=os.geteuid()) as owner:

        def run() -> None:
            try:
                outcomes.append(owner.prune(_budget()))
            except BaseException as error:  # noqa: BLE001 -- Retain the actual worker outcome until its physical join.
                outcomes.append(error)

        worker = Thread(target=run, name="snapshot-census-prune-control")
        worker.start()
        try:
            assert paused.wait(timeout=wait_s)
            first_effects = (
                "snapshot/recent_6h/core-recent_6h-19700101T000000.000Z.db.complete",
                "snapshot/recent_6h/core-recent_6h-19700101T000000.000Z.db",
            )
            first_observed = owner.removed_paths
            assert first_observed == first_effects
            _refuse_competing_calls(owner, first_effects)
        finally:
            release.set()
            worker.join(timeout=wait_s)
            assert not worker.is_alive()
        assert len(outcomes) == 1
        result = outcomes[0]
        if isinstance(result, BaseException):
            raise result
        assert result.removed_paths == (
            "snapshot/recent_6h/core-recent_6h-19700101T000000.000Z.db.complete",
            "snapshot/recent_6h/core-recent_6h-19700101T000000.000Z.db",
            "snapshot/recent_6h/core-recent_6h-19700101T060000.000Z.db.complete",
            "snapshot/recent_6h/core-recent_6h-19700101T060000.000Z.db",
        )
        assert owner.removed_paths == result.removed_paths
        assert tuple(actual_unlinks) == result.removed_paths
        assert all(not path.exists() for row in rows[:2] for path in row)
        assert all(path.exists() for row in rows[2:] for path in row)
