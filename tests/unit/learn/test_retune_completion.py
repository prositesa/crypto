"""Pure completion and FULL custody on explicit synthetic mathematical records.

Original Shortfall/statistical kernels produce the measurements. Eligible test
records are sealed once before measurement; these fixtures claim no FIRE,
physical run, native 100-trade sample or strategy acceptance.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.test_lab_study_measurements import (
    declared_math_projection,
    study_inputs,
)
from tests.unit.lab.test_lab_gate import GOOD, PROMO
from tests.unit.lab.test_lab_ledger import RETURNS, delivery, entries
from tests.unit.lab.test_retune_measurements import case, ordinary_case
from tests.unit.store.conftest import clock, data_dir
from tests.unit.store.test_lab import lab_owner
from trader.learn import retune_completion as completion_module
from trader.learn.retune_completion import RetuneResultCompletion
from trader.store import core_database_settings
from trader.store.repos.lab import LabRepository
from trader.store.writer_thread import WriterThread
from trader_domain.lab_bundle import JobBundle, decode_bundle
from trader_domain.lab_gate import LabGateLimits, LabPromoValues, evaluate
from trader_domain.lab_ledger import (
    FailedTrial,
    TrialDelivery,
    core_metrics_with_pbo,
    core_report,
)
from trader_domain.lab_records import LabRecord, ReportMetric, ReportRecord, TrialRecord
from trader_domain.lab_retune_gate import RetuneGatePolicy
from trader_domain.lab_retune_ingest import ingest_study_result
from trader_domain.lab_retune_result import build_retune_study_document
from trader_domain.lab_retune_study import reduce_study
from trader_domain.lab_study_measurements import (
    StudyMeasurementInput,
    StudyMeasurementsProjection,
    build_study_measurement_delivery,
)

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from tests.unit.lab.test_retune_measurements import Case
    from trader_domain.clock import ManualClock
    from trader_domain.lab_gate import LabGateResult
    from trader_domain.lab_ledger import CoreMetric, TrialOutcome
    from trader_domain.lab_result_document import BatchResultDocument
    from trader_domain.lab_retune_gate import StudyNumbers
    from trader_domain.lab_retune_grid import RetuneGrid
    from trader_domain.lab_retune_plan import RetuneStudyPlan
    from trader_domain.lab_retune_study import Evaluation, RetuneStudyResult
    from trader_domain.lab_spec import JobSpec, RegistrationSource
    from trader_domain.lab_stats import PboEstimate
    from trader_domain.lab_study_measurements import (
        StudyMeasurementDelivery,
        StudyMeasurementSpec,
    )

__all__ = ["clock", "data_dir", "lab_owner"]

D = Decimal


@dataclass(frozen=True)
class CompletionCase:
    original: Case
    spec: StudyMeasurementSpec
    packet: StudyMeasurementInput
    delivery: StudyMeasurementDelivery
    outcomes: tuple[TrialOutcome, ...]
    metrics: tuple[CoreMetric, ...]
    reports: tuple[ReportRecord, ...]
    pbo: PboEstimate | None


def gate_policy() -> RetuneGatePolicy:
    return RetuneGatePolicy(
        stress_multiple=D(2),
        min_pbo_candidates=16,
        pbo_max=D("0.20"),
        paired_lcb_above=D(0),
    )


def _eligible_bundle(original: Case, job: JobSpec, *, negative: bool) -> JobBundle:
    financial = next(
        (row.records for row in original.outcomes if isinstance(row, JobBundle) and row.job == job),
        (),
    )
    # Independent raw block inputs match the original episode operands. The
    # otherwise source-less third candidate keeps its own declared raw series.
    if job.trial_ref == original.plan.status_quo_id:
        blocks = (D(0), D(0), D(0), D(0))
    elif financial:
        blocks = (D("-0.5"),) * 4 if negative else (D("1.5"), D("3.5"), D("5.5"), D("7.5"))
    else:
        blocks = (D(-1), D(-2), D(-3), D(-4)) if negative else (D(1), D(2), D(3), D(4))
    declared = delivery(job, returns=RETURNS, blocks=blocks, effective_t=D(4))
    supplied_report = next(row for row in declared.records if isinstance(row, ReportRecord))
    values = {**GOOD, **{row.name: row.value for row in supplied_report.metrics}}
    sequence = len(financial)
    records: tuple[LabRecord, ...] = (
        *financial,
        TrialRecord(
            experiment_ref=job.experiment.experiment_ref,
            trial_ref=job.trial_ref,
            sequence=sequence,
            context=job.context,
            job_sha256=job.digest(),
            outcome="COMPLETED",
        ),
        ReportRecord(
            experiment_ref=job.experiment.experiment_ref,
            trial_ref=job.trial_ref,
            sequence=sequence + 1,
            context=job.context,
            trade_count=len(financial) if financial else len(RETURNS),
            metrics=tuple(
                ReportMetric(name=name, value=value) for name, value in sorted(values.items())
            ),
        ),
    )
    bundle = JobBundle.build(job, records)
    return decode_bundle(b"".join(bundle.lines()), max_bytes=1_048_576, max_records=32)


def completion_case(*, negative: bool = False, missing_cost: bool = False) -> CompletionCase:
    if negative or missing_cost:
        operands = (
            tuple((D(95), D(-10)) for _ in range(8))
            if negative
            else tuple((D(110 + 10 * i), D(20 + 20 * i)) for i in range(8))
        )
        original = case(
            quantity=D(2),
            stop=D(90),
            exits_cash=operands,
            cost_ref=None if missing_cost else "synthetic-math-2x",
        )
    else:
        original = ordinary_case()
    bundles = tuple(
        _eligible_bundle(original, job, negative=negative) for job in original.batch.jobs
    )
    original = replace(original, outcomes=bundles)
    _, spec, packet = study_inputs(original)
    measured = declared_math_projection(original)
    delivered = build_study_measurement_delivery(spec, packet, measured, max_bytes=8_388_608)
    outcomes: tuple[TrialOutcome, ...] = tuple(
        TrialDelivery(job=row.job, manifest=row.manifest, records=row.records, seal=row.seal)
        for row in bundles
    )
    metrics, pbo = core_metrics_with_pbo(outcomes, entries(outcomes), (), original.batch.policy)
    reports = tuple(
        core_report(row, metric)
        for row, metric in zip(outcomes, metrics, strict=True)
        if isinstance(row, TrialDelivery)
    )
    return CompletionCase(original, spec, packet, delivered, outcomes, metrics, reports, pbo)


def completion(value: CompletionCase) -> RetuneResultCompletion:
    return RetuneResultCompletion(
        spec=value.spec,
        packet=value.packet,
        delivery=value.delivery,
        promo=LabPromoValues.model_validate(PROMO),
        limits=LabGateLimits(max_drawdown_fraction=D("0.10")),
        policy=gate_policy(),
    )


def assemble(value: CompletionCase) -> BatchResultDocument | None:
    return completion(value)(
        batch=value.original.batch,
        outcomes=value.outcomes,
        metrics=value.metrics,
        reports=value.reports,
        pbo=value.pbo,
    )


def decoded(value: CompletionCase, document: BatchResultDocument) -> RetuneStudyResult:
    return ingest_study_result(
        value.original.plan,
        value.original.grid,
        document.document.document_json.encode("ascii"),
        result_id=document.document.ref,
        policy=gate_policy(),
    )


def test_actual_original_kernels_and_authoritative_reports_are_joined_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    value = completion_case()
    counts = [0, 0, 0]

    def observed_gate(
        report: ReportRecord, promo: LabPromoValues, limits: LabGateLimits
    ) -> LabGateResult:
        counts[0] += 1
        assert report in value.reports
        return evaluate(report, promo, limits)

    def observed_reduce(
        plan: RetuneStudyPlan,
        grid: RetuneGrid,
        evaluations: Iterable[Evaluation],
        study: StudyNumbers,
        policy: RetuneGatePolicy,
    ) -> RetuneStudyResult:
        counts[1] += 1
        return reduce_study(plan, grid, evaluations, study, policy)

    def observed_build(
        *,
        batch_id: str,
        registration_source: RegistrationSource,
        jobs: tuple[JobSpec, ...],
        outcomes: tuple[TrialOutcome, ...],
        result: RetuneStudyResult,
    ) -> BatchResultDocument:
        counts[2] += 1
        return build_retune_study_document(
            batch_id=batch_id,
            registration_source=registration_source,
            jobs=jobs,
            outcomes=outcomes,
            result=result,
        )

    monkeypatch.setattr(completion_module, "evaluate", observed_gate)
    monkeypatch.setattr(completion_module, "reduce_study", observed_reduce)
    monkeypatch.setattr(completion_module, "build_retune_study_document", observed_build)
    document = assemble(value)
    assert document is not None
    result = decoded(value, document)
    assert counts == [3, 1, 1]
    assert tuple(row.candidate_id for row in result.candidates) == value.original.plan.candidate_ids
    assert result.objectives == (D("4.5"), D(0), None)
    assert result.failures == ()
    assert value.pbo is not None
    assert result.study.pbo == value.pbo.probability
    assert result.study.candidate_count == 3
    assert result.study.no_edge is False
    assert result.study.cost_multiple is None
    assert result.candidates[0].cost_multiple == D(2)
    assert result.candidates[-1].cost_multiple is None
    assert result.candidates[-1].paired_lcb is None
    by_report = {row.trial_ref: row for row in value.reports}
    for candidate in result.candidates:
        native = evaluate(
            by_report[candidate.candidate_id],
            LabPromoValues.model_validate(PROMO),
            LabGateLimits(max_drawdown_fraction=D("0.10")),
        )
        assert candidate.lab is not None
        assert candidate.lab.reasons == tuple(reason.value for reason in native.reasons)
    variant_id = value.original.plan.candidate_ids[0]
    variant = next(row for row in value.outcomes if row.job.trial_ref == variant_id)
    assert isinstance(variant, TrialDelivery)
    supplied = next(row for row in variant.records if isinstance(row, ReportRecord))
    assert next(row.value for row in supplied.metrics if row.name == "stress.dsr_family") == D(1)
    metric = next(row for row in value.metrics if row.trial_ref == variant_id)
    assert metric.dsr_family is not None
    assert metric.dsr_family < D(1)
    assert result.candidates[0].lab is not None
    assert "LAB.DSR_FAMILY_LOW" in result.candidates[0].lab.reasons
    document.require_inputs(
        batch_id=value.original.batch.batch_id,
        source=value.original.batch.source,
        outcomes=value.outcomes,
    )


@pytest.mark.parametrize("negative", [False, True])
def test_original_pbo_status_and_candidate_count_survive_even_when_probability_is_zero(
    negative: bool,
) -> None:
    value = completion_case(negative=negative)
    assert value.pbo is not None
    assert value.pbo.probability == D(0)
    assert value.pbo.candidate_count == 3
    assert value.pbo.status == ("NO_EDGE" if negative else "INSUFFICIENT_CANDIDATES")
    document = assemble(value)
    assert document is not None
    result = decoded(value, document)
    assert result.study.pbo == D(0)
    assert result.study.candidate_count == 3
    assert result.study.no_edge is negative
    for row in result.outcomes:
        assert ("NO_EDGE" in tuple(reason.value for reason in row.reasons)) is negative
        assert "PBO_TOO_FEW_CANDIDATES" in tuple(reason.value for reason in row.reasons)


def test_missing_original_cost_keeps_measurement_and_gate_inputs_unknown() -> None:
    value = completion_case(missing_cost=True)
    document = assemble(value)
    assert document is not None
    result = decoded(value, document)
    assert result.objectives == (None, None, None)
    assert result.study.cost_multiple is None
    assert all(row.cost_multiple is None for row in result.candidates)
    assert all(row.paired_lcb is None for row in result.candidates)
    assert all(
        "MISSING_STUDY_COST_MULTIPLE" in tuple(reason.value for reason in row.reasons)
        for row in result.outcomes
    )


def test_full_completion_commits_with_original_result_and_reopens_without_recomputation(
    lab_owner: WriterThread, data_dir: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    value = completion_case()
    repository = LabRepository(lab_owner)
    batch = repository.register(value.original.batch)
    producer = completion(value)
    committed = repository.ingest(batch.batch_id, value.outcomes, result_completion=producer)
    assert committed.completed == 3
    assert committed.failed == 0
    assert committed.global_trial_count == 3
    assert committed.result_document is not None
    assert decoded(value, committed.result_document).study.candidate_count == 3
    assert committed.reports == value.reports
    original_bytes = committed.canonical_bytes()
    lab_owner.close()
    restarted = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        recovered = LabRepository(restarted)

        def no_recompute(*_args: object, **_kwargs: object) -> BatchResultDocument | None:
            pytest.fail("a committed FULL replay must not recalculate the original completion")

        monkeypatch.setattr(completion_module, "reduce_study", no_recompute)
        replayed = recovered.ingest(batch.batch_id, value.outcomes, result_completion=producer)
        assert replayed.canonical_bytes() == original_bytes
        assert recovered.get(batch.batch_id).result == committed
        assert len(recovered.trial_keys()) == 3
    finally:
        restarted.close()


def test_missing_original_pbo_keeps_failed_and_aborted_outcomes_durable_without_a_document(
    lab_owner: WriterThread,
) -> None:
    value = completion_case()
    first = value.outcomes[0]
    failed = FailedTrial(
        job=value.original.batch.jobs[1], outcome="FAILED", reason="original-source-failed"
    )
    aborted = FailedTrial(
        job=value.original.batch.jobs[2], outcome="ABORTED", reason="original-source-cancelled"
    )
    outcomes: tuple[TrialOutcome, ...] = (first, failed, aborted)
    # This is a separate original terminal census, not a modified sealed success.
    metrics, pbo = core_metrics_with_pbo(
        outcomes, entries(outcomes), (), value.original.batch.policy
    )
    assert pbo is None
    assert [row.global_trials for row in metrics] == [3, 3, 3]
    reports = tuple(
        core_report(row, metric)
        for row, metric in zip(outcomes, metrics, strict=True)
        if isinstance(row, TrialDelivery)
    )
    # No numerical producer ran for this separate terminal census. Retain its
    # original unstarted projection rather than relabelling earlier measurements.
    packet = StudyMeasurementInput(
        subject_sha256=value.spec.digest(),
        outcomes=(value.packet.outcomes[0], failed, aborted),
        sources=(),
        cpcv_policy=value.packet.cpcv_policy,
        cscv_windows=value.packet.cscv_windows,
        bootstrap_policy=value.packet.bootstrap_policy,
        cost_policy=value.packet.cost_policy,
        allocation=value.packet.allocation,
    )
    projection = StudyMeasurementsProjection(
        design=None, candidates=(), source_unavailable=(), compiled_sources=()
    )
    delivered = build_study_measurement_delivery(
        value.spec, packet, projection, max_bytes=8_388_608
    )
    producer = RetuneResultCompletion(
        spec=value.spec,
        packet=packet,
        delivery=delivered,
        promo=LabPromoValues.model_validate(PROMO),
        limits=LabGateLimits(max_drawdown_fraction=D("0.10")),
        policy=gate_policy(),
    )
    assert (
        producer(
            batch=value.original.batch, outcomes=outcomes, metrics=metrics, reports=reports, pbo=pbo
        )
        is None
    )
    repository = LabRepository(lab_owner)
    batch = repository.register(value.original.batch)
    committed = repository.ingest(batch.batch_id, outcomes, result_completion=producer)
    assert committed.result_document is None
    assert committed.completed == 1
    assert committed.failed == 2
    assert committed.global_trial_count == 3
    progress = repository.get(batch.batch_id)
    assert progress.result == committed
    assert len(repository.trial_keys()) == 3
    assert (
        repository.origin_for(
            batch.batch_id, failed.job.trial_ref, max_records=0, max_bytes=8_388_608
        ).outcome
        == failed
    )
    assert (
        repository.origin_for(
            batch.batch_id, aborted.job.trial_ref, max_records=0, max_bytes=8_388_608
        ).outcome
        == aborted
    )
    assert failed.reason == "original-source-failed"
    assert aborted.reason == "original-source-cancelled"
