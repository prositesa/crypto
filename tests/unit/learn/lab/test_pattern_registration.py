"""Typed registration DATA and original FULL/cut custody, never a matching producer.

The declared roles and definition below are controlled DATA with no executable
matching semantics. Existing sealed trial fixtures exercise original Store reads;
they do not claim a real worker run, PAPER result or positive PatternCandidate.
"""

# ruff: noqa: INP001 -- This assigned direct test is the only new namespace file.

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.conftest import clock, data_dir
from tests.unit.store.test_lab import batch, lab_owner, outcomes
from tests.unit.store.test_lab_result_document import audit_head, document

from trader.learn.lab.pattern_registration import (
    PatternJobBinding,
    PatternRegistrationAdapter,
    PatternRegistrationDeadlineError,
    PatternRegistrationDocument,
    PatternRegistrationError,
    PatternRegistrationHold,
    pattern_registration_source,
)
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.lab import LabRepository, RegisteredBatch
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.lab_spec import JobSpec, RegistrationSource
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.clock import ManualClock

__all__ = ["clock", "data_dir", "lab_owner"]

SOURCE_BYTES = 1024 * 1024
DEFINITION_BYTES = b'{"component":"reference-only-definition-data"}'
DEFINITION_SHA = hashlib.sha256(DEFINITION_BYTES).hexdigest()
INPUT_BYTES = b'{"component":"original-input-reference-data"}'
INPUT_SHA = hashlib.sha256(INPUT_BYTES).hexdigest()
UNAVAILABLE = (
    PatternRegistrationHold.CORE_REGISTRATION_RECEIPT_UNAVAILABLE,
    PatternRegistrationHold.EXECUTABLE_MATCHING_DEFINITION_UNAVAILABLE,
    PatternRegistrationHold.ORIGINAL_MATCHABLE_FACTS_UNAVAILABLE,
    PatternRegistrationHold.DISCOVERY_CONFIRMATION_TIME_SOURCE_UNAVAILABLE,
    PatternRegistrationHold.LE1_NUMERIC_BOUNDARY_UNAVAILABLE,
)


def horizon(original: ManualClock) -> int:
    return original.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def declared(original: RegisteredBatch) -> PatternRegistrationDocument:
    first, second = original.jobs
    rows = (
        PatternJobBinding(
            job_sha256=first.digest(),
            registered_pair_ref="declared-pair-data",
            registered_pair_role_ref="opaque-role-a",
            matched_stratum_ref="opaque-stratum-data",
            source_ref="unit-original-input",
            source_sha256=INPUT_SHA,
        ),
        PatternJobBinding(
            job_sha256=second.digest(),
            registered_pair_ref="declared-pair-data",
            registered_pair_role_ref="opaque-role-b",
            matched_stratum_ref="opaque-stratum-data",
            source_ref="unit-original-input",
            source_sha256=INPUT_SHA,
        ),
    )
    return PatternRegistrationDocument(
        schema_version=1,
        kind="LEARN_PATTERN_SOURCE_V1",
        pattern_ref="unit-pattern-data",
        matching_definition_ref="unit-definition-data",
        matching_definition_sha256=DEFINITION_SHA,
        jobs=tuple(sorted(rows, key=lambda row: row.job_sha256)),
    )


def original_with(source: RegistrationSource | None) -> RegisteredBatch:
    original = batch()
    return RegisteredBatch(
        registration=original.registration,
        jobs=original.jobs,
        policy=original.policy,
        deadline_utc_ns=original.deadline_utc_ns,
        source=source,
    )


def declared_batch() -> RegisteredBatch:
    return original_with(
        pattern_registration_source(
            declared(batch()), ref="unit-pattern-registration", max_source_bytes=SOURCE_BYTES
        )
    )


def adapter(original: ManualClock, *, max_bytes: int = SOURCE_BYTES) -> PatternRegistrationAdapter:
    return PatternRegistrationAdapter(original, max_source_bytes=max_bytes)


def foreign_job() -> JobSpec:
    first = batch().jobs[0]
    return JobSpec(
        experiment=first.experiment,
        trial_ref="not-in-original-grid",
        parameters_sha256=first.parameters_sha256,
        shard=first.shard,
        context=first.context,
    )


def test_typed_source_retains_exact_job_and_opaque_refs_without_readiness(
    clock: ManualClock,
) -> None:
    registered = declared_batch()
    source = registered.source
    assert source is not None
    payload = loads_strict(source.document_json.encode("ascii"))
    assert isinstance(payload, dict)
    assert set(payload) == {
        "schema_version",
        "kind",
        "pattern_ref",
        "matching_definition_ref",
        "matching_definition_sha256",
        "jobs",
    }
    assert source.kind == payload["kind"] == "LEARN_PATTERN_SOURCE_V1"
    assert source.ref == "unit-pattern-registration"
    assert source.sha256 == hashlib.sha256(source.document_json.encode("ascii")).hexdigest()
    assert payload["matching_definition_ref"] == "unit-definition-data"
    assert payload["matching_definition_sha256"] == hashlib.sha256(DEFINITION_BYTES).hexdigest()
    read = adapter(clock).resolve(
        registered,
        registered.jobs[0],
        ingest_receipt=None,
        through_audit=None,
        deadline_ns=horizon(clock),
    )
    assert read.registered is registered
    assert read.source is source
    assert read.document == declared(batch())
    assert read.binding is not None
    assert read.binding.job_sha256 == registered.jobs[0].digest()
    assert read.binding.registered_pair_ref == "declared-pair-data"
    assert read.binding.registered_pair_role_ref == "opaque-role-a"
    assert read.binding.matched_stratum_ref == "opaque-stratum-data"
    assert read.binding.source_ref == "unit-original-input"
    assert read.binding.source_sha256 == hashlib.sha256(INPUT_BYTES).hexdigest()
    assert read.holds == (PatternRegistrationHold.CORE_INGEST_CUT_UNAVAILABLE, *UNAVAILABLE)
    assert read.supplied_ingest_receipt is None
    assert read.supplied_cut is None
    assert read.job.context.book is RiskBook.BACKTEST
    assert read.job.context.hypothetical is True
    assert read.job.context.seed == registered.jobs[0].context.seed
    assert read.job.experiment.window == registered.registration.experiment.window


def test_source_byte_preflight_preserves_exact_boundary_before_projection(
    clock: ManualClock,
) -> None:
    registered = declared_batch()
    assert registered.source is not None
    count = len(registered.source.document_json.encode("ascii"))
    exact = adapter(clock, max_bytes=count).resolve(
        registered,
        registered.jobs[0],
        ingest_receipt=None,
        through_audit=None,
        deadline_ns=horizon(clock),
    )
    limited = adapter(clock, max_bytes=count - 1).resolve(
        registered,
        registered.jobs[0],
        ingest_receipt=None,
        through_audit=None,
        deadline_ns=horizon(clock),
    )
    assert exact.binding is not None
    assert limited.source is registered.source
    assert limited.document is None
    assert limited.binding is None
    assert PatternRegistrationHold.SOURCE_ALLOCATION_LIMIT in limited.holds
    assert limited.holds[-len(UNAVAILABLE) :] == UNAVAILABLE
    with pytest.raises(ValueError, match="SOURCE_ALLOCATION_LIMIT"):
        pattern_registration_source(
            declared(batch()), ref="unit-pattern-registration", max_source_bytes=count - 1
        )


@pytest.mark.parametrize("metadata", [None, "RETUNE_STUDY", "BASE", "STRESS"])
def test_absent_or_other_source_kind_never_supplies_matching_roles(
    clock: ManualClock, metadata: str | None
) -> None:
    raw = b'{"component":"uninterpreted-original-source-data"}'
    source = (
        None
        if metadata is None
        else RegistrationSource(
            kind=metadata,
            ref="other-original-source",
            document_json=raw.decode("ascii"),
            sha256=hashlib.sha256(raw).hexdigest(),
        )
    )
    registered = original_with(source)
    read = adapter(clock).resolve(
        registered,
        registered.jobs[0],
        ingest_receipt=None,
        through_audit=None,
        deadline_ns=horizon(clock),
    )
    reason = (
        PatternRegistrationHold.REGISTRATION_SOURCE_UNAVAILABLE
        if metadata is None
        else PatternRegistrationHold.REGISTRATION_SOURCE_KIND_UNSUPPORTED
    )
    assert read.source is source
    assert read.document is None
    assert read.binding is None
    assert reason in read.holds
    assert read.holds[-len(UNAVAILABLE) :] == UNAVAILABLE


def test_external_source_for_other_actual_job_refuses_the_exact_join(clock: ManualClock) -> None:
    absent = foreign_job()
    record = PatternRegistrationDocument(
        schema_version=1,
        kind="LEARN_PATTERN_SOURCE_V1",
        pattern_ref="unit-pattern-data",
        matching_definition_ref="unit-definition-data",
        matching_definition_sha256=DEFINITION_SHA,
        jobs=(
            PatternJobBinding(
                job_sha256=absent.digest(),
                registered_pair_ref="another-declared-pair",
                registered_pair_role_ref="another-opaque-role",
                matched_stratum_ref="another-opaque-stratum",
                source_ref="unit-original-input",
                source_sha256=INPUT_SHA,
            ),
        ),
    )
    registered = original_with(
        pattern_registration_source(record, ref="foreign-job-source", max_source_bytes=SOURCE_BYTES)
    )
    with pytest.raises(PatternRegistrationError, match="JOB_SHA_DISAGREES"):
        adapter(clock).resolve(
            registered,
            registered.jobs[0],
            ingest_receipt=None,
            through_audit=None,
            deadline_ns=horizon(clock),
        )
    valid = declared_batch()
    unrelated = adapter(clock).resolve(
        valid,
        absent,
        ingest_receipt=None,
        through_audit=None,
        deadline_ns=horizon(clock),
    )
    assert unrelated.binding is None
    assert PatternRegistrationHold.JOB_NOT_IN_ORIGINAL_BATCH in unrelated.holds


def test_body_external_boundary_refuses_an_unregistered_predicate_grammar(
    clock: ManualClock,
) -> None:
    original = declared(batch())
    original_data = loads_strict(original.canonical_bytes())
    assert isinstance(original_data, dict)
    # An independently supplied external document adds syntax this DATA format
    # does not define. This is not mutation/revalidation of an owned model.
    payload = {
        "schema_version": 1,
        "kind": "LEARN_PATTERN_SOURCE_V1",
        "pattern_ref": "unit-pattern-data",
        "matching_definition_ref": "unit-definition-data",
        "matching_definition_sha256": DEFINITION_SHA,
        "jobs": original_data["jobs"],
        "predicates": [{"field": "invented-feature", "op": "invented-operation"}],
    }
    raw = canonical_bytes(payload)
    source = RegistrationSource(
        kind="LEARN_PATTERN_SOURCE_V1",
        ref="external-extra-grammar",
        document_json=raw.decode("ascii"),
        sha256=hashlib.sha256(raw).hexdigest(),
    )
    registered = original_with(source)
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        adapter(clock).resolve(
            registered,
            registered.jobs[0],
            ingest_receipt=None,
            through_audit=None,
            deadline_ns=horizon(clock),
        )


def test_original_deadline_expiring_during_actual_decode_returns_no_projection(
    clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    registered = declared_batch()
    deadline = horizon(clock)
    original = PatternRegistrationDocument.from_bytes

    def decode_then_expire(
        cls: type[PatternRegistrationDocument], raw: bytes
    ) -> PatternRegistrationDocument:
        result = original(raw)
        assert cls is PatternRegistrationDocument
        clock.advance_ns(deadline - clock.monotonic_ns())
        return result

    monkeypatch.setattr(PatternRegistrationDocument, "from_bytes", classmethod(decode_then_expire))
    with pytest.raises(PatternRegistrationDeadlineError, match="DEADLINE_ENDED"):
        adapter(clock).resolve(
            registered,
            registered.jobs[0],
            ingest_receipt=None,
            through_audit=None,
            deadline_ns=deadline,
        )
    assert clock.monotonic_ns() == deadline


def test_first_original_job_digest_exhausts_horizon_before_second_digest(
    clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    registered = declared_batch()
    assert len(registered.jobs) >= 2
    deadline = horizon(clock)
    original_digest = JobSpec.digest
    digested: list[str] = []

    def original_then_expire(original: JobSpec) -> str:
        result = original_digest(original)
        digested.append(original.trial_ref)
        if len(digested) == 1:
            clock.advance_ns(deadline - clock.monotonic_ns())
        return result

    monkeypatch.setattr(JobSpec, "digest", original_then_expire)
    with pytest.raises(PatternRegistrationDeadlineError, match="DEADLINE_ENDED"):
        adapter(clock).resolve(
            registered,
            registered.jobs[0],
            ingest_receipt=None,
            through_audit=None,
            deadline_ns=deadline,
        )
    assert digested == [registered.jobs[0].trial_ref]
    assert registered.jobs[1].trial_ref not in digested
    assert clock.monotonic_ns() == deadline


def test_original_full_source_readback_reopen_never_converts_registration_utc(
    lab_owner: WriterThread, clock: ManualClock, data_dir: Path
) -> None:
    repository = LabRepository(lab_owner)
    registered = repository.register(declared_batch())
    cut = audit_head(lab_owner, clock)
    progress = repository.get(registered.batch_id)
    assert progress.cursor.audit_sequence == cut.sequence
    assert repository.ingest_at_cut(registered.batch_id, through_audit=cut) is None
    before = adapter(clock).resolve(
        progress.batch,
        progress.batch.jobs[0],
        ingest_receipt=None,
        through_audit=cut,
        deadline_ns=horizon(clock),
    )
    assert before.binding is not None
    assert before.supplied_cut is cut
    assert PatternRegistrationHold.CORE_REGISTRATION_RECEIPT_UNAVAILABLE in before.holds
    assert PatternRegistrationHold.DISCOVERY_CONFIRMATION_TIME_SOURCE_UNAVAILABLE in before.holds
    payload = lab_owner.call(
        lambda writer: AuditLog(writer, clock).payload(progress.cursor.audit_sequence),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert payload["batch_id"] == registered.batch_id
    original_job_bytes = progress.batch.jobs[0].canonical_bytes()
    clock.step_utc_ns(-NS_PER_MS)
    lab_owner.close()
    restarted = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        recovered = LabRepository(restarted).get(registered.batch_id)
        after = adapter(clock).resolve(
            recovered.batch,
            recovered.batch.jobs[0],
            ingest_receipt=None,
            through_audit=cut,
            deadline_ns=horizon(clock),
        )
        assert recovered.cursor == progress.cursor
        assert recovered.batch.source == registered.source
        assert after == before
        assert after.job.canonical_bytes() == original_job_bytes
        assert audit_head(restarted, clock) == cut
    finally:
        restarted.close()


def test_original_public_ingest_cut_stays_specific_after_unrelated_commit_and_utc_backstep(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    registered = repository.register(declared_batch())
    registration_cut = audit_head(lab_owner, clock)
    repository.ingest(registered.batch_id, outcomes(), result_document=document(registered))
    ingest_cut = audit_head(lab_owner, clock)
    receipt = repository.ingest_at_cut(registered.batch_id, through_audit=ingest_cut)
    assert receipt is not None
    assert receipt.ingest_audit == ingest_cut
    assert repository.ingest_at_cut(registered.batch_id, through_audit=registration_cut) is None
    with pytest.raises(PatternRegistrationError, match="INGEST_CUT_DISAGREES"):
        adapter(clock).resolve(
            repository.get(registered.batch_id).batch,
            registered.jobs[0],
            ingest_receipt=receipt,
            through_audit=registration_cut,
            deadline_ns=horizon(clock),
        )
    clock.step_utc_ns(-NS_PER_MS)
    lab_owner.call(
        lambda writer: AuditLog(writer, clock).append(
            "CONTROLLED_UNRELATED_REGISTRATION_READ",
            {"component": "unit"},
            AuditContext("SYSTEM", "unit.pattern-registration", RiskBook.BACKTEST),
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    later = audit_head(lab_owner, clock)
    assert later.sequence > ingest_cut.sequence
    original = repository.ingest_at_cut(registered.batch_id, through_audit=later)
    assert original == receipt
    read = adapter(clock).resolve(
        repository.get(registered.batch_id).batch,
        registered.jobs[0],
        ingest_receipt=original,
        through_audit=later,
        deadline_ns=horizon(clock),
    )
    assert read.supplied_ingest_receipt == receipt
    assert read.supplied_ingest_receipt.ingest_audit == ingest_cut
    assert read.supplied_cut is later
    assert read.holds == UNAVAILABLE
    assert read.binding is not None
    assert read.binding.job_sha256 == registered.jobs[0].digest()
    assert read.job.experiment.window == registered.jobs[0].experiment.window
    assert audit_head(lab_owner, clock) == later
