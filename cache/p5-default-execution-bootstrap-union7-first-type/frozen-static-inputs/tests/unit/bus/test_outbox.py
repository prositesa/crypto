"""Real Store crash/restart witnesses; Guard and Recon consumers remain separate."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_journal_model import make_record
from tests.unit.risk.support import make_intent
from trader.bus.outbox import Bus
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.base import RepositoryConflictError
from trader.store.repos.events import OutboxEvent
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.clock import ManualClock


@pytest.fixture
def runtime(tmp_path: Path) -> Iterator[ExecutionStoreRuntime]:
    value = ExecutionStoreRuntime(
        ManualClock(1_791_504_000_000_000_000), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    value.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
    try:
        value.journal.reserve(make_record())
        value.intents.receive(make_intent(book="LIVE"))
        yield value
    finally:
        value.close()


def test_bounded_delivery_commits_each_cursor_and_next_instance_continues(
    runtime: ExecutionStoreRuntime,
) -> None:
    expected = runtime.outbox.read(after=0, limit=10)
    assert len(expected) == 2
    seen: list[OutboxEvent] = []
    assert Bus(runtime.outbox, "internal").deliver(seen.append, limit=1) == (expected[0].event_id,)
    assert runtime.outbox.cursor("internal") == (1, 1)
    assert Bus(runtime.outbox, "internal").deliver(seen.append, limit=10) == (expected[1].event_id,)
    assert seen == list(expected)
    assert runtime.outbox.cursor("internal") == (2, 2)
    assert Bus(runtime.outbox, "internal").deliver(seen.append, limit=10) == ()
    assert runtime.outbox.cursor("internal") == (2, 2)


def test_consumer_failure_stops_before_ack_and_later_events(
    runtime: ExecutionStoreRuntime,
) -> None:
    events = runtime.outbox.read(after=0, limit=10)
    seen: list[str] = []

    def consume(event: OutboxEvent) -> None:
        seen.append(event.event_id)
        raise RuntimeError("SIMULATED_CONSUMER_FAILURE")

    bus = Bus(runtime.outbox, "failed")
    with pytest.raises(RuntimeError, match="SIMULATED_CONSUMER_FAILURE"):
        bus.deliver(consume, limit=10)
    assert runtime.outbox.cursor("failed") is None
    assert seen == [events[0].event_id]
    replayed: list[OutboxEvent] = []
    assert bus.deliver(replayed.append, limit=10) == tuple(event.event_id for event in events)
    assert replayed == list(events)


def test_successful_prefix_survives_failure_on_second_event(
    runtime: ExecutionStoreRuntime,
) -> None:
    events = runtime.outbox.read(after=0, limit=10)

    def consume(event: OutboxEvent) -> None:
        if event.sequence == 2:
            raise RuntimeError("SIMULATED_SECOND_EVENT_CRASH")

    with pytest.raises(RuntimeError, match="SIMULATED_SECOND_EVENT_CRASH"):
        Bus(runtime.outbox, "prefix").deliver(consume, limit=10)
    assert runtime.outbox.cursor("prefix") == (1, 1)
    replayed: list[OutboxEvent] = []
    assert Bus(runtime.outbox, "prefix").deliver(replayed.append, limit=10) == (events[1].event_id,)
    assert replayed == [events[1]]


def test_crash_after_consumer_commit_replays_same_id_once_after_reopen(tmp_path: Path) -> None:
    settings = core_database_settings(tmp_path)
    clock = ManualClock(1_791_504_000_000_000_000)
    first = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    second = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)

    def durable_consume(instance: ExecutionStoreRuntime, event: OutboxEvent) -> None:
        def write(writer: WriterConnection) -> None:
            with writer.transaction():
                rows = writer.query(
                    "SELECT seq FROM audit_log WHERE action=? AND input_ref=?",
                    ("BUS_TEST_CONSUMED", event.event_id),
                )
                if not rows:
                    AuditLog(writer, clock).append_pending(
                        "BUS_TEST_CONSUMED",
                        {"event_id": event.event_id},
                        AuditContext("SYSTEM", "bus.test"),
                        input_ref=event.event_id,
                    )

        instance.journal.owner.call(write)

    try:
        first.open_writer(settings, wait_for_dead_holder=True)
        first.intents.receive(make_intent(book="LIVE"))
        original = first.outbox.read(after=0, limit=1)[0]

        def commit_then_crash(event: OutboxEvent) -> None:
            durable_consume(first, event)
            raise RuntimeError("CRASH_AFTER_CONSUMER_BEFORE_ACK")

        with pytest.raises(RuntimeError, match="CRASH_AFTER_CONSUMER_BEFORE_ACK"):
            Bus(first.outbox, "durable").deliver(commit_then_crash, limit=1)
        assert first.outbox.cursor("durable") is None
        first.close()
        second.open_writer(settings, wait_for_dead_holder=True)
        assert second.outbox.read(after=0, limit=1) == (original,)
        assert Bus(second.outbox, "durable").deliver(
            lambda event: durable_consume(second, event), limit=1
        ) == (original.event_id,)
        rows = second.journal.owner.call(
            lambda writer: writer.query(
                "SELECT seq FROM audit_log WHERE action=? AND input_ref=?",
                ("BUS_TEST_CONSUMED", original.event_id),
            )
        )
        assert len(rows) == 1
        assert second.outbox.cursor("durable") == (1, 1)
    finally:
        first.close()
        second.close()


def test_recursive_delivery_refuses_without_deadlock_or_cursor_loss(
    runtime: ExecutionStoreRuntime,
) -> None:
    bus = Bus(runtime.outbox, "recursive")
    seen: list[str] = []

    def consume(event: OutboxEvent) -> None:
        seen.append(event.event_id)
        with pytest.raises(RuntimeError, match="OUTBOX_DELIVERY_IN_PROGRESS"):
            bus.deliver(consume, limit=1)

    assert bus.deliver(consume, limit=10) == tuple(seen)
    assert len(seen) == 2
    assert runtime.outbox.cursor("recursive") == (2, 2)


def test_a_sequence_gap_is_never_delivered_or_acknowledged(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing outbox row (a read that skips after+1) stops delivery before any consumer
    call or cursor move (mutation M20)."""
    outbox = runtime.outbox  # The runtime property returns a fresh native Outbox each time.
    events = outbox.read(after=0, limit=10)
    assert len(events) == 2
    original = outbox.read

    def gapped(*, after: int, limit: int) -> tuple[OutboxEvent, ...]:
        rows = original(after=after, limit=limit)
        return tuple(event for event in rows if event.sequence != after + 1)

    monkeypatch.setattr(outbox, "read", gapped)
    assert [event.sequence for event in outbox.read(after=0, limit=10)] == [2]
    seen: list[OutboxEvent] = []
    with pytest.raises(RepositoryConflictError, match="OUTBOX_DELIVERY_SEQUENCE_GAP"):
        Bus(outbox, "gap").deliver(seen.append, limit=10)
    assert seen == []
    assert runtime.outbox.cursor("gap") is None
