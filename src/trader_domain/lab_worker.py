"""Shared recorded-worker transport data, without process, storage or sandbox authority."""

from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import Field, StrictInt, StrictStr, model_validator

from trader_domain.lab_vocab import INT64_MAX, LabModel, Nanoseconds, RawDecimal, Ref
from trader_domain.risk_records import Sha256Hex


class BacktestMode(StrEnum):
    REFERENCE = "R"
    BOOK = "B"


class RunnerBinding(StrEnum):
    """Actual integration facts the kernel shell does not manufacture."""

    PLAN_TO_INTENT = "P10_INTENT_OF_PLAN"
    REPLAY_STATISTICS = "REPLAY_TO_RISK_STATISTICS"
    FINANCIAL_UPDATES = "FILL_TO_EPHEMERAL_FINANCIAL_STATE"
    BOOK_RANKING = "P10_BOOK_RANKING"
    FULL_FM2 = "FULL_ENTRY_PROTECTION_AND_FINANCIAL_MATCHER"


PositiveBound = Annotated[StrictInt, Field(gt=0, le=INT64_MAX)]
Descriptor = Annotated[StrictInt, Field(ge=0, le=INT64_MAX)]
NativeLimit = Annotated[StrictInt, Field(ge=-1)]
LimitName = Literal["AS", "CPU", "NOFILE", "FSIZE", "NPROC", "CORE"]
WorkerStatus = Literal["INCOMPLETE", "TIMED_OUT", "CANCELLED", "ERROR", "MEASURED"]
WorkerPhase = Literal["OBSERVE", "READ_JOB", "READ_RECIPE", "DECODE", "EXECUTE"]
LIMIT_NAMES: tuple[LimitName, ...] = ("AS", "CPU", "NOFILE", "FSIZE", "NPROC", "CORE")
_DESCRIPTOR_COUNT = 3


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
        if tuple(item.name for item in observed.limits) != LIMIT_NAMES:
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
    max_financial_boundaries: PositiveBound | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    task_kind: Literal["STUDY_MEASUREMENTS"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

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
    finance_wire: StrictStr | None = Field(default=None, exclude_if=lambda value: value is None)
    generated_wire: StrictStr | None = Field(default=None, exclude_if=lambda value: value is None)
    financial_bundle_wire: StrictStr | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    task_kind: Literal["STUDY_MEASUREMENTS"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    study_measurements_wire: StrictStr | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    study_unpublished_sha256: Sha256Hex | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    study_unpublished_bytes: PositiveBound | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def _study_purpose(self) -> Self:
        unpublished = self.study_unpublished_sha256 is not None
        if unpublished != (self.study_unpublished_bytes is not None):
            raise ValueError(
                "unpublished study DATA requires its actual size and content reference"
            )
        if self.task_kind is None:
            if self.study_measurements_wire is not None or unpublished or self.status == "MEASURED":
                raise ValueError("study DATA requires the selected study task")
            return self
        if (
            any(
                value is not None
                for value in (
                    self.execution_wire,
                    self.recorded_plans_wire,
                    self.remaining_bindings,
                    self.finance_wire,
                    self.generated_wire,
                    self.financial_bundle_wire,
                )
            )
            or self.completed_cases_wire != "[]"
        ):
            raise ValueError("study measurement output does not carry a trial result")
        if self.status == "MEASURED" and (
            self.study_measurements_wire is None
            or unpublished
            or self.error_type is not None
            or not self.job_verified
            or not self.recipe_verified
            or self.phase != "EXECUTE"
        ):
            raise ValueError("measured study DATA requires its complete bound delivery")
        return self
