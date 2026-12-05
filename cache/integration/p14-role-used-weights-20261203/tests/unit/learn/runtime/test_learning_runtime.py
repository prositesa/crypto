"""Real Store/outbox composition with controlled context, not native close/brain proof.

The joined TrainingExample payloads below are explicit unit inputs. Production's
raw transition/opening_plan does not provide them; its missing-context HOLD is
tested separately. No fixture completion is treated as a native P9 publication.
"""

from __future__ import annotations

import asyncio
import sqlite3
import threading
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.runtime.test_autopsy_native import checkpoint
from tests.unit.learn.runtime.test_gate_runtime import owner
from tests.unit.learn.test_records import clean_facts, policy, training_example
from tests.unit.paper import order, rig
from trader.learn.memory.autopsy_ai import AutopsyDeadlineError
from trader.learn.memory.native_store import NativeAutopsyStore
from trader.learn.runtime import (
    LearningPolicies,
    LearningRuntime,
    LearningRuntimeUnavailableError,
)
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.base import outbox_pending
from trader.store.repos.events import Outbox
from trader.store.repos.learn_training import LearnTrainingRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.learn_records import TrainingExample
from trader_domain.paper_results import eligible_paper_results
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_ports import DispatchToken

if TYPE_CHECKING:
    from collections.abc import Callable
    from concurrent.futures import Future
    from pathlib import Path

    from tests.unit.paper import Rig
    from trader.store.connection import WriterConnection
    from trader_domain.brain_autopsy import (
        AutopsyCompletion,
        AutopsyCoreRequest,
        AutopsyExampleRef,
        AutopsyPass1Completion,
    )
    from trader_domain.learn_autopsy import BudgetDecision, Pass1Record
    from trader_domain.paper_results import PaperResultBatch

__all__ = ["owner"]

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
BATCH_LIMIT = 100


def horizon(current: WriterThread) -> int:
    return current.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def policies() -> LearningPolicies:
    # Explicit synthetic policy, not a production configuration fallback.
    return LearningPolicies(autopsy=policy(), win_sample_rate=Decimal(1))


def runtime(core: WriterThread, paper: Rig, *, configured: bool = True) -> LearningRuntime:
    return LearningRuntime(
        LearnTrainingRepository(core),
        paper.repo,
        policies=policies() if configured else None,
        autopsy_owner=None,
        adapt_book=None,
    )


async def original_cut(paper: Rig, core: WriterThread) -> PaperResultBatch:
    await paper.venue._genesis(paper.market.capture_clock())
    paper.repo.result_baseline()
    await asyncio.to_thread(
        paper.repo.record_restart_results,
        paper.clock.now_utc_ns(),
        deadline_ns=horizon(paper.owner),
    )
    cuts = paper.repo.result_batches(paper.settings.scope, after=0, limit=1)
    assert len(cuts) == 1
    assert eligible_paper_results(cuts) == cuts
    clock = core.clock
    assert isinstance(clock, ManualClock)
    clock.step_utc_ns(paper.clock.now_utc_ns() - clock.now_utc_ns())
    return cuts[0]


async def original_working_cut(paper: Rig, core: WriterThread) -> PaperResultBatch:
    """Use actual PAPER exposure so a later restart produces a genuine gap."""
    await original_cut(paper, core)
    request = order(paper.settings.profiles[0])
    await paper.venue.submit_order(
        DispatchToken(request.dispatch_key), request, deadline_ns=horizon(paper.owner)
    )
    paper.inputs.publish()
    await paper.venue.refresh()
    cut = paper.repo.result_batches(paper.settings.scope, after=0, limit=256)[-1]
    assert eligible_paper_results((cut,)) == (cut,)
    assert cut.saved.transition.state.engines[0].quantity != 0
    clock = core.clock
    assert isinstance(clock, ManualClock)
    clock.step_utc_ns(paper.clock.now_utc_ns() - clock.now_utc_ns())
    return cut


def publish(source: WriterThread, kind: str, payload: dict[str, object]) -> tuple[str, int]:
    def write(writer: WriterConnection) -> tuple[str, int]:
        with writer.transaction():
            context = AuditContext("SYSTEM", "unit.controlled-learning-context", RiskBook.PAPER)
            audit = AuditLog(writer, source.clock).append_pending(kind, payload, context)
            event_id = outbox_pending(writer, source.clock, context, kind, payload, audit.sequence)
            rows = writer.query("SELECT seq FROM event_outbox WHERE event_id=?", (event_id,))
            sequence = rows[0][0]
            assert type(sequence) is int
            return event_id, sequence

    return source.call(write, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def joined_context(
    cut: PaperResultBatch,
    *,
    c1: bool = True,
    example: TrainingExample | None = None,
) -> dict[str, object]:
    measured = training_example() if example is None else example
    payload: dict[str, object] = {
        "training_example": loads_strict(measured.canonical_bytes()),
        "paper_result_sequence": cut.saved.sequence,
        "paper_result_event_id": cut.saved.event_id,
    }
    if c1:
        payload["c1_facts"] = loads_strict(clean_facts().canonical_bytes())
        payload["c1_policy_hash"] = policy().policy_hash
    return payload


def training_count(current: WriterThread) -> int:
    rows = current.call(lambda writer: writer.query("SELECT COUNT(*) FROM training_example"))
    count = rows[0][0]
    assert type(count) is int
    return count


def checkpoint_count(current: WriterThread) -> int:
    rows = current.call(
        lambda writer: writer.query("SELECT COUNT(*) FROM learn_autopsy_checkpoint")
    )
    count = rows[0][0]
    assert type(count) is int
    return count


def pending_children() -> list[str]:
    return [
        task.get_name()
        for task in asyncio.all_tasks()
        if task is not asyncio.current_task() and not task.done()
    ]


def test_raw_paper_close_holds_its_original_cursor_and_reports_missing_join_once(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def case() -> None:
        with rig(tmp_path / "raw-paper") as paper:
            cut = await original_cut(paper, owner)
            event_id, sequence = publish(
                paper.owner,
                "TRADE_COMPLETED",
                {
                    "original_transition": cut.saved.transition.model_dump(mode="json"),
                    "opening_plan": {"source": "controlled raw opening reference"},
                },
            )
            learning = runtime(owner, paper)
            first = await learning.run_once(deadline_ns=horizon(owner), limit=BATCH_LIMIT)
            assert first.training.held_event_id == event_id
            assert first.training.hold_reason == "ORIGINAL_TRAINING_CONTEXT_UNAVAILABLE"
            assert first.training.recorded == ()
            assert training_count(owner) == 0
            cursor = Outbox(paper.owner).cursor("learn.training.v1")
            assert cursor is not None
            assert cursor[0] == sequence - 1
            assert Outbox(owner).cursor("learn.training.v1") is None
            assert [item.reason for item in first.new_holds].count(
                "ORIGINAL_TRAINING_CONTEXT_UNAVAILABLE"
            ) == 1
            second = await learning.run_once(deadline_ns=horizon(owner), limit=BATCH_LIMIT)
            assert second.training.held_event_id == event_id
            assert second.new_holds == ()
            assert Outbox(paper.owner).cursor("learn.training.v1") == cursor
            await learning.close()

    asyncio.run(case())


def test_controlled_paper_context_records_in_core_without_copying_a_close_event(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def case() -> None:
        with rig(tmp_path / "joined-paper") as paper:
            cut = await original_cut(paper, owner)
            event_id, _ = publish(paper.owner, "TRADE_COMPLETED", joined_context(cut))
            learning = runtime(owner, paper)
            result = await learning.run_once(deadline_ns=horizon(owner), limit=BATCH_LIMIT)
            example_id = training_example().example_id
            assert result.training.recorded == (example_id,)
            stored = LearnTrainingRepository(owner).get_training(example_id)
            assert stored is not None
            assert stored.source_event_id == event_id
            assert stored.exclusions == ()
            assert "AUTOPSY_ORIGINAL_OWNER_UNAVAILABLE" in {hold.reason for hold in result.holds}
            assert result.skipped_budget == ()
            assert checkpoint_count(owner) == 0
            assert Outbox(owner).cursor(learning.AUTOPSY_CONSUMER) is None
            assert owner.call(
                lambda writer: writer.query(
                    "SELECT COUNT(*) FROM event_outbox WHERE kind='TRADE_COMPLETED'"
                )
            ) == [(0,)]
            assert owner.call(
                lambda writer: writer.query(
                    "SELECT COUNT(*) FROM event_outbox WHERE kind='TRAINING_RECORDED'"
                )
            ) == [(1,)]
            assert pending_children() == []
            await learning.close()

    asyncio.run(case())


@pytest.mark.parametrize(
    ("configured", "c1", "reason"),
    [
        (False, True, "LEARNING_AUTOPSY_POLICY_UNAVAILABLE"),
        (True, False, "AUTOPSY_ORIGINAL_C1_FACTS_UNAVAILABLE"),
    ],
)
def test_missing_policy_or_original_c1_never_becomes_a_budget_skip(
    owner: WriterThread,
    tmp_path: Path,
    configured: bool,
    c1: bool,
    reason: str,
) -> None:
    async def case() -> None:
        with rig(tmp_path / "missing-contract") as paper:
            cut = await original_cut(paper, owner)
            publish(paper.owner, "TRADE_COMPLETED", joined_context(cut, c1=c1))
            learning = runtime(owner, paper, configured=configured)
            result = await learning.run_once(deadline_ns=horizon(owner), limit=BATCH_LIMIT)
            assert reason in {hold.reason for hold in result.holds}
            assert result.skipped_budget == ()
            assert checkpoint_count(owner) == 0
            assert Outbox(owner).cursor(learning.AUTOPSY_CONSUMER) is None
            await learning.close()

    asyncio.run(case())


def test_reopen_uses_both_original_cursors_and_the_retained_core_example(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def case() -> None:
        with rig(tmp_path / "reopened-paper") as paper:
            cut = await original_cut(paper, owner)
            publish(paper.owner, "TRADE_COMPLETED", joined_context(cut))
            learning = runtime(owner, paper)
            first = await learning.run_once(deadline_ns=horizon(owner), limit=BATCH_LIMIT)
            settings, clock = owner.settings, owner.clock
            source_cursor = Outbox(paper.owner).cursor("learn.training.v1")
            await learning.close()
            owner.close()
            restarted = WriterThread(settings, clock)
            try:
                paper.restart()
                resumed = runtime(restarted, paper)
                second = await resumed.run_once(deadline_ns=horizon(restarted), limit=BATCH_LIMIT)
                assert second.training.recorded == ()
                assert second.training.through == first.training.through
                assert Outbox(paper.owner).cursor("learn.training.v1") == source_cursor
                assert training_count(restarted) == 1
                assert checkpoint_count(restarted) == 0
                restarted.call(lambda writer: AuditLog(writer, clock).verify())
                await resumed.close()
            finally:
                restarted.close()

    asyncio.run(case())


def test_an_existing_real_store_skip_can_be_consumed_without_fabricating_another_budget(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def case() -> None:
        with rig(tmp_path / "retained-checkpoint") as paper:
            cut = await original_cut(paper, owner)
            publish(paper.owner, "TRADE_COMPLETED", joined_context(cut))
            learning = runtime(owner, paper)
            await learning.run_once(deadline_ns=horizon(owner), limit=BATCH_LIMIT)
            repository = LearnTrainingRepository(owner)
            stored = repository.get_training(training_example().example_id)
            assert stored is not None
            # Controlled checkpoint mechanics, not an original P9 budget proof.
            progress = checkpoint(stored)
            await NativeAutopsyStore(repository).compare_exchange(
                None, progress, deadline_ns=horizon(owner)
            )
            before = checkpoint_count(owner)
            resumed = await learning.run_once(deadline_ns=horizon(owner), limit=BATCH_LIMIT)
            assert resumed.skipped_budget == (stored.example.example_id,)
            assert checkpoint_count(owner) == before
            assert "AUTOPSY_ORIGINAL_OWNER_UNAVAILABLE" not in {
                hold.reason for hold in resumed.holds
            }
            assert Outbox(owner).cursor(learning.AUTOPSY_CONSUMER) is not None
            await learning.close()

    asyncio.run(case())


def test_known_excluded_original_is_recorded_but_never_enters_autopsy(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def case() -> None:
        with rig(tmp_path / "excluded-paper") as paper:
            cut = await original_cut(paper, owner)
            original = training_example()
            excluded = TrainingExample.model_validate(
                original.model_copy(
                    update={
                        "outcome": original.outcome.model_copy(
                            update={"excluded_from_learning": True}
                        )
                    }
                )
            )
            publish(paper.owner, "TRADE_COMPLETED", joined_context(cut, example=excluded))
            learning = runtime(owner, paper, configured=False)
            result = await learning.run_once(deadline_ns=horizon(owner), limit=BATCH_LIMIT)
            assert result.training.excluded == (excluded.example_id,)
            assert result.excluded_autopsy == (excluded.example_id,)
            assert result.reviewed == ()
            assert result.skipped_budget == ()
            assert checkpoint_count(owner) == 0
            assert Outbox(owner).cursor(learning.AUTOPSY_CONSUMER) is not None
            await learning.close()

    asyncio.run(case())


def test_original_training_failure_is_visible_and_does_not_ack_the_paper_close(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def case() -> None:
        with rig(tmp_path / "failed-training") as paper:
            cut = await original_cut(paper, owner)
            _, sequence = publish(paper.owner, "TRADE_COMPLETED", joined_context(cut))
            owner.call(
                lambda writer: writer.execute(
                    "CREATE TEMP TRIGGER fail_runtime_training BEFORE INSERT ON training_example "
                    "BEGIN SELECT RAISE(ABORT,'controlled training failure'); END"
                )
            )
            learning = runtime(owner, paper)
            try:
                with pytest.raises(sqlite3.IntegrityError, match="controlled training failure"):
                    await learning.run_once(deadline_ns=horizon(owner), limit=BATCH_LIMIT)
                assert training_count(owner) == 0
                cursor = Outbox(paper.owner).cursor("learn.training.v1")
                assert cursor is not None
                assert cursor[0] == sequence - 1
                assert pending_children() == []
            finally:
                owner.call(lambda writer: writer.execute("DROP TRIGGER fail_runtime_training"))
                await learning.close()

    asyncio.run(case())


class FailingOriginalOwner:
    """Only inject an original-port error; supplies no synthetic budget or completion."""

    def __init__(self) -> None:
        self.failure = OSError("controlled original autopsy owner failure")
        self.deadlines: list[int] = []

    async def reserve_autopsy(
        self, example: AutopsyExampleRef, *, deadline_ns: int
    ) -> BudgetDecision:
        assert example.example_id == training_example().example_id
        self.deadlines.append(deadline_ns)
        raise self.failure

    async def submit_autopsy(
        self, request: AutopsyCoreRequest, *, deadline_ns: int
    ) -> AutopsyCompletion:
        del request, deadline_ns
        raise AssertionError("an unavailable reservation cannot submit work")

    async def read_pass1_original(
        self, example: AutopsyExampleRef, record: Pass1Record, *, deadline_ns: int
    ) -> AutopsyPass1Completion | None:
        del example, record, deadline_ns
        raise AssertionError("no synthetic pass1 publication")


def test_original_p9_error_is_not_reclassified_as_hold_or_skip(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def case() -> None:
        with rig(tmp_path / "original-owner-error") as paper:
            cut = await original_cut(paper, owner)
            publish(paper.owner, "TRADE_COMPLETED", joined_context(cut))
            original_owner = FailingOriginalOwner()
            learning = LearningRuntime(
                LearnTrainingRepository(owner),
                paper.repo,
                policies=policies(),
                autopsy_owner=original_owner,
                adapt_book=None,
            )
            deadline_ns = horizon(owner)
            with pytest.raises(
                OSError, match="controlled original autopsy owner failure"
            ) as caught:
                await learning.run_once(deadline_ns=deadline_ns, limit=BATCH_LIMIT)
            assert caught.value is original_owner.failure
            assert original_owner.deadlines == [deadline_ns]
            assert training_count(owner) == 1
            assert checkpoint_count(owner) == 0
            assert Outbox(owner).cursor(learning.AUTOPSY_CONSUMER) is None
            assert pending_children() == []
            await learning.close()

    asyncio.run(case())


def test_waiting_on_paper_never_occupies_the_core_writer(
    owner: WriterThread, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def case() -> None:
        with rig(tmp_path / "separate-owner-wait") as paper:
            await original_cut(paper, owner)
            loop = asyncio.get_running_loop()
            entered, admitted = asyncio.Event(), asyncio.Event()
            release = threading.Event()

            def block_paper(_writer: WriterConnection) -> None:
                loop.call_soon_threadsafe(entered.set)
                if not release.wait(WAIT_S):
                    raise TimeoutError("controlled PAPER writer not released")

            blocker = asyncio.create_task(paper.owner.run(block_paper))
            learning = runtime(owner, paper)
            task: asyncio.Task[object] | None = None
            try:
                await asyncio.wait_for(entered.wait(), timeout=WAIT_S)
                submit = paper.owner._submit_work

                def observed[T](operation: Callable[[WriterConnection], T]) -> Future[T]:
                    actual = submit(operation)
                    loop.call_soon_threadsafe(admitted.set)
                    return actual

                monkeypatch.setattr(paper.owner, "_submit_work", observed)
                task = asyncio.create_task(
                    learning.run_once(deadline_ns=horizon(owner), limit=BATCH_LIMIT)
                )
                await asyncio.wait_for(admitted.wait(), timeout=WAIT_S)
                assert await asyncio.wait_for(
                    owner.run(lambda writer: writer.query("SELECT 1")), timeout=WAIT_S
                ) == [(1,)]
            finally:
                if task is not None:
                    task.cancel()
                release.set()
                await asyncio.wait_for(blocker, timeout=WAIT_S)
                if task is not None:
                    with pytest.raises(asyncio.CancelledError):
                        await asyncio.wait_for(task, timeout=WAIT_S)
                await learning.close()
            assert pending_children() == []

    asyncio.run(case())


def test_cancelled_record_step_joins_late_commit_and_resume_reuses_the_original_result(
    owner: WriterThread, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def case() -> None:
        with rig(tmp_path / "cancelled-record") as paper:
            cut = await original_cut(paper, owner)
            _, sequence = publish(paper.owner, "TRADE_COMPLETED", joined_context(cut))
            learning = runtime(owner, paper)
            loop = asyncio.get_running_loop()
            entered, admitted = asyncio.Event(), asyncio.Event()
            release = threading.Event()

            def occupy(_writer: WriterConnection) -> None:
                loop.call_soon_threadsafe(entered.set)
                if not release.wait(WAIT_S):
                    raise TimeoutError("controlled Core writer not released")

            blocker = asyncio.create_task(owner.run(occupy))
            task: asyncio.Task[object] | None = None
            try:
                await asyncio.wait_for(entered.wait(), timeout=WAIT_S)
                submit = owner._submit_work

                def observed[T](operation: Callable[[WriterConnection], T]) -> Future[T]:
                    future = submit(operation)
                    loop.call_soon_threadsafe(admitted.set)
                    return future

                monkeypatch.setattr(owner, "_submit_work", observed)
                task = asyncio.create_task(
                    learning.run_once(deadline_ns=horizon(owner), limit=BATCH_LIMIT)
                )
                await asyncio.wait_for(admitted.wait(), timeout=WAIT_S)
                with pytest.raises(LearningRuntimeUnavailableError, match="ALREADY_ACTIVE"):
                    await learning.run_once(deadline_ns=horizon(owner), limit=BATCH_LIMIT)
                task.cancel()
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(task, timeout=WAIT_S)
            finally:
                release.set()
                if task is not None and not task.done():
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await asyncio.wait_for(task, timeout=WAIT_S)
                await asyncio.wait_for(blocker, timeout=WAIT_S)
            assert training_count(owner) == 1
            cursor = Outbox(paper.owner).cursor("learn.training.v1")
            assert cursor is not None
            # Cancellation may race the original ACK's completed commit. Both
            # durable outcomes are retained; no in-memory cursor is substituted.
            assert cursor[0] in {sequence - 1, sequence}
            assert pending_children() == []
            result = await learning.run_once(deadline_ns=horizon(owner), limit=BATCH_LIMIT)
            assert training_count(owner) == 1
            resumed_cursor = Outbox(paper.owner).cursor("learn.training.v1")
            assert resumed_cursor is not None
            assert resumed_cursor[0] == sequence
            assert "AUTOPSY_ORIGINAL_OWNER_UNAVAILABLE" in {hold.reason for hold in result.holds}
            await learning.close()

    asyncio.run(case())


def test_late_original_cursor_commit_is_retained_and_reported_as_deadline_error(
    owner: WriterThread, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def case() -> None:
        with rig(tmp_path / "late-cursor") as paper:
            cut = await original_cut(paper, owner)
            _, sequence = publish(paper.owner, "TRADE_COMPLETED", joined_context(cut))
            learning = runtime(owner, paper)
            original_ack = learning.training_source.acknowledge
            deadline_ns = horizon(owner)
            clock = owner.clock
            assert isinstance(clock, ManualClock)

            def late_ack(
                consumer: str, *, through: int, expected_revision: int | None
            ) -> tuple[int, int]:
                committed = original_ack(
                    consumer, through=through, expected_revision=expected_revision
                )
                if through == sequence:
                    clock.advance_ns(deadline_ns - clock.monotonic_ns())
                return committed

            monkeypatch.setattr(learning.training_source, "acknowledge", late_ack)
            with pytest.raises(AutopsyDeadlineError, match="ORIGINAL_DEADLINE_ENDED"):
                await learning.run_once(deadline_ns=deadline_ns, limit=BATCH_LIMIT)
            cursor = Outbox(paper.owner).cursor("learn.training.v1")
            assert cursor is not None
            assert cursor[0] == sequence
            assert training_count(owner) == 1
            assert pending_children() == []
            await learning.close()

    asyncio.run(case())


def test_close_owns_no_shared_writer_and_refuses_future_work(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def case() -> None:
        with rig(tmp_path / "closed-runtime") as paper:
            learning = runtime(owner, paper)
            await learning.close()
            assert not owner.closed
            assert not paper.owner.closed
            with pytest.raises(LearningRuntimeUnavailableError, match="RUNTIME_CLOSED"):
                await learning.run_once(deadline_ns=horizon(owner), limit=BATCH_LIMIT)
            assert pending_children() == []

    asyncio.run(case())
