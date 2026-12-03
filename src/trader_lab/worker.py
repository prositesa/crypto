"""The bounded recorded/generated worker, retaining actual observations and partial outputs.

The privileged launcher supplies already-open descriptors, identities, resource ceilings
and both original UTC/current-execution monotonic deadlines. This module does not create
that isolation, change UID, open a network connection or publish a finished backtest.
Descriptors are borrowed; the process entrypoint owns and closes its inherited descriptors.
"""

import fcntl
import hashlib
import os
import resource
import stat
from collections.abc import Callable

from pydantic import TypeAdapter

from trader_domain.canonical_json import loads_strict
from trader_domain.clock import Clock
from trader_domain.lab_input import GeneratedJobInput, decode_generated_job
from trader_domain.lab_spec import JobSpec
from trader_domain.lab_worker import (
    LimitName,
    ObservedLimit,
    ObservedResources,
    ResourceAdmission,
    WorkerOutput,
    WorkerPhase,
    WorkerRequest,
    WorkerStatus,
)
from trader_lab.finance import ReferenceFinanceSnapshot
from trader_lab.financial_bundle import GeneratedFinancialBundle
from trader_lab.generated_driver import (
    GeneratedAllocation,
    GeneratedDriverSnapshot,
    GeneratedExecution,
)
from trader_lab.generated_inputs import bind_generated_inputs
from trader_lab.generated_job import (
    configured_event_archive_root,
    decode_generated_finance,
    execute_generated_job,
)
from trader_lab.job import (
    RecordedExecution,
    ValidatedRecordedJob,
    decode_recorded_job,
    execute_recorded_job,
    recorded_wire,
)
from trader_lab.runner import (
    BacktestRunner,
    KernelResult,
    RecordedPlanReplay,
    RunnerCancelledError,
    RunnerDeadlineError,
    RunnerExecutionError,
)
from trader_lab.study_worker import run_study_worker

_READ_CHUNK_BYTES = 64 * 1024
_LIMITS: tuple[tuple[LimitName, int], ...] = (
    ("AS", resource.RLIMIT_AS),
    ("CPU", resource.RLIMIT_CPU),
    ("NOFILE", resource.RLIMIT_NOFILE),
    ("FSIZE", resource.RLIMIT_FSIZE),
    ("NPROC", resource.RLIMIT_NPROC),
    ("CORE", resource.RLIMIT_CORE),
)

__all__ = (
    "ObservedLimit",
    "ObservedResources",
    "ResourceAdmission",
    "WorkerOutput",
    "WorkerPhase",
    "WorkerRequest",
    "WorkerStatus",
    "observe_resources",
    "run_worker",
)


def observe_resources() -> ObservedResources:
    """Read this process; same-UID unit tests do not establish physical isolation."""
    return ObservedResources(
        uid=os.getuid(),
        euid=os.geteuid(),
        gid=os.getgid(),
        egid=os.getegid(),
        limits=tuple(
            ObservedLimit(name=name, soft=soft, hard=hard)
            for name, kind in _LIMITS
            for soft, hard in (resource.getrlimit(kind),)
        ),
    )


def _checkpoint(request: WorkerRequest, clock: Clock, cancelled: Callable[[], bool]) -> None:
    if cancelled():
        raise RunnerCancelledError(())
    if (
        clock.now_utc_ns() >= request.deadline_utc_ns
        or clock.monotonic_ns() >= request.deadline_mono_ns
    ):
        raise RunnerDeadlineError(())


def _read_input(descriptor: int, max_bytes: int, checkpoint: Callable[[], None]) -> bytes:
    checkpoint()
    observed = os.fstat(descriptor)
    flags = fcntl.fcntl(descriptor, fcntl.F_GETFL)
    if not stat.S_ISREG(observed.st_mode) or flags & os.O_ACCMODE != os.O_RDONLY:
        raise ValueError("worker input must be an actual regular read-only descriptor")
    if observed.st_size > max_bytes or os.lseek(descriptor, 0, os.SEEK_CUR) != 0:
        raise ValueError("worker input exceeds its allocation or is not at its admitted beginning")
    data = bytearray()
    while True:
        checkpoint()
        chunk = os.read(descriptor, min(_READ_CHUNK_BYTES, max_bytes - len(data) + 1))
        if not chunk:
            break
        data.extend(chunk)
        if len(data) > max_bytes:
            raise ValueError("worker input grew beyond its admitted allocation")
    checkpoint()
    if len(data) != observed.st_size or os.fstat(descriptor).st_size != observed.st_size:
        raise ValueError("worker input changed size during the bounded read")
    return bytes(data)


def _read_job(request: WorkerRequest, checkpoint: Callable[[], None]) -> JobSpec:
    data = _read_input(request.job_fd, request.max_job_bytes, checkpoint)
    if hashlib.sha256(data).hexdigest() != request.job_sha256:
        raise ValueError("job bytes differ from the independently admitted job hash")
    job = JobSpec.from_bytes(data)
    if job.canonical_bytes() != data:
        raise ValueError("job descriptor contains exact canonical JobSpec bytes")
    return job


def _decode_job_input(
    recipe: bytes, job: JobSpec, request: WorkerRequest
) -> ValidatedRecordedJob | GeneratedJobInput:
    if hashlib.sha256(recipe).hexdigest() != request.recipe_sha256:
        raise ValueError("recipe bytes differ from the independently admitted input hash")
    body = loads_strict(recipe)
    kind = body.get("format") if isinstance(body, dict) else None
    generated = kind == "P12_GENERATED_V1"
    del body, kind
    if generated:
        return decode_generated_job(
            recipe,
            expected_sha256=request.recipe_sha256,
            expected_job=job,
            max_bytes=request.max_recipe_bytes,
        )
    return decode_recorded_job(
        recipe,
        expected_sha256=request.recipe_sha256,
        expected_job=job,
        max_bytes=request.max_recipe_bytes,
        max_events=request.max_events,
        max_cases=request.max_cases,
    )


def _generated_allocation(packet: GeneratedJobInput, request: WorkerRequest) -> GeneratedAllocation:
    if (
        not packet.archive_max_line_bytes
        <= packet.archive_max_file_bytes
        <= packet.archive_cache_bytes
        <= request.resources.address_space_bytes
        or request.max_financial_boundaries is None
    ):
        raise ValueError("generated archive and financial allocations require original admission")
    return GeneratedAllocation(
        max_events=request.max_events,
        max_projections=packet.max_projections,
        max_plans=packet.max_plans,
        max_rule_observations=packet.max_rule_observations,
        max_setups=packet.max_setups,
        max_cases=request.max_cases,
    )


def _execution_wire(execution: RecordedExecution | GeneratedExecution | None) -> str | None:
    if execution is None:
        return None
    if isinstance(execution, RecordedExecution):
        return recorded_wire(TypeAdapter(RecordedExecution), execution)
    return recorded_wire(TypeAdapter(GeneratedExecution), execution)


def _execute_input(
    value: ValidatedRecordedJob | GeneratedJobInput, runner: BacktestRunner, request: WorkerRequest
) -> RecordedExecution | GeneratedExecution:
    if not isinstance(value, GeneratedJobInput):
        return execute_recorded_job(value, runner)
    allocation = _generated_allocation(value, request)
    bindings = bind_generated_inputs(value, runner, checkpoint=runner.checkpoint)
    return execute_generated_job(
        value,
        runner,
        bindings,
        archive_root=configured_event_archive_root(),
        allocation=allocation,
        archive_max_file_bytes=value.archive_max_file_bytes,
        archive_max_line_bytes=value.archive_max_line_bytes,
    )


def financial_worker_output(
    output: WorkerOutput,
    packet: GeneratedJobInput,
    runner: BacktestRunner,
    finance: tuple[ReferenceFinanceSnapshot, ...],
    *,
    max_bytes: int,
) -> WorkerOutput:
    """Keep the fixed real diagnostics and admit each financial prefix as a whole JSONL output."""
    financial = GeneratedFinancialBundle(
        packet, envelope=output, max_bytes=max_bytes, checkpoint=runner.checkpoint
    )
    try:
        financial.build(finance)
    except (RunnerCancelledError, RunnerDeadlineError) as error:
        output = output.model_copy(
            update={
                "status": "CANCELLED" if isinstance(error, RunnerCancelledError) else "TIMED_OUT",
                "error_type": type(error).__name__,
            }
        )
    except Exception as error:  # noqa: BLE001 -- Actual output boundary; keep original diagnostic fields.
        output = output.model_copy(update={"status": "ERROR", "error_type": type(error).__name__})
    return financial.output(output)


def run_worker(request: WorkerRequest, clock: Clock, cancelled: Callable[[], bool]) -> WorkerOutput:
    """Execute real sibling kernels and retain actual completed observations on every outcome."""
    if request.task_kind == "STUDY_MEASUREMENTS":
        return run_study_worker(
            request,
            clock,
            observe=observe_resources,
            read_input=_read_input,
            processing_check=lambda: _checkpoint(request, clock, cancelled),
        )
    observed: ObservedResources | None = None
    execution: RecordedExecution | GeneratedExecution | None = None
    completed: tuple[KernelResult, ...] = ()
    recorded: RecordedPlanReplay | None = None
    finance: tuple[ReferenceFinanceSnapshot, ...] = ()
    generated: GeneratedDriverSnapshot | None = None
    value: ValidatedRecordedJob | GeneratedJobInput | None = None
    runner: BacktestRunner | None = None
    job_verified = recipe_verified = False
    status: WorkerStatus = "INCOMPLETE"
    phase: WorkerPhase = "OBSERVE"
    error_type: str | None = None
    try:
        observed = observe_resources()
        request.resources.require_observed(observed)
        _checkpoint(request, clock, cancelled)
        phase = "READ_JOB"
        job = _read_job(request, lambda: _checkpoint(request, clock, cancelled))
        job_verified = True
        phase = "READ_RECIPE"
        recipe = _read_input(
            request.recipe_fd,
            request.max_recipe_bytes,
            lambda: _checkpoint(request, clock, cancelled),
        )
        phase = "DECODE"
        value = _decode_job_input(recipe, job, request)
        finance_input = (
            decode_generated_finance(value)
            if isinstance(value, GeneratedJobInput)
            else value.finance
        )
        recipe_verified = True
        runner = BacktestRunner(
            job,
            request.mode,
            clock,
            bar_capacity=request.bar_capacity,
            reference_risk_fraction=request.reference_risk_fraction,
            deadline_mono_ns=request.deadline_mono_ns,
            deadline_utc_ns=request.deadline_utc_ns,
            cancelled=cancelled,
            finance=finance_input,
            financial_boundary_limit=request.max_financial_boundaries,
        )
        phase = "EXECUTE"
        execution = _execute_input(value, runner, request)
        if isinstance(execution, GeneratedExecution):
            generated = execution.generated
        else:
            recorded = execution.recorded
        completed = execution.replay.cases
        finance = execution.replay.financial
        runner.checkpoint(completed, recorded)
    except (RunnerCancelledError, RunnerDeadlineError, RunnerExecutionError) as error:
        status = (
            "CANCELLED"
            if isinstance(error, RunnerCancelledError)
            else "TIMED_OUT"
            if isinstance(error, RunnerDeadlineError)
            else "ERROR"
        )
        completed, recorded, finance = error.completed, error.recorded, error.finance
        if isinstance(error.generated, GeneratedDriverSnapshot):
            generated = error.generated
        error_type = type(
            error.cause if isinstance(error, RunnerExecutionError) else error
        ).__name__
    except Exception as error:  # noqa: BLE001 -- One process boundary; the real type remains visible.
        status, error_type = "ERROR", type(error).__name__
        if runner is not None and runner.finance is not None:
            finance = runner.finance.snapshots()
    output = WorkerOutput(
        job_sha256=request.job_sha256,
        recipe_sha256=request.recipe_sha256,
        deadline_utc_ns=request.deadline_utc_ns,
        deadline_mono_ns=request.deadline_mono_ns,
        delivery_deadline_mono_ns=request.delivery_deadline_mono_ns,
        status=status,
        phase=phase,
        job_verified=job_verified,
        recipe_verified=recipe_verified,
        resources=observed,
        execution_wire=_execution_wire(execution),
        completed_cases_wire=recorded_wire(TypeAdapter(tuple[KernelResult, ...]), completed),
        recorded_plans_wire=None
        if recorded is None
        else recorded_wire(TypeAdapter(RecordedPlanReplay), recorded),
        remaining_bindings=None if execution is None else execution.replay.remaining_bindings,
        error_type=error_type,
        finance_wire=None
        if not finance
        else recorded_wire(TypeAdapter(tuple[ReferenceFinanceSnapshot, ...]), finance),
        generated_wire=None
        if generated is None
        else recorded_wire(TypeAdapter(GeneratedDriverSnapshot), generated),
    )
    if (
        output.status == "INCOMPLETE"
        and isinstance(value, GeneratedJobInput)
        and runner is not None
    ):
        return financial_worker_output(
            output, value, runner, finance, max_bytes=request.max_output_bytes
        )
    return output
