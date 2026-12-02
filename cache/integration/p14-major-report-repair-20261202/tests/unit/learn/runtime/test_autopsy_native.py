"""Real Core Store checkpoints; controlled source fixtures are not producer acceptance."""

from __future__ import annotations

import asyncio
import sqlite3
import threading
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.runtime.test_gate_runtime import owner
from tests.unit.learn.test_records import clean_facts, policy, training_example
from tests.unit.paper import rig
from trader.learn.memory.autopsy_ai import (
    AutopsyDeadlineError,
    AutopsyProgress,
    AutopsyRuntimeError,
    AutopsySubject,
)
from trader.learn.memory.native_source import (
    NativeAutopsySource,
    OriginalAutopsySourceUnavailableError,
)
from trader.learn.memory.native_store import NativeAutopsyStore, original_blind
from trader.store.audit_db import AuditLog
from trader.store.repos.base import RepositoryConflictError
from trader.store.repos.learn_training import LearnTrainingRepository
from trader.store.writer_thread import WriterThread
from trader_domain.brain_catalog import ProviderId
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.learn_adapt import Proposer
from trader_domain.learn_autopsy import (
    AutopsyJob,
    AutopsySkipped,
    BudgetDecision,
    Pass1Record,
    Pass2Request,
    admit_pass2,
    record_pass1,
    select_for_autopsy,
    start_autopsy,
)
from trader_domain.paper_results import PaperResultBatch, eligible_paper_results

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.repos.learn_training import StoredTraining
    from trader_domain.venue_models import VenueScope

__all__ = ["owner"]

D = Decimal
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
CLOSE_UTC_NS = 50
PASS1_HASH = "b" * 64


def deadline(owner: WriterThread) -> int:
    return owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def retained(
    repository: LearnTrainingRepository,
    *,
    exclusions: tuple[str, ...] = (),
    c1: bool = True,
    cut: PaperResultBatch | None = None,
) -> StoredTraining:
    example = training_example()
    source: dict[str, object] = {
        "training_example": loads_strict(example.canonical_bytes()),
        "paper_result_event_id": "paper-original" if cut is None else cut.saved.event_id,
        "paper_result_sequence": 1 if cut is None else cut.saved.sequence,
    }
    if c1:
        source["c1_facts"] = loads_strict(clean_facts().canonical_bytes())
        source["c1_policy_hash"] = policy().policy_hash
    quality = {
        "event_id": "paper-original" if cut is None else cut.saved.event_id,
        "sequence": 1 if cut is None else cut.saved.sequence,
        "revision": 1 if cut is None else cut.saved.revision,
        "closed_utc_ns": CLOSE_UTC_NS if cut is None else cut.saved.transition.utc_ns,
        "coverage_complete": not exclusions,
        "quality": "COMPLETE" if not exclusions else "INCOMPLETE",
        "unreplayed_gaps": [],
    }
    return repository.record_training(
        example,
        source_event_id="original-close",
        source_json=canonical_bytes(source),
        quality_json=canonical_bytes(quality),
        exclusions=exclusions,
        deadline_ns=deadline(repository.owner),
    )


def checkpoint(stored: StoredTraining, *, granted: bool = False) -> AutopsyProgress:
    example = stored.example
    selection = select_for_autopsy(
        example.identity,
        realised_r=example.outcome.net_r,
        loss_class=example.outcome.loss_class,
        win_sample_rate=D(1),
    )
    subject = AutopsySubject(
        example_id=example.example_id,
        selection=selection,
        blind=original_blind(example),
    )
    budget = BudgetDecision(
        trade_id=example.identity.trade_id,
        provider=ProviderId.OLLAMA,
        priority="LOWEST",
        used_today=0,
        max_per_day=1 if granted else 0,
        decided_ns=stored.recorded_ns,
    )
    return AutopsyProgress(subject=subject, record=start_autopsy(selection, budget))


def next_pass1(
    before: AutopsyProgress, owner: WriterThread, *, answer_ref: str = "unit-original-pass1"
) -> AutopsyProgress:
    assert isinstance(before.record, AutopsyJob)
    answer = Pass1Record(
        trade_id=before.subject.selection.identity.trade_id,
        input_digest=before.subject.blind.digest(),
        reviewer=Proposer(
            kind="AI",
            provider=before.record.budget.provider,
            model="unit-original-model",
            cli_version="unit-original-cli",
            episode_ref="unit-original-episode",
            actor_ref="unit-original-reviewer",
        ),
        answer_ref=answer_ref,
        answer_hash=PASS1_HASH,
        stored_ns=owner.clock.now_utc_ns(),
    )
    return AutopsyProgress(
        subject=before.subject,
        record=record_pass1(before.record, before.subject.blind, answer),
    )


def count(owner: WriterThread) -> int:
    rows = owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM learn_autopsy_checkpoint"))
    value = rows[0][0]
    assert type(value) is int
    return value


def test_actual_skip_survives_restart_without_another_checkpoint(owner: WriterThread) -> None:
    repository = LearnTrainingRepository(owner)
    original = checkpoint(retained(repository))
    assert isinstance(original.record, AutopsySkipped)
    store = NativeAutopsyStore(repository)
    saved = asyncio.run(store.compare_exchange(None, original, deadline_ns=deadline(owner)))
    assert saved == original
    assert count(owner) == 1
    assert asyncio.run(store.compare_exchange(None, original, deadline_ns=deadline(owner))) == saved
    assert count(owner) == 1
    settings, clock = owner.settings, owner.clock
    owner.close()
    restarted = WriterThread(settings, clock)
    try:
        recovered = NativeAutopsyStore(LearnTrainingRepository(restarted))
        assert (
            asyncio.run(
                recovered.load(original.subject.example_id, deadline_ns=deadline(restarted))
            )
            == saved
        )
        assert count(restarted) == 1
        restarted.call(lambda writer: AuditLog(writer, clock).verify())
    finally:
        restarted.close()


def test_actual_pass1_cas_rejects_stale_caller_and_reuses_only_the_original_before(
    owner: WriterThread,
) -> None:
    repository = LearnTrainingRepository(owner)
    initial = checkpoint(retained(repository), granted=True)
    store = NativeAutopsyStore(repository)
    asyncio.run(store.compare_exchange(None, initial, deadline_ns=deadline(owner)))
    after = next_pass1(initial, owner)
    assert count(owner) == 1
    assert asyncio.run(store.compare_exchange(initial, after, deadline_ns=deadline(owner))) == after
    assert asyncio.run(store.compare_exchange(initial, after, deadline_ns=deadline(owner))) == after
    assert count(owner) == 2
    competing = next_pass1(initial, owner, answer_ref="unit-competing-original-pass1")
    with pytest.raises(RepositoryConflictError):
        asyncio.run(store.compare_exchange(initial, competing, deadline_ns=deadline(owner)))
    assert asyncio.run(store.load(initial.subject.example_id, deadline_ns=deadline(owner))) == after


def test_original_full_failure_rolls_back_pending_audit_and_checkpoint(
    owner: WriterThread,
) -> None:
    repository = LearnTrainingRepository(owner)
    progress = checkpoint(retained(repository))
    head = owner.call(lambda writer: AuditLog(writer, owner.clock).head())
    owner.call(
        lambda writer: writer.execute(
            "CREATE TEMP TRIGGER fail_autopsy_checkpoint BEFORE INSERT ON "
            "learn_autopsy_checkpoint BEGIN SELECT RAISE(ABORT,'checkpoint disk failure'); END"
        )
    )
    try:
        with pytest.raises(sqlite3.IntegrityError):
            asyncio.run(
                NativeAutopsyStore(repository).compare_exchange(
                    None, progress, deadline_ns=deadline(owner)
                )
            )
        assert count(owner) == 0
        assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == head
        assert repository.autopsy_capture(progress.subject.example_id) is None
    finally:
        owner.call(lambda writer: writer.execute("DROP TRIGGER fail_autopsy_checkpoint"))


def test_expired_original_deadline_writes_nothing(owner: WriterThread) -> None:
    repository = LearnTrainingRepository(owner)
    progress = checkpoint(retained(repository))
    with pytest.raises(AutopsyDeadlineError):
        asyncio.run(NativeAutopsyStore(repository).compare_exchange(None, progress, deadline_ns=0))
    assert count(owner) == 0


def test_cancellation_settles_admitted_original_full_and_keeps_the_result(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = LearnTrainingRepository(owner)
    progress = checkpoint(retained(repository))
    native_commit = repository.autopsy_compare_exchange
    released = threading.Event()

    async def scenario() -> None:
        entered = asyncio.Event()
        loop = asyncio.get_running_loop()

        def paused(
            example_id: str, expected_revision: int, before: bytes | None, after: bytes
        ) -> bytes:
            loop.call_soon_threadsafe(entered.set)
            if not released.wait(WAIT_S):
                raise TimeoutError("unit admitted commit was not released")
            return native_commit(example_id, expected_revision, before, after)

        monkeypatch.setattr(repository, "autopsy_compare_exchange", paused)
        task = asyncio.create_task(
            NativeAutopsyStore(repository).compare_exchange(
                None, progress, deadline_ns=deadline(owner)
            )
        )
        try:
            await asyncio.wait_for(entered.wait(), timeout=WAIT_S)
            task.cancel()
            released.set()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(task, timeout=WAIT_S)
        finally:
            released.set()
            if not task.done():
                await asyncio.wait_for(task, timeout=WAIT_S)
        assert count(owner) == 1
        assert repository.autopsy_capture(progress.subject.example_id) is not None
        pending = [
            item
            for item in asyncio.all_tasks()
            if item is not asyncio.current_task() and not item.done()
        ]
        assert pending == []

    asyncio.run(scenario())


class MissingOriginalPaper:
    """No original cut, never a fabricated COMPLETE batch."""

    def __init__(self, owner: WriterThread) -> None:
        self.owner = owner

    def result_batches(
        self, scope: VenueScope, *, after: int, limit: int, deadline_ns: int | None = None
    ) -> tuple[PaperResultBatch, ...]:
        del scope, after, limit, deadline_ns
        return ()


def test_source_requires_the_original_paper_cut_before_preparing_a_brain_job(
    owner: WriterThread,
) -> None:
    repository = LearnTrainingRepository(owner)
    stored = retained(repository)
    source = NativeAutopsySource(
        repository, MissingOriginalPaper(owner), win_sample_rate=D(1), policy=policy()
    )
    with pytest.raises(OriginalAutopsySourceUnavailableError) as caught:
        asyncio.run(source.prepare(stored.example.example_id, deadline_ns=deadline(owner)))
    assert caught.value.args == ("AUTOPSY_PAPER_QUALITY_NOT_COMPLETE",)
    assert count(owner) == 0


def test_source_computes_c1_from_original_facts(
    owner: WriterThread,
) -> None:
    repository = LearnTrainingRepository(owner)
    stored = retained(repository)
    source = NativeAutopsySource(
        repository, MissingOriginalPaper(owner), win_sample_rate=D(1), policy=policy()
    )
    measured = source._code(stored)
    assert measured.c1.all_clean
    assert measured.loss_class is None


def test_source_missing_original_c1_facts_stay_unavailable(owner: WriterThread) -> None:
    repository = LearnTrainingRepository(owner)
    stored = retained(repository, c1=False)
    source = NativeAutopsySource(
        repository, MissingOriginalPaper(owner), win_sample_rate=D(1), policy=policy()
    )
    with pytest.raises(OriginalAutopsySourceUnavailableError) as caught:
        source._code(stored)
    assert caught.value.args == ("AUTOPSY_ORIGINAL_C1_FACTS_UNAVAILABLE",)


def test_later_valid_data_cannot_skip_the_first_durable_boundary(owner: WriterThread) -> None:
    repository = LearnTrainingRepository(owner)
    budgeted = checkpoint(retained(repository), granted=True)
    pass1 = next_pass1(budgeted, owner)
    with pytest.raises(AutopsyRuntimeError) as caught:
        asyncio.run(
            NativeAutopsyStore(repository).compare_exchange(
                None, pass1, deadline_ns=deadline(owner)
            )
        )
    assert caught.value.args == ("AUTOPSY_INITIAL_BUDGET_CHECKPOINT_REQUIRED",)
    assert count(owner) == 0


async def commit_budget_and_refuse_unstored_pass1(
    store: NativeAutopsyStore,
    source: NativeAutopsySource,
    budgeted: AutopsyProgress,
    stored: StoredTraining,
    owner: WriterThread,
    original_horizon: int,
) -> None:
    data_pass1 = next_pass1(budgeted, owner)
    assert isinstance(data_pass1.record, AutopsyJob)
    assert data_pass1.record.pass1 is not None
    data_request = Pass2Request(
        trade_id=stored.example.identity.trade_id,
        pass1_hash=data_pass1.record.pass1.digest(),
        requested_ns=owner.clock.now_utc_ns(),
        realised_r=stored.example.outcome.net_r,
        code=source._code(stored),
    )
    initial_pass2 = AutopsyProgress(
        subject=budgeted.subject,
        record=admit_pass2(data_pass1.record, data_request),
    )
    # Valid L0 DATA alone does not prove a native committed predecessor.
    with pytest.raises(AutopsyRuntimeError) as initial_error:
        await store.compare_exchange(None, initial_pass2, deadline_ns=original_horizon)
    assert initial_error.value.args == ("AUTOPSY_INITIAL_BUDGET_CHECKPOINT_REQUIRED",)
    assert count(owner) == 0

    await store.compare_exchange(None, budgeted, deadline_ns=original_horizon)
    with pytest.raises(AutopsyRuntimeError) as reveal_error:
        await source.reveal(
            stored.example.example_id,
            data_pass1.record.pass1,
            recorded_request=None,
            deadline_ns=original_horizon,
        )
    assert reveal_error.value.args == ("AUTOPSY_DURABLE_PASS1_REQUIRED",)
    with pytest.raises(AutopsyRuntimeError) as skipped_error:
        await store.compare_exchange(budgeted, initial_pass2, deadline_ns=original_horizon)
    assert skipped_error.value.args == ("AUTOPSY_ORIGINAL_STAGE_CHANGED",)
    assert count(owner) == 1


@pytest.mark.parametrize(
    ("budget_to_pass1_utc", "pass1_to_pass2_utc"),
    [(0, 0), (0, -1), (-1, 0), (-1, -1)],
)
def test_actual_checkpoints_order_the_passes_when_observed_utc_is_equal_or_moves_back(
    owner: WriterThread,
    tmp_path: Path,
    budget_to_pass1_utc: int,
    pass1_to_pass2_utc: int,
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper-causal-order") as paper:
            await paper.venue._genesis(paper.market.capture_clock())
            paper.repo.result_baseline()
            await asyncio.to_thread(
                paper.repo.record_restart_results,
                paper.clock.now_utc_ns(),
                deadline_ns=(paper.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS),
            )
            cuts = paper.repo.result_batches(paper.settings.scope, after=0, limit=1)
            assert len(cuts) == 1
            assert eligible_paper_results(cuts) == cuts
            cut = cuts[0]
            clock = owner.clock
            assert isinstance(clock, ManualClock)
            clock.step_utc_ns(cut.saved.transition.utc_ns - clock.now_utc_ns())
            repository = LearnTrainingRepository(owner)
            stored = retained(repository, cut=cut)
            source = NativeAutopsySource(
                repository, paper.repo, win_sample_rate=D(1), policy=policy()
            )
            store = NativeAutopsyStore(repository)
            original_horizon = deadline(owner)
            budgeted = checkpoint(stored, granted=True)
            await commit_budget_and_refuse_unstored_pass1(
                store, source, budgeted, stored, owner, original_horizon
            )

            budget_utc = clock.now_utc_ns()
            original_monotonic = clock.monotonic_ns()
            clock.step_utc_ns(budget_to_pass1_utc)
            committed_pass1 = next_pass1(budgeted, owner)
            assert isinstance(committed_pass1.record, AutopsyJob)
            pass1 = committed_pass1.record.pass1
            assert pass1 is not None
            assert pass1.stored_ns == budget_utc + budget_to_pass1_utc
            await store.compare_exchange(budgeted, committed_pass1, deadline_ns=original_horizon)
            clock.step_utc_ns(pass1_to_pass2_utc)
            observed_utc = clock.now_utc_ns()
            reveal = await source.reveal(
                stored.example.example_id,
                pass1,
                recorded_request=None,
                deadline_ns=original_horizon,
            )
            assert reveal.request.requested_ns == observed_utc
            assert observed_utc == pass1.stored_ns + pass1_to_pass2_utc
            admitted = AutopsyProgress(
                subject=committed_pass1.subject,
                record=admit_pass2(committed_pass1.record, reveal.request),
            )
            saved = await store.compare_exchange(
                committed_pass1, admitted, deadline_ns=original_horizon
            )
            assert saved == admitted
            assert count(owner) == 3
            assert clock.monotonic_ns() == original_monotonic
            replay = await source.reveal(
                stored.example.example_id,
                pass1,
                recorded_request=reveal.request,
                deadline_ns=original_horizon,
            )
            assert replay.request == reveal.request
            owner.call(lambda writer: AuditLog(writer, owner.clock).verify())

    asyncio.run(scenario())
