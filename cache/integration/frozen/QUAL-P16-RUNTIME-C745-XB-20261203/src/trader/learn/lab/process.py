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
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from typing import TYPE_CHECKING, Self

from trader_domain.clock import NS_PER_S
from trader_domain.lab_vocab import LabModel
from trader_domain.lab_worker import Descriptor, WorkerOutput, WorkerRequest
from trader_domain.risk_records import Sha256Hex  # noqa: TC001 -- LabModel resolves this field at runtime.

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader.learn.lab.spool import FileLabSpool
    from trader_domain.clock import Clock
    from trader_domain.lab_spec import JobSpec

_READ_BYTES = 64 * 1024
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
        os.close(self.descriptor)
        os.close(self._writer)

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
        try:
            self._validate()
        except BaseException:
            self.close()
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
    )
    bound = all(getattr(result, name) == getattr(request, name) for name in fields)
    return result, bound, () if bound else ("LAB_WORKER_OUTPUT_BINDING",)
