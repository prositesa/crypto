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
from typing import TYPE_CHECKING, Final

from trader.intel.model_client import ModelClient
from trader.intel.news_sentiment import (
    NewsFilterBatch,
    NewsFilterCancelledError,
    NewsFilterError,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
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
_PIPE_FDS: Final = 2
_SHA256_HEX_LENGTH: Final = 64

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Sequence
    from pathlib import Path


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


class _Session:
    def __init__(self, control: _Control, opened: _Opened, cleanup_deadline_ns: int) -> None:
        self.control, self.opened = control, opened
        self.cleanup_deadline_ns = cleanup_deadline_ns
        self.client: ModelClient | None = None
        self.read_transport: asyncio.ReadTransport | None = None
        self._read_closed: asyncio.Future[None] | None = None
        self._local_cleanup: asyncio.Task[None] | None = None
        self.retired = False

    async def attach(self, descriptors: list[int], clock: Clock) -> ModelClient:
        if len(descriptors) != _PIPE_FDS:
            raise ModelChannelError("Root must transfer exactly two model descriptors")
        _pipe(descriptors[0], os.O_RDONLY)
        _pipe(descriptors[1], os.O_WRONLY)
        loop = asyncio.get_running_loop()
        reader = asyncio.StreamReader(limit=self.opened.max_response_bytes)
        read_file = os.fdopen(descriptors.pop(0), "rb", buffering=0)
        protocol = _ReadPipeProtocol(reader)
        self._read_closed = protocol.closed
        try:
            transport, _protocol = await loop.connect_read_pipe(lambda: protocol, read_file)
        except BaseException:
            read_file.close()
            self._read_closed = None  # No transport was installed to produce connection_lost.
            raise
        self.read_transport = transport
        write_file = os.fdopen(descriptors.pop(0), "wb", buffering=0)
        try:
            write_reader = asyncio.StreamReader(limit=self.opened.max_response_bytes)
            write_protocol = asyncio.StreamReaderProtocol(write_reader)
            write_transport, _write_protocol = await loop.connect_write_pipe(
                lambda: write_protocol, write_file
            )
        except BaseException:
            write_file.close()
            raise
        writer = asyncio.StreamWriter(write_transport, write_protocol, None, loop)
        row = self.opened
        client = ModelClient(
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
        )
        self.client = client
        return client

    def _proof(self, frame: tuple[object, list[int]]) -> None:
        value, descriptors = frame
        try:
            if (
                descriptors
                or type(value) is not dict
                or value
                != {
                    "op": "retired",
                    "generation": self.opened.generation,
                    "worker_pid": self.opened.worker_pid,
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
                        "generation": self.opened.generation,
                        "worker_pid": self.opened.worker_pid,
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
            and self.control.connection.fileno() == -1
            and (self._read_closed is None or self._read_closed.done())
            and (self.client is None or self.client.local_closed)
            and (self._local_cleanup is None or self._local_cleanup.done())
        )

    async def _dispose_local(self) -> None:
        try:
            if self.read_transport is not None:
                self.read_transport.close()
        finally:
            self.control.close()
        if self._read_closed is not None:
            await asyncio.shield(self._read_closed)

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


class ModelChannelOwner:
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

    async def _cleanup_resources(
        self,
        session: _Session | None,
        control: _Control | None,
        descriptors: list[int],
        deadline_ns: int,
    ) -> None:
        failures: list[BaseException] = []
        try:
            _close_fds(descriptors)
        except BaseException as error:  # noqa: BLE001 -- Attempt every independent local cleanup and retain each actual failure.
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
                    control.close()
        except BaseException as error:  # noqa: BLE001 -- Attempt every independent local cleanup and retain each actual failure.
            failures.append(error)
        if len(failures) == 1:
            raise failures[0]
        if failures:
            raise BaseExceptionGroup("model resource cleanup failed", failures)

    async def _abandon(self, control: _Control, deadline_ns: int) -> None:
        # No generation has been accepted: EOF asks the same authenticated Root owner
        # to retire its own child; Core keeps the read half for genuine terminal proof.
        control.connection.shutdown(socket.SHUT_WR)
        while True:
            value, descriptors = await control.receive(deadline_ns)
            try:
                if type(value) is not dict:
                    raise ModelChannelError("Root open cleanup response is malformed")
                if value.get("op") == "opened":
                    _opened(value, self._limit, self._uid)
                    continue
                if set(value) != {"op", "generation", "worker_pid", "complete"} or (
                    value["op"] != "retired" or value["complete"] is not True
                ):
                    raise ModelChannelError("Root open cleanup lacks physical terminal proof")
                _positive(value["generation"])
                if value["worker_pid"] is not None:
                    _positive(value["worker_pid"])
                return
            finally:
                _close_fds(descriptors)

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
