"""BT8 durable-before-spool and committed-before-retirement coordinator.

The injected spool owns files and worker dispatch. The coordinator neither opens a database
nor starts a process. Its Store calls finish before spool I/O starts; all retries are explicit
recovery of durable state, with no timer/freshness substitution or busy spin.
"""

from asyncio import CancelledError
from collections.abc import Callable
from typing import Protocol

from trader.store.repos.lab import (
    BatchCursor,
    IngestResult,
    LabRepository,
    RegisteredBatch,
    ResultCompletion,
)
from trader_domain.lab_ledger import TrialOutcome
from trader_domain.lab_result_document import BatchResultDocument


class LabSpool(Protocol):
    def stage(self, batch: RegisteredBatch) -> None:
        """Publish exact jobs idempotently; dispatch keeps their original deadline."""
        ...

    def retire(self, batch_id: str) -> None:
        """Idempotently retire only this coordinator's completed job/bundle files."""
        ...


class LabCoordinator:
    def __init__(self, repository: LabRepository, spool: LabSpool) -> None:
        self.repository, self.spool = repository, spool

    def start(
        self,
        batch: RegisteredBatch,
        *,
        check_budget: Callable[[], None] | None = None,
    ) -> RegisteredBatch:
        registered = self.repository.register(batch)
        progress = self.repository.get(registered.batch_id)
        if progress.result is None:
            if check_budget is not None:
                self.repository.check_budget()
                check_budget()
            self.spool.stage(registered)
            self.repository.stage(registered.batch_id, "SPOOLED")
        elif "RETIRED" not in progress.stages:
            self._retire(registered.batch_id)
        return registered

    def finish(
        self,
        batch_id: str,
        outcomes: tuple[TrialOutcome, ...],
        *,
        after_commit: Callable[[], None] | None = None,
        result_document: BatchResultDocument | None = None,
        result_completion: ResultCompletion | None = None,
    ) -> IngestResult:
        result = self.repository.ingest(
            batch_id,
            outcomes,
            result_document=result_document,
            result_completion=result_completion,
        )
        try:
            if after_commit is not None:
                after_commit()
        except (CancelledError, KeyboardInterrupt):
            self._retire(batch_id)
            raise
        self._retire(batch_id)
        return result

    def _retire(self, batch_id: str) -> None:
        self.repository.stage(batch_id, "DONE")
        self.spool.retire(batch_id)
        self.repository.stage(batch_id, "RETIRED")

    def recover(self) -> tuple[IngestResult, ...]:
        """Sweep the initial finite range once; a nonterminal page cannot starve later results."""
        completed: list[IngestResult] = []
        upper = self.repository.recovery_boundary()
        if upper is None:
            return ()
        cursor: BatchCursor | None = None
        while True:
            page = self.repository.progress(pending_only=True, after=cursor, through=upper)
            if not page:
                break
            for progress in page:
                self.repository.check_budget()
                if progress.result is not None:
                    completed.append(progress.result)
                    if "RETIRED" not in progress.stages:
                        self._retire(progress.batch.batch_id)
                elif "SPOOLED" not in progress.stages:
                    self.spool.stage(progress.batch)
                    self.repository.stage(progress.batch.batch_id, "SPOOLED")
            cursor = page[-1].cursor
        return tuple(completed)
