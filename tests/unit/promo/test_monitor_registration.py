"""Original PROMOTE source reads only; no monitor/policy registration or effect ACK.

Positive bootstrap uses actual original Store owners. The protective storage
callback below is unit DATA for DEMOTE/roster history, never gate acceptance.
"""

from __future__ import annotations

import asyncio
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.promo.async_support import run_case
from tests.unit.promo.test_original_bootstrap import counts, effects, startup_baseline
from tests.unit.promo.test_original_owners import WAIT_NS, case, runtime
from tests.unit.promo.test_promotion_policy import _config
from tests.unit.promo.test_promotion_runtime import composition
from trader.learn.promote.desk import CorePromotionDesk
from trader.learn.promote.desk_sources import UnwiredPromotionOwners
from trader.learn.promote.models import (
    ObserveStartResult,
    PromotionDecision,
    PromotionEvaluation,
    PromotionInput,
    PromotionResult,
    PromotionUninitializedResult,
)
from trader.store import WriterConnection
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.repos.promotion import (
    PromotionMonitorEnrollment,
    PromotionRepository,
    PromotionStoreError,
)
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.promo_criteria import Gate
from trader_domain.promo_desk import DeskVerdict, EvaluationTrigger
from trader_domain.promo_stage import Stage

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.unit.promo.test_original_owners import OriginalCase
    from trader.learn.promote.models import PromotionSnapshot, SourceDocument
    from trader.store.connection import Params, Row

__all__ = ["runtime"]


async def promoted(
    store: ExecutionStoreRuntime,
) -> tuple[OriginalCase, ObserveStartResult, PromotionRepository]:
    original = await case(store)
    composed = composition(store)
    repo = composed.desk.repository
    result = await composed.desk.start_observe(
        original.request,
        operation_id="actual-promote-source",
        expected_revision=0,
        expected_niche_revision=0,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(result, ObserveStartResult)
    assert result.decision.record.verdict is DeskVerdict.PROMOTE
    return original, result, repo


def gate_input(store: ExecutionStoreRuntime, original: OriginalCase) -> PromotionInput:
    return PromotionInput(
        version_id=original.request.version_id,
        niche_id=original.request.niche_id,
        trigger=EvaluationTrigger.EVAL_INTERVAL,
        gate=Gate.OBSERVE_TO_PAPER,
        policy_ref=original.request.policy_ref,
        recorded_ns=store.clock.now_utc_ns(),
        family_id=original.family.artifact.family_id,
        candidate_ids=original.request.candidate_ids,
        sources=original.request.sources,
    )


def original_header(store: ExecutionStoreRuntime, sequence: int) -> tuple[str, str, int]:
    ((digest, record_hash, timestamp),) = store.core_writer.call(
        lambda writer: writer.query(
            "SELECT payload_hash,row_hash,ts_utc_ns FROM audit_log WHERE seq=?", (sequence,)
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert type(digest) is str
    assert type(record_hash) is str
    assert type(timestamp) is int
    return digest, record_hash, timestamp


async def _case_test_original_promote_read_retains_actual_audit_cut_and_reopens_without_effects(
    runtime: ExecutionStoreRuntime,
) -> None:
    original, result, repo = await promoted(runtime)
    digest, record_hash, timestamp = original_header(runtime, result.audit_sequence)
    clock = runtime.clock
    assert isinstance(clock, ManualClock)
    clock.advance_ns(10)
    before, financial = counts(runtime), effects(runtime)
    source = await repo.enrollment(result.operation_id, deadline_ns=WAIT_NS)
    assert isinstance(source, PromotionMonitorEnrollment)
    assert source.request == original.request
    assert source.result.canonical_bytes() == result.canonical_bytes()
    assert source.result.revision == source.result.niche_revision == 1
    assert source.audit_sequence == result.audit_sequence
    assert source.payload_sha256 == digest
    assert source.audit_record_hash == record_hash
    ((head_sequence, head_hash),) = runtime.core_writer.call(
        lambda writer: writer.query("SELECT seq,row_hash FROM audit_log ORDER BY seq DESC LIMIT 1"),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert type(head_sequence) is int
    assert head_sequence > result.audit_sequence
    assert source.audit_record_hash != head_hash
    assert source.promoted_utc_ns == timestamp < clock.now_utc_ns()
    assert source.policy_packet is None
    assert source.current.state == result.decision.state
    assert tuple(item.version_id for item in source.current.participants) == tuple(
        version
        for version in original.request.candidate_ids
        if version != original.request.version_id
    )
    assert counts(runtime) == before
    assert effects(runtime) == financial
    settings = runtime.core_writer.settings
    runtime.close()
    reopened = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        reopened.open_writer(settings, wait_for_dead_holder=True)
        reopened_before = startup_baseline(reopened, before)
        assert (
            await PromotionRepository(reopened.core_writer).enrollment(
                result.operation_id, deadline_ns=WAIT_NS
            )
            == source
        )
        assert original_header(reopened, result.audit_sequence) == (digest, record_hash, timestamp)
        assert counts(reopened) == reopened_before
        assert effects(reopened) == financial
    finally:
        reopened.close()


def test_original_promote_read_retains_actual_audit_cut_and_reopens_without_effects(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_original_promote_read_retains_actual_audit_cut_and_reopens_without_effects(
            runtime
        )
    )


async def _case_test_original_registered_revisions_survive_a_later_real_hold(
    runtime: ExecutionStoreRuntime,
) -> None:
    original, result, repo = await promoted(runtime)
    consumer = composition(runtime).desk
    held = await consumer.evaluate(
        gate_input(runtime, original),
        operation_id="actual-later-hold",
        expected_revision=result.revision,
        expected_niche_revision=result.niche_revision,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(held, PromotionResult)
    assert held.decision.record.verdict is DeskVerdict.HOLD
    source = await repo.enrollment(result.operation_id, deadline_ns=WAIT_NS)
    assert source is not None
    assert source.result == result
    assert source.current.revision == held.revision > source.result.revision
    assert source.current.niche_revision == held.niche_revision > source.result.niche_revision
    assert source.current.state == held.decision.state
    assert await repo.enrollment(held.operation_id, deadline_ns=WAIT_NS) is None


def test_original_registered_revisions_survive_a_later_real_hold(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_original_registered_revisions_survive_a_later_real_hold(runtime))


async def _case_test_original_hold_or_uninitialized_operation_is_not_an_enrollment(
    runtime: ExecutionStoreRuntime, kind: str
) -> None:
    if kind == "approval_hold":
        _config(runtime, "promo.require_user_approval", "true")
    original = await case(runtime)
    repo = PromotionRepository(runtime.core_writer)
    consumer = (
        composition(runtime).desk
        if kind == "approval_hold"
        else CorePromotionDesk(repo, UnwiredPromotionOwners())
    )
    result = await consumer.start_observe(
        original.request,
        operation_id="actual-not-promote",
        expected_revision=0,
        expected_niche_revision=0,
        deadline_ns=WAIT_NS,
    )
    if kind == "uninitialized":
        assert isinstance(result, PromotionUninitializedResult)
    else:
        assert isinstance(result, ObserveStartResult)
        assert result.decision.record.reason == "APPROVAL_PENDING"
    before = counts(runtime)
    assert await repo.enrollment(result.operation_id, deadline_ns=WAIT_NS) is None
    assert await repo.enrollment("operation-never-published", deadline_ns=WAIT_NS) is None
    assert counts(runtime) == before


@pytest.mark.parametrize("kind", ["approval_hold", "uninitialized"])
def test_original_hold_or_uninitialized_operation_is_not_an_enrollment(
    runtime: ExecutionStoreRuntime, kind: str
) -> None:
    run_case(
        _case_test_original_hold_or_uninitialized_operation_is_not_an_enrollment(runtime, kind)
    )


async def storage_change(
    store: ExecutionStoreRuntime, original: OriginalCase, result: PromotionResult, *, demote: bool
) -> PromotionResult:
    """Actual native FULL history, with a controlled protective storage callback only."""
    repo = PromotionRepository(store.core_writer)

    def evaluate(
        _writer: WriterConnection,
        snapshot: PromotionSnapshot,
        request: PromotionInput,
        _sources: tuple[SourceDocument, ...],
    ) -> PromotionDecision:
        state, niche = snapshot.state, snapshot.niche
        assert state is not None
        assert niche is not None
        if demote:
            state = state.model_copy(update={"stage": Stage.LAB})
        else:
            niche = niche.model_copy(update={"challenger_ids": (state.version_id,)})
        return PromotionDecision(
            state=state,
            niche=niche,
            record=PromotionEvaluation(
                version_id=request.version_id,
                from_stage=Stage.OBSERVE,
                requested_stage=Stage.PAPER,
                stage_after=state.stage,
                trigger=request.trigger,
                policy_ref=request.policy_ref,
                evidence_snapshot_id=request.evidence_snapshot_id,
                rows=(),
                verdict=DeskVerdict.DEMOTE if demote else DeskVerdict.HOLD,
                reason="UNIT_PROTECTIVE_STORAGE_DATA",
            ),
        )

    changed = await repo.evaluate(
        gate_input(store, original),
        operation_id="actual-storage-change",
        expected_revision=result.revision,
        expected_niche_revision=result.niche_revision,
        evaluator=evaluate,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(changed, PromotionResult)
    return changed


async def _case_test_current_roster_or_demotion_does_not_rewrite_original_promote_source(
    runtime: ExecutionStoreRuntime, demote: bool
) -> None:
    original, result, repo = await promoted(runtime)
    changed = await storage_change(runtime, original, result, demote=demote)
    source = await repo.enrollment(result.operation_id, deadline_ns=WAIT_NS)
    assert source is not None
    assert source.result == result
    assert source.current.state == changed.decision.state
    assert source.current.revision == changed.revision
    assert source.current.niche == changed.decision.niche
    assert tuple(item.version_id for item in source.current.participants) == tuple(
        version
        for version in original.request.candidate_ids
        if version != original.request.version_id
    )
    assert await repo.enrollment(changed.operation_id, deadline_ns=WAIT_NS) is None


@pytest.mark.parametrize("demote", [False, True])
def test_current_roster_or_demotion_does_not_rewrite_original_promote_source(
    runtime: ExecutionStoreRuntime, demote: bool
) -> None:
    run_case(
        _case_test_current_roster_or_demotion_does_not_rewrite_original_promote_source(
            runtime, demote
        )
    )


async def _case_test_pending_read_reuses_caller_full_lease_and_rolls_back_with_caller(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    _original, result, repo = await promoted(runtime)
    before = counts(runtime)
    checks = []

    def admitted(writer: WriterConnection) -> None:
        with writer.transaction():
            AuditLog(writer, runtime.clock).append_pending(
                "UNIT_CALLER_ROLLBACK", {}, AuditContext("SYSTEM", "unit.monitor")
            )
            with writer.read_budget(lambda: checks.append(True)):
                lease = writer._active_read_budget()

                def forbidden(*_args: object, **_kwargs: object) -> None:
                    pytest.fail("enrollment_pending opened a nested writer job")

                with monkeypatch.context() as patch:
                    patch.setattr(WriterThread, "call", forbidden)
                    patch.setattr(WriterThread, "run", forbidden)
                    source = repo.enrollment_pending(
                        writer, result.operation_id, deadline_ns=WAIT_NS
                    )
                assert source is not None
                assert writer._active_read_budget() is lease
                assert writer.transaction_active
            raise RuntimeError("original caller rollback")

    with pytest.raises(RuntimeError, match="original caller rollback"):
        runtime.core_writer.call(admitted, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert checks
    assert counts(runtime) == before
    assert await repo.enrollment(result.operation_id, deadline_ns=WAIT_NS) is not None
    with pytest.raises(PromotionStoreError, match="CALLER_FULL_TRANSACTION_REQUIRED"):
        runtime.core_writer.call(
            lambda writer: repo.enrollment_pending(
                writer, result.operation_id, deadline_ns=WAIT_NS
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )


def test_pending_read_reuses_caller_full_lease_and_rolls_back_with_caller(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_case(
        _case_test_pending_read_reuses_caller_full_lease_and_rolls_back_with_caller(
            runtime, monkeypatch
        )
    )


async def _case_test_bounded_original_record_rejects_conflicting_input_or_oversized_projection(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    original, result, repo = await promoted(runtime)
    original_query = WriterConnection.query
    other_input = gate_input(runtime, original).canonical_bytes().decode("ascii")

    def changed(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        rows = original_query(writer, sql, params)
        if change == "record_hash" and "WHERE r.operation_id=? LIMIT 2" in sql and rows:
            row = list(rows[0])
            row[4] = "g" * 64
            return [tuple(row)]
        if "WHERE r.audit_seq=? LIMIT 2" in sql and rows:
            row = list(rows[0])
            if change == "input":
                row[3] = (
                    other_input  # Another actual typed input, not the PROMOTE's original input.
                )
            else:
                row[7] = 0  # The bounded native SQL projection cannot admit this result envelope.
            return [tuple(row)]
        return rows

    monkeypatch.setattr(WriterConnection, "query", changed)
    with pytest.raises(
        AuditIntegrityError,
        match=r"ORIGINAL_(IDENTITY_MISMATCH|SIZE_OR_METADATA_REFUSED|HASH_REQUIRED)",
    ):
        await repo.enrollment(result.operation_id, deadline_ns=WAIT_NS)


@pytest.mark.parametrize("change", ["input", "byte_bound", "record_hash"])
def test_bounded_original_record_rejects_conflicting_input_or_oversized_projection(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    run_case(
        _case_test_bounded_original_record_rejects_conflicting_input_or_oversized_projection(
            runtime, monkeypatch, change
        )
    )


async def _case_test_original_deadline_is_checked_after_metadata_before_source_decode(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    _original, result, repo = await promoted(runtime)
    clock = runtime.clock
    assert isinstance(clock, ManualClock)
    original_query = WriterConnection.query

    def expire(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        rows = original_query(writer, sql, params)
        if "WHERE r.audit_seq=? LIMIT 2" in sql:
            clock.advance_ns(max(0, WAIT_NS - clock.monotonic_ns()))
        return rows

    monkeypatch.setattr(WriterConnection, "query", expire)
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        await repo.enrollment(result.operation_id, deadline_ns=WAIT_NS)
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        await repo.enrollment("missing-operation", deadline_ns=WAIT_NS)


def test_original_deadline_is_checked_after_metadata_before_source_decode(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_case(
        _case_test_original_deadline_is_checked_after_metadata_before_source_decode(
            runtime, monkeypatch
        )
    )


async def _case_test_enrollment_expiring_in_the_original_queue_never_begins_a_transaction(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    _original, result, repo = await promoted(runtime)
    owner, clock = runtime.core_writer, runtime.clock
    assert isinstance(clock, ManualClock)
    before = counts(runtime)
    trace: list[str] = []
    entered, release, queued = Event(), Event(), asyncio.Event()
    original_run = WriterThread.run

    def block(writer: WriterConnection) -> None:
        writer._connection().set_trace_callback(trace.append)
        entered.set()
        if not release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            raise TimeoutError("functional queue release missing")

    async def queued_run[T](
        native_owner: WriterThread, operation: Callable[[WriterConnection], T]
    ) -> T:
        queued.set()
        return await original_run(native_owner, operation)

    blocker = asyncio.create_task(owner.run(block))
    pending: asyncio.Task[PromotionMonitorEnrollment | None] | None = None
    try:
        assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        with monkeypatch.context() as patch:
            patch.setattr(WriterThread, "run", queued_run)
            pending = asyncio.create_task(repo.enrollment(result.operation_id, deadline_ns=WAIT_NS))
            await asyncio.wait_for(queued.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            clock.advance_ns(max(0, WAIT_NS - clock.monotonic_ns()))
            release.set()
            await blocker
            with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
                await pending
        assert trace
        assert not any(statement.lstrip().upper().startswith("BEGIN") for statement in trace)
    finally:
        release.set()
        await asyncio.gather(
            blocker, *(() if pending is None else (pending,)), return_exceptions=True
        )
        owner.call(
            lambda writer: writer._connection().set_trace_callback(None),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
    assert counts(runtime) == before


def test_enrollment_expiring_in_the_original_queue_never_begins_a_transaction(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_case(
        _case_test_enrollment_expiring_in_the_original_queue_never_begins_a_transaction(
            runtime, monkeypatch
        )
    )


async def _case_test_cancelled_original_read_drains_its_job_and_releases_the_writer(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    _original, result, repo = await promoted(runtime)
    entered, release = Event(), Event()
    original_query = WriterConnection.query
    paused = False

    def pause(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        nonlocal paused
        if "WHERE r.operation_id=? LIMIT 2" in sql and not paused:
            paused = True
            entered.set()
            if not release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                raise TimeoutError("functional caller release missing")
        return original_query(writer, sql, params)

    monkeypatch.setattr(WriterConnection, "query", pause)
    task = asyncio.create_task(repo.enrollment(result.operation_id, deadline_ns=WAIT_NS))
    try:
        assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        task.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert await repo.enrollment(result.operation_id, deadline_ns=WAIT_NS) is not None
    finally:
        release.set()
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


def test_cancelled_original_read_drains_its_job_and_releases_the_writer(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_case(
        _case_test_cancelled_original_read_drains_its_job_and_releases_the_writer(
            runtime, monkeypatch
        )
    )
