"""E17 startup-only core Writer loan: actual core.db, actual WriterThread, deterministic holds.

The loan waits unbounded and lock-free on the SAME opened native owner, revalidates that owner,
Store and Clock on the Writer thread, and invokes ``operation(owner, writer)`` at most once with
that same owner (Root/UID decision F8), so a repository built on it runs inline in the job.
"""

import asyncio
import threading
from collections.abc import Callable, Iterator
from typing import cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.runtime_support import (
    FUNCTIONAL_S,
    Background,
    HeldWriter,
    queued_jobs,
    wait_until,
)
from trader.store import DatabaseSettings
from trader.store.connection import WriterConnection
from trader.store.repos.events import Outbox
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError, WriterThread
from trader_domain.clock import ManualClock

# The subject of the first test is core_writer's own finite bound while a loan holds the Writer.
_PROBE_MS = 20


@pytest.fixture
def runtime(clock: ManualClock, core_settings: DatabaseSettings) -> Iterator[ExecutionStoreRuntime]:
    value = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        value.open_writer(core_settings, wait_for_dead_holder=True)
        yield value
    finally:
        value.close()


def _owner(runtime: ExecutionStoreRuntime) -> WriterThread:
    """The opened core owner, read without core_writer's own probe job."""
    return runtime.outbox.owner


class Recorder:
    """The startup operation: counts its runs and records the owner and connection it got."""

    def __init__(self, owner: WriterThread) -> None:
        self.owner = owner
        self.calls = 0
        self.owners: list[WriterThread] = []
        self.owned: list[bool] = []
        self.result = object()

    def __call__(self, owner: WriterThread, writer: WriterConnection) -> object:
        self.calls += 1
        self.owners.append(owner)
        self.owned.append(owner.audit_connection_is_owned(writer))
        return self.result


def test_startup_call_waits_lock_free_and_runs_the_operation_once(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=_PROBE_MS)
    try:
        runtime.open_writer(core_settings, wait_for_dead_holder=True)
        owner = _owner(runtime)
        operation = Recorder(owner)
        with HeldWriter(owner):
            loan = Background(lambda: runtime.startup_call(operation))
            wait_until(lambda: queued_jobs(owner) == 2)
            assert not loan.done.is_set()
            assert operation.calls == 0
            # No Store lock is held while the loan waits: the lock-taking getters answer.
            assert runtime.amendments.owner is owner
            assert runtime.journal.owner is owner
            # The ordinary getter keeps its original finite bound behind the held Writer.
            with pytest.raises(TimeoutError):
                _ = runtime.core_writer
            assert operation.calls == 0
        assert loan.result() is operation.result
        assert operation.calls == 1
        assert operation.owners == [owner]
        assert operation.owners[0] is owner
        assert operation.owned == [True]
    finally:
        runtime.close()


def test_queued_startup_call_refuses_a_replaced_clock(
    runtime: ExecutionStoreRuntime, clock: ManualClock
) -> None:
    owner = _owner(runtime)
    operation = Recorder(owner)
    with HeldWriter(owner):
        loan = Background(lambda: runtime.startup_call(operation))
        wait_until(lambda: queued_jobs(owner) == 2)
        runtime.clock = ManualClock(clock.now_utc_ns())
    with pytest.raises(WriterClosedError, match=r"^STORE_STARTUP_OWNER_REVOKED$"):
        loan.result()
    assert operation.calls == 0
    runtime.clock = clock
    assert runtime.startup_call(operation) is operation.result
    assert operation.calls == 1


def test_close_with_a_queued_startup_call_does_not_deadlock(
    runtime: ExecutionStoreRuntime,
) -> None:
    owner = _owner(runtime)
    operation = Recorder(owner)
    with HeldWriter(owner):
        loan = Background(lambda: runtime.startup_call(operation))
        wait_until(lambda: queued_jobs(owner) == 2)
        closing = Background(runtime.close)
        wait_until(lambda: owner.closed)
        assert not closing.done.is_set()
    closing.result()
    with pytest.raises(WriterClosedError, match=r"^STORE_STARTUP_OWNER_REVOKED$"):
        loan.result()
    assert operation.calls == 0


def test_close_waits_for_the_running_startup_operation(runtime: ExecutionStoreRuntime) -> None:
    owner = _owner(runtime)
    store = runtime._store
    assert store is not None
    entered, release = threading.Event(), threading.Event()
    result = object()

    def operation(_owner: WriterThread, _writer: WriterConnection) -> object:
        entered.set()
        assert release.wait(FUNCTIONAL_S)
        return result

    loan = Background(lambda: runtime.startup_call(operation))
    assert entered.wait(FUNCTIONAL_S)
    closing = Background(runtime.close)
    wait_until(lambda: owner.closed)
    assert not closing.done.is_set()
    assert not store.closed
    release.set()
    assert loan.result() is result
    closing.result()
    assert store.closed


def test_startup_call_refuses_the_event_loop_thread(runtime: ExecutionStoreRuntime) -> None:
    operation = Recorder(_owner(runtime))

    async def on_loop() -> None:
        runtime.startup_call(operation)

    with pytest.raises(WriterClosedError, match=r"^STORE_STARTUP_CALL_ON_EVENT_LOOP_REFUSED$"):
        asyncio.run(on_loop())
    assert operation.calls == 0


def test_startup_call_before_open_after_close_and_without_an_operation(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    seen: list[WriterConnection] = []
    try:
        with pytest.raises(WriterClosedError, match=r"^EXECUTION_STORE_NOT_OPEN$"):
            runtime.startup_call(lambda _owner, writer: seen.append(writer))
        runtime.open_writer(core_settings, wait_for_dead_holder=True)
        with pytest.raises(TypeError, match=r"^STORE_STARTUP_OPERATION_REQUIRED$"):
            runtime.startup_call(
                cast("Callable[[WriterThread, WriterConnection], object]", object())
            )
        runtime.close()
        with pytest.raises(WriterClosedError, match=r"^EXECUTION_STORE_NOT_OPEN$"):
            runtime.startup_call(lambda _owner, writer: seen.append(writer))
    finally:
        runtime.close()
    assert seen == []


def test_operation_exception_propagates_unchanged_and_leaves_no_lock_held(
    runtime: ExecutionStoreRuntime,
) -> None:
    failure = LookupError("startup operation failed")

    def failing(_owner: WriterThread, _writer: WriterConnection) -> None:
        raise failure

    with pytest.raises(LookupError) as caught:
        runtime.startup_call(failing)
    assert caught.value is failure
    assert runtime.startup_call(lambda _owner, _writer: 7) == 7
    assert runtime.core_writer is _owner(runtime)


def test_the_paired_loan_runs_a_repository_on_the_same_owner_inline_without_a_probe(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = _owner(runtime)
    bounds: list[int | None] = []
    original_call = WriterThread.call

    def recording_call(
        self: WriterThread,
        operation: Callable[[WriterConnection], object],
        *,
        wait_timeout_ms: int | None = None,
    ) -> object:
        bounds.append(wait_timeout_ms)
        return original_call(self, operation, wait_timeout_ms=wait_timeout_ms)

    def no_probe(_runtime: ExecutionStoreRuntime) -> WriterThread:
        raise AssertionError("the loan must not use core_writer's finite probe")

    monkeypatch.setattr(WriterThread, "call", recording_call)
    monkeypatch.setattr(ExecutionStoreRuntime, "core_writer", property(no_probe))

    def capture(loaned: WriterThread, writer: WriterConnection) -> tuple[object, ...]:
        # The consumer's shape: a repository on the passed owner, its public call inline.
        events = Outbox(loaned).read(after=0, limit=10)
        same = loaned.call(lambda inner: inner is writer)
        return (loaned, events, same, threading.current_thread().name)

    loaned, events, same, thread = runtime.startup_call(capture)
    assert loaned is owner
    assert loaned is runtime.outbox.owner
    assert events == ()
    assert same is True
    assert str(thread).startswith("store-writer")
    # The loan's own submission and the two inline calls: no finite bound anywhere.
    assert bounds == [None, None, None]


def test_a_cancelled_waiter_neither_cancels_nor_repeats_the_loan(
    runtime: ExecutionStoreRuntime,
) -> None:
    owner = _owner(runtime)
    operation = Recorder(owner)

    async def queued() -> None:
        # The loop must run to start the waiter's thread: wait with a real tick (lesson 5).
        for _ in range(FUNCTIONAL_JOURNAL_WAIT_MS):
            if queued_jobs(owner) == 2:
                return
            await asyncio.sleep(0.001)
        raise AssertionError("the loan never reached the Writer queue")

    async def cancelled_waiter() -> None:
        with HeldWriter(owner):
            waiter = asyncio.create_task(asyncio.to_thread(runtime.startup_call, operation))
            await queued()
            waiter.cancel()
            with pytest.raises(asyncio.CancelledError):
                await waiter
            assert operation.calls == 0
        # The abandoned job still runs once on the same owner; nothing re-submits it.
        wait_until(lambda: queued_jobs(owner) == 0)

    asyncio.run(cancelled_waiter())
    assert operation.calls == 1
    assert operation.owners == [owner]
    assert runtime.startup_call(lambda _owner, _writer: "next") == "next"
    assert operation.calls == 1


def test_a_retired_owner_refuses_the_loan_and_every_later_call(
    runtime: ExecutionStoreRuntime,
) -> None:
    retained: list[WriterThread] = []
    runtime.startup_call(lambda owner, _writer: retained.append(owner))
    runtime.close()
    (owner,) = retained
    assert owner.closed
    with pytest.raises(WriterClosedError, match=r"^WRITER_CLOSED$"):
        owner.call(lambda _writer: None)
    operation = Recorder(owner)
    with pytest.raises(WriterClosedError, match=r"^EXECUTION_STORE_NOT_OPEN$"):
        runtime.startup_call(operation)
    assert operation.calls == 0
