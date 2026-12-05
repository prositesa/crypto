"""Original per-trial lab origin survives actual FULL commit, retirement and Store reopen."""

from pathlib import Path
from typing import Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_lab_ledger import delivery
from tests.unit.store import test_lab as lab_fixtures
from tests.unit.store.test_lab import batch, outcomes
from trader.learn.lab.jobs import LabCoordinator
from trader.learn.lab.spool import FileLabSpool
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.repos.base import RepositoryError
from trader.store.repos.lab import LabRepository
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.lab_ledger import MAX_GRID_POINTS, FailedTrial, RunEntry, TrialDelivery
from trader_domain.lab_records import ExperimentRecord, RunSeal

BYTE_ALLOCATION = 1024 * 1024
lab_migration = lab_fixtures.lab_migration
lab_owner = lab_fixtures.lab_owner


def test_original_outcome_seal_event_and_ingest_anchor_survive_retirement_and_reopen(
    lab_owner: WriterThread, data_dir: Path, clock: ManualClock
) -> None:
    repository, registered = LabRepository(lab_owner), batch()
    spool_root = data_dir / "original-inputs"
    spool_root.mkdir(mode=0o700)
    retired: list[str] = []

    def retire_results(_batch: object) -> None:
        retired.append(registered.batch_id)

    spool = FileLabSpool(
        spool_root,
        max_batch_bytes=BYTE_ALLOCATION,
        max_job_bytes=BYTE_ALLOCATION,
        max_failure_bytes=BYTE_ALLOCATION,
        retire_results=retire_results,
    )
    coordinator = LabCoordinator(repository, spool)
    coordinator.start(registered)
    original = outcomes()
    timestamp = clock.now_utc_ns()
    result = repository.ingest(registered.batch_id, original)
    anchor = lab_owner.call(lambda writer: AuditLog(writer, clock).head())
    stored = lab_owner.call(
        lambda writer: writer.query(
            "SELECT event_id,entry_json FROM lab_trial_event WHERE audit_seq=?", (anchor.sequence,)
        )
    )
    events = {
        RunEntry.from_bytes(str(row[1]).encode("ascii")).job.trial_ref: row[0] for row in stored
    }
    clock.advance_ns(1)
    assert coordinator.recover() == (result,)
    assert retired == [registered.batch_id]
    assert not (spool_root / registered.batch_id).exists()
    later = lab_owner.call(lambda writer: AuditLog(writer, clock).head())
    assert later.sequence > anchor.sequence
    assert later.row_hash != anchor.row_hash
    before_close = tuple(
        repository.origin_for(
            registered.batch_id,
            item.job.trial_ref,
            max_records=len(item.records) if isinstance(item, TrialDelivery) else 0,
            max_bytes=BYTE_ALLOCATION,
        )
        for item in original
    )
    assert lab_owner.call(lambda writer: AuditLog(writer, clock).head()) == later
    lab_owner.close()
    clock.advance_ns(1)
    restarted = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        reopened = LabRepository(restarted)
        for item, prior in zip(original, before_close, strict=True):
            restored = reopened.origin_for(
                registered.batch_id,
                item.job.trial_ref,
                max_records=len(item.records) if isinstance(item, TrialDelivery) else 0,
                max_bytes=BYTE_ALLOCATION,
            )
            assert restored == prior
            assert restored.event_id == events[item.job.trial_ref]
            assert restored.ingest_audit == anchor
            assert restored.ingested_utc_ns == timestamp
            assert restored.outcome.canonical_bytes() == item.canonical_bytes()
            assert restored.entry.job == item.job
            if isinstance(item, TrialDelivery):
                assert isinstance(restored.outcome, TrialDelivery)
                assert restored.outcome.seal == item.seal
                assert restored.entry.seal_sha256 == item.seal.sha256
        assert reopened.get(registered.batch_id).result == result
    finally:
        restarted.close()


@pytest.mark.parametrize("terminal", ["FAILED", "ABORTED"])
def test_stored_failed_or_aborted_outcome_has_its_original_per_trial_origin(
    lab_owner: WriterThread,
    data_dir: Path,
    clock: ManualClock,
    terminal: Literal["FAILED", "ABORTED"],
) -> None:
    registered, repository = batch(), LabRepository(lab_owner)
    repository.register(registered)
    failed = FailedTrial(job=registered.jobs[1], outcome=terminal, reason="original worker outcome")
    repository.ingest(registered.batch_id, (delivery(registered.jobs[0]), failed))
    anchor = lab_owner.call(lambda writer: AuditLog(writer, clock).head())
    repository.stage(registered.batch_id, "DONE")
    repository.stage(registered.batch_id, "RETIRED")
    original = repository.origin_for(
        registered.batch_id, failed.job.trial_ref, max_records=0, max_bytes=BYTE_ALLOCATION
    )
    lab_owner.close()
    reopened_owner = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        restored = LabRepository(reopened_owner).origin_for(
            registered.batch_id, failed.job.trial_ref, max_records=0, max_bytes=BYTE_ALLOCATION
        )
        assert restored == original
        assert restored.outcome == failed
        assert restored.ingest_audit == anchor
        assert restored.entry.seal_sha256 is None
    finally:
        reopened_owner.close()


def test_original_complete_envelope_is_read_across_bounded_record_pages(
    lab_owner: WriterThread,
) -> None:
    assert MAX_GRID_POINTS == 81  # Keep the extra records crossing the original page boundary.
    registered, repository = batch(), LabRepository(lab_owner)
    original = delivery(registered.jobs[0])
    extra = tuple(
        ExperimentRecord(
            experiment_ref=original.job.experiment.experiment_ref,
            trial_ref=original.job.trial_ref,
            sequence=len(original.records) + index,
            context=original.job.context,
            spec_sha256=original.job.experiment.digest(),
        )
        for index in range(MAX_GRID_POINTS)
    )
    records = (*original.records, *extra)
    expanded = TrialDelivery(
        job=original.job,
        manifest=original.manifest,
        records=records,
        seal=RunSeal.build(original.job, original.manifest, records),
    )
    repository.register(registered)
    repository.ingest(registered.batch_id, (expanded, outcomes()[1]))
    restored = repository.origin_for(
        registered.batch_id,
        expanded.job.trial_ref,
        max_records=len(records),
        max_bytes=BYTE_ALLOCATION,
    )
    assert restored.outcome == expanded
    assert isinstance(restored.outcome, TrialDelivery)
    assert restored.outcome.seal.record_count == len(records)


def test_uncommitted_or_unregistered_trial_cannot_get_an_invented_origin(
    lab_owner: WriterThread,
) -> None:
    repository, registered = LabRepository(lab_owner), batch()
    repository.register(registered)
    with pytest.raises(RepositoryError, match="LAB_ORIGIN_NOT_COMMITTED"):
        repository.origin_for(
            registered.batch_id,
            registered.jobs[0].trial_ref,
            max_records=0,
            max_bytes=BYTE_ALLOCATION,
        )
    with pytest.raises(RepositoryError, match="LAB_ORIGIN_JOB_REQUIRED"):
        repository.origin_for(
            registered.batch_id, "not-registered", max_records=0, max_bytes=BYTE_ALLOCATION
        )


def test_row_and_byte_allocations_refuse_instead_of_truncating_original_outcome(
    lab_owner: WriterThread,
) -> None:
    repository, registered = LabRepository(lab_owner), batch()
    repository.register(registered)
    original = outcomes()
    repository.ingest(registered.batch_id, original)
    with pytest.raises(RepositoryError, match="LAB_ORIGIN_RECORD_LIMIT"):
        repository.origin_for(
            registered.batch_id,
            original[0].job.trial_ref,
            max_records=1,
            max_bytes=BYTE_ALLOCATION,
        )
    with pytest.raises(RepositoryError, match="LAB_ORIGIN_BYTE_LIMIT"):
        repository.origin_for(
            registered.batch_id,
            original[0].job.trial_ref,
            max_records=2,
            max_bytes=1,
        )
    assert (
        repository.origin_for(
            registered.batch_id,
            original[0].job.trial_ref,
            max_records=2,
            max_bytes=BYTE_ALLOCATION,
        ).outcome
        == original[0]
    )
