"""The original retained retune source parser, independent of Core runtime."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.lab_retune_grid import RetuneGrid, RetuneGridPolicy
from trader_domain.lab_retune_grid_codec import decode_grid
from trader_domain.lab_retune_jobs import jobs_for_grid
from trader_domain.lab_retune_plan_codec import decode_study_plan
from trader_domain.learn_adapt import ParamValue

if TYPE_CHECKING:
    from trader_domain.lab_batch import RegisteredBatch
    from trader_domain.lab_retune_plan import RetuneStudyPlan

_SOURCE_KIND = "RETUNE_STUDY"
_SOURCE_FORMAT = "retune-source-v1"


class RetuneRuntimeError(ValueError):
    """A durable batch/source association is missing or belongs to another study."""


@dataclass(frozen=True, slots=True)
class RetuneSource:
    plan: RetuneStudyPlan
    grid: RetuneGrid
    baseline_parameters: tuple[ParamValue, ...] | None


def _source_baseline(value: object) -> tuple[ParamValue, ...]:
    if type(value) is not list:
        raise RetuneRuntimeError("RETUNE_SOURCE_BASELINE_PARAMETERS_REQUIRED")
    try:
        return tuple(ParamValue.from_bytes(canonical_bytes(row)) for row in value)
    except (TypeError, ValueError) as error:
        raise RetuneRuntimeError("RETUNE_SOURCE_BASELINE_PARAMETERS_REQUIRED") from error


def restore_retune_source(batch: RegisteredBatch) -> RetuneSource:
    source = batch.source
    if source is None or source.kind != _SOURCE_KIND:
        raise RetuneRuntimeError("RETUNE_REGISTRATION_SOURCE_REQUIRED")
    experiment = batch.registration.experiment
    if source.ref != experiment.experiment_ref:
        raise RetuneRuntimeError("RETUNE_SOURCE_EXPERIMENT_MISMATCH")
    payload = loads_strict(source.document_json.encode("utf-8"))
    if (
        type(payload) is not dict
        or set(payload)
        not in (
            {"format", "plan", "grid"},
            {"format", "plan", "grid", "baseline_parameters"},
        )
        or payload["format"] != _SOURCE_FORMAT
    ):
        raise RetuneRuntimeError("RETUNE_SOURCE_FORMAT_REQUIRED")
    plan = decode_study_plan(canonical_bytes(payload["plan"]), study_id=source.ref)
    grid = decode_grid(
        canonical_bytes(payload["grid"]),
        RetuneGridPolicy(
            max_params=plan.design.max_grid_params,
            max_candidates=plan.design.max_candidates,
        ),
        grid_sha256=experiment.grid_sha256,
    )
    baseline_parameters = (
        _source_baseline(payload["baseline_parameters"])
        if "baseline_parameters" in payload
        else None
    )
    jobs = jobs_for_grid(
        plan=plan,
        grid=grid,
        experiment=experiment,
        context=batch.jobs[0].context,
        shard=batch.jobs[0].shard,
        baseline_parameters=baseline_parameters,
    )
    if jobs != batch.jobs:
        raise RetuneRuntimeError("RETUNE_SOURCE_JOB_BINDING_MISMATCH")
    return RetuneSource(plan, grid, baseline_parameters)
