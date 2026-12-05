"""Standalone metadata reads budget every FULL-validation and native SQL statement."""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.strategy import StrategyRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from trader.store.connection import Params, Row

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
_PHYSICAL_READ = (
    "WITH RECURSIVE metadata_full_prelude(n) AS "
    "(VALUES(1) UNION ALL SELECT n+1 FROM metadata_full_prelude WHERE n<1000000) "
    "SELECT sum(n) FROM metadata_full_prelude"
)


@contextmanager
def _trace_own_sql(writer: WriterConnection) -> Iterator[list[tuple[str, bool]]]:
    observed: list[tuple[str, bool]] = []
    connection = writer._connection()

    def trace(sql: str) -> None:
        observed.append((sql, writer._active_read_budget() is not None))

    connection.set_trace_callback(trace)
    try:
        yield observed
    finally:
        connection.set_trace_callback(None)


def _expire_inside_full_validation(
    writer: WriterConnection,
    clock: ManualClock,
    horizon: int,
    read_missing: Callable[[], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_mono = clock.monotonic_ns
    original_query = WriterConnection.query
    physical = False
    progress_checks = 0
    completed = False
    injected = False

    def at_progress() -> int:
        nonlocal progress_checks
        if physical:
            progress_checks += 1
            if progress_checks == 2:
                clock.advance_ns(horizon - original_mono())
        return original_mono()

    def prelude(self: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        nonlocal physical, completed, injected
        if self is writer and sql == "PRAGMA synchronous" and not injected:
            injected = True
            physical = True
            try:
                original_query(self, _PHYSICAL_READ)
                completed = True
            finally:
                physical = False
        return original_query(self, sql, params)

    assert writer._active_read_budget() is None
    with monkeypatch.context() as patch:
        patch.setattr(clock, "monotonic_ns", at_progress)
        patch.setattr(WriterConnection, "query", prelude)
        with (
            _trace_own_sql(writer) as observed,
            pytest.raises(TimeoutError, match="STRATEGY_ORIGINAL_DEADLINE_ENDED"),
        ):
            read_missing()
    assert injected
    assert progress_checks == 2  # Query entry, then the actual SQLite VM callback.
    assert not completed
    assert clock.monotonic_ns() == horizon
    assert observed
    assert all(budgeted for _, budgeted in observed)
    assert any("metadata_full_prelude" in sql for sql, _ in observed)


def test_standalone_metadata_full_validation_has_original_physical_read_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ManualClock(100)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        repository = StrategyRepository(store.core_writer, max_definition_bytes=1)
        horizon = clock.monotonic_ns() + _WAIT_NS

        def within_original_full(writer: WriterConnection) -> None:
            with writer.transaction():
                audit_cut = AuditLog(writer, clock).verify_new().sequence
                assert writer._active_read_budget() is None

                def read_missing() -> None:
                    assert (
                        repository.metadata_pending(
                            writer,
                            version_id="strategy@v1.0#01234567",
                            audit_cut=audit_cut,
                            max_bytes=1,
                            deadline_ns=horizon,
                        )
                        is None
                    )

                # Observe inside the caller FULL before the API, including all
                # FULL-validation statements before the metadata SELECT.
                with _trace_own_sql(writer) as observed:
                    read_missing()
                assert observed
                assert any(sql == "PRAGMA synchronous" for sql, _ in observed)
                assert any("strategy_version" in sql for sql, _ in observed)
                assert all(budgeted for _, budgeted in observed)
                assert writer._active_read_budget() is None
                assert writer.transaction_active
                _expire_inside_full_validation(writer, clock, horizon, read_missing, monkeypatch)
                assert writer._active_read_budget() is None
                assert writer.transaction_active
                assert writer.query("SELECT 1") == [(1,)]

        store.core_writer.call(within_original_full, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    finally:
        store.close()
