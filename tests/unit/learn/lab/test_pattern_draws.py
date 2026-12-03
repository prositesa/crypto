"""Actual P12 Store reads; controlled sealed DATA is not a matched-pattern source."""

# ruff: noqa: INP001 -- This assigned test is the only new file in its namespace.

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_financial_document import references
from tests.unit.lab.test_lab_ledger import delivery
from tests.unit.lab.test_lab_ledger import policy as statistical_policy
from tests.unit.lab.test_reference_lifecycle import closed_source
from tests.unit.store.conftest import clock, data_dir
from tests.unit.store.test_lab import batch, lab_owner, outcomes
from tests.unit.store.test_lab_registration_source import source as registration_source
from tests.unit.store.test_lab_registration_source import with_source
from tests.unit.store.test_lab_result_document import audit_head, document

from trader.learn.lab.pattern_draws import (
    FinancialEpisodeFacts,
    PatternDrawDeadlineError,
    PatternDrawHold,
    PatternDrawReader,
)
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.errors import StatementRefusedError
from trader.store.repos.base import RepositoryConflictError, RepositoryError
from trader.store.repos.lab import LabRepository, RegisteredBatch
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS
from trader_domain.lab_financial_document import FinancialEpisodeMissing
from trader_domain.lab_ledger import GridPoint, Registration, TrialDelivery
from trader_domain.lab_records import FinancialEpisodeRecord, RunSeal
from trader_domain.lab_result_document import BatchResultDocument
from trader_domain.lab_spec import RegistrationSource, RunManifest
from trader_domain.latency_model import Profile
from trader_domain.risk_intent import RiskBook
from trader_lab.financial_document import financial_episode_document, financial_episode_record
from trader_lab.lifecycle import bind_reference_closure_candidate, reference_lifecycle_prefix

if TYPE_CHECKING:
    from pathlib import Path
    from typing import Literal, NoReturn

    from trader.store.connection import Params, Row
    from trader_domain.clock import ManualClock
    from trader_domain.lab_spec import JobSpec
    from trader_domain.risk_inputs import InstrumentRiskSpec
    from trader_lab.finance import ReferenceFinanceSnapshot
    from trader_lab.lifecycle import BoundReferenceClosureCandidate

__all__ = ["clock", "data_dir", "lab_owner"]

D = Decimal
BYTE_ALLOCATION = 1024 * 1024
RECORD_ALLOCATION = 256
BASELINE_DRAWS = 1000
PHYSICAL_READ = (
    "WITH RECURSIVE retained_read(n) AS "
    "(VALUES(1) UNION ALL SELECT n+1 FROM retained_read WHERE n<1000000) "
    "SELECT sum(n) FROM retained_read"
)
MISSING_MATCHED_SOURCE = {
    PatternDrawHold.PATTERN_PREREGISTRATION_SOURCE_UNAVAILABLE,
    PatternDrawHold.PAIRED_R_SOURCE_UNAVAILABLE,
    PatternDrawHold.MATCHED_STRATUM_SOURCE_UNAVAILABLE,
    PatternDrawHold.RISK_UNIT_PROVENANCE_UNAVAILABLE,
    PatternDrawHold.CLUSTER_DEPENDENCE_SOURCE_UNAVAILABLE,
    PatternDrawHold.BASELINE_DRAW_SOURCE_UNAVAILABLE,
}


def horizon(current: WriterThread) -> int:
    return current.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def reader(repository: LabRepository) -> PatternDrawReader:
    return PatternDrawReader(repository, max_records=RECORD_ALLOCATION, max_bytes=BYTE_ALLOCATION)


def test_original_registration_cut_does_not_make_later_ingest_visible(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    registered = repository.register(with_source())
    registration_cut = audit_head(lab_owner, clock)
    inspection = reader(repository)
    before = inspection.read(
        registered.batch_id,
        registered.jobs[0].trial_ref,
        through_audit=registration_cut,
        deadline_ns=horizon(lab_owner),
    )
    assert before.partial_source is None
    assert before.candidate is None
    assert before.holds == (PatternDrawHold.INGEST_NOT_VISIBLE_AT_CUT,)
    repository.ingest(registered.batch_id, outcomes(), result_document=document(registered))
    ingest_cut = audit_head(lab_owner, clock)
    assert ingest_cut.sequence > registration_cut.sequence
    assert (
        inspection.read(
            registered.batch_id,
            registered.jobs[0].trial_ref,
            through_audit=registration_cut,
            deadline_ns=horizon(lab_owner),
        )
        == before
    )
    visible = inspection.read(
        registered.batch_id,
        registered.jobs[0].trial_ref,
        through_audit=ingest_cut,
        deadline_ns=horizon(lab_owner),
    )
    assert visible.partial_source is not None
    assert visible.partial_source.receipt.ingest_audit == ingest_cut
    assert visible.candidate is None


def test_original_seal_seed_window_and_specific_receipt_survive_retirement_and_reopen(
    lab_owner: WriterThread, data_dir: Path, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    registered = repository.register(with_source())
    original = outcomes()
    completed = original[0]
    assert isinstance(completed, TrialDelivery)
    result = repository.ingest(registered.batch_id, original, result_document=document(registered))
    committed_cut = audit_head(lab_owner, clock)
    repository.stage(registered.batch_id, "DONE")
    repository.stage(registered.batch_id, "RETIRED")
    lab_owner.call(
        lambda writer: AuditLog(writer, clock).append(
            "CONTROLLED_UNRELATED_PATTERN_READ",
            {"component": "unit"},
            AuditContext("SYSTEM", "unit.pattern-read", RiskBook.BACKTEST),
        )
    )
    later_cut = audit_head(lab_owner, clock)
    assert later_cut.sequence > committed_cut.sequence
    read = reader(repository).read(
        registered.batch_id,
        completed.job.trial_ref,
        through_audit=later_cut,
        deadline_ns=horizon(lab_owner),
    )
    facts = read.partial_source
    assert facts is not None
    assert facts.registered == registered
    assert facts.receipt.result == result
    assert facts.receipt.ingest_audit == committed_cut
    assert facts.origin.ingest_audit == committed_cut
    assert facts.origin.entry.job == completed.job
    assert facts.origin.outcome == completed
    assert facts.origin.entry.seal_sha256 == completed.seal.sha256
    assert facts.origin.outcome.job.context.seed == registered.jobs[0].context.seed
    assert facts.origin.outcome.job.experiment.window == registered.registration.experiment.window
    assert facts.origin.outcome.job.context.models == registered.jobs[0].context.models
    assert (
        facts.origin.outcome.job.context.data_manifest_hash
        == completed.job.context.data_manifest_hash
    )
    assert facts.sealed_return_series is not None
    assert facts.sealed_block_series is not None
    assert read.candidate is None
    assert set(read.holds) == MISSING_MATCHED_SOURCE
    assert audit_head(lab_owner, clock) == later_cut
    lab_owner.close()
    restarted = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        assert (
            reader(LabRepository(restarted)).read(
                registered.batch_id,
                completed.job.trial_ref,
                through_audit=later_cut,
                deadline_ns=horizon(restarted),
            )
            == read
        )
        assert audit_head(restarted, clock) == later_cut
    finally:
        restarted.close()


def test_generic_documents_and_thousand_sealed_scalars_do_not_become_matched_draws(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    registered = repository.register(with_source())
    controlled_returns = (D("0.1"),) * BASELINE_DRAWS
    sealed = tuple(
        delivery(job, returns=controlled_returns, blocks=controlled_returns, effective_t=None)
        for job in registered.jobs
    )
    assert registered.source is not None
    retained_document = BatchResultDocument.for_inputs(
        batch_id=registered.batch_id,
        source=registered.source,
        outcomes=sealed,
        document=document(registered).document,
    )
    repository.ingest(registered.batch_id, sealed, result_document=retained_document)
    cut = audit_head(lab_owner, clock)
    read = reader(repository).read(
        registered.batch_id,
        sealed[0].job.trial_ref,
        through_audit=cut,
        deadline_ns=horizon(lab_owner),
    )
    facts = read.partial_source
    assert facts is not None
    assert facts.registered.source == registered.source
    assert facts.receipt.result.result_document == retained_document
    assert facts.sealed_return_series == controlled_returns
    assert facts.sealed_block_series == controlled_returns
    assert len(facts.sealed_return_series) == BASELINE_DRAWS
    assert read.candidate is None
    assert set(read.holds) == MISSING_MATCHED_SOURCE
    assert audit_head(lab_owner, clock) == cut


def test_failed_and_unregistered_trials_keep_explicit_missing_source_results(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    registered = repository.register(batch())
    original = outcomes()
    repository.ingest(registered.batch_id, original)
    cut = audit_head(lab_owner, clock)
    failed = reader(repository).read(
        registered.batch_id,
        original[1].job.trial_ref,
        through_audit=cut,
        deadline_ns=horizon(lab_owner),
    )
    assert failed.partial_source is not None
    assert failed.partial_source.origin.outcome == original[1]
    assert failed.partial_source.origin.entry.seal_sha256 is None
    assert failed.partial_source.sealed_return_series is None
    assert failed.partial_source.sealed_block_series is None
    assert failed.candidate is None
    assert set(failed.holds) == MISSING_MATCHED_SOURCE | {
        PatternDrawHold.TRIAL_NOT_COMPLETED,
        PatternDrawHold.REGISTRATION_DOCUMENT_UNAVAILABLE,
        PatternDrawHold.RESULT_DOCUMENT_UNAVAILABLE,
    }
    absent = reader(repository).read(
        registered.batch_id,
        "not-registered",
        through_audit=cut,
        deadline_ns=horizon(lab_owner),
    )
    assert absent.partial_source is None
    assert absent.candidate is None
    assert absent.holds == (PatternDrawHold.TRIAL_NOT_REGISTERED,)
    assert audit_head(lab_owner, clock) == cut


def test_encoded_preflight_and_original_record_allocation_never_truncate_source(
    lab_owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = LabRepository(lab_owner)
    registered = repository.register(with_source())
    repository.ingest(registered.batch_id, outcomes(), result_document=document(registered))
    cut = audit_head(lab_owner, clock)

    def forbidden_decode(*_args: object, **_kwargs: object) -> NoReturn:
        pytest.fail("metadata allocation preflight must precede original result decoding")

    with monkeypatch.context() as patch:
        patch.setattr(LabRepository, "ingest_at_cut", forbidden_decode)
        read = PatternDrawReader(repository, max_records=RECORD_ALLOCATION, max_bytes=1).read(
            registered.batch_id,
            registered.jobs[0].trial_ref,
            through_audit=cut,
            deadline_ns=horizon(lab_owner),
        )
    assert read.partial_source is None
    assert read.candidate is None
    assert read.holds == (PatternDrawHold.SOURCE_ALLOCATION_LIMIT,)
    assert audit_head(lab_owner, clock) == cut
    with pytest.raises(RepositoryError, match="LAB_ORIGIN_RECORD_LIMIT"):
        PatternDrawReader(repository, max_records=0, max_bytes=BYTE_ALLOCATION).read(
            registered.batch_id,
            registered.jobs[0].trial_ref,
            through_audit=cut,
            deadline_ns=horizon(lab_owner),
        )
    assert audit_head(lab_owner, clock) == cut


class OriginalReadBudgetEndedError(RuntimeError):
    pass


@dataclass(slots=True)
class PhysicalRead:
    active: bool = False
    checks: int = 0
    completed: bool = False


def test_independent_scoped_repository_budget_keeps_original_source_and_writer_lease(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    registered = repository.register(with_source())
    repository.ingest(registered.batch_id, outcomes(), result_document=document(registered))
    cut = audit_head(lab_owner, clock)
    deadline_ns = horizon(lab_owner)
    expected = reader(repository).read(
        registered.batch_id,
        registered.jobs[0].trial_ref,
        through_audit=cut,
        deadline_ns=deadline_ns,
    )

    def read_without_parent(writer: WriterConnection) -> None:
        assert writer._active_read_budget() is None
        assert not writer.transaction_active
        current = reader(LabRepository(lab_owner, check_budget=writer.check_read_budget))
        actual = current.read(
            registered.batch_id,
            registered.jobs[0].trial_ref,
            through_audit=cut,
            deadline_ns=deadline_ns,
        )
        assert actual == expected
        assert actual.partial_source is not None
        assert actual.partial_source.registered == registered
        assert actual.partial_source.origin.ingest_audit == cut
        assert actual.candidate is None
        assert set(actual.holds) == MISSING_MATCHED_SOURCE
        assert writer._active_read_budget() is None
        assert writer._read_budget_check is None
        assert writer._read_budget_error is None
        assert writer.audit_observer_owned
        assert not writer.transaction_active
        assert writer.query("SELECT 1") == [(1,)]
        assert AuditLog(writer, clock).head() == cut

    lab_owner.call(read_without_parent)
    assert audit_head(lab_owner, clock) == cut


@pytest.mark.parametrize("ending", ["deadline", "repository"])
def test_original_deadline_and_repository_budget_interrupt_real_writer_sql(
    lab_owner: WriterThread,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
    ending: Literal["deadline", "repository"],
) -> None:
    original = LabRepository(lab_owner)
    registered = original.register(with_source())
    original.ingest(registered.batch_id, outcomes(), result_document=document(registered))
    cut = audit_head(lab_owner, clock)
    deadline_ns = horizon(lab_owner)
    observed = PhysicalRead()
    actual_clock, actual_query = clock.monotonic_ns, WriterConnection.query

    def original_budget() -> None:
        if ending == "repository" and observed.active:
            observed.checks += 1
            if observed.checks == 2:
                raise OriginalReadBudgetEndedError("unchanged original repository budget ended")

    def measured_clock() -> int:
        if ending == "deadline" and observed.active:
            observed.checks += 1
            if observed.checks == 2:
                clock.advance_ns(deadline_ns - actual_clock())
        return actual_clock()

    def query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        if sql.startswith("SELECT length(CAST(b.batch_json AS BLOB))"):
            observed.active = True
            try:
                actual_query(writer, PHYSICAL_READ)
                observed.completed = True
            finally:
                observed.active = False
        return actual_query(writer, sql, params)

    repository = LabRepository(lab_owner, check_budget=original_budget)
    with monkeypatch.context() as patch:
        patch.setattr(clock, "monotonic_ns", measured_clock)
        patch.setattr(WriterConnection, "query", query)
        expected = (
            PatternDrawDeadlineError if ending == "deadline" else OriginalReadBudgetEndedError
        )
        with pytest.raises(expected):
            reader(repository).read(
                registered.batch_id,
                registered.jobs[0].trial_ref,
                through_audit=cut,
                deadline_ns=deadline_ns,
            )
    assert observed.checks == 2
    assert not observed.completed
    if ending == "deadline":
        assert clock.monotonic_ns() == deadline_ns
    else:
        assert clock.monotonic_ns() < deadline_ns
    assert lab_owner.call(lambda writer: writer.query("SELECT 1")) == [(1,)]
    assert audit_head(lab_owner, clock) == cut


def test_same_writer_parent_read_lease_is_preserved_and_original_budget_still_runs(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    registered = repository.register(with_source())
    repository.ingest(registered.batch_id, outcomes(), result_document=document(registered))
    cut = audit_head(lab_owner, clock)
    checks: list[str] = []
    original = LabRepository(lab_owner, check_budget=lambda: checks.append("repository"))
    inspection = reader(original)

    def read_with_parent(writer: WriterConnection) -> None:
        with writer.read_budget(lambda: checks.append("parent")):
            lease = writer._active_read_budget()
            result = inspection.read(
                registered.batch_id,
                registered.jobs[0].trial_ref,
                through_audit=cut,
                deadline_ns=horizon(lab_owner),
            )
            assert writer._active_read_budget() is lease
            assert result.partial_source is not None
            assert result.candidate is None

    lab_owner.call(read_with_parent)
    assert "repository" in checks
    assert "parent" in checks
    assert audit_head(lab_owner, clock) == cut


@pytest.mark.parametrize("scoped_repository", [False, True])
def test_earlier_pattern_deadline_interrupts_physical_sql_under_original_parent_lease(  # noqa: PLR0915 -- One physical interruption and restoration share the same live parent lease.
    lab_owner: WriterThread,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
    scoped_repository: bool,
) -> None:
    repository = LabRepository(lab_owner)
    registered = repository.register(with_source())
    repository.ingest(registered.batch_id, outcomes(), result_document=document(registered))
    cut = audit_head(lab_owner, clock)
    inspection = reader(repository)
    now = clock.monotonic_ns()
    parent_deadline = now + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    child_deadline = now + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS // 2
    assert now < child_deadline < parent_deadline
    observed = PhysicalRead()
    actual_clock, actual_query = clock.monotonic_ns, WriterConnection.query
    parent_checks = 0

    def parent_check() -> None:
        nonlocal parent_checks
        parent_checks += 1
        if actual_clock() >= parent_deadline:
            raise TimeoutError("original pattern parent deadline")

    def measured_clock() -> int:
        if observed.active:
            observed.checks += 1
            if observed.checks == 2:
                clock.advance_ns(child_deadline - actual_clock())
        return actual_clock()

    def query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        if sql.startswith("SELECT length(CAST(b.batch_json AS BLOB))"):
            observed.active = True
            try:
                actual_query(writer, PHYSICAL_READ)
                observed.completed = True
            finally:
                observed.active = False
        return actual_query(writer, sql, params)

    def read_with_parent(writer: WriterConnection) -> None:
        assert not writer.transaction_active
        with writer.read_budget(parent_check):
            token = writer._active_read_budget()
            assert token is not None
            checks_before = parent_checks
            current = (
                reader(LabRepository(lab_owner, check_budget=writer.check_read_budget))
                if scoped_repository
                else inspection
            )
            with pytest.raises(PatternDrawDeadlineError, match="PATTERN_ORIGINAL_DEADLINE_ENDED"):
                current.read(
                    registered.batch_id,
                    registered.jobs[0].trial_ref,
                    through_audit=cut,
                    deadline_ns=child_deadline,
                )
            assert observed.checks == 2  # Native query entry, then SQLite VM progress.
            assert not observed.completed
            assert actual_clock() == child_deadline < parent_deadline
            assert parent_checks > checks_before
            assert writer._active_read_budget() is token
            assert writer._read_budget_check is parent_check
            assert writer._read_budget_error is None
            assert not writer.transaction_active
            assert writer.query("SELECT 1") == [(1,)]
            with pytest.raises(StatementRefusedError):
                writer.execute("DELETE FROM lab_batch WHERE 0")
            assert writer._active_read_budget() is token
            assert writer._read_budget_check is parent_check
            assert AuditLog(writer, clock).head() == cut
        assert writer._active_read_budget() is None
        assert writer.audit_observer_owned
        assert writer.query("SELECT 1") == [(1,)]

    with monkeypatch.context() as patch:
        patch.setattr(clock, "monotonic_ns", measured_clock)
        patch.setattr(WriterConnection, "query", query)
        lab_owner.call(read_with_parent)
    assert audit_head(lab_owner, clock) == cut


def test_original_repository_budget_still_refuses_python_path_under_parent_lease(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    registered = repository.register(with_source())
    repository.ingest(registered.batch_id, outcomes(), result_document=document(registered))
    cut = audit_head(lab_owner, clock)
    original = OriginalReadBudgetEndedError("original repository Python budget ended")
    checks = 0

    def repository_check() -> None:
        nonlocal checks
        checks += 1
        if checks == 2:
            raise original

    def read_with_parent(writer: WriterConnection) -> None:
        def parent_check() -> None:
            if clock.monotonic_ns() >= deadline_ns:
                raise TimeoutError("original parent Python budget ended")

        deadline_ns = horizon(lab_owner)
        with writer.read_budget(parent_check):
            token = writer._active_read_budget()
            assert token is not None
            inspection = reader(LabRepository(lab_owner, check_budget=repository_check))
            with pytest.raises(OriginalReadBudgetEndedError) as caught:
                inspection.read(
                    registered.batch_id,
                    registered.jobs[0].trial_ref,
                    through_audit=cut,
                    deadline_ns=deadline_ns,
                )
            assert caught.value is original
            assert checks == 2
            assert writer._active_read_budget() is token
            assert writer._read_budget_check is parent_check
            assert writer._read_budget_error is None
            assert writer.query("SELECT 1") == [(1,)]
        assert writer._active_read_budget() is None
        assert writer.audit_observer_owned

    lab_owner.call(read_with_parent)
    assert audit_head(lab_owner, clock) == cut


def test_pending_caller_transaction_cannot_claim_committed_pattern_source(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    registered = repository.register(with_source())
    repository.ingest(registered.batch_id, outcomes(), result_document=document(registered))
    cut = audit_head(lab_owner, clock)

    def pending(writer: WriterConnection) -> None:
        with (
            writer.transaction(),
            pytest.raises(RepositoryError, match="PATTERN_COMMITTED_SOURCE_REQUIRED"),
        ):
            reader(repository).read(
                registered.batch_id,
                registered.jobs[0].trial_ref,
                through_audit=cut,
                deadline_ns=horizon(lab_owner),
            )

    lab_owner.call(pending)
    assert audit_head(lab_owner, clock) == cut


@dataclass(frozen=True, slots=True)
class FinancialFixture:
    registered: RegisteredBatch
    completed: TrialDelivery
    closures: tuple[BoundReferenceClosureCandidate, ...]
    snapshots: tuple[ReferenceFinanceSnapshot, ...]


def financial_batch(job: JobSpec, source: RegistrationSource) -> RegisteredBatch:
    return RegisteredBatch(
        registration=Registration(
            experiment=job.experiment,
            grid=(GridPoint(trial_ref=job.trial_ref, parameters_sha256=job.parameters_sha256),),
        ),
        jobs=(job,),
        policy=statistical_policy(),
        deadline_utc_ns=batch().deadline_utc_ns,
        source=source,
    )


def financial_fixture(
    registered: RegisteredBatch,
    instrument: InstrumentRiskSpec,
    snapshots: tuple[ReferenceFinanceSnapshot, ...],
    *,
    closure_batch_id: str,
    source: RegistrationSource | None,
) -> FinancialFixture:
    job = registered.jobs[0]
    # These two structural terminal rows remain controlled component DATA. The
    # original financial producer below supplies the actual R/risk facts, and no
    # report scalar or worker-runtime authority is claimed for this fixture.
    controlled = delivery(job, returns=(), blocks=(), effective_t=None, supplied_dsr=D(0))
    closures = []
    rows = list(controlled.records)
    for snapshot in snapshots:
        original = bind_reference_closure_candidate(
            reference_lifecycle_prefix(snapshot).closed[0],
            snapshot,
            job=job,
            batch_id=closure_batch_id,
            instrument=instrument,
        )
        assert original is not None
        closures.append(original)
        original_document = financial_episode_document(
            job, original, snapshot, replace(references(), registration_source=source)
        )
        rows.append(financial_episode_record(original_document, sequence=len(rows)))
    records = tuple(rows)
    manifest = RunManifest.for_job(job)
    return FinancialFixture(
        registered,
        TrialDelivery(
            job=job,
            manifest=manifest,
            records=records,
            seal=RunSeal.build(job, manifest, records),
        ),
        tuple(closures),
        snapshots,
    )


def assert_original_financial_fact(
    fact: FinancialEpisodeFacts,
    row: FinancialEpisodeRecord,
    closure: BoundReferenceClosureCandidate,
    snapshot: ReferenceFinanceSnapshot,
    completed: TrialDelivery,
) -> None:
    original = row.document
    assert fact.record == row
    assert fact.record_sha256 == hashlib.sha256(row.canonical_bytes()).hexdigest()
    assert fact.job_sha256 == completed.job.digest()
    assert fact.run_seal_sha256 == completed.seal.sha256
    assert fact.book is RiskBook.BACKTEST
    assert fact.hypothetical is True
    assert fact.profile is snapshot.profile
    assert fact.missing_bindings == closure.missing_bindings == original.missing_bindings
    assert fact.missing_facts == original.missing_facts
    assert original.net_r == closure.net_r
    assert original.native_cash_change == closure.native_cash_change
    assert original.original_risk == closure.original_risk
    assert original.original_risk.risk_unit.fraction() > 0
    assert original.net_r.canonical_bytes() == closure.net_r.canonical_bytes()
    assert original.original_risk.risk_unit.canonical_bytes() == (
        closure.original_risk.risk_unit.canonical_bytes()
    )
    assert original.cash_settlement_currency == snapshot.engine.profile.margin_asset
    assert original.commission_asset == snapshot.engine.profile.commission_asset
    assert original.fee_source_ref == snapshot.engine.profile.fee_source
    assert original.funding_source_ref == snapshot.engine.profile.funding_source
    assert original.job.context.models.cost_model_version == (
        completed.job.context.models.cost_model_version
    )
    assert original.job.context.seed == completed.job.context.seed
    assert original.job.experiment.window == completed.job.experiment.window
    assert original.registered_pair_role_ref is None
    assert original.matched_stratum_ref is None
    assert original.cluster_ref is None
    assert original.dependence_lags is None
    assert original.cost_policy_ref is None
    assert FinancialEpisodeMissing.REGISTERED_PAIR_ROLE_REFERENCE in fact.missing_facts
    assert FinancialEpisodeMissing.COST_POLICY_REFERENCE in fact.missing_facts


def test_original_financial_producer_seal_and_full_ingest_keep_exact_risk_and_missing_facts(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    job, instrument, snapshots = closed_source()
    repository = LabRepository(lab_owner)
    registered = repository.register(financial_batch(job, registration_source()))
    fixture = financial_fixture(
        registered,
        instrument,
        snapshots,
        closure_batch_id=registered.batch_id,
        source=registered.source,
    )
    repository.ingest(registered.batch_id, (fixture.completed,))
    cut = audit_head(lab_owner, clock)
    read = reader(repository).read(
        registered.batch_id,
        job.trial_ref,
        through_audit=cut,
        deadline_ns=horizon(lab_owner),
    )
    partial = read.partial_source
    assert partial is not None
    assert partial.receipt.ingest_audit == partial.origin.ingest_audit == cut
    assert partial.origin.outcome == fixture.completed
    assert partial.sealed_return_series == partial.sealed_block_series == ()
    assert tuple(fact.profile for fact in partial.financial_episodes) == (
        Profile.BASE,
        Profile.STRESS,
    )
    records = tuple(
        row for row in fixture.completed.records if isinstance(row, FinancialEpisodeRecord)
    )
    for fact, row, closure, snapshot in zip(
        partial.financial_episodes, records, fixture.closures, snapshots, strict=True
    ):
        assert_original_financial_fact(fact, row, closure, snapshot, fixture.completed)
    assert read.candidate is None
    assert set(read.holds) == (
        MISSING_MATCHED_SOURCE - {PatternDrawHold.RISK_UNIT_PROVENANCE_UNAVAILABLE}
    ) | {
        PatternDrawHold.FINANCIAL_BINDINGS_INCOMPLETE,
        PatternDrawHold.FINANCIAL_FACTS_INCOMPLETE,
        PatternDrawHold.RESULT_DOCUMENT_UNAVAILABLE,
    }
    assert audit_head(lab_owner, clock) == cut


def test_original_financial_facts_use_ingest_cut_and_survive_specific_receipt_reopen(
    lab_owner: WriterThread, data_dir: Path, clock: ManualClock
) -> None:
    job, instrument, snapshots = closed_source()
    repository = LabRepository(lab_owner)
    registered = repository.register(financial_batch(job, registration_source()))
    registration_cut = audit_head(lab_owner, clock)
    fixture = financial_fixture(
        registered,
        instrument,
        snapshots,
        closure_batch_id=registered.batch_id,
        source=registered.source,
    )
    repository.ingest(registered.batch_id, (fixture.completed,))
    committed = audit_head(lab_owner, clock)
    invisible = reader(repository).read(
        registered.batch_id,
        job.trial_ref,
        through_audit=registration_cut,
        deadline_ns=horizon(lab_owner),
    )
    assert invisible.partial_source is None
    assert invisible.holds == (PatternDrawHold.INGEST_NOT_VISIBLE_AT_CUT,)
    repository.stage(registered.batch_id, "DONE")
    repository.stage(registered.batch_id, "RETIRED")
    lab_owner.call(
        lambda writer: AuditLog(writer, clock).append(
            "CONTROLLED_UNRELATED_FINANCIAL_PATTERN_READ",
            {"component": "unit-only-financial-record-custody"},
            AuditContext("SYSTEM", "unit.pattern-financial-read", RiskBook.BACKTEST),
        )
    )
    later_cut = audit_head(lab_owner, clock)
    original = reader(repository).read(
        registered.batch_id,
        job.trial_ref,
        through_audit=later_cut,
        deadline_ns=horizon(lab_owner),
    )
    assert original.partial_source is not None
    assert original.partial_source.receipt.ingest_audit == committed
    assert original.partial_source.origin.ingest_audit == committed
    assert original.partial_source.financial_episodes
    assert original.candidate is None
    lab_owner.close()
    restarted = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        assert (
            reader(LabRepository(restarted)).read(
                registered.batch_id,
                job.trial_ref,
                through_audit=later_cut,
                deadline_ns=horizon(restarted),
            )
            == original
        )
        assert audit_head(restarted, clock) == later_cut
    finally:
        restarted.close()


@pytest.mark.parametrize("foreign", ["batch", "registration"])
def test_original_foreign_batch_or_source_is_not_attributed_to_the_target_registration(
    lab_owner: WriterThread, clock: ManualClock, foreign: Literal["batch", "registration"]
) -> None:
    job, instrument, snapshots = closed_source()
    repository = LabRepository(lab_owner)
    target = repository.register(financial_batch(job, registration_source()))
    external_json = canonical_bytes({"component": "independent-financial-registration"})
    independent = repository.register(
        financial_batch(
            job,
            RegistrationSource(
                kind="CONTROLLED_INDEPENDENT_REGISTRATION",
                ref="component-independent-financial-registration",
                document_json=external_json.decode("ascii"),
                sha256=hashlib.sha256(external_json).hexdigest(),
            ),
        )
    )
    assert target.batch_id != independent.batch_id
    fixture = financial_fixture(
        target,
        instrument,
        snapshots,
        closure_batch_id=independent.batch_id if foreign == "batch" else target.batch_id,
        source=independent.source if foreign == "registration" else target.source,
    )
    repository.ingest(target.batch_id, (fixture.completed,))
    cut = audit_head(lab_owner, clock)
    error = (
        "PATTERN_ORIGINAL_FINANCIAL_BATCH_DISAGREES"
        if foreign == "batch"
        else "PATTERN_ORIGINAL_FINANCIAL_REGISTRATION_DISAGREES"
    )
    with pytest.raises(RepositoryConflictError, match=error):
        reader(repository).read(
            target.batch_id,
            job.trial_ref,
            through_audit=cut,
            deadline_ns=horizon(lab_owner),
        )
    assert repository.get(target.batch_id).result is not None
    assert repository.get(independent.batch_id).result is None
    assert audit_head(lab_owner, clock) == cut
