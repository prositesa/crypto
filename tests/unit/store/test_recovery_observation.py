"""UNRUN original Core recovery metadata controls; no STATE/S11 authority.

The opaque association is an actual original audit row, not a fabricated STATE
publication. Queued freshness uses ExecutionStoreRuntime.configuration_generation
and its real config INSERT fixture. The service's actual STATE association is a
separate binding. Native SQLite subclasses delegate SQL/progress first and report
controlled driver/VFS-like failures; no fake Writer or permission grant is used.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING, cast
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[3]
if __name__ == "__main__":
    sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: E402
from tests.unit.store.support import local_disk_mounts  # noqa: E402
from tests.unit.store.test_configuration_generation import INSERT, _row  # noqa: E402
from trader.store import StatementRefusedError, Store, StoreError, WriterLockHeldError  # noqa: E402
from trader.store.audit_db import AuditContext, AuditLog  # noqa: E402
from trader.store.migrate import migrate  # noqa: E402
from trader.store.repos.recovery_observation import publish_recovery_observation  # noqa: E402
from trader.store.runtime import ExecutionStoreRuntime  # noqa: E402
from trader.store.settings import DatabaseSettings, core_database_settings  # noqa: E402
from trader.store.snapshots import (  # noqa: E402
    DurabilityFailure,
    SnapshotBudget,
    SnapshotCancelledError,
    SnapshotDeadlineError,
)
from trader.store.writer_lock import WriterLock  # noqa: E402
from trader.store.writer_thread import WriterThread  # noqa: E402
from trader.sys.power.power_start import PowerStartEvidence, PowerUnknown  # noqa: E402
from trader.sys.power.recovery_record import RecoveryObservation  # noqa: E402
from trader.sys.power.restart import RESTART_UNKNOWN  # noqa: E402
from trader_domain.clock import NS_PER_MS, ManualClock  # noqa: E402

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from concurrent.futures import Future
    from sqlite3 import _Parameters

    from _typeshed import ReadableBuffer

    from trader.store.connection import ReaderConnection, WriterConnection
    from trader.store.runtime import ConfigurationGeneration

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
CONTEXT = AuditContext("Core", "test.recovery.metadata.source")


def _budget(clock: ManualClock) -> SnapshotBudget:
    return SnapshotBudget(
        clock, clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS, threading.Event()
    )


def _leaves(error: BaseException) -> list[BaseException]:
    if isinstance(error, BaseExceptionGroup):
        return [leaf for group in error.exceptions for leaf in _leaves(group)]
    return [error]


class NativeProbe(sqlite3.Connection):
    """Actual SQLite driver with delegated boundaries and retained-failure observation."""

    after_sql: Callable[[str], None] | None = None
    retirement_error: BaseException | None = None
    storage: sqlite3.Error | None = None
    budget: SnapshotBudget | None = None
    fault_mode = ""
    failed = False
    retired_error_reported = False

    def execute(self, sql: str, parameters: _Parameters = (), /) -> sqlite3.Cursor:
        if self.failed:
            self.violations.append(sql)
            raise AssertionError("application SQL after reported SQLite storage failure")
        if self.fault_mode == "progress_ioerr" and sql.startswith("INSERT INTO audit_log"):
            assert self.budget is not None
            assert self.storage is not None
            self.set_trace_callback(
                lambda statement: (
                    self.budget.cancellation.set()
                    if statement.startswith("WITH RECURSIVE") and self.budget is not None
                    else None
                )
            )
            with pytest.raises(sqlite3.Error) as interrupted:
                super().execute(
                    "WITH RECURSIVE x(n) AS (VALUES(1) UNION ALL "
                    "SELECT n+1 FROM x WHERE n<100000) SELECT sum(n) FROM x"
                ).fetchall()
            assert interrupted.value.sqlite_errorcode & 0xFF == sqlite3.SQLITE_INTERRUPT
            self.failed = True
            raise self.storage from interrupted.value
        try:
            cursor = super().execute(sql, parameters)
        except sqlite3.Error as error:
            if self.fault_mode == "engine_full":
                assert error.sqlite_errorcode & 0xFF == sqlite3.SQLITE_FULL  # noqa: PT017 -- This is the actual driver failure seam.
                self.storage = error
                self.failed = True
            raise
        hit = (self.fault_mode == "audit_ioerr" and sql.startswith("INSERT INTO audit_log")) or (
            self.fault_mode == "commit_full" and sql == "COMMIT"
        )
        if hit:
            cursor.close()
            assert self.storage is not None
            self.failed = True
            raise self.storage
        callback = self.after_sql
        if callback is not None:
            callback(sql)
        return cursor

    def set_progress_handler(self, handler: Callable[[], int | None] | None, count: int) -> None:
        super().set_progress_handler(handler, count)
        if (
            handler is None
            and self.retirement_error is not None
            and not self.retired_error_reported
        ):
            self.retired_error_reported = True
            raise self.retirement_error

    def close(self) -> None:
        if self.failed:
            self.violations.append("SQLite close/checkpoint")
            raise AssertionError("SQLite close/checkpoint after reported storage failure")
        self.close_calls += 1
        super().close()

    def __init__(self, *args: object, **kwargs: object) -> None:
        initializer = cast("Callable[..., None]", super().__init__)
        initializer(*args, **kwargs)
        self.violations: list[str] = []
        self.close_calls = 0


@pytest.fixture
def runtime(core_settings: DatabaseSettings, clock: ManualClock) -> Iterator[ExecutionStoreRuntime]:
    original_connect = cast("Callable[..., sqlite3.Connection]", sqlite3.connect)

    def connect(*args: object, **kwargs: object) -> sqlite3.Connection:
        assert "factory" not in kwargs
        return original_connect(*args, **kwargs, factory=NativeProbe)

    with (
        patch("sqlite3.connect", new=connect),
        patch(
            "trader.store.store.SystemMounts",
            new=lambda: local_disk_mounts(core_settings.path.parent),
        ),
    ):
        value = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        try:
            value.open_writer(core_settings, wait_for_dead_holder=True)
            yield value
        finally:
            value.close()


def _association(runtime: ExecutionStoreRuntime) -> str:
    return runtime.startup_call(
        lambda _owner, writer: (
            AuditLog(writer, runtime.clock)
            .append("RECOVERY_COMPONENT_SOURCE", {"unit": "metadata"}, CONTEXT)
            .row_hash
        )
    )


def _observation(association: str, *, unknown: bool = False) -> RecoveryObservation:
    return RecoveryObservation(
        recovery_id="component-observation",
        publication_id=association,
        power=(
            PowerStartEvidence(
                restart=RESTART_UNKNOWN,
                crashes_in_hour=None,
                unknown=(PowerUnknown.CRASH_LOG_FILE_REFUSED,),
            )
            if unknown
            else None
        ),
    )


def _counts(writer: WriterConnection | ReaderConnection) -> tuple[object, object]:
    return (
        writer.query("SELECT count(*) FROM audit_log")[0][0],
        writer.query("SELECT count(*) FROM event_outbox")[0][0],
    )


def _generation(runtime: ExecutionStoreRuntime) -> ConfigurationGeneration:
    return runtime.startup_call(lambda _owner, writer: runtime.configuration_generation(writer))


def _fresh_generation(
    runtime: ExecutionStoreRuntime, writer: WriterConnection, expected: ConfigurationGeneration
) -> None:
    assert not writer.transaction_active
    assert runtime.configuration_generation(writer) == expected


def _verify_cold_core(
    runtime: ExecutionStoreRuntime,
    check: Callable[[WriterThread, WriterConnection], None],
) -> None:
    settings, clock = runtime.outbox.owner.settings, runtime.clock
    runtime.close()
    kernel = WriterLock(settings.path, clock)
    kernel.acquire(create_database=False)
    try:
        assert kernel.verify_still_held()
    finally:
        kernel.release()
    reopened = WriterThread(
        settings,
        clock,
        store_factory=lambda: Store(clock, mounts=local_disk_mounts(settings.path.parent)),
    )
    try:
        reopened.call(
            lambda writer: check(reopened, writer), wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
    finally:
        reopened.close()


@pytest.mark.parametrize("unknown", [False, True], ids=("unread", "explicit-unknown"))
def test_actual_original_audit_outbox_share_one_full_with_opaque_source_association(
    runtime: ExecutionStoreRuntime, unknown: bool
) -> None:
    association = _association(runtime)
    generation = _generation(runtime)
    before = runtime.startup_call(lambda _owner, writer: _counts(writer))
    trace: list[str] = []
    order: list[str] = []
    value = _observation(association, unknown=unknown)
    budget = _budget(cast("ManualClock", runtime.clock))

    def publish(_owner: WriterThread, writer: WriterConnection) -> str:
        native = writer._connection()

        def traced(sql: str) -> None:
            trace.append(sql)
            order.append(sql)

        native.set_trace_callback(traced)

        def fresh() -> None:
            assert not native.in_transaction
            assert runtime.configuration_generation(writer) == generation
            order.append("ACTUAL_GENERATION_CHECKED")

        try:
            return publish_recovery_observation(
                writer, runtime.clock, value, check=budget.check, before_write=fresh
            )
        finally:
            native.set_trace_callback(None)

    event_id = runtime.startup_call(publish)
    assert order.index("ACTUAL_GENERATION_CHECKED") < order.index("BEGIN IMMEDIATE")
    assert trace.count("BEGIN IMMEDIATE") == 1
    assert trace.count("COMMIT") == 1
    assert "ROLLBACK" not in trace
    expected: dict[str, object] = {
        "v": 1,
        "recovery_id": "component-observation",
        "publication_id": association,
        "power": (
            {
                "restart": {"boot_class": None, "window": None},
                "crashes_in_hour": None,
                "unknown": ["CRASH_LOG_FILE_REFUSED"],
            }
            if unknown
            else None
        ),
        "outage": None,
    }

    def verify(_owner: WriterThread, writer: WriterConnection) -> None:
        audit = AuditLog(writer, runtime.clock).verify()
        row = writer.query(
            "SELECT e.kind,e.book,e.payload_json,e.payload_hash,e.audit_seq,a.action,"
            "a.payload_json,a.payload_hash FROM event_outbox e "
            "JOIN audit_log a ON a.seq=e.audit_seq "
            "WHERE e.event_id=?",
            (event_id,),
        )
        assert len(row) == 1
        kind, book, payload, digest, seq, action, audit_payload, audit_digest = row[0]
        assert kind == action == "RECOVERY_OBSERVATION"
        assert book == "PAPER"
        assert type(payload) is str
        assert payload == audit_payload
        assert json.loads(payload) == expected
        assert digest == audit_digest == hashlib.sha256(payload.encode("ascii")).hexdigest()
        assert seq == audit.sequence
        after = _counts(writer)
        assert after == (cast("int", before[0]) + 1, cast("int", before[1]) + 1)
        assert writer.query("PRAGMA quick_check") == [("ok",)]
        assert writer.query("PRAGMA synchronous") == [(2,)]

    runtime.startup_call(verify)
    _verify_cold_core(runtime, verify)


@pytest.mark.parametrize("stop", ["cancel", "deadline"])
def test_real_cancel_after_outbox_before_commit_uses_original_rollback_without_poison(
    runtime: ExecutionStoreRuntime, stop: str
) -> None:
    association = _association(runtime)
    generation = _generation(runtime)
    before = runtime.startup_call(lambda _owner, writer: _counts(writer))
    budget = _budget(cast("ManualClock", runtime.clock))
    trace: list[str] = []

    def publish(_owner: WriterThread, writer: WriterConnection) -> None:
        native = cast("NativeProbe", writer._connection())
        native.set_trace_callback(trace.append)

        def after(sql: str) -> None:
            if sql.startswith("INSERT INTO event_outbox"):
                if stop == "cancel":
                    budget.cancellation.set()
                else:
                    cast("ManualClock", runtime.clock).advance_ns(
                        budget.deadline_ns - runtime.clock.monotonic_ns()
                    )

        native.after_sql = after
        try:
            publish_recovery_observation(
                writer,
                runtime.clock,
                _observation(association),
                check=budget.check,
                before_write=lambda: _fresh_generation(runtime, writer, generation),
            )
        finally:
            native.after_sql = None
            native.set_trace_callback(None)

    expected = SnapshotCancelledError if stop == "cancel" else SnapshotDeadlineError
    with pytest.raises(expected):
        runtime.startup_call(publish)
    assert "BEGIN IMMEDIATE" in trace
    assert "ROLLBACK" in trace
    assert "COMMIT" not in trace
    assert runtime.startup_call(lambda _owner, writer: _counts(writer)) == before
    assert runtime.startup_call(lambda _owner, writer: not writer._owned_durability.failed)
    assert runtime.startup_call(lambda _owner, writer: writer.query("SELECT 1")) == [(1,)]


def test_actual_configuration_change_while_publication_queued_refuses_before_begin(  # noqa: PLR0915 -- One actual queue/source-generation/refusal chronology.
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    association = _association(runtime)
    captured = _generation(runtime)
    before = runtime.startup_call(lambda _owner, writer: _counts(writer))
    entered, release, queued = threading.Event(), threading.Event(), threading.Event()
    actual: list[ConfigurationGeneration] = []
    trace: list[str] = []
    changed = RuntimeError("actual configuration generation changed")
    owner = runtime.outbox.owner
    submit = owner._executor.submit

    def blocked(_owner: WriterThread, writer: WriterConnection) -> None:
        entered.set()
        assert release.wait(WAIT_S)
        writer.execute(INSERT, _row(1))

    def observed_submit[T](
        operation: Callable[..., T], *args: object, **kwargs: object
    ) -> Future[T]:
        future = submit(operation, *args, **kwargs)
        queued.set()  # The actual original executor has accepted this job behind blocked().
        return future

    def publish(_owner: WriterThread, writer: WriterConnection) -> str:
        native = writer._connection()
        native.set_trace_callback(trace.append)

        def fresh() -> None:
            current = runtime.configuration_generation(writer)
            actual.append(current)
            if current != captured:
                raise changed

        try:
            return publish_recovery_observation(
                writer,
                runtime.clock,
                _observation(association),
                check=_budget(cast("ManualClock", runtime.clock)).check,
                before_write=fresh,
            )
        finally:
            native.set_trace_callback(None)

    with ThreadPoolExecutor(max_workers=2) as callers:
        blocker = callers.submit(runtime.startup_call, blocked)
        try:
            assert entered.wait(WAIT_S)
            monkeypatch.setattr(owner._executor, "submit", observed_submit)
            publication = callers.submit(runtime.startup_call, publish)
            assert queued.wait(WAIT_S)
            release.set()
            blocker.result(timeout=WAIT_S)
            with pytest.raises(RuntimeError) as caught:
                publication.result(timeout=WAIT_S)
            assert caught.value is changed
        finally:
            release.set()
            blocker.result(timeout=WAIT_S)
    assert actual
    assert actual[0] != captured
    assert actual[0].config_epoch == captured.config_epoch + 1
    assert "BEGIN IMMEDIATE" not in trace
    assert "ROLLBACK" not in trace
    assert "COMMIT" not in trace
    assert runtime.startup_call(lambda _owner, writer: _counts(writer)) == before


@pytest.mark.parametrize("mode", ["expired-after-commit", "retire-error"])
def test_real_completed_commit_keeps_id_on_expiry_or_independent_progress_retirement_error(
    runtime: ExecutionStoreRuntime, mode: str
) -> None:
    association = _association(runtime)
    generation = _generation(runtime)
    budget = _budget(cast("ManualClock", runtime.clock))
    cleanup = RuntimeError("actual native progress retirement reported failure")
    trace: list[str] = []

    def publish(_owner: WriterThread, writer: WriterConnection) -> str:
        native = cast("NativeProbe", writer._connection())
        native.set_trace_callback(trace.append)

        def after(sql: str) -> None:
            if sql == "COMMIT" and mode == "expired-after-commit":
                cast("ManualClock", runtime.clock).advance_ns(
                    budget.deadline_ns - runtime.clock.monotonic_ns()
                )

        native.after_sql = after
        native.retirement_error = cleanup if mode == "retire-error" else None
        try:
            return publish_recovery_observation(
                writer,
                runtime.clock,
                _observation(association),
                check=budget.check,
                before_write=lambda: _fresh_generation(runtime, writer, generation),
            )
        finally:
            native.after_sql = None
            native.retirement_error = None
            native.set_trace_callback(None)

    if mode == "retire-error":
        with pytest.raises(RuntimeError) as caught:
            runtime.startup_call(publish)
        assert caught.value is cleanup
        result = runtime.startup_call(
            lambda _owner, writer: writer.query(
                "SELECT event_id FROM event_outbox WHERE kind='RECOVERY_OBSERVATION'"
            )
        )
        assert len(result) == 1
        event_id = result[0][0]
        assert "recovery metadata FULL completed: " + str(event_id) in cleanup.__notes__
    else:
        event_id = runtime.startup_call(publish)
        with pytest.raises(SnapshotDeadlineError):
            budget.check()
    assert trace.count("COMMIT") == 1
    assert "ROLLBACK" not in trace
    assert runtime.startup_call(
        lambda _owner, writer: writer.query(
            "SELECT e.audit_seq,a.seq FROM event_outbox e JOIN audit_log a ON a.seq=e.audit_seq "
            "WHERE e.event_id=?",
            (event_id,),
        )
    )
    runtime.startup_call(lambda _owner, writer: AuditLog(writer, runtime.clock).verify())


def test_core_metadata_keeps_original_sql_denials_and_refuses_nested_transaction(
    core_settings: DatabaseSettings, clock: ManualClock
) -> None:
    signal, budget = DurabilityFailure(), _budget(clock)
    with Store(clock, mounts=local_disk_mounts(core_settings.path.parent)) as store:
        writer = store.open_writer(core_settings)
        migrate(writer, clock)
        with writer.core_recovery_metadata(budget.check, durability=signal):
            with pytest.raises(StatementRefusedError):
                writer.execute(
                    "ATTACH DATABASE ? AS forbidden",
                    (str(core_settings.path.parent / "other.db"),),
                )
            with pytest.raises(StatementRefusedError):
                writer.execute("PRAGMA synchronous=OFF")
            assert writer.query("PRAGMA synchronous") == [(2,)]
        with writer.transaction(), pytest.raises(StoreError):
            _core_entry(writer, budget, signal)
        assert not signal.failed


def _core_entry(
    writer: WriterConnection, budget: SnapshotBudget, signal: DurabilityFailure
) -> None:
    with writer.core_recovery_metadata(budget.check, durability=signal):
        budget.check()


@pytest.mark.parametrize("stop", ["cancel", "deadline"])
def test_direct_core_scope_retains_ordinary_rollback_and_unpoisoned_signal(
    core_settings: DatabaseSettings, clock: ManualClock, stop: str
) -> None:
    budget, signal = _budget(clock), DurabilityFailure()
    trace: list[str] = []
    with Store(clock, mounts=local_disk_mounts(core_settings.path.parent)) as store:
        writer = store.open_writer(core_settings)
        migrate(writer, clock)
        native = writer._connection()
        native.set_trace_callback(trace.append)
        expected = SnapshotCancelledError if stop == "cancel" else SnapshotDeadlineError

        def cancel_inside_transaction() -> None:
            with (
                writer.core_recovery_metadata(budget.check, durability=signal),
                writer.transaction(),
            ):
                AuditLog(writer, clock).append_pending("DIRECT_CORE_METADATA", {}, CONTEXT)
                if stop == "cancel":
                    budget.cancellation.set()
                else:
                    clock.advance_ns(budget.deadline_ns - clock.monotonic_ns())
                budget.check()

        with pytest.raises(expected):
            cancel_inside_transaction()
        native.set_trace_callback(None)
        assert "ROLLBACK" in trace
        assert "COMMIT" not in trace
        assert not signal.failed
        assert _counts(writer) == (0, 0)
        assert AuditLog(writer, clock).verify().sequence == 0


def test_core_scope_refuses_actual_foreign_thread_before_sql(
    core_settings: DatabaseSettings, clock: ManualClock
) -> None:
    signal, budget = DurabilityFailure(), _budget(clock)
    with Store(clock, mounts=local_disk_mounts(core_settings.path.parent)) as store:
        writer = store.open_writer(core_settings)
        migrate(writer, clock)
        trace: list[str] = []
        writer._connection().set_trace_callback(trace.append)

        def foreign() -> None:
            with writer.core_recovery_metadata(budget.check, durability=signal):
                raise AssertionError("foreign thread entered the original Core scope")

        with ThreadPoolExecutor(max_workers=1) as caller:
            future = caller.submit(foreign)
            with pytest.raises(StoreError):
                future.result(timeout=WAIT_S)
        assert not trace
        assert not signal.failed


def test_core_scope_refuses_actual_full_paper_database(
    core_settings: DatabaseSettings, clock: ManualClock
) -> None:
    settings = DatabaseSettings(
        path=core_settings.path.with_name("paper.db"),
        synchronous=core_settings.synchronous,
        busy_timeout_ms=core_settings.busy_timeout_ms,
        wal_autocheckpoint_pages=core_settings.wal_autocheckpoint_pages,
    )
    signal, budget = DurabilityFailure(), _budget(clock)
    with Store(clock, mounts=local_disk_mounts(settings.path.parent)) as store:
        writer = store.open_writer(settings)
        migrate(writer, clock)
        with pytest.raises(StoreError):
            _core_entry(writer, budget, signal)
        assert not signal.failed


@contextlib.contextmanager
def _failed_io_custody(native: NativeProbe) -> Iterator[None]:
    original_sync, original_write = os.fsync, os.write

    def sync(fd: int) -> None:
        if native.failed:
            native.violations.append("diagnostic/application fsync")
            raise AssertionError("fsync after the original driver reported storage failure")
        original_sync(fd)

    def write(fd: int, data: ReadableBuffer) -> int:
        if native.failed:
            native.violations.append("diagnostic/application write")
            raise AssertionError("write after the original driver reported storage failure")
        return original_write(fd, data)

    with patch("os.fsync", new=sync), patch("os.write", new=write):
        yield


def _failure_child(base: Path, mode: str) -> None:  # noqa: PLR0915 -- Original SQLite failure and retained custody chronology.
    state = base / "state"
    state.mkdir(mode=0o700)
    clock = ManualClock(1_794_443_400_123 * NS_PER_MS)
    settings = core_database_settings(state)
    original_connect = cast("Callable[..., sqlite3.Connection]", sqlite3.connect)

    def connect(*args: object, **kwargs: object) -> sqlite3.Connection:
        return original_connect(*args, **kwargs, factory=NativeProbe)

    with patch("sqlite3.connect", new=connect):
        store = Store(clock, mounts=local_disk_mounts(state))
        writer = store.open_writer(settings)
    migrate(writer, clock)
    association = AuditLog(writer, clock).append("RECOVERY_COMPONENT_SOURCE", {}, CONTEXT).row_hash
    native = cast("NativeProbe", writer._connection())
    budget = _budget(clock)
    storage = sqlite3.OperationalError("original native driver reported storage failure")
    storage.sqlite_errorcode = (
        sqlite3.SQLITE_FULL if mode == "commit_full" else sqlite3.SQLITE_IOERR
    )
    cleanup = RuntimeError("independent actual progress retirement failure")
    value = _observation(association)
    if mode == "engine_full":
        pages = writer.query("PRAGMA page_count")[0][0]
        page_size = writer.query("PRAGMA page_size")[0][0]
        assert type(pages) is int
        assert type(page_size) is int
        assert writer.query(f"PRAGMA max_page_count={pages}") == [(pages,)]
        # A single real row exceeds the observed complete database page capacity.
        # This drives SQLite's own SQLITE_FULL; it is not a timer/loop-size guess.
        value = RecoveryObservation(recovery_id="x" * (pages * page_size + 1), power=None)
    native.storage = None if mode == "engine_full" else storage
    native.budget, native.fault_mode = budget, mode
    if mode == "progress_ioerr":
        native.retirement_error = cleanup
    trace: list[str] = []
    native.set_trace_callback(trace.append)

    def source_still_current() -> None:
        assert AuditLog(writer, clock).head().row_hash == association

    with _failed_io_custody(native):
        with pytest.raises((sqlite3.Error, BaseExceptionGroup)) as caught:
            publish_recovery_observation(
                writer,
                clock,
                value,
                check=budget.check,
                before_write=source_still_current,
            )
        reported = native.storage
        assert reported is not None
        assert reported in _leaves(caught.value)
        if mode == "progress_ioerr":
            assert cleanup in _leaves(caught.value)
            assert any(isinstance(item, SnapshotCancelledError) for item in _leaves(caught.value))
        assert writer._owned_durability.failed
        assert writer._retirement_signal is not None
        assert writer._retirement_signal.failed
        assert writer._conn is native
        assert not native.violations
        # SQLite may intrinsically roll back SQLITE_FULL inside the failing call.
        # NativeProbe forbids every *later application* SQL/ROLLBACK instead.
        with pytest.raises(StoreError):
            writer.query("SELECT 1")
        probe = WriterLock(settings.path, clock)
        with pytest.raises(WriterLockHeldError):
            probe.acquire(create_database=False)
        with pytest.raises(BaseExceptionGroup) as closed:
            writer.close()
        assert reported in _leaves(closed.value)
        with pytest.raises(BaseExceptionGroup) as stored:
            store.close()
        assert reported in _leaves(stored.value)
        assert native.close_calls == 0
        assert not native.violations
        assert writer._conn is native
        assert writer._lock.held
        assert writer._lock._fd is not None
        os.fstat(writer._lock._fd)
    sys.stdout.write(mode + "\n")
    sys.stdout.flush()


@pytest.mark.skipif(
    sys.platform != "linux", reason="retained actual SQLite/kernel debt exits in child"
)
@pytest.mark.parametrize("mode", ["audit_ioerr", "commit_full", "progress_ioerr", "engine_full"])
def test_original_driver_failure_prevents_rollback_checkpoint_release_and_survives_scope(
    tmp_path: Path, mode: str
) -> None:
    compile(Path(__file__).read_bytes(), str(Path(__file__)), "exec", dont_inherit=True)
    result = subprocess.run(
        [sys.executable, "-I", str(Path(__file__).resolve()), str(tmp_path), mode],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=WAIT_S,
        start_new_session=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == mode
    clock = ManualClock(1_794_443_400_123 * NS_PER_MS)
    settings = core_database_settings(tmp_path / "state")
    with Store(clock, mounts=local_disk_mounts(settings.path.parent)) as store:
        writer = store.open_writer(settings, wait_for_dead_holder=True)
        AuditLog(writer, clock).verify()
        assert writer.query("PRAGMA quick_check") == [("ok",)]
        counts = writer.query(
            "SELECT (SELECT count(*) FROM audit_log WHERE action='RECOVERY_OBSERVATION'),"
            "(SELECT count(*) FROM event_outbox WHERE kind='RECOVERY_OBSERVATION')"
        )
        assert counts == ([(1, 1)] if mode == "commit_full" else [(0, 0)])


if __name__ == "__main__":
    try:
        _failure_child(Path(sys.argv[1]), sys.argv[2])
    except BaseException:  # noqa: BLE001 -- Preserve original failure without unsafe mutable cleanup.
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    else:
        os._exit(0)  # Kernel exit retires real HOLD debt without an application close/checkpoint.
