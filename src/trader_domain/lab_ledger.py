"""BT8 append-only trial identities and core-owned sealed-result statistics (L0).

The Store inserts registrations before spooling and terminal outcomes before retiring jobs.
Every distinct rule/parameters/window/universe trial counts, including failed and aborted
trials. Models, seeds and shards do not create independent trials. There is no ledger hash
chain or own-output compare/refuse step. RunSeal remains the corruption check at the lab/core
process boundary. Only core computes authoritative DSR/PBO, using the complete ledger N.
"""

from dataclasses import dataclass
from decimal import Decimal, localcontext
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import Field, StrictInt, model_validator

from trader_domain.lab_records import LabRecord, ReportMetric, ReportRecord, RunSeal, TrialRecord
from trader_domain.lab_spec import ExperimentSpec, JobSpec, RunManifest, TimeWindow
from trader_domain.lab_stats import (
    MAX_CANDIDATES,
    MAX_SERIES,
    CandidateBlocks,
    PboEstimate,
    SearchSize,
    correlation_clusters,
    deflation_report,
    pbo_cscv,
    raw_moments,
)
from trader_domain.lab_vocab import LabModel, Nanoseconds, RecordDecimal, Ref
from trader_domain.learn_stats import LEARN_CTX
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import Sha256Hex

MAX_GRID_POINTS = MAX_CANDIDATES
MIN_VARIANCE_COUNT = 2
RAW_RETURN_PREFIX = "stress.return."
BLOCK_SCORE_PREFIX = "stress.block."


class TrialKey(LabModel):
    rule_spec_sha256: Sha256Hex
    parameters_sha256: Sha256Hex
    window: TimeWindow
    universe_rule_sha256: Sha256Hex


class GridPoint(LabModel):
    trial_ref: Ref
    parameters_sha256: Sha256Hex


class Registration(LabModel):
    kind: Literal["REGISTERED"] = "REGISTERED"
    experiment: ExperimentSpec
    grid: Annotated[tuple[GridPoint, ...], Field(min_length=1, max_length=MAX_GRID_POINTS)]

    @model_validator(mode="after")
    def _grid_identity(self) -> Self:
        refs = tuple(point.trial_ref for point in self.grid)
        if tuple(sorted(dict.fromkeys(refs))) != refs:
            raise ValueError("grid points occur once each, ordered by trial_ref")
        if len({point.parameters_sha256 for point in self.grid}) != len(refs):
            raise ValueError("registered grid points have distinct parameter identities")
        return self

    def require_jobs(self, jobs: tuple[JobSpec, ...]) -> None:
        """One exact job per grid point in this batch; another seed is another batch, not N."""
        points = tuple(
            sorted(
                (
                    GridPoint(trial_ref=job.trial_ref, parameters_sha256=job.parameters_sha256)
                    for job in jobs
                ),
                key=lambda point: point.trial_ref,
            )
        )
        if points != self.grid or any(job.experiment != self.experiment for job in jobs):
            raise ValueError("batch jobs must cover the exact registered grid once")


class RunEntry(LabModel):
    kind: Literal["RUN_COMPLETED", "RUN_FAILED", "RUN_ABORTED"]
    job: JobSpec
    seal_sha256: Sha256Hex | None

    @model_validator(mode="after")
    def _seal(self) -> Self:
        if (self.kind == "RUN_COMPLETED") != (self.seal_sha256 is not None):
            raise ValueError("completed runs cite a seal; failed/aborted runs have none")
        return self


class ResearchImport(LabModel):
    kind: Literal["RESEARCH_IMPORT"] = "RESEARCH_IMPORT"
    trial: TrialKey
    research_ref: Ref
    evidence_sha256: Sha256Hex


type LedgerEntry = Registration | RunEntry | ResearchImport


def trial_key(job: JobSpec) -> TrialKey:
    checked = JobSpec.model_validate(job)
    return TrialKey(
        rule_spec_sha256=checked.experiment.rule_spec_sha256,
        parameters_sha256=checked.parameters_sha256,
        window=checked.experiment.window,
        universe_rule_sha256=checked.experiment.universe_rule_sha256,
    )


def trial_id(key: TrialKey) -> str:
    return TrialKey.model_validate(key).digest()


def effective_trial_count(candidates: tuple[CandidateBlocks, ...], *, rho: Decimal) -> int:
    return len(correlation_clusters(candidates, rho=rho))


def registered(registrations: tuple[Registration, ...], job: JobSpec) -> bool:
    point = GridPoint(trial_ref=job.trial_ref, parameters_sha256=job.parameters_sha256)
    return any(item.experiment == job.experiment and point in item.grid for item in registrations)


def counted_trial(entry: RunEntry | ResearchImport) -> TrialKey:
    return entry.trial if isinstance(entry, ResearchImport) else trial_key(entry.job)


def trial_count(entries: tuple[RunEntry | ResearchImport, ...]) -> int:
    return len({trial_id(counted_trial(entry)) for entry in entries})


class IngestCode(StrEnum):
    ACCEPT = "ACCEPT"
    UNREGISTERED_JOB = "UNREGISTERED_JOB"
    SEAL_MISMATCH = "SEAL_MISMATCH"
    TRIAL_COUNT_MISMATCH = "TRIAL_COUNT_MISMATCH"


class TrialDelivery(LabModel):
    """One exact worker output. No unsealed scores or bundle-provided gate numbers are inputs."""

    job: JobSpec
    manifest: RunManifest
    records: tuple[LabRecord, ...]
    seal: RunSeal


class FailedTrial(LabModel):
    job: JobSpec
    outcome: Literal["FAILED", "ABORTED"]
    reason: Ref


type TrialOutcome = TrialDelivery | FailedTrial


def ingest_verdict(registration: Registration, delivery: TrialDelivery) -> IngestCode:
    if not registered((registration,), delivery.job):
        return IngestCode.UNREGISTERED_JOB
    if delivery.job.context.book not in {RiskBook.BACKTEST, RiskBook.SIMULATION}:
        raise ValueError("BT8 lab ingest accepts BACKTEST/SIMULATION, never PAPER/LIVE evidence")
    try:
        sealed = delivery.seal.verify(delivery.job, delivery.manifest, delivery.records)
    except ValueError:
        sealed = False
    if not sealed:
        return IngestCode.SEAL_MISMATCH
    trials = tuple(row for row in delivery.records if isinstance(row, TrialRecord))
    reports = tuple(row for row in delivery.records if isinstance(row, ReportRecord))
    if len(trials) != 1 or len(reports) != 1:
        return IngestCode.TRIAL_COUNT_MISMATCH
    return IngestCode.ACCEPT


def sealed_series(delivery: TrialDelivery, prefix: str) -> tuple[Decimal, ...]:
    """Indexed raw DATA from the sealed report; gaps/nulls refuse instead of inventing returns."""
    reports = tuple(row for row in delivery.records if isinstance(row, ReportRecord))
    if len(reports) != 1:
        raise ValueError("one report per sealed trial is required")
    rows = tuple(metric for metric in reports[0].metrics if metric.name.startswith(prefix))
    if len(rows) > MAX_SERIES:
        raise ValueError("sealed statistical series exceeds the kernel allocation bound")
    if any(
        row.name != f"{prefix}{index:06d}" or row.value is None for index, row in enumerate(rows)
    ):
        raise ValueError("sealed series indices are contiguous and values are explicit")
    return tuple(row.value for row in rows if row.value is not None)


class StatisticalPolicy(LabModel):
    minimum_candidates: Annotated[StrictInt, Field(ge=1, le=MAX_CANDIDATES)]
    cash_dominance_max: Annotated[RecordDecimal, Field(ge=0, le=1)]


class TrialStatistics(LabModel):
    trial_id: Sha256Hex
    family_sha256: Sha256Hex
    returns: Annotated[tuple[RecordDecimal, ...], Field(max_length=MAX_SERIES)]
    effective_t: RecordDecimal | None


def trial_statistics(delivery: TrialDelivery) -> TrialStatistics:
    returns = sealed_series(delivery, RAW_RETURN_PREFIX)
    report = next(row for row in delivery.records if isinstance(row, ReportRecord))
    effective = next((row.value for row in report.metrics if row.name == "sample.n_eff"), None)
    if effective is not None and not 0 <= effective <= len(returns):
        raise ValueError("effective sample size cannot exceed the actual sealed observations")
    return TrialStatistics(
        trial_id=trial_id(trial_key(delivery.job)),
        family_sha256=delivery.job.experiment.rule_spec_sha256,
        returns=returns,
        effective_t=effective,
    )


class CoreMetric(LabModel):
    trial_ref: Ref
    family_trials: Nanoseconds
    global_trials: Nanoseconds
    dsr_family: RecordDecimal | None
    dsr_global: RecordDecimal | None
    pbo: RecordDecimal | None


class TrialPopulation(LabModel):
    """Core census and full-population variance; never accepted from a worker bundle."""

    family_sha256: Sha256Hex
    family_trials: Nanoseconds
    global_trials: Nanoseconds
    family_variance: Annotated[RecordDecimal, Field(ge=0)]
    global_variance: Annotated[RecordDecimal, Field(ge=0)]


@dataclass(slots=True)
class SharpeAccumulator:
    """Bounded-memory Welford sample variance over the complete core-owned trial census."""

    count: int = 0
    mean: Decimal = Decimal(0)
    sum_squared_deviation: Decimal = Decimal(0)

    def add(self, value: Decimal) -> None:
        with localcontext(LEARN_CTX):
            self.count += 1
            delta = value - self.mean
            self.mean += delta / self.count
            self.sum_squared_deviation += delta * (value - self.mean)

    def variance(self) -> Decimal:
        with localcontext(LEARN_CTX):
            return (
                Decimal(0)
                if self.count < MIN_VARIANCE_COUNT
                else self.sum_squared_deviation / (self.count - 1)
            )


def core_report(delivery: TrialDelivery, metric: CoreMetric) -> ReportRecord:
    """The only report passed to the gate; worker-provided DSR/PBO are display inputs only."""
    report = next(row for row in delivery.records if isinstance(row, ReportRecord))
    if metric.trial_ref != report.trial_ref:
        raise ValueError("core metric belongs to this exact trial")
    replacements = {
        "stress.dsr_family": metric.dsr_family,
        "stress.dsr_global": metric.dsr_global,
        "stress.pbo": metric.pbo,
    }
    values = {row.name: row.value for row in report.metrics}
    values.update(replacements)
    return ReportRecord(
        experiment_ref=report.experiment_ref,
        trial_ref=report.trial_ref,
        sequence=report.sequence,
        context=report.context,
        trade_count=report.trade_count,
        metrics=tuple(
            ReportMetric(name=name, value=value) for name, value in sorted(values.items())
        ),
    )


def _variance(rows: tuple[TrialStatistics, ...]) -> Decimal:
    values: list[Decimal] = []
    for row in rows:
        moments = raw_moments(row.returns)
        if moments is not None and moments.sharpe is not None:
            values.append(moments.sharpe)
    moments = raw_moments(tuple(values))
    # The BT7 DSR kernel applies max(variance,1/T). Missing failures add to N, never a return.
    return Decimal(0) if moments is None else moments.sample_variance


def core_metrics(
    outcomes: tuple[TrialOutcome, ...],
    entries: tuple[RunEntry | ResearchImport, ...],
    history: tuple[TrialStatistics, ...],
    policy: StatisticalPolicy,
    *,
    population: TrialPopulation | None = None,
) -> tuple[CoreMetric, ...]:
    """Compute once in core. N includes every outcome; no passing-only selection or metric copy."""
    return core_metrics_with_pbo(outcomes, entries, history, policy, population=population)[0]


def core_metrics_with_pbo(
    outcomes: tuple[TrialOutcome, ...],
    entries: tuple[RunEntry | ResearchImport, ...],
    history: tuple[TrialStatistics, ...],
    policy: StatisticalPolicy,
    *,
    population: TrialPopulation | None = None,
) -> tuple[tuple[CoreMetric, ...], PboEstimate | None]:
    """Retain the original once-computed CSCV evidence beside its authoritative metrics."""
    keys = {trial_id(counted_trial(entry)): counted_trial(entry) for entry in entries}
    current = tuple(
        trial_statistics(outcome) for outcome in outcomes if isinstance(outcome, TrialDelivery)
    )
    # Latest completed delivery of a trial replaces its earlier statistical sample, not its N.
    samples = {row.trial_id: row for row in (*history, *current)}
    global_rows = tuple(samples.values())
    blocks: list[CandidateBlocks] = []
    for outcome in outcomes:
        if isinstance(outcome, TrialDelivery):
            scores = sealed_series(outcome, BLOCK_SCORE_PREFIX)
            if scores:
                blocks.append(CandidateBlocks(candidate_ref=outcome.job.trial_ref, scores=scores))
    complete = len(blocks) == len(outcomes)
    pbo = None
    pbo_result: PboEstimate | None = None
    if complete:
        pbo_result = pbo_cscv(
            tuple(blocks),
            minimum_candidates=policy.minimum_candidates,
            cash_dominance_max=policy.cash_dominance_max,
        )
        if pbo_result.status == "ESTIMATE":
            pbo = pbo_result.probability
    result: list[CoreMetric] = []
    with localcontext(LEARN_CTX):
        for outcome in outcomes:
            family = outcome.job.experiment.rule_spec_sha256
            family_count = sum(key.rule_spec_sha256 == family for key in keys.values())
            family_rows = tuple(row for row in global_rows if row.family_sha256 == family)
            global_count = len(keys)
            family_variance, global_variance = _variance(family_rows), _variance(global_rows)
            if population is not None:
                if population.family_sha256 != family:
                    raise ValueError("core census belongs to the exact registered family")
                family_count, global_count = population.family_trials, population.global_trials
                family_variance = population.family_variance
                global_variance = population.global_variance
            sample = samples.get(trial_id(trial_key(outcome.job)))
            moments = None if sample is None else raw_moments(sample.returns)
            f = g = None
            if (
                isinstance(outcome, TrialDelivery)
                and moments is not None
                and moments.sharpe is not None
                and moments.skewness is not None
                and moments.kurtosis is not None
                and sample is not None
                and sample.effective_t is not None
            ):
                estimate = deflation_report(
                    moments.sharpe,
                    family=SearchSize(trials=family_count, variance=family_variance),
                    global_search=SearchSize(trials=global_count, variance=global_variance),
                    effective_t=sample.effective_t,
                    skewness=moments.skewness,
                    kurtosis=moments.kurtosis,
                )
                f = None if estimate.family is None else estimate.family.probability
                g = None if estimate.global_search is None else estimate.global_search.probability
            result.append(
                CoreMetric(
                    trial_ref=outcome.job.trial_ref,
                    family_trials=family_count,
                    global_trials=global_count,
                    dsr_family=f,
                    dsr_global=g,
                    pbo=pbo,
                )
            )
    return tuple(result), pbo_result
