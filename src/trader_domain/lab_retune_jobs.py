"""Bind a P15 study grid to the existing P12 job and parameter contracts.

The caller registers these exact jobs through P12 before dispatch. Construction
is not durable registration. P12 hashes ParamValue records; the P15 pair-list
candidate reference is deliberately not substituted for that parameter hash.
An optional original baseline retains the rule's complete parameters: candidate
axes overlay those records, while every other original value remains unchanged.
"""

from trader_domain.lab_retune_grid import RETUNE_GRID_POLICY, RetuneCandidate, RetuneGrid
from trader_domain.lab_retune_grid_codec import grid_sha256
from trader_domain.lab_retune_plan import RetuneStudyPlan
from trader_domain.lab_spec import ExperimentSpec, JobSpec
from trader_domain.lab_vocab import ResultContext
from trader_domain.learn_adapt import ParamValue
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import content_hash


def parameters_for_candidate(
    candidate: RetuneCandidate,
    baseline_parameters: tuple[ParamValue, ...] | None = None,
) -> tuple[ParamValue, ...]:
    """Use the original typed parameter representation consumed by P12 recipes."""
    if type(candidate) is not RetuneCandidate:
        raise TypeError("retune parameters require a RetuneCandidate")
    parameters = tuple(ParamValue(name=name, value=value) for name, value in candidate.params)
    if baseline_parameters is None:
        return parameters
    if type(baseline_parameters) is not tuple or any(
        type(parameter) is not ParamValue for parameter in baseline_parameters
    ):
        raise TypeError(
            "retune baseline parameters require an immutable tuple of ParamValue records"
        )
    names = tuple(parameter.name for parameter in baseline_parameters)
    if len(set(names)) != len(names):
        raise ValueError("retune baseline parameter names must be distinct")
    original = {parameter.name: parameter for parameter in baseline_parameters}
    for parameter in parameters:
        if parameter.name not in original:
            raise ValueError("retune baseline parameters must include every candidate axis")
        if candidate.is_status_quo and parameter.value != original[parameter.name].value:
            raise ValueError("retune status quo axis values must match the original baseline")
        original[parameter.name] = parameter
    return tuple(original[name] for name in sorted(original))


def jobs_for_grid(
    *,
    plan: RetuneStudyPlan,
    grid: RetuneGrid,
    experiment: ExperimentSpec,
    context: ResultContext,
    shard: int,
    baseline_parameters: tuple[ParamValue, ...] | None = None,
) -> tuple[JobSpec, ...]:
    """Build one original P12 job per planned candidate, in registration order."""
    if type(plan) is not RetuneStudyPlan or type(grid) is not RetuneGrid:
        raise TypeError("retune job construction requires its study plan and grid")
    if type(experiment) is not ExperimentSpec or type(context) is not ResultContext:
        raise TypeError("retune jobs require the existing experiment and result context")
    if (
        not 0 < len(grid.axes) <= RETUNE_GRID_POLICY.max_params
        or len(grid.axes) > plan.design.max_grid_params
        or not 0 < len(grid.candidates) <= RETUNE_GRID_POLICY.max_candidates
        or len(grid.candidates) > plan.design.max_candidates
    ):
        raise ValueError("retune jobs remain within the study and global grid bounds")
    if (
        tuple(candidate.candidate_id for candidate in grid.candidates) != plan.candidate_ids
        or grid.status_quo.candidate_id != plan.status_quo_id
    ):
        raise ValueError("retune jobs use the exact planned candidate roster and status quo")
    if (
        experiment.experiment_ref != plan.study_id
        or experiment.grid_sha256 != grid_sha256(grid)
        or experiment.window.start_ns != plan.window_start_ns
        or experiment.window.end_ns != plan.window_end_ns
    ):
        raise ValueError("retune experiment retains the original study, grid and window")
    if context.book is not RiskBook.BACKTEST:
        raise ValueError("retune execution is an original BACKTEST job")
    if baseline_parameters is not None:
        parameters_for_candidate(grid.status_quo, baseline_parameters)
    jobs = tuple(
        JobSpec(
            experiment=experiment,
            trial_ref=candidate.candidate_id,
            parameters_sha256=content_hash(
                parameters_for_candidate(candidate, baseline_parameters)
            ),
            shard=shard,
            context=context,
        )
        for candidate in grid.candidates
    )
    return tuple(sorted(jobs, key=lambda job: job.trial_ref))
