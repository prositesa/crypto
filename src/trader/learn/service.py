"""Owned wake/lifetime for the existing learning runtime and original outboxes.

The composition root supplies each NEW drain's admission from its original
budget owner, and supervises the task returned by start(). A wake is transient;
all work and restart positions remain in the original PAPER/Core outboxes.
No timer, scheduler, durable queue or Store is opened here. The native owner
must call notify_after_commit only after actual FULL, and close this borrower
before either shared writer. A returned batch never establishes readiness.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.learn.memory.autopsy_ai import _settle_write
from trader.learn.memory.native_store import original_deadline
from trader.store.repos.events import MAX_EVENT_BATCH
from trader_domain.lab_vocab import INT64_MAX

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.learn.runtime import LearningBatch, LearningRuntime


@dataclass(frozen=True, slots=True)
class LearningAdmission:
    deadline_ns: int
    limit: int

    def __post_init__(self) -> None:
        if type(self.deadline_ns) is not int or not 0 <= self.deadline_ns <= INT64_MAX:
            raise ValueError("LEARNING_SERVICE_DEADLINE_REQUIRED")
        if type(self.limit) is not int or not 1 <= self.limit <= MAX_EVENT_BATCH:
            raise ValueError("LEARNING_SERVICE_BATCH_BOUNDS_REQUIRED")


class LearningService:
    def __init__(
        self,
        runtime: LearningRuntime,
        *,
        admit: Callable[[], LearningAdmission],
        on_batch: Callable[[LearningBatch], None],
    ) -> None:
        self.runtime, self._admit, self._on_batch = runtime, admit, on_batch
        self._loop: asyncio.AbstractEventLoop | None = None
        self._wake: asyncio.Event | None = None
        self._worker: asyncio.Task[None] | None = None
        self._retirement: asyncio.Task[None] | None = None
        self._closed = False
        self._failure: BaseException | None = None

    @property
    def failure(self) -> BaseException | None:
        """The original task failure, not a rewritten HOLD or trading state."""
        return self._failure

    def _observe(self, task: asyncio.Task[None]) -> None:
        if not task.cancelled():
            self._failure = task.exception()

    def start(self) -> asyncio.Task[None]:
        """Return the actual task for the existing service supervisor to retain."""
        if self._closed or self._worker is not None:
            raise RuntimeError("LEARNING_SERVICE_LIFETIME_ALREADY_STARTED_OR_CLOSED")
        self._loop = asyncio.get_running_loop()
        self._wake = asyncio.Event()
        self._wake.set()  # Replay original cursors even if every earlier wake was lost.
        self._worker = self._loop.create_task(self._run(self._wake), name="learning-service")
        self._worker.add_done_callback(self._observe)
        return self._worker

    def notify_after_commit(self) -> None:
        """Thread-safe notification only; it acknowledges no durable publication.

        Before start/after close the original outboxes still retain every event.
        The owner's lifetime must retire us before closing the borrowed loop.
        """
        loop = self._loop
        if self._closed or loop is None:
            return
        loop.call_soon_threadsafe(self._notify)

    def _notify(self) -> None:
        if not self._closed and self._wake is not None:
            self._wake.set()

    async def _run(self, wake: asyncio.Event) -> None:
        while not self._closed:
            await wake.wait()
            wake.clear()
            admission = self._admit()
            original_deadline(self.runtime.repository.clock, admission.deadline_ns)
            previous: tuple[int, int] | None = None
            while not self._closed:
                result = await self.runtime.run_once(
                    deadline_ns=admission.deadline_ns, limit=admission.limit
                )
                self._on_batch(result)
                # A held training event keeps its original cursor. Unavailable
                # Autopsy/adaptation owners do not stop an advancing LE4 source.
                if result.training.held_event_id is not None:
                    break
                advanced = (result.training.through, result.autopsy_through)
                pending = await self.runtime.has_pending(deadline_ns=admission.deadline_ns)
                if not pending:
                    break
                if advanced == previous:
                    if result.holds:
                        # Only blocked durable work remains; await a genuine wake.
                        break
                    raise RuntimeError("LEARNING_SERVICE_ORIGINAL_CURSOR_DID_NOT_ADVANCE")
                previous = advanced
                # Every continuation of this drain keeps the SAME admission.

    async def _retire(self) -> None:
        errors: list[BaseException] = []
        worker = self._worker
        if worker is not None:
            if not worker.done():
                worker.cancel()
            try:
                await worker
            except asyncio.CancelledError:
                pass  # This service's explicit retirement, not a failed FULL receipt.
            except BaseException as error:  # noqa: BLE001 -- Preserve the original worker failure.
                errors.append(error)
        try:
            await self.runtime.close()
        except BaseException as error:  # noqa: BLE001 -- Preserve cleanup debt beside its primary error.
            errors.append(error)
        if len(errors) == 1:
            raise errors[0]
        if errors:
            raise BaseExceptionGroup("learning service retirement failures", errors)

    async def close(self) -> None:
        """Retain and settle this borrower, without closing the original writers."""
        if self._loop is not None and asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("LEARNING_SERVICE_OWNER_LOOP_CHANGED")
        self._closed = True
        if self._retirement is None:
            self._retirement = asyncio.create_task(self._retire(), name="learning-service-retire")

        retirement = self._retirement

        async def joined() -> None:
            await asyncio.shield(retirement)

        await _settle_write(joined())
