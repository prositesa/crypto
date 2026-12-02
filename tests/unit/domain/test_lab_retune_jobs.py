"""Actual P12 registration/parameter compatibility of the P15 candidate jobs."""

import hashlib
from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.lab import make_job
from trader_domain.clock import NS_PER_S
from trader_domain.lab_ledger import GridPoint, Registration
from trader_domain.lab_retune_design import RetuneStudyDesign
from trader_domain.lab_retune_grid import RetuneAxis, RetuneGrid, retune_grid
from trader_domain.lab_retune_grid_codec import candidate_params_sha256, grid_sha256
from trader_domain.lab_retune_jobs import jobs_for_grid, parameters_for_candidate
from trader_domain.lab_retune_plan import RetuneStudyPlan
from trader_domain.lab_retune_schedule import RetuneReason
from trader_domain.lab_spec import ExperimentSpec, JobSpec, TimeWindow
from trader_domain.lab_vocab import ResultContext
from trader_domain.risk_intent import RiskBook


def study_inputs(
    grid: RetuneGrid,
    *,
    design: RetuneStudyDesign | None = None,
) -> tuple[RetuneStudyPlan, ExperimentSpec, ResultContext]:
    template = make_job()
    plan = RetuneStudyPlan(
        lineage_id="crp1_pump_follow",
        reason=RetuneReason.THROTTLE,
        slot_start_ns=None,
        window_end_ns=1_767_488_400 * NS_PER_S,
        design=RetuneStudyDesign() if design is None else design,
        candidate_ids=tuple(candidate.candidate_id for candidate in grid.candidates),
        status_quo_id=grid.status_quo.candidate_id,
    )
    experiment = ExperimentSpec.model_validate(
        template.experiment.model_dump()
        | {
            "experiment_ref": plan.study_id,
            "grid_sha256": grid_sha256(grid),
            "window": TimeWindow(start_ns=plan.window_start_ns, end_ns=plan.window_end_ns),
        }
    )
    return plan, experiment, template.context


def small_grid() -> RetuneGrid:
    return retune_grid(
        (
            RetuneAxis(
                "risk_fraction",
                Decimal(1) / 100,
                Decimal(1) / 100,
                Decimal(1) / 100,
                Decimal(2) / 100,
            ),
        )
    )


def test_jobs_use_the_p12_parameter_record_hash_and_register_the_complete_grid() -> None:
    grid = small_grid()
    plan, experiment, context = study_inputs(grid)
    jobs = jobs_for_grid(plan=plan, grid=grid, experiment=experiment, context=context, shard=0)
    assert len(jobs) == 2
    assert tuple(job.trial_ref for job in jobs) == tuple(sorted(plan.candidate_ids))
    baseline = next(job for job in jobs if job.trial_ref == plan.status_quo_id)
    # Independent literal P12 ParamValue representation, rather than P15's pair-list hash.
    assert (
        baseline.parameters_sha256
        == hashlib.sha256(b'[{"name":"risk_fraction","value":"0.01"}]').hexdigest()
    )
    assert baseline.parameters_sha256 != candidate_params_sha256(grid.status_quo)
    assert tuple((row.name, row.value) for row in parameters_for_candidate(grid.status_quo)) == (
        ("risk_fraction", Decimal(1) / 100),
    )
    registration = Registration(
        experiment=experiment,
        grid=tuple(
            GridPoint(trial_ref=job.trial_ref, parameters_sha256=job.parameters_sha256)
            for job in jobs
        ),
    )
    registration.require_jobs(jobs)
    assert all(JobSpec.from_bytes(job.canonical_bytes()) == job for job in jobs)
    assert all(job.context == context and job.shard == 0 for job in jobs)
    with pytest.raises(ValueError, match="cover the exact registered grid"):
        registration.require_jobs(jobs[:-1])


def test_four_axes_make_eighty_one_distinct_jobs_under_the_same_original_context() -> None:
    grid = retune_grid(
        tuple(
            RetuneAxis(name, Decimal(1), Decimal(1), Decimal(0), Decimal(2))
            for name in ("a", "b", "c", "d")
        )
    )
    plan, experiment, context = study_inputs(grid)
    jobs = jobs_for_grid(plan=plan, grid=grid, experiment=experiment, context=context, shard=7)
    assert len(jobs) == len({job.parameters_sha256 for job in jobs}) == 81
    assert all(job.experiment == experiment and job.context == context for job in jobs)
    assert all(job.shard == 7 for job in jobs)


def test_clipping_candidate_count_does_not_relax_the_study_parameter_limit() -> None:
    grid = retune_grid(
        tuple(
            RetuneAxis(name, Decimal(1), Decimal(1), Decimal(1), Decimal(2))
            for name in ("a", "b", "c", "d")
        )
    )
    design = RetuneStudyDesign(max_candidates=27)
    plan, experiment, context = study_inputs(grid, design=design)
    assert design.max_grid_params == 3
    assert len(grid.axes) == 4
    assert len(grid.candidates) == 16 <= design.max_candidates
    with pytest.raises(ValueError, match="study and global grid bounds"):
        jobs_for_grid(plan=plan, grid=grid, experiment=experiment, context=context, shard=0)


@pytest.mark.parametrize("changed", ["study", "grid", "start", "end"])
def test_an_experiment_from_another_study_grid_or_window_cannot_relabel_candidates(
    changed: str,
) -> None:
    grid = small_grid()
    plan, experiment, context = study_inputs(grid)
    updates: dict[str, str | TimeWindow]
    if changed == "study":
        updates = {"experiment_ref": "another-study"}
    elif changed == "grid":
        updates = {"grid_sha256": "0" * 64}
    else:
        updates = {
            "window": TimeWindow(
                start_ns=plan.window_start_ns + (changed == "start"),
                end_ns=plan.window_end_ns - (changed == "end"),
            )
        }
    other = ExperimentSpec.model_validate(experiment.model_dump() | updates)
    with pytest.raises(ValueError, match="original study, grid and window"):
        jobs_for_grid(plan=plan, grid=grid, experiment=other, context=context, shard=0)


def test_a_missing_planned_candidate_is_not_a_smaller_registered_study() -> None:
    grid = small_grid()
    plan, experiment, context = study_inputs(grid)
    incomplete = replace(grid, candidates=grid.candidates[:-1])
    with pytest.raises(ValueError, match="exact planned candidate roster"):
        jobs_for_grid(
            plan=plan,
            grid=incomplete,
            experiment=experiment,
            context=context,
            shard=0,
        )


def test_paper_context_and_invalid_original_p12_shard_are_refused() -> None:
    grid = small_grid()
    plan, experiment, context = study_inputs(grid)
    paper = ResultContext.model_validate(context.model_dump() | {"book": RiskBook.PAPER})
    with pytest.raises(ValueError, match="original BACKTEST job"):
        jobs_for_grid(plan=plan, grid=grid, experiment=experiment, context=paper, shard=0)
    with pytest.raises(ValueError, match="shard"):
        jobs_for_grid(plan=plan, grid=grid, experiment=experiment, context=context, shard=-1)
