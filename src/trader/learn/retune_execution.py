"""Connect original retune input custody to the existing LAB execution lifetime.

Initial production commits native registrations, starts the original LAB batch,
then durably publishes the exact recipes. Explicit resume uses the retained run
and persisted bytes; this module captures no current facts and finishes no grid.
Worker output remains the original incomplete financial/diagnostic evidence.
"""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import TYPE_CHECKING

from trader.learn.lab.process import immutable_recipe
from trader_domain.lab_vocab import INT64_MAX

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader.learn.lab.model_channel import ChannelBudget
    from trader.learn.lab.process import FailedBacktestRun, FileLabDiagnostics
    from trader.learn.lab.runtime import (
        BacktestRecoveryFactory,
        BacktestRuntimeFactory,
        LabBacktestRecovery,
        LabBacktestRuntime,
    )
    from trader.learn.lab.spool import FileLabSpool
    from trader.learn.lab.study_produce import (
        ExistingGeneratedStudyCandidate,
        GeneratedForwardCohort,
        GeneratedStudyCandidate,
        GeneratedStudyInputProducer,
        GeneratedStudyRecipe,
        ProducedGeneratedStudy,
    )
    from trader.learn.retune import RetuneRun, RetuneStudyRuntime
    from trader.store.repos.lab import RegisteredBatch
    from trader_domain.clock import Clock
    from trader_domain.lab_spec import JobSpec
    from trader_domain.lab_worker import WorkerRequest


def _deadline(clock: Clock, deadline_ns: int) -> None:
    if type(deadline_ns) is not int or not 0 <= deadline_ns <= INT64_MAX:
        raise ValueError("RETUNE_EXECUTION_ORIGINAL_DEADLINE_REQUIRED")
    if clock.monotonic_ns() >= deadline_ns:
        raise TimeoutError("RETUNE_EXECUTION_ORIGINAL_DEADLINE_ENDED")


class RetuneRecoveryError(RuntimeError):
    """Original reader, late DATA and independent failures remain caller-owned."""

    def __init__(
        self,
        reader: LabBacktestRecovery,
        result: FailedBacktestRun | None,
        causes: tuple[BaseException, ...],
    ) -> None:
        super().__init__("RETUNE_RECOVERY_READER_OR_PUBLICATION_FAILED")
        self.reader, self._result, self.causes = reader, result, causes

    @property
    def result(self) -> FailedBacktestRun | None:
        return self.reader.result if self._result is None else self._result


class RetuneRecoveryCancelledError(asyncio.CancelledError):
    """Cancellation retains its original reader and any independently durable result."""

    def __init__(
        self,
        reader: LabBacktestRecovery,
        result: FailedBacktestRun | None,
        causes: tuple[BaseException, ...],
    ) -> None:
        super().__init__("RETUNE_RECOVERY_CANCELLED_WITH_RETAINED_CUSTODY")
        self.reader, self._result, self.causes = reader, result, causes

    @property
    def result(self) -> FailedBacktestRun | None:
        return self.reader.result if self._result is None else self._result


def _retain_recovery_cause(causes: list[BaseException], error: BaseException) -> None:
    if all(existing is not error for existing in causes):
        causes.append(error)


def _recovery_job(run: RetuneRun, request: WorkerRequest) -> JobSpec:
    job = next((job for job in run.batch.jobs if job.digest() == request.job_sha256), None)
    if job is None or run.batch.deadline_utc_ns != request.deadline_utc_ns:
        raise ValueError("RETUNE_RECOVERY_ORIGINAL_REGISTERED_REQUEST_REQUIRED")
    return job


def _require_recovery_result(
    run: RetuneRun, request: WorkerRequest, result: FailedBacktestRun
) -> None:
    if (
        result.failure.job != _recovery_job(run, request)
        or result.before.batch_id != run.batch.batch_id
        or result.before.deadline_utc_ns != request.deadline_utc_ns
        or result.before.recipe_sha256 != request.recipe_sha256
        or result.before.deadline_ns != request.deadline_mono_ns
        or result.before.delivery_deadline_ns != request.delivery_deadline_mono_ns
    ):
        raise ValueError("RETUNE_RECOVERY_ORIGINAL_DIAGNOSTIC_REQUEST_BINDING_REQUIRED")


async def _settle_recovery_reader(reader: LabBacktestRecovery, causes: list[BaseException]) -> None:
    closing = asyncio.create_task(reader.close())
    while True:
        try:
            await asyncio.shield(closing)
        except asyncio.CancelledError as error:
            _retain_recovery_cause(causes, error)
            if closing.cancelled():
                return
        except BaseException as error:  # noqa: BLE001 -- Retain original cleanup failure alongside observer cancellation.
            _retain_recovery_cause(causes, error)
            return
        else:
            return


async def recover_generated_retune(  # noqa: PLR0913 -- Independent custody and Core factory.
    run: RetuneRun,
    spool: FileLabSpool,
    diagnostics: FileLabDiagnostics,
    clock: Clock,
    *,
    request: WorkerRequest,
    read_deadline_ns: int,
    wait_ms: int,
    make_recovery: BacktestRecoveryFactory,
) -> FailedBacktestRun | None:
    """Recover before recipe/worker admission using the caller's unchanged read budget.

    Execution, delivery, cleanup and UTC deadlines remain original saved DATA.
    Only an actual spool durability ACK changes the returned failure_durable flag.
    A missing lifecycle is distinct from HELD, unjoined custody or any read error.
    """
    reader = make_recovery(
        diagnostics,
        clock,
        batch_id=run.batch.batch_id,
        job_sha256=request.job_sha256,
        deadline_ns=read_deadline_ns,
        wait_ms=wait_ms,
    )
    causes: list[BaseException] = []
    try:
        _recovery_job(run, request)
        await reader.run()
    except BaseException as error:  # noqa: BLE001 -- Settle the same reader before propagating any operation or cancellation.
        _retain_recovery_cause(causes, error)
    await _settle_recovery_reader(reader, causes)
    result = reader.result
    if reader.error is not None:
        _retain_recovery_cause(causes, reader.error)
    if not reader.reader_released:
        _retain_recovery_cause(
            causes, RuntimeError("RETUNE_RECOVERY_ORIGINAL_READER_CUSTODY_UNKNOWN")
        )
    elif result is not None:
        try:
            _require_recovery_result(run, request, result)
            spool.record_failure(run.batch.batch_id, result.failure)
            result = replace(result, failure_durable=True)
        except BaseException as error:  # noqa: BLE001 -- Preserve result and independent publication/binding failure.
            _retain_recovery_cause(causes, error)
    if not reader.release_ready and not causes:
        _retain_recovery_cause(
            causes, RuntimeError("RETUNE_RECOVERY_ORIGINAL_READER_NOT_AVAILABLE")
        )
    if causes:
        if any(isinstance(error, asyncio.CancelledError) for error in causes):
            raise RetuneRecoveryCancelledError(reader, result, tuple(causes)) from None
        raise RetuneRecoveryError(reader, result, tuple(causes)) from None
    return result


async def stage_generated_retune(  # noqa: PLR0913 -- Original producer, owner and independent admitted operands.
    producer: GeneratedStudyInputProducer,
    studies: RetuneStudyRuntime,
    spool: FileLabSpool,
    batch: RegisteredBatch,
    *,
    candidates: tuple[GeneratedStudyCandidate | ExistingGeneratedStudyCandidate, ...],
    recipe: GeneratedStudyRecipe,
    max_total_recipe_bytes: int,
    deadline_ns: int,
    forward_cohort: GeneratedForwardCohort | None = None,
) -> tuple[ProducedGeneratedStudy, RetuneRun]:
    """Produce original inputs once, then publish them after all Store FULLs end.

    This is an explicit initial-production/retry request using original inputs.
    Recovery callers first read RetuneStudyRuntime.resume/recover; a missing
    recipe never causes this function to recapture or manufacture its operands.
    """
    if (
        producer.owner is not studies.coordinator.repository.owner
        or studies.coordinator.spool is not spool
    ):
        raise ValueError("RETUNE_EXECUTION_ORIGINAL_OWNERS_REQUIRED")
    clock = producer.owner.clock
    _deadline(clock, deadline_ns)
    produced = await producer.produce(
        batch,
        candidates=candidates,
        recipe=recipe,
        max_total_recipe_bytes=max_total_recipe_bytes,
        deadline_ns=deadline_ns,
        forward_cohort=forward_cohort,
    )
    _deadline(clock, deadline_ns)
    run = studies.start(produced.batch)
    _deadline(clock, deadline_ns)
    if run.committed is None:
        for job in produced.jobs:
            _deadline(clock, deadline_ns)
            spool.publish_recipe(
                run.batch.batch_id,
                job.recipe.job.digest(),
                job.input_bytes,
                expected_sha256=job.input_sha256,
                max_recipe_bytes=recipe.max_recipe_bytes,
            )
            _deadline(clock, deadline_ns)
    return produced, run


async def _settle_close(runtime: LabBacktestRuntime) -> None:
    """Keep observing the same original close even when its caller is cancelled."""
    closing = asyncio.create_task(runtime.close())
    cancelled = False
    while True:
        try:
            await asyncio.shield(closing)
        except asyncio.CancelledError:
            if closing.cancelled():
                raise
            cancelled = True
        else:
            if cancelled:
                raise asyncio.CancelledError
            return


@asynccontextmanager
async def open_generated_retune_execution(  # noqa: PLR0913 -- Existing independent transport, registration and resource operands.
    run: RetuneRun,
    spool: FileLabSpool,
    diagnostics: FileLabDiagnostics,
    clock: Clock,
    *,
    model_path: Path,
    request: WorkerRequest,
    budget: ChannelBudget,
    wait_ms: int,
    make_runtime: BacktestRuntimeFactory,
) -> AsyncIterator[LabBacktestRuntime]:
    """Borrow persisted bytes and expose the actual runtime through complete close.

    Request identities, allocations, child FD coordinates and all three absolute
    deadlines belong to the original caller/transport. No request is renewed.
    Original UNKNOWN and independent operation/cleanup failures remain visible.
    """
    with spool.open_recipe(
        run.batch.batch_id,
        request.job_sha256,
        expected_sha256=request.recipe_sha256,
        max_recipe_bytes=request.max_recipe_bytes,
    ) as descriptor:
        size = min(os.fstat(descriptor).st_size, request.max_recipe_bytes + 1)
        data = os.pread(descriptor, size, 0)
    with immutable_recipe(
        data, expected_sha256=request.recipe_sha256, max_bytes=request.max_recipe_bytes
    ) as recipe:
        runtime = make_runtime(
            spool,
            diagnostics,
            clock,
            model_path=model_path,
            batch=run.batch,
            request=request,
            budget=budget,
            recipe=recipe,
            wait_ms=wait_ms,
        )
        failure: BaseException | None = None
        try:
            yield runtime
        except BaseException as error:  # noqa: BLE001 -- Preserve cancellation and operation failure beside original close failure.
            failure = error
        try:
            await _settle_close(runtime)
        except BaseException as cleanup:
            if isinstance(failure, asyncio.CancelledError) and isinstance(
                cleanup, asyncio.CancelledError
            ):
                raise failure from None
            if failure is None or cleanup is failure:
                raise
            raise BaseExceptionGroup(
                "retune operation and original runtime cleanup failed", [failure, cleanup]
            ) from None
        if failure is not None:
            raise failure
