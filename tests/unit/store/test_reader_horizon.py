"""Causal H controls on the original Store reader; Linux behavior is UNRUN.

Two functions registered through the genuine public SQLite connector witness VM
work and terminal completion. Native authorizer/snapshot/progress remain intact.
Reader open/configuration and SQLite busy waiting are outside this obligation.
"""

from __future__ import annotations

import asyncio
import sqlite3
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.test_reader_thread import owner as owner  # noqa: PLC0414 -- Original WriterThread fixture.
from trader.store import ReadOnlyViolationError, reader_thread
from trader.store.audit_db import NativeAuditPrefix
from trader.store.migrate import observe_schema
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import ReaderConnection, Row
    from trader.store.migrate import SchemaFact
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import Clock, ManualClock

# Structural VM work, not a latency calibration or a functional wait.
LONG_READ = (
    "WITH RECURSIVE n(x) AS (VALUES(0) UNION ALL SELECT x+1 FROM n WHERE x<2047) "
    "SELECT horizon_finished(sum(horizon_tick(x))) FROM n"
)


@dataclass
class SqlProbe:
    clock: ManualClock
    advance_ns: int
    ticks: int = 0
    completed: bool = False

    def tick(self, value: object) -> int:
        assert type(value) is int
        if self.ticks == 0:
            self.clock.advance_ns(self.advance_ns)
        self.ticks += 1
        return value

    def finish(self, value: object) -> int:
        assert type(value) is int
        self.completed = True
        return value


def install_probe(patch: pytest.MonkeyPatch, clock: ManualClock, advance_ns: int) -> SqlProbe:
    probe = SqlProbe(clock, advance_ns)
    original = sqlite3.connect

    def connect(
        database: str, *, uri: bool, timeout: float, autocommit: bool
    ) -> sqlite3.Connection:
        connection = original(database, uri=uri, timeout=timeout, autocommit=autocommit)
        connection.create_function("horizon_tick", 1, probe.tick)
        connection.create_function("horizon_finished", 1, probe.finish)
        return connection

    # No patch of _abort, set_progress_handler, Reader/Store factories or query results.
    patch.setattr(sqlite3, "connect", connect)
    return probe


def one(reader: ReaderConnection, check: Callable[[], None]) -> list[Row]:
    check()
    return reader.query("SELECT 41")


@pytest.mark.parametrize("bound", ["caller", "parent", "none"])
def test_original_sqlite_progress_uses_earlier_h_before_terminal_sql(
    owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch, bound: str
) -> None:
    async def scenario() -> None:
        parent_ns = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        start = clock.monotonic_ns()
        horizon = start + (1 if bound == "caller" else 2 * parent_ns)
        probe = install_probe(monkeypatch, clock, parent_ns if bound == "parent" else 1)
        handles: list[ReaderConnection] = []

        def operation(reader: ReaderConnection, check: Callable[[], None]) -> list[Row]:
            handles.append(reader)
            check()
            return reader.query(LONG_READ)

        if bound == "none":
            assert await owner.read_snapshot(operation, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS) == [
                (2_096_128,)
            ]
            assert probe.completed
            assert probe.ticks == 2048
        else:
            with pytest.raises(TimeoutError, match="ADMIN_READER_EXPIRED"):
                await owner.read_snapshot(
                    operation, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS, not_after_ns=horizon
                )
            assert not probe.completed
            assert 0 < probe.ticks < 2048
        assert len(handles) == 1
        assert handles[0].closed
        assert await owner.read_snapshot(one, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS) == [(41,)]

    asyncio.run(scenario())


def test_original_schema_sql_is_under_h_before_operation_callback(
    owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        horizon = clock.monotonic_ns() + 1
        probe = install_probe(monkeypatch, clock, 1)
        original = observe_schema
        callbacks: list[bool] = []
        metadata_handles: list[ReaderConnection] = []

        def observed(reader: ReaderConnection, source_clock: Clock) -> SchemaFact | None:
            fact = original(reader, source_clock)
            metadata_handles.append(reader)
            reader.query(LONG_READ)
            return fact

        def operation(reader: ReaderConnection, check: Callable[[], None]) -> list[Row]:
            callbacks.append(True)
            return one(reader, check)

        monkeypatch.setattr(reader_thread, "observe_schema", observed)
        with pytest.raises(TimeoutError, match="ADMIN_READER_EXPIRED"):
            await owner.read_snapshot(
                operation, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS, not_after_ns=horizon
            )
        assert not callbacks
        assert not probe.completed
        assert 0 < probe.ticks < 2048
        assert len(metadata_handles) == 1
        assert metadata_handles[0].closed

    asyncio.run(scenario())


def test_original_prefix_confirmation_receives_h_before_callback_and_expiry_is_final(
    owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        horizon = clock.monotonic_ns() + 1
        original = NativeAuditPrefix.confirm
        observed_deadlines: list[int] = []
        callbacks: list[bool] = []
        handles: list[ReaderConnection] = []

        def confirm(
            prefix: NativeAuditPrefix,
            reader: ReaderConnection,
            deadline_ns: int,
            not_before_ns: int,
        ) -> None:
            observed_deadlines.append(deadline_ns)
            handles.append(reader)
            clock.advance_ns(1)
            original(prefix, reader, deadline_ns, not_before_ns)

        def operation(reader: ReaderConnection, check: Callable[[], None]) -> list[Row]:
            callbacks.append(True)
            return one(reader, check)

        monkeypatch.setattr(NativeAuditPrefix, "confirm", confirm)
        with pytest.raises(TimeoutError, match="ADMIN_READER_EXPIRED"):
            await owner.read_snapshot(
                operation, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS, not_after_ns=horizon
            )
        assert observed_deadlines == [horizon]
        assert not callbacks
        assert len(handles) == 1
        assert handles[0].closed

    asyncio.run(scenario())


@pytest.mark.parametrize("bad", [True, False, -1, 1.0, "1"])
def test_invalid_absolute_h_does_not_admit_or_poison_parent(
    owner: WriterThread, bad: object
) -> None:
    async def scenario() -> None:
        called: list[bool] = []

        def operation(reader: ReaderConnection, check: Callable[[], None]) -> list[Row]:
            called.append(True)
            return one(reader, check)

        with pytest.raises(TimeoutError, match="ADMIN_READER_BUDGET_REFUSED"):
            await owner.read_snapshot(
                operation, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS, not_after_ns=cast("int", bad)
            )
        assert not called
        assert await owner.read_snapshot(one, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS) == [(41,)]

    asyncio.run(scenario())


def test_exact_h_refuses_just_inside_succeeds_and_no_new_int64_ceiling_is_added(
    owner: WriterThread, clock: ManualClock
) -> None:
    async def scenario() -> None:
        start = clock.monotonic_ns()
        called: list[bool] = []

        def operation(reader: ReaderConnection, check: Callable[[], None]) -> list[Row]:
            called.append(True)
            return one(reader, check)

        with pytest.raises(TimeoutError, match="ADMIN_READER_EXPIRED"):
            await owner.read_snapshot(
                operation, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS, not_after_ns=start
            )
        assert not called
        assert await owner.read_snapshot(
            one, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS, not_after_ns=start + 1
        ) == [(41,)]
        assert await owner.read_snapshot(
            one, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS, not_after_ns=2**80 + 17
        ) == [(41,)]
        assert await owner.read_snapshot(
            one, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS, not_after_ns=None
        ) == [(41,)]

    asyncio.run(scenario())


@pytest.mark.parametrize("fault", ["callback", "sql", "readonly"])
def test_original_errors_and_reader_cleanup_survive_active_h(
    owner: WriterThread, clock: ManualClock, fault: str
) -> None:
    async def scenario() -> None:
        handles: list[ReaderConnection] = []
        marker = ValueError("original callback error DATA")

        def operation(reader: ReaderConnection, check: Callable[[], None]) -> list[Row]:
            handles.append(reader)
            check()
            if fault == "callback":
                raise marker
            return reader.query(
                "SELECT * FROM absent_horizon_table"
                if fault == "sql"
                else "DELETE FROM schema_migrations"
            )

        expected = {
            "callback": ValueError,
            "sql": sqlite3.OperationalError,
            "readonly": ReadOnlyViolationError,
        }[fault]
        with pytest.raises(expected) as raised:
            await owner.read_snapshot(
                operation,
                timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                not_after_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
            )
        assert type(raised.value) is expected
        if fault == "callback":
            assert raised.value is marker
        assert len(handles) == 1
        assert handles[0].closed
        assert await owner.read_snapshot(one, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS) == [(41,)]

    asyncio.run(scenario())
