"""Blocking Core transport port backed by the original Core async ModelChannel.

The existing service loop owns all control I/O. Run LabBacktestTransport in an
owned Core worker while that loop remains live. Only a completion wake pipe is
new here; Root creates/retires workers and the original channel parses every FD
and terminal frame. No Root thread pool, launcher or peer receiver is introduced.
"""

from __future__ import annotations

import asyncio
import os
import selectors
import threading
from contextlib import suppress
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.learn.lab.process import (
    BacktestDeadlines,
    BacktestOwnerCloseError,
    BacktestOwnerOpenError,
    CancellationSignal,
    ModelRetired,
    ModelStarted,
    OpenedBacktest,
    WorkerPipeConsumer,
)
from trader.sys.service.model_channel import BacktestChannelOwner, _close_fds, _remaining, _settle
from trader_domain.lab_vocab import INT64_MAX

if TYPE_CHECKING:
    from concurrent.futures import Future
    from pathlib import Path

    from trader.learn.lab.process import RegisteredJobInputs
    from trader_domain.clock import Clock
    from trader_domain.lab_worker import WorkerRequest


@dataclass(frozen=True, slots=True)
class ChannelBudget:
    control_max_bytes: int
    max_stderr_bytes: int
    cleanup_deadline_ns: int

    def __post_init__(self) -> None:
        if any(
            type(value) is not int or not 0 < value <= INT64_MAX
            for value in (
                self.control_max_bytes,
                self.max_stderr_bytes,
                self.cleanup_deadline_ns,
            )
        ):
            raise ValueError("original channel allocations and absolute cleanup deadline required")


class ModelChannelBacktestOwner:
    """OfficialBacktestOwner on the same original IPC; no additional control authority."""

    def __init__(
        self,
        path: Path,
        clock: Clock,
        loop: asyncio.AbstractEventLoop,
        *,
        request: WorkerRequest,
        budget: ChannelBudget,
    ) -> None:
        self.request = request
        BacktestDeadlines(
            request.deadline_mono_ns, request.delivery_deadline_mono_ns, budget.cleanup_deadline_ns
        )
        self.clock, self.loop, self.budget = clock, loop, budget
        self.channel = BacktestChannelOwner(
            path,
            clock,
            request=self.request,
            cleanup_deadline_ns=budget.cleanup_deadline_ns,
            control_max_bytes=budget.control_max_bytes,
            max_stderr_bytes=budget.max_stderr_bytes,
        )
        self._wake = CancellationSignal()
        self._notice_done = threading.Event()
        self._notice_error: BaseException | None = None
        self._leases: list[int] = []
        self._opening: Future[OpenedBacktest] | None = None
        self._open_task: asyncio.Task[OpenedBacktest] | None = None
        self._retirement: Future[None] | None = None
        self._closing: Future[object] | None = None
        self._consumer: WorkerPipeConsumer | None = None
        self._delivered = False
        self._closed = False
        self._wake_close_attempted = False
        self._wake_close_error: BaseException | None = None
        self._open_failed = False
        self._pipe_disposal_unknown = False

    @property
    def birth(self) -> ModelStarted | None:
        value = self.channel.birth
        return (
            None
            if value is None
            else ModelStarted(
                generation=value.generation,
                worker_pid=value.worker_pid,
                requested_uid=self.request.resources.uid,
            )
        )

    @property
    def terminal(self) -> ModelRetired | None:
        value = self.channel.terminal
        return (
            None
            if value is None
            else ModelRetired(
                generation=value.generation,
                worker_pid=value.worker_pid,
                complete=True,
            )
        )

    @property
    def disposal_ready(self) -> bool:
        return (
            self._closed
            and not self._leases
            and not self._pipe_disposal_unknown
            and self._closing is not None
            and self._closing.done()
            and self.channel.disposal_ready
        )

    def _worker_only(self) -> None:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            if not self.loop.is_running() or self.loop.is_closed():
                raise RuntimeError("original Core service loop must remain live") from None
        else:
            raise RuntimeError("blocking backtest transport must run in its owned Core worker")

    def _wait[T](self, future: Future[T], deadline_ns: int) -> T:
        if future.done():
            return future.result()
        return future.result(timeout=_remaining(self.clock, deadline_ns))

    async def _open_owned(self) -> OpenedBacktest:
        self._open_task = asyncio.current_task()
        try:
            started = await self.channel.open((self._leases[0], self._leases[1]))
            descriptors = self.channel.take_pipes()
            try:
                self._consumer = WorkerPipeConsumer(
                    self.request,
                    descriptors[0],
                    descriptors[1],
                    max_stderr_bytes=self.budget.max_stderr_bytes,
                    cleanup_deadline_mono_ns=self.budget.cleanup_deadline_ns,
                )
            except BaseExceptionGroup:
                self._pipe_disposal_unknown = True  # Constructor retained an actual FD-close error.
                raise
            return OpenedBacktest(
                ModelStarted(
                    generation=started.generation,
                    worker_pid=started.worker_pid,
                    requested_uid=started.requested_uid,
                ),
                self._consumer,
            )
        finally:
            _close_fds(self._leases)

    def open(
        self,
        inputs: RegisteredJobInputs,
        *,
        deadline_ns: int,
        delivery_deadline_ns: int,
        cleanup_deadline_ns: int,
    ) -> OpenedBacktest:
        self._worker_only()
        if self._opening is not None or self._closing is not None:
            raise RuntimeError("one original channel admission per transport owner")
        if (
            inputs.job.digest() != self.request.job_sha256
            or inputs.recipe.sha256 != self.request.recipe_sha256
            or inputs.deadline_utc_ns != self.request.deadline_utc_ns
            or deadline_ns != self.request.deadline_mono_ns
            or delivery_deadline_ns != self.request.delivery_deadline_mono_ns
            or cleanup_deadline_ns != self.budget.cleanup_deadline_ns
        ):
            raise ValueError(
                "channel request differs from registered inputs or immutable deadlines"
            )
        try:
            # Retain real kernel references if the blocking observer leaves before async send.
            self._leases.append(os.dup(inputs.job_fd))
            self._leases.append(os.dup(inputs.recipe.descriptor))
            self._opening = asyncio.run_coroutine_threadsafe(self._open_owned(), self.loop)
        except BaseException:
            _close_fds(self._leases)
            raise
        try:
            result = self._wait(self._opening, deadline_ns)
        except BaseException as error:
            self._open_failed = True
            raise BacktestOwnerOpenError(error, self.birth) from error
        self._delivered = True
        return result

    def _notify(self, _future: Future[None]) -> None:
        try:
            self._wake.cancel()
        except BaseException as error:  # noqa: BLE001 -- Retain completion-notice debt beside original retirement.
            self._notice_error = error
        finally:
            self._notice_done.set()

    def retire(self, *, generation: int, worker_pid: int, deadline_ns: int) -> None:
        self._worker_only()
        birth = self.channel.birth
        if (
            birth is None
            or (generation, worker_pid) != (birth.generation, birth.worker_pid)
            or deadline_ns != self.budget.cleanup_deadline_ns
        ):
            raise ValueError("retirement identifies the same original birth and cleanup deadline")
        if self._retirement is None:
            self._retirement = asyncio.run_coroutine_threadsafe(
                self.channel.retire(deadline_ns=deadline_ns), self.loop
            )
            self._retirement.add_done_callback(self._notify)

    def fileno(self) -> int:
        return self._wake.descriptor

    def events(self) -> int:
        return selectors.EVENT_READ

    def event(self, mask: int) -> ModelRetired | None:
        if not mask & selectors.EVENT_READ:
            return None
        try:
            os.read(self._wake.descriptor, 1)
        except BlockingIOError:
            return None
        if self._retirement is None or not self._retirement.done():
            return None
        self._retirement.result()  # The original _Session validated the actual terminal frame.
        if self.terminal is None:
            raise RuntimeError("original retirement ended without its actual proof")
        return self.terminal

    async def _close_owned(self) -> object:
        if self._open_task is not None:
            # Its original failure is retained; finish the actual coroutine before disposal.
            with suppress(BaseException):
                await _settle(self._open_task, self.clock, self.budget.cleanup_deadline_ns)
            if not self._open_task.done():
                self._open_task.cancel()
                await asyncio.gather(self._open_task, return_exceptions=True)
        failures: list[BaseException] = []
        if not self._delivered and self._consumer is not None:
            try:
                self._consumer.close()
            except BaseException as error:  # noqa: BLE001 -- Original channel close remains mandatory.
                self._pipe_disposal_unknown = True
                failures.append(error)
        try:
            result = await self.channel.close(deadline_ns=self.budget.cleanup_deadline_ns)
        except BaseException as error:  # noqa: BLE001 -- Retain independent local/control failures.
            failures.append(error)
        else:
            if not failures:
                return result
        raise BaseExceptionGroup("original channel and undelivered pipes cleanup failed", failures)

    def _join_notice(self) -> None:
        if self._retirement is not None and not self._notice_done.is_set():
            timeout = _remaining(self.clock, self.budget.cleanup_deadline_ns)
            if not self._notice_done.wait(timeout):
                raise TimeoutError("original retirement completion callback remains active")

    def close(self) -> ModelRetired | None:
        self._worker_only()
        causes: list[BaseException] = []
        local_disposed = True
        if self._consumer is not None:
            try:
                self._consumer.close()
            except BaseException as error:  # noqa: BLE001 -- Original IPC disposal must still run.
                self._pipe_disposal_unknown = True
                local_disposed = False
                causes.append(error)
        if self._closing is None:
            self._closing = asyncio.run_coroutine_threadsafe(self._close_owned(), self.loop)
        try:
            self._wait(self._closing, self.budget.cleanup_deadline_ns)
        except BaseException as error:  # noqa: BLE001 -- Preserve actual birth/terminal if cleanup partly failed.
            local_disposed = False
            causes.append(error)
        try:
            self._join_notice()
        except BaseException as error:  # noqa: BLE001 -- Never close an FD beneath its live writer.
            local_disposed = False
            causes.append(error)
        if self._notice_error is not None:
            causes.append(self._notice_error)
        if not self._wake_close_attempted and (
            self._retirement is None or self._notice_done.is_set()
        ):
            self._wake_close_attempted = True
            try:
                self._wake.close()
                self._closed = True
            except BaseException as error:  # noqa: BLE001 -- Preserve owned notice-pipe cleanup debt.
                self._wake_close_error = error
                local_disposed = False
        if self._wake_close_error is not None:
            causes.append(self._wake_close_error)
            local_disposed = False
        local_disposed = (
            local_disposed and self.channel.disposal_ready and not self._pipe_disposal_unknown
        )
        if causes or self._open_failed or self._pipe_disposal_unknown:
            raise BacktestOwnerCloseError(
                tuple(causes),
                birth=self.birth,
                retired=self.terminal,
                local_disposed=local_disposed,
            )
        return self.terminal
