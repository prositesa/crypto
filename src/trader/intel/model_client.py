"""FinBERT ClassificationPort over one supervisor-owned bounded JSONL connection.

Core never imports an inference runtime or starts a privileged process. The
supervisor supplies the streams, expected identity and a physical retirement
callback. A cancelled waiter never cancels the owned response reader: complete
results remain available until their caller explicitly acknowledges them.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from trader.intel.news_sentiment import NewsSentimentPrefilter
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_S
from trader_domain.news_sentiment import (
    LogitObservation,
    ModelWorkerFault,
    ModelWorkerReady,
    model_worker_response_from_record,
    observation_audit,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from trader_domain.clock import Clock
    from trader_domain.news_sentiment import (
        ClassificationRequest,
        NewsBudget,
        SentimentModel,
        SentimentObservationAudit,
    )


class ModelClientError(RuntimeError):
    """Worker or transport failure; raw news and worker exception text stay private."""


@dataclass(slots=True)
class _Request:
    task: asyncio.Task[LogitObservation] = field(init=False)
    observation: LogitObservation | None = None
    audit: SentimentObservationAudit | None = None
    error: BaseException | None = None
    retired: bool = False


class ModelClient:
    """One in-flight request and an explicitly bounded retained-result collection.

    ``retire_worker(deadline_ns)`` must confirm actual worker/session/pipe
    retirement, not a sent signal. A failure stays visible and prevents reuse.
    The supplied UID/PID must come from the serving supervisor; a JSON readiness
    declaration alone is not OS authentication or runtime qualification.
    """

    def __init__(  # noqa: PLR0913 -- Original connection, allocations and ownership are explicit.
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        *,
        model: SentimentModel,
        runtime_sha256: str,
        worker_uid: int,
        worker_pid: int,
        clock: Clock,
        max_request_bytes: int,
        max_response_bytes: int,
        retained_results: int,
        retire_worker: Callable[[int], Awaitable[None]],
    ) -> None:
        for value in (max_request_bytes, max_response_bytes, retained_results, worker_pid):
            if type(value) is not int or value <= 0:
                raise ValueError("positive native worker allocations and PID are required")
        if type(worker_uid) is not int or worker_uid <= 0:
            raise ValueError("an explicit non-root worker UID is required")
        self._reader, self._writer = reader, writer
        self._model, self._runtime = model, runtime_sha256
        self._uid, self._pid, self._clock = worker_uid, worker_pid, clock
        self._request_limit, self._response_limit = max_request_bytes, max_response_bytes
        self._capacity, self._retire_worker = retained_results, retire_worker
        self._requests: dict[str, _Request] = {}
        self._active: str | None = None
        self._ready: ModelWorkerReady | None = None
        self._closed = False
        self._worker_retired = False
        self._physical_retired = False
        self._local_closed = False
        self._pipe_closing: asyncio.Task[None] | None = None
        self._pipe_error: BaseException | None = None
        self._broken = False
        self._starting = False

    def _remaining(self, deadline_ns: int) -> float:
        if type(deadline_ns) is not int:
            raise TypeError("the original deadline must be integer nanoseconds")
        remaining = deadline_ns - self._clock.monotonic_ns()
        if remaining <= 0:
            raise TimeoutError("original model deadline expired")
        return remaining / NS_PER_S

    async def _line(self) -> object:
        # No readuntil-sized allocation depending on a foreign StreamReader limit.
        data = bytearray()
        while len(data) <= self._response_limit:
            piece = await self._reader.read(1)
            if not piece:
                raise ModelClientError("worker response ended before a complete frame")
            if piece == b"\n":
                return loads_strict(bytes(data))
            data.extend(piece)
        raise ModelClientError("worker response exceeds its explicit byte bound")

    async def start(self, *, deadline_ns: int) -> ModelWorkerReady:
        """Consume actual readiness from the already-launched worker once."""
        if self._closed or self._broken or self._starting or self._ready is not None:
            raise ModelClientError("worker readiness is not available for another start")
        self._starting = True
        try:
            async with asyncio.timeout(self._remaining(deadline_ns)):
                ready = ModelWorkerReady.from_record(await self._line())
            self._check_ready(ready)
        except BaseException:
            self._broken = True
            raise
        else:
            self._ready = ready
            return ready
        finally:
            self._starting = False

    def _check_ready(self, ready: ModelWorkerReady) -> None:
        if (
            ready.model != self._model
            or ready.runtime_sha256 != self._runtime
            or ready.worker_uid != self._uid
            or ready.worker_pid != self._pid
            or ready.max_request_bytes != self._request_limit
            or ready.max_response_bytes != self._response_limit
        ):
            raise ModelClientError("worker readiness differs from its serving identity")

    def prefilter(self, *, budget: NewsBudget) -> NewsSentimentPrefilter:
        """Build the actual existing Core news flow over this ready transport."""
        if self._ready is None or self._closed or self._broken:
            raise ModelClientError("the actual worker must be ready before Core composition")
        return NewsSentimentPrefilter(self, self._model, self._clock, budget=budget)

    async def _exchange(self, request: ClassificationRequest, entry: _Request) -> LogitObservation:
        try:
            payload = self._payload(request)
            self._writer.write(payload + b"\n")
            await self._writer.drain()
            response = self._response(request, await self._line())
            entry.observation = response
            audit = observation_audit(
                request,
                response,
                returned_utc_ns=self._clock.now_utc_ns(),
                returned_mono_ns=self._clock.monotonic_ns(),
            )
        except BaseException as error:
            self._broken = True
            entry.error = error
            raise
        else:
            entry.audit = audit
            return response

    def _payload(self, request: ClassificationRequest) -> bytes:
        payload = canonical_bytes(request.to_record())
        if len(payload) > self._request_limit:
            raise ValueError("classification request exceeds its explicit byte bound")
        return payload

    def _response(self, request: ClassificationRequest, value: object) -> LogitObservation:
        response = model_worker_response_from_record(value)
        if isinstance(response, ModelWorkerFault):
            if response.request_ref != request.request_ref:
                raise ModelClientError("worker error belongs to another request")
            raise ModelClientError(f"worker classification failed: {response.code}")
        if response.runtime_sha256 != self._runtime:
            raise ModelClientError("worker response changed runtime identity")
        return response

    async def classify(self, request: ClassificationRequest) -> LogitObservation:
        """Send the original request once; cancellation retains the owned response task."""
        if self._ready is None or self._closed or self._broken:
            raise ModelClientError("worker is not ready for classification")
        if request.model != self._model:
            raise ValueError("request model differs from the loaded worker")
        if self._active is not None:
            raise ModelClientError("the previous request must be retired first")
        if request.request_ref in self._requests:
            raise ModelClientError("request already has a retained result")
        if len(self._requests) >= self._capacity:
            raise ModelClientError("completed results require caller acknowledgement")
        remaining = self._remaining(request.deadline_ns)
        entry = _Request()
        self._requests[request.request_ref] = entry
        self._active = request.request_ref
        task = asyncio.create_task(self._exchange(request, entry))
        entry.task = task
        try:
            async with asyncio.timeout(remaining):
                return await asyncio.shield(task)
        except (asyncio.CancelledError, TimeoutError):
            if task.done() and not task.cancelled():
                return task.result()
            raise

    def completed(self, request_ref: str) -> SentimentObservationAudit | None:
        """An actual complete response, including after cancellation/deadline."""
        entry = self._requests.get(request_ref)
        return None if entry is None else entry.audit

    def acknowledge(self, request_ref: str) -> None:
        """Release only a retired request after its caller retained the result/error."""
        entry = self._requests[request_ref]
        if not entry.retired or not entry.task.done():
            raise ModelClientError("unretired request cannot be acknowledged")
        del self._requests[request_ref]

    async def _finish_pipe(self) -> None:
        try:
            await self._writer.wait_closed()
        except OSError as error:
            # StreamWriter reports its transport's original loss after connection_lost.
            # The local pipe is terminal; this is not a Root reaping witness.
            self._pipe_error = error
        except BaseException as error:
            self._pipe_error = error
            raise
        self._local_closed = True
        self._worker_retired = self._physical_retired

    @staticmethod
    def _observe_pipe(task: asyncio.Task[None]) -> None:
        if not task.cancelled():
            task.exception()  # The owned task and its actual failure remain retained above.

    async def _close_local(self, deadline_ns: int) -> None:
        self._closed = True
        self._writer.close()
        if self._pipe_closing is None:
            self._pipe_closing = asyncio.create_task(self._finish_pipe())
            self._pipe_closing.add_done_callback(self._observe_pipe)
        async with asyncio.timeout(self._remaining(deadline_ns)):
            await asyncio.shield(self._pipe_closing)
        if self._pipe_error is not None and not (
            isinstance(self._pipe_error, OSError)
            and any(isinstance(entry.error, OSError) for entry in self._requests.values())
        ):
            raise self._pipe_error

    async def _close(self, deadline_ns: int) -> None:
        self._closed = True
        # The owner has the actual child/session. No Core UID change or process guess.
        try:
            async with asyncio.timeout(self._remaining(deadline_ns)):
                await self._retire_worker(deadline_ns)
                self._physical_retired = True
        except BaseException as original:
            try:
                await self._close_local(deadline_ns)
            except BaseException as cleanup:  # noqa: BLE001 -- Preserve both physical retirement and local closure failures.
                raise BaseExceptionGroup(
                    "model retirement and local closure failed", [original, cleanup]
                ) from None
            raise
        else:
            await self._close_local(deadline_ns)
            self._worker_retired = self._local_closed

    @property
    def local_closed(self) -> bool:
        """The local writer reached connection_lost, independently of Root retirement."""
        return self._local_closed

    @property
    def worker_retired(self) -> bool:
        """True only after the owner and pipe closure actually completed."""
        return self._worker_retired

    async def retire(self, request_ref: str, *, deadline_ns: int) -> None:
        """Confirm request retirement; unfinished work requires the real serving owner."""
        entry = self._requests.get(request_ref)
        if entry is None:
            raise ModelClientError("unknown request cannot claim retirement")
        if entry.retired:
            return
        self._remaining(deadline_ns)
        if not entry.task.done() or self._broken:
            await self._close(deadline_ns)
        async with asyncio.timeout(self._remaining(deadline_ns)):
            try:
                await asyncio.shield(entry.task)
            except (ModelClientError, ValueError, EOFError, OSError):
                # The original request fault remains retained; successful physical/local
                # retirement is a separate fact, including real pipe/socket failures.
                if not self._worker_retired:
                    raise
        entry.retired = True
        if self._active == request_ref:
            self._active = None

    async def close(self, *, deadline_ns: int) -> None:
        """Retire the supervised connection while retaining all completed observations."""
        try:
            if self._active is not None:
                await self.retire(self._active, deadline_ns=deadline_ns)
            if not self._worker_retired:
                await self._close(deadline_ns)
        except BaseException as original:
            try:
                await self._close_local(deadline_ns)
            except BaseException as cleanup:
                if cleanup is original:
                    raise
                raise BaseExceptionGroup(
                    "model close and local closure failed", [original, cleanup]
                ) from None
            raise
        else:
            await self._close_local(deadline_ns)
