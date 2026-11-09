"""Real SQLite/Writer outcomes; no cached prefix or caller bool supplies health."""

import asyncio
import sqlite3
import sys
import threading
from collections.abc import Iterator
from contextlib import closing, contextmanager
from inspect import CO_ASYNC_GENERATOR, CO_COROUTINE, CO_GENERATOR
from pathlib import Path
from types import CodeType, FunctionType
from typing import cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.marketdata.support import run_async
from trader.store import connection as connection_module
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.connection import WriterConnection
from trader.store.errors import StoreError
from trader.store.migrate import observe_schema, schema_digest
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError, WriterThread
from trader_domain.clock import SystemClock

WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
CONTEXT = AuditContext("SYSTEM", "test.native.store.health")
_store_health_donor_calls: list[str] = []


def _producer_donor(_owner: object, *_args: object, **_kwargs: object) -> object:
    _store_health_donor_calls.append("donor")
    return None


def _generator_donor(_owner: object, *_args: object, **_kwargs: object) -> Iterator[None]:
    _store_health_donor_calls.append("donor")
    yield None


def _wrapper_donor(marker: object) -> FunctionType:
    def donated(_owner: object, *_args: object, **_kwargs: object) -> object:
        assert marker is not None  # Preserve the real contextmanager wrapper's one closure slot.
        _store_health_donor_calls.append("donor")
        return None

    return cast("FunctionType", donated)


@contextmanager
def _owner(directory: Path) -> Iterator[WriterThread]:
    owner = WriterThread(
        core_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), SystemClock()
    )
    try:
        yield owner
    finally:
        owner.close()


def _append(owner: WriterThread, action: str = "HEALTH_CONTROL") -> None:
    owner.call(lambda writer: AuditLog(writer, owner.clock).append(action, {}, CONTEXT))


def _damage_existing_cursor(owner: WriterThread) -> None:
    def damage(writer: WriterConnection) -> None:
        schema = schema_digest(writer)
        head = AuditLog(writer, owner.clock).append("REAL_CURSOR_PREDECESSOR", {}, CONTEXT)
        writer.execute("PRAGMA ignore_check_constraints=ON")
        try:
            writer.execute(
                "INSERT INTO event_cursor(consumer,last_seq,revision,ts_utc_ns,audit_seq) "
                "VALUES(?, -1, 1, ?, ?)",
                ("s1-existing-table-control", owner.clock.now_utc_ns(), head.sequence),
            )
        finally:
            writer.execute("PRAGMA ignore_check_constraints=OFF")
        assert writer.query("PRAGMA quick_check") == [("CHECK constraint failed in event_cursor",)]
        assert writer.query("PRAGMA foreign_key_check") == []
        assert schema_digest(writer) == schema
        # Original migration/schema and audit validators accept this exact image.
        assert observe_schema(writer, owner.clock) is not None
        assert AuditLog(writer, owner.clock).verify() == head

    owner.call(damage)


def _repair_cursor(path: Path) -> None:
    # External DATA repair only after the original Store has released its file.
    with closing(sqlite3.connect(path, autocommit=True)) as connection:
        connection.execute(
            "UPDATE event_cursor SET last_seq=0 WHERE consumer='s1-existing-table-control'"
        )


def test_s1_refuses_a_real_existing_table_check_violation_before_migration(data_dir: Path) -> None:
    with _owner(data_dir) as owner:
        _damage_existing_cursor(owner)
    settings = core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    candidate = None
    try:
        with pytest.raises(StoreError, match="quick_check refused"):
            candidate = WriterThread(settings, SystemClock())
    finally:
        if candidate is not None:
            candidate.close()
    _repair_cursor(settings.path)
    with _owner(data_dir) as recovered:
        assert recovered.call(lambda writer: writer.query("PRAGMA quick_check")) == [("ok",)]


@pytest.mark.parametrize("completion", ["commit", "autocommit", "rollback"])
def test_only_the_original_completed_audit_insert_supplies_writability(
    data_dir: Path, completion: str
) -> None:
    with _owner(data_dir) as owner:
        assert owner.health_snapshot() == (True, None)
        owner._audit_prefix.invalidate()
        assert owner.health_snapshot() == (True, None)

        def write(writer: WriterConnection) -> None:
            audit = AuditLog(writer, owner.clock)
            if completion == "autocommit":
                audit.append_pending("AUTOCOMMIT", {}, CONTEXT)
            elif completion == "commit":
                audit.append("COMMIT", {}, CONTEXT)
            else:

                def rollback() -> None:
                    with writer.transaction():
                        audit.append_pending("ROLLBACK", {}, CONTEXT)
                        assert owner.health_snapshot() == (True, None)
                        raise RuntimeError("DATA rollback")

                with pytest.raises(RuntimeError, match="DATA rollback"):
                    rollback()
            assert audit.verify().sequence == (0 if completion == "rollback" else 1)

        owner.call(write)
        assert owner.health_snapshot() == (True, None if completion == "rollback" else True)


def test_pending_actual_insert_stays_unknown_while_the_real_writer_is_held(data_dir: Path) -> None:
    with _owner(data_dir) as owner:

        async def scenario() -> None:
            loop = asyncio.get_running_loop()
            entered, release = asyncio.Event(), threading.Event()

            def pending(writer: WriterConnection) -> None:
                with writer.transaction():
                    AuditLog(writer, owner.clock).append_pending("PENDING", {}, CONTEXT)
                    loop.call_soon_threadsafe(entered.set)
                    assert release.wait(WAIT)

            task = asyncio.create_task(owner.run(pending))
            try:
                await asyncio.wait_for(entered.wait(), WAIT)
                assert not task.done()
                assert owner.health_snapshot() == (True, None)
                assert not release.is_set()  # The getter did not wait behind this Writer.
            finally:
                release.set()
                await task
            assert owner.health_snapshot() == (True, True)

        run_async(scenario())


@pytest.mark.parametrize("failure", ["insert", "commit"])
def test_actual_audit_failure_requires_a_real_committed_audit_recovery(
    data_dir: Path, failure: str
) -> None:
    with _owner(data_dir) as owner:
        _append(owner)
        assert owner.health_snapshot() == (True, True)
        before = owner.call(lambda writer: AuditLog(writer, owner.clock).verify())

        def fail(writer: WriterConnection) -> None:
            if failure == "insert":
                writer.execute(
                    "CREATE TRIGGER health_insert_refusal BEFORE INSERT ON audit_log BEGIN "
                    "SELECT RAISE(ABORT,'actual audit insert refused'); END"
                )
                try:
                    with pytest.raises(sqlite3.IntegrityError, match="actual audit insert refused"):
                        AuditLog(writer, owner.clock).append("INSERT_FAILURE", {}, CONTEXT)
                finally:
                    writer.execute("DROP TRIGGER health_insert_refusal")
            else:

                def deferred() -> None:
                    with writer.transaction():
                        writer.execute("PRAGMA defer_foreign_keys=ON")
                        AuditLog(writer, owner.clock).append_pending("COMMIT_FAILURE", {}, CONTEXT)
                        writer.execute(
                            "INSERT INTO event_cursor(consumer,last_seq,revision,"
                            "ts_utc_ns,audit_seq) "
                            "VALUES('deferred-commit-control',0,1,0,999999999)"
                        )

                with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY constraint failed"):
                    deferred()
            assert not writer.transaction_active
            assert AuditLog(writer, owner.clock).verify() == before

        owner.call(fail)
        assert owner.health_snapshot() == (True, False)
        owner.call(lambda writer: writer.query("SELECT 1"))
        owner.call(lambda writer: writer.execute("PRAGMA user_version"))
        assert owner.health_snapshot() == (True, False)
        _append(owner, "ACTUAL_RECOVERY")
        assert owner.health_snapshot() == (True, True)


def test_model_and_constraint_refusals_do_not_claim_database_corruption(data_dir: Path) -> None:
    with _owner(data_dir) as owner:
        with pytest.raises(AuditIntegrityError, match="AUDIT_ACTION_REFUSED"):
            owner.call(lambda writer: AuditLog(writer, owner.clock).append("", {}, CONTEXT))
        assert owner.health_snapshot() == (True, None)
        with pytest.raises(sqlite3.IntegrityError, match="CHECK constraint failed"):
            owner.call(
                lambda writer: writer.execute(
                    "INSERT INTO event_cursor(consumer,last_seq,revision,ts_utc_ns,audit_seq) "
                    "VALUES('invalid-constraint',-1,1,0,999999999)"
                )
            )
        assert owner.health_snapshot() == (True, None)


def test_known_integrity_failure_cannot_clear_without_original_reopen(data_dir: Path) -> None:
    from trader.store.connection import _NATIVE_STORE_QUICK_CHECK  # noqa: PLC0415 -- New fixed operation, absent from the preserved original baseline.

    with _owner(data_dir) as owner:
        _damage_existing_cursor(owner)
        with pytest.raises(StoreError, match="quick_check refused"):
            owner.call(_NATIVE_STORE_QUICK_CHECK)
        assert owner.health_snapshot()[0] is False
        owner.call(
            lambda writer: writer.execute(
                "UPDATE event_cursor SET last_seq=0 WHERE consumer='s1-existing-table-control'"
            )
        )
        _append(owner, "APPEND_DOES_NOT_REPAIR_INTEGRITY")
        assert owner.health_snapshot()[0] is False
    runtime = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        runtime.open_writer(
            core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            wait_for_dead_holder=True,
        )
        snapshot = runtime.health_snapshot()
        assert snapshot is not None
        assert snapshot[2] == (True, True)  # Real reopen/S1/verify/startup audited COMMIT.
    finally:
        runtime.close()


def test_abort_callback_with_a_row_error_never_claims_native_chain_corruption(
    data_dir: Path,
) -> None:
    with _owner(data_dir) as owner:
        _append(owner)

        def refused(writer: WriterConnection) -> None:
            original = AuditIntegrityError("AUDIT_ROW_CHANGED")
            calls = 0

            def abort() -> None:
                nonlocal calls
                calls += 1
                if calls == 2:  # The original row check's own abort call, inside the hook.
                    raise original

            with pytest.raises(AuditIntegrityError) as caught:
                AuditLog(writer, owner.clock, abort_check=abort).verify()
            assert caught.value is original
            assert calls == 2

        owner.call(refused)
        assert owner.health_snapshot() == (True, True)


def test_actual_owned_chain_failure_requires_real_repair_and_reopen(data_dir: Path) -> None:
    with _owner(data_dir) as owner:
        _append(owner, "ORIGINAL")
        path = owner.settings.path
        with closing(sqlite3.connect(path, autocommit=True)) as foreign:
            trigger = foreign.execute(
                "SELECT sql FROM sqlite_schema WHERE type='trigger' AND name='audit_log_no_update'"
            ).fetchone()
            assert trigger is not None
            assert type(trigger[0]) is str
            foreign.execute("DROP TRIGGER audit_log_no_update")
            foreign.execute("UPDATE audit_log SET action='tampered' WHERE seq=1")
            foreign.execute(trigger[0])  # Restore the exact original schema, not a relaxed guard.
        with pytest.raises(AuditIntegrityError, match="AUDIT_ROW_CHANGED"):
            owner.call(lambda writer: AuditLog(writer, owner.clock).verify_new())
        assert owner.health_snapshot() == (True, False)
        _append(owner, "APPEND_IS_NOT_CHAIN_REPAIR")
        assert owner.health_snapshot() == (True, False)
        with closing(sqlite3.connect(path, autocommit=True)) as foreign:
            foreign.execute("DROP TRIGGER audit_log_no_update")
            foreign.execute("UPDATE audit_log SET action='ORIGINAL' WHERE seq=1")
            foreign.execute(trigger[0])
    runtime = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        runtime.open_writer(
            core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            wait_for_dead_holder=True,
        )
        snapshot = runtime.health_snapshot()
        assert snapshot is not None
        assert snapshot[2] == (True, True)
    finally:
        runtime.close()


def test_closed_writer_withdraws_its_observations(data_dir: Path) -> None:
    with _owner(data_dir) as owner:
        _append(owner)
        assert owner.health_snapshot() == (True, True)
    assert owner.health_snapshot() == (None, None)


@pytest.mark.parametrize(
    "node",
    [
        "quick_check",
        "append",
        "receiver",
        "native_error",
        "chain_error",
        "transaction_body",
        "transaction_wrapper",
    ],
)
def test_changed_producer_or_observer_code_never_becomes_a_health_source(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch, node: str
) -> None:
    with _owner(data_dir) as owner:
        _append(owner)
        before = owner.call(lambda writer: AuditLog(writer, owner.clock).verify())
        target = cast(
            "FunctionType",
            {
                "quick_check": connection_module._NATIVE_STORE_QUICK_CHECK,
                "append": connection_module._NATIVE_STORE_APPEND_AUDIT,
                "receiver": connection_module._NATIVE_STORE_HEALTH_CONNECTION,
                "native_error": connection_module._NATIVE_STORE_HEALTH_ERROR,
                "chain_error": connection_module._NATIVE_STORE_CHAIN_FAILURE,
                "transaction_body": connection_module._NATIVE_STORE_TRANSACTION_BODY,
                "transaction_wrapper": connection_module._NATIVE_STORE_TRANSACTION_WRAPPER,
            }[node],
        )
        calls: list[str] = []
        donor = (
            _generator_donor
            if node == "transaction_body"
            else _wrapper_donor(object())
            if node == "transaction_wrapper"
            else _producer_donor
        )
        assert len(target.__code__.co_freevars) == len(donor.__code__.co_freevars)
        kind_mask = CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR
        assert target.__code__.co_flags & kind_mask == donor.__code__.co_flags & kind_mask
        with monkeypatch.context() as patch:
            patch.setitem(target.__globals__, "_store_health_donor_calls", calls)
            patch.setattr(target, "__code__", donor.__code__)
            assert owner.health_snapshot() == (None, None)
            with pytest.raises(WriterClosedError, match="ORIGINAL_DEFINITION_REQUIRED"):
                _append(owner, "NEVER_DONATED")
            if node == "quick_check":
                unopened = data_dir / "new-lifetime"
                unopened.mkdir(mode=0o700)
                candidate = None
                try:
                    with pytest.raises(WriterClosedError, match="ORIGINAL_DEFINITION_REQUIRED"):
                        candidate = WriterThread(
                            core_database_settings(
                                unopened, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                            ),
                            owner.clock,
                        )
                finally:
                    if candidate is not None:
                        candidate.close()
            assert calls == []
        assert owner.health_snapshot() == (True, True)
        assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == before
        _append(owner, "GENUINE_AFTER_RESTORATION")
        assert owner.health_snapshot() == (True, True)
        assert calls == []
        if node == "quick_check":
            with _owner(data_dir / "new-lifetime") as healthy:
                assert healthy.health_snapshot() == (True, None)


def test_actual_begin_failure_is_observed_before_an_inner_caller_consumes_it(
    data_dir: Path,
) -> None:
    with _owner(data_dir) as owner:
        code = connection_module._NATIVE_STORE_HEALTH_ERROR.__code__
        monitor = sys.monitoring
        tools = tuple(monitor.get_tool(index) for index in range(6))
        tool = next(index for index, name in enumerate(tools) if name is None)
        observed: list[sqlite3.Error] = []

        def entered(actual: CodeType, _offset: int) -> None:
            assert actual is code
            frame = sys._getframe(1)
            assert frame.f_code is code
            error = frame.f_locals.get("error")  # One exact named native argument; no locals copy.
            assert isinstance(error, sqlite3.Error)
            observed.append(error)

        monitor.use_tool_id(tool, "native-begin-error-boundary")
        try:
            assert monitor.get_events(tool) == 0
            assert monitor.register_callback(tool, monitor.events.PY_START, entered) is None
            monitor.set_local_events(tool, code, monitor.events.PY_START)
            with closing(sqlite3.connect(owner.settings.path, autocommit=True)) as foreign:
                foreign.execute("BEGIN IMMEDIATE")
                try:

                    def consume(writer: WriterConnection) -> None:
                        with (
                            pytest.raises(
                                sqlite3.OperationalError, match="database is locked"
                            ) as caught,
                            writer.transaction(),
                        ):
                            pytest.fail("the actual foreign write lock must refuse BEGIN")
                        assert caught.value.sqlite_errorcode & 0xFF == sqlite3.SQLITE_BUSY
                        assert observed == [caught.value]

                    owner.call(consume)
                finally:
                    foreign.execute("ROLLBACK")
        finally:
            monitor.set_local_events(tool, code, 0)
            monitor.register_callback(tool, monitor.events.PY_START, None)
            monitor.free_tool_id(tool)
            assert tuple(monitor.get_tool(index) for index in range(6)) == tools
        # BUSY is an actual observed native refusal, not evidence of corruption.
        assert owner.health_snapshot() == (True, None)
        _append(owner)
        assert owner.health_snapshot() == (True, True)


@pytest.mark.parametrize("operation", ["_NATIVE_STORE_QUERY", "_NATIVE_STORE_EXECUTE"])
def test_native_sql_alias_must_match_its_defining_role_before_lookup_or_effect(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    with _owner(data_dir) as owner:
        _append(owner)
        before = owner.call(lambda writer: AuditLog(writer, owner.clock).verify())
        calls: list[str] = []
        with monkeypatch.context() as patch:
            patch.setitem(_producer_donor.__globals__, "_store_health_donor_calls", calls)
            patch.setattr(connection_module, operation, _producer_donor)
            assert owner.health_snapshot() == (None, None)
            with pytest.raises(StoreError, match="native health connection changed"):
                _append(owner, "NO_DONATED_SQL")
            unopened = data_dir / "alias-lifetime"
            unopened.mkdir(mode=0o700)
            candidate = None
            try:
                with pytest.raises(StoreError, match="native health connection changed"):
                    candidate = WriterThread(
                        core_database_settings(
                            unopened, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                        ),
                        owner.clock,
                    )
            finally:
                if candidate is not None:
                    candidate.close()
            assert calls == []
        assert owner.health_snapshot() == (True, True)
        assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == before
        _append(owner, "REAL_SQL_AFTER_RESTORATION")
        assert calls == []
        with _owner(data_dir / "alias-lifetime") as restored:
            assert restored.health_snapshot() == (True, None)
