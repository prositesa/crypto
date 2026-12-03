"""Pre-FULL LE12 measurements from original sealed financial and replay DATA.

This module computes CPCV path J, paired stationary-bootstrap observations and
synchronized chronological blocks. It never creates a successful trial, report,
gate, PBO, DSR, trial census or activation. RegistrationSource objects retain the
caller's original coverage/role facts; consistent DATA grants no source authority.
Unobserved and completed-empty cells have no invented zero return.
"""

from __future__ import annotations

from asyncio import CancelledError
from dataclasses import dataclass, replace
from decimal import Decimal
from itertools import pairwise
from typing import TYPE_CHECKING, Literal

from trader_domain.lab_bundle import JobBundle
from trader_domain.lab_ledger import FailedTrial
from trader_domain.lab_records import FinancialEpisodeRecord
from trader_domain.lab_report_numeric import statistical_values
from trader_domain.lab_retune_plan import require_full_roster
from trader_domain.lab_rng import SplitMix64Stream
from trader_domain.lab_splits import LabelInterval, cpcv_design, cpcv_splits
from trader_domain.lab_stats import (
    MAX_DRAWS,
    MAX_RESAMPLED_POINTS,
    MAX_SERIES,
    CandidateBlocks,
    bootstrap_estimate,
    empirical_quantile,
    politis_white_block,
    raw_moments,
)
from trader_domain.lab_vocab import INT64_MAX, MAX_REF_CHARS
from trader_domain.latency_model import Profile
from trader_domain.learn_records import ExactRatio
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.cost_model import CostPolicy
    from trader_domain.lab_ledger import Registration
    from trader_domain.lab_retune_grid import RetuneGrid
    from trader_domain.lab_retune_plan import RetuneStudyPlan
    from trader_domain.lab_spec import JobSpec, RegistrationSource, TimeWindow
    from trader_domain.lab_splits import CpcvDesign, CpcvSpec, SplitIndices
    from trader_domain.lab_stats import BootstrapEstimate
    from trader_lab.report_source import ReportShortfallSource


type SourceOutcome = JobBundle | FailedTrial


class RetuneMeasurementError(ValueError):
    """Original inputs do not belong to the same registered numerical study."""


def _count(name: str, value: int, minimum: int, maximum: int) -> None:
    if type(value) is not int or not minimum <= value <= maximum:
        raise RetuneMeasurementError(f"{name} must be an integer in {minimum}..{maximum}")


def _reference(name: str, value: str) -> None:
    if type(value) is not str or not value or value != value.strip() or len(value) > MAX_REF_CHARS:
        raise RetuneMeasurementError(f"{name} is an explicit bounded original reference")


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneBootstrapPolicy:
    draws: int
    alpha: Decimal
    min_block_length: int
    max_block_length: int
    purpose: str
    max_observations: int

    def __post_init__(self) -> None:
        _count("draws", self.draws, 1, MAX_DRAWS)
        _count("min_block_length", self.min_block_length, 1, MAX_SERIES)
        _count("max_block_length", self.max_block_length, self.min_block_length, MAX_SERIES)
        _count("max_observations", self.max_observations, 1, MAX_SERIES)
        if (
            type(self.alpha) is not Decimal
            or not self.alpha.is_finite()
            or not Decimal(0) < self.alpha < Decimal(1)
        ):
            raise RetuneMeasurementError("bootstrap alpha lies in (0,1)")
        _reference("purpose", self.purpose)


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneReplayCoverage:
    window: TimeWindow
    through_ns: int
    source: RegistrationSource

    def __post_init__(self) -> None:
        _count("through_ns", self.through_ns, 0, INT64_MAX)


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneEpisodeSources:
    record: FinancialEpisodeRecord
    shortfall: ReportShortfallSource


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneFoldGroup:
    fold_index: int
    group_index: int
    coverage: RetuneReplayCoverage
    episodes: tuple[RetuneEpisodeSources, ...]

    def __post_init__(self) -> None:
        _count("fold_index", self.fold_index, 0, INT64_MAX)
        _count("group_index", self.group_index, 0, INT64_MAX)


@dataclass(frozen=True, slots=True, kw_only=True)
class RetunePair:
    variant: RetuneEpisodeSources
    status_quo: RetuneEpisodeSources


@dataclass(frozen=True, slots=True, kw_only=True)
class RetunePairedSources:
    registration: RegistrationSource
    variant_role_ref: str
    status_quo_role_ref: str
    coverage: RetuneReplayCoverage
    pairs: tuple[RetunePair, ...]

    def __post_init__(self) -> None:
        _reference("variant_role_ref", self.variant_role_ref)
        _reference("status_quo_role_ref", self.status_quo_role_ref)
        if self.variant_role_ref == self.status_quo_role_ref:
            raise RetuneMeasurementError("variant and status quo retain distinct original roles")


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneCandidateSources:
    job: JobSpec
    coverage: RetuneReplayCoverage | None
    episodes: tuple[RetuneEpisodeSources, ...]
    fold_groups: tuple[RetuneFoldGroup, ...]
    paired: RetunePairedSources | None


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneUnavailable:
    component: Literal["CPCV", "PAIRED", "BLOCKS"]
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneCandidateMeasurements:
    bundle: JobBundle
    sources: RetuneCandidateSources | None
    splits: tuple[SplitIndices, ...]
    path_means: tuple[Decimal | None, ...]
    j: Decimal | None
    paired_differences: tuple[ExactRatio, ...]
    paired: BootstrapEstimate | None
    blocks: CandidateBlocks | None
    unavailable: tuple[RetuneUnavailable, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneMeasurements:
    outcomes: tuple[SourceOutcome, ...]
    design: CpcvDesign
    candidates: tuple[RetuneCandidateMeasurements | FailedTrial, ...]


class RetuneMeasurementCancelledError(CancelledError):
    """Original cancellation with completed candidate DATA and the full source roster."""

    def __init__(self, result: RetuneMeasurements) -> None:
        super().__init__("retune measurement cancelled")
        self.result = result


class RetuneMeasurementStoppedError(RuntimeError):
    """An original computation/checkpoint failure with completed candidate DATA."""

    def __init__(self, result: RetuneMeasurements) -> None:
        super().__init__("retune measurement stopped")
        self.result = result


def _finding(component: Literal["CPCV", "PAIRED", "BLOCKS"], reason: str) -> RetuneUnavailable:
    return RetuneUnavailable(component=component, reason=reason)


def _coverage(coverage: RetuneReplayCoverage | None, window: TimeWindow) -> str | None:
    if (
        coverage is None
        or coverage.window.start_ns > window.start_ns
        or coverage.window.end_ns < window.end_ns
    ):
        return "ORIGINAL_COVERAGE_UNAVAILABLE"
    if coverage.through_ns < window.end_ns:
        return "ORIGINAL_MATURITY_UNAVAILABLE"
    return None


def _label(source: RetuneEpisodeSources) -> LabelInterval:
    document = source.record.document
    fills = {row.source_fill_index: row for row in document.fills}
    return LabelInterval(
        observation_ref=document.original_risk.order_id,
        entry_ns=min(fills[index].exchange_ns for index in document.entry_fill_indices),
        exit_ns=max(fills[index].exchange_ns for index in document.exit_fill_indices),
    )


@dataclass(slots=True)
class _StudySources:
    bundles: dict[str, JobBundle]
    records: dict[tuple[str, int], FinancialEpisodeRecord]
    study_id: str
    cost_policy: CostPolicy
    checkpoint: Callable[[], None]

    def value(
        self, source: RetuneEpisodeSources, job: JobSpec
    ) -> tuple[ExactRatio | None, str | None]:
        self.checkpoint()
        record, document = source.record, source.record.document
        bundle = self.bundles.get(job.trial_ref)
        if (
            bundle is None
            or bundle.job != job
            or self.records.get((job.trial_ref, record.sequence)) != record
            or document.job != job
            or source.shortfall.financial != document
        ):
            raise RetuneMeasurementError("RETUNE_MEASUREMENT_ORIGINAL_RECORD_REQUIRED")
        if document.profile is not Profile.STRESS:
            return None, "ORIGINAL_STRESS_EPISODE_UNAVAILABLE"
        if document.cost_policy_ref is None:
            return None, "ORIGINAL_COST_POLICY_UNAVAILABLE"
        if document.cost_policy_ref != self.cost_policy.policy_ref:
            raise RetuneMeasurementError("RETUNE_MEASUREMENT_COST_POLICY_MISMATCH")
        if document.missing_bindings:
            return None, "ORIGINAL_CLOSED_BINDING_UNAVAILABLE"
        if source.shortfall.decomposition.observed_net_r is None:
            return None, "ORIGINAL_OBSERVED_RETURN_UNAVAILABLE"
        return document.net_r, None


def _mean(values: tuple[ExactRatio, ...]) -> Decimal | None:
    # The original kernel owns conversion, its sample minimum and statistical precision.
    moments = raw_moments(values)
    return None if moments is None else moments.mean


def _fold_values(
    cell: RetuneFoldGroup,
    window: TimeWindow,
    job: JobSpec,
    original: _StudySources,
) -> tuple[tuple[ExactRatio, ...] | None, str | None]:
    reason = _coverage(cell.coverage, window)
    if reason is not None:
        return None, reason
    if not cell.episodes:
        return None, "ORIGINAL_EMPTY_GROUP_MEAN_UNAVAILABLE"
    values: list[ExactRatio] = []
    identities: set[str] = set()
    for episode in cell.episodes:
        label = _label(episode)
        if label.observation_ref in identities:
            raise RetuneMeasurementError("RETUNE_MEASUREMENT_DUPLICATE_EPISODE")
        identities.add(label.observation_ref)
        if not window.start_ns <= label.entry_ns < window.end_ns:
            raise RetuneMeasurementError("RETUNE_MEASUREMENT_GROUP_WINDOW_MISMATCH")
        if label.exit_ns > cell.coverage.through_ns:
            reason = "ORIGINAL_MATURITY_UNAVAILABLE"
        value, missing = original.value(episode, job)
        reason = reason or missing
        if value is not None:
            values.append(value)
    return (tuple(values), None) if reason is None else (None, reason)


def _cpcv(
    source: RetuneCandidateSources,
    design: CpcvDesign,
    original: _StudySources,
) -> tuple[
    tuple[SplitIndices, ...],
    tuple[Decimal | None, ...],
    Decimal | None,
    tuple[RetuneUnavailable, ...],
]:
    labels = tuple(_label(row) for row in source.episodes)
    splits = cpcv_splits(labels, design)
    if design.status != "AVAILABLE":
        return splits, (), None, (_finding("CPCV", "CPCV_NOT_APPLICABLE"),)
    expected = {
        (fold, group) for fold, groups in enumerate(design.test_combinations) for group in groups
    }
    cells = {(row.fold_index, row.group_index): row for row in source.fold_groups}
    if len(cells) != len(source.fold_groups) or set(cells) - expected:
        raise RetuneMeasurementError("RETUNE_MEASUREMENT_FOLD_ROSTER_MISMATCH")
    observed: dict[tuple[int, int], tuple[ExactRatio, ...] | None] = {}
    findings: list[RetuneUnavailable] = []
    for key in sorted(expected):
        original.checkpoint()
        cell = cells.get(key)
        values, reason = (
            (None, "ORIGINAL_FOLD_GROUP_UNAVAILABLE")
            if cell is None
            else _fold_values(cell, design.groups[key[1]], source.job, original)
        )
        observed[key] = values
        finding = None if reason is None else _finding("CPCV", reason)
        if finding is not None and finding not in findings:
            findings.append(finding)
    means: list[Decimal | None] = []
    for path in design.paths:
        original.checkpoint()
        parts = tuple(observed[(fold, group)] for group, fold in enumerate(path))
        values = tuple(value for part in parts if part is not None for value in part)
        means.append(None if any(part is None for part in parts) else _mean(values))
    if any(value is None for value in means):
        findings.append(_finding("CPCV", "CPCV_PATH_MEAN_UNAVAILABLE"))
        return splits, tuple(means), None, tuple(findings)
    j = empirical_quantile(tuple(value for value in means if value is not None), Decimal("0.1"))
    return splits, tuple(means), j, tuple(findings)


def _blocks(
    source: RetuneCandidateSources,
    windows: tuple[TimeWindow, ...],
    original: _StudySources,
) -> tuple[CandidateBlocks | None, tuple[RetuneUnavailable, ...]]:
    values: list[tuple[LabelInterval, ExactRatio]] = []
    identities: set[str] = set()
    for episode in source.episodes:
        value, reason = original.value(episode, source.job)
        if reason is not None or value is None:
            return None, (_finding("BLOCKS", reason or "ORIGINAL_OBSERVED_RETURN_UNAVAILABLE"),)
        label = _label(episode)
        if label.observation_ref in identities:
            raise RetuneMeasurementError("RETUNE_MEASUREMENT_DUPLICATE_EPISODE")
        identities.add(label.observation_ref)
        if not windows[0].start_ns <= label.entry_ns < windows[-1].end_ns:
            raise RetuneMeasurementError("RETUNE_MEASUREMENT_BLOCK_WINDOW_MISMATCH")
        if source.coverage is None or label.exit_ns > source.coverage.through_ns:
            return None, (_finding("BLOCKS", "ORIGINAL_MATURITY_UNAVAILABLE"),)
        values.append((label, value))
    scores: list[Decimal] = []
    for window in windows:
        original.checkpoint()
        reason = _coverage(source.coverage, window)
        if reason is not None:
            return None, (_finding("BLOCKS", reason),)
        mean = _mean(
            tuple(
                value
                for label, value in values
                if window.start_ns <= label.entry_ns < window.end_ns
            )
        )
        if mean is None:
            return None, (_finding("BLOCKS", "ORIGINAL_BLOCK_MEAN_UNAVAILABLE"),)
        scores.append(mean)
    return CandidateBlocks(candidate_ref=source.job.trial_ref, scores=tuple(scores)), ()


def _registered_pair(pair: RetunePair, source: RetunePairedSources) -> str | None:
    """An optional generic registered-pair basis; LE12 needs no PatternStudy grammar."""
    variant, reference = pair.variant.record.document, pair.status_quo.record.document
    if variant.registered_pair_ref is None or reference.registered_pair_ref is None:
        return "ORIGINAL_PAIR_REGISTRATION_UNAVAILABLE"
    if not variant.registered_pair_ref == reference.registered_pair_ref == source.registration.ref:
        raise RetuneMeasurementError("RETUNE_MEASUREMENT_PAIR_REGISTRATION_MISMATCH")
    if variant.registered_pair_role_ref is None or reference.registered_pair_role_ref is None:
        return "ORIGINAL_PAIR_ROLE_UNAVAILABLE"
    if (variant.registered_pair_role_ref, reference.registered_pair_role_ref) != (
        source.variant_role_ref,
        source.status_quo_role_ref,
    ):
        raise RetuneMeasurementError("RETUNE_MEASUREMENT_PAIR_ROLE_MISMATCH")
    if variant.matched_stratum_ref is None or reference.matched_stratum_ref is None:
        return "ORIGINAL_MATCHED_STRATUM_UNAVAILABLE"
    if variant.matched_stratum_ref != reference.matched_stratum_ref:
        raise RetuneMeasurementError("RETUNE_MEASUREMENT_STRATUM_MISMATCH")
    if variant.paired_result_ref is None or reference.paired_result_ref is None:
        return "ORIGINAL_PAIRED_RESULT_UNAVAILABLE"
    if variant.paired_result_ref != reference.paired_result_ref:
        raise RetuneMeasurementError("RETUNE_MEASUREMENT_PAIRED_RESULT_MISMATCH")
    return None


def _paired_source(
    source: RetuneCandidateSources,
    status_quo: JobSpec,
    window: TimeWindow,
    original: _StudySources,
) -> tuple[RetunePairedSources | None, str | None]:
    if source.job == status_quo:
        return None, "STATUS_QUO_REFERENCE"
    if status_quo.trial_ref not in original.bundles:
        return None, "ORIGINAL_STATUS_QUO_SOURCE_UNAVAILABLE"
    paired = source.paired
    if paired is None:
        return None, "ORIGINAL_PAIRED_SOURCE_UNAVAILABLE"
    reason = _coverage(paired.coverage, window)
    if reason is not None:
        return None, reason
    if paired.registration.kind == "RETUNE_STUDY" and (
        paired.registration.ref != original.study_id
        or (paired.variant_role_ref, paired.status_quo_role_ref)
        != (source.job.trial_ref, status_quo.trial_ref)
    ):
        raise RetuneMeasurementError("RETUNE_MEASUREMENT_RETUNE_ROLES_MISMATCH")
    return paired, None


def _pair_value(
    pair: RetunePair,
    job: JobSpec,
    status_quo: JobSpec,
    paired: RetunePairedSources,
    window: TimeWindow,
    original: _StudySources,
) -> tuple[ExactRatio | None, str | None]:
    if pair.variant.record.document.job != job or pair.status_quo.record.document.job != status_quo:
        raise RetuneMeasurementError("RETUNE_MEASUREMENT_PAIRED_JOB_MISMATCH")
    if paired.registration.kind != "RETUNE_STUDY":
        missing = _registered_pair(pair, paired)
        if missing is not None:
            return None, missing
    for episode in (pair.variant, pair.status_quo):
        label = _label(episode)
        if not window.start_ns <= label.entry_ns < window.end_ns:
            raise RetuneMeasurementError("RETUNE_MEASUREMENT_PAIR_WINDOW_MISMATCH")
        if label.exit_ns > paired.coverage.through_ns:
            return None, "ORIGINAL_MATURITY_UNAVAILABLE"
    variant_r, missing = original.value(pair.variant, job)
    reference_r, reference_missing = original.value(pair.status_quo, status_quo)
    if (
        missing is not None
        or reference_missing is not None
        or variant_r is None
        or reference_r is None
    ):
        return None, missing or reference_missing or "ORIGINAL_OBSERVED_RETURN_UNAVAILABLE"
    return ExactRatio.of(variant_r.fraction() - reference_r.fraction()), None


def _paired(
    source: RetuneCandidateSources,
    status_quo: JobSpec,
    window: TimeWindow,
    policy: RetuneBootstrapPolicy,
    original: _StudySources,
) -> tuple[tuple[ExactRatio, ...], BootstrapEstimate | None, tuple[RetuneUnavailable, ...]]:
    """Bootstrap supplied matched episodes in actual native variant-entry chronology."""
    paired, reason = _paired_source(source, status_quo, window, original)
    if paired is None:
        return (), None, (_finding("PAIRED", reason or "ORIGINAL_PAIRED_SOURCE_UNAVAILABLE"),)
    differences: list[ExactRatio] = []
    identities: set[tuple[str, str]] = set()
    previous: tuple[int, int] | None = None
    for pair in paired.pairs:
        original.checkpoint()
        identity = (
            pair.variant.record.document.original_risk.order_id,
            pair.status_quo.record.document.original_risk.order_id,
        )
        if identity in identities:
            raise RetuneMeasurementError("RETUNE_MEASUREMENT_DUPLICATE_PAIR")
        identities.add(identity)
        chronology = (_label(pair.variant).entry_ns, pair.variant.record.sequence)
        if previous is not None and chronology < previous:
            raise RetuneMeasurementError("RETUNE_MEASUREMENT_PAIRED_CHRONOLOGY_REQUIRED")
        previous = chronology
        value, missing = _pair_value(pair, source.job, status_quo, paired, window, original)
        if value is None:
            return (
                tuple(differences),
                None,
                (_finding("PAIRED", missing or "ORIGINAL_OBSERVED_RETURN_UNAVAILABLE"),),
            )
        differences.append(value)
    values = statistical_values(tuple(differences), max_values=policy.max_observations)
    block = politis_white_block(
        values, minimum=policy.min_block_length, maximum=policy.max_block_length
    )
    if block is None:
        return (
            tuple(differences),
            None,
            (_finding("PAIRED", "ORIGINAL_PAIRED_BLOCK_LENGTH_UNAVAILABLE"),),
        )
    original.checkpoint()
    stream = SplitMix64Stream.for_trial(
        seed=source.job.context.seed,
        experiment=source.job.experiment.experiment_ref,
        trial=source.job.trial_ref,
        purpose=policy.purpose,
    )
    estimate = bootstrap_estimate(
        values, draws=policy.draws, block_length=block.selected, alpha=policy.alpha, stream=stream
    )
    return tuple(differences), estimate, ()


def _check_inputs(
    plan: RetuneStudyPlan,
    grid: RetuneGrid,
    registration: Registration,
    outcomes: tuple[SourceOutcome, ...],
    cpcv_policy: CpcvSpec,
    cscv_windows: tuple[TimeWindow, ...],
    cost_policy: CostPolicy,
) -> tuple[tuple[SourceOutcome, ...], CpcvDesign]:
    jobs = tuple(outcome.job for outcome in outcomes)
    registration.require_jobs(jobs)
    require_full_roster(plan, [job.trial_ref for job in jobs])
    if (
        tuple(row.candidate_id for row in grid.candidates) != plan.candidate_ids
        or grid.status_quo.candidate_id != plan.status_quo_id
    ):
        raise RetuneMeasurementError("RETUNE_MEASUREMENT_GRID_MISMATCH")
    window = registration.experiment.window
    context = jobs[0].context
    if (
        registration.experiment.experiment_ref != plan.study_id
        or (window.start_ns, window.end_ns) != (plan.window_start_ns, plan.window_end_ns)
        or any(job.context != context or job.context.book is not RiskBook.BACKTEST for job in jobs)
    ):
        raise RetuneMeasurementError("RETUNE_MEASUREMENT_CONTEXT_MISMATCH")
    if (cpcv_policy.groups, cpcv_policy.test_groups) != (
        plan.design.cpcv_groups,
        plan.design.cpcv_test_groups,
    ) or cost_policy.stress_multiple != plan.design.stress_multiple:
        raise RetuneMeasurementError("RETUNE_MEASUREMENT_DESIGN_MISMATCH")
    if (
        len(cscv_windows) != plan.design.cscv_blocks
        or cscv_windows[0].start_ns != window.start_ns
        or cscv_windows[-1].end_ns != window.end_ns
        or any(left.end_ns != right.start_ns for left, right in pairwise(cscv_windows))
    ):
        raise RetuneMeasurementError("RETUNE_MEASUREMENT_SYNCHRONIZED_WINDOWS_REQUIRED")
    by_id = {outcome.job.trial_ref: outcome for outcome in outcomes}
    return tuple(by_id[ref] for ref in plan.candidate_ids), cpcv_design(window, cpcv_policy)


def _source_allocation(
    sources: tuple[RetuneCandidateSources, ...],
    ordered: tuple[SourceOutcome, ...],
    design: CpcvDesign,
    policy: RetuneBootstrapPolicy,
) -> dict[str, RetuneCandidateSources]:
    by_id = {outcome.job.trial_ref: outcome for outcome in ordered}
    by_source = {row.job.trial_ref: row for row in sources}
    if len(by_source) != len(sources) or set(by_source) - set(by_id):
        raise RetuneMeasurementError("RETUNE_MEASUREMENT_SOURCE_ROSTER_MISMATCH")
    for source in sources:
        if len(source.fold_groups) > len(design.test_combinations) * design.policy.test_groups:
            raise RetuneMeasurementError("RETUNE_MEASUREMENT_FOLD_ALLOCATION_EXHAUSTED")
        if source.job != by_id[source.job.trial_ref].job:
            raise RetuneMeasurementError("RETUNE_MEASUREMENT_SOURCE_JOB_MISMATCH")
        visits = (
            len(source.episodes)
            + sum(len(cell.episodes) for cell in source.fold_groups)
            + (0 if source.paired is None else 2 * len(source.paired.pairs))
        )
        if visits > policy.max_observations:
            raise RetuneMeasurementError("RETUNE_MEASUREMENT_OBSERVATION_ALLOCATION_EXHAUSTED")
    pair_count = sum(0 if source.paired is None else len(source.paired.pairs) for source in sources)
    if pair_count * policy.draws > MAX_RESAMPLED_POINTS:
        raise RetuneMeasurementError("RETUNE_MEASUREMENT_RESAMPLE_ALLOCATION_EXHAUSTED")
    return by_source


def _unmeasured_candidate(
    bundle: JobBundle, sources: RetuneCandidateSources | None, reason: str
) -> RetuneCandidateMeasurements:
    components: tuple[Literal["CPCV", "PAIRED", "BLOCKS"], ...] = ("CPCV", "PAIRED", "BLOCKS")
    return RetuneCandidateMeasurements(
        bundle=bundle,
        sources=sources,
        splits=(),
        path_means=(),
        j=None,
        paired_differences=(),
        paired=None,
        blocks=None,
        unavailable=tuple(_finding(part, reason) for part in components),
    )


def measure_retune_study(  # noqa: PLR0913 -- Distinct original registration, source, method and allocation facts.
    plan: RetuneStudyPlan,
    grid: RetuneGrid,
    registration: Registration,
    *,
    outcomes: tuple[SourceOutcome, ...],
    sources: tuple[RetuneCandidateSources, ...],
    cpcv_policy: CpcvSpec,
    cscv_windows: tuple[TimeWindow, ...],
    bootstrap_policy: RetuneBootstrapPolicy,
    cost_policy: CostPolicy,
    checkpoint: Callable[[], None],
) -> RetuneMeasurements:
    """Compute actual numerical DATA once before the original Core FULL finalizer.

    Caller-owned source codecs/RunSeal already admit the immutable JobBundles.
    A financial-only bundle is not a TrialDelivery. Coverage, fold roles and pair
    registration are supplied original facts, not produced from a missing result.
    """
    ordered, design = _check_inputs(
        plan, grid, registration, outcomes, cpcv_policy, cscv_windows, cost_policy
    )
    by_source = _source_allocation(sources, ordered, design, bootstrap_policy)
    bundles = {row.job.trial_ref: row for row in ordered if isinstance(row, JobBundle)}
    records = {
        (ref, record.sequence): record
        for ref, bundle in bundles.items()
        for record in bundle.records
        if isinstance(record, FinancialEpisodeRecord)
    }
    original = _StudySources(bundles, records, plan.study_id, cost_policy, checkpoint)
    status_quo = next(row.job for row in ordered if row.job.trial_ref == plan.status_quo_id)
    measured: list[RetuneCandidateMeasurements | FailedTrial] = []
    try:
        for outcome in ordered:
            checkpoint()
            if isinstance(outcome, FailedTrial):
                measured.append(outcome)
                continue
            source = by_source.get(outcome.job.trial_ref)
            if source is None:
                measured.append(
                    _unmeasured_candidate(outcome, None, "ORIGINAL_CANDIDATE_SOURCE_UNAVAILABLE")
                )
                continue
            row = _unmeasured_candidate(outcome, source, "MEASUREMENT_NOT_REACHED")
            measured.append(row)
            splits, path_means, j, cpcv_missing = _cpcv(source, design, original)
            row = replace(
                row,
                splits=splits,
                path_means=path_means,
                j=j,
                unavailable=(
                    *cpcv_missing,
                    _finding("PAIRED", "MEASUREMENT_NOT_REACHED"),
                    _finding("BLOCKS", "MEASUREMENT_NOT_REACHED"),
                ),
            )
            measured[-1] = row
            differences, paired, pair_missing = _paired(
                source, status_quo, registration.experiment.window, bootstrap_policy, original
            )
            row = replace(
                row,
                paired_differences=differences,
                paired=paired,
                unavailable=(
                    *cpcv_missing,
                    *pair_missing,
                    _finding("BLOCKS", "MEASUREMENT_NOT_REACHED"),
                ),
            )
            measured[-1] = row
            blocks, block_missing = _blocks(source, cscv_windows, original)
            measured[-1] = replace(
                row, blocks=blocks, unavailable=(*cpcv_missing, *pair_missing, *block_missing)
            )
    except CancelledError as error:
        raise RetuneMeasurementCancelledError(
            RetuneMeasurements(outcomes=ordered, design=design, candidates=tuple(measured))
        ) from error
    except Exception as error:
        raise RetuneMeasurementStoppedError(
            RetuneMeasurements(outcomes=ordered, design=design, candidates=tuple(measured))
        ) from error
    return RetuneMeasurements(outcomes=ordered, design=design, candidates=tuple(measured))
