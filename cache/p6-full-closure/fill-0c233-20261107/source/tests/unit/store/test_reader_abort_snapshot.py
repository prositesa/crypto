"""Additional native SQLite snapshot API tests; no admin consumer tests are moved here."""

import sqlite3
from collections.abc import Callable
from typing import Any

import pytest

from tests.unit.store.test_reader import (
    REFUSED_STATEMENTS,
)
from tests.unit.store.test_reader import (
    writer_and_reader as writer_and_reader,  # noqa: PLC0414 - fixture registration
)
from trader.store import ReaderConnection, ReadOnlyViolationError, Store, WriterConnection

type Pair = tuple[Store, WriterConnection, ReaderConnection]


def test_snapshot_is_coherent_while_actual_writer_commits_and_then_sees_new_rows(
    writer_and_reader: Pair,
) -> None:
    store, writer, reader = writer_and_reader
    with store:
        before = writer.query("SELECT total_changes()")
        assert type(before[0][0]) is int
        with reader.snapshot(lambda: None):
            assert reader.query("SELECT count(*) FROM t") == [(2,)]
            writer.execute("INSERT INTO t(v) VALUES('new')")
            assert reader.query("SELECT count(*) FROM t") == [(2,)]
        assert reader.query("SELECT count(*) FROM t") == [(3,)]
        assert writer.query("SELECT total_changes()") == [(before[0][0] + 1,)]
        assert reader.query("PRAGMA query_only") == [(1,)]


@pytest.mark.parametrize("fault", ["entry", "body", "query-before", "query-after", "sql"])
def test_entry_body_query_and_sql_failures_reset_and_allow_fresh_snapshot(
    writer_and_reader: Pair, fault: str
) -> None:
    store, _, reader = writer_and_reader
    failure = ValueError("actual checker failure")
    calls = 0

    def check() -> None:
        nonlocal calls
        calls += 1
        if calls == {"entry": 1, "query-before": 2, "query-after": 3}.get(fault):
            raise failure

    with store:
        with (  # noqa: PT012 - branch injects the body fault inside the actual snapshot
            pytest.raises((ValueError, sqlite3.OperationalError)) as refused,
            reader.snapshot(check),
        ):
            if fault == "body":
                raise failure
            reader.query("SELECT * FROM absent" if fault == "sql" else "SELECT 1")
        if fault != "sql":
            assert refused.value is failure
        assert reader._abort is None
        with reader.snapshot(lambda: None):
            assert reader.query("SELECT count(*) FROM t") == [(2,)]


@pytest.mark.parametrize("error_type", [TimeoutError, ValueError])
def test_real_sqlite_progress_interrupt_preserves_callback_exception_and_recovers(
    writer_and_reader: Pair, error_type: type[Exception]
) -> None:
    store, _, reader = writer_and_reader
    failure = error_type("progress abort")
    calls = 0

    def check() -> None:
        nonlocal calls
        calls += 1
        if calls == 3:  # entry, pre-query, then actual SQLite progress callback
            raise failure

    with store:
        with pytest.raises(error_type) as refused, reader.snapshot(check):
            reader.query(
                "WITH RECURSIVE n(x) AS (VALUES(0) UNION ALL SELECT x+1 FROM n "
                "WHERE x<100000) SELECT sum(x) FROM n"
            )
        assert refused.value is failure
        assert calls == 3
        assert reader._abort is None
        assert reader._progress_error is None
        assert reader.query("SELECT 7") == [(7,)]


def test_nested_and_existing_transaction_are_refused_without_losing_outer_snapshot(
    writer_and_reader: Pair,
) -> None:
    store, _, reader = writer_and_reader
    with store:
        with reader.snapshot(lambda: None):
            with (
                pytest.raises(ValueError, match="READER_SNAPSHOT_NESTED"),
                reader.snapshot(lambda: None),
            ):
                pytest.fail("nested body must not run")
            assert reader.query("SELECT count(*) FROM t") == [(2,)]
        reader.query("BEGIN")
        try:
            with (
                pytest.raises(ValueError, match="READER_SNAPSHOT_NESTED"),
                reader.snapshot(lambda: None),
            ):
                pytest.fail("manual transaction must not be replaced")
        finally:
            reader.query("ROLLBACK")
        with reader.snapshot(lambda: None):
            assert reader.query("SELECT 1") == [(1,)]


@pytest.mark.parametrize("statement", REFUSED_STATEMENTS)
def test_snapshot_keeps_every_existing_readonly_denial(
    writer_and_reader: Pair, statement: str
) -> None:
    store, writer, reader = writer_and_reader
    with store:
        before = writer.query("SELECT total_changes()")
        with (
            reader.snapshot(lambda: None),
            pytest.raises((ReadOnlyViolationError, sqlite3.OperationalError)),
        ):
            reader.query(statement)
        assert writer.query("SELECT total_changes()") == before
        assert reader.query("SELECT count(*) FROM t") == [(2,)]


@pytest.mark.parametrize("stage", ["install", "remove"])
def test_progress_setup_and_cleanup_failure_still_reset_and_rollback(
    writer_and_reader: Pair, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    store, _, existing = writer_and_reader
    connect = sqlite3.connect

    class NativeConnection(sqlite3.Connection):
        failed = False

        def set_progress_handler(
            self, progress_handler: Callable[[], int | None] | None, n: int
        ) -> None:
            if not self.failed and (progress_handler is None) == (stage == "remove"):
                self.failed = True
                raise RuntimeError("native progress setup failure")
            super().set_progress_handler(progress_handler, n)

    def open_native(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        return connect(*args, **kwargs, factory=NativeConnection)

    monkeypatch.setattr(sqlite3, "connect", open_native)
    with store, ReaderConnection.open(existing.settings) as reader:
        with (
            pytest.raises(RuntimeError, match="native progress setup failure"),
            reader.snapshot(lambda: None),
        ):
            assert reader.query("SELECT 1") == [(1,)]
        assert reader._abort is None
        if stage == "remove":
            assert reader.closed
        else:
            assert not reader._connection().in_transaction
            with reader.snapshot(lambda: None):
                assert reader.query("SELECT count(*) FROM t") == [(2,)]
        with ReaderConnection.open(existing.settings) as replacement:
            assert replacement.query("SELECT count(*) FROM t") == [(2,)]


def test_native_refused_rollback_retires_handle_and_new_store_reader_is_healthy(
    writer_and_reader: Pair,
) -> None:
    from trader.store import StoreError, StoreRefusal  # noqa: PLC0415 - scoped fault assertions
    from trader.store.authorizer import read_only_authorizer  # noqa: PLC0415

    store, _, reader = writer_and_reader
    denied = 0

    def authorize(
        action: int,
        arg1: str | None,
        arg2: str | None,
        dbname: str | None,
        source: str | None,
    ) -> int:
        nonlocal denied
        if action == sqlite3.SQLITE_TRANSACTION and arg1 == "ROLLBACK":
            denied += 1
            return sqlite3.SQLITE_DENY
        return read_only_authorizer(action, arg1, arg2, dbname, source)

    with store:
        reader._connection().set_authorizer(authorize)
        try:
            with (
                pytest.raises(sqlite3.DatabaseError, match="not authorized") as rollback_refused,
                reader.snapshot(lambda: None),
            ):
                assert reader.query("SELECT count(*) FROM t") == [(2,)]
            assert getattr(rollback_refused.value, "sqlite_errorcode", None) == sqlite3.SQLITE_AUTH
            assert denied == 1
            assert reader.closed
            assert reader._abort is None
            assert reader._progress_error is None
            with pytest.raises(StoreError) as refused:
                reader.query("SELECT 1")
            assert refused.value.refusal is StoreRefusal.HANDLE_CLOSED
            with Store(store._clock) as fresh_store:
                fresh = fresh_store.open_reader(reader.settings)
                assert fresh.query("SELECT count(*) FROM t") == [(2,)]
                assert fresh.query("PRAGMA query_only") == [(1,)]
                with pytest.raises(ReadOnlyViolationError):
                    fresh.query("INSERT INTO t(v) VALUES('forbidden')")
                assert fresh.query("SELECT count(*) FROM t") == [(2,)]
        finally:
            reader.close()  # also safely retires the old-v1 causal failure handle
