"""Concrete learning borrowers on the service's existing native Core/PAPER owners.

Construct before PAPER starts so its original ENTRY receiver can be injected
before the first actor. Attach only an actually observed PAPER runtime. No
writer, outbox, learner, policy, interval timer or provider is duplicated here.
The native PaperService owns the injected ENTRY coordinator's retirement; this
owner retires its original LearningService before the borrowed runtime/Store.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from trader.learn.runtime import LearningRuntime
from trader.learn.service import LearningService
from trader.store.repos.learn_training import LearnTrainingRepository
from trader.sys.service.learning_resources import (
    NativeLearningAdmissionOwner,
    NativeLearningUnavailableError,
    require_native_learning_resources,
)
from trader.sys.service.paper_entry_recovery import NativePaperEntryUsed

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.agent.brain.autopsy import OriginalAutopsyOwner
    from trader.learn.adapt.book import AdaptBook
    from trader.learn.runtime import LearningBatch, LearningPolicies
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.sys.service.learning_resources import NativeLearningResources
    from trader.sys.service.paper_runtime import NativePaperRuntime


class NativeLearningOwner:
    def __init__(
        self,
        store: ExecutionStoreRuntime,
        resources: NativeLearningResources | None,
        *,
        policies: LearningPolicies | None,
        autopsy_owner: OriginalAutopsyOwner | None,
        adapt_book: AdaptBook | None,
        on_batch: Callable[[LearningBatch], None],
    ) -> None:
        self.resources = require_native_learning_resources(resources)
        snapshot = store.health_snapshot()
        if snapshot is None:
            raise NativeLearningUnavailableError("NATIVE_LEARNING_OPEN_CORE_REQUIRED")
        clock, core = snapshot[:2]
        self.store, self.clock, self.core = store, clock, core
        self._loop = asyncio.get_running_loop()
        self._admit = NativeLearningAdmissionOwner(clock, self.resources)
        # The original concrete constructors validate all five ENTRY resources.
        # This object exists before NativePaperService creates its first actor.
        self.entry_used = NativePaperEntryUsed(core, allocation=self.resources.entry_used)
        self._policies, self._autopsy_owner, self._adapt_book = policies, autopsy_owner, adapt_book
        self._on_batch = on_batch
        self._service: LearningService | None = None
        self._worker: asyncio.Task[None] | None = None
        self._closed = False

    def _current(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise NativeLearningUnavailableError("NATIVE_LEARNING_OWNER_LOOP_CHANGED")
        snapshot = self.store.health_snapshot()
        if snapshot is None or snapshot[0] is not self.clock or snapshot[1] is not self.core:
            raise NativeLearningUnavailableError("NATIVE_LEARNING_CORE_LIFETIME_CHANGED")

    @property
    def failure(self) -> BaseException | None:
        return None if self._service is None else self._service.failure

    def start(self, paper_runtime: NativePaperRuntime) -> asyncio.Task[None]:
        """Return the original worker for the actual root supervisor to retain."""
        self._current()
        if self._closed or self._service is not None:
            raise NativeLearningUnavailableError(
                "NATIVE_LEARNING_LIFETIME_ALREADY_STARTED_OR_CLOSED"
            )
        if paper_runtime.require_configuration_store() is not self.store:
            raise NativeLearningUnavailableError("NATIVE_LEARNING_SAME_ORIGINAL_STORE_REQUIRED")
        paper = paper_runtime.require_learning_source()
        snapshot = self.store.health_snapshot()
        if (
            snapshot is None
            or snapshot[3] is not paper.owner
            or paper.owner.clock is not self.clock
        ):
            raise NativeLearningUnavailableError("NATIVE_LEARNING_SAME_OPEN_PAPER_REQUIRED")
        runtime = LearningRuntime(
            LearnTrainingRepository(self.core),
            paper,
            policies=self._policies,
            autopsy_owner=self._autopsy_owner,
            adapt_book=self._adapt_book,
        )
        service = LearningService(runtime, admit=self._admit, on_batch=self._on_batch)
        # Retain before start can fail: close still joins the original runtime.
        self._service = service
        worker = service.start()
        self._worker = worker
        return worker

    def notify_after_commit(self) -> None:
        """Only the real publisher calls this AFTER its actual FULL receipt."""
        if self._service is not None:
            self._service.notify_after_commit()

    async def close(self) -> None:
        """Called by the ordered PaperService borrower barrier, before providers."""
        if asyncio.get_running_loop() is not self._loop:
            raise NativeLearningUnavailableError("NATIVE_LEARNING_OWNER_LOOP_CHANGED")
        self._closed = True
        if self._service is not None:
            await self._service.close()
