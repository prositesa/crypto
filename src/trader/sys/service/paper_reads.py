"""One retained read over original PAPER ports; no new writer or financial projection.

The original RetainedJob owns caller waits and late completion. Borrowed Store disposal
must follow quiesce/reap. Neither a retained result nor pool retirement grants a portal
peer, a producer, a stable history epoch, current financial health or permission to trade.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.config.keys import PHASE_5_JOURNAL_KEYS
from trader.sys.service.retained_job import RetainedJob

if TYPE_CHECKING:
    from trader.config.settings import Settings
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper import PaperRepository
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.paper_results import PaperResultBatch
    from trader_domain.venue_models import VenueScope

type PaperReadResult = tuple[PaperFinancialCut | None, tuple[PaperResultBatch, ...]]


class PaperReadOwner:
    """Borrow the original paper.db owner and its registered read wait, on this loop."""

    def __init__(self, settings: Settings, paper: PaperRepository) -> None:
        reads = tuple(
            key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms"
        )
        if len(reads) != 1:
            raise ValueError("PAPER_READ_REGISTERED_WAIT_REQUIRED")
        wait = settings.get(reads[0])
        if type(wait) is not int or wait <= 0:
            raise ValueError("PAPER_READ_REGISTERED_POSITIVE_WAIT_REQUIRED")
        self._settings, self._key, self._wait_ms = settings, reads[0], wait
        self._paper, self._owner = paper, paper.owner
        self._clock = self._owner.clock
        self._closed = False
        self._jobs = RetainedJob[PaperReadResult](self._clock, wait_ms=wait)

    def _open(self) -> None:
        if self._closed:
            raise RuntimeError("PAPER_READ_CLOSED")

    def _current(self, deadline_ns: int, writer: WriterConnection | None = None) -> None:
        if (
            self._paper.owner is not self._owner
            or self._owner.closed
            or self._owner.clock is not self._clock
            or self._settings.get(self._key) != self._wait_ms
            or (writer is not None and not self._owner.audit_connection_is_owned(writer))
        ):
            raise RuntimeError("PAPER_READ_ORIGINAL_OWNER_UNAVAILABLE")
        now = self._clock.monotonic_ns()
        if type(deadline_ns) is not int or type(now) is not int or now < 0:
            raise ValueError("PAPER_READ_ORIGINAL_DEADLINE_REQUIRED")
        if now >= deadline_ns:
            raise TimeoutError("PAPER_READ_ORIGINAL_DEADLINE_EXPIRED")

    def _read(self, scope: VenueScope, after: int, limit: int, deadline_ns: int) -> PaperReadResult:
        self._current(deadline_ns)

        def read(writer: WriterConnection) -> PaperReadResult:
            def check() -> None:
                self._current(deadline_ns, writer)

            # Public financial_cut re-enters THIS owner.call without queuing another job.
            # Restore this budget before result_batches enters its own original budget.
            with writer.read_budget(check):
                cut = self._paper.financial_cut()
                writer.check_read_budget()
            check()
            batches = self._paper.result_batches(
                scope, after=after, limit=limit, deadline_ns=deadline_ns
            )
            check()
            return cut, batches

        result = self._owner.call(read)
        self._current(deadline_ns)
        return result

    async def read(
        self, scope: VenueScope, *, after: int, limit: int, deadline_ns: int
    ) -> PaperReadResult:
        self._open()
        self._current(deadline_ns)
        self._jobs.start(
            lambda: self._read(scope, after, limit, deadline_ns), deadline_ns=deadline_ns
        )
        result = await self._jobs.collect(deadline_ns=deadline_ns)
        self._open()
        self._current(deadline_ns)
        if result is None:
            raise RuntimeError("PAPER_READ_COMPLETION_UNAVAILABLE")
        return result

    async def close(self, *, deadline_ns: int) -> PaperReadResult | None:
        """Stop admission/exposure; caller timeout still retains the original read."""
        self._closed = True
        return await self._jobs.close(deadline_ns=deadline_ns)

    async def quiesce(self) -> PaperReadResult | None:
        """Drain original completion/error for cleanup, never a fresh private reply."""
        self._closed = True
        return await self._jobs.quiesce()

    async def reap(self) -> None:
        """Retain the original cleanup task until its actual callback pool is joined."""
        self._closed = True
        await self._jobs.reap()

    @property
    def pending(self) -> bool:
        return self._jobs.pending

    @property
    def uncollected(self) -> bool:
        return self._jobs.uncollected

    @property
    def physical_reaped(self) -> bool:
        return self._jobs.physical_reaped

    @property
    def release_ready(self) -> bool:
        return self._jobs.release_ready
