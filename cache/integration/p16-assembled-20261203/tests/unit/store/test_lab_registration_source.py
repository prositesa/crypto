"""Original registration documents survive the existing FULL writer/restart path."""

import hashlib
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.test_lab import batch as legacy_batch
from tests.unit.store.test_lab import lab_migration, lab_owner
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.migrate import require_full
from trader.store.repos.lab import LabRepository, RegisteredBatch
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.lab_spec import RegistrationSource

__all__ = ["lab_migration", "lab_owner"]


def source() -> RegistrationSource:
    document = '{"format":"P15_TEST_SOURCE","original":{"hypothesis":"synthetic input"}}'
    return RegistrationSource(
        kind="P15_TEST_SOURCE",
        ref="original-study-input",
        document_json=document,
        sha256=hashlib.sha256(document.encode("utf-8")).hexdigest(),
    )


def with_source() -> RegisteredBatch:
    return RegisteredBatch.model_validate(legacy_batch().model_dump() | {"source": source()})


def persisted(owner: WriterThread, batch_id: str) -> str:
    rows = owner.call(
        lambda writer: writer.query(
            "SELECT batch_json FROM lab_batch WHERE batch_id=?", (batch_id,)
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert len(rows) == 1
    assert type(rows[0][0]) is str
    return rows[0][0]


def test_none_metadata_preserves_the_four_field_legacy_wire_and_batch_id() -> None:
    batch = legacy_batch()
    legacy_wire = canonical_bytes(
        {
            "deadline_utc_ns": batch.deadline_utc_ns,
            "jobs": [loads_strict(job.canonical_bytes()) for job in batch.jobs],
            "policy": loads_strict(batch.policy.canonical_bytes()),
            "registration": loads_strict(batch.registration.canonical_bytes()),
        }
    )
    assert "source" not in batch.model_dump()
    assert batch.source is None
    assert batch.canonical_bytes() == legacy_wire
    assert batch.batch_id == hashlib.sha256(legacy_wire).hexdigest()
    restored = RegisteredBatch.from_bytes(legacy_wire)
    explicit_none = RegisteredBatch.model_validate(batch.model_dump() | {"source": None})
    assert restored.source is explicit_none.source is None
    assert restored.canonical_bytes() == explicit_none.canonical_bytes() == legacy_wire
    assert restored.batch_id == explicit_none.batch_id == batch.batch_id


def test_full_registration_then_writer_restart_retains_the_original_source_in_batch_json(
    lab_owner: WriterThread, data_dir: Path, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    original = with_source()
    lab_owner.call(require_full, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    registered = repository.register(original)
    assert registered.source == source()
    before = persisted(lab_owner, registered.batch_id)
    assert before == registered.canonical_bytes().decode("ascii")
    assert RegisteredBatch.from_bytes(before.encode("ascii")).source == original.source
    audit_before = lab_owner.call(
        lambda writer: AuditLog(writer, clock).head(),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    lab_owner.close()
    assert lab_owner.closed
    restarted = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        restarted.call(require_full, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        recovered = LabRepository(restarted)
        read = recovered.get(registered.batch_id)
        assert read.batch.source == original.source
        assert read.batch.source is not None
        assert read.batch.source.document_json == source().document_json
        assert read.result is None
        assert read.stages == ()
        assert persisted(restarted, registered.batch_id) == before
        assert recovered.register(original) == registered
        assert len(recovered.progress()) == 1
        assert (
            restarted.call(
                lambda writer: AuditLog(writer, clock).head(),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            == audit_before
        )
    finally:
        restarted.close()


def test_a_document_reference_conflict_is_refused_before_the_existing_registration_changes(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    original = repository.register(with_source())
    before = persisted(lab_owner, original.batch_id)
    audit_before = lab_owner.call(
        lambda writer: AuditLog(writer, clock).head(),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    payload = original.model_dump()
    assert isinstance(payload["source"], dict)
    payload["source"]["document_json"] = '{"different":"canonical document"}'
    with pytest.raises(ValueError, match="content reference does not match"):
        repository.register(RegisteredBatch.model_validate(payload))
    assert persisted(lab_owner, original.batch_id) == before
    assert repository.get(original.batch_id).batch.source == original.source
    assert len(repository.progress()) == 1
    assert (
        lab_owner.call(
            lambda writer: AuditLog(writer, clock).head(),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        == audit_before
    )
