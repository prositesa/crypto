"""UNITDATA native Core interval controls; no HUMAN, trading or promotion grant.

The original registrar, stored promotion states and native policy publications
are real. Their existing storage-only fixture does not claim a passing desk.
Engineering resource allocations below are explicit test inputs.
"""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.promo.test_promotion_policy import _config, _hold, _members
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.learn_schedule import (
    EvaluationIntervalNotDue,
    EvaluationIntervalUnavailable,
    LearningScheduleError,
    LearnScheduleRepository,
    StoredEvaluationInterval,
)
from trader.store.repos.promotion_policy import PromotionPolicyRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.learn.promote.policy_source import PolicyMember, StoredPromotionPolicy
    from trader.store.connection import Params, Row

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
_DAY_NS = 86_400_000_000_000
_EVENT_BYTES = 4_194_304
_SOURCE_BYTES = 8_388_608
_AUDIT_ROWS = 4096
_AUDIT_BYTES = 33_554_432


@pytest.fixture
def runtime(tmp_path: Path) -> Iterator[ExecutionStoreRuntime]:
    store = ExecutionStoreRuntime(ManualClock(100), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        yield store
    finally:
        store.close()


def _deadline(store: ExecutionStoreRuntime) -> int:
    return store.clock.monotonic_ns() + _WAIT_NS


def _scheduler(
    policies: PromotionPolicyRepository, *, event_bytes: int = _EVENT_BYTES
) -> LearnScheduleRepository:
    return LearnScheduleRepository(
        policies,
        max_event_bytes=event_bytes,
        max_source_bytes=_SOURCE_BYTES,
        max_audit_rows=_AUDIT_ROWS,
        max_audit_bytes=_AUDIT_BYTES,
    )


async def _prepare(
    store: ExecutionStoreRuntime,
    *,
    count: int = 1,
    initialize: bool = True,
) -> tuple[PromotionPolicyRepository, tuple[PolicyMember, ...], StoredPromotionPolicy]:
    members = await _members(store, count=count)
    if initialize:
        for index, member in enumerate(members):
            await _hold(store, member, f"operation:schedule-unitdata:{index}")
    policies = PromotionPolicyRepository(
        store.core_writer, max_definition_bytes=262_144, max_audit_rows=_AUDIT_ROWS
    )
    saved = await policies.publish(members=members, deadline_ns=_deadline(store))
    return policies, members, saved


def _events(store: ExecutionStoreRuntime) -> int:
    def read(writer: WriterConnection) -> int:
        ((count,),) = writer.query("SELECT COUNT(*) FROM event_outbox WHERE kind='EVAL_INTERVAL'")
        assert type(count) is int
        return count

    return store.core_writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_first_interval_is_earned_from_original_stage_and_keeps_whole_native_sources(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        policies, members, saved = await _prepare(runtime, count=2)
        repo = _scheduler(policies)
        clock = runtime.clock
        assert isinstance(clock, ManualClock)
        clock.advance_ns(_DAY_NS - 1)
        early = await repo.publish(
            reference=saved.reference, member=members[0], deadline_ns=_deadline(runtime)
        )
        assert isinstance(early, EvaluationIntervalNotDue)
        assert early.anchor_utc_ns == 100
        assert _events(runtime) == 0
        clock.advance_ns(1)
        result = await repo.publish(
            reference=saved.reference, member=members[0], deadline_ns=_deadline(runtime)
        )
        assert isinstance(result, StoredEvaluationInterval)
        payload = result.event.payload
        assert result.event.kind == "EVAL_INTERVAL"
        assert payload["captured_utc_ns"] == 100 + _DAY_NS
        assert payload["anchor_utc_ns"] == 100
        assert payload["interval_s"] == "86400"
        assert payload["member"] == {
            "version_id": members[0].version_id,
            "niche_id": members[0].niche_id,
        }
        assert payload["policy_source"] == saved.reference.model_dump(mode="json")
        lanes, proofs = payload["policy_members"], payload["current_lane_proofs"]
        assert isinstance(lanes, list)
        assert isinstance(proofs, list)
        assert len(lanes) == len(proofs) == 2
        source_cut = payload["source_cut"]
        assert isinstance(source_cut, dict)
        source_sequence, source_hash = source_cut["sequence"], source_cut["row_hash"]
        assert type(source_sequence) is int
        assert type(source_hash) is str
        assert source_sequence < result.audit.sequence

        def read(writer: WriterConnection) -> None:
            with writer.transaction():
                assert (
                    repo.read_pending(writer, event=result.event, deadline_ns=_deadline(runtime))
                    == result
                )
                assert writer.query(
                    "SELECT row_hash FROM audit_log WHERE seq=?", (source_sequence,)
                ) == [(source_hash,)]

        await runtime.core_writer.run(read)
        assert _events(runtime) == 1

    asyncio.run(case())


def test_duplicate_and_delayed_restart_never_emit_catchup_counts(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        policies, members, saved = await _prepare(runtime)
        repo = _scheduler(policies)
        clock = runtime.clock
        assert isinstance(clock, ManualClock)
        clock.advance_ns(12 * _DAY_NS)
        first = await repo.publish(
            reference=saved.reference, member=members[0], deadline_ns=_deadline(runtime)
        )
        assert isinstance(first, StoredEvaluationInterval)
        for _ in range(3):
            assert (
                await _scheduler(policies).publish(
                    reference=saved.reference, member=members[0], deadline_ns=_deadline(runtime)
                )
                == first
            )
        assert _events(runtime) == 1
        clock.advance_ns(_DAY_NS)
        second = await repo.publish(
            reference=saved.reference, member=members[0], deadline_ns=_deadline(runtime)
        )
        assert isinstance(second, StoredEvaluationInterval)
        assert second.event.sequence > first.event.sequence
        assert second.event.payload["anchor_utc_ns"] == first.event.payload["captured_utc_ns"]
        assert _events(runtime) == 2

    asyncio.run(case())


def test_new_state_revision_does_not_reinterpret_an_old_pending_event(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        policies, members, saved = await _prepare(runtime)
        repo = _scheduler(policies)
        clock = runtime.clock
        assert isinstance(clock, ManualClock)
        clock.advance_ns(_DAY_NS)
        first = await repo.publish(
            reference=saved.reference, member=members[0], deadline_ns=_deadline(runtime)
        )
        assert isinstance(first, StoredEvaluationInterval)
        await _hold(runtime, members[0], "operation:schedule-unitdata:fresh-revision")
        current = await repo.publish(
            reference=saved.reference, member=members[0], deadline_ns=_deadline(runtime)
        )
        assert isinstance(current, EvaluationIntervalNotDue)
        assert _events(runtime) == 1
        clock.advance_ns(_DAY_NS)
        second = await repo.publish(
            reference=saved.reference, member=members[0], deadline_ns=_deadline(runtime)
        )
        assert isinstance(second, StoredEvaluationInterval)
        assert (
            second.event.payload["source_binding_sha256"]
            != first.event.payload["source_binding_sha256"]
        )
        assert _events(runtime) == 2

    asyncio.run(case())


def test_changed_selected_native_interval_requires_a_new_actual_policy_publication(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        policies, members, saved = await _prepare(runtime)
        _config(runtime, "promo.eval_interval_s", '"172800"')
        repo = _scheduler(policies)
        stale = await repo.publish(
            reference=saved.reference, member=members[0], deadline_ns=_deadline(runtime)
        )
        assert stale == EvaluationIntervalUnavailable("CURRENT_POLICY_UNAVAILABLE")
        fresh = await policies.publish(members=members, deadline_ns=_deadline(runtime))
        clock = runtime.clock
        assert isinstance(clock, ManualClock)
        clock.advance_ns(_DAY_NS)
        assert isinstance(
            await repo.publish(
                reference=fresh.reference, member=members[0], deadline_ns=_deadline(runtime)
            ),
            EvaluationIntervalNotDue,
        )
        clock.advance_ns(_DAY_NS)
        assert isinstance(
            await repo.publish(
                reference=fresh.reference, member=members[0], deadline_ns=_deadline(runtime)
            ),
            StoredEvaluationInterval,
        )
        assert _events(runtime) == 1

    asyncio.run(case())


def test_uninitialized_native_registration_is_not_an_interval_assignment(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        policies, members, saved = await _prepare(runtime, initialize=False)
        assert await _scheduler(policies).publish(
            reference=saved.reference, member=members[0], deadline_ns=_deadline(runtime)
        ) == EvaluationIntervalUnavailable("STATE_UNINITIALIZED")
        assert _events(runtime) == 0

    asyncio.run(case())


def test_raw_core_utc_backstep_preserves_original_event_and_record_times(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        policies, members, saved = await _prepare(runtime)
        clock = runtime.clock
        assert isinstance(clock, ManualClock)
        clock.advance_ns(_DAY_NS)
        repo = _scheduler(policies)
        first = await repo.publish(
            reference=saved.reference, member=members[0], deadline_ns=_deadline(runtime)
        )
        assert isinstance(first, StoredEvaluationInterval)
        clock.step_utc_ns(-_DAY_NS)
        replay = await repo.publish(
            reference=saved.reference, member=members[0], deadline_ns=_deadline(runtime)
        )
        assert replay == first
        assert replay.recorded_utc_ns == 100 + _DAY_NS
        assert _events(runtime) == 1

    asyncio.run(case())


def test_event_allocation_refusal_has_no_partial_publication(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        policies, members, saved = await _prepare(runtime)
        clock = runtime.clock
        assert isinstance(clock, ManualClock)
        clock.advance_ns(_DAY_NS)
        with pytest.raises(LearningScheduleError, match="EVENT_ALLOCATION_LIMIT"):
            await _scheduler(policies, event_bytes=128).publish(
                reference=saved.reference, member=members[0], deadline_ns=_deadline(runtime)
            )
        assert _events(runtime) == 0
        assert isinstance(
            await _scheduler(policies).publish(
                reference=saved.reference, member=members[0], deadline_ns=_deadline(runtime)
            ),
            StoredEvaluationInterval,
        )

    asyncio.run(case())


def test_child_horizon_interrupts_actual_sql_and_restores_the_original_parent(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    policies, members, saved = asyncio.run(_prepare(runtime))
    repo = _scheduler(policies)
    clock = runtime.clock
    assert isinstance(clock, ManualClock)
    child_h = clock.monotonic_ns() + _WAIT_NS
    parent_h = child_h + _WAIT_NS
    original_query = WriterConnection.query
    completed = False

    def query(self: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        nonlocal completed
        if sql.startswith("SELECT COUNT(*),COALESCE(SUM(length(CAST(payload_json"):
            result = original_query(
                self,
                "WITH RECURSIVE n(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM n "
                "WHERE x<1000000) SELECT SUM(schedule_tick(x)) FROM n",
            )
            completed = True
            return result
        return original_query(self, sql, params)

    monkeypatch.setattr(WriterConnection, "query", query)

    def operation(writer: WriterConnection) -> None:
        def tick(value: int) -> int:
            if value == 100:
                clock.advance_ns(child_h - clock.monotonic_ns())
            return value

        writer._connection().create_function("schedule_tick", 1, tick)

        def parent() -> None:
            if clock.monotonic_ns() >= parent_h:
                raise TimeoutError("ORIGINAL_PARENT_EXPIRED")

        with writer.transaction(), writer.read_budget(parent):
            token = writer._active_read_budget()
            with pytest.raises(TimeoutError, match="LEARNING_SCHEDULE_DEADLINE_ENDED"):
                repo.publish_pending(
                    writer, reference=saved.reference, member=members[0], deadline_ns=child_h
                )
            assert not completed
            assert writer._active_read_budget() is token
            assert original_query(writer, "SELECT 17") == [(17,)]

    runtime.core_writer.call(operation, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert _events(runtime) == 0


def test_late_physical_full_is_retained_after_observer_cancellation(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def case() -> None:
        policies, members, saved = await _prepare(runtime)
        clock = runtime.clock
        assert isinstance(clock, ManualClock)
        clock.advance_ns(_DAY_NS)
        repo, entered, release = _scheduler(policies), Event(), Event()
        original = WriterConnection.transaction

        @contextmanager
        def held(writer: WriterConnection) -> Iterator[None]:
            with original(writer):
                yield
                entered.set()
                assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

        monkeypatch.setattr(WriterConnection, "transaction", held)
        horizon = _deadline(runtime)
        task = asyncio.create_task(
            repo.publish(reference=saved.reference, member=members[0], deadline_ns=horizon)
        )
        try:
            assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            clock.advance_ns(horizon - clock.monotonic_ns())
            task.cancel()
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        monkeypatch.setattr(WriterConnection, "transaction", original)
        recovered = await repo.publish(
            reference=saved.reference, member=members[0], deadline_ns=_deadline(runtime)
        )
        assert isinstance(recovered, StoredEvaluationInterval)
        assert recovered.event.payload["captured_utc_ns"] == 100 + _DAY_NS
        assert _events(runtime) == 1
        assert (
            await runtime.core_writer.run(lambda writer: AuditLog(writer, runtime.clock).verify())
            == recovered.audit
        )

    asyncio.run(case())


def test_actual_core_full_reopen_replays_the_same_original_publication(
    runtime: ExecutionStoreRuntime,
    tmp_path: Path,
) -> None:
    async def first() -> tuple[PolicyMember, StoredPromotionPolicy, StoredEvaluationInterval]:
        policies, members, policy = await _prepare(runtime)
        clock = runtime.clock
        assert isinstance(clock, ManualClock)
        clock.advance_ns(_DAY_NS)
        saved = await _scheduler(policies).publish(
            reference=policy.reference, member=members[0], deadline_ns=_deadline(runtime)
        )
        assert isinstance(saved, StoredEvaluationInterval)
        return members[0], policy, saved

    member, policy, saved = asyncio.run(first())
    clock = runtime.clock
    runtime.close()
    reopened = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        reopened.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)

        async def replay() -> None:
            # Every original Core open records its real SQLITE_STARTUP_GRADE.
            # Replay must add nothing to this POST-open prefix, while the
            # interval keeps its own earlier specific audit identity unchanged.
            # Read only the head here so replay still exercises a cold audit prefix.
            reopened_head, startup = await reopened.core_writer.run(
                lambda writer: (
                    AuditLog(writer, clock).head(),
                    writer.query(
                        "SELECT action,actor,component FROM audit_log ORDER BY seq DESC LIMIT 1"
                    ),
                )
            )
            assert startup == [("SQLITE_STARTUP_GRADE", "SYSTEM", "execution.store.startup")]
            policies = PromotionPolicyRepository(
                reopened.core_writer, max_definition_bytes=262_144, max_audit_rows=4096
            )
            result = await _scheduler(policies).publish(
                reference=policy.reference, member=member, deadline_ns=_deadline(reopened)
            )
            assert result == saved
            assert _events(reopened) == 1
            assert (
                await reopened.core_writer.run(lambda writer: AuditLog(writer, clock).verify())
                == reopened_head
            )

        asyncio.run(replay())
    finally:
        reopened.close()


def test_concurrent_native_calls_share_one_original_full_publication(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        policies, members, policy = await _prepare(runtime)
        clock = runtime.clock
        assert isinstance(clock, ManualClock)
        clock.advance_ns(_DAY_NS)
        first, second = await asyncio.gather(
            *(
                _scheduler(policies).publish(
                    reference=policy.reference, member=members[0], deadline_ns=_deadline(runtime)
                )
                for _ in range(2)
            )
        )
        assert isinstance(first, StoredEvaluationInterval)
        assert second == first
        assert _events(runtime) == 1

    asyncio.run(case())


@pytest.mark.parametrize("stale_policy", [False, True], ids=["not-due", "current-unavailable"])
def test_fresh_read_decision_cannot_escape_original_horizon_after_real_full_cleanup(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
    stale_policy: bool,
) -> None:
    async def case() -> None:
        policies, members, saved = await _prepare(runtime)
        if stale_policy:
            _config(runtime, "promo.eval_interval_s", '"172800"')
        clock = runtime.clock
        assert isinstance(clock, ManualClock)
        repo = _scheduler(policies)
        before = await runtime.core_writer.run(lambda writer: AuditLog(writer, clock).verify())
        horizon = _deadline(runtime)
        original = WriterConnection.transaction
        cleaned = False

        @contextmanager
        def expires_at_actual_cleanup(writer: WriterConnection) -> Iterator[None]:
            nonlocal cleaned
            with original(writer):
                yield
                # The original final in-body deadline check already passed.
                # This is the real transaction's exit before its physical COMMIT.
                clock.advance_ns(horizon - clock.monotonic_ns())
            cleaned = True

        monkeypatch.setattr(WriterConnection, "transaction", expires_at_actual_cleanup)
        with pytest.raises(TimeoutError, match="LEARNING_SCHEDULE_DEADLINE_ENDED"):
            await repo.publish(reference=saved.reference, member=members[0], deadline_ns=horizon)
        assert cleaned
        monkeypatch.setattr(WriterConnection, "transaction", original)
        assert _events(runtime) == 0
        assert (
            await runtime.core_writer.run(lambda writer: AuditLog(writer, clock).verify()) == before
        )

    asyncio.run(case())


def test_specific_artifact_read_retains_exact_original_audit_bytes_and_unique_intervals(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        policies, members, policy = await _prepare(runtime)
        clock = runtime.clock
        assert isinstance(clock, ManualClock)
        clock.advance_ns(_DAY_NS)
        repo = _scheduler(policies)
        first = await repo.publish(
            reference=policy.reference, member=members[0], deadline_ns=_deadline(runtime)
        )
        assert isinstance(first, StoredEvaluationInterval)
        read = await repo.read_at(
            audit_sequence=first.audit.sequence, deadline_ns=_deadline(runtime)
        )
        assert read == first
        assert read is not None
        ((raw, digest, row_hash, recorded, locator),) = await runtime.core_writer.run(
            lambda writer: writer.query(
                "SELECT payload_json,payload_hash,row_hash,ts_utc_ns,input_ref "
                "FROM audit_log WHERE seq=?",
                (first.audit.sequence,),
            )
        )
        assert type(raw) is str
        assert read.payload_bytes == raw.encode("ascii")
        original = loads_strict(read.payload_bytes)
        assert type(original) is dict
        assert read.artifact_id == original["artifact_id"]
        assert read.artifact_id != locator
        assert read.payload_sha256 == digest
        assert read.audit.row_hash == row_hash
        assert read.recorded_utc_ns == recorded
        assert (
            await repo.read_at(audit_sequence=policy.audit.sequence, deadline_ns=_deadline(runtime))
            is None
        )
        clock.advance_ns(_DAY_NS)
        second = await repo.publish(
            reference=policy.reference, member=members[0], deadline_ns=_deadline(runtime)
        )
        assert isinstance(second, StoredEvaluationInterval)
        assert second.artifact_id != first.artifact_id
        assert second.event.payload["member"] == first.event.payload["member"]
        assert _events(runtime) == 2

    asyncio.run(case())


@pytest.mark.parametrize("found", [False, True], ids=["other-audit", "stored-interval"])
def test_specific_read_has_same_h_after_full_cleanup_even_for_existing_stored_data(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
    found: bool,
) -> None:
    async def case() -> None:
        policies, members, policy = await _prepare(runtime)
        clock = runtime.clock
        assert isinstance(clock, ManualClock)
        clock.advance_ns(_DAY_NS)
        repo = _scheduler(policies)
        saved = await repo.publish(
            reference=policy.reference, member=members[0], deadline_ns=_deadline(runtime)
        )
        assert isinstance(saved, StoredEvaluationInterval)
        selected = saved.audit.sequence if found else policy.audit.sequence
        before = await runtime.core_writer.run(lambda writer: AuditLog(writer, clock).verify())
        horizon = _deadline(runtime)
        original = WriterConnection.transaction
        cleaned = False

        @contextmanager
        def expires_at_actual_cleanup(writer: WriterConnection) -> Iterator[None]:
            nonlocal cleaned
            with original(writer):
                yield
                clock.advance_ns(horizon - clock.monotonic_ns())
            cleaned = True

        monkeypatch.setattr(WriterConnection, "transaction", expires_at_actual_cleanup)
        with pytest.raises(TimeoutError, match="LEARNING_SCHEDULE_DEADLINE_ENDED"):
            await repo.read_at(audit_sequence=selected, deadline_ns=horizon)
        assert cleaned
        monkeypatch.setattr(WriterConnection, "transaction", original)
        assert _events(runtime) == 1
        assert (
            await runtime.core_writer.run(lambda writer: AuditLog(writer, clock).verify()) == before
        )

    asyncio.run(case())
