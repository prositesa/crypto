"""Package an original P15 study result for the existing batch ingest commit.

The producer retains the already formed result and original terminal outcomes.
It computes no statistics, reduction, ranking, trial seal or activation.
"""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.lab_result_document import BatchResultDocument
from trader_domain.lab_retune_plan_codec import decode_study_plan
from trader_domain.lab_spec import RegistrationSource
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from trader_domain.lab_ledger import TrialOutcome
    from trader_domain.lab_retune_study import RetuneStudyResult
    from trader_domain.lab_spec import JobSpec


def build_retune_study_document(
    *,
    batch_id: str,
    registration_source: RegistrationSource,
    jobs: tuple[JobSpec, ...],
    outcomes: tuple[TrialOutcome, ...],
    result: RetuneStudyResult,
) -> BatchResultDocument:
    """Bind one whole study to its original registration, jobs and terminal census."""
    if registration_source.kind != "RETUNE_STUDY" or registration_source.ref != result.study_id:
        raise ValueError("RETUNE_RESULT_SOURCE_MISMATCH")
    source = loads_strict(registration_source.document_json.encode("utf-8"))
    if (
        type(source) is not dict
        or set(source)
        not in (
            {"format", "plan", "grid"},
            {"format", "plan", "grid", "baseline_parameters"},
        )
        or source["format"] != "retune-source-v1"
    ):
        raise ValueError("RETUNE_RESULT_SOURCE_MISMATCH")
    plan = decode_study_plan(canonical_bytes(source["plan"]), study_id=registration_source.ref)
    if (
        result.lineage_id != plan.lineage_id
        or tuple(row.candidate_id for row in result.candidates) != plan.candidate_ids
    ):
        raise ValueError("RETUNE_RESULT_STUDY_MISMATCH")
    if type(jobs) is not tuple or len(jobs) != len(plan.candidate_ids):
        raise ValueError("RETUNE_RESULT_REGISTERED_JOBS_REQUIRED")
    ordered = tuple(sorted(jobs, key=lambda job: job.trial_ref))
    if tuple(job.trial_ref for job in ordered) != tuple(sorted(plan.candidate_ids)):
        raise ValueError("RETUNE_RESULT_REGISTERED_JOBS_REQUIRED")
    first = ordered[0]
    experiment = first.experiment
    if (
        experiment.experiment_ref != plan.study_id
        or experiment.grid_sha256 != canonical_sha256(source["grid"])
        or experiment.window.start_ns != plan.window_start_ns
        or experiment.window.end_ns != plan.window_end_ns
        or first.context.book is not RiskBook.BACKTEST
        or any(job.experiment != experiment or job.context != first.context for job in ordered)
    ):
        raise ValueError("RETUNE_RESULT_JOB_CONTEXT_MISMATCH")
    if (
        type(outcomes) is not tuple
        or len(outcomes) != len(ordered)
        or tuple(sorted((item.job for item in outcomes), key=lambda job: job.trial_ref)) != ordered
    ):
        raise ValueError("RETUNE_RESULT_TERMINAL_JOBS_MISMATCH")
    data = canonical_bytes(result.to_payload())
    document = RegistrationSource(
        kind="RETUNE_STUDY_RESULT",
        ref=result.result_id,
        document_json=data.decode("ascii"),
        sha256=hashlib.sha256(data).hexdigest(),
    )
    return BatchResultDocument.for_inputs(
        batch_id=batch_id,
        source=registration_source,
        outcomes=outcomes,
        document=document,
    )
