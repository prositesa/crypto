"""Original Core migration9, public absent registration reads and append-only effects."""

import asyncio
import sqlite3
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.store import Store, WriterConnection, core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.migrate import migrate, observe_schema
from trader.store.repos.strategy import StrategyRepository
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


def _empty_counts(writer: WriterConnection) -> list[tuple[int | float | str | bytes | None, ...]]:
    return writer.query(
        "SELECT (SELECT COUNT(*) FROM strategy_version),(SELECT COUNT(*) FROM audit_log)"
    )


def test_original_public_strategy_read_is_empty_and_durable_after_migration9(
    tmp_path: Path,
) -> None:
    clock = ManualClock(1)
    settings = core_database_settings(tmp_path)
    for _ in range(2):
        owner = WriterThread(settings, clock)
        try:
            assert owner.schema.version == 9
            repository = StrategyRepository(owner, max_definition_bytes=1)
            result = asyncio.run(
                repository.read(
                    version_id="absent@v1.0#00000000",
                    deadline_ns=clock.monotonic_ns() + _WAIT_NS,
                )
            )
            assert result is None
            assert owner.call(_empty_counts, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS) == [(0, 0)]
        finally:
            owner.close()


def _seed_promotion_rows(writer: WriterConnection, clock: ManualClock) -> None:
    with writer.transaction():
        audit = AuditLog(writer, clock).append_pending(
            "PROMOTION_SCHEMA_FIXTURE", {}, AuditContext("SYSTEM", "store.migration9.fixture")
        )
        writer.execute(
            "INSERT INTO strategy_version VALUES(?,?,?,?,?)",
            ("version", "a" * 64, b"definition", "{}", audit.sequence),
        )
        writer.execute(
            "INSERT INTO promotion_state VALUES(?,?,?,?)", ("version", 1, "{}", audit.sequence)
        )
        writer.execute(
            "INSERT INTO promotion_niche VALUES(?,?,?,?)", ("niche", 1, "{}", audit.sequence)
        )
        writer.execute(
            "INSERT INTO promotion_record VALUES(?,?,?,?,?,?,?)",
            ("operation", "record", "version", "b" * 64, "{}", "{}", audit.sequence),
        )
        writer.execute(
            "INSERT INTO evidence_snapshot VALUES(?,?,?,?)",
            ("snapshot", "version", "{}", audit.sequence),
        )
        writer.execute(
            "INSERT INTO stage_history VALUES(?,?,?,?,?)",
            ("operation", "version", "LAB", "OBSERVE", audit.sequence),
        )
        writer.execute(
            "INSERT INTO demotion_pin VALUES(?,?,?,?)", ("version", "pin", "{}", audit.sequence)
        )


@pytest.mark.parametrize(
    ("update_sql", "delete_sql", "message"),
    [
        (
            "UPDATE strategy_version SET registration_json='changed'",
            "DELETE FROM strategy_version",
            "immutable strategy version",
        ),
        (
            "UPDATE promotion_state SET state_json='changed'",
            "DELETE FROM promotion_state",
            "append-only promotion state",
        ),
        (
            "UPDATE promotion_niche SET niche_json='changed'",
            "DELETE FROM promotion_niche",
            "append-only promotion niche",
        ),
        (
            "UPDATE promotion_record SET result_json='changed'",
            "DELETE FROM promotion_record",
            "append-only promotion record",
        ),
        (
            "UPDATE evidence_snapshot SET snapshot_json='changed'",
            "DELETE FROM evidence_snapshot",
            "append-only evidence snapshot",
        ),
        (
            "UPDATE stage_history SET to_stage='PAPER'",
            "DELETE FROM stage_history",
            "append-only stage history",
        ),
        (
            "UPDATE demotion_pin SET pin_json='changed'",
            "DELETE FROM demotion_pin",
            "append-only demotion pin",
        ),
    ],
)
def test_original_promotion_rows_cannot_be_updated_or_deleted(
    tmp_path: Path, update_sql: str, delete_sql: str, message: str
) -> None:
    clock = ManualClock(1)
    with Store(clock) as store:
        writer = store.open_writer(core_database_settings(tmp_path))
        schema = migrate(writer, clock)
        _seed_promotion_rows(writer, clock)
        before = writer.query(
            "SELECT registration_json FROM strategy_version UNION ALL "
            "SELECT state_json FROM promotion_state UNION ALL "
            "SELECT niche_json FROM promotion_niche UNION ALL "
            "SELECT result_json FROM promotion_record UNION ALL "
            "SELECT snapshot_json FROM evidence_snapshot UNION ALL "
            "SELECT to_stage FROM stage_history UNION ALL "
            "SELECT pin_json FROM demotion_pin"
        )
        for sql in (update_sql, delete_sql):
            with pytest.raises(sqlite3.DatabaseError, match=message):
                writer.execute(sql)
        assert (
            writer.query(
                "SELECT registration_json FROM strategy_version UNION ALL "
                "SELECT state_json FROM promotion_state UNION ALL "
                "SELECT niche_json FROM promotion_niche UNION ALL "
                "SELECT result_json FROM promotion_record UNION ALL "
                "SELECT snapshot_json FROM evidence_snapshot UNION ALL "
                "SELECT to_stage FROM stage_history UNION ALL "
                "SELECT pin_json FROM demotion_pin"
            )
            == before
        )
        assert observe_schema(writer, clock) == schema
