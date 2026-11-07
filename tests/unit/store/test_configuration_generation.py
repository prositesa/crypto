"""E17 Store-owned configuration generation: actual core.db, actual Writer connection.

The generation is DATA observed on the one Writer connection: its own config-write epoch (every
execution, cached statements included), its schema epoch, and its PRAGMA data_version and
schema_version (other connections' commits). Config rows are inserted only by these tests.
"""

import asyncio
import os
import sqlite3
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_journal_model import make_record
from tests.unit.store.runtime_support import (
    FUNCTIONAL_S,
    Background,
    HeldWriter,
    queued_jobs,
    wait_until,
)
from trader.store import DatabaseSettings, core_database_settings
from trader.store.authorizer import WriterAuthorizer
from trader.store.connection import SqlValue, WriterConnection
from trader.store.runtime import ConfigurationGeneration, ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError
from trader_domain.clock import NS_PER_MS, ManualClock

INSERT = (
    "INSERT INTO config (key, version, class_tag, value_json, value_hash, actor, ts_utc_ns,"
    " audit_seq) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
)
# The same statement in another SQL text: a separate prepared statement of its own.
INSERT_MANY = (
    "INSERT INTO config (key, version, class_tag, value_json, value_hash, actor, ts_utc_ns,"
    " audit_seq)  VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
)
_SHORT_MS = 20


class _RollbackError(Exception):
    pass


@pytest.fixture
def runtime(clock: ManualClock, core_settings: DatabaseSettings) -> Iterator[ExecutionStoreRuntime]:
    value = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        value.open_writer(core_settings, wait_for_dead_holder=True)
        yield value
    finally:
        value.close()


def _row(version: int) -> tuple[SqlValue, ...]:
    # audit_seq 1 is the startup grade row every opened core.db already holds (FK target).
    return ("risk.e17.test", version, "text", '"v"', "0" * 64, "HUMAN", 0, 1)


def _generation(runtime: ExecutionStoreRuntime) -> ConfigurationGeneration:
    return runtime.startup_call(runtime.configuration_generation)


def _count(runtime: ExecutionStoreRuntime) -> SqlValue:
    return runtime.startup_call(lambda writer: writer.query("SELECT count(*) FROM config"))[0][0]


def _deadline(runtime: ExecutionStoreRuntime, ms: int = FUNCTIONAL_JOURNAL_WAIT_MS) -> int:
    return runtime.clock.monotonic_ns() + ms * NS_PER_MS


def test_same_cached_config_insert_invalidates_on_every_execution(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    callbacks: list[int] = []
    original = WriterAuthorizer.__call__

    def counting(
        self: WriterAuthorizer,
        action: int,
        arg1: str | None,
        arg2: str | None,
        dbname: str | None,
        source: str | None,
    ) -> int:
        callbacks.append(action)
        return original(self, action, arg1, arg2, dbname, source)

    monkeypatch.setattr(WriterAuthorizer, "__call__", counting)
    baseline = _generation(runtime)

    def execute(version: int) -> int:
        def run(writer: WriterConnection) -> int:
            callbacks.clear()
            writer.execute(INSERT, _row(version))
            return len(callbacks)

        return runtime.startup_call(run)

    assert execute(1) > 0
    first = _generation(runtime)
    assert execute(2) == 0  # the cached statement was not prepared (no authorizer callback)
    second = _generation(runtime)
    assert first != baseline
    assert second != first
    assert second.config_epoch == first.config_epoch + 1 == baseline.config_epoch + 2
    # Own commits leave data_version unchanged; only the connection's own epoch moved.
    assert (second.data_version, second.schema_version, second.schema_epoch) == (
        baseline.data_version,
        baseline.schema_version,
        baseline.schema_epoch,
    )
    runtime.startup_call(lambda writer: writer.executemany(INSERT_MANY, [_row(3), _row(4)]))
    returned = runtime.startup_call(
        lambda writer: writer.query(INSERT + " RETURNING version", _row(5))
    )
    third = _generation(runtime)
    assert returned == [(5,)]
    assert third.config_epoch == second.config_epoch + 2
    assert _count(runtime) == 5
    assert runtime.observe_configuration(baseline, deadline_ns=_deadline(runtime)) == third


def test_rolled_back_config_insert_keeps_the_baseline_invalid(
    runtime: ExecutionStoreRuntime,
) -> None:
    baseline = _generation(runtime)

    def rolled_back(writer: WriterConnection) -> None:
        with writer.transaction():
            writer.execute(INSERT, _row(1))
            raise _RollbackError

    with pytest.raises(_RollbackError):
        runtime.startup_call(rolled_back)
    after = _generation(runtime)
    assert _count(runtime) == 0
    assert after != baseline
    assert after.config_epoch == baseline.config_epoch + 1
    assert _generation(runtime) == after
    assert runtime.observe_configuration(after, deadline_ns=_deadline(runtime)) == after


def _stamps(paths: tuple[Path, ...]) -> list[tuple[Path, int, int]]:
    return [(p, p.stat().st_atime_ns, p.stat().st_mtime_ns) for p in paths if p.exists()]


def _restore(stamps: list[tuple[Path, int, int]]) -> None:
    for path, atime, mtime in stamps:
        os.utime(path, ns=(atime, mtime))


def test_external_commit_and_schema_drop_restore_are_detected(
    runtime: ExecutionStoreRuntime, core_settings: DatabaseSettings
) -> None:
    path = core_settings.path
    files = (path, path.with_name(path.name + "-wal"))
    baseline = _generation(runtime)
    stamps = _stamps(files)
    external = sqlite3.connect(path, autocommit=True)  # test-only second connection
    try:
        external.execute(INSERT, _row(1))
    finally:
        external.close()
    _restore(stamps)
    committed = runtime.observe_configuration(baseline, deadline_ns=_deadline(runtime))
    assert committed is not None
    assert committed != baseline
    assert committed.data_version != baseline.data_version
    assert committed.config_epoch == baseline.config_epoch  # not a write of this connection

    trigger = "SELECT sql FROM sqlite_schema WHERE type='trigger' AND name='config_no_update'"
    text = runtime.startup_call(lambda writer: writer.query(trigger))[0][0]
    assert type(text) is str
    stamps = _stamps(files)
    external = sqlite3.connect(path, autocommit=True)
    try:
        external.execute("DROP TRIGGER config_no_update")
        external.execute(text)
    finally:
        external.close()
    _restore(stamps)
    restored = runtime.observe_configuration(committed, deadline_ns=_deadline(runtime))
    assert restored is not None
    assert restored != committed
    assert restored.schema_version != committed.schema_version
    assert runtime.startup_call(lambda writer: writer.query(trigger)) == [(text,)]


def test_native_financial_commit_keeps_the_generation(runtime: ExecutionStoreRuntime) -> None:
    baseline = _generation(runtime)
    runtime.journal.reserve(make_record())
    assert _generation(runtime) == baseline
    assert runtime.observe_configuration(baseline, deadline_ns=_deadline(runtime)) == baseline


def test_held_writer_answers_unavailable_without_queueing(
    runtime: ExecutionStoreRuntime,
) -> None:
    baseline = _generation(runtime)
    owner = runtime.outbox.owner
    with HeldWriter(owner):
        short = _deadline(runtime, _SHORT_MS)
        assert runtime.observe_configuration(baseline, deadline_ns=short) is None
        assert queued_jobs(owner) == 2  # the hold and ONE metadata job
        for _ in range(5):
            short = _deadline(runtime, _SHORT_MS)
            assert runtime.observe_configuration(baseline, deadline_ns=short) is None
        assert queued_jobs(owner) == 2  # later callers share the one queued job
    wait_until(lambda: queued_jobs(owner) == 0)
    assert runtime.observe_configuration(baseline, deadline_ns=_deadline(runtime)) == baseline


def test_foreign_or_revoked_baseline(
    runtime: ExecutionStoreRuntime, clock: ManualClock, tmp_path: Path
) -> None:
    baseline = _generation(runtime)
    other_home = tmp_path / "other"
    other_home.mkdir()
    other = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        other.open_writer(core_database_settings(other_home), wait_for_dead_holder=True)
        foreign = _generation(other)
        with pytest.raises(ValueError, match=r"^CONFIGURATION_BASELINE_FOREIGN$"):
            runtime.observe_configuration(foreign, deadline_ns=_deadline(runtime))
    finally:
        other.close()
    with pytest.raises(TypeError, match=r"^CONFIGURATION_BASELINE_REQUIRED$"):
        runtime.observe_configuration(
            cast("ConfigurationGeneration", object()), deadline_ns=_deadline(runtime)
        )
    writer = runtime.startup_call(lambda current: current)
    with pytest.raises(WriterClosedError, match=r"^CONFIGURATION_GENERATION_OWNER_REQUIRED$"):
        runtime.configuration_generation(writer)  # not on the Writer thread
    passed = runtime.clock.monotonic_ns()
    assert runtime.observe_configuration(baseline, deadline_ns=passed) is None
    not_native = cast("int", float(_deadline(runtime)))
    assert runtime.observe_configuration(baseline, deadline_ns=not_native) is None
    runtime.clock = ManualClock(clock.now_utc_ns())
    assert runtime.observe_configuration(baseline, deadline_ns=_deadline(runtime)) is None
    runtime.clock = clock
    assert runtime.observe_configuration(baseline, deadline_ns=_deadline(runtime)) == baseline
    runtime.close()
    assert runtime.observe_configuration(baseline, deadline_ns=_deadline(runtime)) is None


def test_close_retains_a_running_configuration_job(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    baseline = _generation(runtime)
    owner = runtime.outbox.owner
    entered, release = threading.Event(), threading.Event()
    original = WriterConnection.configuration_mark

    def held_mark(self: WriterConnection) -> tuple[int, int, int, int]:
        entered.set()
        assert release.wait(FUNCTIONAL_S)
        return original(self)

    monkeypatch.setattr(WriterConnection, "configuration_mark", held_mark)
    observer = Background(
        lambda: runtime.observe_configuration(baseline, deadline_ns=_deadline(runtime))
    )
    assert entered.wait(FUNCTIONAL_S)
    closing = Background(runtime.close)
    wait_until(lambda: owner.closed)
    assert not closing.done.is_set()
    assert not observer.done.is_set()
    release.set()
    assert observer.result() is None
    closing.result()


def test_in_process_ddl_changes_the_generation(runtime: ExecutionStoreRuntime) -> None:
    baseline = _generation(runtime)
    runtime.startup_call(
        lambda writer: writer.execute("CREATE INDEX e17_config_actor ON config(actor)")
    )
    after = _generation(runtime)
    assert after.schema_epoch > baseline.schema_epoch
    assert after.schema_version != baseline.schema_version
    assert after.config_epoch == baseline.config_epoch
    assert runtime.observe_configuration(baseline, deadline_ns=_deadline(runtime)) == after


def test_observe_refuses_the_event_loop_thread(runtime: ExecutionStoreRuntime) -> None:
    baseline = _generation(runtime)

    async def on_loop() -> None:
        runtime.observe_configuration(baseline, deadline_ns=_deadline(runtime))

    with pytest.raises(WriterClosedError, match=r"^STORE_METADATA_WAIT_ON_EVENT_LOOP_REFUSED$"):
        asyncio.run(on_loop())
