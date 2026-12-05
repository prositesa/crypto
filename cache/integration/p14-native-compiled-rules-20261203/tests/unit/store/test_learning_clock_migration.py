"""Real forward Store migration and original PAPER cuts with controlled context.

The training context is explicit unit DATA. Native Store/audit/PAPER quality
operations are real; these controls do not claim a production training supplier.
"""

from __future__ import annotations

import asyncio
import hashlib
import sqlite3
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.learn.runtime.test_autopsy_native import checkpoint
from tests.unit.learn.runtime.test_gate_runtime import owner
from tests.unit.learn.runtime.test_learning_runtime import horizon, original_cut
from tests.unit.learn.runtime.test_observation_audit_cut import component_cut, original_paper_row
from tests.unit.learn.runtime.test_training_runtime import record
from tests.unit.paper import rig
from trader.learn.record.observations import PaperObservationReader
from trader.store import Store, core_database_settings
from trader.store.migrate import SchemaKind, migrate, migrations, observe_schema, schema_digest
from trader.store.repos.base import RepositoryError
from trader.store.repos.learn_training import LearnTrainingRepository
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import Row, WriterConnection
    from trader.store.migrate import Migration
    from trader.store.repos.learn_training import StoredTraining

__all__ = ["owner"]

SNAPSHOT_QUERIES = {
    "training": "SELECT * FROM training_example ORDER BY example_id",
    "checkpoint": "SELECT * FROM learn_autopsy_checkpoint ORDER BY example_id,revision",
    "audit": "SELECT * FROM audit_log ORDER BY seq",
    "outbox": "SELECT * FROM event_outbox ORDER BY seq",
    "old_history": "SELECT * FROM schema_migrations WHERE version<=12 ORDER BY version",
}


def snapshot(writer: WriterConnection) -> dict[str, tuple[Row, ...]]:
    return {name: tuple(writer.query(sql)) for name, sql in SNAPSHOT_QUERIES.items()}


def legacy_rows(
    data_dir: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> tuple[StoredTraining, bytes, dict[str, tuple[Row, ...]], str]:
    """Run the unchanged migrator against its original through-v12 prefix."""
    original = migrations
    prefix = original(SchemaKind.CORE)[:-1]
    assert prefix[-1].version == 12

    def through_twelve(kind: SchemaKind) -> tuple[Migration, ...]:
        return prefix if kind is SchemaKind.CORE else original(kind)

    with monkeypatch.context() as patch:
        patch.setattr("trader.store.migrate.migrations", through_twelve)
        current = WriterThread(core_database_settings(data_dir), clock)
    try:
        assert current.schema.version == 12
        repository = LearnTrainingRepository(current)
        stored = record(repository, closed_ns=clock.now_utc_ns())
        progress = checkpoint(stored).canonical_bytes()
        assert repository.autopsy_compare_exchange(
            stored.example.example_id, 0, None, progress
        ) == (progress)
        assert repository.autopsy_capture(stored.example.example_id) == (1, progress)
        rows = current.call(snapshot)
        digest = current.call(schema_digest)
        assert len(rows["training"]) == len(rows["checkpoint"]) == 1
        return stored, progress, rows, digest
    finally:
        current.close()


def test_forward_upgrade_preserves_original_rows_child_audit_and_history_then_reopens(
    data_dir: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    stored, progress, before, _ = legacy_rows(data_dir, clock, monkeypatch)
    settings = core_database_settings(data_dir)
    with Store(clock) as store:
        writer = store.open_writer(settings)
        old = observe_schema(writer, clock)
        assert old is not None
        assert old.version == 12
        changed = migrate(writer, clock)
        assert changed.version == 13
        assert snapshot(writer) == before
        assert writer.query("PRAGMA foreign_keys") == [(1,)]
        assert writer.query("PRAGMA foreign_key_check") == []
        assert (
            writer.query("SELECT name FROM sqlite_schema WHERE name LIKE '%clock_domain_v13%'")
            == []
        )
        assert migrate(writer, clock) == changed
    reopened = WriterThread(settings, clock)
    try:
        assert reopened.schema.version == 13
        repository = LearnTrainingRepository(reopened)
        assert repository.get_training(stored.example.example_id) == stored
        assert repository.autopsy_capture(stored.example.example_id) == (1, progress)
        assert reopened.call(snapshot) == before
    finally:
        reopened.close()


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE training_example SET source_event_id='changed'",
        "DELETE FROM training_example",
        "UPDATE learn_autopsy_checkpoint SET progress_json='{}'",
        "DELETE FROM learn_autopsy_checkpoint",
    ],
)
def test_forward_upgrade_retains_original_append_only_triggers(
    data_dir: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch, sql: str
) -> None:
    _, _, before, _ = legacy_rows(data_dir, clock, monkeypatch)
    with Store(clock) as store:
        writer = store.open_writer(core_database_settings(data_dir))
        migrate(writer, clock)
        with pytest.raises(sqlite3.IntegrityError):
            writer.execute(sql)
        assert snapshot(writer) == before


def test_forward_upgrade_keeps_unique_strict_nonnegative_and_foreign_key_constraints(
    data_dir: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    stored, _, before, _ = legacy_rows(data_dir, clock, monkeypatch)
    with Store(clock) as store:
        writer = store.open_writer(core_database_settings(data_dir))
        migrate(writer, clock)
        with pytest.raises(sqlite3.IntegrityError):
            writer.execute("INSERT INTO training_example SELECT * FROM training_example")
        assert stored.audit_sequence is not None
        with pytest.raises(sqlite3.IntegrityError):
            writer.execute(
                "INSERT INTO learn_autopsy_checkpoint(example_id,revision,progress_json,audit_seq) "
                "VALUES(?,?,?,?)",
                ("missing-original-example", 1, "{}", stored.audit_sequence),
            )
        row = before["training"][0]
        invalid_times: tuple[tuple[int | str, int], ...] = ((-1, 0), (0, -1), ("not-an-integer", 0))
        for recorded, closed in invalid_times:
            fields = list(row)
            fields[0], fields[2], fields[4] = "new-example", "new-trade", "new-source"
            fields[9], fields[10] = recorded, closed
            with pytest.raises(sqlite3.IntegrityError):
                writer.execute(
                    "INSERT INTO training_example VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", tuple(fields)
                )
        assert writer.query("PRAGMA foreign_key_check") == []
        assert snapshot(writer) == before


def test_failure_after_rebuild_rolls_back_original_tables_rows_and_schema_history(
    data_dir: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, _, before, schema_before = legacy_rows(data_dir, clock, monkeypatch)
    original = migrations
    registered = original(SchemaKind.CORE)
    last = registered[-1]
    assert last.version == 13
    failed_text = last.text + "\nINSERT INTO absent_clock_migration_target(n) VALUES(1);\n"
    failed = replace(
        last, text=failed_text, checksum=hashlib.sha256(failed_text.encode("utf-8")).hexdigest()
    )

    def failed_rebuild(kind: SchemaKind) -> tuple[Migration, ...]:
        return (*registered[:-1], failed) if kind is SchemaKind.CORE else original(kind)

    with Store(clock) as store:
        writer = store.open_writer(core_database_settings(data_dir))
        with monkeypatch.context() as patch:
            patch.setattr("trader.store.migrate.migrations", failed_rebuild)
            with pytest.raises(sqlite3.OperationalError):
                migrate(writer, clock)
        unchanged = observe_schema(writer, clock)
        assert unchanged is not None
        assert unchanged.version == 12
        assert schema_digest(writer) == schema_before
        assert snapshot(writer) == before
        assert writer.query("PRAGMA foreign_key_check") == []
        assert writer.query("SELECT version FROM schema_migrations WHERE version=13") == []
        assert migrate(writer, clock).version == 13


def test_original_paper_close_survives_core_utc_backstep_and_restart_at_the_audit_cut(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper-clock-domain") as paper:
            cut = await original_cut(paper, owner)
            original_close = cut.saved.transition.utc_ns
            clock = owner.clock
            assert isinstance(clock, ManualClock)
            clock.step_utc_ns(-1)
            repository = LearnTrainingRepository(owner)
            stored = original_paper_row(repository, cut, 1)
            assert stored.closed_utc_ns == original_close
            assert stored.recorded_ns == clock.now_utc_ns() < original_close
            core_cut = component_cut(owner)
            reader = PaperObservationReader(repository, paper.repo)
            current = reader.paper_observations_page_at_audit_cut(
                book=RiskBook.PAPER, through_audit=core_cut, deadline_ns=horizon(owner)
            )
            assert len(current.observations) == 1
            observation = current.observations[0].observation
            assert observation.closed_utc_ns == original_close
            assert observation.recorded_ns == stored.recorded_ns
            assert observation.paper_cut.event_id == cut.saved.event_id
            assert repository.training_as_of(book=RiskBook.PAPER, as_of_ns=stored.recorded_ns) == ()
            settings = owner.settings
            owner.close()
            reopened = WriterThread(settings, clock)
            try:
                restored = LearnTrainingRepository(reopened)
                assert restored.get_training(stored.example.example_id) == stored
                actual = PaperObservationReader(
                    restored, paper.repo
                ).paper_observations_page_at_audit_cut(
                    book=RiskBook.PAPER, through_audit=core_cut, deadline_ns=horizon(reopened)
                )
                assert actual == current
            finally:
                reopened.close()

    asyncio.run(scenario())


def test_original_close_nonnegative_input_validation_still_precedes_any_write(
    owner: WriterThread,
) -> None:
    repository = LearnTrainingRepository(owner)
    before = owner.call(snapshot)
    with pytest.raises(RepositoryError) as caught:
        record(repository, closed_ns=-1)
    assert caught.value.args == ("TRAINING_ORIGINAL_UTC_CLOSE_REQUIRED",)
    assert owner.call(snapshot) == before
