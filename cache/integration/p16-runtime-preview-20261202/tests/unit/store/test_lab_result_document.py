"""Original batch documents share the existing lab FULL commit and restart path.

These synthetic documents and sealed trials test custody, not strategy acceptance.
"""

import hashlib
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.test_lab import lab_migration, lab_owner, outcomes
from tests.unit.store.test_lab_registration_source import with_source
from trader.store import core_database_settings
from trader.store.audit_db import AuditHead, AuditLog
from trader.store.repos.base import RepositoryConflictError
from trader.store.repos.lab import LabRepository, RegisteredBatch
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.lab_result_document import BatchResultDocument
from trader_domain.lab_spec import RegistrationSource

__all__ = ["lab_migration", "lab_owner"]


def document(batch: RegisteredBatch, *, result_ref: str = "result-a") -> BatchResultDocument:
    assert batch.source is not None
    data = canonical_bytes({"result": result_ref, "synthetic": True})
    return BatchResultDocument.for_inputs(
        batch_id=batch.batch_id,
        source=batch.source,
        outcomes=outcomes(),
        document=RegistrationSource(
            kind="SYNTHETIC_BATCH_RESULT",
            ref=result_ref,
            document_json=data.decode("ascii"),
            sha256=hashlib.sha256(data).hexdigest(),
        ),
    )


def audit_head(owner: WriterThread, clock: ManualClock) -> AuditHead:
    return owner.call(
        lambda writer: AuditLog(writer, clock).head(),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def test_document_commits_once_with_original_outcomes_then_survives_writer_restart(
    lab_owner: WriterThread, data_dir: Path, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    batch = repository.register(with_source())
    original = document(batch)
    result = repository.ingest(batch.batch_id, outcomes(), result_document=original)
    assert result.result_document == original
    assert result.completed == 1
    assert result.failed == 1
    assert result.global_trial_count == 2
    head = audit_head(lab_owner, clock)
    rows = lab_owner.call(
        lambda writer: writer.query(
            "SELECT result_json,audit_seq FROM lab_ingest WHERE batch_id=?", (batch.batch_id,)
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert len(rows) == 1
    raw, sequence = rows[0]
    assert type(raw) is str
    assert type(sequence) is int
    stored = loads_strict(raw.encode("ascii"))
    assert isinstance(stored, dict)
    assert stored["result_document"] == loads_strict(original.canonical_bytes())
    payload = lab_owner.call(
        lambda writer: AuditLog(writer, clock).payload(sequence),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert payload["result_document_sha256"] == original.digest()
    lab_owner.close()
    restarted = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        recovered = LabRepository(restarted)
        assert recovered.get(batch.batch_id).result == result
        assert recovered.ingest(batch.batch_id, outcomes(), result_document=original) == result
        assert audit_head(restarted, clock) == head
        assert len(recovered.trial_keys()) == 2
    finally:
        restarted.close()


def test_transaction_failure_retains_neither_document_nor_result_or_trials(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    batch = repository.register(with_source())
    before = audit_head(lab_owner, clock)

    def stop_before_commit() -> None:
        raise RuntimeError("synthetic original FULL rollback")

    with pytest.raises(RuntimeError, match="original FULL rollback"):
        repository.ingest(
            batch.batch_id,
            outcomes(),
            result_document=document(batch),
            before_commit=stop_before_commit,
        )
    assert repository.get(batch.batch_id).result is None
    assert repository.trial_keys() == ()
    assert audit_head(lab_owner, clock) == before


def test_completed_result_refuses_changed_document_and_late_attachment(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    batch = repository.register(with_source())
    committed = repository.ingest(batch.batch_id, outcomes(), result_document=document(batch))
    before = audit_head(lab_owner, clock)
    with pytest.raises(RepositoryConflictError, match="COMMITTED_DOCUMENT_CONFLICT"):
        repository.ingest(
            batch.batch_id, outcomes(), result_document=document(batch, result_ref="result-b")
        )
    with pytest.raises(RepositoryConflictError, match="COMMITTED_DOCUMENT_CONFLICT"):
        repository.ingest(batch.batch_id, outcomes())
    assert repository.get(batch.batch_id).result == committed
    assert audit_head(lab_owner, clock) == before


def test_legacy_result_none_preserves_wire_and_refuses_a_later_document(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    batch = repository.register(with_source())
    committed = repository.ingest(batch.batch_id, outcomes())
    assert committed.result_document is None
    payload = loads_strict(committed.canonical_bytes())
    assert isinstance(payload, dict)
    assert "result_document" not in payload
    before = audit_head(lab_owner, clock)
    with pytest.raises(RepositoryConflictError, match="COMMITTED_DOCUMENT_CONFLICT"):
        repository.ingest(batch.batch_id, outcomes(), result_document=document(batch))
    assert repository.get(batch.batch_id).result == committed
    assert audit_head(lab_owner, clock) == before


def test_partial_terminal_roster_cannot_supply_a_complete_batch_document(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    batch = repository.register(with_source())
    original = document(batch)
    assert batch.source is not None
    partial = BatchResultDocument.for_inputs(
        batch_id=batch.batch_id,
        source=batch.source,
        outcomes=outcomes()[:1],
        document=original.document,
    )
    before = audit_head(lab_owner, clock)
    with pytest.raises(ValueError, match="LAB_RESULT_DOCUMENT_INPUT_MISMATCH"):
        repository.ingest(batch.batch_id, outcomes(), result_document=partial)
    assert repository.get(batch.batch_id).result is None
    assert repository.trial_keys() == ()
    assert audit_head(lab_owner, clock) == before
