"""OP17 queue tests with synthetic in-process producer/store/sink only.

No real ReviewV1 capability, provider call, ownership proof or full phase
acceptance is asserted. The blocked-call test drives the real PositionManager
through a code exit while the independent review coroutine is still waiting.
"""

import asyncio
from copy import deepcopy
from dataclasses import replace
from typing import Literal

import pytest

from tests.unit.position.support import FILL_NS, HOLD_NS, HOUR_NS
from tests.unit.position.test_manager_runtime import _event, _runtime, _trade
from tests.unit.risk.support import TRADE_ID, ULID_B
from trader.plans.review import (
    DAY_NS,
    EVENT_DEDUPE_NS,
    TIME_STOP_NOTICE_NS,
    PreparedReview,
    ReviewBatch,
    ReviewDelivery,
    ReviewDue,
    ReviewedPosition,
    ReviewPosition,
    ReviewPurpose,
    ReviewQueueState,
    ReviewReply,
    ReviewUnavailableError,
    ReviewWake,
)
from trader.positions.manager import DispatchState, EventKind, ExecutionProgress
from trader_domain.clock import NS_PER_S
from trader_domain.manage_eval import observe_mark, shorten_hold, start_state
from trader_domain.manage_vocab import ExitCategory, ReviewDirective
from trader_domain.risk_intent import IntentAction, RiskBook
from trader_domain.risk_money import FundingModel

INTERVAL_NS = 4 * HOUR_NS
TIMEOUT_NS = 120 * NS_PER_S
OTHER_TRADE = f"trd_{ULID_B}"


class _Clock:
    def __init__(self) -> None:
        self.now = FILL_NS + HOUR_NS

    def corrected_utc_ns(self) -> int:
        return self.now


class _Store:
    def __init__(self) -> None:
        self.state: ReviewQueueState | None = None
        self.history: list[ReviewQueueState] = []
        self.fail = False

    def load(self) -> ReviewQueueState | None:
        return deepcopy(self.state)

    def commit(self, expected_revision: int | None, state: ReviewQueueState) -> None:
        if self.fail:
            raise OSError("synthetic review journal failure")
        old = self.state.revision if self.state is not None else None
        if old != expected_revision:
            raise ValueError("synthetic review revision conflict")
        self.state = deepcopy(state)
        self.history.append(deepcopy(state))


class _Sink:
    def __init__(self) -> None:
        self.attempts: list[ReviewDelivery] = []
        self.effects: dict[str, ReviewDelivery] = {}
        self.lose_ack = False

    async def deliver(self, delivery: ReviewDelivery) -> None:
        self.attempts.append(deepcopy(delivery))
        self.effects.setdefault(delivery.delivery_ref, deepcopy(delivery))
        if self.lose_ack:
            raise OSError("synthetic intake reply lost")


class _Producer:
    def __init__(self, store: _Store) -> None:
        self.store = store
        self.prepared: list[PreparedReview] = []
        self.calls: list[ReviewBatch] = []
        self.no_answer = False
        self.unavailable = False
        self.lost = False
        self.block = False
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.clock: _Clock | None = None
        self.late = False
        self.corrupt: Literal[
            "none", "pack_ref", "pack_sha256", "request_ref", "foreign", "version"
        ] = "none"

    def prepare(self, batch: ReviewBatch) -> PreparedReview:
        assert self.store.state is not None
        assert self.store.state.pending[0].batch.batch_ref == batch.batch_ref
        assert self.store.state.reserved_today > 0
        if self.unavailable:
            raise ReviewUnavailableError("no actual strict ReviewV1 capability")
        prepared = PreparedReview(
            batch_ref=batch.batch_ref,
            request_ref="request:" + batch.batch_ref,
            pack_ref="synthetic-pack:" + batch.batch_ref,
            pack_sha256="a" * 64,
            deadline_ns=batch.deadline_ns,
        )
        self.prepared.append(prepared)
        return prepared

    async def call(self, batch: ReviewBatch, prepared: PreparedReview) -> ReviewReply | None:
        assert self.store.state is not None
        assert self.store.state.pending[0].prepared == prepared
        self.calls.append(deepcopy(batch))
        self.started.set()
        if self.block:
            await self.release.wait()
        if self.lost:
            raise OSError("synthetic provider reply lost")
        if self.no_answer:
            return None
        if self.late:
            assert self.clock is not None
            assert prepared.deadline_ns is not None
            self.clock.now = prepared.deadline_ns
        answers = tuple(
            ReviewedPosition(
                trade_ref=p.trade_ref,
                state_ver=p.state.state_ver,
                directive=ReviewDirective(
                    action=None,
                    category=ExitCategory.THESIS_INVALIDATED,
                    state_ver=p.state.state_ver,
                    stop=None,
                    reduce_fraction=None,
                ),
            )
            for p in batch.positions
        )
        if self.corrupt in {"pack_ref", "pack_sha256", "request_ref"}:
            field = self.corrupt
            value = "b" * 64 if field == "pack_sha256" else "foreign-ref"
            if field == "pack_ref":
                prepared = replace(prepared, pack_ref=value)
            elif field == "pack_sha256":
                prepared = replace(prepared, pack_sha256=value)
            else:
                prepared = replace(prepared, request_ref=value)
        if self.corrupt == "foreign":
            answers = (replace(answers[0], trade_ref=OTHER_TRADE),)
        if self.corrupt == "version":
            answers = (
                ReviewedPosition(
                    trade_ref=answers[0].trade_ref,
                    state_ver=99,
                    directive=replace(answers[0].directive, state_ver=99),
                ),
            )
        return ReviewReply(prepared=prepared, answers=answers)


def _position(
    *, fast: bool = True, trade_ref: str = TRADE_ID, book: RiskBook = RiskBook.PAPER
) -> ReviewPosition:
    trade = _trade()
    return ReviewPosition(
        book=book,
        trade_ref=trade_ref,
        key=trade.entry.instrument_key,
        profile=trade.profile,
        funding_model=FundingModel.DISCRETE,
        state=start_state(trade.profile, fill_ns=FILL_NS),
        fast_entry=fast,
        closed=False,
    )


def _queue(*, cap: int = 24) -> tuple[ReviewDue, _Clock, _Store, _Producer, _Sink]:
    clock, store = _Clock(), _Store()
    queue = ReviewDue(
        clock=clock, store=store, interval_ns=INTERVAL_NS, max_per_day=cap, timeout_ns=TIMEOUT_NS
    )
    return queue, clock, store, _Producer(store), _Sink()


def test_fast_first_fill_heads_one_batch_covering_every_open_position_of_the_book() -> None:
    async def scenario() -> None:
        queue, _, _, producer, sink = _queue()
        await queue.observe(_position(fast=False, trade_ref=OTHER_TRADE), sequence=0)
        await queue.observe(_position(), sequence=1)
        batch = await queue.run_once(producer, sink)
        assert batch is not None
        assert batch.purpose is ReviewPurpose.FAST_REVIEW
        assert [p.trade_ref for p in batch.positions] == [TRADE_ID, OTHER_TRADE]
        assert len(producer.calls) == 1
        assert len(sink.effects) == 2
        assert not queue.snapshot().pending
        assert await queue.run_once(producer, sink) is None

    asyncio.run(scenario())


def test_periodic_cadence_uses_exchange_clock_and_exact_boundary() -> None:
    async def scenario() -> None:
        queue, clock, _, producer, sink = _queue()
        position = _position(fast=False)
        profile = replace(
            position.profile,
            time_stop=replace(position.profile.time_stop, hard_hold_ns=2 * INTERVAL_NS),
        )
        position = replace(position, profile=profile, state=start_state(profile, fill_ns=FILL_NS))
        await queue.observe(position, sequence=0)
        assert await queue.run_once(producer, sink) is None
        clock.now = FILL_NS + INTERVAL_NS - 1
        assert await queue.run_once(producer, sink) is None
        clock.now += 1
        batch = await queue.run_once(producer, sink)
        assert batch is not None
        assert batch.purpose is ReviewPurpose.MANAGE
        assert len(producer.calls) == 1

    asyncio.run(scenario())


def test_event_dedupe_is_per_position_across_event_kinds_and_exact_at_30_minutes() -> None:
    async def scenario() -> None:
        queue, clock, _, producer, sink = _queue()
        await queue.observe(_position(fast=False), sequence=0)
        await queue.notice(RiskBook.PAPER, TRADE_ID, ReviewWake.REGIME_FLIP, sequence=1)
        assert await queue.run_once(producer, sink) is not None
        clock.now += 1
        await queue.notice(RiskBook.PAPER, TRADE_ID, ReviewWake.BTC_SHOCK, sequence=2)
        assert await queue.run_once(producer, sink) is None
        clock.now += EVENT_DEDUPE_NS - 1
        await queue.notice(RiskBook.PAPER, TRADE_ID, ReviewWake.CORRELATION_DRIFT, sequence=3)
        assert await queue.run_once(producer, sink) is not None
        assert len(producer.calls) == 2

    asyncio.run(scenario())


def test_mfe_crossing_wakes_once_instead_of_every_mark_above_the_threshold() -> None:
    async def scenario() -> None:
        queue, clock, _, producer, sink = _queue()
        position = _position(fast=False)
        await queue.observe(position, sequence=0)
        state = observe_mark(
            position.state, position.profile, mark=position.profile.entry_price + 3, at_ns=clock.now
        )
        position = replace(position, state=state)
        await queue.observe(position, sequence=1)
        assert await queue.run_once(producer, sink) is not None
        clock.now += EVENT_DEDUPE_NS + 1
        state = observe_mark(
            position.state, position.profile, mark=position.profile.entry_price + 4, at_ns=clock.now
        )
        await queue.observe(replace(position, state=state), sequence=2)
        assert await queue.run_once(producer, sink) is None
        assert len(producer.calls) == 1

    asyncio.run(scenario())


def test_time_stop_notice_wakes_at_fifteen_minutes_and_only_once() -> None:
    async def scenario() -> None:
        queue, clock, _, producer, sink = _queue()
        position = _position(fast=False)
        await queue.observe(position, sequence=0)
        clock.now = position.state.hard_deadline_ns - (15 * 60 * 1_000_000_000) - 1
        assert await queue.run_once(producer, sink) is None
        clock.now += 1
        assert await queue.run_once(producer, sink) is not None
        clock.now += 1
        assert await queue.run_once(producer, sink) is None
        assert len(producer.calls) == 1

    asyncio.run(scenario())


def test_fast_book_is_served_before_a_periodic_book_and_quota_never_exceeds_cap() -> None:
    async def scenario() -> None:
        queue, clock, _, producer, sink = _queue(cap=1)
        await queue.observe(_position(fast=False, book=RiskBook.PAPER), sequence=0)
        await queue.observe(_position(book=RiskBook.LIVE, trade_ref=OTHER_TRADE), sequence=1)
        clock.now = FILL_NS + INTERVAL_NS
        batch = await queue.run_once(producer, sink)
        assert batch is not None
        assert batch.book is RiskBook.LIVE
        assert await queue.run_once(producer, sink) is None
        assert len(producer.calls) == 1
        assert queue.snapshot().reserved_today == 1
        assert queue.snapshot().alerts[0].reason == "REVIEW_QUOTA"
        clock.now = (clock.now // DAY_NS + 1) * DAY_NS
        assert await queue.run_once(producer, sink) is not None
        assert queue.snapshot().reserved_today == 1
        assert len(producer.calls) == 2

    asyncio.run(scenario())


@pytest.mark.parametrize("field", ["pack_ref", "pack_sha256", "request_ref", "foreign", "version"])
def test_reply_identity_scope_and_captured_version_must_match(
    field: Literal["pack_ref", "pack_sha256", "request_ref", "foreign", "version"],
) -> None:
    async def scenario() -> None:
        queue, _, _, producer, sink = _queue()
        producer.corrupt = field
        await queue.observe(_position(), sequence=0)
        with pytest.raises(ValueError, match=r"request or pack|outside|captured position"):
            await queue.run_once(producer, sink)
        assert not sink.effects

    asyncio.run(scenario())


def test_late_reply_at_deadline_is_ignored_and_first_miss_is_alerted() -> None:
    async def scenario() -> None:
        queue, clock, _, producer, sink = _queue()
        producer.clock, producer.late = clock, True
        await queue.observe(_position(), sequence=0)
        await queue.run_once(producer, sink)
        assert not sink.effects
        assert len(queue.snapshot().alerts) == 1
        assert queue.snapshot().alerts[0].reason == "NO_REVIEW_REPLY"

    asyncio.run(scenario())


def test_code_exit_and_close_progress_continue_while_review_is_waiting() -> None:
    async def scenario() -> None:
        manager, manager_clock, _, execution, _ = _runtime()
        record = await manager.open(_trade())
        queue, _, _, producer, sink = _queue()
        position = replace(_position(), profile=record.trade.profile, state=record.state)
        await queue.observe(position, sequence=0)
        producer.block = True
        task = asyncio.create_task(queue.run_once(producer, sink))
        await producer.started.wait()
        manager_clock.now = FILL_NS + HOLD_NS
        await manager.handle(_event(kind=EventKind.DEADLINE, mark="100"))
        assert execution.calls[0].intent.action is IntentAction.CLOSE
        record = await manager.progress(
            TRADE_ID,
            ExecutionProgress(
                intent_id=execution.calls[0].intent.intent_id,
                sequence=1,
                state=DispatchState.COMPLETED,
                cumulative_filled=record.state.quantity,
            ),
        )
        assert record.closed
        await queue.observe(replace(position, closed=True, state=record.state), sequence=1)
        producer.release.set()
        await task
        assert not sink.effects
        assert not queue.snapshot().slots

    asyncio.run(scenario())


def test_version_changed_while_call_waits_discards_old_pack_position() -> None:
    async def scenario() -> None:
        queue, _, _, producer, sink = _queue()
        position = _position()
        await queue.observe(position, sequence=0)
        producer.block = True
        task = asyncio.create_task(queue.run_once(producer, sink))
        await producer.started.wait()
        state = shorten_hold(position.state, deadline_ns=position.state.hard_deadline_ns - 1)
        await queue.observe(replace(position, state=state), sequence=1)
        producer.release.set()
        await task
        assert not sink.effects
        assert queue.snapshot().alerts[0].reason == "NO_CURRENT_REVIEW"

    asyncio.run(scenario())


def test_lost_provider_reply_is_not_retried_after_restart() -> None:
    async def scenario() -> None:
        queue, clock, store, producer, sink = _queue()
        producer.lost = True
        await queue.observe(_position(), sequence=0)
        with pytest.raises(OSError, match="provider reply lost"):
            await queue.run_once(producer, sink)
        assert len(queue.snapshot().pending) == 1
        restored = ReviewDue(
            clock=clock, store=store, interval_ns=INTERVAL_NS, max_per_day=24, timeout_ns=TIMEOUT_NS
        )
        assert await restored.run_once(producer, sink) is None
        assert len(producer.calls) == 1
        clock.now += TIMEOUT_NS
        assert await restored.run_once(producer, sink) is None
        assert len(producer.calls) == 1
        assert restored.snapshot().alerts[0].reason == "NO_REVIEW_REPLY"

    asyncio.run(scenario())


def test_intake_delivery_recovery_keeps_the_same_id_and_never_repeats_provider_call() -> None:
    async def scenario() -> None:
        queue, clock, store, producer, sink = _queue()
        sink.lose_ack = True
        await queue.observe(_position(), sequence=0)
        with pytest.raises(OSError, match="intake reply lost"):
            await queue.run_once(producer, sink)
        assert len(queue.snapshot().deliveries) == 1
        sink.lose_ack = False
        restored = ReviewDue(
            clock=clock, store=store, interval_ns=INTERVAL_NS, max_per_day=24, timeout_ns=TIMEOUT_NS
        )
        await restored.drain(sink)
        assert not restored.snapshot().deliveries
        assert len(sink.effects) == 1
        assert [d.delivery_ref for d in sink.attempts] == [sink.attempts[0].delivery_ref] * 2
        assert len(producer.calls) == 1

    asyncio.run(scenario())


def test_journal_failure_prevents_prepare_or_call() -> None:
    async def scenario() -> None:
        queue, _, store, producer, sink = _queue()
        await queue.observe(_position(), sequence=0)
        store.fail = True
        with pytest.raises(OSError, match="journal failure"):
            await queue.run_once(producer, sink)
        assert not producer.prepared
        assert not producer.calls

    asyncio.run(scenario())


def test_first_missed_cycle_alerts_once_until_a_success_then_a_new_outage() -> None:
    async def scenario() -> None:
        queue, clock, _, producer, sink = _queue()
        await queue.observe(_position(), sequence=0)
        producer.no_answer = True
        await queue.run_once(producer, sink)
        first = queue.snapshot().alerts[0]
        await queue.acknowledge_alert(first.alert_ref)
        clock.now += INTERVAL_NS
        await queue.run_once(producer, sink)
        assert not queue.snapshot().alerts
        producer.no_answer = False
        clock.now += INTERVAL_NS
        await queue.run_once(producer, sink)
        producer.no_answer = True
        clock.now += INTERVAL_NS
        await queue.run_once(producer, sink)
        assert len(queue.snapshot().alerts) == 1
        assert queue.snapshot().alerts[0].alert_ref != first.alert_ref

    asyncio.run(scenario())


def test_unavailable_real_review_schema_refuses_without_a_provider_call() -> None:
    async def scenario() -> None:
        queue, _, _, producer, sink = _queue()
        producer.unavailable = True
        await queue.observe(_position(), sequence=0)
        await queue.run_once(producer, sink)
        assert not producer.calls
        assert not sink.effects
        assert queue.snapshot().alerts[0].reason == "REVIEW_UNAVAILABLE"

    asyncio.run(scenario())


def test_ordered_source_cursor_prevents_duplicate_events_and_reopening_a_closed_trade() -> None:
    async def scenario() -> None:
        queue, _, _, producer, sink = _queue()
        position = _position()
        await queue.observe(position, sequence=0)
        await queue.observe(replace(position, closed=True), sequence=1)
        await queue.observe(position, sequence=0)
        assert not queue.snapshot().slots
        assert await queue.run_once(producer, sink) is None
        assert not producer.calls

    asyncio.run(scenario())


def test_snapshot_values_do_not_alias_frozen_queue_or_store_values() -> None:
    async def scenario() -> None:
        queue, _, _, _, _ = _queue()
        await queue.observe(_position(), sequence=0)
        view = queue.snapshot()
        object.__setattr__(view.slots[0].position.state, "state_ver", 100)
        assert queue.snapshot().slots[0].position.state.state_ver == 0

    asyncio.run(scenario())


def test_clock_regression_rejects_before_call() -> None:
    async def scenario() -> None:
        queue, clock, _, producer, sink = _queue()
        await queue.observe(_position(), sequence=0)
        clock.now -= 1
        with pytest.raises(ValueError, match="regressed"):
            await queue.run_once(producer, sink)
        assert not producer.calls

    asyncio.run(scenario())


@pytest.mark.parametrize("book", [RiskBook.BACKTEST, RiskBook.SIMULATION])
def test_lab_and_simulation_do_not_enter_the_provider_review_queue(book: RiskBook) -> None:
    with pytest.raises(ValueError, match="PAPER/LIVE"):
        _position(book=book)


def test_notice_uses_existing_effective_expiry_deadline_instead_of_later_state_deadline() -> None:
    async def scenario() -> None:
        queue, clock, _, producer, sink = _queue()
        position = _position(fast=False)
        expiry = FILL_NS + 2 * HOUR_NS
        profile = replace(
            position.profile, time_stop=replace(position.profile.time_stop, expiry_close_ns=expiry)
        )
        position = replace(position, profile=profile, state=start_state(profile, fill_ns=FILL_NS))
        assert position.state.hard_deadline_ns > expiry
        await queue.observe(position, sequence=0)
        clock.now = expiry - (15 * 60 * 1_000_000_000) - 1
        assert await queue.run_once(producer, sink) is None
        clock.now += 1
        batch = await queue.run_once(producer, sink)
        assert batch is not None
        assert batch.purpose is ReviewPurpose.MANAGE
        assert len(producer.calls) == 1

    asyncio.run(scenario())


@pytest.mark.parametrize("fast", [False, True])
@pytest.mark.parametrize("wake", [None, ReviewWake.BTC_SHOCK])
def test_batch_retains_event_routing_cause_after_slot_wakes_are_cleared(
    fast: bool, wake: ReviewWake | None
) -> None:
    async def scenario() -> None:
        queue, clock, store, producer, sink = _queue()
        position = _position(fast=fast)
        profile = replace(
            position.profile,
            time_stop=replace(position.profile.time_stop, hard_hold_ns=4 * INTERVAL_NS),
        )
        position = replace(position, profile=profile, state=start_state(profile, fill_ns=FILL_NS))
        await queue.observe(position, sequence=0)
        if fast:
            initial = await queue.run_once(producer, sink)
            assert initial is not None
            assert initial.purpose is ReviewPurpose.FAST_REVIEW
        clock.now = (FILL_NS + HOUR_NS if fast else FILL_NS) + INTERVAL_NS
        if wake is not None:
            await queue.notice(RiskBook.PAPER, TRADE_ID, wake, sequence=1)
        batch = await queue.run_once(producer, sink)
        assert batch is not None
        assert batch.purpose is ReviewPurpose.MANAGE
        assert store.state is not None
        assert not store.state.slots[0].wakes
        assert getattr(batch, "wake_reasons", None) == ((wake or ReviewWake.PERIODIC,),), (
            "the producer lost the original routine/event routing cause"
        )
        assert getattr(batch, "external_review_required", None) is (wake is not None)

    asyncio.run(scenario())


def test_time_stop_notice_remains_the_declared_fifteen_minutes() -> None:
    assert TIME_STOP_NOTICE_NS == 900_000_000_000
