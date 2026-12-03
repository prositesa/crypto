"""Actual Core construction of the existing BACKTEST and read-only recovery lifetimes."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from trader.learn.lab.process import FailedBacktestRun
from trader.learn.lab.runtime import LabBacktestRecovery, LabBacktestRuntime
from trader.sys.service.backtest_channel import ModelChannelBacktestOwner
from trader.sys.service.retained_job import RetainedJob

if TYPE_CHECKING:
    from pathlib import Path

    from trader.learn.lab.model_channel import ChannelBudget
    from trader.learn.lab.process import AdmittedRecipe, FileLabDiagnostics
    from trader.learn.lab.spool import FileLabSpool
    from trader.store.repos.lab import RegisteredBatch
    from trader_domain.clock import Clock
    from trader_domain.lab_study_measurements import StudyMeasurementSpec
    from trader_domain.lab_worker import WorkerRequest


def make_backtest_runtime(  # noqa: PLR0913 -- Original independent Core resource and custody operands.
    spool: FileLabSpool,
    diagnostics: FileLabDiagnostics,
    clock: Clock,
    *,
    model_path: Path,
    batch: RegisteredBatch,
    request: WorkerRequest,
    budget: ChannelBudget,
    recipe: AdmittedRecipe,
    wait_ms: int,
    study: StudyMeasurementSpec | None = None,
) -> LabBacktestRuntime:
    """Bind the original owners; allocate only at the unchanged runtime cuts."""
    if type(wait_ms) is not int or wait_ms <= 0:
        raise ValueError("LAB_RUNTIME_POSITIVE_CALLER_WAIT_REQUIRED")
    return LabBacktestRuntime(
        spool,
        diagnostics,
        clock,
        batch=batch,
        request=request,
        budget=budget,
        recipe=recipe,
        study=study,
        make_owner=lambda loop: ModelChannelBacktestOwner(
            model_path, clock, loop, request=request, budget=budget
        ),
        make_operation=lambda: RetainedJob[None](clock, wait_ms=wait_ms),
    )


def make_backtest_recovery(
    diagnostics: FileLabDiagnostics,
    clock: Clock,
    *,
    batch_id: str,
    job_sha256: str,
    deadline_ns: int,
    wait_ms: int,
    task_kind: Literal["STUDY_MEASUREMENTS"] | None = None,
) -> LabBacktestRecovery:
    """Bind the original reader; no Root owner, recipe lease or execution is constructed."""
    return LabBacktestRecovery(
        diagnostics,
        clock,
        batch_id=batch_id,
        job_sha256=job_sha256,
        deadline_ns=deadline_ns,
        task_kind=task_kind,
        make_operation=lambda: RetainedJob[FailedBacktestRun | None](clock, wait_ms=wait_ms),
    )
