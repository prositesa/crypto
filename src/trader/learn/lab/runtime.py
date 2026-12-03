"""One actual async Core invocation of the original ModelChannel LAB transport.

The caller's original loop remains live for control I/O. RetainedJob owns the
one blocking callback and actual pool join. Leaving run() signals cancellation
and retains cleanup; close() observes that same task. Recipe custody is a real
duplicate FD, not the caller's context lifetime. No completed trial/report or
Root retirement proof is synthesized. Original UNKNOWN remains unavailable.
"""

from __future__ import annotations

import asyncio
import os
from contextlib import suppress
from typing import TYPE_CHECKING, Literal, Protocol

from trader.learn.lab.process import (
    AdmittedRecipe,
    BacktestDeadlines,
    CancellationSignal,
    FailedBacktestRun,
    LabBacktestRunError,
    LabBacktestTransport,
    RuntimeBacktestOwner,
    StudyBacktestRun,
    _observation_checkpoint,
    _require_study_resume,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from trader.learn.lab.model_channel import ChannelBudget
    from trader.learn.lab.process import FileLabDiagnostics
    from trader.learn.lab.spool import FileLabSpool
    from trader.store.repos.lab import RegisteredBatch
    from trader_domain.clock import Clock
    from trader_domain.lab_study_measurements import StudyMeasurementSpec
    from trader_domain.lab_worker import WorkerRequest


class RetainedOperation[T](Protocol):
    """Only the original retained operations consumed by this LAB lifetime."""

    def start(self, operation: Callable[[], T], *, deadline_ns: int) -> None: ...

    async def collect(self, *, deadline_ns: int) -> T | None: ...

    async def quiesce(self) -> T | None: ...

    async def reap(self) -> None: ...

    @property
    def physical_reaped(self) -> bool: ...

    @property
    def last_error(self) -> str | None: ...


class BacktestRuntimeFactory(Protocol):
    def __call__(  # noqa: PLR0913 -- Original independent Core resource and custody operands.
        self,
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
    ) -> LabBacktestRuntime: ...


class BacktestRecoveryFactory(Protocol):
    def __call__(
        self,
        diagnostics: FileLabDiagnostics,
        clock: Clock,
        *,
        batch_id: str,
        job_sha256: str,
        deadline_ns: int,
        wait_ms: int,
        task_kind: Literal["STUDY_MEASUREMENTS"] | None = None,
    ) -> LabBacktestRecovery: ...


class LabBacktestRuntimeError(RuntimeError):
    """The actual partial result and independent operation/disposal errors survive."""

    def __init__(
        self,
        result: FailedBacktestRun | None,
        causes: tuple[BaseException, ...],
        owner: RuntimeBacktestOwner | None,
        *,
        study_result: StudyBacktestRun | None = None,
    ) -> None:
        super().__init__("LAB_RUNTIME_OPERATION_OR_CLEANUP_FAILED")
        self.result, self.causes, self.owner = result, causes, owner
        self.study_result = study_result


def _observe(task: asyncio.Task[None]) -> None:
    if not task.cancelled():
        task.exception()


class LabBacktestRuntime:
    def __init__(  # noqa: PLR0913 -- Original independent Core custody/configuration inputs.
        self,
        spool: FileLabSpool,
        diagnostics: FileLabDiagnostics,
        clock: Clock,
        *,
        batch: RegisteredBatch,
        request: WorkerRequest,
        budget: ChannelBudget,
        recipe: AdmittedRecipe,
        make_owner: Callable[[asyncio.AbstractEventLoop], RuntimeBacktestOwner],
        make_operation: Callable[[], RetainedOperation[None]],
        study: StudyMeasurementSpec | None = None,
    ) -> None:
        member = request.job_sha256 in tuple(job.digest() for job in batch.jobs)
        if request.task_kind == "STUDY_MEASUREMENTS":
            member = (
                study is not None and study.batch == batch and study.digest() == request.job_sha256
            )
        elif study is not None:
            member = False
        if (
            not member
            or request.deadline_utc_ns != batch.deadline_utc_ns
            or request.recipe_sha256 != recipe.sha256
        ):
            raise ValueError("LAB_RUNTIME_ORIGINAL_REGISTERED_INPUTS_REQUIRED")
        self.deadlines = BacktestDeadlines(
            request.deadline_mono_ns, request.delivery_deadline_mono_ns, budget.cleanup_deadline_ns
        )
        self.spool, self.diagnostics, self.clock = spool, diagnostics, clock
        self.batch, self.request = batch, request
        self.budget, self.recipe, self.study = budget, recipe, study
        self._make_owner, self._make_operation = make_owner, make_operation
        self._loop = asyncio.get_running_loop()
        self._job: RetainedOperation[None] | None = None
        self._owner: RuntimeBacktestOwner | None = None
        self._signal: CancellationSignal | None = None
        self._recipe_fd: int | None = None
        self._owned_recipe: AdmittedRecipe | None = None
        self._signal_close_attempted = self._recipe_close_attempted = False
        self._signal_closed = self._recipe_closed = True
        self._started = self._closed = self._cancel_requested = False
        self._closing: asyncio.Task[None] | None = None
        self._result: FailedBacktestRun | None = None
        self._study_result: StudyBacktestRun | None = None
        self._operation_errors: tuple[BaseException, ...] = ()
        self._control_errors: list[BaseException] = []
        self._error: LabBacktestRuntimeError | None = None

    def _same_loop(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("LAB_RUNTIME_LOOP_CHANGED")

    def _start(self) -> None:
        self._job = self._make_operation()
        self._recipe_fd = os.dup(self.recipe.descriptor)
        self._recipe_closed = False
        recipe = AdmittedRecipe(descriptor=self._recipe_fd, sha256=self.recipe.sha256)
        self._owned_recipe = recipe
        signal = CancellationSignal()
        self._signal = signal
        self._signal_closed = False
        if self._cancel_requested:
            self._signal.cancel()
        self._job.start(
            lambda: self._operation(recipe, signal),
            deadline_ns=self.request.deadline_mono_ns
            if self.study is None
            else self.budget.cleanup_deadline_ns,
        )

    def _operation(self, recipe: AdmittedRecipe, signal: CancellationSignal) -> None:
        errors: list[BaseException] = []
        result: FailedBacktestRun | None = None
        study_result: StudyBacktestRun | None = None
        try:
            if self.study is not None:
                study_result = self.diagnostics.recover_study(
                    self.batch.batch_id,
                    self.request.job_sha256,
                    checkpoint=lambda: _observation_checkpoint(
                        self.clock, self.budget.cleanup_deadline_ns
                    ),
                )
                if study_result is not None:
                    _require_study_resume(study_result, self.request, recipe)
            if study_result is None:
                self._owner = self._make_owner(self._loop)
                transport = LabBacktestTransport(
                    self.spool,
                    self.diagnostics,
                    self._owner,
                    self.clock,
                    max_recipe_bytes=self.request.max_recipe_bytes,
                )
                if self.study is None:
                    result = transport.run(
                        self.batch.batch_id, self.request.job_sha256, recipe, self.deadlines, signal
                    )
                else:
                    study_result = transport.run_study(
                        self.batch.batch_id, self.request, recipe, self.deadlines, signal
                    )
        except LabBacktestRunError as error:
            result, study_result = error.run, error.study_run
            errors.append(error)
        except BaseException as error:  # noqa: BLE001 -- Pre-admission failures retain original cleanup ownership.
            errors.append(error)
        finally:
            if self._owner is not None:
                try:
                    self._owner.close()
                except BaseException as error:  # noqa: BLE001 -- Preserve independent original channel disposal debt.
                    errors.append(error)
            self._result, self._study_result = result, study_result
            self._operation_errors = tuple(errors)

    def cancel(self) -> None:
        """Request the original transport cancellation; never cancel its native future."""
        self._same_loop()
        self._cancel_requested = True
        if self._signal is not None and not self._signal_close_attempted:
            try:
                self._signal.cancel()
            except BaseException as error:
                self._control_errors.append(error)
                raise

    def _begin_close(self) -> asyncio.Task[None]:
        self._closed = True
        if self._closing is None:
            self._closing = asyncio.create_task(self._finish())
            self._closing.add_done_callback(_observe)
        return self._closing

    async def _finish(self) -> None:
        errors: list[BaseException] = []
        job = self._job
        if job is not None:
            try:
                await job.quiesce()
            except BaseException as error:  # noqa: BLE001 -- Actual pool join remains independent and mandatory.
                errors.append(error)
            try:
                await job.reap()
            except BaseException as error:  # noqa: BLE001 -- No physical join is inferred from callback completion.
                errors.append(error)
        if job is None or job.physical_reaped:
            if self._signal is not None and not self._signal_close_attempted:
                self._signal_close_attempted = True
                try:
                    self._signal.close()
                    self._signal_closed = True
                except BaseException as error:  # noqa: BLE001 -- Independently attempt the original recipe lease close.
                    errors.append(error)
            if self._recipe_fd is not None and not self._recipe_close_attempted:
                self._recipe_close_attempted = True
                try:
                    os.close(self._recipe_fd)
                    self._recipe_closed = True
                except BaseException as error:  # noqa: BLE001 -- An uncertain numeric FD is never closed again.
                    errors.append(error)
        errors = [*self._operation_errors, *self._control_errors, *errors]
        if not self._resources_released():
            errors.append(RuntimeError("LAB_RUNTIME_ORIGINAL_CUSTODY_REMAINS_UNKNOWN"))
        if errors:
            self._error = LabBacktestRuntimeError(
                self._result, tuple(errors), self._owner, study_result=self._study_result
            )
            raise self._error

    def _resources_released(self) -> bool:
        return (
            (self._job is None or self._job.physical_reaped)
            and self._signal_closed
            and self._recipe_closed
            and (self._owner is None or self._owner.disposal_ready)
        )

    async def _run_once(self) -> None:
        """Run once. Finite waits/caller cancellation retain actual work and cleanup."""
        self._same_loop()
        if self._started or self._closed:
            raise RuntimeError("LAB_RUNTIME_ONE_INVOCATION_ONLY")
        self._started = True
        try:
            self._start()
        except BaseException as error:
            self._control_errors.append(error)
            await asyncio.shield(self._begin_close())
            raise
        job = self._job
        if job is None:
            raise RuntimeError("LAB_RUNTIME_RETAINED_JOB_MISSING")
        try:
            await job.collect(deadline_ns=self.budget.cleanup_deadline_ns)
        except BaseException:
            with suppress(BaseException):  # cancel() retains its independent error above.
                self.cancel()
            self._begin_close()
            raise
        await self.close()

    async def run(self) -> FailedBacktestRun:
        if self.study is not None:
            raise ValueError("LAB_RUNTIME_SELECTED_STUDY_REQUIRES_RUN_STUDY")
        await self._run_once()
        if self._result is None:
            raise RuntimeError("LAB_RUNTIME_ORIGINAL_RESULT_UNAVAILABLE")
        return self._result

    async def run_study(self) -> StudyBacktestRun:
        if self.study is None:
            raise ValueError("LAB_RUNTIME_STUDY_PURPOSE_REQUIRED")
        await self._run_once()
        if self._study_result is None:
            raise RuntimeError("LAB_RUNTIME_ORIGINAL_STUDY_RESULT_UNAVAILABLE")
        return self._study_result

    @property
    def study_result(self) -> StudyBacktestRun | None:
        return self._study_result

    async def close(self) -> FailedBacktestRun | None:
        """Drain/join the same retained work; cancellation cannot discard cleanup."""
        self._same_loop()
        with suppress(BaseException):  # Signal errors remain in the retained close result.
            self.cancel()
        closing = self._begin_close()
        await asyncio.shield(closing)
        return self._result

    @property
    def result(self) -> FailedBacktestRun | None:
        return self._result

    @property
    def error(self) -> LabBacktestRuntimeError | None:
        return self._error

    @property
    def release_ready(self) -> bool:
        return self._closing is not None and self._closing.done() and self._resources_released()


class LabBacktestRecoveryError(RuntimeError):
    """Original recovery result and independent callback/pool errors stay retained."""

    def __init__(
        self,
        result: FailedBacktestRun | None,
        causes: tuple[BaseException, ...],
        *,
        study_result: StudyBacktestRun | None = None,
    ) -> None:
        super().__init__("LAB_RECOVERY_OPERATION_OR_READER_CLEANUP_FAILED")
        self.result, self.causes, self.study_result = result, causes, study_result


class LabBacktestRecovery:
    """Observe saved lifecycle using this reader's original finite request budget.

    No Root owner, recipe descriptor or worker is created. Original diagnostics
    retain their execution deadlines and their identical-publication durability
    retry. A held original admission remains held after this reader has joined.
    """

    def __init__(
        self,
        diagnostics: FileLabDiagnostics,
        clock: Clock,
        *,
        batch_id: str,
        job_sha256: str,
        deadline_ns: int,
        make_operation: Callable[[], RetainedOperation[FailedBacktestRun | None]],
        task_kind: Literal["STUDY_MEASUREMENTS"] | None = None,
    ) -> None:
        self.diagnostics, self.clock = diagnostics, clock
        self.batch_id, self.job_sha256 = batch_id, job_sha256
        self._deadline_ns = deadline_ns
        self._make_operation = make_operation
        self.task_kind = task_kind
        self._loop = asyncio.get_running_loop()
        self._job: RetainedOperation[FailedBacktestRun | None] | None = None
        self._started = self._closed = False
        self._closing: asyncio.Task[None] | None = None
        self._result: FailedBacktestRun | None = None
        self._study_result: StudyBacktestRun | None = None
        self._observed = False
        self._operation_error: BaseException | None = None
        self._error: BaseException | None = None

    def _same_loop(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("LAB_RECOVERY_LOOP_CHANGED")

    def _operation(self) -> FailedBacktestRun | None:
        try:
            if self.task_kind == "STUDY_MEASUREMENTS":
                self._study_result = self.diagnostics.recover_study(
                    self.batch_id,
                    self.job_sha256,
                    checkpoint=lambda: _observation_checkpoint(self.clock, self.deadline_ns),
                )
            else:
                self._result = self.diagnostics.recover(self.batch_id, self.job_sha256)
        except BaseException as error:
            self._operation_error = error
            raise
        self._observed = True
        return self._result

    def _begin_close(self) -> asyncio.Task[None]:
        self._closed = True
        if self._closing is None:
            self._closing = asyncio.create_task(self._finish())
            self._closing.add_done_callback(_observe)
        return self._closing

    def _reader_joined(self) -> bool:
        return self._job is None or self._job.physical_reaped

    async def _finish(self) -> None:
        errors: list[BaseException] = []
        job = self._job
        if job is not None:
            try:
                await job.quiesce()
            except BaseException as error:  # noqa: BLE001 -- Drain failure cannot skip the actual pool join.
                errors.append(error)
            try:
                await job.reap()
            except BaseException as error:  # noqa: BLE001 -- Preserve independent physical reader cleanup failure.
                errors.append(error)
        if self._operation_error is not None and all(
            error is not self._operation_error for error in errors
        ):
            errors.insert(0, self._operation_error)
        if not self._reader_joined():
            errors.append(RuntimeError("LAB_RECOVERY_READER_CUSTODY_REMAINS_UNKNOWN"))
        if errors:
            self._error = (
                errors[0]
                if len(errors) == 1 and isinstance(errors[0], Exception)
                else LabBacktestRecoveryError(
                    self._result, tuple(errors), study_result=self._study_result
                )
            )
            raise self._error

    async def _run_once(self) -> None:
        """Read once; caller cancellation/timeout never cancels the native callback."""
        self._same_loop()
        if self._started or self._closed:
            raise RuntimeError("LAB_RECOVERY_ONE_INVOCATION_ONLY")
        self._started = True
        admitted = False
        try:
            self._job = self._make_operation()
            self._job.start(self._operation, deadline_ns=self.deadline_ns)
            admitted = True
            await self._job.collect(deadline_ns=self.deadline_ns)
        except BaseException as error:
            # Observer cancellation/timeout is not a failed completed recovery.
            # A native callback/start error remains distinct and blocks reuse.
            if (
                not admitted or (self._job is not None and self._job.last_error is not None)
            ) and self._operation_error is None:
                self._operation_error = error
            self._begin_close()
            if not isinstance(error, (Exception, asyncio.CancelledError)):
                raise LabBacktestRecoveryError(
                    self._result, (error,), study_result=self._study_result
                ) from error
            raise
        await self.close()

    async def run(self) -> FailedBacktestRun | None:
        if self.task_kind is not None:
            raise ValueError("LAB_RECOVERY_SELECTED_STUDY_REQUIRES_RUN_STUDY")
        await self._run_once()
        return self._result

    async def run_study(self) -> StudyBacktestRun | None:
        if self.task_kind != "STUDY_MEASUREMENTS":
            raise ValueError("LAB_RECOVERY_STUDY_PURPOSE_REQUIRED")
        await self._run_once()
        return self._study_result

    @property
    def study_result(self) -> StudyBacktestRun | None:
        return self._study_result

    async def close(self) -> FailedBacktestRun | None:
        """Drain/join this same reader; repeated observers cannot discard cleanup."""
        self._same_loop()
        await asyncio.shield(self._begin_close())
        return self._result

    @property
    def result(self) -> FailedBacktestRun | None:
        return self._result

    @property
    def error(self) -> BaseException | None:
        return self._error if self._error is not None else self._operation_error

    @property
    def deadline_ns(self) -> int:
        """This invocation's original caller read deadline, without renewal."""
        return self._deadline_ns

    @property
    def reader_released(self) -> bool:
        """Only this reader's physical join; never original-worker retirement proof."""
        return self._closing is not None and self._closing.done() and self._reader_joined()

    @property
    def release_ready(self) -> bool:
        """Original HELD or any failed recovery stays unavailable after reader join."""
        return self.reader_released and self._observed and self.error is None
