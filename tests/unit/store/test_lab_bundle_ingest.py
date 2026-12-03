"""Actual spool, sealed worker file and FULL Store commit/reopen boundaries."""

from __future__ import annotations

import errno
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_lab_ledger import delivery
from tests.unit.lab.test_lab_spool_durability import fail_first_barrier
from tests.unit.store.test_lab import batch, lab_migration, lab_owner
from trader.learn.lab.ingest import (
    LabBundleIngest,
    PendingLabOutputsError,
    retire_bundle_outputs,
)
from trader.learn.lab.jobs import LabCoordinator
from trader.learn.lab.spool import FileLabSpool
from trader.store import core_database_settings
from trader.store.repos.lab import LabRepository, RegisteredBatch
from trader.store.writer_thread import WriterThread
from trader_domain.lab_bundle import JobBundle
from trader_domain.lab_ledger import FailedTrial
from trader_lab.bundle import write_bundle

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.clock import ManualClock
    from trader_domain.lab_spec import JobSpec

__all__ = ["lab_migration", "lab_owner"]

MAX_BYTES = 100_000
MAX_RECORDS = 32


def parts(
    owner: WriterThread, inputs: Path, outputs: Path
) -> tuple[LabRepository, FileLabSpool, LabCoordinator, LabBundleIngest]:
    repo = LabRepository(owner)

    def retire(current: RegisteredBatch) -> None:
        # Observe the actual committed transaction before any output is removed.
        assert repo.get(current.batch_id).result is not None
        retire_bundle_outputs(outputs, current, max_bundle_bytes=MAX_BYTES, max_records=MAX_RECORDS)

    spool = FileLabSpool(
        inputs,
        max_batch_bytes=MAX_BYTES,
        max_job_bytes=MAX_BYTES,
        max_failure_bytes=MAX_BYTES,
        retire_results=retire,
    )
    coordinator = LabCoordinator(repo, spool)
    ingest = LabBundleIngest(
        spool,
        coordinator,
        outputs,
        max_bundle_bytes=MAX_BYTES,
        max_records=MAX_RECORDS,
        check_budget=lambda: None,
    )
    return repo, spool, coordinator, ingest


def publish(outputs: Path, current: RegisteredBatch, job: JobSpec) -> Path:
    directory = outputs / current.batch_id / job.digest()
    directory.mkdir(parents=True)
    actual = delivery(job)
    return write_bundle(
        directory,
        JobBundle(actual.job, actual.manifest, actual.records, actual.seal),
        max_bytes=MAX_BYTES,
    )


def failed(spool: FileLabSpool, current: RegisteredBatch, job: JobSpec) -> None:
    spool.record_failure(
        current.batch_id, FailedTrial(job=job, outcome="FAILED", reason="WORKER_EXIT")
    )


def test_real_sealed_output_and_durable_failure_commit_before_files_retire(
    lab_owner: WriterThread, tmp_path: Path
) -> None:
    inputs, outputs = tmp_path / "inputs", tmp_path / "outputs"
    inputs.mkdir(mode=0o700)
    outputs.mkdir(mode=0o700)
    repo, spool, coordinator, ingest = parts(lab_owner, inputs, outputs)
    current = coordinator.start(batch())
    path = publish(outputs, current, current.jobs[0])
    failed(spool, current, current.jobs[1])
    result = ingest.finish(current.batch_id)
    assert (result.completed, result.failed, result.global_trial_count) == (1, 1, 2)
    progress = repo.get(current.batch_id)
    assert progress.result == result
    assert progress.stages == ("SPOOLED", "DONE", "RETIRED")
    assert not path.exists()
    assert not (inputs / current.batch_id).exists()
    assert not (outputs / current.batch_id).exists()
    assert ingest.finish(current.batch_id) == result


def test_missing_job_keeps_real_completed_output_without_a_partial_transaction(
    lab_owner: WriterThread, tmp_path: Path
) -> None:
    inputs, outputs = tmp_path / "inputs", tmp_path / "outputs"
    inputs.mkdir(mode=0o700)
    outputs.mkdir(mode=0o700)
    repo, _, coordinator, ingest = parts(lab_owner, inputs, outputs)
    current = coordinator.start(batch())
    path = publish(outputs, current, current.jobs[0])
    with pytest.raises(PendingLabOutputsError) as caught:
        ingest.finish(current.batch_id)
    assert caught.value.jobs == (current.jobs[1].digest(),)
    assert repo.get(current.batch_id).result is None
    assert path.is_file()
    assert (inputs / current.batch_id / "batch.ready").is_file()


@pytest.mark.parametrize("retry_path", ["finish", "recover"])
def test_files_and_receipts_survive_commit_crash_then_actual_store_reopens_once(
    lab_owner: WriterThread,
    data_dir: Path,
    clock: ManualClock,
    tmp_path: Path,
    retry_path: str,
) -> None:
    inputs, outputs = tmp_path / "inputs", tmp_path / "outputs"
    inputs.mkdir(mode=0o700)
    outputs.mkdir(mode=0o700)
    repo, spool, coordinator, ingest = parts(lab_owner, inputs, outputs)
    current = coordinator.start(batch())
    path = publish(outputs, current, current.jobs[0])
    failed(spool, current, current.jobs[1])

    def crash() -> None:
        raise RuntimeError("after durable commit")

    with pytest.raises(RuntimeError, match="after durable commit"):
        ingest.finish(current.batch_id, after_commit=crash)
    committed = repo.get(current.batch_id).result
    assert committed is not None
    assert path.is_file()
    assert len(spool.failures(current.batch_id)) == 1
    lab_owner.close()
    reopened = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        recovered, _, fresh, new_ingest = parts(reopened, inputs, outputs)
        if retry_path == "finish":
            assert new_ingest.finish(current.batch_id) == committed
        else:
            assert fresh.recover() == (committed,)
        assert fresh.recover() == ()
        assert new_ingest.finish(current.batch_id) == committed
        assert recovered.get(current.batch_id).result == committed
        assert len(recovered.trial_keys()) == 2
        assert not path.exists()
    finally:
        reopened.close()


def test_all_failed_jobs_are_ledgered_even_when_no_worker_output_directory_exists(
    lab_owner: WriterThread, tmp_path: Path
) -> None:
    inputs, outputs = tmp_path / "inputs", tmp_path / "absent-outputs"
    inputs.mkdir(mode=0o700)
    repo, spool, coordinator, ingest = parts(lab_owner, inputs, outputs)
    current = coordinator.start(batch())
    for job in current.jobs:
        failed(spool, current, job)
    result = ingest.finish(current.batch_id)
    assert (result.completed, result.failed, result.global_trial_count) == (0, 2, 2)
    assert repo.get(current.batch_id).result == result
    assert not outputs.exists()


@pytest.mark.parametrize("fault", ["truncated", "different_job", "both_outcomes"])
def test_real_worker_boundary_refuses_bad_delivery_before_store_ingest(
    lab_owner: WriterThread, tmp_path: Path, fault: str
) -> None:
    inputs, outputs = tmp_path / "inputs", tmp_path / "outputs"
    inputs.mkdir(mode=0o700)
    outputs.mkdir(mode=0o700)
    repo, spool, coordinator, ingest = parts(lab_owner, inputs, outputs)
    current = coordinator.start(batch())
    path = publish(outputs, current, current.jobs[0])
    failed(spool, current, current.jobs[1])
    if fault == "truncated":
        path.write_bytes(path.read_bytes()[:-1])
    elif fault == "different_job":
        other = delivery(current.jobs[1])
        path.write_bytes(
            b"".join(JobBundle(other.job, other.manifest, other.records, other.seal).lines())
        )
    else:
        failed(spool, current, current.jobs[0])
    with pytest.raises(ValueError, match=r"bundle|registered job"):
        ingest.finish(current.batch_id)
    assert repo.get(current.batch_id).result is None
    assert path.exists()


def test_foreign_output_is_preserved_and_cleanup_failure_keeps_committed_result(
    lab_owner: WriterThread, tmp_path: Path
) -> None:
    inputs, outputs = tmp_path / "inputs", tmp_path / "outputs"
    inputs.mkdir(mode=0o700)
    outputs.mkdir(mode=0o700)
    repo, spool, coordinator, ingest = parts(lab_owner, inputs, outputs)
    current = coordinator.start(batch())
    path = publish(outputs, current, current.jobs[0])
    foreign = path.parent / "foreign.txt"
    foreign.write_bytes(b"preserve other work")
    failed(spool, current, current.jobs[1])
    with pytest.raises(OSError, match="Directory not empty") as caught:
        ingest.finish(current.batch_id)
    assert caught.value.errno == errno.ENOTEMPTY
    committed = repo.get(current.batch_id).result
    assert committed is not None
    assert foreign.read_bytes() == b"preserve other work"
    assert (inputs / current.batch_id / "batch.ready").is_file()
    foreign.unlink()  # This control owns the injected file, unlike product cleanup.
    assert coordinator.recover() == (committed,)
    assert coordinator.recover() == ()


def test_output_retirement_retries_the_failed_root_directory_barrier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outputs = tmp_path / "outputs"
    outputs.mkdir(mode=0o700)
    current = batch()
    publish(outputs, current, current.jobs[0])
    attempts = fail_first_barrier(
        monkeypatch, outputs, lambda: not (outputs / current.batch_id).exists()
    )

    def retire() -> None:
        retire_bundle_outputs(outputs, current, max_bundle_bytes=MAX_BYTES, max_records=MAX_RECORDS)

    with pytest.raises(OSError, match="injected directory barrier failure"):
        retire()
    retire()
    assert len(attempts) == 2
