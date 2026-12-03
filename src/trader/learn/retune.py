"""LE12 composition on the original lab registration, Store and recovery coordinator."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.store.repos.lab import RegisteredBatch
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.lab_ledger import GridPoint, Registration
from trader_domain.lab_retune_grid import RetuneGrid, RetuneGridPolicy
from trader_domain.lab_retune_grid_codec import decode_grid, grid_payload
from trader_domain.lab_retune_ingest import ingest_study_result
from trader_domain.lab_retune_jobs import jobs_for_grid
from trader_domain.lab_retune_plan_codec import decode_study_plan
from trader_domain.lab_spec import RegistrationSource
from trader_domain.learn_adapt import ParamValue

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.learn.lab.jobs import LabCoordinator
    from trader.store.repos.lab import IngestResult, ResultCompletion
    from trader_domain.lab_ledger import StatisticalPolicy, TrialOutcome
    from trader_domain.lab_result_document import BatchResultDocument
    from trader_domain.lab_retune_gate import RetuneGatePolicy
    from trader_domain.lab_retune_plan import RetuneStudyPlan
    from trader_domain.lab_retune_study import RetuneStudyResult
    from trader_domain.lab_spec import ExperimentSpec
    from trader_domain.lab_vocab import ResultContext

_SOURCE_KIND = "RETUNE_STUDY"
_SOURCE_FORMAT = "retune-source-v1"


class RetuneRuntimeError(ValueError):
    """A durable batch/source association is missing or belongs to another study."""


@dataclass(frozen=True, slots=True)
class RetuneRun:
    plan: RetuneStudyPlan
    grid: RetuneGrid
    batch: RegisteredBatch
    committed: IngestResult | None
    baseline_parameters: tuple[ParamValue, ...] | None = None


# Original baseline and independently admitted registration inputs remain explicit.
def prepare_retune_batch(  # noqa: PLR0913
    *,
    plan: RetuneStudyPlan,
    grid: RetuneGrid,
    experiment: ExperimentSpec,
    context: ResultContext,
    shard: int,
    statistical_policy: StatisticalPolicy,
    deadline_utc_ns: int,
    baseline_parameters: tuple[ParamValue, ...] | None = None,
) -> RegisteredBatch:
    """Bind real P12 jobs and original plan/grid before the one durable registration."""
    jobs = jobs_for_grid(
        plan=plan,
        grid=grid,
        experiment=experiment,
        context=context,
        shard=shard,
        baseline_parameters=baseline_parameters,
    )
    payload: dict[str, object] = {
        "format": _SOURCE_FORMAT,
        "plan": plan.to_payload(),
        "grid": grid_payload(grid),
    }
    if baseline_parameters is not None:
        payload["baseline_parameters"] = [
            parameter.model_dump(mode="python") for parameter in baseline_parameters
        ]
    document = canonical_bytes(payload)
    source = RegistrationSource(
        kind=_SOURCE_KIND,
        ref=plan.study_id,
        document_json=document.decode("ascii"),
        sha256=hashlib.sha256(document).hexdigest(),
    )
    registration = Registration(
        experiment=experiment,
        grid=tuple(
            GridPoint(trial_ref=job.trial_ref, parameters_sha256=job.parameters_sha256)
            for job in jobs
        ),
    )
    return RegisteredBatch(
        registration=registration,
        jobs=jobs,
        policy=statistical_policy,
        deadline_utc_ns=deadline_utc_ns,
        source=source,
    )


def _source_baseline(value: object) -> tuple[ParamValue, ...]:
    if type(value) is not list:
        raise RetuneRuntimeError("RETUNE_SOURCE_BASELINE_PARAMETERS_REQUIRED")
    try:
        return tuple(ParamValue.from_bytes(canonical_bytes(row)) for row in value)
    except (TypeError, ValueError) as error:
        raise RetuneRuntimeError("RETUNE_SOURCE_BASELINE_PARAMETERS_REQUIRED") from error


def restore_retune_run(batch: RegisteredBatch, committed: IngestResult | None = None) -> RetuneRun:
    """Restore the original source from the batch JSON, without an in-memory study registry."""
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
    if committed is not None and committed.batch_id != batch.batch_id:
        raise RetuneRuntimeError("RETUNE_COMMITTED_BATCH_MISMATCH")
    return RetuneRun(plan, grid, batch, committed, baseline_parameters)


class RetuneStudyRuntime:
    """Use the existing Core lab owner; registration and outcomes retain its FULL boundaries."""

    def __init__(self, coordinator: LabCoordinator) -> None:
        self.coordinator = coordinator

    def start(self, batch: RegisteredBatch) -> RetuneRun:
        # Validate the retained source before publishing any worker job.
        restore_retune_run(batch)
        registered = self.coordinator.start(batch)
        return self.resume(registered.batch_id)

    def resume(self, batch_id: str) -> RetuneRun:
        progress = self.coordinator.repository.get(batch_id)
        return restore_retune_run(progress.batch, progress.result)

    def finish(
        self,
        batch_id: str,
        outcomes: tuple[TrialOutcome, ...],
        *,
        result_document: BatchResultDocument | None = None,
        result_completion: ResultCompletion | None = None,
        after_commit: Callable[[], None] | None = None,
    ) -> RetuneRun:
        """Commit every sealed/failed/aborted job through the original all-grid transaction."""
        self.resume(batch_id)
        self.coordinator.finish(
            batch_id,
            outcomes,
            result_document=result_document,
            result_completion=result_completion,
            after_commit=after_commit,
        )
        return self.resume(batch_id)

    def recover(self) -> tuple[RetuneRun, ...]:
        """Reuse the original owner's bounded recovery and return only its retune studies."""
        completed = self.coordinator.recover()
        restored: list[RetuneRun] = []
        for result in completed:
            progress = self.coordinator.repository.get(result.batch_id)
            source = progress.batch.source
            if source is not None and source.kind == _SOURCE_KIND:
                restored.append(restore_retune_run(progress.batch, progress.result))
        return tuple(restored)

    def read_result(
        self,
        batch_id: str,
        *,
        policy: RetuneGatePolicy,
    ) -> RetuneStudyResult:
        """Decode original Lab DATA only after the corresponding complete grid is durable."""
        run = self.resume(batch_id)
        if run.committed is None:
            raise RetuneRuntimeError("RETUNE_COMMITTED_GRID_REQUIRED")
        result_document = run.committed.result_document
        if result_document is None:
            raise RetuneRuntimeError("RETUNE_COMMITTED_RESULT_DOCUMENT_REQUIRED")
        document = result_document.document
        if document.kind != "RETUNE_STUDY_RESULT":
            raise RetuneRuntimeError("RETUNE_STUDY_RESULT_DOCUMENT_REQUIRED")
        return ingest_study_result(
            data=document.document_json.encode("utf-8"),
            plan=run.plan,
            grid=run.grid,
            result_id=document.ref,
            policy=policy,
        )
