"""Core's bounded BACKTEST descriptor consumer for the existing RootIPC owner.

The supervisor owns launch/UID/limits, signalling and actual reap acknowledgements.
This module prepares sealed registered inputs and consumes the received read pipes.
EOF and worker resource reports never stand in for the supervisor's terminal proof.
The frozen BACKTEST RootIPC exchange is bound by its existing owner, not invented here.
"""

from __future__ import annotations

import fcntl
import hashlib
import os
import selectors
import stat
import threading
from asyncio import CancelledError
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal, Protocol, Self

from pydantic import Field, model_validator

from trader.learn.lab.spool import _private_directory, _publish, _read_at
from trader_domain.clock import NS_PER_S
from trader_domain.lab_ledger import FailedTrial
from trader_domain.lab_spec import JobSpec  # noqa: TC001 -- AdmissionRequest resolves it at runtime.
from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.lab_worker import Descriptor, PositiveBound, WorkerOutput, WorkerRequest
from trader_domain.risk_records import Sha256Hex  # noqa: TC001 -- LabModel resolves this field at runtime.

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.learn.lab.spool import FileLabSpool
    from trader_domain.clock import Clock

_READ_BYTES = 64 * 1024
_DIGEST_LENGTH = 64
_RECIPE_SEALS = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL


class AdmittedRecipe(LabModel):
    descriptor: Descriptor
    sha256: Sha256Hex


@dataclass(frozen=True, slots=True)
class RegisteredJobInputs:
    job: JobSpec
    job_fd: int
    recipe: AdmittedRecipe
    deadline_utc_ns: int


@dataclass(frozen=True, slots=True)
class PipeCapture:
    output: WorkerOutput | None
    output_bound: bool
    stdout_prefix: bytes
    stderr_prefix: bytes
    stdout_bytes: int
    stderr_bytes: int
    stream_eof: tuple[tuple[str, bool], ...]
    retirement_reason: str | None
    errors: tuple[str, ...]


class ModelOpened(LabModel):
    """Core projection of the existing owner's actual opened lifecycle fields."""

    generation: PositiveBound
    worker_pid: PositiveBound
    worker_uid: PositiveBound
    model: Ref
    runtime_sha256: Sha256Hex


class ModelStarted(LabModel):
    """A real Root-owned birth; the requested identity is not yet an observed worker UID."""

    generation: PositiveBound
    worker_pid: PositiveBound
    requested_uid: PositiveBound
    worker_uid: None = None
    workload: Literal["BACKTEST_JOB"] = "BACKTEST_JOB"
    input_verification: Literal["WORKER_PENDING"] = "WORKER_PENDING"


class ModelRetired(LabModel):
    op: Literal["retired"] = "retired"
    generation: PositiveBound
    worker_pid: PositiveBound | None
    complete: Literal[True]


@dataclass(frozen=True, slots=True)
class OpenedBacktest:
    identity: ModelOpened | ModelStarted
    consumer: WorkerPipeConsumer


class OfficialBacktestOwner(Protocol):
    """Core-side port to the one ModelChannel owner; this defines no new wire RPC.

    The frozen BACKTEST adapter supplies the actual descriptors and peer checks.
    retire queues the original operation; event returns its actual terminal ACK.
    Control and data remain selectable together, so a full output pipe cannot block ACKs.
    """

    def open(
        self,
        inputs: RegisteredJobInputs,
        *,
        deadline_ns: int,
        delivery_deadline_ns: int,
        cleanup_deadline_ns: int,
    ) -> OpenedBacktest: ...

    def retire(self, *, generation: int, worker_pid: int, deadline_ns: int) -> None: ...

    def fileno(self) -> int: ...

    def events(self) -> int: ...

    def event(self, mask: int) -> ModelRetired | None: ...

    def close(self) -> ModelRetired | None: ...


class RuntimeBacktestOwner(OfficialBacktestOwner, Protocol):
    """Original transport port plus the runtime's actual local cleanup observation."""

    @property
    def disposal_ready(self) -> bool: ...


@dataclass(frozen=True, slots=True)
class BacktestDeadlines:
    deadline_ns: int
    delivery_deadline_ns: int
    cleanup_deadline_ns: int

    def __post_init__(self) -> None:
        if (
            any(
                type(value) is not int or value <= 0
                for value in (self.deadline_ns, self.delivery_deadline_ns, self.cleanup_deadline_ns)
            )
            or not self.deadline_ns <= self.delivery_deadline_ns <= self.cleanup_deadline_ns
        ):
            raise ValueError(
                "original processing/delivery/cleanup deadlines are ordered absolute integers"
            )


class AdmissionRequest(LabModel):
    """Durable intent before the original owner call; it does not attest a spawn or reap."""

    status: Literal["ADMISSION_REQUESTED"] = "ADMISSION_REQUESTED"
    batch_id: Sha256Hex
    job: JobSpec
    recipe_sha256: Sha256Hex
    deadline_utc_ns: Nanoseconds
    deadline_ns: Nanoseconds
    delivery_deadline_ns: Nanoseconds
    cleanup_deadline_ns: Nanoseconds

    @model_validator(mode="after")
    def _original_bounds(self) -> Self:
        BacktestDeadlines(self.deadline_ns, self.delivery_deadline_ns, self.cleanup_deadline_ns)
        return self


class CapturedPayload(LabModel):
    output: WorkerOutput | None
    output_bound: bool
    stdout_hex: str
    stderr_hex: str
    stdout_bytes: Nanoseconds
    stderr_bytes: Nanoseconds
    stream_eof: tuple[tuple[Literal["stdout", "stderr"], bool], ...]
    retirement_reason: Ref | None
    errors: tuple[Ref, ...]

    @classmethod
    def from_capture(cls, capture: PipeCapture) -> Self:
        return cls.model_validate(
            {
                "output": capture.output,
                "output_bound": capture.output_bound,
                "stdout_hex": capture.stdout_prefix.hex(),
                "stderr_hex": capture.stderr_prefix.hex(),
                "stdout_bytes": capture.stdout_bytes,
                "stderr_bytes": capture.stderr_bytes,
                "stream_eof": capture.stream_eof,
                "retirement_reason": capture.retirement_reason,
                "errors": capture.errors,
            }
        )

    def capture(self) -> PipeCapture:
        return PipeCapture(
            self.output,
            self.output_bound,
            bytes.fromhex(self.stdout_hex),
            bytes.fromhex(self.stderr_hex),
            self.stdout_bytes,
            self.stderr_bytes,
            self.stream_eof,
            self.retirement_reason,
            self.errors,
        )


ArtifactStage = Literal["BEFORE_RETIRE", "CLEANUP_RESULT"]
DiagnosticStage = Literal["ADMISSION_REQUESTED", "BEFORE_RETIRE", "CLEANUP_RESULT"]


class DiagnosticArtifact(LabModel):
    """Immutable process evidence, with no financial calculation or successful trial delivery."""

    batch_id: Sha256Hex
    failure: FailedTrial
    recipe_sha256: Sha256Hex
    deadline_utc_ns: Nanoseconds
    deadline_ns: Nanoseconds
    delivery_deadline_ns: Nanoseconds
    cleanup_deadline_ns: Nanoseconds
    stage: ArtifactStage
    before_sha256: Sha256Hex | None
    partial: Literal[True] = True
    status: Literal["INCOMPLETE", "CANCELLED", "TIMED_OUT", "ERROR", "MEASURED", "NO_OUTPUT"]
    admission_attempted: bool
    opened: ModelOpened | ModelStarted | None
    retired: ModelRetired | None
    cleanup_complete: bool
    pipe_disposal_confirmed: bool = Field(default=False, exclude_if=lambda value: value is False)
    error_types: tuple[Ref, ...]
    payload: CapturedPayload
    payload_sha256: Sha256Hex

    @model_validator(mode="after")
    def _actual_payload(self) -> Self:
        if self.payload.digest() != self.payload_sha256:
            raise ValueError("diagnostic payload differs from its actual captured digest")
        status = "NO_OUTPUT" if self.payload.output is None else self.payload.output.status
        if self.status != status:
            raise ValueError("diagnostic status is its actual worker status or missing output")
        self.payload.capture()  # Check the bounded persisted byte encoding too.
        complete = self.retired is not None and (
            self.pipe_disposal_confirmed
            or (bool(self.payload.stream_eof) and all(eof for _, eof in self.payload.stream_eof))
        )
        if self.cleanup_complete and not complete:
            raise ValueError("cleanup completion requires the original owner's ACK and actual EOF")
        if self.stage == "CLEANUP_RESULT" and self.before_sha256 is None:
            raise ValueError("cleanup evidence binds its original admission/failure artifact")
        if self.stage == "BEFORE_RETIRE" and (
            self.retired is not None or self.before_sha256 is not None
        ):
            raise ValueError("before-retire evidence cannot claim an owner ACK")
        if (
            self.retired is not None
            and self.opened is not None
            and (
                self.retired.generation != self.opened.generation
                or self.retired.worker_pid != self.opened.worker_pid
            )
        ):
            raise ValueError("retirement ACK refers to this exact opened generation/PID")
        return self


class FileLabDiagnostics:
    """Three bounded immutable lifecycle slots per job; no alternate outcome ledger."""

    def __init__(self, directory: Path, *, max_bytes: int) -> None:
        if not directory.is_absolute() or ".." in directory.parts:
            raise ValueError("diagnostic directory is an explicit absolute Core-private path")
        if type(max_bytes) is not int or max_bytes <= 0:
            raise ValueError("diagnostics use an explicit original byte allocation")
        self.directory, self.max_bytes = directory, max_bytes

    @contextmanager
    def _directory(self) -> Iterator[int]:
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        descriptor = os.open(self.directory.anchor, flags)
        try:
            for part in self.directory.parts[1:]:
                prior = descriptor
                descriptor = os.open(part, flags, dir_fd=prior)
                os.close(prior)
            _private_directory(descriptor)
            yield descriptor
        finally:
            os.close(descriptor)

    @staticmethod
    def _name(batch_id: str, job_sha256: str, stage: DiagnosticStage) -> str:
        for digest in (batch_id, job_sha256):
            if len(digest) != _DIGEST_LENGTH or any(
                character not in "0123456789abcdef" for character in digest
            ):
                raise ValueError("diagnostic identity is an actual batch/job digest")
        if stage not in ("ADMISSION_REQUESTED", "BEFORE_RETIRE", "CLEANUP_RESULT"):
            raise ValueError("diagnostics have only their three immutable lifecycle slots")
        return batch_id + "-" + job_sha256 + "." + stage.lower()

    def claim_admission(self, request: AdmissionRequest) -> bool:
        """Only the invocation that atomically publishes and fsyncs may call the owner."""
        data = request.canonical_bytes()
        if len(data) > self.max_bytes:
            raise ValueError("admission request exceeds its original allocation")
        name = self._name(request.batch_id, request.job.digest(), "ADMISSION_REQUESTED")
        with self._directory() as directory:
            return _claim_admission(directory, name, data)

    def read_admission(self, batch_id: str, job_sha256: str) -> AdmissionRequest | None:
        name = self._name(batch_id, job_sha256, "ADMISSION_REQUESTED")
        with self._directory() as directory:
            try:
                data = _read_at(directory, name, self.max_bytes)
            except FileNotFoundError:
                return None
        result = AdmissionRequest.from_bytes(data)
        if (
            result.canonical_bytes() != data
            or result.batch_id != batch_id
            or result.job.digest() != job_sha256
        ):
            raise ValueError("admission request differs from its registered lifecycle slot")
        return result

    def publish(self, artifact: DiagnosticArtifact) -> None:
        data = artifact.canonical_bytes()
        if len(data) > self.max_bytes:
            raise ValueError("diagnostic artifact exceeds its original allocation")
        name = self._name(artifact.batch_id, artifact.failure.job.digest(), artifact.stage)
        with self._directory() as directory:
            _publish(directory, name, data, self.max_bytes)

    def read(
        self, batch_id: str, job_sha256: str, stage: ArtifactStage
    ) -> DiagnosticArtifact | None:
        name = self._name(batch_id, job_sha256, stage)
        with self._directory() as directory:
            try:
                data = _read_at(directory, name, self.max_bytes)
            except FileNotFoundError:
                return None
        result = DiagnosticArtifact.from_bytes(data)
        if (
            result.canonical_bytes() != data
            or result.batch_id != batch_id
            or result.failure.job.digest() != job_sha256
            or result.stage != stage
        ):
            raise ValueError(
                "diagnostic artifact differs from its actual registered lifecycle slot"
            )
        return result

    def recover(self, batch_id: str, job_sha256: str) -> FailedBacktestRun | None:
        """Read existing process evidence; a missing owner ACK remains explicitly missing."""
        before = self.read(batch_id, job_sha256, "BEFORE_RETIRE")
        after = self.read(batch_id, job_sha256, "CLEANUP_RESULT")
        # Admission is published first. Reading it last also covers a concurrent
        # first publisher whose BEFORE appeared while these records were read.
        admission = self.read_admission(batch_id, job_sha256)
        if admission is not None:
            for artifact in (before, after):
                if artifact is not None:
                    _require_admission(admission, artifact)
        if before is None:
            if admission is not None or after is not None:
                raise LabAdmissionHeldError(admission, before, after)
            return None
        self.publish(before)  # Retry any previously failed directory durability barrier.
        if after is not None:
            if after.before_sha256 != before.digest() or any(
                getattr(after, field) != getattr(before, field)
                for field in (
                    "failure",
                    "recipe_sha256",
                    "deadline_utc_ns",
                    "deadline_ns",
                    "delivery_deadline_ns",
                    "cleanup_deadline_ns",
                    "admission_attempted",
                )
            ):
                raise ValueError("cleanup evidence must bind its original admission and failure")
            if before.opened != after.opened and not (
                before.opened is None
                and before.admission_attempted
                and isinstance(after.opened, ModelStarted)
                and after.retired is not None
            ):
                raise ValueError("cleanup birth must be a received original-owner identity")
            self.publish(after)
        no_admission = not before.admission_attempted and before.opened is None
        if not no_admission and (after is None or not after.cleanup_complete):
            raise LabAdmissionHeldError(admission, before, after)
        latest = before if after is None else after
        return FailedBacktestRun(
            failure=before.failure,
            before=before,
            before_durable=True,
            failure_durable=False,
            after=after,
            capture=latest.payload.capture(),
            retired=latest.retired,
            recovered=True,
        )


def _claim_admission(directory: int, name: str, data: bytes) -> bool:
    # _publish intentionally permits identical retries. Admission instead needs exactly
    # one linking winner even for identical concurrent callers; no lock spans I/O.
    descriptor = os.open(
        ".", os.O_RDWR | os.O_TMPFILE | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=directory
    )
    try:
        os.fchmod(descriptor, 0o600)
        view, offset = memoryview(data), 0
        while offset < len(view):
            size = os.write(descriptor, view[offset:])
            if size <= 0:
                raise OSError("LAB_ADMISSION_WRITE_STALLED")
            offset += size
        os.fsync(descriptor)
        try:
            os.link(f"/proc/self/fd/{descriptor}", name, dst_dir_fd=directory, follow_symlinks=True)
        except FileExistsError:
            return False
        os.fsync(directory)
        return True
    finally:
        os.close(descriptor)


class LabAdmissionHeldError(RuntimeError):
    """An interrupted original request is held; only actual owner evidence can prove retirement."""

    status: Literal["HELD"] = "HELD"

    def __init__(
        self,
        admission: AdmissionRequest | None,
        before: DiagnosticArtifact | None,
        cleanup: DiagnosticArtifact | None,
    ) -> None:
        super().__init__("LAB_ADMISSION_INTERRUPTED_HELD")
        self.admission, self.before, self.cleanup = admission, before, cleanup
        self.retired = None if cleanup is None else cleanup.retired


def _require_admission(request: AdmissionRequest, artifact: DiagnosticArtifact) -> None:
    if request.job != artifact.failure.job or any(
        getattr(request, field) != getattr(artifact, field)
        for field in (
            "batch_id",
            "recipe_sha256",
            "deadline_utc_ns",
            "deadline_ns",
            "delivery_deadline_ns",
            "cleanup_deadline_ns",
        )
    ):
        raise ValueError("diagnostic differs from its actual original admission request")


@dataclass(frozen=True, slots=True)
class FailedBacktestRun:
    failure: FailedTrial
    before: DiagnosticArtifact
    before_durable: bool
    failure_durable: bool
    after: DiagnosticArtifact | None
    capture: PipeCapture
    retired: ModelRetired | None
    recovered: bool


@dataclass(slots=True)
class PartialBacktestRun:
    """Available process facts, allocated before admission; absent evidence stays absent."""

    capture: PipeCapture
    opened: OpenedBacktest | None = None
    birth: ModelStarted | None = None
    admission_attempted: bool = False
    failure: FailedTrial | None = None
    before: DiagnosticArtifact | None = None
    before_durable: bool = False
    failure_durable: bool = False
    after: DiagnosticArtifact | None = None
    retired: ModelRetired | None = None
    pipe_disposal_confirmed: bool = False

    def result(self) -> FailedBacktestRun | None:
        if self.failure is None or self.before is None:
            return None
        return FailedBacktestRun(
            failure=self.failure,
            before=self.before,
            before_durable=self.before_durable,
            failure_durable=self.failure_durable,
            after=self.after,
            capture=self.capture,
            retired=self.retired,
            recovered=False,
        )


class LabBacktestRunError(RuntimeError):
    """Actual partial evidence and every independent publication/cleanup failure survive."""

    def __init__(
        self,
        run: FailedBacktestRun | None,
        causes: tuple[BaseException, ...],
        *,
        partial: PartialBacktestRun,
    ) -> None:
        super().__init__("LAB_BACKTEST_TRANSPORT_NOT_COMPLETE")
        self.run, self.causes, self.partial = run, causes, partial


class BacktestOwnerOpenError(RuntimeError):
    def __init__(self, cause: BaseException, birth: ModelStarted | None) -> None:
        super().__init__("LAB_ORIGINAL_CHANNEL_OPEN_FAILED")
        self.cause, self.birth = cause, birth


class BacktestOwnerCloseError(RuntimeError):
    """Actual source facts retained beside independent errors; no synthetic terminal proof."""

    def __init__(
        self,
        causes: tuple[BaseException, ...],
        *,
        birth: ModelStarted | None,
        retired: ModelRetired | None,
        local_disposed: bool,
    ) -> None:
        super().__init__("LAB_ORIGINAL_CHANNEL_CLOSE_STATE")
        self.causes, self.birth, self.retired = causes, birth, retired
        self.local_disposed = local_disposed


class LabBacktestTransport:
    """Original admission -> real pipes -> durable FAILED/ABORTED -> original retirement.

    Every current worker outcome is incomplete strategy evidence. This coordinator
    never constructs TrialDelivery or changes the financial ledger's successful rows.
    The concrete frozen RootIPC adapter implements OfficialBacktestOwner in its owner lane.
    """

    def __init__(
        self,
        spool: FileLabSpool,
        diagnostics: FileLabDiagnostics,
        owner: OfficialBacktestOwner,
        clock: Clock,
        *,
        max_recipe_bytes: int,
    ) -> None:
        if type(max_recipe_bytes) is not int or max_recipe_bytes <= 0:
            raise ValueError("original positive recipe allocation is required")
        self.spool, self.diagnostics, self.owner, self.clock = spool, diagnostics, owner, clock
        self.max_recipe_bytes = max_recipe_bytes

    def recover(self, batch_id: str, job_sha256: str) -> FailedBacktestRun | None:
        """Recover the original diagnostic body; missing owner proof remains missing."""
        return self.diagnostics.recover(batch_id, job_sha256)

    def run(
        self,
        batch_id: str,
        job_sha256: str,
        recipe: AdmittedRecipe,
        deadlines: BacktestDeadlines,
        cancellation: CancellationSignal,
    ) -> FailedBacktestRun:
        batch = self.spool.batch(batch_id)
        job = next((item for item in batch.jobs if item.digest() == job_sha256), None)
        if job is None:
            raise ValueError("LAB_PROCESS_JOB_NOT_REGISTERED")
        saved = self._resume(batch_id, job, recipe, batch.deadline_utc_ns)
        if saved is not None:
            return saved
        if any(failure.job == job for failure in self.spool.failures(batch_id)):
            raise RuntimeError("existing failed job has no readable diagnostic; no new admission")
        with open_registered_inputs(
            self.spool, batch_id, job_sha256, recipe, max_recipe_bytes=self.max_recipe_bytes
        ) as inputs:
            request = AdmissionRequest(
                batch_id=batch_id,
                job=job,
                recipe_sha256=inputs.recipe.sha256,
                deadline_utc_ns=inputs.deadline_utc_ns,
                deadline_ns=deadlines.deadline_ns,
                delivery_deadline_ns=deadlines.delivery_deadline_ns,
                cleanup_deadline_ns=deadlines.cleanup_deadline_ns,
            )
            if not self.diagnostics.claim_admission(request):
                saved = self._resume(batch_id, job, recipe, batch.deadline_utc_ns)
                if saved is None:
                    raise RuntimeError(
                        "existing admission request has no readable lifecycle evidence"
                    )
                return saved
            return self._run(inputs, batch_id, deadlines, cancellation)

    def _resume(
        self, batch_id: str, job: JobSpec, recipe: AdmittedRecipe, deadline_utc_ns: int
    ) -> FailedBacktestRun | None:
        saved = self.recover(batch_id, job.digest())
        if saved is None:
            return None
        if (
            saved.failure.job != job
            or saved.before.deadline_utc_ns != deadline_utc_ns
            or saved.before.recipe_sha256 != recipe.sha256
        ):
            raise ValueError("stored diagnostic belongs to the original registered job/lifetime")
        self.spool.record_failure(batch_id, saved.failure)
        return replace(saved, failure_durable=True)

    def _run(
        self,
        inputs: RegisteredJobInputs,
        batch_id: str,
        deadlines: BacktestDeadlines,
        cancellation: CancellationSignal,
    ) -> FailedBacktestRun:
        partial = PartialBacktestRun(
            capture=PipeCapture(
                output=None,
                output_bound=False,
                stdout_prefix=b"",
                stderr_prefix=b"",
                stdout_bytes=0,
                stderr_bytes=0,
                stream_eof=(),
                retirement_reason=None,
                errors=(),
            )
        )
        causes: list[BaseException] = []
        try:
            self._collect(inputs, deadlines, cancellation, partial, causes)
            self._persist_before(inputs, batch_id, deadlines, partial, causes)
        except BaseException as error:  # noqa: BLE001 -- all post-open construction reaches cleanup.
            causes.append(error)
        finally:
            self._retire(partial, deadlines.cleanup_deadline_ns, causes)
        result: FailedBacktestRun | None = None
        try:
            result = partial.result()
        except BaseException as error:  # noqa: BLE001 -- completed cleanup and original causes survive.
            causes.append(error)
        if causes or result is None:
            if not causes:
                causes.append(RuntimeError("LAB_BACKTEST_EVIDENCE_NOT_CONSTRUCTED"))
            raise LabBacktestRunError(result, tuple(causes), partial=partial) from causes[0]
        return result

    def _collect(
        self,
        inputs: RegisteredJobInputs,
        deadlines: BacktestDeadlines,
        cancellation: CancellationSignal,
        partial: PartialBacktestRun,
        causes: list[BaseException],
    ) -> None:
        try:
            if (
                cancellation.requested
                or self.clock.monotonic_ns() >= deadlines.deadline_ns
                or self.clock.now_utc_ns() >= inputs.deadline_utc_ns
            ):
                partial.capture = replace(
                    partial.capture,
                    retirement_reason="CANCELLED" if cancellation.requested else "TIMED_OUT",
                )
            else:
                partial.admission_attempted = True
                partial.opened = self.owner.open(
                    inputs,
                    deadline_ns=deadlines.deadline_ns,
                    delivery_deadline_ns=deadlines.delivery_deadline_ns,
                    cleanup_deadline_ns=deadlines.cleanup_deadline_ns,
                )
                _require_opened(partial.opened, inputs, deadlines)
                partial.capture = partial.opened.consumer.collect(self.clock, cancellation)
        except BacktestOwnerOpenError as error:
            partial.birth = error.birth
            causes.append(error.cause)
            _snapshot(partial, causes)
        except BaseException as error:  # noqa: BLE001 -- retain partials, then finish owned cleanup.
            causes.append(error)
            _snapshot(partial, causes)

    def _persist_before(
        self,
        inputs: RegisteredJobInputs,
        batch_id: str,
        deadlines: BacktestDeadlines,
        partial: PartialBacktestRun,
        causes: list[BaseException],
    ) -> None:
        partial.failure = _failed_trial(inputs.job, partial.capture, causes)
        try:
            partial.before = _before_artifact(inputs, batch_id, deadlines, partial, causes)
            self.diagnostics.publish(partial.before)
            partial.before_durable = True
        except BaseException as error:  # noqa: BLE001 -- receipt and retirement still get attempted.
            causes.append(error)
        try:
            self.spool.record_failure(batch_id, partial.failure)
            partial.failure_durable = True
        except BaseException as error:  # noqa: BLE001 -- retain actual receipt failure through cleanup.
            causes.append(error)

    def _retire(
        self,
        partial: PartialBacktestRun,
        cleanup_deadline_ns: int,
        causes: list[BaseException],
    ) -> None:
        closed = True
        try:
            if partial.opened is not None:
                self.owner.retire(
                    generation=partial.opened.identity.generation,
                    worker_pid=partial.opened.identity.worker_pid,
                    deadline_ns=cleanup_deadline_ns,
                )
                _receive_retired(
                    self.owner, partial.opened, self.clock, cleanup_deadline_ns, partial
                )
        except BaseException as error:  # noqa: BLE001 -- return actual partials after every cleanup.
            causes.append(error)
        finally:
            try:
                _snapshot(partial, causes)
            finally:
                try:
                    if partial.opened is not None:
                        partial.opened.consumer.close()
                except BaseException as error:  # noqa: BLE001 -- independent owner close must run.
                    closed = False
                    causes.append(error)
                finally:
                    try:
                        terminal = self.owner.close()
                        _retain_terminal(partial, terminal)
                        partial.pipe_disposal_confirmed = (
                            partial.opened is None and terminal is not None
                        )
                    except BacktestOwnerCloseError as error:
                        partial.birth = error.birth or partial.birth
                        try:
                            _retain_terminal(partial, error.retired)
                        except BaseException as proof_error:  # noqa: BLE001 -- Keep a wrong proof beside original close failures.
                            causes.append(proof_error)
                            closed = False
                        partial.pipe_disposal_confirmed = (
                            partial.opened is None
                            and error.local_disposed
                            and error.retired is not None
                        )
                        closed = closed and error.local_disposed
                        causes.extend(error.causes)
                    except BaseException as error:  # noqa: BLE001 -- preserve independent close error.
                        closed = False
                        causes.append(error)
        try:
            if partial.before is not None:
                candidate = _cleanup_artifact(partial, causes, closed=closed)
                self.diagnostics.publish(candidate)
                partial.after = candidate
        except BaseException as error:  # noqa: BLE001 -- preserve construction and prior failures.
            causes.append(error)


def _snapshot(partial: PartialBacktestRun, causes: list[BaseException]) -> None:
    try:
        if partial.opened is not None:
            partial.capture = partial.opened.consumer.snapshot()
    except BaseException as error:  # noqa: BLE001 -- a missing snapshot never skips mandatory closes.
        causes.append(error)


def _retain_terminal(partial: PartialBacktestRun, terminal: ModelRetired | None) -> None:
    if terminal is None:
        return
    identity = partial.birth if partial.opened is None else partial.opened.identity
    if identity is not None:
        _require_retired(terminal, identity)
    partial.retired = terminal


def _before_artifact(
    inputs: RegisteredJobInputs,
    batch_id: str,
    deadlines: BacktestDeadlines,
    partial: PartialBacktestRun,
    causes: list[BaseException],
) -> DiagnosticArtifact:
    if partial.failure is None:
        raise ValueError("cannot fabricate a failed trial after construction failed")
    capture = partial.capture
    payload = CapturedPayload.from_capture(capture)
    return DiagnosticArtifact(
        batch_id=batch_id,
        failure=partial.failure,
        recipe_sha256=inputs.recipe.sha256,
        deadline_utc_ns=inputs.deadline_utc_ns,
        deadline_ns=deadlines.deadline_ns,
        delivery_deadline_ns=deadlines.delivery_deadline_ns,
        cleanup_deadline_ns=deadlines.cleanup_deadline_ns,
        stage="BEFORE_RETIRE",
        before_sha256=None,
        status="NO_OUTPUT" if capture.output is None else capture.output.status,
        admission_attempted=partial.admission_attempted,
        opened=partial.birth if partial.opened is None else partial.opened.identity,
        retired=None,
        cleanup_complete=False,
        error_types=tuple(type(error).__name__ for error in causes),
        payload=payload,
        payload_sha256=payload.digest(),
    )


def _cleanup_artifact(
    partial: PartialBacktestRun,
    causes: list[BaseException],
    *,
    closed: bool,
) -> DiagnosticArtifact:
    if partial.before is None:
        raise ValueError("cannot fabricate a prior artifact after construction failed")
    capture = partial.capture
    payload = CapturedPayload.from_capture(capture)
    return DiagnosticArtifact.model_validate(
        partial.before.model_dump()
        | {
            "stage": "CLEANUP_RESULT",
            "retired": partial.retired,
            "opened": partial.birth if partial.opened is None else partial.opened.identity,
            "before_sha256": partial.before.digest(),
            "payload": payload,
            "payload_sha256": payload.digest(),
            "status": "NO_OUTPUT" if capture.output is None else capture.output.status,
            "error_types": tuple(type(error).__name__ for error in causes),
            "pipe_disposal_confirmed": partial.pipe_disposal_confirmed,
            "cleanup_complete": closed
            and partial.retired is not None
            and (
                partial.pipe_disposal_confirmed
                or (bool(capture.stream_eof) and all(eof for _, eof in capture.stream_eof))
            ),
        }
    )


def _require_opened(
    opened: OpenedBacktest,
    inputs: RegisteredJobInputs,
    deadlines: BacktestDeadlines,
) -> None:
    request = opened.consumer.request
    if (
        request.job_sha256 != inputs.job.digest()
        or request.recipe_sha256 != inputs.recipe.sha256
        or request.deadline_utc_ns != inputs.deadline_utc_ns
        or request.deadline_mono_ns != deadlines.deadline_ns
        or request.delivery_deadline_mono_ns != deadlines.delivery_deadline_ns
        or opened.consumer.cleanup_deadline_mono_ns != deadlines.cleanup_deadline_ns
        or (
            opened.identity.requested_uid
            if isinstance(opened.identity, ModelStarted)
            else opened.identity.worker_uid
        )
        != request.resources.uid
    ):
        raise ValueError(
            "official owner admission differs from the original registered inputs/bounds"
        )


def _failed_trial(job: JobSpec, capture: PipeCapture, causes: list[BaseException]) -> FailedTrial:
    cancelled = (
        capture.retirement_reason == "CANCELLED"
        or any(isinstance(error, CancelledError | KeyboardInterrupt) for error in causes)
        or (capture.output is not None and capture.output.status == "CANCELLED")
    )
    reason = "LAB_WORKER_INCOMPLETE"
    if cancelled:
        reason = "LAB_WORKER_CANCELLED"
    elif causes:
        reason = "LAB_WORKER_TRANSPORT_ERROR"
    elif capture.retirement_reason == "TIMED_OUT" or (
        capture.output is not None and capture.output.status == "TIMED_OUT"
    ):
        reason = "LAB_WORKER_TIMED_OUT"
    elif capture.errors or not capture.output_bound:
        reason = "LAB_WORKER_OUTPUT_INVALID"
    elif capture.output is not None and capture.output.status == "ERROR":
        reason = "LAB_WORKER_ERROR"
    return FailedTrial(job=job, outcome="ABORTED" if cancelled else "FAILED", reason=reason)


def _receive_retired(
    owner: OfficialBacktestOwner,
    opened: OpenedBacktest,
    clock: Clock,
    cleanup_deadline_ns: int,
    progress: PartialBacktestRun,
) -> None:
    consumer = opened.consumer
    with selectors.DefaultSelector() as selector:
        control = owner.fileno()
        selector.register(control, owner.events(), "control")
        for descriptor in consumer.filenos:
            selector.register(descriptor, selectors.EVENT_READ, "pipe")
        while progress.retired is None or consumer.filenos:
            remaining = cleanup_deadline_ns - clock.monotonic_ns()
            if remaining <= 0:
                raise TimeoutError(
                    "actual owner retirement/data EOF was not proved before cleanup deadline"
                )
            if progress.retired is None:
                selector.modify(control, owner.events(), "control")
            for event, mask in selector.select(remaining / NS_PER_S):
                if event.data == "control":
                    result = owner.event(mask)
                    if result is not None:
                        _require_retired(result, opened.identity)
                        progress.retired = result
                        selector.unregister(control)
                elif consumer.on_readable(event.fd):
                    selector.unregister(event.fd)


def _require_retired(retired: ModelRetired, opened: ModelOpened | ModelStarted) -> None:
    if retired.generation != opened.generation or retired.worker_pid != opened.worker_pid:
        raise ValueError("retirement ACK belongs to a different original generation/PID")


class CancellationSignal:
    """One owned selectable wake byte; the owner joins callers before closing it."""

    def __init__(self) -> None:
        self.descriptor, self._writer = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
        self._requested = threading.Event()
        self._guard = threading.Lock()

    @property
    def requested(self) -> bool:
        return self._requested.is_set()

    def cancel(self) -> None:
        with self._guard:
            if self._requested.is_set():
                return
            self._requested.set()
        with suppress(BlockingIOError):
            os.write(self._writer, b"x")

    def close(self) -> None:
        self._requested.set()
        _close_pair(self.descriptor, self._writer)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_error: object) -> None:
        self.close()


@contextmanager
def immutable_recipe(
    data: bytes, *, expected_sha256: str, max_bytes: int
) -> Iterator[AdmittedRecipe]:
    """Create an actual sealed read-only recipe; its expected digest is supplied independently."""
    if (
        type(data) is not bytes
        or type(max_bytes) is not int
        or max_bytes < 0
        or len(data) > max_bytes
        or hashlib.sha256(data).hexdigest() != expected_sha256
    ):
        raise ValueError("LAB_RECIPE_INDEPENDENT_BOUNDED_BYTES_REQUIRED")
    descriptor = os.memfd_create("lab-recorded", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    readonly: int | None = None
    try:
        offset = 0
        while offset < len(data):
            size = os.write(descriptor, memoryview(data)[offset:])
            if size <= 0:
                raise OSError("LAB_RECIPE_WRITE_STALLED")
            offset += size
        fcntl.fcntl(descriptor, fcntl.F_ADD_SEALS, _RECIPE_SEALS)
        readonly = os.open(f"/proc/self/fd/{descriptor}", os.O_RDONLY | os.O_CLOEXEC)
        yield AdmittedRecipe(descriptor=readonly, sha256=expected_sha256)
    finally:
        if readonly is not None:
            os.close(readonly)
        os.close(descriptor)


def _recipe_input(recipe: AdmittedRecipe, maximum: int) -> None:
    info = os.fstat(recipe.descriptor)
    flags = fcntl.fcntl(recipe.descriptor, fcntl.F_GETFL)
    if (
        not stat.S_ISREG(info.st_mode)
        or flags & os.O_ACCMODE != os.O_RDONLY
        or info.st_size > maximum
    ):
        raise ValueError("LAB_RECIPE_REGULAR_READONLY_REQUIRED")
    if fcntl.fcntl(recipe.descriptor, fcntl.F_GET_SEALS) & _RECIPE_SEALS != _RECIPE_SEALS:
        raise ValueError("LAB_RECIPE_ACTUAL_IMMUTABLE_SEALS_REQUIRED")
    digest, offset = hashlib.sha256(), 0
    while offset <= maximum:
        value = os.pread(recipe.descriptor, min(_READ_BYTES, maximum + 1 - offset), offset)
        if not value:
            break
        digest.update(value)
        offset += len(value)
    if (
        offset != info.st_size
        or offset > maximum
        or digest.hexdigest() != recipe.sha256
        or os.fstat(recipe.descriptor).st_size != info.st_size
    ):
        raise ValueError("LAB_RECIPE_INDEPENDENT_BYTES_REQUIRED")


@contextmanager
def _recipe_reader(recipe: AdmittedRecipe, maximum: int) -> Iterator[AdmittedRecipe]:
    _recipe_input(recipe, maximum)
    # A fresh open-file description protects the caller's cursor across retries.
    descriptor = os.open(f"/proc/self/fd/{recipe.descriptor}", os.O_RDONLY | os.O_CLOEXEC)
    try:
        yield AdmittedRecipe(descriptor=descriptor, sha256=recipe.sha256)
    finally:
        os.close(descriptor)


@contextmanager
def open_registered_inputs(
    spool: FileLabSpool,
    batch_id: str,
    job_sha256: str,
    recipe: AdmittedRecipe,
    *,
    max_recipe_bytes: int,
) -> Iterator[RegisteredJobInputs]:
    """Borrow actual registered inputs until RootIPC has transferred their read-only rights."""
    batch = spool.batch(batch_id)
    job = next((item for item in batch.jobs if item.digest() == job_sha256), None)
    if job is None:
        raise ValueError("LAB_PROCESS_JOB_NOT_REGISTERED")
    with (
        spool.open_job(batch_id, job_sha256) as descriptor,
        _recipe_reader(recipe, max_recipe_bytes) as reader,
    ):
        yield RegisteredJobInputs(job, descriptor, reader, batch.deadline_utc_ns)


def _close_pair(first: int, second: int | None) -> None:
    failures: list[OSError] = []
    try:
        os.close(first)
    except OSError as error:
        failures.append(error)
    if second is not None and second != first:
        try:
            os.close(second)
        except OSError as error:
            failures.append(error)
    if failures:
        raise ExceptionGroup("LAB_TRANSFERRED_PIPE_CLOSE_FAILED", failures)


class WorkerPipeConsumer:
    """Own received read ends, preserve bounded evidence and request owner retirement.

    RootIPC's event loop can register filenos and call on_readable while concurrently
    receiving the supervisor's control/retire acknowledgements. collect() is a concrete
    pipe-only convenience loop; it does not send control, signal, reap or attest isolation.
    """

    def __init__(
        self,
        request: WorkerRequest,
        stdout_fd: int,
        stderr_fd: int | None,
        *,
        max_stderr_bytes: int,
        cleanup_deadline_mono_ns: int,
    ) -> None:
        try:
            self.request = request
            self._fds = {"stdout": stdout_fd}
            if stderr_fd is not None:
                self._fds["stderr"] = stderr_fd
            self._buffers = {"stdout": bytearray(), "stderr": bytearray()}
            self._seen = {"stdout": 0, "stderr": 0}
            self._limits = {"stdout": request.max_output_bytes, "stderr": max_stderr_bytes}
            self._eof = dict.fromkeys(self._fds, False)
            self._errors: list[str] = []
            self._reason: str | None = None
            self._parsed = False
            self._frame_bytes = 0
            self._output: WorkerOutput | None = None
            self._bound = False
            self._closed = False
            self.cleanup_deadline_mono_ns = cleanup_deadline_mono_ns
            self._validate()
        except BaseException as error:
            try:
                _close_pair(stdout_fd, stderr_fd)
            except BaseException as cleanup:  # noqa: BLE001 -- Preserve construction and independent FD-close errors.
                raise BaseExceptionGroup(
                    "LAB_PIPE_CONSTRUCTION_AND_CLOSE_FAILED", [error, cleanup]
                ) from None
            raise

    def _validate(self) -> None:
        if (
            type(self._limits["stderr"]) is not int
            or self._limits["stderr"] <= 0
            or type(self.cleanup_deadline_mono_ns) is not int
            or self.cleanup_deadline_mono_ns < self.request.delivery_deadline_mono_ns
            or len(set(self._fds.values())) != len(self._fds)
        ):
            raise ValueError("LAB_PIPE_DISTINCT_DESCRIPTORS_AND_ADMITTED_BOUNDS_REQUIRED")
        for descriptor in self._fds.values():
            info = os.fstat(descriptor)
            flags = fcntl.fcntl(descriptor, fcntl.F_GETFL)
            if not stat.S_ISFIFO(info.st_mode) or flags & os.O_ACCMODE != os.O_RDONLY:
                raise ValueError("LAB_OUTPUT_READ_PIPE_REQUIRED")
            os.set_blocking(descriptor, False)

    @property
    def filenos(self) -> tuple[int, ...]:
        return tuple(descriptor for name, descriptor in self._fds.items() if not self._eof[name])

    def on_readable(self, descriptor: int) -> bool:
        """Drain one bounded chunk; True means this provided stream reached actual EOF."""
        name = next(name for name, owned in self._fds.items() if owned == descriptor)
        try:
            data = os.read(descriptor, _READ_BYTES)
        except BlockingIOError:
            return False
        if not data:
            self._eof[name] = True
            if name == "stdout" and not self._parsed:
                self._errors.append("LAB_WORKER_OUTPUT_MISSING")
                self._reason = self._reason or "INVALID_OUTPUT"
            return True
        self._seen[name] += len(data)
        buffer = self._buffers[name]
        buffer.extend(data[: max(0, self._limits[name] - len(buffer))])
        if self._seen[name] > self._limits[name] and self._reason is None:
            self._reason = name.upper() + "_LIMIT"
        if name == "stdout":
            self._parse_stdout()
        return False

    def _parse_stdout(self) -> None:
        buffer = self._buffers["stdout"]
        if not self._parsed and b"\n" in buffer:
            self._parsed = True
            self._frame_bytes = buffer.index(b"\n") + 1
            self._output, self._bound, errors = _bind_output(
                bytes(buffer[: self._frame_bytes]), self.request
            )
            self._errors.extend(errors)
            if errors:
                self._reason = self._reason or "INVALID_OUTPUT"
        if (
            self._parsed
            and self._seen["stdout"] > self._frame_bytes
            and "LAB_WORKER_OUTPUT_TRAILING_BYTES" not in self._errors
        ):
            self._errors.append("LAB_WORKER_OUTPUT_TRAILING_BYTES")
            self._reason = self._reason or "INVALID_OUTPUT"

    def snapshot(self) -> PipeCapture:
        return PipeCapture(
            self._output,
            self._bound,
            bytes(self._buffers["stdout"]),
            bytes(self._buffers["stderr"]),
            self._seen["stdout"],
            self._seen["stderr"],
            tuple(sorted(self._eof.items())),
            self._reason,
            tuple(self._errors),
        )

    def collect(
        self, clock: Clock, cancellation: CancellationSignal, *, retiring: bool = False
    ) -> PipeCapture:
        """Read concurrently until EOF or owner action is needed; never mint a reap ACK."""
        with selectors.DefaultSelector() as selector:
            for descriptor in self.filenos:
                selector.register(descriptor, selectors.EVENT_READ, "pipe")
            selector.register(cancellation.descriptor, selectors.EVENT_READ, "cancel")
            while self.filenos:
                timeout = self._timeout(clock, cancellation, retiring=retiring)
                if timeout is None:
                    break
                for event, _mask in selector.select(timeout):
                    if event.data == "cancel":
                        os.read(cancellation.descriptor, 1)
                        selector.unregister(cancellation.descriptor)
                    elif self.on_readable(event.fd):
                        selector.unregister(event.fd)
        return self.snapshot()

    def _timeout(
        self, clock: Clock, cancellation: CancellationSignal, *, retiring: bool
    ) -> float | None:
        now = clock.monotonic_ns()
        utc_remaining = self.request.deadline_utc_ns - clock.now_utc_ns()
        if self._reason is None and (
            cancellation.requested or now >= self.request.deadline_mono_ns or utc_remaining <= 0
        ):
            self._reason = "CANCELLED" if cancellation.requested else "TIMED_OUT"
        if self._reason is not None and not retiring:
            return None
        deadline = self.cleanup_deadline_mono_ns if retiring else self.request.deadline_mono_ns
        if now >= deadline:
            self._reason = self._reason or "CLEANUP_DEADLINE"
            if retiring and "LAB_PIPE_CLEANUP_DEADLINE" not in self._errors:
                self._errors.append("LAB_PIPE_CLEANUP_DEADLINE")
            return None
        remaining = deadline - now if retiring else min(deadline - now, utc_remaining)
        return remaining / NS_PER_S

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            errors: list[OSError] = []
            for descriptor in set(self._fds.values()):
                try:
                    os.close(descriptor)
                except OSError as error:
                    errors.append(error)
            if errors:
                raise ExceptionGroup("LAB_PIPE_CLOSE_FAILED", errors)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_error: object) -> None:
        self.close()


def _bind_output(
    data: bytes, request: WorkerRequest
) -> tuple[WorkerOutput | None, bool, tuple[str, ...]]:
    try:
        result = WorkerOutput.from_bytes(data[:-1])
    except ValueError:
        return None, False, ("LAB_WORKER_OUTPUT_NOT_CANONICAL",)
    if result.canonical_bytes() + b"\n" != data:
        return None, False, ("LAB_WORKER_OUTPUT_NOT_CANONICAL",)
    fields = (
        "job_sha256",
        "recipe_sha256",
        "deadline_utc_ns",
        "deadline_mono_ns",
        "delivery_deadline_mono_ns",
        "task_kind",
    )
    bound = all(getattr(result, name) == getattr(request, name) for name in fields)
    errors = (() if bound else ("LAB_WORKER_OUTPUT_BINDING",)) + _resource_errors(result, request)
    return result, bound and not errors, errors


def _resource_errors(result: WorkerOutput, request: WorkerRequest) -> tuple[str, ...]:
    execution = (
        result.phase == "EXECUTE"
        or result.job_verified
        or result.recipe_verified
        or result.execution_wire is not None
        or result.completed_cases_wire != "[]"
        or result.recorded_plans_wire is not None
        or result.finance_wire is not None
        or result.generated_wire is not None
        or result.financial_bundle_wire is not None
        or result.study_measurements_wire is not None
        or result.study_unpublished_sha256 is not None
    )
    if result.resources is None:
        return ("LAB_WORKER_RESOURCES_REQUIRED",) if execution else ()
    try:
        request.resources.require_observed(result.resources)
    except ValueError:
        return ("LAB_WORKER_RESOURCES_DIFFER",)
    return ()
