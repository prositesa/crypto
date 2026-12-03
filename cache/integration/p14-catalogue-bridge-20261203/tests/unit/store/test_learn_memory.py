"""Actual Core FULL memory custody; controlled review inputs attest no native P9 authority."""

from __future__ import annotations

import asyncio
import sqlite3
import threading
from hashlib import sha256
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.runtime.test_gate_runtime import owner
from tests.unit.learn.runtime.test_learning_runtime import horizon
from tests.unit.learn.runtime.test_memory_learning import reviewed_snapshot
from tests.unit.paper import rig
from trader.learn.memory.learning import MemoryLearning, MemorySnapshot, NativeMemoryStore
from trader.store.audit_db import AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.base import RepositoryConflictError
from trader.store.repos.learn_memory import LearnMemoryRepository
from trader.store.repos.learn_training import LearnTrainingRepository
from trader_domain.brain_catalog import ProviderId
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock
from trader_domain.learn_adapt import Proposer
from trader_domain.learn_hypothesis import hypothesis_from_ai

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.paper import Rig
    from trader.store.connection import Params, Row, WriteResult
    from trader.store.repos.learn_memory import StoredMemoryBytes
    from trader.store.writer_thread import WriterThread

__all__ = ["owner"]


def _counts(current: WriterThread) -> tuple[int, ...]:
    def read(writer: WriterConnection) -> tuple[int, ...]:
        values = (
            writer.query("SELECT COUNT(*) FROM learn_memory_snapshot")[0][0],
            writer.query("SELECT COUNT(*) FROM memory_record")[0][0],
            writer.query("SELECT COUNT(*) FROM lesson")[0][0],
            writer.query("SELECT COUNT(*) FROM hypothesis")[0][0],
            writer.query("SELECT COUNT(*) FROM audit_log")[0][0],
            writer.query("SELECT COUNT(*) FROM event_outbox")[0][0],
        )
        assert all(type(value) is int for value in values)
        return tuple(int(value) for value in values)  # type: ignore[arg-type]

    return current.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


async def _next(current: WriterThread, paper: Rig, previous: MemorySnapshot) -> MemorySnapshot:
    produced = await MemoryLearning(
        LearnTrainingRepository(current), paper.repo, store=None
    ).produce(
        previous.snapshot_id,
        as_of_ns=previous.cut.as_of_ns,
        exchange_at_ns=previous.cut.exchange_at_ns + 1,
        policy=previous.policy,
        deadline_ns=horizon(current),
    )
    # A new proposed cut keeps the already committed origin of this same immutable review.
    # These are the actual Store's original lessons, never synthetic dates or verdicts.
    return MemorySnapshot(**(produced.snapshot.model_dump() | {"lessons": previous.lessons}))


def test_original_bytes_typed_projections_and_specific_audit_outbox_share_full(
    owner: WriterThread,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "memory-projections") as paper:
            snapshot = await reviewed_snapshot(owner, paper)
            # A domain-produced research statement is DATA, with no trial, metric or gate grant.
            hypothesis = hypothesis_from_ai(
                hypothesis_ref="memory-controlled-research-proposal",
                proposer=Proposer(
                    kind="AI",
                    provider=ProviderId.OLLAMA,
                    model="observed-research-model",
                    cli_version="observed-cli",
                    episode_ref="controlled-research-episode",
                    actor_ref="research",
                ),
                statement="Compare the original execution outcomes in a future registered study.",
                registered_ns=snapshot.cut.exchange_at_ns,
                window_open_ns=snapshot.cut.exchange_at_ns + 1,
            )
            snapshot = MemorySnapshot(**(snapshot.model_dump() | {"hypotheses": (hypothesis,)}))
            assert snapshot.memory is not None
            assert len(snapshot.lessons) == 1
            repository = LearnMemoryRepository(owner)
            observed = []
            original = WriterConnection.execute

            def execute(writer: WriterConnection, sql: str, params: Params = ()) -> WriteResult:
                if "INSERT INTO lesson(" in sql:
                    observed.append((writer.transaction_active, writer.query("PRAGMA synchronous")))
                return original(writer, sql, params)

            with monkeypatch.context() as patch:
                patch.setattr(WriterConnection, "execute", execute)
                stored = repository.compare_exchange(
                    snapshot.snapshot_id,
                    0,
                    None,
                    snapshot.canonical_bytes(),
                    deadline_ns=horizon(owner),
                )
            assert observed == [(True, [(2,)])]
            assert stored.snapshot_json == snapshot.canonical_bytes()
            assert stored.revision == 1
            assert repository.capture(snapshot.snapshot_id, deadline_ns=horizon(owner)) == stored

            def verify(writer: WriterConnection) -> None:
                assert snapshot.memory is not None
                audit = AuditLog(writer, owner.clock)
                audit.verify_new()
                payload = audit.payload(stored.audit_sequence)
                assert payload["snapshot_sha256"] == sha256(snapshot.canonical_bytes()).hexdigest()
                assert canonical_bytes(payload["snapshot"]) == snapshot.canonical_bytes()
                assert writer.query(
                    "SELECT row_hash,ts_utc_ns FROM audit_log WHERE seq=?", (stored.audit_sequence,)
                ) == [(stored.audit_record_hash, stored.recorded_ns)]
                assert writer.query("SELECT record_json,audit_seq FROM memory_record") == [
                    (snapshot.memory.canonical_bytes().decode("ascii"), stored.audit_sequence)
                ]
                assert writer.query("SELECT lesson_ref,lesson_json,audit_seq FROM lesson") == [
                    (
                        snapshot.lessons[0].lesson_ref,
                        snapshot.lessons[0].canonical_bytes().decode("ascii"),
                        stored.audit_sequence,
                    )
                ]
                assert writer.query(
                    "SELECT hypothesis_ref,hypothesis_json,audit_seq FROM hypothesis"
                ) == [
                    (
                        hypothesis.hypothesis_ref,
                        hypothesis.canonical_bytes().decode("ascii"),
                        stored.audit_sequence,
                    )
                ]
                assert writer.query(
                    "SELECT COUNT(*) FROM event_outbox WHERE kind='LEARN_MEMORY_COMMITTED'"
                ) == [(1,)]

            owner.call(verify, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)

    asyncio.run(scenario())


def test_exact_completed_replay_after_later_commit_and_expiry_returns_original_result(
    owner: WriterThread,
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "memory-original-replay") as paper:
            snapshot = await reviewed_snapshot(owner, paper)
            repository = LearnMemoryRepository(owner)
            original_horizon = horizon(owner)
            first = repository.compare_exchange(
                snapshot.snapshot_id,
                0,
                None,
                snapshot.canonical_bytes(),
                deadline_ns=original_horizon,
            )
            later = await _next(owner, paper, snapshot)
            clock = owner.clock
            assert isinstance(clock, ManualClock)
            clock.step_utc_ns(-1)
            raw_utc = clock.now_utc_ns()
            second = repository.compare_exchange(
                snapshot.snapshot_id,
                1,
                first.snapshot_json,
                later.canonical_bytes(),
                deadline_ns=original_horizon,
            )
            assert second.recorded_ns == raw_utc
            assert second.recorded_ns < first.recorded_ns
            assert second.audit_sequence > first.audit_sequence
            third = await _next(owner, paper, later)
            clock.advance_ns(original_horizon - clock.monotonic_ns())
            before = _counts(owner)

            replayed = repository.compare_exchange(
                snapshot.snapshot_id,
                0,
                None,
                snapshot.canonical_bytes(),
                deadline_ns=original_horizon,
            )

            assert replayed == first
            assert _counts(owner) == before
            with pytest.raises(TimeoutError, match="MEMORY_ORIGINAL_DEADLINE_EXPIRED"):
                repository.compare_exchange(
                    snapshot.snapshot_id,
                    2,
                    second.snapshot_json,
                    third.canonical_bytes(),
                    deadline_ns=original_horizon,
                )
            assert _counts(owner) == before
            with pytest.raises(RepositoryConflictError, match="MEMORY_SNAPSHOT_CAS_LOST"):
                repository.compare_exchange(
                    snapshot.snapshot_id,
                    0,
                    None,
                    later.canonical_bytes(),
                    deadline_ns=horizon(owner),
                )
            assert repository.capture(snapshot.snapshot_id, deadline_ns=horizon(owner)) == second

    asyncio.run(scenario())


def test_actual_sqlite_lesson_abort_rolls_back_snapshot_projections_audit_and_outbox(
    owner: WriterThread,
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "memory-atomic-abort") as paper:
            snapshot = await reviewed_snapshot(owner, paper)
            repository = LearnMemoryRepository(owner)
            owner.call(
                lambda writer: writer.execute(
                    "CREATE TRIGGER unit_memory_abort BEFORE INSERT ON lesson BEGIN "
                    "SELECT RAISE(ABORT,'original memory projection failure'); END;"
                )
            )
            before = _counts(owner)
            try:
                with pytest.raises(
                    sqlite3.IntegrityError, match="original memory projection failure"
                ):
                    repository.compare_exchange(
                        snapshot.snapshot_id,
                        0,
                        None,
                        snapshot.canonical_bytes(),
                        deadline_ns=horizon(owner),
                    )
                assert _counts(owner) == before
                assert repository.capture(snapshot.snapshot_id, deadline_ns=horizon(owner)) is None
            finally:
                owner.call(lambda writer: writer.execute("DROP TRIGGER unit_memory_abort"))
            committed = repository.compare_exchange(
                snapshot.snapshot_id,
                0,
                None,
                snapshot.canonical_bytes(),
                deadline_ns=horizon(owner),
            )
            assert committed.revision == 1

    asyncio.run(scenario())


@pytest.mark.parametrize("operation", ["capture", "source-recheck"])
def test_original_deadline_expires_inside_actual_sql_and_restores_the_writer_lease(
    owner: WriterThread,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / ("memory-sql-budget-" + operation)) as paper:
            snapshot = await reviewed_snapshot(owner, paper)
            repository = LearnMemoryRepository(owner)
            first = repository.compare_exchange(
                snapshot.snapshot_id,
                0,
                None,
                snapshot.canonical_bytes(),
                deadline_ns=horizon(owner),
            )
            later = await _next(owner, paper, snapshot)
            original_horizon = horizon(owner)
            clock = owner.clock
            assert isinstance(clock, ManualClock)
            original_query = WriterConnection.query
            tripped = False
            before = _counts(owner)

            def query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
                nonlocal tripped
                rows = original_query(writer, sql, params)
                target = (
                    "FROM learn_memory_snapshot WHERE snapshot_id"
                    if operation == "capture"
                    else "FROM training_example WHERE example_id"
                )
                if not tripped and target in sql:
                    tripped = True
                    clock.advance_ns(original_horizon - clock.monotonic_ns())
                return rows

            with monkeypatch.context() as patch:
                patch.setattr(WriterConnection, "query", query)
                if operation == "capture":
                    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_EXPIRED"):
                        repository.capture(snapshot.snapshot_id, deadline_ns=original_horizon)
                else:
                    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_EXPIRED"):
                        repository.compare_exchange(
                            snapshot.snapshot_id,
                            1,
                            first.snapshot_json,
                            later.canonical_bytes(),
                            deadline_ns=original_horizon,
                        )
            assert tripped
            assert _counts(owner) == before
            assert repository.capture(snapshot.snapshot_id, deadline_ns=horizon(owner)) == first

    asyncio.run(scenario())


def test_capture_keeps_an_active_earlier_parent_read_budget(
    owner: WriterThread,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "memory-parent-budget") as paper:
            snapshot = await reviewed_snapshot(owner, paper)
            repository = LearnMemoryRepository(owner)
            stored = repository.compare_exchange(
                snapshot.snapshot_id,
                0,
                None,
                snapshot.canonical_bytes(),
                deadline_ns=horizon(owner),
            )
            clock = owner.clock
            assert isinstance(clock, ManualClock)
            parent_horizon = horizon(owner)
            child_horizon = parent_horizon + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            failure = TimeoutError("original parent memory horizon expired")
            original_query = WriterConnection.query
            tripped = False

            def query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
                nonlocal tripped
                rows = original_query(writer, sql, params)
                if not tripped and "FROM learn_memory_snapshot WHERE snapshot_id" in sql:
                    tripped = True
                    clock.advance_ns(parent_horizon - clock.monotonic_ns())
                return rows

            def read(writer: WriterConnection) -> None:
                def check() -> None:
                    if clock.monotonic_ns() >= parent_horizon:
                        raise failure

                with writer.transaction(), writer.read_budget(check):
                    repository.capture(snapshot.snapshot_id, deadline_ns=child_horizon)

            with monkeypatch.context() as patch:
                patch.setattr(WriterConnection, "query", query)
                with pytest.raises(TimeoutError) as observed:
                    owner.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
            assert observed.value is failure
            assert tripped
            assert repository.capture(snapshot.snapshot_id, deadline_ns=horizon(owner)) == stored

    asyncio.run(scenario())


def test_original_lesson_lookup_and_full_cas_keep_one_immutable_review_observation(
    owner: WriterThread,
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "memory-first-observation") as paper:
            snapshot = await reviewed_snapshot(owner, paper)
            repository = LearnMemoryRepository(owner)
            assert (
                repository.get_lesson(snapshot.lessons[0].lesson_ref, deadline_ns=horizon(owner))
                is None
            )
            # Both genuine producers saw no persisted first origin before this initial commit.
            racing = await MemoryLearning(
                LearnTrainingRepository(owner), paper.repo, store=None
            ).produce(
                snapshot.snapshot_id,
                as_of_ns=snapshot.cut.as_of_ns,
                exchange_at_ns=snapshot.cut.exchange_at_ns + 1,
                policy=snapshot.policy,
                deadline_ns=horizon(owner),
            )
            first = repository.compare_exchange(
                snapshot.snapshot_id,
                0,
                None,
                snapshot.canonical_bytes(),
                deadline_ns=horizon(owner),
            )
            before = _counts(owner)
            with pytest.raises(
                RepositoryConflictError, match="MEMORY_CANDIDATE_ORIGINAL_OBSERVATION_CHANGED"
            ):
                repository.compare_exchange(
                    snapshot.snapshot_id,
                    1,
                    first.snapshot_json,
                    racing.snapshot.canonical_bytes(),
                    deadline_ns=horizon(owner),
                )
            assert _counts(owner) == before
            recut = await _next(owner, paper, snapshot)
            repository.compare_exchange(
                snapshot.snapshot_id,
                1,
                first.snapshot_json,
                recut.canonical_bytes(),
                deadline_ns=horizon(owner),
            )
            original = repository.get_lesson(
                snapshot.lessons[0].lesson_ref, deadline_ns=horizon(owner)
            )
            assert original is not None
            assert original.lesson_json == snapshot.lessons[0].canonical_bytes()
            assert original.snapshot_id == snapshot.snapshot_id
            assert original.snapshot_revision == 1
            assert original.audit_sequence == first.audit_sequence
            assert original.audit_record_hash == first.audit_record_hash
            assert original.recorded_ns == first.recorded_ns

    asyncio.run(scenario())


def test_cancel_after_actual_commit_retains_original_memory_receipt_and_settles_owner_job(
    owner: WriterThread,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "memory-completed-cancel") as paper:
            snapshot = await reviewed_snapshot(owner, paper)
            repository = LearnMemoryRepository(owner)
            native = NativeMemoryStore(repository)
            committed, release = threading.Event(), threading.Event()
            original = LearnMemoryRepository.compare_exchange
            receipts = []

            def publish(
                instance: LearnMemoryRepository,
                snapshot_id: str,
                expected_revision: int,
                before_json: bytes | None,
                after_json: bytes,
                *,
                deadline_ns: int,
            ) -> StoredMemoryBytes:
                result = original(
                    instance,
                    snapshot_id,
                    expected_revision,
                    before_json,
                    after_json,
                    deadline_ns=deadline_ns,
                )
                receipts.append(result)
                committed.set()  # The actual original Writer transaction has returned after COMMIT.
                if not release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    raise TimeoutError("completed memory callback was not released")
                return result

            with monkeypatch.context() as patch:
                patch.setattr(LearnMemoryRepository, "compare_exchange", publish)
                task = asyncio.create_task(
                    native.compare_exchange(None, snapshot, deadline_ns=horizon(owner))
                )
                try:
                    assert await asyncio.to_thread(
                        committed.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                    )
                    task.cancel()
                    await asyncio.sleep(0)
                    assert not task.done()
                    release.set()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                finally:
                    release.set()
                    if not task.done():
                        await asyncio.gather(task, return_exceptions=True)
            assert len(receipts) == 1
            assert (
                repository.capture(snapshot.snapshot_id, deadline_ns=horizon(owner)) == receipts[0]
            )
            before = _counts(owner)
            replay = repository.compare_exchange(
                snapshot.snapshot_id,
                0,
                None,
                snapshot.canonical_bytes(),
                deadline_ns=horizon(owner),
            )
            assert replay == receipts[0]
            assert _counts(owner) == before
            assert [
                task
                for task in asyncio.all_tasks()
                if task is not asyncio.current_task() and not task.done()
            ] == []

    asyncio.run(scenario())
