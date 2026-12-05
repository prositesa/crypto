"""E11 forward migration preserves the real old schema/data and rolls back on failure."""

import hashlib
import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest

from trader.store import Store, core_database_settings
from trader.store import migrate as migration_module
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import Row, WriterConnection
from trader.store.migrate import (
    SchemaKind,
    migrate,
    migrations,
    observe_schema,
    schema_digest,
    statements,
)
from trader_domain.clock import ManualClock
from trader_domain.risk_intent import RiskBook


def legacy_core(writer: WriterConnection, clock: ManualClock) -> list[Row]:
    first = migrations(SchemaKind.CORE)[0]
    with writer.transaction():
        for statement in statements(first.text):
            writer.execute(statement)
        writer.execute(
            "INSERT INTO schema_migrations(version,name,checksum,schema_sha256,"
            "applied_utc_ns) VALUES(?,?,?,?,?)",
            (first.version, first.name, first.checksum, schema_digest(writer), clock.now_utc_ns()),
        )
    AuditLog(writer, clock).append(
        "SYNTHETIC_LEGACY_RETAINED",
        {"fixture": "retained-native-history"},
        AuditContext("SYSTEM", "synthetic.migration.fixture", RiskBook.LIVE),
    )
    return writer.query("SELECT * FROM schema_migrations ORDER BY version")


def test_forward_core3_keeps_original_migration_and_audit_bytes(tmp_path: Path) -> None:
    clock = ManualClock(0)
    settings = core_database_settings(tmp_path, busy_timeout_ms=500)
    with Store(clock) as store:
        writer = store.open_writer(settings)
        history = legacy_core(writer, clock)
        old = observe_schema(writer, clock)
        assert old is not None
        assert old.version == 1
        audit = writer.query("SELECT * FROM audit_log ORDER BY seq")
        after = migrate(writer, clock)
        assert after.version == 12
        assert writer.query("SELECT * FROM schema_migrations WHERE version=1") == history
        assert writer.query("SELECT * FROM audit_log ORDER BY seq") == audit
        assert writer.query("SELECT version FROM schema_migrations ORDER BY version") == [
            (1,),
            (3,),
            (4,),
            (5,),
            (6,),
            (7,),
            (9,),
            (10,),
            (11,),
            (12,),
        ]
        assert writer.query("SELECT * FROM risk_publication") == []
        assert AuditLog(writer, clock).verify().sequence == len(audit)
        assert migrate(writer, clock) == after
    with Store(clock) as store:
        observed = observe_schema(store.open_reader(settings), clock)
        assert observed == after


def test_failed_forward_script_rolls_back_only_new_schema_and_retains_old_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ManualClock(0)
    with Store(clock) as store:
        writer = store.open_writer(core_database_settings(tmp_path, busy_timeout_ms=500))
        history = legacy_core(writer, clock)
        audit = writer.query("SELECT * FROM audit_log ORDER BY seq")
        registered = migrations(SchemaKind.CORE)
        original = registered[1]
        assert original.name == "0003_risk_publication.sql"
        bad_text = (
            original.text
            + """
SELECT native_missing_function();
"""
        )
        broken = replace(
            original, text=bad_text, checksum=hashlib.sha256(bad_text.encode("utf-8")).hexdigest()
        )
        with monkeypatch.context() as patch:
            patch.setattr(migration_module, "migrations", lambda _kind: (registered[0], broken))
            with pytest.raises(sqlite3.Error):
                migrate(writer, clock)
        assert writer.query("SELECT * FROM schema_migrations ORDER BY version") == history
        assert writer.query("SELECT * FROM audit_log ORDER BY seq") == audit
        assert writer.query("SELECT name FROM sqlite_schema WHERE name='risk_publication'") == []
        assert migrate(writer, clock).version == registered[-1].version
        assert writer.query("SELECT name FROM sqlite_schema WHERE name='risk_publication'") == [
            ("risk_publication",)
        ]
