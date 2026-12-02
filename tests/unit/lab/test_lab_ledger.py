"""BT8 boundary and anti-overfitting controls; original synthetic BT7 CSCV fixture scores."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from tests.unit.lab import HASH_A, HASH_B, make_job
from trader_domain.lab_ledger import (
    BLOCK_SCORE_PREFIX,
    RAW_RETURN_PREFIX,
    FailedTrial,
    GridPoint,
    IngestCode,
    Registration,
    ResearchImport,
    RunEntry,
    SharpeAccumulator,
    StatisticalPolicy,
    TrialDelivery,
    core_metrics,
    core_report,
    ingest_verdict,
    sealed_series,
    trial_count,
    trial_id,
    trial_key,
)
from trader_domain.lab_records import LabRecord, ReportMetric, ReportRecord, RunSeal, TrialRecord
from trader_domain.lab_spec import ExperimentSpec, JobSpec, RunManifest, TimeWindow
from trader_domain.lab_stats import raw_moments
from trader_domain.lab_vocab import ModelVersions

D = Decimal
RETURNS = (D("-1"), D("0"), D("2"), D("2"))
BLOCKS_B = (D("3"), D("0"), D("-1"), D("-4"))
EFFECTIVE_T = D(4)
SUPPLIED_DSR = D(1)


def registration() -> Registration:
    return Registration(
        experiment=make_job().experiment,
        grid=(
            GridPoint(trial_ref="trial-0001", parameters_sha256=HASH_B),
            GridPoint(trial_ref="trial-0002", parameters_sha256="c" * 64),
        ),
    )


def jobs(reg: Registration | None = None) -> tuple[JobSpec, ...]:
    reg = registration() if reg is None else reg
    context = make_job().context
    return tuple(
        JobSpec(
            experiment=reg.experiment,
            trial_ref=point.trial_ref,
            parameters_sha256=point.parameters_sha256,
            shard=0,
            context=context,
        )
        for point in reg.grid
    )


def policy() -> StatisticalPolicy:
    return StatisticalPolicy(minimum_candidates=2, cash_dominance_max=D("0.5"))


def delivery(
    job: JobSpec,
    *,
    returns: tuple[Decimal, ...] = RETURNS,
    blocks: tuple[Decimal, ...] = RETURNS,
    effective_t: Decimal | None = EFFECTIVE_T,
    supplied_dsr: Decimal = SUPPLIED_DSR,
) -> TrialDelivery:
    values: dict[str, Decimal | None] = {
        "sample.n_eff": effective_t,
        "stress.dsr_family": supplied_dsr,
        "stress.dsr_global": supplied_dsr,
        "stress.pbo": D(0),
    }
    values.update({f"{RAW_RETURN_PREFIX}{i:06d}": value for i, value in enumerate(returns)})
    values.update({f"{BLOCK_SCORE_PREFIX}{i:06d}": value for i, value in enumerate(blocks)})
    records: tuple[LabRecord, ...] = (
        TrialRecord(
            experiment_ref=job.experiment.experiment_ref,
            trial_ref=job.trial_ref,
            sequence=0,
            context=job.context,
            job_sha256=job.digest(),
            outcome="COMPLETED",
        ),
        ReportRecord(
            experiment_ref=job.experiment.experiment_ref,
            trial_ref=job.trial_ref,
            sequence=1,
            context=job.context,
            trade_count=len(returns),
            metrics=tuple(
                ReportMetric(name=name, value=value) for name, value in sorted(values.items())
            ),
        ),
    )
    manifest = RunManifest.for_job(job)
    return TrialDelivery(
        job=job, manifest=manifest, records=records, seal=RunSeal.build(job, manifest, records)
    )


def entries(deliveries: tuple[TrialDelivery | FailedTrial, ...]) -> tuple[RunEntry, ...]:
    result: list[RunEntry] = []
    for item in deliveries:
        if isinstance(item, TrialDelivery):
            result.append(
                RunEntry(kind="RUN_COMPLETED", job=item.job, seal_sha256=item.seal.sha256)
            )
        else:
            result.append(
                RunEntry(
                    kind="RUN_FAILED" if item.outcome == "FAILED" else "RUN_ABORTED",
                    job=item.job,
                    seal_sha256=None,
                )
            )
    return tuple(result)


def test_failed_aborted_and_research_trials_count_without_invented_statistics() -> None:
    first, second = jobs()
    outcomes = (
        delivery(first),
        FailedTrial(job=second, outcome="ABORTED", reason="worker stopped"),
    )
    rows = entries(outcomes)
    assert trial_count(rows) == 2
    stats = core_metrics(outcomes, rows, (), policy())
    assert [row.global_trials for row in stats] == [2, 2]
    assert stats[1].dsr_global is None
    assert stats[1].dsr_family is None
    assert all(row.pbo is None for row in stats)
    failed = RunEntry(kind="RUN_FAILED", job=second, seal_sha256=None)
    research = ResearchImport(
        trial=trial_key(first), research_ref="research-1", evidence_sha256=HASH_A
    )
    assert trial_count((*rows, failed, research)) == 2


def test_unregistered_and_incomplete_grid_are_refused() -> None:
    reg = registration()
    first, second = jobs()
    reg.require_jobs((first, second))
    with pytest.raises(ValueError, match="exact registered grid"):
        reg.require_jobs((first,))
    with pytest.raises(ValueError, match="exact registered grid"):
        reg.require_jobs((first, first))
    foreign = JobSpec(**{**first.model_dump(), "parameters_sha256": "d" * 64})
    assert ingest_verdict(reg, delivery(foreign)) is IngestCode.UNREGISTERED_JOB


def test_boundary_seal_binds_original_records_and_job() -> None:
    first = jobs()[0]
    good = delivery(first)
    assert ingest_verdict(registration(), good) is IngestCode.ACCEPT
    changed = delivery(first, supplied_dsr=D("0.123"))
    bad = TrialDelivery(job=first, manifest=good.manifest, records=changed.records, seal=good.seal)
    assert ingest_verdict(registration(), bad) is IngestCode.SEAL_MISMATCH
    missing = (good.records[1],)
    no_trial = TrialDelivery(
        job=first,
        manifest=good.manifest,
        records=missing,
        seal=RunSeal.build(first, good.manifest, missing),
    )
    assert ingest_verdict(registration(), no_trial) is IngestCode.TRIAL_COUNT_MISMATCH


def test_core_uses_full_n_and_overrides_bundle_supplied_gate_metrics() -> None:
    first, second = jobs()
    outcomes = (delivery(first), delivery(second, returns=BLOCKS_B, blocks=BLOCKS_B))
    base = core_metrics(outcomes, entries(outcomes), (), policy())
    assert base[0].pbo == D("0.666666666667")  # BT7 independent CSCV/CASH golden.
    assert base[0].dsr_global is not None
    assert base[0].dsr_global < 1
    historical = tuple(
        ResearchImport(
            trial=trial_key(first).model_copy(update={"parameters_sha256": f"{i:064x}"}),
            research_ref=f"research-{i}",
            evidence_sha256=HASH_A,
        )
        for i in range(20)
    )
    expanded = core_metrics(outcomes, (*historical, *entries(outcomes)), (), policy())
    assert expanded[0].global_trials == 22
    assert expanded[0].dsr_global is not None
    assert expanded[0].dsr_global < base[0].dsr_global
    authoritative = {row.name: row.value for row in core_report(outcomes[0], expanded[0]).metrics}
    assert authoritative["stress.dsr_global"] == expanded[0].dsr_global
    assert authoritative["stress.pbo"] == D("0.666666666667")
    other_worker_numbers = (delivery(first, supplied_dsr=D(0)), outcomes[1])
    assert (
        core_metrics(
            other_worker_numbers, (*historical, *entries(other_worker_numbers)), (), policy()
        )
        == expanded
    )


def test_missing_effective_sample_size_and_blocks_stay_unknown() -> None:
    first, second = jobs()
    outcomes = (delivery(first, effective_t=None, blocks=()), delivery(second))
    metrics = core_metrics(outcomes, entries(outcomes), (), policy())
    assert metrics[0].dsr_family is None
    assert metrics[0].dsr_global is None
    assert all(item.pbo is None for item in metrics)
    excessive = (delivery(first, effective_t=D(5)), delivery(second))
    with pytest.raises(ValueError, match="cannot exceed"):
        core_metrics(excessive, entries(excessive), (), policy())


def test_pbo_does_not_turn_missing_candidate_coverage_or_cash_dominance_into_evidence() -> None:
    first, second = jobs()
    complete = (delivery(first), delivery(second, returns=BLOCKS_B, blocks=BLOCKS_B))
    too_thin = StatisticalPolicy(minimum_candidates=3, cash_dominance_max=D("0.5"))
    assert all(row.pbo is None for row in core_metrics(complete, entries(complete), (), too_thin))
    negative = (D(-1), D(-2), D(-3), D(-4))
    no_edge = (delivery(first, blocks=negative), delivery(second, blocks=negative))
    assert all(row.pbo is None for row in core_metrics(no_edge, entries(no_edge), (), policy()))


def test_raw_series_gap_or_null_is_not_filled() -> None:
    good = delivery(jobs()[0])
    report = good.records[1]
    assert isinstance(report, ReportRecord)
    changed = tuple(row for row in report.metrics if row.name != "stress.return.000001")
    bad_report = report.model_copy(update={"metrics": changed})
    records = (good.records[0], bad_report)
    bad = TrialDelivery(
        job=good.job,
        manifest=good.manifest,
        records=records,
        seal=RunSeal.build(good.job, good.manifest, records),
    )
    with pytest.raises(ValueError, match="contiguous"):
        sealed_series(bad, RAW_RETURN_PREFIX)


def test_trial_identity_includes_window_but_ignores_model_seed_and_shard() -> None:
    first = jobs()[0]
    shard = first.model_copy(update={"shard": 1})
    models = ModelVersions(
        fill_model_version="fill-2", cost_model_version="cost-2", latency_model_version="latency-2"
    )
    exp = ExperimentSpec(**{**first.experiment.model_dump(), "models": models})
    variant = JobSpec(
        experiment=exp,
        trial_ref=first.trial_ref,
        parameters_sha256=first.parameters_sha256,
        shard=0,
        context=first.context.model_copy(update={"models": models}),
    )
    assert trial_id(trial_key(first)) == trial_id(trial_key(shard)) == trial_id(trial_key(variant))
    later = first.experiment.model_copy(update={"window": TimeWindow(start_ns=0, end_ns=2000)})
    window_job = first.model_copy(update={"experiment": later})
    assert trial_id(trial_key(window_job)) != trial_id(trial_key(first))
    with pytest.raises(ValidationError, match="completed runs cite"):
        RunEntry(kind="RUN_COMPLETED", job=first, seal_sha256=None)


def test_paged_population_variance_matches_known_arithmetic() -> None:
    accumulator = SharpeAccumulator()
    for value in (D(1), D(2), D(3)):
        accumulator.add(value)
    assert accumulator.variance() == 1
    direct = raw_moments((D(1), D(2), D(3)))
    assert direct is not None
    assert accumulator.variance() == direct.sample_variance
