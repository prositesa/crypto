"""Actual original outbox/cursor lifetime controls; controlled context is unit DATA."""

from __future__ import annotations

import asyncio
import threading
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.runtime.test_gate_runtime import owner
from tests.unit.learn.runtime.test_learning_runtime import (
    horizon,
    joined_context,
    original_cut,
    pending_children,
    publish,
    runtime,
    training_count,
)
from tests.unit.paper import rig
from trader.learn.memory.autopsy_ai import AutopsyDeadlineError
from trader.learn.service import LearningAdmission, LearningService
from trader.store.repos.events import Outbox
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable
    from concurrent.futures import Future
    from pathlib import Path

    from trader.learn.runtime import LearningBatch
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread

__all__ = ["owner"]
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def test_startup_drains_existing_original_events_with_one_admission_and_no_new_queue(
    owner: WriterThread, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def case() -> None:
        with rig(tmp_path / "drain") as paper:
            await original_cut(paper, owner)
            _, last_paper = publish(paper.owner, "CONTROL_A", {"value": 1})
            _, last_paper = publish(paper.owner, "CONTROL_B", {"value": 2})
            _, last_core = publish(owner, "CONTROL_CORE", {"value": 3})
            learning = runtime(owner, paper)
            seen: list[LearningBatch] = []
            admissions: list[int] = []
            deadlines: list[int] = []
            drained = asyncio.Event()
            deadline = horizon(owner)

            def admit() -> LearningAdmission:
                admissions.append(deadline)
                return LearningAdmission(deadline_ns=deadline, limit=1)

            original_run, original_pending = learning.run_once, learning.has_pending

            async def observed_run(*, deadline_ns: int, limit: int) -> LearningBatch:
                deadlines.append(deadline_ns)
                return await original_run(deadline_ns=deadline_ns, limit=limit)

            async def observed_pending(*, deadline_ns: int) -> bool:
                result = await original_pending(deadline_ns=deadline_ns)
                if not result:
                    drained.set()
                return result

            monkeypatch.setattr(learning, "run_once", observed_run)
            monkeypatch.setattr(learning, "has_pending", observed_pending)
            service = LearningService(learning, admit=admit, on_batch=seen.append)
            service.start()
            try:
                await asyncio.wait_for(drained.wait(), timeout=WAIT_S)
                assert admissions == [deadline]
                assert deadlines
                assert set(deadlines) == {deadline}
                assert seen[-1].training.through == last_paper
                assert seen[-1].autopsy_through == last_core
                paper_cursor = Outbox(paper.owner).cursor("learn.training.v1")
                core_cursor = Outbox(owner).cursor(learning.AUTOPSY_CONSUMER)
                assert paper_cursor is not None
                assert core_cursor is not None
                assert paper_cursor[0] == last_paper
                assert core_cursor[0] == last_core
                assert training_count(owner) == 0
            finally:
                await service.close()
            assert owner.call(lambda writer: writer.query("SELECT 1")) == [(1,)]
            assert paper.owner.call(lambda writer: writer.query("SELECT 1")) == [(1,)]
            assert pending_children() == []

    asyncio.run(case())


def test_actual_held_close_waits_for_new_commit_wake_and_preserves_its_original_cursor(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def case() -> None:
        with rig(tmp_path / "held") as paper:
            cut = await original_cut(paper, owner)
            event_id, sequence = publish(
                paper.owner, "TRADE_COMPLETED", {"raw_cut": cut.saved.event_id}
            )
            learning = runtime(owner, paper)
            reported = asyncio.Event()
            batches: list[LearningBatch] = []

            def report(batch: LearningBatch) -> None:
                batches.append(batch)
                reported.set()

            service = LearningService(
                learning,
                admit=lambda: LearningAdmission(horizon(owner), 1),
                on_batch=report,
            )
            service.start()
            try:
                # Baseline PAPER events can report an unrelated adaptation HOLD;
                # bounded continuations must reach the actual held training event.
                while not batches or batches[-1].training.held_event_id is None:
                    await asyncio.wait_for(reported.wait(), timeout=WAIT_S)
                    reported.clear()
                first = batches[-1]
                assert any(
                    batch.training.held_event_id is None
                    and any(
                        hold.reason == "LEARNING_ADAPT_BOOK_UNAVAILABLE" for hold in batch.holds
                    )
                    for batch in batches[:-1]
                )
                assert first.training.held_event_id == event_id
                assert first.training.hold_reason == "ORIGINAL_TRAINING_CONTEXT_UNAVAILABLE"
                held_cursor = Outbox(paper.owner).cursor("learn.training.v1")
                assert held_cursor is None or held_cursor[0] < sequence
                reported.clear()  # Only the next actual publication may satisfy the next wait.
                before = len(batches)

                # The notification comes from the same thread AFTER actual publication.
                def next_commit() -> None:
                    publish(paper.owner, "CONTROL_AFTER_HOLD", {"retained": True})
                    service.notify_after_commit()

                await asyncio.to_thread(next_commit)
                await asyncio.wait_for(reported.wait(), timeout=WAIT_S)
                assert len(batches) == before + 1
                assert batches[-1].training.held_event_id == event_id
                assert Outbox(paper.owner).cursor("learn.training.v1") == held_cursor
                assert training_count(owner) == 0
            finally:
                await service.close()
            assert pending_children() == []

    asyncio.run(case())


def test_source_error_remains_original_and_cannot_ack_a_close(
    owner: WriterThread, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def case() -> None:
        with rig(tmp_path / "error") as paper:
            cut = await original_cut(paper, owner)
            _, sequence = publish(paper.owner, "TRADE_COMPLETED", joined_context(cut))
            learning = runtime(owner, paper)
            original = OSError("controlled original PAPER read failure")

            def failed(*_args: object, **_kwargs: object) -> object:
                raise original

            monkeypatch.setattr(paper.repo, "result_batches", failed)
            service = LearningService(
                learning,
                admit=lambda: LearningAdmission(horizon(owner), 100),
                on_batch=lambda _batch: None,
            )
            task = service.start()
            with pytest.raises(OSError, match="controlled original PAPER read failure") as raised:
                await asyncio.wait_for(asyncio.shield(task), timeout=WAIT_S)
            assert raised.value is original
            with pytest.raises(OSError, match="controlled original PAPER read failure") as closed:
                await service.close()
            assert closed.value is original
            assert service.failure is original
            cursor = Outbox(paper.owner).cursor("learn.training.v1")
            assert cursor is None or cursor[0] < sequence
            assert training_count(owner) == 0
            assert pending_children() == []

    asyncio.run(case())


def test_continuation_expiry_keeps_original_deadline_and_remaining_durable_work(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def case() -> None:
        with rig(tmp_path / "expiry") as paper:
            await original_cut(paper, owner)
            _, last = publish(paper.owner, "CONTROL_A", {"value": 1})
            _, last = publish(paper.owner, "CONTROL_B", {"value": 2})
            learning = runtime(owner, paper)
            clock = owner.clock
            assert isinstance(clock, ManualClock)
            deadline = horizon(owner)
            admissions: list[int] = []
            batches: list[LearningBatch] = []

            def admit() -> LearningAdmission:
                admissions.append(deadline)
                return LearningAdmission(deadline, 1)

            def expire_after_actual_ack(batch: LearningBatch) -> None:
                batches.append(batch)
                clock.advance_ns(deadline - clock.monotonic_ns())

            service = LearningService(learning, admit=admit, on_batch=expire_after_actual_ack)
            with pytest.raises(AutopsyDeadlineError):
                await asyncio.wait_for(asyncio.shield(service.start()), timeout=WAIT_S)
            assert len(batches) == 1
            assert admissions == [deadline]
            cursor = Outbox(paper.owner).cursor("learn.training.v1")
            assert cursor is not None
            assert cursor[0] == batches[0].training.through
            assert cursor[0] < last
            with pytest.raises(AutopsyDeadlineError):
                await service.close()
            assert pending_children() == []

    asyncio.run(case())


def test_cancelled_close_joins_original_paper_job_without_occupying_or_closing_core(
    owner: WriterThread, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def case() -> None:
        with rig(tmp_path / "closing") as paper:
            await original_cut(paper, owner)
            learning = runtime(owner, paper)
            loop = asyncio.get_running_loop()
            entered, admitted, closing = asyncio.Event(), asyncio.Event(), asyncio.Event()
            release = threading.Event()

            def occupy(_writer: WriterConnection) -> None:
                loop.call_soon_threadsafe(entered.set)
                if not release.wait(WAIT_S):
                    raise TimeoutError("controlled PAPER writer not released")

            blocker = asyncio.create_task(paper.owner.run(occupy))
            service = LearningService(
                learning,
                admit=lambda: LearningAdmission(horizon(owner), 1),
                on_batch=lambda _batch: None,
            )
            closer: asyncio.Task[None] | None = None
            try:
                await asyncio.wait_for(entered.wait(), timeout=WAIT_S)
                submit = paper.owner._submit_work

                def observe[T](operation: Callable[[WriterConnection], T]) -> Future[T]:
                    future = submit(operation)
                    loop.call_soon_threadsafe(admitted.set)
                    return future

                monkeypatch.setattr(paper.owner, "_submit_work", observe)
                service.start()
                await asyncio.wait_for(admitted.wait(), timeout=WAIT_S)
                assert await asyncio.wait_for(
                    owner.run(lambda writer: writer.query("SELECT 1")), timeout=WAIT_S
                ) == [(1,)]

                async def close() -> None:
                    closing.set()
                    await service.close()

                closer = asyncio.create_task(close())
                await asyncio.wait_for(closing.wait(), timeout=WAIT_S)
                closer.cancel()
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(closer, timeout=WAIT_S)
            finally:
                release.set()
                await asyncio.wait_for(blocker, timeout=WAIT_S)
                if closer is not None and not closer.done():
                    closer.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await asyncio.wait_for(closer, timeout=WAIT_S)
                await service.close()
            service.notify_after_commit()  # Original durable replay owns later restarts.
            assert owner.call(lambda writer: writer.query("SELECT 1")) == [(1,)]
            assert paper.owner.call(lambda writer: writer.query("SELECT 1")) == [(1,)]
            assert pending_children() == []

    asyncio.run(case())
