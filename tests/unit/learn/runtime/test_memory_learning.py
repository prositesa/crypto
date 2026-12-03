"""Real Core/PAPER reads with controlled training/reviewer DATA, not native P9 acceptance."""

from __future__ import annotations

import asyncio
import threading
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.runtime.test_autopsy_native import checkpoint, next_pass1, retained
from tests.unit.learn.runtime.test_gate_runtime import owner
from tests.unit.learn.runtime.test_learning_runtime import (
    horizon,
    original_cut,
    original_working_cut,
    pending_children,
    publish,
)
from tests.unit.learn.runtime.test_paper_observations import quality_bytes
from tests.unit.learn.test_records import policy as autopsy_policy
from tests.unit.learn.test_records import training_example
from tests.unit.paper import rig
from trader.learn.memory.autopsy_ai import AutopsyDeadlineError, AutopsyProgress
from trader.learn.memory.learning import (
    MemoryHoldCode,
    MemoryLearning,
    MemoryPolicy,
    NativeMemoryStore,
)
from trader.learn.memory.native_source import NativeAutopsySource
from trader.learn.memory.native_store import NativeAutopsyStore
from trader.store.audit_db import AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.learn_memory import LearnMemoryRepository
from trader.store.repos.learn_training import LearnTrainingRepository
from trader.store.writer_thread import WriterThread
from trader_domain.brain_autopsy import AutopsyExampleRef
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_pack import MAX_LESSON_CHARS, RegimeBucket
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.learn_autopsy import (
    AiVerdict,
    AutopsyJob,
    AutopsyReview,
    admit_pass2,
    merge_review,
)
from trader_domain.learn_memory import DAY_NS, LessonState, MemoryStatus, MemoryWindow
from trader_domain.learn_pack import select_lessons
from trader_domain.learn_records import CauseCode, LossClass, TrainingExample
from trader_domain.learn_stats import DecayedMoments, Observation

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable
    from concurrent.futures import Future
    from pathlib import Path

    from tests.unit.paper import Rig
    from trader.learn.memory.learning import MemorySnapshot
    from trader.store.connection import Params, Row
    from trader.store.repos.learn_training import StoredTraining
    from trader_domain.paper_results import PaperResultBatch
    from trader_domain.venue_models import VenueScope

__all__ = ["owner"]

D = Decimal
EXCHANGE_CUT = 10
SNAPSHOT_ID = "memory-unit-original"
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def memory_policy(**changes: object) -> MemoryPolicy:
    example = training_example()
    identity = example.identity
    value: dict[str, object] = {
        "policy_ref": "memory-unit-explicit-policy",
        "lineage_id": identity.lineage_id,
        "strategy_version": identity.strategy_version_id,
        "rule_version": identity.rule_version,
        "plan_family_id": identity.plan_family_id,
        "regime": RegimeBucket.RANGE_NORMAL,
        "half_life_ns": 30 * DAY_NS,
        "max_examples": 10,
        "page_size": 1,
    }
    value.update(changes)
    return MemoryPolicy.from_bytes(canonical_bytes(value))


def audit_sequence(current: WriterThread) -> int:
    return current.call(lambda writer: AuditLog(writer, current.clock).head().sequence)


async def committed_review(
    repository: LearnTrainingRepository,
    paper: Rig,
    stored: StoredTraining,
    *,
    text: str = "Check the original execution evidence before reusing this claim.",
) -> tuple[AutopsyProgress, AutopsyReview]:
    """Actual checkpoint boundaries; reviewer text is explicit controlled unit input."""
    current = repository.owner
    deadline_ns = horizon(current)
    store = NativeAutopsyStore(repository)
    budgeted = checkpoint(stored, granted=True)
    await store.compare_exchange(None, budgeted, deadline_ns=deadline_ns)
    first = next_pass1(budgeted, current)
    await store.compare_exchange(budgeted, first, deadline_ns=deadline_ns)
    assert isinstance(first.record, AutopsyJob)
    assert first.record.pass1 is not None
    source = NativeAutopsySource(
        repository,
        paper.repo,
        win_sample_rate=D(1),
        policy=autopsy_policy(),
    )
    reveal = await source.reveal(
        stored.example.example_id,
        first.record.pass1,
        recorded_request=None,
        deadline_ns=deadline_ns,
    )
    admitted = AutopsyProgress(
        subject=first.subject,
        record=admit_pass2(first.record, reveal.request),
    )
    await store.compare_exchange(first, admitted, deadline_ns=deadline_ns)
    assert isinstance(admitted.record, AutopsyJob)
    # The winning observation has no code loss label. A contrary AI claim is DATA;
    # the existing merge kernel keeps code authoritative.
    answer = AiVerdict(
        primary_cause=CauseCode.NORMAL_LOSS,
        contributing_causes=(),
        loss_class=LossClass.BAD_LOSS,
        text=text,
    )
    review = merge_review(
        admitted.record,
        answer,
        first.record.pass1.reviewer,
        stored.example,
    )
    completed = AutopsyProgress(subject=admitted.subject, record=review)
    await store.compare_exchange(admitted, completed, deadline_ns=deadline_ns)
    return completed, review


def record_example(
    repository: LearnTrainingRepository,
    cut: PaperResultBatch,
    *,
    digit: str,
    exclusions: tuple[str, ...] = (),
) -> StoredTraining:
    """Distinct controlled contexts, each retained in the actual audited Core table."""
    data = loads_strict(training_example().canonical_bytes())
    assert isinstance(data, dict)
    assert isinstance(data["identity"], dict)
    data["example_id"] = "tex_" + digit * 26
    data["identity"] = data["identity"] | {"trade_id": "memory-unit-trade-" + digit}
    example = TrainingExample.from_bytes(canonical_bytes(data))
    return repository.record_training(
        example,
        source_event_id="memory-unit-source-" + digit,
        source_json=canonical_bytes(
            {
                "training_example": loads_strict(example.canonical_bytes()),
                "paper_result_event_id": cut.saved.event_id,
                "paper_result_sequence": cut.saved.sequence,
            }
        ),
        quality_json=quality_bytes(cut),
        exclusions=exclusions,
        deadline_ns=horizon(repository.owner),
    )


async def reviewed_snapshot(
    current: WriterThread,
    paper: Rig,
    *,
    text: str = "Check the original execution evidence before reusing this claim.",
) -> MemorySnapshot:
    """Reusable original-row fixture; a controlled reviewer is not native P9 proof."""
    cut = await original_cut(paper, current)
    repository = LearnTrainingRepository(current)
    stored = retained(repository, cut=cut)
    await committed_review(repository, paper, stored, text=text)
    produced = await MemoryLearning(repository, paper.repo, store=None).produce(
        SNAPSHOT_ID,
        as_of_ns=stored.recorded_ns,
        exchange_at_ns=EXCHANGE_CUT,
        policy=memory_policy(),
        deadline_ns=horizon(current),
    )
    return produced.snapshot


def test_original_review_produces_candidate_with_specific_pass1_and_kernel_moments(  # noqa: PLR0915 -- One original publication's field custody.
    owner: WriterThread, tmp_path: Path
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- Same source-to-kernel custody case.
        with rig(tmp_path / "memory-original-review") as paper:
            cut = await original_cut(paper, owner)
            repository = LearnTrainingRepository(owner)
            stored = retained(repository, cut=cut)
            completed, review = await committed_review(repository, paper, stored)
            before = audit_sequence(owner)
            learning = MemoryLearning(repository, paper.repo, store=None)
            result = await learning.produce(
                SNAPSHOT_ID,
                as_of_ns=stored.recorded_ns,
                exchange_at_ns=EXCHANGE_CUT,
                policy=memory_policy(),
                deadline_ns=horizon(owner),
            )
            snapshot = result.snapshot
            assert result.stored is None
            assert audit_sequence(owner) == before
            assert len(snapshot.sources) == 1
            source = snapshot.sources[0]
            assert source.example_ref == AutopsyExampleRef.of(stored.example)
            assert source.observation.net_r == stored.example.outcome.net_r
            assert source.observation.source_event_id == stored.source_event_id
            assert source.observation.source_sha256 == stored.source_sha256
            assert source.checkpoint_sha256 == completed.digest()
            assert source.review_sha256 == review.digest()
            assert source.pass1_ref == repository.autopsy_pass1_ref(
                stored.example.example_id, review.pass1_hash
            )
            assert source.pass1_ref is not None
            assert source.pass1_ref.checkpoint_revision == 2
            assert source.pass1_ref.pass1_record_sha256 == review.pass1_hash
            assert review.code.loss_class is None
            assert review.merged.loss_class is None
            assert review.merged.ai_loss_class_overridden
            assert len(snapshot.lessons) == 1
            lesson = snapshot.lessons[0]
            assert lesson.state is LessonState.CANDIDATE
            assert snapshot.ties[0].lesson_ref == lesson.lesson_ref
            assert snapshot.ties[0].roles == (Role.FORECASTER,)
            assert snapshot.ties[0].brains == ((ProviderId.OLLAMA, "observed-model"),)
            assert stored.example.example_id in snapshot.ties[0].evidence_refs
            assert select_lessons(snapshot.lessons, at_ns=EXCHANGE_CUT) == ((), 0)
            actual_r = stored.example.outcome.net_r
            assert actual_r is not None
            expected = DecayedMoments.build(
                (
                    Observation(
                        stored.example.timing.trigger_event_t,
                        stored.example.example_id,
                        actual_r,
                    ),
                ),
                now_ns=EXCHANGE_CUT,
                half_life_ns=memory_policy().half_life_ns,
                max_window_observations=memory_policy().max_examples,
            ).snapshot()
            assert tuple(moment.window for moment in snapshot.moments) == tuple(MemoryWindow)
            for projected, original in zip(snapshot.moments, expected, strict=True):
                assert projected.count == original.count
                assert projected.mean == original.mean
                assert projected.variance == original.variance
                assert projected.kish == original.kish
            assert snapshot.memory is not None
            assert snapshot.memory.sample_size == 1
            assert snapshot.memory.wins == 1
            assert snapshot.memory.status is MemoryStatus.INSUFFICIENT_DATA
            assert all(window.n_eff is None for window in snapshot.memory.windows)
            assert snapshot.memory.average_return_r is None
            assert snapshot.memory.win_rate is None
            assert snapshot.patterns == ()
            assert snapshot.hypotheses == ()
            assert {
                MemoryHoldCode.PERSISTENCE_UNAVAILABLE,
                MemoryHoldCode.STATISTICAL_INTERVAL_SOURCE_UNAVAILABLE,
                MemoryHoldCode.PATTERN_SOURCE_UNAVAILABLE,
                MemoryHoldCode.HYPOTHESIS_TRIAL_SOURCE_UNAVAILABLE,
            } <= {hold.code for hold in snapshot.holds}

    asyncio.run(scenario())


def test_missing_completed_autopsy_keeps_original_observation_and_no_lesson(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "memory-incomplete-autopsy") as paper:
            cut = await original_cut(paper, owner)
            repository = LearnTrainingRepository(owner)
            stored = retained(repository, cut=cut)
            budgeted = checkpoint(stored, granted=True)
            await NativeAutopsyStore(repository).compare_exchange(
                None, budgeted, deadline_ns=horizon(owner)
            )
            learning = MemoryLearning(repository, paper.repo, store=None)
            result = await learning.produce(
                SNAPSHOT_ID,
                as_of_ns=stored.recorded_ns,
                exchange_at_ns=EXCHANGE_CUT,
                policy=memory_policy(),
                deadline_ns=horizon(owner),
            )
            assert len(result.snapshot.sources) == 1
            assert result.snapshot.sources[0].checkpoint_sha256 == budgeted.digest()
            assert result.snapshot.sources[0].pass1_ref is None
            assert result.snapshot.sources[0].review_sha256 is None
            assert result.snapshot.lessons == ()
            assert result.snapshot.ties == ()
            assert MemoryHoldCode.AUTOPSY_NOT_COMPLETE in {
                hold.code for hold in result.snapshot.holds
            }
            prompt = await learning.prompt(
                SNAPSHOT_ID,
                role=Role.FORECASTER,
                provider=ProviderId.OLLAMA,
                model="observed-model",
                at_exchange_ns=EXCHANGE_CUT,
                deadline_ns=horizon(owner),
            )
            assert prompt.source is None
            assert prompt.lessons == ()
            assert prompt.self_review == "INSUFFICIENT_DATA"
            assert [hold.code for hold in prompt.holds] == [MemoryHoldCode.PERSISTENCE_UNAVAILABLE]

    asyncio.run(scenario())


def test_oversized_original_ai_text_does_not_create_or_validate_a_lesson(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "memory-original-long-text") as paper:
            cut = await original_cut(paper, owner)
            repository = LearnTrainingRepository(owner)
            stored = retained(repository, cut=cut)
            await committed_review(repository, paper, stored, text="x" * (MAX_LESSON_CHARS + 1))
            result = await MemoryLearning(repository, paper.repo, store=None).produce(
                SNAPSHOT_ID,
                as_of_ns=stored.recorded_ns,
                exchange_at_ns=EXCHANGE_CUT,
                policy=memory_policy(),
                deadline_ns=horizon(owner),
            )
            assert len(result.snapshot.sources) == 1
            assert result.snapshot.lessons == ()
            assert result.snapshot.ties == ()
            assert result.snapshot.moments[0].count == 1
            assert result.snapshot.moments[0].mean == stored.example.outcome.net_r
            assert result.snapshot.memory is not None
            assert result.snapshot.memory.status is MemoryStatus.INSUFFICIENT_DATA
            assert MemoryHoldCode.LESSON_TEXT_UNAVAILABLE in {
                hold.code for hold in result.snapshot.holds
            }

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "selectors",
    [{"lineage_id": None}, {"rule_version": None}, {"plan_family_id": "other-family"}],
)
def test_nullable_selectors_are_exact_and_do_not_match_unrelated_rows(
    owner: WriterThread, tmp_path: Path, selectors: dict[str, object]
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "memory-exact-selector") as paper:
            cut = await original_cut(paper, owner)
            repository = LearnTrainingRepository(owner)
            stored = retained(repository, cut=cut)
            result = await MemoryLearning(repository, paper.repo, store=None).produce(
                SNAPSHOT_ID,
                as_of_ns=stored.recorded_ns,
                exchange_at_ns=EXCHANGE_CUT,
                policy=memory_policy(**selectors),
                deadline_ns=horizon(owner),
            )
            assert result.snapshot.scanned_count == 1
            assert result.snapshot.next_cursor == stored.example.example_id
            assert result.snapshot.sources == ()
            assert result.snapshot.lessons == ()
            assert result.snapshot.memory is None
            assert result.snapshot.moments[0].count == 0

    asyncio.run(scenario())


def test_filtered_raw_first_page_does_not_hide_later_original_training(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "memory-raw-pagination") as paper:
            cut = await original_cut(paper, owner)
            repository = LearnTrainingRepository(owner)
            first = record_example(repository, cut, digit="0", exclusions=("PAPER_INCOMPLETE",))
            second = record_example(repository, cut, digit="1")
            assert first.example.example_id < second.example.example_id
            result = await MemoryLearning(repository, paper.repo, store=None).produce(
                SNAPSHOT_ID,
                as_of_ns=second.recorded_ns,
                exchange_at_ns=EXCHANGE_CUT,
                policy=memory_policy(),
                deadline_ns=horizon(owner),
            )
            assert result.snapshot.scanned_count == 2
            assert result.snapshot.next_cursor == second.example.example_id
            assert not result.snapshot.has_more
            assert [source.observation.example_id for source in result.snapshot.sources] == [
                second.example.example_id
            ]
            bounded = await MemoryLearning(repository, paper.repo, store=None).produce(
                "memory-unit-bounded",
                as_of_ns=second.recorded_ns,
                exchange_at_ns=EXCHANGE_CUT,
                policy=memory_policy(max_examples=1),
                deadline_ns=horizon(owner),
            )
            assert bounded.snapshot.scanned_count == 1
            assert bounded.snapshot.next_cursor == first.example.example_id
            assert bounded.snapshot.has_more
            assert bounded.snapshot.sources == ()
            assert MemoryHoldCode.TRAINING_PAGE_LIMIT in {
                hold.code for hold in bounded.snapshot.holds
            }

    asyncio.run(scenario())


def test_actual_later_paper_gap_excludes_an_old_complete_training_snapshot(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "memory-real-gap") as paper:
            cut = await original_working_cut(paper, owner)
            repository = LearnTrainingRepository(owner)
            stored = retained(repository, cut=cut)
            result = await MemoryLearning(repository, paper.repo, store=None).produce(
                SNAPSHOT_ID,
                as_of_ns=stored.recorded_ns,
                exchange_at_ns=EXCHANGE_CUT,
                policy=memory_policy(),
                deadline_ns=horizon(owner),
            )
            assert len(result.snapshot.sources) == 1
            paper.restart()
            paper.repo.result_baseline()
            paper.clock.advance_ns(NS_PER_S)
            await asyncio.to_thread(
                paper.repo.record_restart_results,
                paper.clock.now_utc_ns(),
                deadline_ns=horizon(paper.owner),
            )
            replay = await MemoryLearning(repository, paper.repo, store=None).produce(
                SNAPSHOT_ID,
                as_of_ns=stored.recorded_ns,
                exchange_at_ns=EXCHANGE_CUT,
                policy=memory_policy(),
                deadline_ns=horizon(owner),
                training_audit_highwater=result.snapshot.cut.training_audit_highwater,
            )
            assert repository.get_training(stored.example.example_id) == stored
            assert replay.snapshot.cut == result.snapshot.cut
            assert replay.snapshot.scanned_count == 1
            assert replay.snapshot.sources == ()
            assert replay.snapshot.lessons == ()
            assert replay.snapshot.memory is None

    asyncio.run(scenario())


def test_expired_original_horizon_stops_before_sql_or_publication(
    owner: WriterThread, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "memory-expired-horizon") as paper:
            cut = await original_cut(paper, owner)
            repository = LearnTrainingRepository(owner)
            stored = retained(repository, cut=cut)
            before = audit_sequence(owner)
            clock = owner.clock
            assert isinstance(clock, ManualClock)
            deadline_ns = clock.monotonic_ns()
            original_query = WriterConnection.query
            queries: list[str] = []

            def observe(writer: WriterConnection, sql: str, parameters: Params = ()) -> list[Row]:
                queries.append(sql)
                return original_query(writer, sql, parameters)

            with monkeypatch.context() as patch:
                patch.setattr(WriterConnection, "query", observe)
                with pytest.raises(AutopsyDeadlineError):
                    await MemoryLearning(repository, paper.repo, store=None).produce(
                        SNAPSHOT_ID,
                        as_of_ns=stored.recorded_ns,
                        exchange_at_ns=EXCHANGE_CUT,
                        policy=memory_policy(),
                        deadline_ns=deadline_ns,
                    )
                assert queries == []
            assert audit_sequence(owner) == before
            assert repository.get_training(stored.example.example_id) == stored

    asyncio.run(scenario())


def test_actual_memory_publication_is_reloaded_before_prompt_and_survives_reopen(
    owner: WriterThread, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "memory-original-full") as paper:
            original = await reviewed_snapshot(owner, paper)
            repository = LearnTrainingRepository(owner)
            memory_repository = LearnMemoryRepository(owner)
            memory_store = NativeMemoryStore(memory_repository)
            learning = MemoryLearning(repository, paper.repo, store=memory_store)
            result = await learning.produce(
                original.snapshot_id,
                as_of_ns=original.cut.as_of_ns,
                exchange_at_ns=original.cut.exchange_at_ns,
                policy=original.policy,
                deadline_ns=horizon(owner),
                training_audit_highwater=original.cut.training_audit_highwater,
            )
            committed = result.stored
            assert committed is not None
            assert committed.revision == 1
            assert committed.snapshot == result.snapshot
            assert len(committed.snapshot.lessons) == 1
            assert committed.snapshot.lessons[0].state is LessonState.CANDIDATE
            assert MemoryHoldCode.PERSISTENCE_UNAVAILABLE not in {
                hold.code for hold in committed.snapshot.holds
            }
            assert owner.call(
                lambda writer: writer.query(
                    "SELECT row_hash FROM audit_log WHERE seq=?", (committed.audit_sequence,)
                )
            ) == [(committed.audit_record_hash,)]
            assert (
                await memory_store.capture(original.snapshot_id, deadline_ns=horizon(owner))
                == committed
            )
            captured: list[str] = []
            actual_capture = memory_repository.capture

            def observed_capture(snapshot_id: str, *, deadline_ns: int) -> object:
                captured.append(snapshot_id)
                return actual_capture(snapshot_id, deadline_ns=deadline_ns)

            with monkeypatch.context() as patch:
                patch.setattr(memory_repository, "capture", observed_capture)
                prompt = await learning.prompt(
                    original.snapshot_id,
                    role=Role.FORECASTER,
                    provider=ProviderId.OLLAMA,
                    model="observed-model",
                    at_exchange_ns=EXCHANGE_CUT,
                    deadline_ns=horizon(owner),
                )
            assert captured == [original.snapshot_id]
            assert prompt.source == committed
            assert prompt.lessons == ()
            assert prompt.self_review == "INSUFFICIENT_DATA"
            assert MemoryHoldCode.PATTERN_SOURCE_UNAVAILABLE in {hold.code for hold in prompt.holds}
            settings, clock = owner.settings, owner.clock
            owner.close()
            restarted = WriterThread(settings, clock)
            try:
                reloaded = await NativeMemoryStore(LearnMemoryRepository(restarted)).capture(
                    original.snapshot_id, deadline_ns=horizon(restarted)
                )
                assert reloaded == committed
                assert audit_sequence(restarted) >= committed.audit_sequence
            finally:
                restarted.close()

    asyncio.run(scenario())


def test_later_cut_reuses_first_published_lesson_without_refreshing_its_observation(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "memory-original-lesson-clock") as paper:
            tentative = await reviewed_snapshot(owner, paper)
            memory_store = NativeMemoryStore(LearnMemoryRepository(owner))
            learning = MemoryLearning(
                LearnTrainingRepository(owner), paper.repo, store=memory_store
            )
            first_exchange_cut = EXCHANGE_CUT + DAY_NS
            first = await learning.produce(
                "memory-first-publication",
                as_of_ns=tentative.cut.as_of_ns,
                exchange_at_ns=first_exchange_cut,
                policy=tentative.policy,
                deadline_ns=horizon(owner),
                training_audit_highwater=tentative.cut.training_audit_highwater,
            )
            first_stored = first.stored
            assert first_stored is not None
            lesson = first_stored.snapshot.lessons[0]
            assert lesson.state is LessonState.CANDIDATE
            assert lesson.created_ns == lesson.last_observed_ns == first_exchange_cut
            assert lesson.created_ns != tentative.lessons[0].created_ns
            first_receipt = await memory_store.get_lesson(
                lesson.lesson_ref, deadline_ns=horizon(owner)
            )
            assert first_receipt is not None
            assert first_receipt.lesson == lesson
            assert first_receipt.snapshot_id == first_stored.snapshot.snapshot_id
            assert first_receipt.snapshot_revision == first_stored.revision
            assert first_receipt.audit_sequence == first_stored.audit_sequence
            assert first_receipt.audit_record_hash == first_stored.audit_record_hash
            publish(owner, "COMPONENT_UNRELATED_MEMORY_OBSERVATION", {"component": "unit"})
            assert audit_sequence(owner) > first_receipt.audit_sequence
            later_exchange_cut = first_exchange_cut + DAY_NS
            later = await learning.produce(
                "memory-later-cut",
                as_of_ns=tentative.cut.as_of_ns,
                exchange_at_ns=later_exchange_cut,
                policy=tentative.policy,
                deadline_ns=horizon(owner),
                training_audit_highwater=tentative.cut.training_audit_highwater,
            )
            assert later.stored is not None
            assert later.snapshot.cut.exchange_at_ns == later_exchange_cut
            assert later.snapshot.sources == first.snapshot.sources
            assert later.snapshot.lessons == (lesson,)
            assert later.snapshot.lessons[0].canonical_bytes() == lesson.canonical_bytes()
            assert later.snapshot.ties == first.snapshot.ties
            assert later.stored.audit_sequence > first_stored.audit_sequence
            assert (
                await memory_store.get_lesson(lesson.lesson_ref, deadline_ns=horizon(owner))
                == first_receipt
            )
            assert owner.call(
                lambda writer: writer.query(
                    "SELECT row_hash FROM audit_log WHERE seq=?",
                    (first_receipt.audit_sequence,),
                )
            ) == [(first_receipt.audit_record_hash,)]
            assert select_lessons(later.snapshot.lessons, at_ns=later_exchange_cut) == ((), 0)
            assert all(
                source.autopsy_availability == "CURRENT_CHECKPOINT"
                for source in later.snapshot.sources
            )
            assert MemoryHoldCode.REVIEW_CAUSAL_CUT_UNAVAILABLE in {
                hold.code for hold in later.snapshot.holds
            }

    asyncio.run(scenario())


@pytest.mark.parametrize("operation", ["produce", "prompt"])
def test_waiting_on_original_paper_quality_keeps_the_core_writer_available(  # noqa: PLR0915 -- One cross-owner read/cancellation lifetime.
    owner: WriterThread,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / ("memory-separate-owner-" + operation)) as paper:
            original = await reviewed_snapshot(owner, paper)
            learning = MemoryLearning(
                LearnTrainingRepository(owner),
                paper.repo,
                store=NativeMemoryStore(LearnMemoryRepository(owner)),
            )
            committed = await learning.produce(
                original.snapshot_id,
                as_of_ns=original.cut.as_of_ns,
                exchange_at_ns=original.cut.exchange_at_ns,
                policy=original.policy,
                deadline_ns=horizon(owner),
                training_audit_highwater=original.cut.training_audit_highwater,
            )
            assert committed.stored is not None
            before = audit_sequence(owner)
            loop = asyncio.get_running_loop()
            entered, admitted = asyncio.Event(), asyncio.Event()
            release, exited = threading.Event(), threading.Event()

            def block_paper(_writer: WriterConnection) -> None:
                loop.call_soon_threadsafe(entered.set)
                try:
                    if not release.wait(WAIT_S):
                        raise TimeoutError("controlled memory PAPER writer not released")
                finally:
                    exited.set()

            blocker = asyncio.create_task(paper.owner.run(block_paper))
            task: asyncio.Task[object] | None = None
            try:
                await asyncio.wait_for(entered.wait(), timeout=WAIT_S)
                submit = paper.owner._submit_work

                def observed[T](work: Callable[[WriterConnection], T]) -> Future[T]:
                    actual = submit(work)
                    loop.call_soon_threadsafe(admitted.set)
                    return actual

                monkeypatch.setattr(paper.owner, "_submit_work", observed)
                deadline_ns = horizon(owner)
                if operation == "produce":
                    task = asyncio.create_task(
                        learning.produce(
                            original.snapshot_id,
                            as_of_ns=original.cut.as_of_ns,
                            exchange_at_ns=original.cut.exchange_at_ns,
                            policy=original.policy,
                            deadline_ns=deadline_ns,
                            training_audit_highwater=original.cut.training_audit_highwater,
                        )
                    )
                else:
                    task = asyncio.create_task(
                        learning.prompt(
                            original.snapshot_id,
                            role=Role.FORECASTER,
                            provider=ProviderId.OLLAMA,
                            model="observed-model",
                            at_exchange_ns=EXCHANGE_CUT,
                            deadline_ns=deadline_ns,
                        )
                    )
                await asyncio.wait_for(admitted.wait(), timeout=WAIT_S)
                assert not release.is_set()
                assert not exited.is_set()
                assert not task.done()
                # This actual Core job must complete while the physical PAPER
                # owner remains occupied. A Core job awaiting PAPER cannot pass.
                assert await asyncio.wait_for(
                    owner.run(lambda writer: writer.query("SELECT 1")), timeout=WAIT_S
                ) == [(1,)]
                assert not release.is_set()
                assert not exited.is_set()
            finally:
                if task is not None:
                    task.cancel()
                release.set()
                await asyncio.wait_for(blocker, timeout=WAIT_S)
                if task is not None:
                    with pytest.raises(asyncio.CancelledError):
                        await asyncio.wait_for(task, timeout=WAIT_S)
            assert audit_sequence(owner) == before
            assert pending_children() == []
            assert await paper.owner.run(lambda writer: writer.query("SELECT 1")) == [(1,)]

    asyncio.run(scenario())


def test_cancelled_original_paper_read_retains_its_real_failure_and_settles_worker(  # noqa: PLR0915 -- The original error and both owner lifetimes are one causal case.
    owner: WriterThread, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- Keep the source failure and cancellation cleanup together.
        with rig(tmp_path / "memory-cancelled-source-error") as paper:
            cut = await original_cut(paper, owner)
            repository = LearnTrainingRepository(owner)
            stored = retained(repository, cut=cut)
            learning = MemoryLearning(repository, paper.repo, store=None)
            loop = asyncio.get_running_loop()
            entered, cancellation_delivered = asyncio.Event(), asyncio.Event()
            release, finished = threading.Event(), threading.Event()
            failure = OSError("controlled original memory PAPER read failure")
            actual_sync = paper.repo._sync
            actual_results = paper.repo.result_batches
            deadline_ns = horizon(owner)
            original_deadlines: list[int | None] = []

            def original_results(
                scope: VenueScope, *, after: int, limit: int, deadline_ns: int | None = None
            ) -> tuple[PaperResultBatch, ...]:
                original_deadlines.append(deadline_ns)
                return actual_results(scope, after=after, limit=limit, deadline_ns=deadline_ns)

            def failing_original_read(
                writer: WriterConnection, scopes: Iterable[VenueScope]
            ) -> None:
                actual_sync(writer, scopes)
                loop.call_soon_threadsafe(entered.set)
                try:
                    if not release.wait(WAIT_S):
                        raise TimeoutError("controlled original memory read not released")
                    raise failure
                finally:
                    finished.set()

            monkeypatch.setattr(paper.repo, "_sync", failing_original_read)
            monkeypatch.setattr(paper.repo, "result_batches", original_results)
            before = audit_sequence(owner)
            task = asyncio.create_task(
                learning.produce(
                    SNAPSHOT_ID,
                    as_of_ns=stored.recorded_ns,
                    exchange_at_ns=EXCHANGE_CUT,
                    policy=memory_policy(),
                    deadline_ns=deadline_ns,
                )
            )
            try:
                await asyncio.wait_for(entered.wait(), timeout=WAIT_S)
                assert await asyncio.wait_for(
                    owner.run(lambda writer: writer.query("SELECT 1")), timeout=WAIT_S
                ) == [(1,)]
                task.cancel()
                # The cancellation continuation is queued before this marker;
                # let it retain the worker before allowing the original I/O error.
                loop.call_soon(cancellation_delivered.set)
                await asyncio.wait_for(cancellation_delivered.wait(), timeout=WAIT_S)
                assert not task.done()
                release.set()
                with pytest.raises(BaseExceptionGroup) as caught:
                    await asyncio.wait_for(task, timeout=WAIT_S)
                assert any(
                    isinstance(error, asyncio.CancelledError) for error in caught.value.exceptions
                )
                assert failure in caught.value.exceptions
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), timeout=WAIT_S)
            assert finished.is_set()
            assert original_deadlines == [deadline_ns]
            assert pending_children() == []
            assert audit_sequence(owner) == before
            assert repository.get_training(stored.example.example_id) == stored
            assert await paper.owner.run(lambda writer: writer.query("SELECT 1")) == [(1,)]

    asyncio.run(scenario())
