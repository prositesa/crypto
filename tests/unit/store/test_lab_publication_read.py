"""Original FULL lab sources produce bounded raw DATA; Windows behavior is UNRUN."""

import hashlib
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_lab_ledger import delivery
from tests.unit.store import test_lab as lab_fixtures
from tests.unit.store.test_lab_result_document import audit_head
from trader.store import core_database_settings
from trader.store.audit_db import AuditHead
from trader.store.connection import WriterConnection
from trader.store.repos import lab as lab_module
from trader.store.repos.base import RepositoryError
from trader.store.repos.lab import LabRepository, RegisteredBatch
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.health_wire import MAX_FRAME_BYTES
from trader_domain.lab_ledger import MAX_GRID_POINTS, FailedTrial, RunEntry, TrialDelivery
from trader_domain.lab_read import LabPublicationV1
from trader_domain.lab_records import ExperimentRecord, LabRecord, RunSeal, parse_record
from trader_domain.lab_spec import JobSpec, RegistrationSource
from trader_domain.lab_vocab import ResultContext
from trader_domain.risk_intent import RiskBook

# Independent product-contract pins for the original fixture operands.
assert MAX_FRAME_BYTES == 262_144
assert MAX_GRID_POINTS == 81

lab_owner = lab_fixtures.lab_owner
BYTE_ALLOCATION = 1024 * 1024


def _deadline(clock: ManualClock) -> int:
    return clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def _simulation_batch(*, source_known: bool) -> RegisteredBatch:
    original = lab_fixtures.batch()
    jobs = tuple(
        JobSpec.model_validate(
            {
                **job.model_dump(mode="python"),
                "context": ResultContext.model_validate(
                    {**job.context.model_dump(mode="python"), "book": RiskBook.SIMULATION},
                    strict=True,
                ),
            },
            strict=True,
        )
        for job in original.jobs
    )
    document = canonical_bytes({"message": "حساب <>&", "exact": "0.1000000000000000001"})
    source = (
        RegistrationSource(
            kind="PUBLICATION_TEST_SOURCE",
            ref="original-input",
            document_json=document.decode("ascii"),
            sha256=hashlib.sha256(document).hexdigest(),
        )
        if source_known
        else None
    )
    return RegisteredBatch.model_validate(
        {**original.model_dump(mode="python"), "jobs": jobs, "source": source}, strict=True
    )


def _ingest(repository: LabRepository, batch: RegisteredBatch) -> tuple[TrialDelivery, FailedTrial]:
    repository.register(batch)
    outcomes = (
        delivery(batch.jobs[0]),
        FailedTrial(job=batch.jobs[1], outcome="FAILED", reason="original terminal failure"),
    )
    repository.ingest(batch.batch_id, outcomes)
    return outcomes


def _read(
    repository: LabRepository,
    batch: RegisteredBatch,
    cut: AuditHead,
    clock: ManualClock,
    *,
    trial_ref: str | None = None,
    max_source_bytes: int = BYTE_ALLOCATION,
    max_records: int = MAX_GRID_POINTS,
) -> LabPublicationV1 | None:
    return repository.read_publication(
        batch.batch_id,
        batch.jobs[0].trial_ref if trial_ref is None else trial_ref,
        through_audit=cut,
        max_source_bytes=max_source_bytes,
        max_records=max_records,
        deadline_ns=_deadline(clock),
    )


@dataclass(frozen=True, slots=True)
class _Stored:
    event_id: str
    entry: str
    outcome: str | None
    result: str
    records: tuple[tuple[int, str], ...]
    source_sizes: tuple[int, ...]


def _stored(owner: WriterThread, batch: RegisteredBatch, job: JobSpec) -> _Stored:
    """Independent native SQLite oracle; no publication output defines its allocation."""

    def operation(writer: WriterConnection) -> _Stored:
        ingest = writer.query(
            "SELECT result_json,audit_seq FROM lab_ingest WHERE batch_id=?", (batch.batch_id,)
        )
        assert len(ingest) == 1
        result, sequence = ingest[0]
        assert type(result) is str
        assert type(sequence) is int
        events = writer.query(
            "SELECT event_id,entry_json,outcome_json FROM lab_trial_event WHERE audit_seq=?",
            (sequence,),
        )
        selected: tuple[str, str, str | None] | None = None
        for identity, entry, outcome in events:
            assert type(identity) is str
            assert type(entry) is str
            if outcome is not None:
                assert type(outcome) is str
            if RunEntry.from_bytes(entry.encode("utf-8")).job == job:
                selected = identity, entry, outcome
        assert selected is not None
        records = writer.query(
            "SELECT sequence,record_json FROM lab_result_record "
            "WHERE batch_id=? AND job_sha256=? ORDER BY sequence",
            (batch.batch_id, job.digest()),
        )
        texts: list[tuple[int, str]] = []
        for number, text in records:
            assert type(number) is int
            assert type(text) is str
            texts.append((number, text))
        batches = writer.query(
            "SELECT batch_json FROM lab_batch WHERE batch_id=?", (batch.batch_id,)
        )
        audits = writer.query("SELECT payload_json FROM audit_log WHERE seq=?", (sequence,))
        assert len(batches) == 1
        assert len(audits) == 1
        batch_text, payload = batches[0][0], audits[0][0]
        assert type(batch_text) is str
        assert type(payload) is str
        bodies = (batch_text, selected[1], selected[2], result, payload, *(r[1] for r in texts))
        sizes = tuple(0 if body is None else len(body.encode("utf-8")) for body in bodies)
        return _Stored(*selected, result, tuple(texts), sizes)

    return owner.call(operation, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


@pytest.mark.parametrize("source_known", [False, True])
def test_raw_completed_publication_preserves_null_original_book_and_provenance(
    lab_owner: WriterThread,
    clock: ManualClock,
    source_known: bool,
) -> None:
    repository, batch = LabRepository(lab_owner), _simulation_batch(source_known=source_known)
    completed, _failed = _ingest(repository, batch)
    cut = audit_head(lab_owner, clock)
    expected = _stored(lab_owner, batch, completed.job)
    publication = _read(repository, batch, cut, clock)
    assert publication is not None
    assert publication.event_id == expected.event_id
    assert publication.entry_json == expected.entry
    assert publication.outcome_json is None
    assert expected.outcome is None
    assert publication.result_json == expected.result
    assert tuple((r.sequence, r.record_json) for r in publication.records) == expected.records
    assert publication.seal_sha256 == completed.seal.sha256
    assert publication.book is RiskBook.SIMULATION
    assert publication.ingest_sequence == cut.sequence
    assert publication.ingest_hash == cut.row_hash
    assert publication.cut_sequence == cut.sequence
    assert publication.cut_hash == cut.row_hash
    actual_source = (
        publication.source_kind,
        publication.source_ref,
        publication.source_document_json,
        publication.source_sha256,
    )
    if source_known:
        assert batch.source is not None
        assert actual_source == (
            batch.source.kind,
            batch.source.ref,
            batch.source.document_json,
            batch.source.sha256,
        )
        assert '"0.1000000000000000001"' in batch.source.document_json
        assert "\\u" in batch.source.document_json
    else:
        assert actual_source == (None, None, None, None)
    wire = canonical_bytes(publication.model_dump(mode="json"))
    assert LabPublicationV1.model_validate_json(wire, strict=True) == publication
    assert audit_head(lab_owner, clock) == cut


@pytest.mark.parametrize("terminal", ["FAILED", "ABORTED"])
def test_failed_or_aborted_publication_keeps_actual_raw_envelope(
    lab_owner: WriterThread,
    clock: ManualClock,
    terminal: Literal["FAILED", "ABORTED"],
) -> None:
    repository, batch = LabRepository(lab_owner), lab_fixtures.batch()
    repository.register(batch)
    outcomes = tuple(
        FailedTrial(job=job, outcome=terminal, reason="تعذر التنفيذ: 0.1000000000000000001")
        for job in batch.jobs
    )
    repository.ingest(batch.batch_id, outcomes)
    cut = audit_head(lab_owner, clock)
    expected = _stored(lab_owner, batch, batch.jobs[0])
    publication = _read(repository, batch, cut, clock, max_records=0)
    assert publication is not None
    assert expected.outcome is not None
    assert publication.outcome_json == expected.outcome
    assert publication.entry_json == expected.entry
    assert publication.result_json == expected.result
    assert publication.seal_sha256 is None
    assert publication.records == ()
    assert publication.source_document_json is None


def test_future_ingest_is_hidden_before_any_body_uses_a_small_source_allocation(
    lab_owner: WriterThread,
    clock: ManualClock,
) -> None:
    repository, batch = LabRepository(lab_owner), lab_fixtures.batch()
    repository.register(batch)
    old_cut = audit_head(lab_owner, clock)
    assert _read(repository, batch, old_cut, clock, max_source_bytes=1, max_records=0) is None
    repository.ingest(batch.batch_id, lab_fixtures.outcomes())
    current_cut = audit_head(lab_owner, clock)
    expected = _stored(lab_owner, batch, batch.jobs[0])
    assert len(expected.result.encode("utf-8")) > 1
    assert _read(repository, batch, old_cut, clock, max_source_bytes=1, max_records=0) is None
    with pytest.raises(RepositoryError, match="LAB_ORIGIN_BYTE_LIMIT"):
        _read(repository, batch, current_cut, clock, max_source_bytes=1)
    assert _read(repository, batch, current_cut, clock) is not None
    assert audit_head(lab_owner, clock) == current_cut


def test_source_bytes_are_cumulative_and_record_allocation_is_independent(
    lab_owner: WriterThread,
    clock: ManualClock,
) -> None:
    repository, batch = LabRepository(lab_owner), lab_fixtures.batch()
    _ingest(repository, batch)
    cut = audit_head(lab_owner, clock)
    stored = _stored(lab_owner, batch, batch.jobs[0])
    # This independent fixture oracle supplies a boundary; the product receives an allocation.
    required = sum(stored.source_sizes)
    assert required - 1 >= max(stored.source_sizes)
    with pytest.raises(RepositoryError, match="LAB_ORIGIN_BYTE_LIMIT"):
        _read(repository, batch, cut, clock, max_source_bytes=required - 1)
    publication = _read(repository, batch, cut, clock, max_source_bytes=required)
    assert publication is not None
    assert tuple((r.sequence, r.record_json) for r in publication.records) == stored.records
    assert len(stored.records) == 2
    with pytest.raises(RepositoryError, match="LAB_ORIGIN_RECORD_LIMIT"):
        _read(repository, batch, cut, clock, max_records=1)


@pytest.mark.parametrize("changed", ["hash", "future", "database", "bool_sequence"])
def test_publication_uses_an_original_verified_core_prefix(
    lab_owner: WriterThread,
    clock: ManualClock,
    changed: str,
) -> None:
    repository, batch = LabRepository(lab_owner), lab_fixtures.batch()
    _ingest(repository, batch)
    actual = audit_head(lab_owner, clock)
    cut = {
        "hash": replace(actual, row_hash="0" * 64),
        "future": replace(actual, sequence=actual.sequence + 1),
        "database": replace(actual, database_name="paper.db"),
        "bool_sequence": replace(actual, sequence=True),
    }[changed]
    with pytest.raises(RepositoryError, match="LAB_INGEST_AUDIT_CUT_REFUSED"):
        _read(repository, batch, cut, clock)
    assert audit_head(lab_owner, clock) == actual


def test_immutable_deadline_is_checked_on_entry_and_after_original_decode(
    lab_owner: WriterThread,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository, batch = LabRepository(lab_owner), lab_fixtures.batch()
    _ingest(repository, batch)
    cut = audit_head(lab_owner, clock)
    with pytest.raises(TimeoutError, match="LAB_PUBLICATION_ORIGINAL_DEADLINE_ENDED"):
        repository.read_publication(
            batch.batch_id,
            batch.jobs[0].trial_ref,
            through_audit=cut,
            max_source_bytes=BYTE_ALLOCATION,
            max_records=MAX_GRID_POINTS,
            deadline_ns=clock.monotonic_ns(),
        )
    original = parse_record

    def decode_and_expire(data: bytes) -> LabRecord:
        record = original(data)
        clock.advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS)
        return record

    monkeypatch.setattr(lab_module, "parse_record", decode_and_expire)
    with pytest.raises(TimeoutError, match="LAB_PUBLICATION_ORIGINAL_DEADLINE_ENDED"):
        _read(repository, batch, cut, clock)
    assert audit_head(lab_owner, clock) == cut


def test_original_ingest_coordinates_and_raw_text_survive_later_cut_and_reopen(
    lab_owner: WriterThread,
    data_dir: Path,
    clock: ManualClock,
) -> None:
    repository, batch = LabRepository(lab_owner), _simulation_batch(source_known=True)
    _ingest(repository, batch)
    original_cut = audit_head(lab_owner, clock)
    original = _read(repository, batch, original_cut, clock)
    assert original is not None
    clock.advance_ns(1)
    repository.stage(batch.batch_id, "DONE")
    repository.stage(batch.batch_id, "RETIRED")
    later_cut = audit_head(lab_owner, clock)
    later = _read(repository, batch, later_cut, clock)
    assert later is not None
    assert later_cut.sequence > original_cut.sequence
    assert later.ingest_sequence == original.ingest_sequence
    assert later.ingest_hash == original.ingest_hash
    assert later.ingested_utc_ns == original.ingested_utc_ns
    assert later.entry_json == original.entry_json
    assert later.outcome_json == original.outcome_json
    assert later.result_json == original.result_json
    assert later.records == original.records
    assert later.cut_sequence == later_cut.sequence
    assert later.cut_hash == later_cut.row_hash
    legacy_receipt = repository.ingest_at_cut(batch.batch_id, through_audit=later_cut)
    assert legacy_receipt is not None
    assert audit_head(lab_owner, clock) == later_cut
    lab_owner.close()
    reopened = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        restored = LabRepository(reopened)
        assert _read(restored, batch, later_cut, clock) == later
        assert restored.ingest_at_cut(batch.batch_id, through_audit=later_cut) == legacy_receipt
        assert audit_head(reopened, clock) == later_cut
    finally:
        reopened.close()


def test_source_allocation_does_not_claim_final_core_frame_admission(
    lab_owner: WriterThread,
    clock: ManualClock,
) -> None:
    repository, batch = LabRepository(lab_owner), lab_fixtures.batch()
    original = delivery(batch.jobs[0])
    template = ExperimentRecord(
        experiment_ref=original.job.experiment.experiment_ref,
        trial_ref=original.job.trial_ref,
        sequence=2,
        context=original.job.context,
        spec_sha256=original.job.experiment.digest(),
    )
    # Size a real original-record fixture past the known frame, within a separate fixed allocation.
    count = MAX_FRAME_BYTES // len(template.canonical_bytes()) + MAX_GRID_POINTS
    extra = tuple(
        ExperimentRecord(
            experiment_ref=template.experiment_ref,
            trial_ref=template.trial_ref,
            sequence=2 + index,
            context=template.context,
            spec_sha256=template.spec_sha256,
        )
        for index in range(count)
    )
    records = (*original.records, *extra)
    expanded = TrialDelivery(
        job=original.job,
        manifest=original.manifest,
        records=records,
        seal=RunSeal.build(original.job, original.manifest, records),
    )
    repository.register(batch)
    repository.ingest(batch.batch_id, (expanded, lab_fixtures.outcomes()[1]))
    cut = audit_head(lab_owner, clock)
    publication = _read(repository, batch, cut, clock, max_records=len(records))
    assert publication is not None
    assert len(publication.records) == len(records)
    assert sum(_stored(lab_owner, batch, original.job).source_sizes) < BYTE_ALLOCATION
    # No Core encoder is installed here: the actual owner must separately refuse this frame.
    assert len(canonical_bytes(publication.model_dump(mode="json"))) > MAX_FRAME_BYTES
