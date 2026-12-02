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
from typing import Annotated, Literal, Self

from pydantic import Field, StrictInt, TypeAdapter, model_validator

from trader_domain.clock import Clock
from trader_domain.lab_spec import JobSpec
from trader_domain.lab_vocab import INT64_MAX, LabModel, Nanoseconds, RawDecimal, Ref
from trader_domain.risk_records import Sha256Hex
from trader_lab.job import (
    RecordedExecution,
    decode_recorded_job,
    execute_recorded_job,
    recorded_wire,
)
from trader_lab.runner import (
    BacktestMode,
    BacktestRunner,
    KernelResult,
    RecordedPlanReplay,
    RunnerBinding,
    RunnerCancelledError,
    RunnerDeadlineError,
    RunnerExecutionError,
)

PositiveBound = Annotated[StrictInt, Field(gt=0, le=INT64_MAX)]
Descriptor = Annotated[StrictInt, Field(ge=0, le=INT64_MAX)]
NativeLimit = Annotated[StrictInt, Field(ge=-1)]
LimitName = Literal["AS", "CPU", "NOFILE", "FSIZE", "NPROC", "CORE"]
WorkerStatus = Literal["INCOMPLETE", "TIMED_OUT", "CANCELLED", "ERROR"]
WorkerPhase = Literal["OBSERVE", "READ_JOB", "READ_RECIPE", "DECODE", "EXECUTE"]
_READ_CHUNK_BYTES = 64 * 1024
_DESCRIPTOR_COUNT = 3
_LIMITS: tuple[tuple[LimitName, int], ...] = (
    ("AS", resource.RLIMIT_AS),
    ("CPU", resource.RLIMIT_CPU),
    ("NOFILE", resource.RLIMIT_NOFILE),
    ("FSIZE", resource.RLIMIT_FSIZE),
    ("NPROC", resource.RLIMIT_NPROC),
    ("CORE", resource.RLIMIT_CORE),
)


class ObservedLimit(LabModel):
    name: LimitName
    soft: NativeLimit
    hard: NativeLimit


class ObservedResources(LabModel):
    """Actual process facts, without a claim about network/mount/seccomp isolation."""

    uid: Descriptor
    euid: Descriptor
    gid: Descriptor
    egid: Descriptor
    limits: tuple[ObservedLimit, ...]


class ResourceAdmission(LabModel):
    uid: PositiveBound
    gid: PositiveBound
    address_space_bytes: PositiveBound
    cpu_seconds: PositiveBound
    open_files: PositiveBound
    file_size_bytes: Nanoseconds
    processes: PositiveBound

    def require_observed(self, observed: ObservedResources) -> None:
        if (observed.uid, observed.euid, observed.gid, observed.egid) != (
            self.uid,
            self.uid,
            self.gid,
            self.gid,
        ):
            raise ValueError(
                "worker real/effective uid/gid differ from the launcher's admitted identity"
            )
        ceilings = (
            self.address_space_bytes,
            self.cpu_seconds,
            self.open_files,
            self.file_size_bytes,
            self.processes,
            0,
        )
        if tuple(item.name for item in observed.limits) != tuple(name for name, _ in _LIMITS):
            raise ValueError("worker observation lacks the actual required resource limits")
        for actual, ceiling in zip(observed.limits, ceilings, strict=True):
            if not 0 <= actual.soft <= actual.hard <= ceiling:
                raise ValueError(
                    "worker resource limit is unlimited or exceeds its admitted ceiling"
                )


class WorkerRequest(LabModel):
    job_fd: Descriptor
    recipe_fd: Descriptor
    output_fd: Descriptor
    job_sha256: Sha256Hex
    recipe_sha256: Sha256Hex
    deadline_utc_ns: Nanoseconds
    deadline_mono_ns: Nanoseconds
    delivery_deadline_mono_ns: Nanoseconds
    max_job_bytes: PositiveBound
    max_recipe_bytes: PositiveBound
    max_output_bytes: PositiveBound
    max_events: Nanoseconds
    max_cases: Nanoseconds
    bar_capacity: PositiveBound
    mode: BacktestMode
    reference_risk_fraction: RawDecimal | None
    resources: ResourceAdmission

    @model_validator(mode="after")
    def _descriptors_and_deadlines(self) -> Self:
        if len({self.job_fd, self.recipe_fd, self.output_fd}) != _DESCRIPTOR_COUNT:
            raise ValueError("worker job, recipe and output descriptors are distinct")
        if self.delivery_deadline_mono_ns < self.deadline_mono_ns:
            raise ValueError("delivery has its own admitted absolute deadline after processing")
        return self


class WorkerOutput(LabModel):
    """Diagnostic kernel evidence; this is not an eligible strategy-result bundle."""

    format: Literal["P12_WORKER_V1"] = "P12_WORKER_V1"
    job_sha256: Sha256Hex
    recipe_sha256: Sha256Hex
    deadline_utc_ns: Nanoseconds
    deadline_mono_ns: Nanoseconds
    delivery_deadline_mono_ns: Nanoseconds
    status: WorkerStatus
    phase: WorkerPhase
    job_verified: bool
    recipe_verified: bool
    resources: ObservedResources | None
    execution_wire: str | None
    completed_cases_wire: str
    recorded_plans_wire: str | None
    remaining_bindings: tuple[RunnerBinding, ...] | None
    error_type: Ref | None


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
        )
        phase = "EXECUTE"
        execution = execute_recorded_job(value, runner)
        completed, recorded = execution.replay.cases, execution.recorded
        runner.checkpoint(completed, recorded)
    except RunnerCancelledError as error:
        status, completed, recorded = "CANCELLED", error.completed, error.recorded
        error_type = type(error).__name__
    except RunnerDeadlineError as error:
        status, completed, recorded = "TIMED_OUT", error.completed, error.recorded
        error_type = type(error).__name__
    except RunnerExecutionError as error:
        status, completed, recorded = "ERROR", error.completed, error.recorded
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
    )
