"""UNRUN original-owner retirement controls; no runtime/service adoption authority."""

from __future__ import annotations

import asyncio
import errno
import os
import sqlite3
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.store import Store, StoreError, WriterLock, WriterLockHeldError
from trader.store.database_file import resolve_database_file
from trader.store.market_schema import MarketSchemaOwner
from trader.store.snapshots import DurabilityFailure, SnapshotBudget, SnapshotCancelledError
from trader.store.writer_thread import WriterClosedError, WriterThread
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from collections.abc import Callable
    from concurrent.futures import Future
    from pathlib import Path

    from trader.store.connection import ReaderConnection, WriterConnection
    from trader.store.reader_thread import DurabilitySignal, OriginalOwnerBudget
    from trader.store.settings import DatabaseSettings
    from trader_domain.clock import ManualClock

_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def budget(clock: ManualClock) -> SnapshotBudget:
    return SnapshotBudget(
        clock, clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS, threading.Event()
    )


def errors(error: BaseException) -> list[BaseException]:
    if isinstance(error, BaseExceptionGroup):
        return [leaf for child in error.exceptions for leaf in errors(child)]
    return [error]


def test_actual_snapshot_budget_and_one_way_latch_fit_original_structural_contract(
    clock: ManualClock,
) -> None:
    original_budget: OriginalOwnerBudget = budget(clock)
    original_signal: DurabilitySignal = DurabilityFailure()
    original_budget.check()
    assert bool(original_signal.failed) is False
    original_signal.poison()
    original_signal.poison()
    assert original_signal.failed
    with pytest.raises(AttributeError):
        setattr(original_signal, "failed", False)  # noqa: B010 -- Prove the public property cannot reset.


def test_original_writer_is_physically_retired_before_new_kernel_lock(
    core_settings: DatabaseSettings, clock: ManualClock
) -> None:
    owner = WriterThread(core_settings, clock)
    database = resolve_database_file(core_settings.path, create=False)
    replacement_lock = WriterLock(core_settings.path, clock)
    try:
        with pytest.raises(WriterLockHeldError):
            replacement_lock.acquire(create_database=False)
        native_writer = owner._writer
        assert native_writer is not None
        assert bool(native_writer.closed) is False
        retired = owner.prepare_retirement(database, budget(clock), durability=DurabilityFailure())
        assert retired is owner._database
        assert native_writer.closed
        replacement_lock.acquire(create_database=False)
        # This is the original owner's actual Future/handles association; no
        # post-lock callback is allowed to close the old writer here.
        owner.verify_retired(database)
        owner.verify_retired(database)
        assert replacement_lock.verify_still_held()
        with pytest.raises(WriterClosedError):
            owner.call(lambda writer: writer.query("SELECT 1"))
    finally:
        replacement_lock.release()
        owner.close()


def test_empty_store_factory_handoff_binds_actual_opening_worker_and_refuses_foreign_close(
    core_settings: DatabaseSettings, clock: ManualClock
) -> None:
    # This is ExecutionStore.open_paper's existing empty-Store handoff contract.
    store = Store(clock)
    owner = WriterThread(core_settings, clock, store_factory=lambda: store)
    signal = DurabilityFailure()
    try:
        with pytest.raises(StoreError, match="actual handle owners"):
            store.close_for_retirement(durability=signal)
        assert not store.closed
        assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM dispatch")) == [(0,)]
        database = resolve_database_file(core_settings.path, create=False)
        owner.prepare_retirement(database, budget(clock), durability=signal)
        owner.verify_retired(database)
        lock = WriterLock(core_settings.path, clock)
        lock.acquire(create_database=False)
        lock.release()
    finally:
        owner.close()


@pytest.mark.parametrize("stop", ["deadline", "cancel"])
def test_expired_retirement_keeps_actual_live_writer_job_and_kernel_lease(
    core_settings: DatabaseSettings,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
    stop: str,
) -> None:
    owner = WriterThread(core_settings, clock)
    entered, release = threading.Event(), threading.Event()
    borrowed_budget, signal = budget(clock), DurabilityFailure()
    actual: list[WriterConnection] = []

    def held(writer: WriterConnection) -> None:
        actual.append(writer)
        writer.query("SELECT COUNT(*) FROM dispatch")
        entered.set()
        assert release.wait(_WAIT_S), "original job not released"

    original_retire = owner._reader.retire_before

    def stop_after_real_reader_join(
        value: OriginalOwnerBudget, *, durability: DurabilitySignal
    ) -> None:
        original_retire(value, durability=durability)
        if stop == "deadline":
            clock.advance_ns(value.deadline_ns - clock.monotonic_ns())
        else:
            value.cancellation.set()

    monkeypatch.setattr(owner._reader, "retire_before", stop_after_real_reader_join)
    expected = TimeoutError if stop == "deadline" else SnapshotCancelledError
    with ThreadPoolExecutor(max_workers=1) as caller:
        job = caller.submit(owner.call, held)
        try:
            assert entered.wait(_WAIT_S)
            with pytest.raises(expected):
                owner.prepare_retirement(
                    resolve_database_file(core_settings.path, create=False),
                    borrowed_budget,
                    durability=signal,
                )
            assert not job.done()
            assert bool(actual[0].closed) is False
            assert any(not future.done() for future in owner._jobs)
            assert borrowed_budget.deadline_ns <= clock.monotonic_ns() or (
                borrowed_budget.cancellation.is_set()
            )
            assert not signal.failed  # Cancellation is not a storage failure.
            with pytest.raises(WriterLockHeldError):
                WriterLock(core_settings.path, clock).acquire(create_database=False)
            with pytest.raises(WriterClosedError):
                owner.call(lambda writer: writer.query("SELECT 1"))
        finally:
            release.set()
            job.result(timeout=_WAIT_S)
            owner.close()
    assert actual[0].closed
    assert not owner._jobs


def test_async_cancel_retains_real_late_financial_job_failure_until_close(
    core_settings: DatabaseSettings, clock: ManualClock
) -> None:
    owner = WriterThread(core_settings, clock)
    entered, release = threading.Event(), threading.Event()
    late_error = RuntimeError("actual admitted job failed after caller cancellation")

    def held(writer: WriterConnection) -> None:
        writer.query("SELECT COUNT(*) FROM dispatch")
        entered.set()
        assert release.wait(_WAIT_S)
        raise late_error

    async def scenario() -> None:
        pending = asyncio.create_task(owner.run(held))
        try:
            assert await asyncio.to_thread(entered.wait, _WAIT_S)
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
            assert any(not future.done() for future in owner._jobs)
        finally:
            release.set()
            await asyncio.gather(pending, return_exceptions=True)

    asyncio.run(scenario())
    with pytest.raises(RuntimeError) as caught:
        owner.close()
    assert caught.value is late_error
    assert not owner._jobs
    assert owner._store is None
    assert owner._writer is None


def race_actual_future(
    monkeypatch: pytest.MonkeyPatch,
    future: Future[object],
    release: threading.Event,
    actual_result: Callable[..., object] | None = None,
) -> TimeoutError:
    original = future.result if actual_result is None else actual_result
    raced = False
    timed_out = TimeoutError("actual caller wait expired before completion handler")

    def result(timeout: float | None = None) -> object:
        nonlocal raced
        if not raced:
            raced = True
            # The held actual job forces the real Future's timed-wait failure.
            with pytest.raises(TimeoutError):
                original(timeout=0)
            release.set()
            with suppress(RuntimeError):
                original(timeout=_WAIT_S)
            raise timed_out
        return original(timeout=timeout)

    monkeypatch.setattr(future, "result", result)
    return timed_out


@pytest.mark.parametrize("lane", ["writer", "reader"])
def test_retirement_wait_race_retains_exact_future_and_late_actual_error(
    core_settings: DatabaseSettings,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
    lane: str,
) -> None:
    owner = WriterThread(core_settings, clock)
    entered, release = threading.Event(), threading.Event()
    late_error = RuntimeError("actual job failed after the timed wait")

    def body(handle: WriterConnection | ReaderConnection) -> None:
        handle.query("SELECT COUNT(*) FROM dispatch")
        entered.set()
        assert release.wait(_WAIT_S)
        raise late_error

    async def borrow() -> None:
        pending = asyncio.create_task(
            owner.run(body)
            if lane == "writer"
            else owner.read_snapshot(
                lambda reader, _check: body(reader), timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            )
        )
        assert await asyncio.to_thread(entered.wait, _WAIT_S)
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending

    asyncio.run(borrow())
    jobs = owner._jobs if lane == "writer" else owner._reader._jobs
    future = next(iter(jobs))
    timed_out = race_actual_future(monkeypatch, future, release)

    def retire() -> None:
        if lane == "writer":
            owner.prepare_retirement(
                resolve_database_file(core_settings.path, create=False),
                budget(clock),
                durability=DurabilityFailure(),
            )
        else:
            owner._reader.retire_before(budget(clock), durability=DurabilityFailure())

    try:
        with pytest.raises(TimeoutError) as caught:
            retire()
        assert caught.value is timed_out
        assert future.done()
        assert future in jobs  # Its actual exception was NOT the timed-wait exception.
        assert future.exception() is late_error
    finally:
        release.set()
        with pytest.raises(BaseException) as closed:  # noqa: PT011 -- Original/cleanup grouping differs by owner.
            owner.close()
    assert late_error in errors(closed.value)
    assert future not in jobs
    assert owner._writer is None


@pytest.mark.parametrize("lane", ["call", "retire"])
def test_market_timeout_race_retains_actual_future_until_close_observes_it(
    market_settings: DatabaseSettings,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
    lane: str,
) -> None:
    owner = MarketSchemaOwner(market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner.open(wait_for_dead_holder=True)
    entered, release = threading.Event(), threading.Event()
    late_error = RuntimeError("actual market observation failed after wait expiry")
    observe = owner._observe

    def held(check: Callable[[], None]) -> object:
        observe(check)  # Actual original read-only Store observation/retirement first.
        entered.set()
        assert release.wait(_WAIT_S)
        raise late_error

    monkeypatch.setattr(owner, "_observe", held)
    original_submit = owner._executor.submit
    offered: list[tuple[Future[object], Callable[..., object]]] = []

    def submit[T](operation: Callable[..., T], *args: object, **kwargs: object) -> Future[T]:
        future = original_submit(operation, *args, **kwargs)
        if not offered:
            assert entered.wait(_WAIT_S)
            actual = cast("Future[object]", future)
            original = actual.result
            offered.append((actual, original))
            if lane == "call":
                race_actual_future(monkeypatch, actual, release, original)
            else:

                def expired(timeout: float | None = None) -> object:
                    del timeout
                    raise TimeoutError("first market caller expired with actual job still live")

                monkeypatch.setattr(actual, "result", expired)
        return future

    monkeypatch.setattr(owner._executor, "submit", submit)
    try:
        with pytest.raises(TimeoutError):
            owner.schema_fact()
        future, original = offered[0]
        assert future in owner._borrowed_jobs
        if lane == "retire":
            timed_out = race_actual_future(monkeypatch, future, release, original)
            with pytest.raises(TimeoutError) as caught:
                owner.prepare_retirement(
                    resolve_database_file(market_settings.path, create=False),
                    budget(clock),
                    durability=DurabilityFailure(),
                )
            assert caught.value is timed_out
            assert future in owner._borrowed_jobs
        assert future.done()
        assert future.exception() is late_error
    finally:
        release.set()
        with pytest.raises(BaseException) as closed:  # noqa: PT011 -- Preserve original grouped cleanup.
            owner.close()
    assert late_error in errors(closed.value)
    assert not owner._borrowed_jobs


def test_actual_market_owner_retires_before_rebuild_kernel_exclusion(
    market_settings: DatabaseSettings, clock: ManualClock
) -> None:
    owner = MarketSchemaOwner(market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    lock = WriterLock(market_settings.path, clock)
    try:
        owner.open(wait_for_dead_holder=True)
        native_writer = owner._writer
        database = resolve_database_file(market_settings.path, create=False)
        retired = owner.prepare_retirement(database, budget(clock), durability=DurabilityFailure())
        assert retired == database
        assert native_writer is not None
        assert native_writer.closed
        lock.acquire(create_database=False)
        owner.verify_retired(database)
        assert lock.verify_still_held()
        assert owner.schema_fact() is None
    finally:
        lock.release()
        owner.close()


class CloseThenIOError(sqlite3.Connection):
    armed = False
    close_error: BaseException = OSError(
        errno.EIO, "actual SQLite close then reported fsync failure"
    )

    def close(self) -> None:
        super().close()
        if self.armed:
            raise self.close_error


def actual_faulting_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    original = sqlite3.connect

    def connect(*args: object, **kwargs: object) -> sqlite3.Connection:
        return cast("sqlite3.Connection", original(*args, **kwargs, factory=CloseThenIOError))  # type: ignore[call-overload]  # Original Store opens/configures this actual SQLite connection.

    monkeypatch.setattr(sqlite3, "connect", connect)


@pytest.mark.parametrize("storage_kind", ["fsync", "ioerr", "full"])
def test_store_close_ioerror_and_actual_kernel_close_error_poison_before_mutation(
    core_settings: DatabaseSettings,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
    storage_kind: str,
) -> None:
    actual_faulting_connection(monkeypatch)
    store = Store(clock)
    writer = store.open_writer(core_settings)
    raw = cast("CloseThenIOError", writer._connection())
    if storage_kind != "fsync":
        failure = sqlite3.OperationalError("actual close then reported " + storage_kind)
        failure.sqlite_errorcode = (
            sqlite3.SQLITE_IOERR_FSYNC if storage_kind == "ioerr" else sqlite3.SQLITE_FULL
        )
        raw.close_error = failure
    raw.armed = True
    original_close, original_truncate = os.close, os.ftruncate
    lock_fd = writer._lock._fd
    assert lock_fd is not None
    before = writer._lock.path.read_bytes()
    signal, calls = DurabilityFailure(), []
    kernel_error = OSError(errno.EIO, "actual kernel close then reported EIO")

    def close(fd: int) -> None:
        original_close(fd)
        if fd == lock_fd:
            calls.append("kernel close")
            raise kernel_error

    def truncate(fd: int, length: int) -> None:
        assert not signal.failed, "diagnostic mutation after storage failure"
        original_truncate(fd, length)

    monkeypatch.setattr(os, "close", close)
    monkeypatch.setattr(os, "ftruncate", truncate)
    with pytest.raises(BaseExceptionGroup) as caught:
        store.close_for_retirement(durability=signal)
    observed = errors(caught.value)
    assert raw.close_error in observed
    assert kernel_error in observed
    assert signal.failed
    assert writer.closed
    assert writer._lock.path.read_bytes() == before
    with pytest.raises(sqlite3.ProgrammingError):
        _transaction = raw.in_transaction
    with pytest.raises(OSError, match="Bad file descriptor") as closed_fd:
        os.fstat(lock_fd)
    assert closed_fd.value.errno == errno.EBADF
    with pytest.raises(BaseExceptionGroup):
        store.close_for_retirement(durability=signal)
    assert calls == ["kernel close"]


_STORAGE_CHILD = r"""
import asyncio
import errno
import os
from pathlib import Path
import sqlite3
import sys
import threading
import traceback
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.store import connection as connections
from trader.store.connection import ReaderConnection
from trader.store.database_file import resolve_database_file
from trader.store import market_schema
from trader.store.market_schema import MarketSchemaOwner
from trader.store.settings import core_database_settings, market_database_settings
from trader.store.snapshots import DurabilityFailure, SnapshotBudget
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock, NS_PER_MS

def leaves(error):
    if isinstance(error, BaseExceptionGroup):
        return [leaf for child in error.exceptions for leaf in leaves(child)]
    result = [error]
    for _phase, secondary in vars(error).get("market_secondary_errors", ()):
        result.extend(leaves(secondary))
    return result

def run():
    signal = DurabilityFailure()
    market_owner = None
    close_error = OSError(errno.EIO, "actual read-only close then reported EIO")
    opened_readers = []
    original_connect = sqlite3.connect

    class PhysicalConnection(sqlite3.Connection):
        armed = False

        def close(self):
            assert not signal.failed, "SQLite close/checkpoint attempted after storage poison"
            assert market_owner is None or not market_owner._ordinary_durability.failed, (
                "ordinary market close/checkpoint attempted after owned storage failure"
            )
            super().close()
            if self.armed:
                raise close_error

    def connect(*args, **kwargs):
        return original_connect(*args, **kwargs, factory=PhysicalConnection)

    connections.sqlite3.connect = connect
    clock = ManualClock(1_000_000_000, 0)
    root = Path(sys.argv[2])
    wait = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
    budget = SnapshotBudget(
        clock, clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
        threading.Event()
    )
    if sys.argv[1] == "reader":
        settings = core_database_settings(root)
        owner = WriterThread(settings, clock)
        entered, release = threading.Event(), threading.Event()

        def operation(reader, check):
            reader.query("SELECT COUNT(*) FROM dispatch")
            raw = reader._connection()
            raw.armed = True
            opened_readers.append(raw)
            entered.set()
            assert release.wait(wait)
            check()

        async def borrow():
            pending = asyncio.create_task(owner.read_snapshot(
                operation, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            ))
            assert await asyncio.to_thread(entered.wait, wait)
            pending.cancel()
            try:
                await pending
            except asyncio.CancelledError:
                pass

        asyncio.run(borrow())
        actual = next(iter(owner._reader._jobs))
        original_result = actual.result
        first = True

        def expire(timeout=None):
            nonlocal first
            if first:
                first = False
                return original_result(timeout=0)
            return original_result(timeout=timeout)

        actual.result = expire
        try:
            owner.prepare_retirement(
                resolve_database_file(settings.path, create=False), budget, durability=signal
            )
        except TimeoutError:
            pass
        else:
            raise AssertionError("live read job falsely retired")
        assert actual in owner._reader._jobs and not actual.done()
        assert not signal.failed
        release.set()
        try:
            original_result(timeout=wait)
        except BaseException as error:
            assert close_error in leaves(error)
            assert any(isinstance(item, TimeoutError) for item in leaves(error))
        else:
            raise AssertionError("late operation/close errors disappeared")
        assert signal.failed
    else:
        settings = market_database_settings(root)
        owner = MarketSchemaOwner(settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        market_owner = owner
        owner.open(wait_for_dead_holder=True)
        original_layout = market_schema._metadata_layout

        def canceled_layout(handle):
            original_layout(handle)
            if isinstance(handle, ReaderConnection):
                raw = handle._connection()
                raw.armed = True
                opened_readers.append(raw)
                owner._active_cancel.set()
                raise TimeoutError("actual market observation canceled before close")

        market_schema._metadata_layout = canceled_layout
        try:
            owner.schema_fact()
        except TimeoutError as primary:
            assert close_error in leaves(primary)
        else:
            raise AssertionError("body cancellation/secondary close EIO disappeared")
        assert owner._cleanup_debt and not signal.failed
        assert owner._ordinary_durability.failed
        if sys.argv[1] == "market":
            try:
                owner.prepare_retirement(
                    resolve_database_file(settings.path, create=False), budget, durability=signal
                )
            except BaseException as error:
                assert close_error in leaves(error)
            else:
                raise AssertionError("failed original close debt falsely retired")
            assert signal.failed
        else:
            assert sys.argv[1] == "market_direct"
            assert owner._retirement_durability is None

    try:
        owner.close()
    except BaseException as error:
        assert close_error in leaves(error)
    else:
        raise AssertionError("ordinary close hid the actual close failure")
    for raw in opened_readers:
        try:
            raw.in_transaction
        except sqlite3.ProgrammingError:
            pass
        else:
            raise AssertionError("actual read-only SQLite FD was not retired")
    writer = owner._writer
    assert writer is not None and writer._conn is not None
    assert writer._lock.held
    os.fstat(writer._lock._fd)  # Actual retained original exclusion, not a READY flag.
    print(sys.argv[1], flush=True)

try:
    run()
except BaseException:
    traceback.print_exc()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(1)
else:
    # The failed original writer is intentional HOLD debt. Kernel exit retires
    # it without another SQLite close/checkpoint or diagnostic record mutation.
    os._exit(0)
"""


@pytest.mark.parametrize("lane", ["reader", "market", "market_direct"])
def test_actual_late_close_eio_retains_stopped_writer_without_more_mutation(
    data_dir: Path, lane: str
) -> None:
    compile(_STORAGE_CHILD, "owner-retirement-storage-child", "exec")
    result = subprocess.run(
        [sys.executable, "-c", _STORAGE_CHILD, lane, str(data_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=_WAIT_S,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == lane
