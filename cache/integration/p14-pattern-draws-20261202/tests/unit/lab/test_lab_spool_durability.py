"""A failed directory barrier must be retried even when its name already changed."""

from __future__ import annotations

import errno
import os
import stat
from typing import TYPE_CHECKING

import pytest

from tests.unit.store.test_lab import batch
from trader.learn.lab.spool import FileLabSpool
from trader_domain.lab_ledger import FailedTrial

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


def spool(directory: Path) -> FileLabSpool:
    directory.mkdir(mode=0o700)
    return FileLabSpool(
        directory,
        max_batch_bytes=100_000,
        max_job_bytes=100_000,
        max_failure_bytes=100_000,
        retire_results=lambda _: None,
    )


def fail_first_barrier(
    monkeypatch: pytest.MonkeyPatch, directory: Path, ready: Callable[[], bool]
) -> list[int]:
    original = os.fsync
    attempts: list[int] = []

    def barrier(descriptor: int) -> None:
        info = os.fstat(descriptor)
        if (
            stat.S_ISDIR(info.st_mode)
            and directory.exists()
            and info.st_ino == directory.stat().st_ino
            and ready()
        ):
            attempts.append(descriptor)
            if len(attempts) == 1:
                raise OSError(errno.EIO, "injected directory barrier failure")
        original(descriptor)

    monkeypatch.setattr(os, "fsync", barrier)
    return attempts


@pytest.mark.parametrize("point", ["parent_entry", "ready_entry", "failure_entry"])
def test_actual_publication_retries_its_failed_directory_barrier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, point: str
) -> None:
    root = tmp_path / "spool"
    current = batch()
    storage = spool(root)
    child = root / current.batch_id
    failure = FailedTrial(job=current.jobs[0], outcome="FAILED", reason="WORKER_EXIT")
    if point == "failure_entry":
        storage.stage(current)
        target = child
        marker = child / (current.jobs[0].digest() + ".failed")
    elif point == "ready_entry":
        target = child
        marker = child / "batch.ready"
    else:
        target = root
        marker = child
    attempts = fail_first_barrier(monkeypatch, target, marker.exists)

    def publish() -> None:
        if point == "failure_entry":
            storage.record_failure(current.batch_id, failure)
        else:
            storage.stage(current)

    with pytest.raises(OSError, match="injected directory barrier failure"):
        publish()
    publish()
    assert len(attempts) >= 2
    assert storage.batch(current.batch_id) == current
    if point == "failure_entry":
        assert storage.failures(current.batch_id) == (failure,)


def test_absent_retirement_retries_failed_parent_barrier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "spool"
    current = batch()
    storage = spool(root)
    storage.stage(current)
    attempts = fail_first_barrier(monkeypatch, root, lambda: not (root / current.batch_id).exists())
    with pytest.raises(OSError, match="injected directory barrier failure"):
        storage.retire(current.batch_id)
    assert not (root / current.batch_id).exists()
    storage.retire(current.batch_id)
    assert len(attempts) == 2
