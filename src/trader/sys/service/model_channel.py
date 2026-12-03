"""Core's one-batch borrow of an actual supervisor-owned Lab classifier.

The Root endpoint owns child creation, identity and physical retirement. Core
owns only its bounded control socket, transferred pipes and typed prefilter.
Completed/partial/late DATA must reach the supplied retention owner before any
client acknowledgement; delivery is a separate, deadline-bound P9 callback.
"""

from __future__ import annotations

import array
import asyncio
import fcntl
import os
import socket
import stat
import struct
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final, Literal, Protocol

from trader.intel.chronos_client import ChronosClient
from trader.intel.chronos_cycle import (
    ChronosCycle,
    ChronosCycleBudget,
    ChronosObservationSource,
    ChronosSeries,
    RetainedChronosCycle,
)
from trader.intel.model_client import ModelClient
from trader.intel.news_sentiment import (
    NewsFilterBatch,
    NewsFilterCancelledError,
    NewsFilterError,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.chronos_forecast import MODEL_ID, MODEL_REVISION
from trader_domain.clock import NS_PER_S, Clock
from trader_domain.news_sentiment import (
    ClassificationRequest,
    NewsAnalystDelivery,
    NewsBudget,
    NewsItem,
    SeenNews,
    SentimentModel,
    SentimentObservationAudit,
)

_CONTROL_PEER = struct.Struct("3i")
_MAX_INT64 = (1 << 63) - 1
_OPEN_FIELDS = frozenset(
    {
        "op",
        "generation",
        "worker_uid",
        "worker_pid",
        "model",
        "runtime_sha256",
        "max_request_bytes",
        "max_response_bytes",
        "retained_results",
        "control_max_bytes",
    }
)
_CHRONOS_OPEN_FIELDS = frozenset(
    {
        "op",
        "workload",
        "generation",
        "worker_uid",
        "worker_pid",
        "model_id",
        "model_revision",
        "runtime_sha256",
        "max_request_bytes",
        "max_response_bytes",
        "retained_results",
        "control_max_bytes",
    }
)
_PIPE_FDS: Final = 2
_SHA256_HEX_LENGTH: Final = 64
_JOB_UID: Final = 1006
_JOB_GID: Final = 1006
_JOB_FIELDS: Final = frozenset(
    {
        "op",
        "generation",
        "worker_pid",
        "worker_uid",
        "requested_uid",
        "control_max_bytes",
        "workload",
        "input_verification",
        "job_sha256",
        "recipe_sha256",
        "input_sizes",
        "reply_fd_roles",
        "max_output_bytes",
        "max_stderr_bytes",
        "deadline_utc_ns",
        "deadline_ns",
        "delivery_deadline_ns",
        "cleanup_deadline_ns",
    }
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Sequence
    from pathlib import Path
    from typing import BinaryIO

    from trader_domain.chronos_forecast import ChronosResultAudit
    from trader_domain.lab_worker import WorkerRequest


class ModelChannelError(RuntimeError):
    """Actual connection, ownership, persistence or retirement remains unconfirmed."""


@dataclass(frozen=True, slots=True)
class RetainedModelBatch:
    """Original results plus transport completions, including responses withheld as late."""

    batch: NewsFilterBatch
    observations: tuple[SentimentObservationAudit, ...]
    error: BaseException | None
    cleanup_error: BaseException | None


@dataclass(frozen=True, slots=True)
class _Opened:
    generation: int
    worker_uid: int
    worker_pid: int
    model: SentimentModel
    runtime_sha256: str
    max_request_bytes: int
    max_response_bytes: int
    retained_results: int


@dataclass(frozen=True, slots=True)
class _ChronosOpened:
    generation: int
    worker_uid: int
    worker_pid: int
    model_id: str
    model_revision: str
    runtime_sha256: str
    max_request_bytes: int
    max_response_bytes: int
    retained_results: int


class _ClientLifetime(Protocol):
    @property
    def local_closed(self) -> bool: ...

    async def close(self, *, deadline_ns: int) -> None: ...


class _ProcessIdentity(Protocol):
    @property
    def generation(self) -> int: ...

    @property
    def worker_pid(self) -> int: ...


@dataclass(frozen=True, slots=True)
class ProcessBirth:
    generation: int
    worker_pid: int


@dataclass(frozen=True, slots=True)
class ProcessRetired:
    generation: int
    worker_pid: int | None


@dataclass(frozen=True, slots=True)
class JobStarted:
    """Authenticated Root's process birth DATA; actual UID verification is still pending."""

    generation: int
    worker_pid: int
    requested_uid: int
    worker_uid: None
    input_verification: Literal["WORKER_PENDING"]
    input_sizes: tuple[int, int]
    max_stderr_bytes: int


def _positive(value: object) -> int:
    if type(value) is not int or not 0 < value <= _MAX_INT64:
        raise ModelChannelError("positive original allocation or identity required")
    return value


def _remaining(clock: Clock, deadline_ns: int) -> float:
    _positive(deadline_ns)
    remaining = deadline_ns - clock.monotonic_ns()
    if remaining <= 0:
        raise TimeoutError("original model channel deadline expired")
    return remaining / NS_PER_S


async def _settle[T](task: asyncio.Task[T], clock: Clock, deadline_ns: int) -> T:
    """Observe one retained operation despite repeat cancellation, without a new deadline."""
    while not task.done():
        try:
            await asyncio.wait_for(asyncio.shield(task), _remaining(clock, deadline_ns))
        except asyncio.CancelledError:
            if task.done():
                break
    result = task.result()
    _remaining(clock, deadline_ns)
    return result


def _close_fds(descriptors: list[int]) -> None:
    failures: list[Exception] = []
    while descriptors:
        try:
            os.close(descriptors.pop())
        except OSError as error:
            failures.append(error)
    if failures:
        raise ExceptionGroup("model descriptor cleanup failed", failures)


def _observe_cleanup(task: asyncio.Task[None]) -> None:
    if not task.cancelled():
        task.exception()  # Its owner still retains the exact task/outcome until terminal.


def _root_peer(connection: socket.socket, path: Path) -> None:
    endpoint = path.lstat()
    if not stat.S_ISSOCK(endpoint.st_mode) or endpoint.st_uid != 0:
        raise ModelChannelError("Root-owned model socket required")
    pid, uid, _gid = _CONTROL_PEER.unpack(
        connection.getsockopt(
            socket.SOL_SOCKET,
            socket.SO_PEERCRED,
            _CONTROL_PEER.size,
        )
    )
    if pid <= 0 or uid != 0:
        raise ModelChannelError("model channel peer is not Root")


class _Control:
    def __init__(self, connection: socket.socket, clock: Clock, limit: int) -> None:
        self.connection, self.clock, self.limit = connection, clock, limit
        self.pending = bytearray()
        self.descriptors: list[int] = []

    @classmethod
    async def connect(cls, path: Path, clock: Clock, limit: int, deadline_ns: int) -> _Control:
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connection.setblocking(False)  # noqa: FBT003 -- Fixed POSIX nonblocking mode.
        try:
            async with asyncio.timeout(_remaining(clock, deadline_ns)):
                await asyncio.get_running_loop().sock_connect(connection, str(path))
            _root_peer(connection, path)
            return cls(connection, clock, limit)
        except BaseException:
            connection.close()
            raise

    async def send(self, record: dict[str, object], deadline_ns: int) -> None:
        payload = canonical_bytes(record)
        if len(payload) > self.limit:
            raise ModelChannelError("model control request exceeds its admitted bound")
        async with asyncio.timeout(_remaining(self.clock, deadline_ns)):
            await asyncio.get_running_loop().sock_sendall(self.connection, payload + b"\n")

    async def send_rights(
        self, record: dict[str, object], descriptors: Sequence[int], deadline_ns: int
    ) -> None:
        """Borrow two input FDs; attach rights exactly once to the first positive write."""
        if (
            len(descriptors) != _PIPE_FDS
            or any(type(fd) is not int or fd < 0 for fd in descriptors)
            or descriptors[0] == descriptors[1]
        ):
            raise ModelChannelError("two distinct original job input descriptors required")
        payload = canonical_bytes(record)
        if len(payload) > self.limit:
            raise ModelChannelError("model control request exceeds its admitted bound")
        data = payload + b"\n"
        loop = asyncio.get_running_loop()
        async with asyncio.timeout(_remaining(self.clock, deadline_ns)):
            while True:
                _remaining(self.clock, deadline_ns)
                try:
                    sent = self.connection.sendmsg(
                        [data],
                        [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", descriptors))],
                    )
                except BlockingIOError:
                    ready: asyncio.Future[None] = loop.create_future()

                    def writable(waiter: asyncio.Future[None] = ready) -> None:
                        if not waiter.done():
                            waiter.set_result(None)

                    loop.add_writer(self.connection.fileno(), writable)
                    try:
                        await ready
                    finally:
                        loop.remove_writer(self.connection.fileno())
                else:
                    if sent <= 0:
                        raise ModelChannelError("model control rights write made no progress")
                    await loop.sock_sendall(self.connection, data[sent:])
                    return

    def _read(self) -> bool:
        try:
            data, ancillary, flags, _address = self.connection.recvmsg(
                self.limit + 1 - len(self.pending),
                socket.CMSG_SPACE(_PIPE_FDS * array.array("i").itemsize),
                socket.MSG_CMSG_CLOEXEC,
            )
        except BlockingIOError:
            return False
        bad = bool(flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC))
        for level, kind, payload in ancillary:
            if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                received = array.array("i")
                aligned = len(payload) - len(payload) % received.itemsize
                received.frombytes(payload[:aligned])
                self.descriptors.extend(received)
                bad = bad or aligned != len(payload)
            else:
                bad = True
        if bad or len(self.descriptors) > _PIPE_FDS:
            raise ModelChannelError("model control ancillary data is incomplete or unexpected")
        if not data:
            raise ModelChannelError("Root model channel ended without terminal proof")
        self.pending.extend(data)
        return True

    def _frame(self) -> tuple[object, list[int]] | None:
        if b"\n" not in self.pending:
            if len(self.pending) > self.limit:
                raise ModelChannelError("model control response exceeds its admitted bound")
            return None
        line, tail = bytes(self.pending).split(b"\n", 1)
        if len(line) > self.limit:
            raise ModelChannelError("model control response exceeds its admitted bound")
        self.pending = bytearray(tail)
        value = loads_strict(line)
        descriptors, self.descriptors = self.descriptors, []
        return value, descriptors

    async def receive(self, deadline_ns: int) -> tuple[object, list[int]]:
        loop = asyncio.get_running_loop()
        while True:
            _remaining(self.clock, deadline_ns)
            frame = self._frame()
            if frame is not None:
                return frame
            if self._read():
                continue
            ready: asyncio.Future[None] = loop.create_future()

            def readable(waiter: asyncio.Future[None] = ready) -> None:
                if not waiter.done():
                    waiter.set_result(None)

            loop.add_reader(self.connection.fileno(), readable)
            try:
                async with asyncio.timeout(_remaining(self.clock, deadline_ns)):
                    await ready
            finally:
                loop.remove_reader(self.connection.fileno())

    async def terminal_if_ready(self, deadline_ns: int) -> tuple[object, list[int]] | None:
        frame = self._frame()
        if frame is not None:
            return frame
        if self._read():
            return await self.receive(deadline_ns)
        return None

    def close(self) -> None:
        try:
            _close_fds(self.descriptors)
        finally:
            self.connection.close()


def _opened(value: object, control_limit: int, worker_uid: int) -> _Opened:
    if type(value) is not dict or set(value) != _OPEN_FIELDS or value["op"] != "opened":
        raise ModelChannelError("Root model open response fields differ")
    if value["control_max_bytes"] != control_limit or type(value["control_max_bytes"]) is not int:
        raise ModelChannelError("Root model control bound differs from the admitted profile")
    uid = _positive(value["worker_uid"])
    if uid != worker_uid:
        raise ModelChannelError("Root model worker UID differs from the admitted profile")
    runtime = value["runtime_sha256"]
    if (
        type(runtime) is not str
        or len(runtime) != _SHA256_HEX_LENGTH
        or any(c not in "0123456789abcdef" for c in runtime)
    ):
        raise ModelChannelError("Root model runtime identity is not a SHA256")
    return _Opened(
        generation=_positive(value["generation"]),
        worker_uid=uid,
        worker_pid=_positive(value["worker_pid"]),
        model=SentimentModel.from_record(value["model"]),
        runtime_sha256=runtime,
        max_request_bytes=_positive(value["max_request_bytes"]),
        max_response_bytes=_positive(value["max_response_bytes"]),
        retained_results=_positive(value["retained_results"]),
    )


def _pipe(descriptor: int, access: int) -> None:
    if not stat.S_ISFIFO(os.fstat(descriptor).st_mode):
        raise ModelChannelError("Root must transfer the actual model pipes")
    if fcntl.fcntl(descriptor, fcntl.F_GETFL) & os.O_ACCMODE != access:
        raise ModelChannelError("model pipe direction differs")
    os.set_inheritable(descriptor, False)  # noqa: FBT003 -- Received descriptors never inherit.


def _chronos_opened(value: object, control_limit: int, worker_uid: int) -> _ChronosOpened:
    if (
        type(value) is not dict
        or set(value) != _CHRONOS_OPEN_FIELDS
        or value["op"] != "opened"
        or value["workload"] != "CHRONOS_BOLT"
    ):
        raise ModelChannelError("Root numeric model open response fields differ")
    if value["control_max_bytes"] != control_limit or type(value["control_max_bytes"]) is not int:
        raise ModelChannelError("Root numeric model control bound differs from its profile")
    uid = _positive(value["worker_uid"])
    if uid != worker_uid:
        raise ModelChannelError("Root numeric model worker UID differs from its profile")
    if value["model_id"] != MODEL_ID or value["model_revision"] != MODEL_REVISION:
        raise ModelChannelError("Root numeric model identity differs from the pinned codec")
    runtime = value["runtime_sha256"]
    if (
        type(runtime) is not str
        or len(runtime) != _SHA256_HEX_LENGTH
        or any(c not in "0123456789abcdef" for c in runtime)
    ):
        raise ModelChannelError("Root numeric model runtime identity is not a SHA256")
    return _ChronosOpened(
        generation=_positive(value["generation"]),
        worker_uid=uid,
        worker_pid=_positive(value["worker_pid"]),
        model_id=MODEL_ID,
        model_revision=MODEL_REVISION,
        runtime_sha256=runtime,
        max_request_bytes=_positive(value["max_request_bytes"]),
        max_response_bytes=_positive(value["max_response_bytes"]),
        retained_results=_positive(value["retained_results"]),
    )


class _ReadPipeProtocol(asyncio.StreamReaderProtocol):
    def __init__(self, reader: asyncio.StreamReader) -> None:
        super().__init__(reader)
        self.closed: asyncio.Future[None] = asyncio.get_running_loop().create_future()

    def connection_lost(self, exc: Exception | None) -> None:
        try:
            super().connection_lost(exc)
        finally:
            if not self.closed.done():
                self.closed.set_result(None)


class _ProcessSession:
    def __init__(
        self, control: _Control, opened: _ProcessIdentity, cleanup_deadline_ns: int
    ) -> None:
        self.control, self.identity = control, opened
        self.cleanup_deadline_ns = cleanup_deadline_ns
        self.client: _ClientLifetime | None = None
        self.read_transport: asyncio.ReadTransport | None = None
        self._read_closed: asyncio.Future[None] | None = None
        self._local_cleanup: asyncio.Task[None] | None = None
        self.retired = False
        self.terminal: ProcessRetired | None = None
        self.raw_descriptors: list[int] = []
        self._local_disposal_unknown = False
        self.uncertain_descriptors: tuple[int, ...] = ()
        self._unattached_writer: asyncio.StreamWriter | None = None

    def _proof(self, frame: tuple[object, list[int]]) -> None:
        value, descriptors = frame
        try:
            if (
                descriptors
                or type(value) is not dict
                or value
                != {
                    "op": "retired",
                    "generation": self.identity.generation,
                    "worker_pid": self.identity.worker_pid,
                    "complete": True,
                }
                or type(value.get("complete")) is not bool
                or (
                    type(value.get("generation")) is not int
                    or type(value.get("worker_pid")) is not int
                )
            ):
                raise ModelChannelError("Root model retirement proof differs")
        finally:
            _close_fds(descriptors)
        self.retired = True
        self.terminal = ProcessRetired(self.identity.generation, self.identity.worker_pid)

    async def retire(self, deadline_ns: int) -> None:
        if self.retired:
            return
        if deadline_ns > self.cleanup_deadline_ns:
            raise ModelChannelError("model retirement cannot extend the original cleanup deadline")
        frame = await self.control.terminal_if_ready(deadline_ns)
        if frame is None:
            try:
                await self.control.send(
                    {
                        "op": "retire",
                        "generation": self.identity.generation,
                        "worker_pid": self.identity.worker_pid,
                        "deadline_ns": deadline_ns,
                    },
                    deadline_ns,
                )
            except OSError:
                # A valid unsolicited terminal can already precede the Root socket close.
                frame = await self.control.receive(deadline_ns)
            else:
                frame = await self.control.receive(deadline_ns)
        self._proof(frame)

    @property
    def disposal_ready(self) -> bool:
        return (
            self.retired
            and not self._local_disposal_unknown
            and self._unattached_writer is None
            and not self.raw_descriptors
            and self.control.connection.fileno() == -1
            and (self._read_closed is None or self._read_closed.done())
            and (self.client is None or self.client.local_closed)
            and (self._local_cleanup is None or self._local_cleanup.done())
        )

    def _take_pipe_file(self, descriptors: list[int], mode: Literal["rb", "wb"]) -> BinaryIO:
        descriptor = descriptors.pop(0)
        try:
            return os.fdopen(descriptor, mode, buffering=0)
        except BaseException:
            # No transfer receipt: retain uncertainty instead of retrying a numeric FD.
            self._local_disposal_unknown = True
            self.uncertain_descriptors += (descriptor,)
            raise

    async def attach_client[Client: _ClientLifetime](
        self,
        descriptors: list[int],
        *,
        max_response_bytes: int,
        make_client: Callable[[asyncio.StreamReader, asyncio.StreamWriter], Client],
    ) -> Client:
        if len(descriptors) != _PIPE_FDS:
            raise ModelChannelError("Root must transfer exactly two model descriptors")
        _pipe(descriptors[0], os.O_RDONLY)
        _pipe(descriptors[1], os.O_WRONLY)
        loop = asyncio.get_running_loop()
        reader = asyncio.StreamReader(limit=max_response_bytes)
        read_file = self._take_pipe_file(descriptors, "rb")
        protocol = _ReadPipeProtocol(reader)
        self._read_closed = protocol.closed
        try:
            transport, _protocol = await loop.connect_read_pipe(lambda: protocol, read_file)
        except BaseException as failure:
            self._read_closed = None  # No transport was installed to produce connection_lost.
            try:
                read_file.close()
            except BaseException as cleanup:  # noqa: BLE001 -- An actual close failure remains UNKNOWN after Root retirement.
                self._local_disposal_unknown = True
                raise BaseExceptionGroup(
                    "model read setup and close failed", [failure, cleanup]
                ) from None
            raise
        self.read_transport = transport
        write_file = self._take_pipe_file(descriptors, "wb")
        try:
            write_reader = asyncio.StreamReader(limit=max_response_bytes)
            write_protocol = asyncio.StreamReaderProtocol(write_reader)
            write_transport, _write_protocol = await loop.connect_write_pipe(
                lambda: write_protocol, write_file
            )
        except BaseException as failure:
            try:
                write_file.close()
            except BaseException as cleanup:  # noqa: BLE001 -- Keep both actual failures without retrying an uncertain number.
                self._local_disposal_unknown = True
                raise BaseExceptionGroup(
                    "model write setup and close failed", [failure, cleanup]
                ) from None
            raise
        writer = asyncio.StreamWriter(write_transport, write_protocol, None, loop)
        self._unattached_writer = writer
        try:
            client = make_client(reader, writer)
        except BaseException as failure:
            try:
                writer.close()
                async with asyncio.timeout(
                    _remaining(self.control.clock, self.cleanup_deadline_ns)
                ):
                    await writer.wait_closed()
            except BaseException as cleanup:  # noqa: BLE001 -- Retain independent local UNKNOWN; never infer it from Root retirement.
                self._local_disposal_unknown = True
                raise BaseExceptionGroup(
                    "model client construction and write cleanup failed", [failure, cleanup]
                ) from None
            self._unattached_writer = None
            raise
        self._unattached_writer = None
        self.client = client
        return client

    async def _dispose_local(self) -> None:
        try:
            try:
                if self.read_transport is not None:
                    self.read_transport.close()
            finally:
                try:
                    _close_fds(self.raw_descriptors)
                finally:
                    self.control.close()
            if self._read_closed is not None:
                await asyncio.shield(self._read_closed)
        except BaseException:
            self._local_disposal_unknown = True
            raise

    async def close(self, deadline_ns: int) -> None:
        failure: BaseException | None = None
        try:
            if self.client is None:
                await self.retire(deadline_ns)
            else:
                await self.client.close(deadline_ns=deadline_ns)
        except BaseException as error:  # noqa: BLE001 -- Keep the original retirement failure while closing independent local handles.
            failure = error
        finally:
            if self._local_cleanup is None:
                self._local_cleanup = asyncio.create_task(self._dispose_local())
                self._local_cleanup.add_done_callback(_observe_cleanup)
            try:
                await _settle(self._local_cleanup, self.control.clock, deadline_ns)
            except BaseException as cleanup:
                if failure is None:
                    raise
                raise BaseExceptionGroup(
                    "model session and local cleanup failed", [failure, cleanup]
                ) from None
        if failure is not None:
            raise failure


class _Session(_ProcessSession):
    client: ModelClient | None

    def __init__(self, control: _Control, opened: _Opened, cleanup_deadline_ns: int) -> None:
        super().__init__(control, opened, cleanup_deadline_ns)
        self.opened = opened

    async def attach(self, descriptors: list[int], clock: Clock) -> ModelClient:
        row = self.opened
        return await self.attach_client(
            descriptors,
            max_response_bytes=row.max_response_bytes,
            make_client=lambda reader, writer: ModelClient(
                reader,
                writer,
                model=row.model,
                runtime_sha256=row.runtime_sha256,
                worker_uid=row.worker_uid,
                worker_pid=row.worker_pid,
                clock=clock,
                max_request_bytes=row.max_request_bytes,
                max_response_bytes=row.max_response_bytes,
                retained_results=row.retained_results,
                retire_worker=self.retire,
            ),
        )


def _job_birth(value: object) -> ProcessBirth:
    if (
        type(value) is not dict
        or value.get("op") != "job_started"
        or value.get("workload") != "BACKTEST_JOB"
    ):
        raise ModelChannelError("Root did not report a BACKTEST process birth")
    return ProcessBirth(_positive(value.get("generation")), _positive(value.get("worker_pid")))


def _job_started(
    value: object,
    request: WorkerRequest,
    cleanup: int,
    control_limit: int,
    max_stderr: int,
    sizes: tuple[int, int],
    birth: ProcessBirth,
) -> JobStarted:
    if type(value) is not dict or set(value) != _JOB_FIELDS:
        raise ModelChannelError("Root job_started fields differ")
    if (
        value["worker_uid"] is not None
        or _positive(value["requested_uid"]) != _JOB_UID
        or value["input_verification"] != "WORKER_PENDING"
    ):
        raise ModelChannelError(
            "Root process birth is not an observed worker identity or readiness"
        )
    expected: dict[str, object] = {
        "op": "job_started",
        "workload": "BACKTEST_JOB",
        "job_sha256": request.job_sha256,
        "recipe_sha256": request.recipe_sha256,
        "deadline_utc_ns": request.deadline_utc_ns,
        "deadline_ns": request.deadline_mono_ns,
        "delivery_deadline_ns": request.delivery_deadline_mono_ns,
        "cleanup_deadline_ns": cleanup,
        "max_output_bytes": request.max_output_bytes,
        "max_stderr_bytes": max_stderr,
        "control_max_bytes": control_limit,
        "input_sizes": list(sizes),
        "reply_fd_roles": ["WorkerOutputRead", "WorkerStderrRead"],
    }
    if any(
        type(value[name]) is not type(item) or value[name] != item
        for name, item in expected.items()
    ):
        raise ModelChannelError("Root job birth differs from the original request or bounds")
    size_values = value["input_sizes"]
    if type(size_values) is not list or any(type(size) is not int for size in size_values):
        raise ModelChannelError("Root job input sizes must be actual integer observations")
    return JobStarted(
        birth.generation, birth.worker_pid, _JOB_UID, None, "WORKER_PENDING", sizes, max_stderr
    )


async def _abandon_process(
    control: _Control,
    deadline_ns: int,
    *,
    start_op: str,
    validate_start: Callable[[object], _ProcessIdentity],
    birth: _ProcessIdentity | None = None,
) -> ProcessRetired:
    # Original unaccepted-open path: EOF requests only this same authenticated owner's
    # own child retirement; the read half remains for its genuine terminal proof.
    control.connection.shutdown(socket.SHUT_WR)
    while True:
        value, descriptors = await control.receive(deadline_ns)
        try:
            if type(value) is not dict:
                raise ModelChannelError("Root open cleanup response is malformed")
            if value.get("op") == start_op:
                received_birth = validate_start(value)
                if birth is not None and (
                    received_birth.generation,
                    received_birth.worker_pid,
                ) != (birth.generation, birth.worker_pid):
                    raise ModelChannelError("Root open cleanup process birth differs")
                birth = received_birth
                continue
            if set(value) != {"op", "generation", "worker_pid", "complete"} or (
                value["op"] != "retired" or value["complete"] is not True
            ):
                raise ModelChannelError("Root open cleanup lacks physical terminal proof")
            generation = _positive(value["generation"])
            pid = None if value["worker_pid"] is None else _positive(value["worker_pid"])
            if birth is None:
                if pid is not None:
                    raise ModelChannelError("Root open cleanup lacks the observed process birth")
            elif (generation, pid) != (birth.generation, birth.worker_pid):
                raise ModelChannelError("Root open cleanup retirement proof differs from birth")
            return ProcessRetired(generation, pid)
        finally:
            _close_fds(descriptors)


class BacktestChannelOwner:
    """One closed job on the original Root control/retirement implementation.

    This async facade retains a real birth separately from any later worker UID
    observation. The caller takes both RO pipes and owns their bounded consumer;
    untaken descriptors are disposed by the same original process session.
    """

    def __init__(
        self,
        path: Path,
        clock: Clock,
        *,
        request: WorkerRequest,
        cleanup_deadline_ns: int,
        control_max_bytes: int,
        max_stderr_bytes: int,
    ) -> None:
        self.request = request
        if (
            (request.job_fd, request.recipe_fd, request.output_fd) != (8, 9, 10)
            or request.resources.uid != _JOB_UID
            or request.resources.gid != _JOB_GID
        ):
            raise ModelChannelError(
                "BACKTEST uses its original child FD coordinates and requested UID/GID"
            )
        self.path, self.clock = path, clock
        self.cleanup_deadline_ns = _positive(cleanup_deadline_ns)
        if cleanup_deadline_ns < request.delivery_deadline_mono_ns:
            raise ModelChannelError("job cleanup cannot precede original delivery")
        self.control_max_bytes = _positive(control_max_bytes)
        self.max_stderr_bytes = _positive(max_stderr_bytes)
        self.started: JobStarted | None = None
        self.birth: ProcessBirth | None = None
        self._control: _Control | None = None
        self._session: _ProcessSession | None = None
        self._descriptors: list[int] = []
        self._retirement: asyncio.Task[None] | None = None
        self._cleanup: asyncio.Task[None] | None = None
        self._terminal: ProcessRetired | None = None
        self._unconfirmed = False
        self._cleanup_failed = False

    @property
    def terminal(self) -> ProcessRetired | None:
        return self._terminal if self._session is None else self._session.terminal

    @property
    def disposal_ready(self) -> bool:
        return (
            not self._unconfirmed
            and not self._cleanup_failed
            and not self._descriptors
            and (self._control is None or self._control.connection.fileno() == -1)
            and (self._session is None or self._session.disposal_ready)
            and (self._cleanup is None or self._cleanup.done())
        )

    def _retain_birth(self, value: object) -> ProcessBirth:
        birth = _job_birth(value)
        if self.birth is not None and self.birth != birth:
            raise ModelChannelError("Root job process birth differs on the same channel")
        self.birth = birth
        return birth

    async def open(self, input_fds: tuple[int, int]) -> JobStarted:
        if self._control is not None or self._cleanup is not None:
            raise ModelChannelError("one original job admission per channel owner")
        sizes = os.fstat(input_fds[0]).st_size, os.fstat(input_fds[1]).st_size
        deadline = self.request.deadline_mono_ns
        try:
            control = await _Control.connect(
                self.path, self.clock, self.control_max_bytes, deadline
            )
            self._control, self._unconfirmed = control, True
            await control.send_rights(
                {
                    "op": "open_job",
                    "workload": "BACKTEST_JOB",
                    "worker_request_json": self.request.canonical_bytes().decode("ascii"),
                    "cleanup_deadline_ns": self.cleanup_deadline_ns,
                },
                input_fds,
                deadline,
            )
            value, self._descriptors = await control.receive(deadline)
            birth = self._retain_birth(value)
            self._session = _ProcessSession(control, birth, self.cleanup_deadline_ns)
            self._session.raw_descriptors, self._descriptors = self._descriptors, []
            self.started = _job_started(
                value,
                self.request,
                self.cleanup_deadline_ns,
                self.control_max_bytes,
                self.max_stderr_bytes,
                sizes,
                birth,
            )
        except BaseException as error:
            try:
                await self.close(deadline_ns=self.cleanup_deadline_ns)
            except BaseException as cleanup:  # noqa: BLE001 -- Retain original admission and cleanup failures.
                raise BaseExceptionGroup(
                    "job admission and original cleanup failed", [error, cleanup]
                ) from None
            raise
        return self.started

    def take_pipes(self) -> tuple[int, int]:
        session = self._session
        if self.started is None or session is None or len(session.raw_descriptors) != _PIPE_FDS:
            raise ModelChannelError("one confirmed job response with exactly two pipes required")
        for descriptor in session.raw_descriptors:
            _pipe(descriptor, os.O_RDONLY)
        result = session.raw_descriptors[0], session.raw_descriptors[1]
        session.raw_descriptors.clear()
        return result

    async def retire(self, *, deadline_ns: int) -> None:
        if self._session is None:
            raise ModelChannelError("no received job birth to retire")
        if deadline_ns > self.cleanup_deadline_ns:
            raise ModelChannelError("job retirement cannot extend original cleanup")
        if self._retirement is None:
            self._retirement = asyncio.create_task(self._session.retire(deadline_ns))
        await _settle(self._retirement, self.clock, deadline_ns)

    async def _dispose(self, deadline_ns: int) -> None:
        failures: list[BaseException] = []
        try:
            _close_fds(self._descriptors)
        except BaseException as error:  # noqa: BLE001 -- Preserve every independent owned cleanup failure.
            failures.append(error)
        try:
            if self._session is not None:
                if self._retirement is not None:
                    try:
                        await _settle(self._retirement, self.clock, deadline_ns)
                    except BaseException as error:  # noqa: BLE001 -- Stop the original waiter before same-session disposal.
                        failures.append(error)
                        if not self._retirement.done():
                            self._retirement.cancel()
                            await asyncio.gather(self._retirement, return_exceptions=True)
                await self._session.close(deadline_ns)
                self._unconfirmed = not self._session.disposal_ready
            elif self._control is not None:
                try:
                    if self._unconfirmed:
                        self._terminal = await _abandon_process(
                            self._control,
                            deadline_ns,
                            start_op="job_started",
                            validate_start=self._retain_birth,
                            birth=self.birth,
                        )
                        self._unconfirmed = False
                finally:
                    self._control.close()
        except BaseException as error:  # noqa: BLE001 -- Retain terminal debt, without manufacturing proof.
            failures.append(error)
        if failures:
            self._cleanup_failed = True
            raise BaseExceptionGroup("job original lifecycle cleanup failed", failures)

    async def close(self, *, deadline_ns: int) -> ProcessRetired | None:
        if deadline_ns > self.cleanup_deadline_ns:
            raise ModelChannelError("job close cannot extend original cleanup")
        if self._cleanup is None:
            self._cleanup = asyncio.create_task(self._dispose(deadline_ns))
            self._cleanup.add_done_callback(_observe_cleanup)
        await _settle(self._cleanup, self.clock, deadline_ns)
        return self.terminal


class _ModelResources:
    _unconfirmed: bool
    _local_disposal_unknown: bool

    async def _abandon(self, control: _Control, deadline_ns: int) -> None:
        raise NotImplementedError

    async def _cleanup_resources(
        self,
        session: _ProcessSession | None,
        control: _Control | None,
        descriptors: list[int],
        deadline_ns: int,
    ) -> None:
        failures: list[BaseException] = []
        try:
            _close_fds(descriptors)
        except BaseException as error:  # noqa: BLE001 -- Attempt every independent local cleanup and retain each actual failure.
            self._local_disposal_unknown = True
            failures.append(error)
        try:
            if session is not None:
                try:
                    await session.close(deadline_ns)
                finally:
                    self._unconfirmed = not session.disposal_ready
            elif control is not None:
                try:
                    if self._unconfirmed:
                        await self._abandon(control, deadline_ns)
                        self._unconfirmed = False
                finally:
                    try:
                        control.close()
                    except BaseException:
                        self._local_disposal_unknown = True
                        raise
        except BaseException as error:  # noqa: BLE001 -- Attempt every independent local cleanup and retain each actual failure.
            failures.append(error)
        if len(failures) == 1:
            raise failures[0]
        if failures:
            raise BaseExceptionGroup("model resource cleanup failed", failures)


class ModelChannelOwner(_ModelResources):
    """Service lifetime; each process call borrows one new bounded Root-owned batch."""

    def __init__(
        self,
        path: Path,
        clock: Clock,
        *,
        budget: NewsBudget,
        control_max_bytes: int,
        worker_uid: int,
        retain: Callable[[RetainedModelBatch], Awaitable[None]],
        deliver: Callable[[NewsAnalystDelivery], Awaitable[None]] | None = None,
    ) -> None:
        if type(budget) is not NewsBudget:
            raise TypeError("an explicit news budget is required")
        self._path, self._clock, self._budget = path, clock, budget
        self._limit, self._uid = _positive(control_max_bytes), _positive(worker_uid)
        self._retain, self._deliver = retain, deliver
        self._task: asyncio.Task[NewsFilterBatch] | None = None
        self._retention: asyncio.Task[None] | None = None
        self._cleanup: asyncio.Task[None] | None = None
        self._session: _Session | None = None
        self._record: RetainedModelBatch | None = None
        self._unretained, self._closed = False, False
        self._unconfirmed = False
        self._local_disposal_unknown = False

    @property
    def retained(self) -> RetainedModelBatch | None:
        """Actual last completion, still accessible if its persistence owner failed."""
        return self._record

    @property
    def disposal_ready(self) -> bool:
        session = self._session
        return (
            (self._task is None or self._task.done())
            and not self._unretained
            and not self._unconfirmed
            and not self._local_disposal_unknown
            and (session is None or session.disposal_ready)
            and (self._retention is None or self._retention.done())
            and (self._cleanup is None or self._cleanup.done())
        )

    async def process(
        self,
        items: Sequence[NewsItem],
        *,
        as_of_utc_ns: int,
        deadline_ns: int,
        cleanup_deadline_ns: int,
        seen: Sequence[SeenNews] = (),
    ) -> NewsFilterBatch:
        if self._closed or not self.disposal_ready:
            raise ModelChannelError("previous model batch is active or has retained cleanup debt")
        _remaining(self._clock, deadline_ns)
        _positive(cleanup_deadline_ns)
        if cleanup_deadline_ns < deadline_ns:
            raise ValueError("cleanup deadline precedes the original batch deadline")
        if type(as_of_utc_ns) is not int or not 0 <= as_of_utc_ns <= _MAX_INT64:
            raise ValueError("original news cutoff required")
        if len(items) > self._budget.max_items or len(seen) > self._budget.max_history_items:
            raise ValueError("news batch/history exceeds its caller budget")
        if any(type(item) is not NewsItem for item in items) or any(
            type(row) is not SeenNews for row in seen
        ):
            raise TypeError("native news/history DATA required")
        self._session = None
        task = asyncio.create_task(
            self._process(
                tuple(items),
                tuple(seen),
                as_of_utc_ns,
                deadline_ns,
                cleanup_deadline_ns,
            )
        )
        self._task = task
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            task.cancel()
            await _settle(task, self._clock, cleanup_deadline_ns)
            raise

    async def _process(  # noqa: C901, PLR0912, PLR0915 -- One batch/retirement/retention lifetime preserves every independent outcome.
        self,
        items: tuple[NewsItem, ...],
        seen: tuple[SeenNews, ...],
        as_of: int,
        deadline: int,
        cleanup: int,
    ) -> NewsFilterBatch:
        control: _Control | None = None
        session: _Session | None = None
        descriptors: list[int] = []
        error: BaseException | None = None
        cleanup_error: BaseException | None = None
        batch = NewsFilterBatch(
            state="FAILED",
            delivery=NewsAnalystDelivery(as_of_utc_ns=as_of, deadline_ns=deadline, items=()),
            decisions=(),
            completed=(),
            late_observations=(),
            accepted=(),
            pending=items,
        )
        try:
            control = await _Control.connect(self._path, self._clock, self._limit, deadline)
            self._unconfirmed = True
            await control.send(
                {"op": "open", "deadline_ns": deadline, "cleanup_deadline_ns": cleanup}, deadline
            )
            value, descriptors = await control.receive(deadline)
            opened = _opened(value, self._limit, self._uid)
            session = _Session(control, opened, cleanup)
            self._session = session
            if opened.retained_results < self._budget.max_items:
                raise ModelChannelError("admitted retained capacity cannot hold this bounded batch")  # noqa: TRY301 -- Refuse the actual Root allocation before model requests.
            client = await session.attach(descriptors, self._clock)
            await client.start(deadline_ns=deadline)
            batch = await client.prefilter(budget=self._budget).process(
                items,
                as_of_utc_ns=as_of,
                deadline_ns=deadline,
                cleanup_deadline_ns=cleanup,
                seen=seen,
            )
        except (NewsFilterError, NewsFilterCancelledError) as failure:
            batch, error = failure.partial, failure
        except BaseException as failure:  # noqa: BLE001 -- Preserve cancellation/startup failure through physical cleanup and retention.
            error = failure
            if isinstance(failure, asyncio.CancelledError):
                batch = replace(batch, state="CANCELLED")
        finally:
            self._cleanup = asyncio.create_task(
                self._cleanup_resources(session, control, descriptors, cleanup)
            )
            self._cleanup.add_done_callback(_observe_cleanup)
            try:
                await _settle(self._cleanup, self._clock, cleanup)
            except BaseException as failure:  # noqa: BLE001 -- Retain physical cleanup debt beside the original batch failure.
                cleanup_error = failure
        observations: list[SentimentObservationAudit] = []
        if session is not None and session.client is not None:
            for item in items:
                if item.received_utc_ns <= as_of:
                    request = ClassificationRequest(
                        item=item,
                        model=session.opened.model,
                        as_of_utc_ns=as_of,
                        deadline_ns=deadline,
                    )
                    audit = session.client.completed(request.request_ref)
                    if audit is not None and audit not in observations:
                        observations.append(audit)
        record = RetainedModelBatch(batch, tuple(observations), error, cleanup_error)
        self._record, self._unretained = record, True

        async def persist() -> None:
            await self._retain(record)

        retention = asyncio.create_task(persist())
        self._retention = retention
        try:
            await _settle(retention, self._clock, cleanup)
        except BaseException as failure:  # noqa: BLE001 -- Persistence/cancellation never acknowledges or discards original DATA.
            failures = [row for row in (error, cleanup_error, failure) if row is not None]
            raise BaseExceptionGroup("model results require actual retention", failures) from None
        self._unretained = False
        if session is not None and session.client is not None and session.retired:
            for audit in observations:
                session.client.acknowledge(audit.request_ref)
        failures = [row for row in (error, cleanup_error) if row is not None]
        if len(failures) == 1:
            raise failures[0]
        if failures:
            raise BaseExceptionGroup("model batch and cleanup failed", failures)
        current = asyncio.current_task()
        if current is not None and current.cancelling():
            # Retention/physical cleanup survived cancellation; no subsequent delivery may start.
            raise asyncio.CancelledError
        if (
            self._deliver is not None
            and batch.delivery.items
            and self._clock.monotonic_ns() < deadline
        ):
            async with asyncio.timeout(_remaining(self._clock, deadline)):
                await self._deliver(batch.delivery)
        return batch

    async def _abandon(self, control: _Control, deadline_ns: int) -> None:
        await _abandon_process(
            control,
            deadline_ns,
            start_op="opened",
            validate_start=lambda value: _opened(value, self._limit, self._uid),
        )

    async def close(self, *, deadline_ns: int) -> None:
        """Stop new batches and observe the same owned task before service disposal."""
        self._closed = True
        task, session = self._task, self._session
        effective = (
            deadline_ns if session is None else min(deadline_ns, session.cleanup_deadline_ns)
        )
        failure: BaseException | None = None
        if task is not None and not task.done():
            task.cancel()
            try:
                await _settle(task, self._clock, effective)
            except BaseException as error:  # noqa: BLE001 -- Preserve the owned batch's original failure after service shutdown.
                failure = error
        if not self.disposal_ready:
            raise ModelChannelError("model service disposal remains unconfirmed") from failure
        if failure is not None:
            raise failure


async def _process_done(
    task: asyncio.Task[RetainedChronosCycle],
) -> RetainedChronosCycle:
    """Settle the actual operation before consulting its finish task; no new deadline."""
    while not task.done():
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            if not task.done():
                task.cancel()
    return task.result()


def _together(
    original: BaseException | None, failure: BaseException, message: str
) -> BaseException:
    if original is None or original is failure:
        return failure
    return BaseExceptionGroup(message, [original, failure])


def _observe_cycle(task: asyncio.Task[RetainedChronosCycle]) -> None:
    if not task.cancelled():
        task.exception()


class _ChronosSession(_ProcessSession):
    client: ChronosClient | None

    def __init__(self, control: _Control, opened: _ChronosOpened, cleanup_deadline_ns: int) -> None:
        super().__init__(control, opened, cleanup_deadline_ns)
        self.opened = opened

    async def attach(self, descriptors: list[int], clock: Clock) -> ChronosClient:
        row = self.opened
        return await self.attach_client(
            descriptors,
            max_response_bytes=row.max_response_bytes,
            make_client=lambda reader, writer: ChronosClient(
                reader,
                writer,
                runtime_sha256=row.runtime_sha256,
                worker_uid=row.worker_uid,
                worker_pid=row.worker_pid,
                clock=clock,
                max_request_bytes=row.max_request_bytes,
                max_response_bytes=row.max_response_bytes,
                retained_results=row.retained_results,
                retire_worker=self.retire,
            ),
        )


class _ChronosConnection:
    def __init__(self, owner: ChronosChannelOwner) -> None:
        self.owner = owner

    async def connect(self, *, deadline_ns: int, cleanup_deadline_ns: int) -> ChronosClient:
        return await self.owner.connect(
            deadline_ns=deadline_ns, cleanup_deadline_ns=cleanup_deadline_ns
        )


class ChronosChannelOwner(_ModelResources):
    """One original numeric cycle and one Root borrow, with mandatory local settlement."""

    def __init__(
        self,
        path: Path,
        clock: Clock,
        *,
        source: ChronosObservationSource | None,
        budget: ChronosCycleBudget,
        control_max_bytes: int,
        worker_uid: int,
        retain: Callable[[RetainedChronosCycle], Awaitable[None]],
    ) -> None:
        self._path, self._clock, self._budget = path, clock, budget
        self._limit, self._uid = _positive(control_max_bytes), _positive(worker_uid)
        self._retain = retain
        self._cycle = ChronosCycle(
            source, _ChronosConnection(self), clock, budget=budget, retain=self._retain_cycle
        )
        self._session: _ChronosSession | None = None
        self._control: _Control | None = None
        self._descriptors: list[int] = []
        self._task: asyncio.Task[RetainedChronosCycle] | None = None
        self._process_task: asyncio.Task[RetainedChronosCycle] | None = None
        self._operation_error: BaseException | None = None
        self._cleanup: asyncio.Task[None] | None = None
        self._record: RetainedChronosCycle | None = None
        self._cleanup_deadline_ns: int | None = None
        self._unconfirmed = self._local_disposal_unknown = self._unretained = self._closed = False

    def retained(self, cycle_ref: str) -> RetainedChronosCycle | None:
        if self._record is not None and self._record.cycle_ref == cycle_ref:
            return self._record
        return self._cycle.retained(cycle_ref)

    def acknowledge(self, cycle_ref: str) -> None:
        self._cycle.acknowledge(cycle_ref)
        if self._record is not None and self._record.cycle_ref == cycle_ref:
            self._record = None

    @property
    def retention_pending(self) -> bool:
        """In-memory completed DATA has not received its mandatory persistence ACK."""
        return self._unretained

    @property
    def error(self) -> BaseException | None:
        return self._operation_error

    @property
    def unretained_completed(self) -> tuple[ChronosResultAudit, ...]:
        """Actual client DATA if completion failed before a cycle record could be retained."""
        session = self._session
        if session is None or session.client is None:
            return ()
        return tuple(
            audit
            for reference in session.client.retained_request_refs
            if (audit := session.client.completed(reference)) is not None
        )

    @property
    def disposal_ready(self) -> bool:
        return (
            (self._task is None or self._task.done())
            and not self._unconfirmed
            and not self._local_disposal_unknown
            and not self._unretained
            and (self._session is None or self._session.disposal_ready)
            and (self._cleanup is None or self._cleanup.done())
        )

    def _begin_cleanup(self, deadline_ns: int) -> asyncio.Task[None]:
        if self._cleanup is None:
            self._cleanup = asyncio.create_task(
                self._cleanup_resources(
                    self._session, self._control, self._descriptors, deadline_ns
                )
            )
            self._cleanup.add_done_callback(_observe_cleanup)
        return self._cleanup

    async def _abandon(self, control: _Control, deadline_ns: int) -> None:
        await _abandon_process(
            control,
            deadline_ns,
            start_op="opened",
            validate_start=lambda value: _chronos_opened(value, self._limit, self._uid),
        )

    async def connect(self, *, deadline_ns: int, cleanup_deadline_ns: int) -> ChronosClient:
        if self._control is not None or self._closed:
            raise ModelChannelError("numeric connection already has an owner or is closed")
        control = await _Control.connect(self._path, self._clock, self._limit, deadline_ns)
        self._control = control
        self._unconfirmed = True
        try:
            await control.send(
                {
                    "op": "open",
                    "workload": "CHRONOS_BOLT",
                    "deadline_ns": deadline_ns,
                    "cleanup_deadline_ns": cleanup_deadline_ns,
                },
                deadline_ns,
            )
            value, self._descriptors = await control.receive(deadline_ns)
            opened = _chronos_opened(value, self._limit, self._uid)
            session = _ChronosSession(control, opened, cleanup_deadline_ns)
            self._session = session
            if opened.retained_results < self._budget.max_series:
                raise ModelChannelError("numeric retained capacity cannot hold this bounded cycle")  # noqa: TRY301 -- Refuse the original allocation before any model request.
            return await session.attach(self._descriptors, self._clock)
        except BaseException as failure:
            try:
                await _settle(
                    self._begin_cleanup(cleanup_deadline_ns), self._clock, cleanup_deadline_ns
                )
            except BaseException as cleanup:  # noqa: BLE001 -- Both admission and independent custody debt remain visible.
                raise BaseExceptionGroup(
                    "numeric open and cleanup failed", [failure, cleanup]
                ) from None
            raise

    async def _retain_cycle(self, record: RetainedChronosCycle) -> None:
        # ChronosCycle has already closed its actual client. Settle the SAME
        # session's independent read/control handles before persistence can ACK.
        cleanup_error = record.cleanup_error
        try:
            await _settle(
                self._begin_cleanup(record.cleanup_deadline_ns),
                self._clock,
                record.cleanup_deadline_ns,
            )
        except BaseException as failure:  # noqa: BLE001 -- Completed/late DATA still reaches the actual retention owner with local debt.
            cleanup_error = (
                failure
                if cleanup_error is None
                else BaseExceptionGroup(
                    "numeric client and session cleanup failed", [cleanup_error, failure]
                )
            )
        actual = (
            record
            if cleanup_error is record.cleanup_error
            else replace(record, cleanup_error=cleanup_error)
        )
        self._record = actual
        self._unretained = True
        # Cleanup settlement may consume the cycle timeout's cancellation. The
        # callback still owns only the SAME original absolute cleanup deadline.
        async with asyncio.timeout(_remaining(self._clock, record.cleanup_deadline_ns)):
            await self._retain(actual)
        self._unretained = False
        if cleanup_error is not None:
            raise cleanup_error

    async def _finish_cycle(
        self,
        process: asyncio.Task[RetainedChronosCycle],
        *,
        cycle_ref: str,
        cleanup_deadline_ns: int,
    ) -> RetainedChronosCycle:
        record: RetainedChronosCycle | None = None
        failure: BaseException | None = None
        try:
            # This is the SAME actual process task, not a caller's timed-out
            # observation. Collection must finish before None can mean anything.
            record = await _process_done(process)
        except BaseException as error:  # noqa: BLE001 -- The actual process/source error remains visible through cleanup.
            failure = error
        try:
            await self._cycle.quiesce()
        except BaseException as finish:  # noqa: BLE001 -- Observe the original retained finish result/error, never replace its lifetime.
            failure = _together(failure, finish, "numeric process and finish failed")
        saved = self._cycle.retained(cycle_ref)
        if saved is not None and (self._record is None or self._record.cycle_ref != cycle_ref):
            self._record = saved
            self._unretained = True
        if saved is None and self._session is not None:
            # A process failure before record construction cannot erase actual
            # client completions or authorize reuse without their retention.
            self._unretained = True
        try:
            # The original cycle finish/client.close is now settled. Its retain
            # bridge may already have disposed this SAME session; otherwise this
            # retained task still closes it even after observer deadline expiry.
            await asyncio.shield(self._begin_cleanup(cleanup_deadline_ns))
        except BaseException as cleanup:  # noqa: BLE001 -- Retain independent local debt and the original process/finish failure.
            actual = self.retained(cycle_ref)
            if actual is not None and actual.cleanup_error is not cleanup:
                debt = (
                    cleanup
                    if actual.cleanup_error is None
                    else BaseExceptionGroup(
                        "numeric cycle and local cleanup failed", [actual.cleanup_error, cleanup]
                    )
                )
                self._record = replace(actual, cleanup_error=debt)
            failure = _together(failure, cleanup, "numeric operation and local cleanup failed")
        self._operation_error = failure
        if failure is not None:
            raise failure
        if record is None:
            raise ModelChannelError("numeric cycle returned no original result")
        return record

    async def process(
        self,
        series: tuple[ChronosSeries, ...],
        *,
        cycle_ref: str,
        as_of_exch_ms: int,
        cutoff_utc_ns: int,
        deadline_ns: int,
        cleanup_deadline_ns: int,
    ) -> RetainedChronosCycle:
        if self._closed or not self.disposal_ready:
            raise ModelChannelError("previous numeric cycle has retained operation or cleanup debt")
        if self._cycle.retained(cycle_ref) is not None:
            raise ValueError("numeric cycle already has its original retained record")
        _remaining(self._clock, deadline_ns)
        _positive(cleanup_deadline_ns)
        if cleanup_deadline_ns < deadline_ns:
            raise ValueError("cleanup deadline precedes the original numeric deadline")
        self._session = self._control = None
        self._descriptors = []
        self._cleanup = None
        self._cleanup_deadline_ns = cleanup_deadline_ns
        self._operation_error = None
        operation = asyncio.create_task(
            self._cycle.process(
                series,
                cycle_ref=cycle_ref,
                as_of_exch_ms=as_of_exch_ms,
                cutoff_utc_ns=cutoff_utc_ns,
                deadline_ns=deadline_ns,
                cleanup_deadline_ns=cleanup_deadline_ns,
            )
        )
        self._process_task = operation
        task = asyncio.create_task(
            self._finish_cycle(
                operation, cycle_ref=cycle_ref, cleanup_deadline_ns=cleanup_deadline_ns
            )
        )
        self._task = task
        task.add_done_callback(_observe_cycle)
        try:
            async with asyncio.timeout(_remaining(self._clock, cleanup_deadline_ns)):
                return await asyncio.shield(task)
        except TimeoutError:
            operation.cancel()
            raise
        except asyncio.CancelledError as cancellation:
            operation.cancel()
            try:
                await _settle(task, self._clock, cleanup_deadline_ns)
            except asyncio.CancelledError:
                pass
            except BaseException as finish:  # noqa: BLE001 -- Preserve caller cancellation and independent original cleanup debt together.
                raise BaseExceptionGroup(
                    "numeric cancellation and finish failed", [cancellation, finish]
                ) from None
            raise

    async def close(self, *, deadline_ns: int) -> None:
        self._closed = True
        original = self._cleanup_deadline_ns
        effective = deadline_ns if original is None else min(deadline_ns, original)
        failure: BaseException | None = None
        task = self._task
        if task is not None and not task.done():
            operation = self._process_task
            if operation is not None and not operation.done():
                operation.cancel()
            try:
                await _settle(task, self._clock, effective)
            except BaseException as error:  # noqa: BLE001 -- Keep original numeric/source failures while closing independent custody.
                failure = error
        cleanup = self._cleanup
        if cleanup is not None and not cleanup.done():
            try:
                await _settle(cleanup, self._clock, effective)
            except BaseException as error:  # noqa: BLE001 -- Cleanup remains retained even after the observer's immutable deadline.
                failure = (
                    error
                    if failure is None
                    else BaseExceptionGroup(
                        "numeric operation and cleanup failed", [failure, error]
                    )
                )
        if not self.disposal_ready:
            raise ModelChannelError("numeric service disposal remains unconfirmed") from failure
        if failure is not None:
            raise failure
