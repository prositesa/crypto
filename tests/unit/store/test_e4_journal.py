"""Real DbJournal crash witness, conflict rollback, and restart fences."""

import sys
from pathlib import Path

import pytest

from tests.unit.execution.test_journal_model import make_record
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - pytest fixture registration
from tests.unit.store.support import Child, spawn
from trader.admin.audit.audit import Audit
from trader.store import core_database_settings
from trader.store.journal_db import DbJournal, key_text
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.exec_journal import JournalConflictError
from trader_domain.risk_records import canonical_json


def test_sigkill_between_committed_tx1_and_tx2_preserves_created_and_never_replays_send(
    data_dir: Path, clock: ManualClock, children: list[Child]
) -> None:
    record = make_record()
    (data_dir / "synthetic-record.json").write_text(canonical_json(record.body()), encoding="utf-8")
    child = spawn(
        [sys.executable, "-I", str(Path(__file__).with_name("e4_crash_child.py")), str(data_dir)]
    )
    children.append(child)
    child.read_ready()
    child.kill()
    owner = WriterThread(core_database_settings(data_dir, busy_timeout_ms=500), clock)
    try:
        assert tuple(DbJournal(owner, timeout_ms=500).load_keys()) == (record.key,)
        assert owner.call(
            lambda writer: writer.query(
                "SELECT state,sent_utc_ns FROM dispatch WHERE dk=?", (key_text(record.key),)
            )
        ) == [("CREATED", None)]
        assert owner.call(
            lambda writer: writer.query(
                "SELECT COUNT(*) FROM audit_log WHERE action='TX2_UNCOMMITTED_WITNESS'"
            )
        ) == [(0,)]
        assert owner.call(lambda writer: Audit(writer, clock).verify().sequence) == 2
        assert owner.call(lambda writer: writer.query("PRAGMA integrity_check")) == [("ok",)]
    finally:
        owner.close()


def test_client_collision_has_no_fallback_and_cannot_leave_orphan_audit(
    owner: WriterThread,
) -> None:
    journal = DbJournal(owner, timeout_ms=500)
    first = make_record()
    journal.reserve(first)
    before = owner.call(lambda writer: Audit(writer, owner.clock).head())
    with pytest.raises(JournalConflictError):
        journal.reserve(make_record(1, client_id=first.client_id))
    assert tuple(journal.load_keys()) == (first.key,)
    assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == before
