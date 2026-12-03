"""Real STRICT schemas, migration refusal and observed per-file schema facts."""

import sqlite3
from pathlib import Path

import pytest

from trader.store import DatabaseSettings, Store, SynchronousMode, core_database_settings
from trader.store.migrate import MigrationError, migrate, observe_schema, paper_database_settings
from trader_domain.clock import ManualClock

CORE_TABLES = {
    "schema_migrations",
    "audit_log",
    "audit_anchor",
    "event_outbox",
    "event_cursor",
    "trade_intent",
    "dispatch",
    "order",
    "order_event",
    "order_machine",
    "fill",
    "protection_check",
    "guard_job",
    "position",
    "trade",
    "trade_leg",
    "account_snapshot",
    "income",
    "quarantine",
    "exchange_cursor",
    "reconciliation_run",
    "recon_finding",
    "security_event",
    "system_state_log",
    "ntc_window",
    "phase_gate",
    "live_authorization",
    "config",
    "risk_limit_set",
    "risk_check",
    "risk_event",
    "risk_state",
    "risk_reservation",
    "scenario_set",
    "risk_publication",
    "lab_registration",
    "lab_batch",
    "lab_batch_event",
    "lab_trial",
    "lab_trial_event",
    "lab_ingest",
    "lab_result_record",
    "training_example",
    "learn_gate_state",
    "learn_gate_epoch",
    "learn_gate_operation",
    "learn_gate_input",
    "learn_adapt_set",
    "learn_adapt_event",
    "learn_autopsy_checkpoint",
    "strategy_version",
    "promotion_state",
    "promotion_niche",
    "promotion_record",
    "evidence_snapshot",
    "stage_history",
    "demotion_pin",
    "manual_request",
    "learn_memory_snapshot",
    "memory_record",
    "lesson",
    "hypothesis",
    "exec_step",
    "learn_obs",
    "learn_realism",
}


@pytest.mark.parametrize("database", ["core.db", "paper.db"])
def test_actual_schema_is_strict_full_checksummed_and_idempotent(
    data_dir: Path, clock: ManualClock, database: str
) -> None:
    settings = (
        core_database_settings(data_dir)
        if database == "core.db"
        else paper_database_settings(data_dir, busy_timeout_ms=500)
    )
    with Store(clock) as store:
        writer = store.open_writer(settings)
        assert observe_schema(writer, clock) is None
        first = migrate(writer, clock)
        assert migrate(writer, clock) == first
        assert writer.query("PRAGMA synchronous") == [(2,)]
        assert writer.query("PRAGMA foreign_key_check") == []
        tables = writer.query("PRAGMA table_list")
        actual = {
            str(row[1])
            for row in tables
            if row[2] == "table" and not str(row[1]).startswith("sqlite_")
        }
        assert actual == (
            CORE_TABLES
            if database == "core.db"
            else {
                "schema_migrations",
                "audit_log",
                "audit_anchor",
                "event_outbox",
                "event_cursor",
                "paper_order",
                "paper_fill",
                "paper_trade",
            }
        )
        assert all(row[5] == 1 for row in tables if row[1] in actual)
        assert first.database_name == database
        assert first.version == (12 if database == "core.db" else 2)
    with Store(clock) as store:
        observed = observe_schema(store.open_reader(settings), clock)
        assert observed == first


def test_unknown_database_schema_is_not_assumed_zero(data_dir: Path, clock: ManualClock) -> None:
    with Store(clock) as store:
        writer = store.open_writer(
            DatabaseSettings(path=data_dir / "unknown.db", synchronous=SynchronousMode.FULL)
        )
        assert observe_schema(writer, clock) is None
        with pytest.raises(MigrationError, match="NO_MIGRATION"):
            migrate(writer, clock)


def test_unversioned_nonempty_database_is_refused_without_touching_old_rows(
    data_dir: Path, clock: ManualClock
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_database_settings(data_dir))
        writer.execute("CREATE TABLE old_fact(v TEXT) STRICT")
        writer.execute("INSERT INTO old_fact(v) VALUES('retained')")
        with pytest.raises(MigrationError, match="UNVERSIONED_NONEMPTY"):
            migrate(writer, clock)
        assert writer.query("SELECT v FROM old_fact") == [("retained",)]
        assert writer.query("SELECT name FROM sqlite_schema WHERE name='schema_migrations'") == []


@pytest.mark.parametrize("corruption", ["newer", "checksum", "missing-trigger"])
def test_schema_mutation_is_refused_on_observation(
    data_dir: Path, clock: ManualClock, corruption: str
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_database_settings(data_dir))
        migrate(writer, clock)
        if corruption == "missing-trigger":
            writer.execute("DROP TRIGGER dispatch_no_delete")
        else:
            writer.execute("DROP TRIGGER schema_migrations_no_update")
            writer.execute(
                "UPDATE schema_migrations SET "  # noqa: S608 - identifiers are fixed source constants; values are bound
                + ("version=999" if corruption == "newer" else "checksum='" + "0" * 64 + "'")
                + (
                    " WHERE version=(SELECT MAX(version) FROM schema_migrations)"
                    if corruption == "newer"
                    else ""
                )
            )
        with pytest.raises(MigrationError):
            observe_schema(writer, clock)


def test_normal_is_refused_for_core_migrations(data_dir: Path, clock: ManualClock) -> None:
    with Store(clock) as store:
        writer = store.open_writer(
            DatabaseSettings(path=data_dir / "core.db", synchronous=SynchronousMode.NORMAL)
        )
        with pytest.raises(MigrationError, match="FULL_WRITER"):
            migrate(writer, clock)
        assert writer.query("SELECT name FROM sqlite_schema WHERE type='table'") == []


def test_migration_history_cannot_update_or_delete(data_dir: Path, clock: ManualClock) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_database_settings(data_dir))
        migrate(writer, clock)
        for sql in ("UPDATE schema_migrations SET name='changed'", "DELETE FROM schema_migrations"):
            with pytest.raises(sqlite3.DatabaseError):
                writer.execute(sql)
