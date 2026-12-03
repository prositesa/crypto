"""Actual P12 registration/parameter compatibility of the P15 candidate jobs."""

import hashlib
from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.lab import make_job
from tests.unit.plans.test_strategy_definition import definition_case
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
from trader_domain.learn_adapt import ParamValue
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import content_hash


def study_inputs(
    grid: RetuneGrid,
    *,
    design: RetuneStudyDesign | None = None,
    lineage_id: str = "crp1_pump_follow",
) -> tuple[RetuneStudyPlan, ExperimentSpec, ResultContext]:
    template = make_job()
    plan = RetuneStudyPlan(
        lineage_id=lineage_id,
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
    assert (
        jobs_for_grid(
            plan=plan,
            grid=grid,
            experiment=experiment,
            context=context,
            shard=0,
            baseline_parameters=None,
        )
        == jobs
    )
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


def full_parameter_grid() -> RetuneGrid:
    return retune_grid(
        (RetuneAxis("m_v", Decimal("1.5"), Decimal("0.25"), Decimal(1), Decimal(3)),)
    )


def test_one_numeric_axis_preserves_the_actual_full_p10_parameters_and_categorical_n() -> None:
    version, specs, definition = definition_case()
    baseline = definition.param_values
    grid = full_parameter_grid()
    plan, experiment, context = study_inputs(grid, lineage_id=definition.lineage_id)
    experiment = ExperimentSpec.model_validate(
        experiment.model_dump() | {"param_spec_sha256": content_hash(specs)}
    )
    jobs = jobs_for_grid(
        plan=plan,
        grid=grid,
        experiment=experiment,
        context=context,
        shard=0,
        baseline_parameters=baseline,
    )
    assert len(baseline) == 9
    assert len(specs) == 8
    assert {row.name for row in specs} == {row.name for row in baseline} - {"n"}
    fixed = (
        ("arm_bars", Decimal(2)),
        ("clv_min", Decimal("0.6")),
        ("hold_max_bars", Decimal(60)),
        ("k_f", Decimal("0.25")),
        ("kappa", Decimal(3)),
        ("n", Decimal(20)),
        ("n_x", Decimal(10)),
        ("s_atr", Decimal(2)),
    )
    observed: set[Decimal] = set()
    by_id = {job.trial_ref: job for job in jobs}
    for candidate in grid.candidates:
        parameters = parameters_for_candidate(candidate, baseline_parameters=baseline)
        assert tuple(row.name for row in parameters) == tuple(sorted(row.name for row in baseline))
        assert tuple((row.name, row.value) for row in parameters if row.name != "m_v") == fixed
        value = next(row.value for row in parameters if row.name == "m_v")
        observed.add(value)
        assert by_id[candidate.candidate_id].parameters_sha256 == content_hash(parameters)
    assert observed == {Decimal("1.25"), Decimal("1.5"), Decimal("1.75")}
    assert by_id[plan.status_quo_id].parameters_sha256 == content_hash(version.params)
    assert len({job.parameters_sha256 for job in jobs}) == 3
    assert (
        parameters_for_candidate(grid.status_quo, baseline_parameters=tuple(reversed(baseline)))
        == baseline
    )


@pytest.mark.parametrize(
    ("fault", "message"),
    [
        ("missing_axis", "include every candidate axis"),
        ("duplicate", "names must be distinct"),
        ("status_quo", "status quo axis values must match"),
    ],
)
def test_external_baseline_must_bind_every_axis_once_at_its_original_status_quo(
    fault: str, message: str
) -> None:
    _version, _specs, definition = definition_case()
    baseline = definition.param_values
    grid = full_parameter_grid()
    if fault == "missing_axis":
        baseline = tuple(row for row in baseline if row.name != "m_v")
    elif fault == "duplicate":
        baseline += (baseline[0],)
    else:
        baseline = tuple(
            ParamValue(name=row.name, value=Decimal("1.75")) if row.name == "m_v" else row
            for row in baseline
        )
    plan, experiment, context = study_inputs(grid, lineage_id=definition.lineage_id)
    with pytest.raises(ValueError, match=message):
        jobs_for_grid(
            plan=plan,
            grid=grid,
            experiment=experiment,
            context=context,
            shard=0,
            baseline_parameters=baseline,
        )
