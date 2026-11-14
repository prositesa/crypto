"""Actual temporary Store consumer/lifetime tests; no service/authority doubles."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_journal_model import make_record
from tests.unit.risk.support import make_intent
from trader.store import DatabaseSettings, Store, core_database_settings, market_database_settings
from trader.store.audit_db import AuditLog
<<<<<<< C:\Users\NSDAA\CRYPTO\.cache\p6-full-closure\canary-schedule-20261113\startup-vertical-source-lease-v1\native-core-schema-export-proposal-v1\proposal\dependency\P5-original\tests\unit\store\test_execution_runtime.py
from trader.store.errors import StoreError, StoreRefusal, WriterLockHeldError
from trader.store.migrate import SchemaKind, migration, paper_database_settings
||||||| C:\Users\NSDAA\CRYPTO\.cache\p6-full-closure\canary-schedule-20261113\startup-vertical-source-lease-v1\native-core-schema-export-proposal-v1\proposal\dependency\ancestor\tests\unit\store\test_execution_runtime.py
from trader.store.errors import WriterLockHeldError
from trader.store.migrate import SchemaKind, migration, paper_database_settings
=======
from trader.store.errors import StoreError, StoreRefusal, WriterLockHeldError
from trader.store.market_schema import MarketSchemaOwner
from trader.store.migrate import MigrationError, SchemaKind, migration, paper_database_settings
>>>>>>> C:\Users\NSDAA\CRYPTO\.cache\p6-full-closure\canary-schedule-20261113\startup-vertical-source-lease-v1\native-core-schema-export-proposal-v1\proposal\dependency\meta-e557\tests\unit\store\test_execution_runtime.py
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.settings import SynchronousMode
from trader.store.writer_thread import WriterClosedError, WriterThread
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import ManualClock
from trader_domain.exec_journal import SinkFailureError


@pytest.fixture
def runtime(clock: ManualClock) -> Iterator[ExecutionStoreRuntime]:
    value = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        yield value
    finally:
        value.close()


def test_actual_runtime_exposes_observed_schema_and_one_owner_for_existing_ports(
    runtime: ExecutionStoreRuntime, core_settings: DatabaseSettings, clock: ManualClock
) -> None:
    fact = runtime.open_writer(core_settings, wait_for_dead_holder=True)
    assert fact.database_name == "core.db"
    assert fact.version == migration(SchemaKind.CORE).version
    assert fact.checksum == migration(SchemaKind.CORE).checksum
    assert fact == runtime.core_schema_fact()
    assert fact.observed_utc_ns == clock.now_utc_ns()
    assert runtime.paper_schema_fact() is None
    assert runtime.market_schema_fact() is None
    assert runtime.risk.is_durable()
    owner = runtime.journal.owner
    assert all(
        port.owner is owner
        for port in (
            runtime.intents,
            runtime.risk,
            runtime.risk_audit,
            runtime.outbox,
            runtime.portfolio,
            runtime.reconciliation,
        )
    )
    grade = runtime.grade()
    rows = owner.call(
        lambda writer: writer.query(
            "SELECT payload_json FROM audit_log WHERE action=?", ("SQLITE_STARTUP_GRADE",)
        )
    )
    assert len(rows) == 1
    body = rows[0][0]
    assert type(body) is str
    assert loads_strict(body.encode("ascii")) == grade.to_audit_payload()
    assert owner.call(lambda writer: AuditLog(writer, clock).verify()).sequence == 1
    assert runtime.outbox.read(after=0, limit=10) == ()


def test_actual_journal_and_intent_data_survive_runtime_close_and_reopen(
    core_settings: DatabaseSettings, clock: ManualClock
) -> None:
    record, intent = make_record(), make_intent(book="LIVE")
    first = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    second = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        first.open_writer(core_settings, wait_for_dead_holder=True)
        first.journal.reserve(record)
        stored = first.intents.receive(intent)
        assert stored.state == "RECEIVED"
        assert len(first.outbox.read(after=0, limit=10)) == 2
        first.close()
        second.open_writer(core_settings, wait_for_dead_holder=True)
        assert second.journal.load_keys() == (record.key,)
        assert second.intents.receive(intent) == stored
        assert len(second.outbox.read(after=0, limit=10)) == 2
        # The durable data contains no capability or permission reconstructed at restart.
        assert not hasattr(second, "live_authorized")
    finally:
        first.close()
        second.close()


def test_competing_runtime_cannot_acquire_a_second_writer_and_closed_owner_releases_lock(
    core_settings: DatabaseSettings, clock: ManualClock
) -> None:
    first = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    second = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        first.open_writer(core_settings, wait_for_dead_holder=True)
        with pytest.raises(WriterLockHeldError):
            second.open_writer(core_settings, wait_for_dead_holder=True)
        first.close()
        assert (
            second.open_writer(core_settings, wait_for_dead_holder=True).version
            == migration(SchemaKind.CORE).version
        )
    finally:
        first.close()
        second.close()


def test_paper_version_is_observed_only_after_explicit_same_home_full_open(
    runtime: ExecutionStoreRuntime, core_settings: DatabaseSettings, data_dir: Path
) -> None:
    runtime.open_writer(core_settings, wait_for_dead_holder=True)
    assert not (data_dir / "paper.db").exists()
    fact = runtime.open_paper(paper_database_settings(data_dir, busy_timeout_ms=500))
    assert fact.database_name == "paper.db"
    assert fact.version == 2
    assert fact.checksum == migration(SchemaKind.PAPER).checksum
    assert runtime.paper_schema_fact() == fact
    assert runtime.core_schema_fact().version == migration(SchemaKind.CORE).version
    with pytest.raises(ValueError, match="PAPER_DATABASE_HOME"):
        runtime.open_paper(paper_database_settings(data_dir, busy_timeout_ms=500))


def test_paper_foreign_home_refused_before_open(
    runtime: ExecutionStoreRuntime, core_settings: DatabaseSettings, tmp_path: Path
) -> None:
    runtime.open_writer(core_settings, wait_for_dead_holder=True)
    other = tmp_path / "other"
    other.mkdir()
    with pytest.raises(ValueError, match="PAPER_DATABASE_HOME"):
        runtime.open_paper(paper_database_settings(other, busy_timeout_ms=500))
    assert list(other.iterdir()) == []


@pytest.mark.parametrize("timeout", [True, 0, -1, "500", 500.0, None])
def test_runtime_requires_explicit_native_positive_journal_wait_budget(
    clock: ManualClock, timeout: object
) -> None:
    with pytest.raises(ValueError, match="JOURNAL_WAIT_BUDGET"):
        ExecutionStoreRuntime(clock, journal_timeout_ms=cast("int", timeout))


@pytest.mark.parametrize("which", ["market", "paper", "normal", "path_text", "bool_timeout"])
def test_core_home_and_native_settings_are_checked_before_io(
    runtime: ExecutionStoreRuntime, data_dir: Path, which: str
) -> None:
    proposed = core_database_settings(data_dir)
    if which == "market":
        proposed = market_database_settings(data_dir)
    elif which == "paper":
        proposed = paper_database_settings(data_dir, busy_timeout_ms=500)
    elif which == "normal":
        proposed = proposed.model_copy(update={"synchronous": SynchronousMode.NORMAL})
    elif which == "path_text":
        proposed = proposed.model_copy(update={"path": str(proposed.path)})
    else:
        proposed = proposed.model_copy(update={"busy_timeout_ms": True})
    with pytest.raises(ValueError, match=r"EXECUTION_DATABASE_HOME_REQUIRED|validation error"):
        runtime.open_writer(proposed, wait_for_dead_holder=True)
    assert list(data_dir.iterdir()) == []


@pytest.mark.parametrize("wait", [False, 1, None])
def test_recovery_wait_cannot_be_disabled_or_spoofed(
    runtime: ExecutionStoreRuntime, core_settings: DatabaseSettings, data_dir: Path, wait: object
) -> None:
    with pytest.raises(ValueError, match="WRITER_RECOVERY_WAIT_REQUIRED"):
        runtime.open_writer(core_settings, wait_for_dead_holder=cast("bool", wait))
    assert list(data_dir.iterdir()) == []


def test_runtime_lifetime_rejects_reopen_and_never_exposes_ports_before_or_after(
    runtime: ExecutionStoreRuntime, core_settings: DatabaseSettings
) -> None:
    with pytest.raises(WriterClosedError):
        runtime.grade()
    with pytest.raises(WriterClosedError):
        _ = runtime.journal
    runtime.open_writer(core_settings, wait_for_dead_holder=True)
    saved = runtime.journal
    with pytest.raises(WriterClosedError):
        runtime.open_writer(core_settings, wait_for_dead_holder=True)
    runtime.close()
    runtime.close()
    with pytest.raises(WriterClosedError):
        runtime.core_schema_fact()
    with pytest.raises(WriterClosedError):
        runtime.open_writer(core_settings, wait_for_dead_holder=True)
    with pytest.raises(SinkFailureError):
        saved.load_keys()


def test_startup_audit_failure_releases_actual_writer_without_publishing_runtime(
    core_settings: DatabaseSettings, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    second = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    original = AuditLog.append

    def failed(*_args: object, **_kwargs: object) -> None:
        raise OSError("synthetic startup audit failure")

    try:
        with monkeypatch.context() as patch:
            patch.setattr(AuditLog, "append", failed)
            with pytest.raises(OSError, match="synthetic startup audit failure"):
                first.open_writer(core_settings, wait_for_dead_holder=True)
        assert AuditLog.append is original
        with pytest.raises(WriterClosedError):
            first.core_schema_fact()
        assert (
            second.open_writer(core_settings, wait_for_dead_holder=True).version
            == migration(SchemaKind.CORE).version
        )
    finally:
        first.close()
        second.close()
<<<<<<< C:\Users\NSDAA\CRYPTO\.cache\p6-full-closure\canary-schedule-20261113\startup-vertical-source-lease-v1\native-core-schema-export-proposal-v1\proposal\dependency\P5-original\tests\unit\store\test_execution_runtime.py


def test_startup_boundary_normalizes_real_writer_sqlite_error_without_changing_general_writer(
    runtime: ExecutionStoreRuntime,
    core_settings: DatabaseSettings,
) -> None:
    runtime.open_writer(core_settings, wait_for_dead_holder=True)
    owner = runtime.core_writer
    with pytest.raises(sqlite3.Error):
        owner.call(lambda writer: writer.query("SELECT FROM startup_boundary_DATA"))
    with pytest.raises(StoreError) as caught, runtime.startup_refusals():
        owner.call(lambda writer: writer.query("SELECT FROM startup_boundary_DATA"))
    assert caught.value.refusal is StoreRefusal.OPEN_FAILED
    assert str(caught.value) == "OPEN_FAILED: execution Store startup refused"
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__ is True
    assert "startup_boundary_DATA" not in str(caught.value)
    assert runtime.core_writer is owner
    assert owner.call(lambda writer: writer.query("SELECT 1")) == [(1,)]


@pytest.mark.parametrize(
    "failure",
    [
        ValueError("DATA"),
        RuntimeError("DATA"),
        OSError("DATA"),
        StoreError(StoreRefusal.STATEMENT_REFUSED, "DATA"),
        WriterClosedError("DATA"),
    ],
)
def test_startup_boundary_preserves_non_sqlite_exception_identity(failure: Exception) -> None:
    with pytest.raises(type(failure)) as caught, ExecutionStoreRuntime.startup_refusals():
        raise failure
    assert caught.value is failure


def test_startup_boundary_includes_actual_owner_close_and_leaves_writer_closed(
    runtime: ExecutionStoreRuntime,
    core_settings: DatabaseSettings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime.open_writer(core_settings, wait_for_dead_holder=True)
    owner = runtime.core_writer
    real_close = runtime.close
    closed: list[bool] = []

    def close_failure() -> None:
        try:
            owner.call(lambda writer: writer.query("SELECT FROM close_boundary_DATA"))
        finally:
            real_close()
            closed.append(True)

    monkeypatch.setattr(runtime, "close", close_failure)
    try:
        with (
            pytest.raises(StoreError, match=r"^OPEN_FAILED: execution Store startup refused$"),
            runtime.startup_refusals(),
            closing(runtime),
        ):
            assert runtime.core_writer is owner
        assert closed == [True]
        with pytest.raises(WriterClosedError):
            _ = runtime.core_writer
        with pytest.raises(WriterClosedError):
            owner.call(lambda writer: writer.query("SELECT 1"))
    finally:
        monkeypatch.setattr(runtime, "close", real_close)
||||||| C:\Users\NSDAA\CRYPTO\.cache\p6-full-closure\canary-schedule-20261113\startup-vertical-source-lease-v1\native-core-schema-export-proposal-v1\proposal\dependency\ancestor\tests\unit\store\test_execution_runtime.py
=======


def test_startup_boundary_normalizes_real_writer_sqlite_error_without_changing_general_writer(
    runtime: ExecutionStoreRuntime,
    core_settings: DatabaseSettings,
) -> None:
    runtime.open_writer(core_settings, wait_for_dead_holder=True)
    owner = runtime.core_writer
    with pytest.raises(sqlite3.Error):
        owner.call(lambda writer: writer.query("SELECT FROM startup_boundary_DATA"))
    with pytest.raises(StoreError) as caught, runtime.startup_refusals():
        owner.call(lambda writer: writer.query("SELECT FROM startup_boundary_DATA"))
    assert caught.value.refusal is StoreRefusal.OPEN_FAILED
    assert str(caught.value) == "OPEN_FAILED: execution Store startup refused"
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__ is True
    assert "startup_boundary_DATA" not in str(caught.value)
    assert runtime.core_writer is owner
    assert owner.call(lambda writer: writer.query("SELECT 1")) == [(1,)]


@pytest.mark.parametrize(
    "failure",
    [
        ValueError("DATA"),
        RuntimeError("DATA"),
        OSError("DATA"),
        StoreError(StoreRefusal.STATEMENT_REFUSED, "DATA"),
        WriterClosedError("DATA"),
    ],
)
def test_startup_boundary_preserves_non_sqlite_exception_identity(failure: Exception) -> None:
    with pytest.raises(type(failure)) as caught, ExecutionStoreRuntime.startup_refusals():
        raise failure
    assert caught.value is failure


def test_startup_boundary_includes_actual_owner_close_and_leaves_writer_closed(
    runtime: ExecutionStoreRuntime,
    core_settings: DatabaseSettings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime.open_writer(core_settings, wait_for_dead_holder=True)
    owner = runtime.core_writer
    real_close = runtime.close
    closed: list[bool] = []

    def close_failure() -> None:
        try:
            owner.call(lambda writer: writer.query("SELECT FROM close_boundary_DATA"))
        finally:
            real_close()
            closed.append(True)

    monkeypatch.setattr(runtime, "close", close_failure)
    try:
        with (
            pytest.raises(StoreError, match=r"^OPEN_FAILED: execution Store startup refused$"),
            runtime.startup_refusals(),
            closing(runtime),
        ):
            assert runtime.core_writer is owner
        assert closed == [True]
        with pytest.raises(WriterClosedError):
            _ = runtime.core_writer
        with pytest.raises(WriterClosedError):
            owner.call(lambda writer: writer.query("SELECT 1"))
    finally:
        monkeypatch.setattr(runtime, "close", real_close)


def test_actual_market_version_requires_explicit_same_home_startup_and_fresh_native_read(
    runtime: ExecutionStoreRuntime,
    core_settings: DatabaseSettings,
    market_settings: DatabaseSettings,
    clock: ManualClock,
) -> None:
    runtime.open_writer(core_settings, wait_for_dead_holder=True)
    original_core = runtime.core_writer
    assert runtime.market_schema_fact() is None
    assert not market_settings.path.exists()
    first = runtime.open_market_schema(market_settings, wait_for_dead_holder=True)
    owner = runtime._market
    assert type(owner) is MarketSchemaOwner
    assert first.database_name == "market.db"
    assert first.checksum == migration(SchemaKind.MARKET).checksum
    clock.step_utc_ns(23)
    fresh = runtime.market_schema_fact()
    assert fresh is not None
    assert fresh.observed_utc_ns == first.observed_utc_ns + 23
    assert runtime.open_market_schema(market_settings, wait_for_dead_holder=True) == fresh
    assert runtime._market is owner
    assert runtime.core_writer is original_core
    assert runtime.paper_schema_fact() is None


def test_actual_market_foreign_home_refuses_before_any_new_file(
    runtime: ExecutionStoreRuntime, core_settings: DatabaseSettings, tmp_path: Path
) -> None:
    runtime.open_writer(core_settings, wait_for_dead_holder=True)
    core = runtime.core_writer
    other = tmp_path / "other-market"
    other.mkdir()
    with pytest.raises(ValueError, match="MARKET_DATABASE_HOME"):
        runtime.open_market_schema(market_database_settings(other), wait_for_dead_holder=True)
    assert list(other.iterdir()) == []
    assert runtime._market is None
    assert runtime.core_writer is core


@pytest.mark.parametrize("wait", [False, None, 1])
def test_actual_market_recovery_wait_is_native_and_does_not_create_on_refusal(
    runtime: ExecutionStoreRuntime,
    core_settings: DatabaseSettings,
    market_settings: DatabaseSettings,
    wait: object,
) -> None:
    runtime.open_writer(core_settings, wait_for_dead_holder=True)
    with pytest.raises(ValueError, match="MARKET_RECOVERY_WAIT"):
        runtime.open_market_schema(market_settings, wait_for_dead_holder=cast("bool", wait))
    assert runtime.market_schema_fact() is None
    assert not market_settings.path.exists()
    assert runtime.open_market_schema(market_settings, wait_for_dead_holder=True).version == 5


def test_actual_unversioned_market_refusal_closes_only_its_failed_startup_owner(
    runtime: ExecutionStoreRuntime,
    core_settings: DatabaseSettings,
    market_settings: DatabaseSettings,
    clock: ManualClock,
) -> None:
    full = market_settings.model_copy(update={"synchronous": SynchronousMode.FULL})
    with Store(clock) as old:
        writer = old.open_writer(full)
        writer.execute("CREATE TABLE retained_fact(value TEXT) STRICT")
        writer.execute("INSERT INTO retained_fact(value) VALUES('retained')")
    runtime.open_writer(core_settings, wait_for_dead_holder=True)
    core = runtime.core_writer
    with pytest.raises(MigrationError, match="UNVERSIONED_NONEMPTY"):
        runtime.open_market_schema(market_settings, wait_for_dead_holder=True)
    assert runtime._market is None
    assert runtime.market_schema_fact() is None
    assert runtime.core_writer is core
    with Store(clock) as old:
        reader = old.open_reader(market_settings)
        assert reader.query("SELECT value FROM retained_fact") == [("retained",)]
        assert reader.query("SELECT name FROM sqlite_schema WHERE name='schema_migrations'") == []


@pytest.mark.parametrize("fault", ["market", "core", "both"])
def test_actual_runtime_close_attempts_market_and_core_and_retains_first_debt_without_retry(
    core_settings: DatabaseSettings,
    market_settings: DatabaseSettings,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    actual = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    attempted = False
    try:
        actual.open_writer(core_settings, wait_for_dead_holder=True)
        actual.open_market_schema(market_settings, wait_for_dead_holder=True)
        core, market = actual.core_writer, actual._market
        assert type(market) is MarketSchemaOwner
        assert actual.market_schema_fact() is not None
        original_core, original_market = WriterThread.close, MarketSchemaOwner.close
        core_error = OSError("injected after actual core owner retirement")
        market_error = OSError("injected after actual market owner retirement")
        seen: list[str] = []

        def close_core(owner: WriterThread) -> None:
            assert owner is core
            original_core(owner)
            seen.append("core")
            if fault in {"core", "both"}:
                raise core_error

        def close_market(owner: MarketSchemaOwner) -> None:
            assert owner is market
            original_market(owner)
            seen.append("market")
            if fault in {"market", "both"}:
                raise market_error

        expected = core_error if fault == "core" else market_error
        with monkeypatch.context() as patch:
            patch.setattr(WriterThread, "close", close_core)
            patch.setattr(MarketSchemaOwner, "close", close_market)
            attempted = True
            with pytest.raises(OSError, match=r"actual .* owner retirement") as caught:
                actual.close()
            with pytest.raises(OSError, match=r"actual .* owner retirement") as again:
                actual.close()
        assert caught.value is again.value is expected
        assert seen == ["market", "core"]
        assert actual._close_failure is expected
        if fault == "both":
            errors = vars(expected).get("market_secondary_errors", ())
            assert any(error is core_error for _phase, error in errors)
        assert all(not thread.is_alive() for thread in core._executor._threads)
        assert all(not thread.is_alive() for thread in market._executor._threads)
        with pytest.raises(WriterClosedError):
            _ = actual.core_writer
    finally:
        if not attempted:
            actual.close()
>>>>>>> C:\Users\NSDAA\CRYPTO\.cache\p6-full-closure\canary-schedule-20261113\startup-vertical-source-lease-v1\native-core-schema-export-proposal-v1\proposal\dependency\meta-e557\tests\unit\store\test_execution_runtime.py
