"""The bounded recorded-kernel worker, with actual observations and incomplete output.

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

from trader_domain.clock import Clock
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
from trader_lab.job import (
    RecordedExecution,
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


def run_worker(request: WorkerRequest, clock: Clock, cancelled: Callable[[], bool]) -> WorkerOutput:
    """Execute real sibling kernels and retain actual completed observations on every outcome."""
    observed: ObservedResources | None = None
    execution: RecordedExecution | None = None
    completed: tuple[KernelResult, ...] = ()
    recorded: RecordedPlanReplay | None = None
    finance: tuple[ReferenceFinanceSnapshot, ...] = ()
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
        value = decode_recorded_job(
            recipe,
            expected_sha256=request.recipe_sha256,
            expected_job=job,
            max_bytes=request.max_recipe_bytes,
            max_events=request.max_events,
            max_cases=request.max_cases,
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
            finance=value.finance,
            financial_boundary_limit=request.max_financial_boundaries,
        )
        phase = "EXECUTE"
        execution = execute_recorded_job(value, runner)
        completed, recorded = execution.replay.cases, execution.recorded
        finance = execution.replay.financial
        runner.checkpoint(completed, recorded)
    except RunnerCancelledError as error:
        status, completed, recorded = "CANCELLED", error.completed, error.recorded
        finance = error.finance
        error_type = type(error).__name__
    except RunnerDeadlineError as error:
        status, completed, recorded = "TIMED_OUT", error.completed, error.recorded
        finance = error.finance
        error_type = type(error).__name__
    except RunnerExecutionError as error:
        status, completed, recorded = "ERROR", error.completed, error.recorded
        finance = error.finance
        error_type = type(error.cause).__name__
    except Exception as error:  # noqa: BLE001 -- One process boundary; the real type remains visible.
        status, error_type = "ERROR", type(error).__name__
    return WorkerOutput(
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
        execution_wire=None
        if execution is None
        else recorded_wire(TypeAdapter(RecordedExecution), execution),
        completed_cases_wire=recorded_wire(TypeAdapter(tuple[KernelResult, ...]), completed),
        recorded_plans_wire=None
        if recorded is None
        else recorded_wire(TypeAdapter(RecordedPlanReplay), recorded),
        remaining_bindings=None if execution is None else execution.replay.remaining_bindings,
        error_type=error_type,
        finance_wire=None
        if not finance
        else recorded_wire(TypeAdapter(tuple[ReferenceFinanceSnapshot, ...]), finance),
    )
