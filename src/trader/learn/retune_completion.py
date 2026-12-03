"""Assemble a retained re-tune result from Core's original once-computed facts.

Measurement decoding and statistical work precede the Store transaction. This
completion only joins that DATA to the original terminal seals and Core reports.
It grants no report, source, promotion or activation authority.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from trader_domain.lab_gate import LabGateVerdict, evaluate
from trader_domain.lab_ledger import BLOCK_SCORE_PREFIX, FailedTrial, TrialDelivery, sealed_series
from trader_domain.lab_records import FinancialEpisodeRecord
from trader_domain.lab_result_document import FailedOutcomeBinding, SealedOutcomeBinding
from trader_domain.lab_retune_gate import LabJudgement, LabVerdict, StudyNumbers
from trader_domain.lab_retune_result import build_retune_study_document
from trader_domain.lab_retune_source import restore_retune_source
from trader_domain.lab_retune_study import CandidateEvaluation, EvaluationFailure, reduce_study
from trader_domain.lab_study_measurements import StudyCandidateMeasurement
from trader_domain.latency_model import Profile

if TYPE_CHECKING:
    from decimal import Decimal

    from trader_domain.lab_batch import RegisteredBatch
    from trader_domain.lab_gate import LabGateLimits, LabPromoValues
    from trader_domain.lab_ledger import CoreMetric, TrialOutcome
    from trader_domain.lab_records import ReportRecord
    from trader_domain.lab_result_document import BatchResultDocument, OutcomeBinding
    from trader_domain.lab_retune_gate import RetuneGatePolicy
    from trader_domain.lab_retune_source import RetuneSource
    from trader_domain.lab_retune_study import Evaluation
    from trader_domain.lab_stats import PboEstimate
    from trader_domain.lab_study_measurements import (
        StudyCandidateInput,
        StudyEpisodeRef,
        StudyMeasurementDelivery,
        StudyMeasurementInput,
        StudyMeasurementSpec,
    )


def _binding(outcome: TrialOutcome) -> OutcomeBinding:
    if isinstance(outcome, FailedTrial):
        return FailedOutcomeBinding(
            job=outcome.job.digest(), outcome=outcome.outcome, reason=outcome.reason
        )
    return SealedOutcomeBinding(job=outcome.job.digest(), seal=outcome.seal.sha256)


def _episode_refs(source: StudyCandidateInput) -> tuple[StudyEpisodeRef, ...]:
    refs = list(source.episodes)
    refs.extend(ref for cell in source.fold_groups for ref in cell.episodes)
    if source.paired is not None:
        refs.extend(ref for pair in source.paired.pairs for ref in (pair.variant, pair.status_quo))
    return tuple(refs)


def _judgement(report: ReportRecord, promo: LabPromoValues, limits: LabGateLimits) -> LabJudgement:
    answer = evaluate(report, promo, limits)
    verdict = (
        LabVerdict.INSUFFICIENT
        if answer.verdict is LabGateVerdict.INSUFFICIENT_DATA
        else LabVerdict(answer.verdict.value)
    )
    return LabJudgement(verdict=verdict, reasons=tuple(reason.value for reason in answer.reasons))


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneResultCompletion:
    """The existing pure ResultCompletion port, with admitted measurement inputs.

    The source is decoded once at construction, before entering the original FULL.
    A missing original retune source or missing Core PBO leaves the document
    unavailable; original terminal outcomes still reach the existing ingest.
    Missing numerical or cost facts otherwise reach the original gates as None.
    """

    spec: StudyMeasurementSpec
    packet: StudyMeasurementInput
    delivery: StudyMeasurementDelivery
    promo: LabPromoValues
    limits: LabGateLimits
    policy: RetuneGatePolicy
    _source: RetuneSource | None = field(init=False, repr=False)

    def __post_init__(self) -> None:
        source = None if self.spec.batch.source is None else restore_retune_source(self.spec.batch)
        object.__setattr__(self, "_source", source)

    def _cost_multiple(
        self,
        source: StudyCandidateInput | None,
        outcomes: dict[str, TrialOutcome],
        records: dict[tuple[str, int], FinancialEpisodeRecord],
    ) -> Decimal | None:
        if source is None or not (refs := _episode_refs(source)):
            return None
        for ref in refs:
            outcome = outcomes.get(ref.job)
            if not isinstance(outcome, TrialDelivery):
                return None
            record = records.get((ref.job, ref.sequence))
            if record is None:
                return None
            document = record.document
            if document.job != outcome.job or document.batch_id != self.spec.batch.batch_id:
                raise ValueError("RETUNE_COMPLETION_EPISODE_SOURCE_MISMATCH")
            if document.profile is not Profile.STRESS or document.cost_policy_ref is None:
                return None
            if document.cost_policy_ref != self.packet.cost_policy.policy_ref:
                raise ValueError("RETUNE_COMPLETION_COST_POLICY_MISMATCH")
        return self.packet.cost_policy.stress_multiple

    def _study_cost(
        self,
        outcomes: tuple[TrialOutcome, ...],
        measurements: dict[str, StudyCandidateMeasurement],
        costs: dict[str, Decimal | None],
    ) -> Decimal | None:
        available = True
        for outcome in outcomes:
            if not isinstance(outcome, TrialDelivery):
                available = False
                continue
            key = outcome.job.digest()
            measured = measurements.get(key)
            if measured is None or measured.blocks is None:
                available = False
                continue
            if (
                measured.blocks.candidate_ref != outcome.job.trial_ref
                or sealed_series(outcome, BLOCK_SCORE_PREFIX) != measured.blocks.scores
            ):
                raise ValueError("RETUNE_COMPLETION_BLOCK_SOURCE_MISMATCH")
            if costs[key] is None:
                available = False
        return self.packet.cost_policy.stress_multiple if available else None

    def __call__(
        self,
        *,
        batch: RegisteredBatch,
        outcomes: tuple[TrialOutcome, ...],
        metrics: tuple[CoreMetric, ...],
        reports: tuple[ReportRecord, ...],
        pbo: PboEstimate | None,
    ) -> BatchResultDocument | None:
        if batch != self.spec.batch or batch.batch_id != self.delivery.batch_id:
            raise ValueError("RETUNE_COMPLETION_BATCH_MISMATCH")
        original = {row.job: row for row in self.delivery.outcomes}
        actual = {row.job.digest(): _binding(row) for row in outcomes}
        if actual != original or len(outcomes) != len(self.delivery.outcomes):
            raise ValueError("RETUNE_COMPLETION_TERMINAL_SOURCE_MISMATCH")
        refs = tuple(row.job.trial_ref for row in outcomes)
        if tuple(row.trial_ref for row in metrics) != refs:
            raise ValueError("RETUNE_COMPLETION_CORE_METRIC_MISMATCH")
        by_report = {row.trial_ref: row for row in reports}
        completed = tuple(row.job.trial_ref for row in outcomes if isinstance(row, TrialDelivery))
        if set(by_report) != set(completed) or len(reports) != len(completed):
            raise ValueError("RETUNE_COMPLETION_CORE_REPORT_MISMATCH")
        source = batch.source
        if source is None or self._source is None or pbo is None:
            return None
        if (
            self.policy.min_pbo_candidates is not None
            and self.policy.min_pbo_candidates != batch.policy.minimum_candidates
        ):
            raise ValueError("RETUNE_COMPLETION_PBO_FLOOR_MISMATCH")
        measurements = {
            row.binding.job: row
            for row in self.delivery.measurement.candidates
            if isinstance(row, StudyCandidateMeasurement)
        }
        sources = {row.job: row for row in self.packet.sources}
        by_job = {row.job.digest(): row for row in outcomes}
        records = {
            (key, row.sequence): row
            for key, outcome in by_job.items()
            if isinstance(outcome, TrialDelivery)
            for row in outcome.records
            if isinstance(row, FinancialEpisodeRecord)
        }
        costs = {key: self._cost_multiple(sources.get(key), by_job, records) for key in by_job}
        evaluations: list[Evaluation] = []
        for outcome in outcomes:
            candidate_id = outcome.job.trial_ref
            if isinstance(outcome, FailedTrial):
                evaluations.append(
                    EvaluationFailure(candidate_id=candidate_id, code=outcome.reason)
                )
                continue
            key = outcome.job.digest()
            measured = measurements.get(key)
            evaluations.append(
                CandidateEvaluation(
                    candidate_id=candidate_id,
                    j=None if measured is None else measured.j,
                    paired_lcb=(
                        None
                        if measured is None or measured.paired is None
                        else measured.paired.mean_lcb
                    ),
                    cost_multiple=costs[key],
                    lab=_judgement(by_report[candidate_id], self.promo, self.limits),
                )
            )
        study = StudyNumbers(
            pbo=pbo.probability,
            candidate_count=pbo.candidate_count,
            no_edge=pbo.status == "NO_EDGE",
            cost_multiple=self._study_cost(outcomes, measurements, costs),
        )
        result = reduce_study(self._source.plan, self._source.grid, evaluations, study, self.policy)
        return build_retune_study_document(
            batch_id=batch.batch_id,
            registration_source=source,
            jobs=batch.jobs,
            outcomes=outcomes,
            result=result,
        )
