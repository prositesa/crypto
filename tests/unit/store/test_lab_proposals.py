"""Real FULL AI admission, source-only draft input and durable resource quota."""

import hashlib
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_lab_ledger import jobs, policy, registration
from trader.learn.lab.jobs import LabCoordinator
from trader.learn.lab.requests import (
    LabProposalIntake,
    LabProposalInterruptedError,
    LabProposalRefusedError,
)
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditHead, AuditLog
from trader.store.repos.base import RepositoryError
from trader.store.repos.lab import BatchProgress, LabRepository, RegisteredBatch
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.lab_ledger import Registration
from trader_domain.lab_request import ExperimentDraft
from trader_domain.lab_spec import ExperimentSpec, RegistrationSource
from trader_domain.lab_vocab import Origin


@pytest.fixture
def lab_owner(data_dir: Path, clock: ManualClock) -> Iterator[WriterThread]:
    owner = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        yield owner
    finally:
        owner.close()


def _batch(
    ref: str,
    *,
    count: int = 2,
    origin: Origin = Origin.AI_PROPOSAL,
) -> RegisteredBatch:
    original = registration()
    experiment = ExperimentSpec.model_validate(
        original.experiment.model_copy(update={"experiment_ref": ref, "origin": origin})
    )
    selected = Registration(experiment=experiment, grid=original.grid[:count])
    document = '{"source":"declared synthetic Core fixture"}'
    source = RegistrationSource(
        kind="ORIGINAL_TEST_CORE_SOURCE",
        ref=ref,
        document_json=document,
        sha256=hashlib.sha256(document.encode("utf-8")).hexdigest(),
    )
    return RegisteredBatch(
        registration=selected,
        jobs=jobs(selected),
        policy=policy(),
        deadline_utc_ns=9_000_000_000_000_000_000,
        source=source,
    )


def _noop() -> None:
    pass


class Spool:
    def __init__(self, repository: LabRepository) -> None:
        self.repository = repository
        self.published: list[str] = []
        self.failure: OSError | None = None
        self.after_stage: Callable[[], None] = _noop

    def stage(self, batch: RegisteredBatch) -> None:
        # Observe the real committed row before any stage-side effect.
        assert self.repository.get(batch.batch_id).batch == batch
        if self.failure is not None:
            raise self.failure
        if batch.batch_id not in self.published:
            self.published.append(batch.batch_id)
        self.after_stage()

    def retire(self, batch_id: str) -> None:
        raise AssertionError(f"no completed result was supplied for {batch_id}")


def _intake(
    repository: LabRepository,
    spool: Spool,
    resolved: RegisteredBatch | None,
    *,
    maximum: int = 2,
    check_budget: Callable[[], None] = _noop,
) -> LabProposalIntake:
    return LabProposalIntake(
        repository,
        LabCoordinator(repository, spool),
        lambda _digest: resolved,
        maximum_jobs_per_day=maximum,
        check_budget=check_budget,
    )


def _draft(batch: RegisteredBatch) -> ExperimentDraft:
    return ExperimentDraft(spec_sha256=batch.registration.experiment.digest())


@pytest.mark.parametrize("field", ["metrics", "labels", "cost", "gate", "path", "origin"])
def test_byte_handler_refuses_ai_supplied_non_hash_operands_before_resolution(
    lab_owner: WriterThread, field: str
) -> None:
    repository = LabRepository(lab_owner)
    spool = Spool(repository)
    called: list[str] = []

    def resolve(digest: str) -> RegisteredBatch | None:
        called.append(digest)
        return None

    intake = LabProposalIntake(
        repository,
        LabCoordinator(repository, spool),
        resolve,
        maximum_jobs_per_day=2,
        check_budget=_noop,
    )
    raw = b'{"spec_sha256":"' + b"a" * 64 + b'","' + field.encode("utf-8") + b'":"x"}'
    with pytest.raises(ValidationError, match="extra_forbidden"):
        intake.handle_bytes(raw, max_draft_bytes=1024)
    assert called == []
    assert spool.published == []
    assert repository.progress() == ()


def test_byte_handler_checks_the_original_allocation_before_json(lab_owner: WriterThread) -> None:
    repository = LabRepository(lab_owner)
    spool = Spool(repository)
    intake = _intake(repository, spool, None)
    with pytest.raises(LabProposalRefusedError, match="LAB_PROPOSAL_FRAME_BOUND"):
        intake.handle_bytes(b"not-json", max_draft_bytes=2)
    assert repository.progress() == ()
    assert spool.published == []


def test_draft_uses_original_strict_json_reader() -> None:
    raw = b'{"spec_sha256":"' + b"a" * 64 + b'"}'
    assert ExperimentDraft.from_bytes(raw).spec_sha256 == "a" * 64
    with pytest.raises(ValueError, match="duplicate"):
        ExperimentDraft.from_bytes(raw[:-1] + b',"spec_sha256":"' + b"b" * 64 + b'"}')
    with pytest.raises(ValidationError):
        ExperimentDraft(spec_sha256="../raw/archive.zip")


def test_actual_registration_precedes_staging_and_metadata_is_unchanged(
    lab_owner: WriterThread,
) -> None:
    repository = LabRepository(lab_owner)
    spool = Spool(repository)
    batch = _batch("ai-original")
    intake = _intake(repository, spool, batch)
    structured = b'{\n  "spec_sha256" : "' + _draft(batch).spec_sha256.encode("utf-8") + b'"\n}\n'
    assert intake.handle_bytes(structured, max_draft_bytes=1024) == batch
    assert repository.get(batch.batch_id).batch.source == batch.source
    assert spool.published == [batch.batch_id]
    assert repository.get(batch.batch_id).stages == ("SPOOLED",)
    assert intake.handle(_draft(batch)) == batch
    registrations = lab_owner.call(
        lambda writer: writer.query("SELECT count(*) FROM audit_log WHERE action='LAB_REGISTERED'")
    )
    assert registrations == [(1,)]


@pytest.mark.parametrize("reason", ["missing", "hash", "origin"])
def test_unavailable_wrong_hash_or_wrong_origin_never_registers_or_stages(
    lab_owner: WriterThread, reason: str
) -> None:
    repository = LabRepository(lab_owner)
    spool = Spool(repository)
    batch = _batch("ai-refused", origin=Origin.USER if reason == "origin" else Origin.AI_PROPOSAL)
    resolved = None if reason == "missing" else batch
    draft = ExperimentDraft(spec_sha256="b" * 64) if reason == "hash" else _draft(batch)
    with pytest.raises(LabProposalRefusedError):
        _intake(repository, spool, resolved).handle(draft)
    assert repository.progress() == ()
    assert spool.published == []


def test_quota_charges_each_actual_job_and_rolls_back_refused_admission(
    lab_owner: WriterThread,
) -> None:
    repository = LabRepository(lab_owner)
    first, refused, last = _batch("ai-two"), _batch("ai-refused-two"), _batch("ai-one", count=1)
    assert repository.register_ai_proposal(first, maximum_jobs_per_day=3) == first
    audit = lab_owner.call(lambda writer: AuditLog(writer, lab_owner.clock).head())
    with pytest.raises(RepositoryError, match="LAB_AI_DAILY_JOB_QUOTA"):
        repository.register_ai_proposal(refused, maximum_jobs_per_day=3)
    assert lab_owner.call(lambda writer: AuditLog(writer, lab_owner.clock).head()) == audit
    assert repository.register_ai_proposal(last, maximum_jobs_per_day=3) == last
    assert {row.batch.batch_id for row in repository.progress()} == {first.batch_id, last.batch_id}


def test_generic_lab_jobs_do_not_spend_the_ai_quota(lab_owner: WriterThread) -> None:
    repository = LabRepository(lab_owner)
    ordinary = _batch("ordinary-lab", origin=Origin.LAB)
    repository.register(ordinary)
    proposed = _batch("ai-after-lab")
    assert repository.register_ai_proposal(proposed, maximum_jobs_per_day=2) == proposed
    with pytest.raises(RepositoryError, match="AI_PROPOSAL_ORIGIN_REQUIRED"):
        repository.register_ai_proposal(ordinary, maximum_jobs_per_day=10)


def test_reopened_store_keeps_quota_and_same_batch_replay_precedes_reduced_limit(
    lab_owner: WriterThread, data_dir: Path, clock: ManualClock
) -> None:
    first = _batch("ai-restart")
    LabRepository(lab_owner).register_ai_proposal(first, maximum_jobs_per_day=2)
    lab_owner.close()
    restarted = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        repository = LabRepository(restarted)
        assert repository.register_ai_proposal(first, maximum_jobs_per_day=0) == first
        with pytest.raises(RepositoryError, match="DAILY_JOB_QUOTA"):
            repository.register_ai_proposal(_batch("ai-new", count=1), maximum_jobs_per_day=2)
    finally:
        restarted.close()


def test_quota_resets_on_actual_utc_day_without_recharging_original_batch(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    first, second = _batch("ai-day-one"), _batch("ai-day-two")
    repository.register_ai_proposal(first, maximum_jobs_per_day=2)
    day_ns = 86_400_000_000_000
    next_day = (clock.now_utc_ns() // day_ns + 1) * day_ns
    clock.advance_ns(next_day - clock.now_utc_ns())
    assert repository.register_ai_proposal(second, maximum_jobs_per_day=2) == second
    assert repository.register_ai_proposal(first, maximum_jobs_per_day=0) == first
    with pytest.raises(RepositoryError, match="DAILY_JOB_QUOTA"):
        repository.register_ai_proposal(_batch("ai-day-two-extra", count=1), maximum_jobs_per_day=2)


def test_registration_uses_its_recorded_audit_day_if_clock_moves_after_append(
    lab_owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = LabRepository(lab_owner)
    repository.register_ai_proposal(_batch("ai-old-day"), maximum_jobs_per_day=2)
    second = _batch("ai-stamped-next-day")
    original_append = AuditLog.append_pending
    day_ns = 86_400_000_000_000
    next_day = (clock.now_utc_ns() // day_ns + 1) * day_ns
    old = clock.now_utc_ns()

    def moved_append(
        self: AuditLog,
        action: str,
        payload: object,
        context: AuditContext,
        *,
        input_ref: str | None = None,
    ) -> AuditHead:
        clock.step_utc_ns(next_day - clock.now_utc_ns())
        try:
            return original_append(self, action, payload, context, input_ref=input_ref)
        finally:
            clock.step_utc_ns(old - clock.now_utc_ns())

    monkeypatch.setattr(AuditLog, "append_pending", moved_append)
    assert repository.register_ai_proposal(second, maximum_jobs_per_day=2) == second
    rows = lab_owner.call(
        lambda writer: writer.query(
            "SELECT a.ts_utc_ns FROM lab_batch b JOIN audit_log a ON a.seq=b.audit_seq "
            "WHERE b.batch_id=?",
            (second.batch_id,),
        )
    )
    assert rows == [(next_day,)]
    assert clock.now_utc_ns() == old


def test_concurrent_admissions_cannot_both_spend_one_remaining_job(lab_owner: WriterThread) -> None:
    repository = LabRepository(lab_owner)
    first, second = _batch("ai-concurrent-a", count=1), _batch("ai-concurrent-b", count=1)

    def attempt(batch: RegisteredBatch) -> RegisteredBatch | RepositoryError:
        try:
            return repository.register_ai_proposal(batch, maximum_jobs_per_day=1)
        except RepositoryError as error:
            return error

    with ThreadPoolExecutor(max_workers=2) as callers:
        pending = [callers.submit(attempt, batch) for batch in (first, second)]
        results = [item.result(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000) for item in pending]
    accepted = [item for item in results if isinstance(item, RegisteredBatch)]
    refused = [item for item in results if isinstance(item, RepositoryError)]
    assert len(accepted) == len(refused) == 1
    assert str(refused[0]) == "LAB_AI_DAILY_JOB_QUOTA"
    assert len(repository.progress()) == 1


def test_after_registration_budget_failure_retains_actual_admission_without_staging(
    lab_owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = LabRepository(lab_owner)
    spool = Spool(repository)
    batch = _batch("ai-budget")
    expired = TimeoutError("original immutable processing deadline")
    elapsed = False
    original_register = repository.register_ai_proposal

    def register_then_expire(
        value: RegisteredBatch,
        *,
        maximum_jobs_per_day: int,
        check_budget: Callable[[], None] | None = None,
    ) -> RegisteredBatch:
        nonlocal elapsed
        admitted = original_register(
            value, maximum_jobs_per_day=maximum_jobs_per_day, check_budget=check_budget
        )
        elapsed = True
        return admitted

    def budget() -> None:
        if elapsed:
            raise expired

    monkeypatch.setattr(repository, "register_ai_proposal", register_then_expire)
    intake = _intake(repository, spool, batch, check_budget=budget)
    with pytest.raises(LabProposalInterruptedError) as failed:
        intake.handle(_draft(batch))
    assert failed.value.admitted_batch == batch
    assert failed.value.cause is expired
    assert repository.get(batch.batch_id).batch == batch
    assert spool.published == []
    assert _intake(repository, spool, batch, maximum=0).handle(_draft(batch)) == batch
    assert spool.published == [batch.batch_id]


def test_original_caller_budget_reaches_quota_transaction_and_rolls_back_audit(
    lab_owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = LabRepository(lab_owner)
    spool = Spool(repository)
    batch = _batch("ai-budget-in-admission")
    expired = TimeoutError("original processing boundary reached")
    # A virtual deadline edge, not a new wall-time wait or production budget.
    deadline = clock.monotonic_ns() + 1
    before = lab_owner.call(lambda writer: AuditLog(writer, clock).head())
    original_append = AuditLog.append_pending

    def append_at_boundary(
        self: AuditLog,
        action: str,
        payload: object,
        context: AuditContext,
        *,
        input_ref: str | None = None,
    ) -> AuditHead:
        audit = original_append(self, action, payload, context, input_ref=input_ref)
        clock.advance_ns(1)
        return audit

    def budget() -> None:
        if clock.monotonic_ns() >= deadline:
            raise expired

    monkeypatch.setattr(AuditLog, "append_pending", append_at_boundary)
    with pytest.raises(TimeoutError) as failed:
        _intake(repository, spool, batch, check_budget=budget).handle(_draft(batch))
    assert failed.value is expired
    assert repository.progress() == ()
    assert spool.published == []
    assert lab_owner.call(lambda writer: AuditLog(writer, clock).head()) == before


def test_budget_expiring_in_coordinator_store_read_prevents_any_new_spool_effect(
    lab_owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = LabRepository(lab_owner)
    spool = Spool(repository)
    batch = _batch("ai-budget-after-store-read")
    expired = TimeoutError("original processing deadline crossed during Store read")
    elapsed = False
    stage_calls: list[str] = []
    original_get = repository.get
    original_stage = spool.stage

    def read_then_expire(batch_id: str) -> BatchProgress:
        nonlocal elapsed
        progress = original_get(batch_id)
        elapsed = True
        return progress

    def observed_stage(value: RegisteredBatch) -> None:
        stage_calls.append(value.batch_id)
        original_stage(value)

    def budget() -> None:
        if elapsed:
            raise expired

    monkeypatch.setattr(repository, "get", read_then_expire)
    monkeypatch.setattr(spool, "stage", observed_stage)
    with pytest.raises(LabProposalInterruptedError) as failed:
        _intake(repository, spool, batch, check_budget=budget).handle(_draft(batch))
    assert failed.value.admitted_batch == batch
    assert failed.value.cause is expired
    assert original_get(batch.batch_id).batch == batch
    assert original_get(batch.batch_id).stages == ()
    assert stage_calls == []
    assert spool.published == []


def test_staging_error_keeps_admitted_batch_for_original_retry(lab_owner: WriterThread) -> None:
    repository = LabRepository(lab_owner)
    spool = Spool(repository)
    batch = _batch("ai-stage-error")
    error = OSError("declared original spool failure")
    spool.failure = error
    with pytest.raises(LabProposalInterruptedError) as failed:
        _intake(repository, spool, batch).handle(_draft(batch))
    assert failed.value.cause is error
    assert failed.value.admitted_batch == batch
    assert repository.get(batch.batch_id).batch == batch
    spool.failure = None
    assert _intake(repository, spool, batch, maximum=0).handle(_draft(batch)) == batch


def test_budget_crossed_during_stage_retains_completed_stage_without_claiming_timeliness(
    lab_owner: WriterThread,
) -> None:
    repository = LabRepository(lab_owner)
    spool = Spool(repository)
    batch = _batch("ai-stage-budget")
    expired = TimeoutError("original immutable processing deadline")
    elapsed = False

    def mark_elapsed() -> None:
        nonlocal elapsed
        elapsed = True

    def budget() -> None:
        if elapsed:
            raise expired

    spool.after_stage = mark_elapsed
    with pytest.raises(LabProposalInterruptedError) as failed:
        _intake(repository, spool, batch, check_budget=budget).handle(_draft(batch))
    assert failed.value.cause is expired
    assert failed.value.admitted_batch == batch
    assert spool.published == [batch.batch_id]
    assert repository.get(batch.batch_id).stages == ("SPOOLED",)
