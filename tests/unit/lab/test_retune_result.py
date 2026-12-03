"""Original all-failed study results packaged for the existing batch ingest owner.

The pre-registration and study come from their actual producers with explicit
synthetic inputs. No successful backtest, PAPER execution or phase PASS is claimed.
"""

import hashlib
from decimal import Decimal

import pytest

from tests.unit.lab import make_job
from tests.unit.lab.test_lab_ledger import policy
from trader.learn.retune import prepare_retune_batch
from trader.store.repos.lab import RegisteredBatch
from trader_domain.canonical_json import canonical_bytes
from trader_domain.lab_ledger import FailedTrial, TrialOutcome
from trader_domain.lab_result_document import BatchResultDocument, FailedOutcomeBinding
from trader_domain.lab_retune_design import RetuneStudyDesign
from trader_domain.lab_retune_gate import RetuneGatePolicy, StudyNumbers
from trader_domain.lab_retune_grid import RetuneAxis, RetuneGridPolicy, retune_grid
from trader_domain.lab_retune_grid_codec import grid_sha256
from trader_domain.lab_retune_plan import RetuneStudyPlan, plan_retune_study
from trader_domain.lab_retune_result import (
    build_retune_study_document as domain_build_retune_study_document,
)
from trader_domain.lab_retune_schedule import NS_PER_DAY, RetuneSchedulePolicy
from trader_domain.lab_retune_study import EvaluationFailure, RetuneStudyResult, reduce_study
from trader_domain.lab_spec import ExperimentSpec, TimeWindow
from trader_domain.lab_vocab import Origin
from trader_lab.retune_result import build_retune_study_document

SLOT_NS = 1_767_488_400_000_000_000

type Inputs = tuple[RegisteredBatch, RetuneStudyResult, tuple[TrialOutcome, ...]]


def original_inputs(lineage_id: str) -> Inputs:
    axes = (
        RetuneAxis("risk_fraction", Decimal("0.5"), Decimal("0.1"), Decimal("0.4"), Decimal("0.6")),
    )
    design = RetuneStudyDesign()
    grid_policy = RetuneGridPolicy()
    grid = retune_grid(axes, grid_policy)
    plan = plan_retune_study(
        lineage_id=lineage_id,
        at_ns=SLOT_NS,
        last_run_ns=SLOT_NS - 7 * NS_PER_DAY,
        new_trades=100,
        throttle=False,
        axes=axes,
        design=design,
        schedule_policy=RetuneSchedulePolicy(),
        grid_policy=grid_policy,
    )
    assert isinstance(plan, RetuneStudyPlan)
    template = make_job()
    experiment = ExperimentSpec(
        experiment_ref=plan.study_id,
        hypothesis=template.experiment.hypothesis,
        rule_spec_sha256=template.experiment.rule_spec_sha256,
        param_spec_sha256=template.experiment.param_spec_sha256,
        grid_sha256=grid_sha256(grid),
        universe_rule_sha256=template.experiment.universe_rule_sha256,
        window=TimeWindow(start_ns=plan.window_start_ns, end_ns=plan.window_end_ns),
        split_plan_sha256=template.experiment.split_plan_sha256,
        models=template.experiment.models,
        seeds=template.experiment.seeds,
        success_keys=template.experiment.success_keys,
        origin=Origin.LAB,
    )
    batch = prepare_retune_batch(
        plan=plan,
        grid=grid,
        experiment=experiment,
        context=template.context,
        shard=template.shard,
        statistical_policy=policy(),
        deadline_utc_ns=SLOT_NS + NS_PER_DAY,
    )
    result = reduce_study(
        plan,
        grid,
        tuple(
            EvaluationFailure(candidate_id=candidate_id, code="P12_WORKER_INCOMPLETE")
            for candidate_id in plan.candidate_ids
        ),
        StudyNumbers(pbo=None, candidate_count=0, no_edge=None, cost_multiple=Decimal(2)),
        RetuneGatePolicy(
            stress_multiple=Decimal(2),
            min_pbo_candidates=16,
            pbo_max=Decimal("0.2"),
            paired_lcb_above=Decimal(0),
        ),
    )
    outcomes: tuple[TrialOutcome, ...] = tuple(
        FailedTrial(job=job, outcome="FAILED", reason="P12_WORKER_INCOMPLETE") for job in batch.jobs
    )
    return batch, result, outcomes


def test_original_result_bytes_and_all_failed_trials_are_bound_to_one_batch() -> None:
    assert build_retune_study_document is domain_build_retune_study_document
    batch, result, outcomes = original_inputs("crp1_pump_follow")
    assert batch.source is not None
    assert result.proposals == ()
    document = build_retune_study_document(
        batch_id=batch.batch_id,
        registration_source=batch.source,
        jobs=batch.jobs,
        outcomes=tuple(reversed(outcomes)),
        result=result,
    )
    raw = canonical_bytes(result.to_payload())
    assert document.document.document_json.encode("ascii") == raw
    assert document.document.kind == "RETUNE_STUDY_RESULT"
    assert document.document.ref == result.result_id
    assert document.document.sha256 == hashlib.sha256(raw).hexdigest()
    assert document.batch_id == batch.batch_id
    assert document.source_sha256 == batch.source.sha256
    assert tuple(item.job for item in document.outcomes) == tuple(
        job.digest() for job in batch.jobs
    )
    assert all(
        isinstance(item, FailedOutcomeBinding)
        and item.outcome == "FAILED"
        and item.reason == "P12_WORKER_INCOMPLETE"
        for item in document.outcomes
    )
    document.require_inputs(batch_id=batch.batch_id, source=batch.source, outcomes=outcomes)
    assert BatchResultDocument.from_bytes(document.canonical_bytes()) == document


def test_another_original_study_cannot_supply_the_registration_or_jobs() -> None:
    batch, result, outcomes = original_inputs("crp1_pump_follow")
    other, _, other_outcomes = original_inputs("crp1_other")
    assert batch.source is not None
    assert other.source is not None
    with pytest.raises(ValueError, match="RETUNE_RESULT_SOURCE_MISMATCH"):
        build_retune_study_document(
            batch_id=batch.batch_id,
            registration_source=other.source,
            jobs=batch.jobs,
            outcomes=outcomes,
            result=result,
        )
    with pytest.raises(ValueError, match="RETUNE_RESULT_JOB_CONTEXT_MISMATCH"):
        build_retune_study_document(
            batch_id=batch.batch_id,
            registration_source=batch.source,
            jobs=other.jobs,
            outcomes=other_outcomes,
            result=result,
        )


def test_original_worker_outcomes_must_cover_the_registered_jobs() -> None:
    batch, result, outcomes = original_inputs("crp1_pump_follow")
    other, _, other_outcomes = original_inputs("crp1_other")
    assert batch.source is not None
    assert len(other.jobs) == len(batch.jobs)
    for incomplete in (outcomes[:-1], other_outcomes):
        with pytest.raises(ValueError, match="RETUNE_RESULT_TERMINAL_JOBS_MISMATCH"):
            build_retune_study_document(
                batch_id=batch.batch_id,
                registration_source=batch.source,
                jobs=batch.jobs,
                outcomes=incomplete,
                result=result,
            )
