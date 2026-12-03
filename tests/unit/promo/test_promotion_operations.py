"""Original Store/Desk component DATA, not a production event or HUMAN producer.

The fixture writes through original outbox_pending and consumes actual read_events
results. Its explicit source join retains native registry/family/policy requests;
it does not prove the missing production strategy/interval join or publisher.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.promo.async_support import run_case
from tests.unit.promo.test_original_bootstrap import counts, desk, effects, startup_baseline
from tests.unit.promo.test_original_owners import WAIT_NS, case, runtime
from trader.learn.promote.models import (
    ObserveStartInput,
    ObserveStartResult,
    PromotionInput,
    PromotionResult,
)
from trader.learn.promote.operations import (
    PreparedPromotionOperation,
    PromotionOperations,
    PromotionOperationUnavailable,
)
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.base import outbox_pending
from trader.store.repos.events import read_events
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.clock import ManualClock
from trader_domain.promo_criteria import Gate
from trader_domain.promo_desk import DeskVerdict, EvaluationTrigger
from trader_domain.promo_stage import Stage

if TYPE_CHECKING:
    from trader.learn.promote.desk import CorePromotionDesk
    from trader.learn.promote.models import PromotionCommand, StoredPromotionResult
    from trader.store.connection import WriterConnection
    from trader.store.repos.events import OutboxEvent

__all__ = ["runtime"]


def delivered(store: ExecutionStoreRuntime, version: str, kind: str) -> OutboxEvent:
    """A native verified outbox fixture, explicitly component DATA only."""
    context = AuditContext("SYSTEM", "promotion.operations.fixture")
    payload = {"component_data": True, "version_id": version}

    def publish(writer: WriterConnection) -> OutboxEvent:
        with writer.transaction():
            ((after,),) = writer.query("SELECT COALESCE(MAX(seq),0) FROM event_outbox")
            assert type(after) is int
            audit = AuditLog(writer, store.clock).append_pending(kind, payload, context)
            outbox_pending(writer, store.clock, context, kind, payload, audit.sequence)
            original = read_events(writer, after=after, limit=1)
            assert len(original) == 1
            return original[0]

    return store.core_writer.call(publish, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


async def prepared(
    consumer: CorePromotionDesk, request: PromotionCommand
) -> PreparedPromotionOperation:
    snapshot = await consumer.repository.capture(
        request.version_id,
        request.niche_id,
        deadline_ns=consumer.repository.clock.monotonic_ns() + WAIT_NS,
    )
    return PreparedPromotionOperation(request, snapshot.revision, snapshot.niche_revision)


class ComponentSource:
    """Retained original fixture request; no claim of a production source join."""

    def __init__(self, value: PreparedPromotionOperation) -> None:
        self.value = value
        self.calls: list[tuple[OutboxEvent, int]] = []

    async def prepare(self, event: OutboxEvent, *, deadline_ns: int) -> PreparedPromotionOperation:
        self.calls.append((event, deadline_ns))
        return self.value


async def _case_test_actual_bootstrap_and_replay_before_missing_source_after_restart(
    runtime: ExecutionStoreRuntime,
) -> None:
    original = await case(runtime)
    consumer = desk(runtime)
    source = ComponentSource(await prepared(consumer, original.request))
    event = delivered(runtime, original.request.version_id, "STRATEGY_EVALUATION")
    operations = PromotionOperations(consumer, source_database="core.db", prepare=source)
    assert operations.operation_id(event) != PromotionOperations(
        consumer, source_database="paper.db", prepare=None
    ).operation_id(event)
    result = await operations.consume(event, deadline_ns=WAIT_NS)
    assert isinstance(result, ObserveStartResult)
    assert result.decision.record.verdict is DeskVerdict.PROMOTE
    assert result.decision.state.stage is Stage.OBSERVE
    assert result.decision.state.stage_entered_ns == original.request.recorded_ns
    assert result.decision.state.allocation_applied is None
    assert source.calls == [(event, WAIT_NS)]
    assert effects(runtime) == ((0,) * 9,)
    before, settings, clock = counts(runtime), runtime.core_writer.settings, runtime.clock
    assert isinstance(clock, ManualClock)
    clock.advance_ns(2 * WAIT_NS)
    runtime.close()
    reopened = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        reopened.open_writer(settings, wait_for_dead_holder=True)
        before = startup_baseline(reopened, before)
        replayed = reopened.core_writer.call(
            lambda writer: read_events(writer, after=event.sequence - 1, limit=1)[0],
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        assert replayed == event
        missing = PromotionOperations(desk(reopened), source_database="core.db", prepare=None)
        assert await missing.consume(replayed, deadline_ns=clock.monotonic_ns() + WAIT_NS) == result
        assert counts(reopened) == before
        assert effects(reopened) == ((0,) * 9,)
    finally:
        reopened.close()


def test_actual_bootstrap_and_replay_before_missing_source_after_restart(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_actual_bootstrap_and_replay_before_missing_source_after_restart(runtime))


async def _case_test_trade_refresh_retains_original_hold_without_interval_count_or_new_source(
    runtime: ExecutionStoreRuntime,
) -> None:
    original = await case(runtime)
    consumer = desk(runtime)
    started = await consumer.start_observe(
        original.request,
        operation_id="operations-bootstrap-fixture",
        expected_revision=0,
        expected_niche_revision=0,
        deadline_ns=WAIT_NS,
    )
    assert isinstance(started, ObserveStartResult)
    request = PromotionInput(
        version_id=original.request.version_id,
        niche_id=original.request.niche_id,
        trigger=EvaluationTrigger.TRADE_COMPLETED,
        gate=Gate.OBSERVE_TO_PAPER,
        policy_ref=original.request.policy_ref,
        recorded_ns=runtime.clock.now_utc_ns(),
        family_id=original.family.artifact.family_id,
        candidate_ids=original.request.candidate_ids,
        sources=original.request.sources,
    )
    source = ComponentSource(await prepared(consumer, request))
    event = delivered(runtime, request.version_id, "TRADE_COMPLETED")
    operations = PromotionOperations(consumer, source_database="core.db", prepare=source)
    result = await operations.consume(event, deadline_ns=WAIT_NS)
    assert isinstance(result, PromotionResult)
    assert result.decision.record.verdict is DeskVerdict.HOLD
    assert result.decision.record.trigger is EvaluationTrigger.TRADE_COMPLETED
    assert result.decision.state is not None
    assert result.decision.state.stage is Stage.OBSERVE
    assert result.decision.state.persistence_count == started.decision.state.persistence_count
    before = counts(runtime)
    replay = PromotionOperations(consumer, source_database="core.db", prepare=None)
    assert await replay.consume(event, deadline_ns=WAIT_NS) == result
    assert counts(runtime) == before
    assert effects(runtime) == ((0,) * 9,)


def test_trade_refresh_retains_original_hold_without_interval_count_or_new_source(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_trade_refresh_retains_original_hold_without_interval_count_or_new_source(runtime)
    )


async def _case_test_missing_interval_and_lab_finish_never_prepare_or_activate(
    runtime: ExecutionStoreRuntime, kind: str
) -> None:
    original = await case(runtime)
    consumer = desk(runtime)
    source = ComponentSource(await prepared(consumer, original.request))
    event = delivered(runtime, original.request.version_id, kind)
    before = counts(runtime)
    result = await PromotionOperations(consumer, source_database="core.db", prepare=source).consume(
        event, deadline_ns=WAIT_NS
    )
    assert isinstance(result, PromotionOperationUnavailable)
    assert result.missing_owners
    assert not source.calls
    assert counts(runtime) == before
    assert effects(runtime) == ((0,) * 9,)


@pytest.mark.parametrize("kind", ["EVAL_INTERVAL", "LAB_INGESTED", "LAB_BATCH_FINISHED"])
def test_missing_interval_and_lab_finish_never_prepare_or_activate(
    runtime: ExecutionStoreRuntime, kind: str
) -> None:
    run_case(_case_test_missing_interval_and_lab_finish_never_prepare_or_activate(runtime, kind))


async def _case_test_missing_join_and_contradictory_original_trigger_have_no_effect(
    runtime: ExecutionStoreRuntime,
) -> None:
    original = await case(runtime)
    consumer = desk(runtime)
    event = delivered(runtime, original.request.version_id, "TRADE_COMPLETED")
    before = counts(runtime)
    missing = await PromotionOperations(consumer, source_database="core.db", prepare=None).consume(
        event, deadline_ns=WAIT_NS
    )
    assert isinstance(missing, PromotionOperationUnavailable)
    assert missing.missing_owners == ("ORIGINAL_PROMOTION_SOURCE_JOIN",)
    source = ComponentSource(await prepared(consumer, original.request))
    with pytest.raises(ValueError, match="ORIGINAL_TRIGGER_MISMATCH"):
        await PromotionOperations(consumer, source_database="core.db", prepare=source).consume(
            event, deadline_ns=WAIT_NS
        )
    assert counts(runtime) == before
    assert effects(runtime) == ((0,) * 9,)


def test_missing_join_and_contradictory_original_trigger_have_no_effect(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_missing_join_and_contradictory_original_trigger_have_no_effect(runtime))


async def _case_test_expired_preparation_cannot_start_a_new_desk_operation(
    runtime: ExecutionStoreRuntime,
) -> None:
    original = await case(runtime)
    consumer = desk(runtime)
    value = await prepared(consumer, original.request)
    event = delivered(runtime, original.request.version_id, "STRATEGY_EVALUATION")
    clock = runtime.clock
    assert isinstance(clock, ManualClock)

    class ExpiredSource:
        async def prepare(
            self, event: OutboxEvent, *, deadline_ns: int
        ) -> PreparedPromotionOperation:
            assert event.kind == "STRATEGY_EVALUATION"
            native_clock = clock
            assert isinstance(native_clock, ManualClock)
            native_clock.advance_ns(deadline_ns - native_clock.monotonic_ns())
            return value

    before = counts(runtime)
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        await PromotionOperations(
            consumer, source_database="core.db", prepare=ExpiredSource()
        ).consume(event, deadline_ns=WAIT_NS)
    assert counts(runtime) == before
    assert effects(runtime) == ((0,) * 9,)


def test_expired_preparation_cannot_start_a_new_desk_operation(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_expired_preparation_cannot_start_a_new_desk_operation(runtime))


async def _case_test_source_swallowing_cancellation_cannot_start_a_new_desk_operation(
    runtime: ExecutionStoreRuntime,
) -> None:
    original = await case(runtime)
    consumer = desk(runtime)
    value = await prepared(consumer, original.request)
    event = delivered(runtime, original.request.version_id, "STRATEGY_EVALUATION")
    entered = asyncio.Event()

    class CancelledSource:
        async def prepare(
            self, event: OutboxEvent, *, deadline_ns: int
        ) -> PreparedPromotionOperation:
            assert event.kind == "STRATEGY_EVALUATION"
            assert deadline_ns == WAIT_NS
            entered.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                return value
            raise RuntimeError("unexpected preparation wait completion")

    before = counts(runtime)
    consuming = asyncio.create_task(
        PromotionOperations(consumer, source_database="core.db", prepare=CancelledSource()).consume(
            event, deadline_ns=WAIT_NS
        )
    )
    try:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await entered.wait()
            consuming.cancel()
            with pytest.raises(asyncio.CancelledError):
                await consuming
    finally:
        consuming.cancel()
        await asyncio.gather(consuming, return_exceptions=True)
    assert counts(runtime) == before
    assert effects(runtime) == ((0,) * 9,)


def test_source_swallowing_cancellation_cannot_start_a_new_desk_operation(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_source_swallowing_cancellation_cannot_start_a_new_desk_operation(runtime))


async def _case_test_actual_committed_desk_result_survives_later_deadline_boundary(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = await case(runtime)
    consumer = desk(runtime)
    source = ComponentSource(await prepared(consumer, original.request))
    event = delivered(runtime, original.request.version_id, "STRATEGY_EVALUATION")
    start = consumer.start_observe
    clock = runtime.clock
    assert isinstance(clock, ManualClock)

    async def committed(
        request: ObserveStartInput,
        *,
        operation_id: str,
        expected_revision: int,
        expected_niche_revision: int,
        deadline_ns: int,
    ) -> StoredPromotionResult:
        result = await start(
            request,
            operation_id=operation_id,
            expected_revision=expected_revision,
            expected_niche_revision=expected_niche_revision,
            deadline_ns=deadline_ns,
        )
        clock.advance_ns(deadline_ns - clock.monotonic_ns())
        return result

    monkeypatch.setattr(consumer, "start_observe", committed)
    result = await PromotionOperations(consumer, source_database="core.db", prepare=source).consume(
        event, deadline_ns=WAIT_NS
    )
    assert isinstance(result, ObserveStartResult)
    assert clock.monotonic_ns() == WAIT_NS
    assert (
        await consumer.repository.operation(result.operation_id, deadline_ns=2 * WAIT_NS) == result
    )
    assert effects(runtime) == ((0,) * 9,)


def test_actual_committed_desk_result_survives_later_deadline_boundary(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_case(
        _case_test_actual_committed_desk_result_survives_later_deadline_boundary(
            runtime, monkeypatch
        )
    )


def test_unavailable_cannot_be_an_empty_ack() -> None:
    with pytest.raises(ValueError, match="MISSING_OWNERS_REQUIRED"):
        PromotionOperationUnavailable(())
