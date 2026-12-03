"""Original queued lookup deadline before SQLite BEGIN; Linux execution required."""

from __future__ import annotations

import asyncio
import sys
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.promo.async_support import run_case
from tests.unit.promo.test_promotion_read_budget import owner
from trader.store.audit_db import AuditLog
from trader.store.repos.promotion import PromotionRepository
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable
    from concurrent.futures import Future

    from trader.learn.promote.models import StoredPromotionResult
    from trader.store.audit_db import AuditHead
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread

__all__ = ["owner"]
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original Core Writer FULL")
_WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


async def _case_test_lookup_expiring_behind_original_full_never_begins_sqlite_transaction(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, clock = PromotionRepository(owner), owner.clock
    assert isinstance(clock, ManualClock)
    deadline = clock.monotonic_ns() + _WAIT_NS
    before = owner.call(
        lambda writer: AuditLog(writer, clock).head(), wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    entered, release, queued = Event(), Event(), asyncio.Event()
    trace: list[str] = []
    loop = asyncio.get_running_loop()

    def held_full(writer: WriterConnection) -> None:
        with writer.transaction():
            assert writer.transaction_active
            # The existing FULL's own BEGIN has already occurred. Keep its
            # COMMIT visible so an empty/no-op trace hook cannot pass the test.
            writer._connection().set_trace_callback(trace.append)
            entered.set()
            if not release.wait(_WAIT):
                raise TimeoutError("functional original FULL release missing")

    blocker = asyncio.create_task(owner.run(held_full))
    pending: asyncio.Task[StoredPromotionResult | None] | None = None
    try:
        assert await asyncio.to_thread(entered.wait, _WAIT)
        original_submit = owner._submit_work

        def submitted[T](operation: Callable[[WriterConnection], T]) -> Future[T]:
            original_future = original_submit(operation)
            # Observe actual executor admission, not merely coroutine startup;
            # the original future and worker operation remain unchanged.
            loop.call_soon_threadsafe(queued.set)
            return original_future

        with monkeypatch.context() as patch:
            patch.setattr(owner, "_submit_work", submitted)
            pending = asyncio.create_task(
                repo.operation("queued-original-missing-operation", deadline_ns=deadline)
            )
            await asyncio.wait_for(queued.wait(), timeout=_WAIT)
            assert not pending.done()
            assert not release.is_set()
            clock.advance_ns(deadline - clock.monotonic_ns())
            release.set()
            await blocker
            with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
                await pending
        assert any(statement.strip().upper() == "COMMIT" for statement in trace)
        assert not any(statement.lstrip().upper().startswith("BEGIN") for statement in trace)
    finally:
        release.set()

        def clear_original_trace(writer: WriterConnection) -> AuditHead:
            # Cleanup is another bounded call on the SAME original thread,
            # after its held FULL and queued lookup have physically finished.
            writer._connection().set_trace_callback(None)
            assert not writer.transaction_active
            assert writer._active_read_budget() is None
            assert writer.query("SELECT 1") == [(1,)]
            return AuditLog(writer, clock).head()

        after = owner.call(clear_original_trace, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        # Retire the physical hook before an observer cancellation can interrupt
        # another await. The bounded native call is behind all admitted work.
        await asyncio.gather(
            blocker, *(() if pending is None else (pending,)), return_exceptions=True
        )
    assert after == before
    # The same public lookup still works with a genuinely live new deadline.
    assert (
        await repo.operation(
            "queued-original-missing-operation", deadline_ns=clock.monotonic_ns() + _WAIT_NS
        )
        is None
    )


def test_lookup_expiring_behind_original_full_never_begins_sqlite_transaction(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_case(
        _case_test_lookup_expiring_behind_original_full_never_begins_sqlite_transaction(
            owner, monkeypatch
        )
    )
