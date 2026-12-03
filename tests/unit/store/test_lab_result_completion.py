"""Original sealed files, one FULL completion and durable replay without another census.

Synthetic result documents test the original custody boundary; they are not
RetuneStudy results, strategy acceptance, or an external completion capability.
"""

from __future__ import annotations

import hashlib
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_lab_ledger import BLOCKS_B, delivery
from tests.unit.store.test_lab import lab_owner, outcomes
from tests.unit.store.test_lab_bundle_ingest import MAX_BYTES, parts
from tests.unit.store.test_lab_registration_source import with_source
from tests.unit.store.test_lab_result_document import audit_head
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.repos import lab as lab_repository
from trader.store.repos.base import RepositoryConflictError
from trader.store.repos.lab import LabRepository
from trader.store.writer_thread import WriterThread
from trader_domain import lab_ledger
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.lab_bundle import JobBundle
from trader_domain.lab_ledger import ResearchImport, core_metrics_with_pbo, trial_key
from trader_domain.lab_result_document import BatchResultDocument
from trader_domain.lab_spec import RegistrationSource
from trader_domain.lab_stats import pbo_cscv
from trader_lab.bundle import write_bundle

if TYPE_CHECKING:
    from pathlib import Path
    from typing import Never

    from trader.store.repos.lab import IngestResult, RegisteredBatch
    from trader_domain.clock import ManualClock
    from trader_domain.lab_ledger import (
        CoreMetric,
        RunEntry,
        StatisticalPolicy,
        TrialOutcome,
        TrialPopulation,
        TrialStatistics,
    )
    from trader_domain.lab_records import ReportRecord
    from trader_domain.lab_stats import CandidateBlocks, PboEstimate

__all__ = ["lab_owner"]

D = Decimal


def result_document(
    batch: RegisteredBatch,
    terminal: tuple[TrialOutcome, ...],
    metrics: tuple[CoreMetric, ...] = (),
    *,
    label: str = "completion-a",
) -> BatchResultDocument:
    assert batch.source is not None
    body = canonical_bytes(
        {
            "synthetic": True,
            "label": label,
            "core_metrics": [loads_strict(row.canonical_bytes()) for row in metrics],
        }
    )
    return BatchResultDocument.for_inputs(
        batch_id=batch.batch_id,
        source=batch.source,
        outcomes=terminal,
        document=RegistrationSource(
            kind="SYNTHETIC_COMPLETION",
            ref=label,
            document_json=body.decode("ascii"),
            sha256=hashlib.sha256(body).hexdigest(),
        ),
    )


def add_original_research(repository: LabRepository, batch: RegisteredBatch) -> None:
    repository.import_research(
        ResearchImport(
            trial=trial_key(batch.jobs[0]).model_copy(update={"parameters_sha256": "e" * 64}),
            research_ref="original-research",
            evidence_sha256="a" * 64,
        )
    )


def forbidden(*_args: object, **_kwargs: object) -> Never:
    pytest.fail("committed replay must not run completion, population or metric kernels")


def publish_original_trials(outputs: Path, batch: RegisteredBatch) -> None:
    for index, job in enumerate(batch.jobs):
        row = delivery(job) if index == 0 else delivery(job, returns=BLOCKS_B, blocks=BLOCKS_B)
        directory = outputs / batch.batch_id / job.digest()
        directory.mkdir(parents=True)
        write_bundle(
            directory, JobBundle(row.job, row.manifest, row.records, row.seal), max_bytes=MAX_BYTES
        )


def assert_reopened_original(
    owner: WriterThread,
    data_dir: Path,
    clock: ManualClock,
    terminal: tuple[TrialOutcome, ...],
    result: IngestResult,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = audit_head(owner, clock)
    monkeypatch.setattr(lab_repository, "_population", forbidden)
    monkeypatch.setattr(lab_repository, "core_metrics_with_pbo", forbidden)
    owner.close()
    restarted = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        repository = LabRepository(restarted)
        assert repository.get(result.batch_id).result == result
        replayed = repository.ingest(result.batch_id, terminal, result_completion=forbidden)
        assert replayed == result
        assert audit_head(restarted, clock) == before
        assert len(repository.trial_keys()) == result.global_trial_count
    finally:
        restarted.close()


def test_real_sealed_bundle_completes_after_original_metrics_before_retirement_and_reopens(
    lab_owner: WriterThread,
    tmp_path: Path,
    data_dir: Path,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inputs, outputs = tmp_path / "inputs", tmp_path / "outputs"
    inputs.mkdir(mode=0o700)
    outputs.mkdir(mode=0o700)
    repository, _, coordinator, ingest = parts(lab_owner, inputs, outputs)
    registered = coordinator.start(with_source())
    add_original_research(repository, registered)
    publish_original_trials(outputs, registered)
    terminal = ingest.outcomes(registered.batch_id)
    cscv = pbo_cscv
    estimates: list[PboEstimate] = []
    completed: list[BatchResultDocument] = []

    def observed_cscv(
        candidates: tuple[CandidateBlocks, ...],
        *,
        minimum_candidates: int,
        cash_dominance_max: Decimal,
    ) -> PboEstimate:
        value = cscv(
            candidates,
            minimum_candidates=minimum_candidates,
            cash_dominance_max=cash_dominance_max,
        )
        estimates.append(value)
        return value

    def complete(
        *,
        batch: RegisteredBatch,
        outcomes: tuple[TrialOutcome, ...],
        metrics: tuple[CoreMetric, ...],
        reports: tuple[ReportRecord, ...],
        pbo: PboEstimate | None,
    ) -> BatchResultDocument:
        assert batch == registered
        assert outcomes == terminal
        assert len(estimates) == 1
        assert pbo is not None
        assert pbo is estimates[0]
        assert pbo.probability == D("0.666666666667")
        assert all(row.global_trials == 3 for row in metrics)
        assert all(row.family_trials == 3 for row in metrics)
        assert len(reports) == 2
        for report, metric in zip(reports, metrics, strict=True):
            values = {row.name: row.value for row in report.metrics}
            assert values["stress.pbo"] == pbo.probability
            assert values["stress.dsr_global"] == metric.dsr_global
            assert metric.dsr_global is not None
            assert metric.dsr_global < 1
        original = result_document(batch, outcomes, metrics)
        completed.append(original)
        return original

    monkeypatch.setattr(lab_ledger, "pbo_cscv", observed_cscv)
    result = coordinator.finish(registered.batch_id, terminal, result_completion=complete)
    assert len(estimates) == 1
    assert completed == [result.result_document]
    assert repository.get(registered.batch_id).stages == ("SPOOLED", "DONE", "RETIRED")
    assert not (outputs / registered.batch_id).exists()
    assert result.completed == 2
    assert result.failed == 0
    assert result.result_document is not None
    rows = lab_owner.call(
        lambda writer: writer.query(
            "SELECT result_json,audit_seq FROM lab_ingest WHERE batch_id=?",
            (registered.batch_id,),
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    raw, sequence = rows[0]
    assert type(raw) is str
    assert type(sequence) is int
    assert loads_strict(raw.encode("ascii")) == loads_strict(result.canonical_bytes())
    payload = lab_owner.call(
        lambda writer: AuditLog(writer, clock).payload(sequence),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert payload["result_document_sha256"] == result.result_document.digest()
    assert_reopened_original(lab_owner, data_dir, clock, terminal, result, monkeypatch)


@pytest.mark.parametrize("documented", [False, True])
def test_factory_replay_returns_even_legacy_none_without_late_completion_or_new_census(
    lab_owner: WriterThread,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
    documented: bool,
) -> None:
    repository = LabRepository(lab_owner)
    registered = repository.register(with_source())
    terminal = outcomes()
    original = result_document(registered, terminal) if documented else None
    committed = repository.ingest(registered.batch_id, terminal, result_document=original)
    before = audit_head(lab_owner, clock)
    monkeypatch.setattr(lab_repository, "_population", forbidden)
    monkeypatch.setattr(lab_repository, "core_metrics_with_pbo", forbidden)
    assert (
        repository.ingest(registered.batch_id, terminal, result_completion=forbidden) == committed
    )
    assert repository.ingest(registered.batch_id, terminal, result_document=original) == committed
    changed = result_document(registered, terminal, label="completion-b")
    with pytest.raises(RepositoryConflictError, match="COMMITTED_DOCUMENT_CONFLICT"):
        repository.ingest(registered.batch_id, terminal, result_document=changed)
    assert repository.get(registered.batch_id).result == committed
    assert audit_head(lab_owner, clock) == before
    if not documented:
        assert committed.result_document is None
        assert "result_document" not in committed.model_dump()


def test_missing_completion_document_keeps_actual_failed_trial_census_and_legacy_wire(
    lab_owner: WriterThread,
) -> None:
    repository = LabRepository(lab_owner)
    registered = repository.register(with_source())
    observed: list[tuple[CoreMetric, ...]] = []

    def unavailable(
        *,
        batch: RegisteredBatch,
        outcomes: tuple[TrialOutcome, ...],
        metrics: tuple[CoreMetric, ...],
        reports: tuple[ReportRecord, ...],
        pbo: PboEstimate | None,
    ) -> None:
        assert batch == registered
        assert len(outcomes) == 2
        assert len(reports) == 1
        assert pbo is None
        observed.append(metrics)

    result = repository.ingest(registered.batch_id, outcomes(), result_completion=unavailable)
    assert observed == [result.metrics]
    assert result.result_document is None
    assert "result_document" not in result.model_dump()
    assert result.completed == 1
    assert result.failed == 1
    assert result.global_trial_count == 2
    assert all(row.pbo is None for row in result.metrics)
    assert len(repository.trial_keys()) == 2


def test_explicit_document_and_completion_are_mutually_exclusive_before_full_work(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    registered = repository.register(with_source())
    terminal = outcomes()
    before = audit_head(lab_owner, clock)
    with pytest.raises(ValueError, match="LAB_RESULT_DOCUMENT_COMPLETION_CONFLICT"):
        repository.ingest(
            registered.batch_id,
            terminal,
            result_document=result_document(registered, terminal),
            result_completion=forbidden,
        )
    assert repository.get(registered.batch_id).result is None
    assert repository.trial_keys() == ()
    assert audit_head(lab_owner, clock) == before


@pytest.mark.parametrize(
    ("fault", "error"),
    [("factory", RuntimeError), ("before", TimeoutError), ("after", TimeoutError)],
)
def test_factory_failure_or_original_immutable_deadline_rolls_back_without_census_changes(
    lab_owner: WriterThread,
    data_dir: Path,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    error: type[Exception],
) -> None:
    deadline = clock.monotonic_ns() + 1

    def check_budget() -> None:
        if clock.monotonic_ns() >= deadline:
            raise TimeoutError("original immutable completion deadline")

    repository = LabRepository(lab_owner, check_budget=check_budget)
    registered = repository.register(with_source())
    add_original_research(repository, registered)
    original_keys = repository.trial_keys()
    before = audit_head(lab_owner, clock)
    calculate = core_metrics_with_pbo
    completed: list[BatchResultDocument] = []

    def measured(
        outcomes: tuple[TrialOutcome, ...],
        entries: tuple[RunEntry | ResearchImport, ...],
        history: tuple[TrialStatistics, ...],
        policy: StatisticalPolicy,
        *,
        population: TrialPopulation | None = None,
    ) -> tuple[tuple[CoreMetric, ...], PboEstimate | None]:
        result = calculate(outcomes, entries, history, policy, population=population)
        if fault == "before":
            clock.advance_ns(1)
        return result

    def complete(
        *,
        batch: RegisteredBatch,
        outcomes: tuple[TrialOutcome, ...],
        metrics: tuple[CoreMetric, ...],
        reports: tuple[ReportRecord, ...],
        pbo: PboEstimate | None,
    ) -> BatchResultDocument:
        assert len(reports) == 1
        assert pbo is None
        if fault == "factory":
            raise RuntimeError("original completion failure")
        document = result_document(batch, outcomes, metrics)
        completed.append(document)
        clock.advance_ns(1)
        return document

    monkeypatch.setattr(lab_repository, "core_metrics_with_pbo", measured)
    with pytest.raises(error, match=r"original (completion failure|immutable completion deadline)"):
        repository.ingest(registered.batch_id, outcomes(), result_completion=complete)
    assert len(completed) == (1 if fault == "after" else 0)
    assert repository.get(registered.batch_id).result is None
    assert repository.trial_keys() == original_keys
    assert audit_head(lab_owner, clock) == before
    lab_owner.close()
    restarted = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        recovered = LabRepository(restarted, check_budget=check_budget)
        assert recovered.get(registered.batch_id).result is None
        assert recovered.trial_keys() == original_keys
        assert audit_head(restarted, clock) == before
        if fault != "factory":
            with pytest.raises(TimeoutError, match="original immutable completion deadline"):
                recovered.ingest(registered.batch_id, outcomes(), result_completion=complete)
            assert recovered.get(registered.batch_id).result is None
            assert recovered.trial_keys() == original_keys
            assert audit_head(restarted, clock) == before
    finally:
        restarted.close()


def test_actual_document_validation_expiring_original_budget_rolls_back_and_reopens(
    lab_owner: WriterThread,
    data_dir: Path,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deadline = clock.monotonic_ns() + 1

    def check_budget() -> None:
        if clock.monotonic_ns() >= deadline:
            raise TimeoutError("original document validation deadline")

    repository = LabRepository(lab_owner, check_budget=check_budget)
    registered = repository.register(with_source())
    add_original_research(repository, registered)
    original_keys = repository.trial_keys()
    before = audit_head(lab_owner, clock)
    require_inputs = BatchResultDocument.require_inputs
    validated: list[BatchResultDocument] = []
    produced: list[BatchResultDocument] = []

    def actual_validation(
        self: BatchResultDocument,
        *,
        batch_id: str,
        source: RegistrationSource | None,
        outcomes: tuple[TrialOutcome, ...],
    ) -> None:
        require_inputs(self, batch_id=batch_id, source=source, outcomes=outcomes)
        validated.append(self)
        clock.advance_ns(deadline - clock.monotonic_ns())

    def complete(
        *,
        batch: RegisteredBatch,
        outcomes: tuple[TrialOutcome, ...],
        metrics: tuple[CoreMetric, ...],
        reports: tuple[ReportRecord, ...],
        pbo: PboEstimate | None,
    ) -> BatchResultDocument:
        assert len(reports) == 1
        assert pbo is None
        document = result_document(batch, outcomes, metrics)
        produced.append(document)
        return document

    monkeypatch.setattr(BatchResultDocument, "require_inputs", actual_validation)
    with pytest.raises(TimeoutError, match="original document validation deadline"):
        repository.ingest(registered.batch_id, outcomes(), result_completion=complete)
    assert len(validated) == 1
    assert produced == validated
    assert repository.get(registered.batch_id).result is None
    assert repository.trial_keys() == original_keys
    assert audit_head(lab_owner, clock) == before
    lab_owner.close()
    restarted = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        recovered = LabRepository(restarted, check_budget=check_budget)
        assert recovered.get(registered.batch_id).result is None
        assert recovered.trial_keys() == original_keys
        assert audit_head(restarted, clock) == before
    finally:
        restarted.close()
