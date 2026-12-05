"""An original request expiring in the real writer queue cannot write training DATA."""

from __future__ import annotations

import asyncio
import threading
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.runtime.test_gate_runtime import owner
from tests.unit.learn.test_records import training_example
from trader.store.audit_db import AuditLog
from trader.store.repos.learn_training import LearnTrainingRepository
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable
    from concurrent.futures import Future

    from trader.store.connection import WriterConnection
    from trader.store.repos.learn_training import StoredTraining
    from trader.store.writer_thread import WriterThread

__all__ = ["owner"]

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def test_training_deadline_is_rechecked_after_actual_writer_queue_admission(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = LearnTrainingRepository(owner)
    example = training_example()
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    original_horizon = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    source = canonical_bytes(
        {
            "training_example": loads_strict(example.canonical_bytes()),
            "paper_result_event_id": "original-paper-cut",
            "paper_result_sequence": 1,
        }
    )
    quality = canonical_bytes(
        {
            "event_id": "original-paper-cut",
            "sequence": 1,
            "revision": 1,
            "closed_utc_ns": clock.now_utc_ns(),
            "coverage_complete": True,
            "quality": "COMPLETE",
            "unreplayed_gaps": [],
        }
    )
    before = owner.call(lambda writer: AuditLog(writer, owner.clock).head())
    release = threading.Event()

    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        entered = asyncio.Event()
        admitted = asyncio.Event()

        def occupy(_writer: WriterConnection) -> None:
            loop.call_soon_threadsafe(entered.set)
            if not release.wait(WAIT_S):
                raise TimeoutError("unit writer barrier was not released")

        blocker = asyncio.create_task(owner.run(occupy))
        request: asyncio.Task[StoredTraining] | None = None
        try:
            await asyncio.wait_for(entered.wait(), timeout=WAIT_S)
            submit = owner._submit_work

            def observe[T](operation: Callable[[WriterConnection], T]) -> Future[T]:
                actual = submit(operation)
                loop.call_soon_threadsafe(admitted.set)
                return actual

            monkeypatch.setattr(owner, "_submit_work", observe)
            request = asyncio.create_task(
                asyncio.to_thread(
                    repository.record_training,
                    example,
                    source_event_id="original-close",
                    source_json=source,
                    quality_json=quality,
                    exclusions=(),
                    deadline_ns=original_horizon,
                )
            )
            await asyncio.wait_for(admitted.wait(), timeout=WAIT_S)
            clock.advance_ns(original_horizon - clock.monotonic_ns())
            release.set()
            with pytest.raises(TimeoutError) as expired:
                await asyncio.wait_for(request, timeout=WAIT_S)
            assert expired.value.args == ("LEARN_ORIGINAL_DEADLINE_EXPIRED",)
            await asyncio.wait_for(blocker, timeout=WAIT_S)
        finally:
            release.set()
            if request is None:
                await asyncio.wait_for(blocker, timeout=WAIT_S)
            else:
                await asyncio.wait_for(
                    asyncio.gather(blocker, request, return_exceptions=True), timeout=WAIT_S
                )
        assert repository.get_training(example.example_id) is None
        assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == before
        assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM training_example")) == [
            (0,)
        ]

    asyncio.run(scenario())
