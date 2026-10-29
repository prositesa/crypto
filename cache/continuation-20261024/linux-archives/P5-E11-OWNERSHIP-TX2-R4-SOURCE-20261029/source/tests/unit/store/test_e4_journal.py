"""Real DbJournal crash witness, conflict rollback, and restart fences."""

import sqlite3
import sys
from pathlib import Path

import pytest

from tests.unit.execution.test_journal_model import make_record
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - pytest fixture registration
from tests.unit.store.support import Child, spawn
from trader.admin.audit.audit import Audit, AuditContext
from trader.store import core_database_settings
from trader.store.connection import WriterConnection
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


def test_native_dispatch_key_constraint_is_independent_and_rolls_back_sql_duplicate(
    owner: WriterThread,
) -> None:
    """M5-07: actual SQL key uniqueness, independently of journal pre-read fences."""
    record = make_record()
    journal = DbJournal(owner, timeout_ms=500)
    journal.reserve(record)
    columns = owner.call(lambda writer: writer.query("PRAGMA table_info('dispatch')"))
    # NULL is admissible in the independent client_id UNIQUE column. Copy every
    # other actual SQL value so that only dispatch.dk can reject this duplicate.
    duplicate_sql = (
        "INSERT INTO dispatch SELECT dk,NULL,intent_id,purpose,attempt,slice,book,"
        "venue_id,venue,symbol,family,kind,side,qty,reduce_only,origin,trade_id,"
        "safety_exit,canonical_request,request_hash,sign_ts_ms,sign_ts,recv_window_ms,"
        "horizon_local_ns,state,outcome_class,exchange_id,journal_source,"
        "gate_request_sha256,tx2_boot_id,record_json,reserved_utc_ns,sent_utc_ns,"
        "revision,ts_utc_ns,audit_seq FROM dispatch WHERE dk=?"
    )
    before = owner.call(lambda writer: writer.query("SELECT * FROM dispatch"))
    before_events = owner.call(lambda writer: writer.query("SELECT * FROM event_outbox"))
    before_audit = owner.call(lambda writer: Audit(writer, owner.clock).verify())

    def duplicate(writer: WriterConnection) -> None:
        with writer.transaction():
            # A physical earlier write proves whole-transaction rollback as well
            # as the uniqueness refusal; no committed audit/effect is fabricated.
            writer.execute(
                "UPDATE dispatch SET revision=revision+1 WHERE dk=?", (key_text(record.key),)
            )
            writer.execute(duplicate_sql, (key_text(record.key),))

    with pytest.raises(sqlite3.IntegrityError, match=r"^UNIQUE constraint failed: dispatch\.dk$"):
        owner.call(duplicate)
    assert owner.call(lambda writer: writer.query("SELECT * FROM dispatch")) == before
    assert owner.call(lambda writer: writer.query("SELECT * FROM event_outbox")) == before_events
    assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == before_audit
    # Independent native schema evidence; SQL above is the first causal oracle.
    assert [(row[1], row[5]) for row in columns if row[1] == "dk"] == [("dk", 1)]


@pytest.mark.parametrize("operation", ["UPDATE", "DELETE"])
def test_native_audit_triggers_refuse_raw_sql_without_writer_authorizer(
    owner: WriterThread, operation: str
) -> None:
    """Original E4 audit-trigger fault: SQLite itself protects the real chain."""
    owner.call(
        lambda writer: Audit(writer, owner.clock).append(
            "SYNTHETIC_TRIGGER_WITNESS", {}, AuditContext("SYSTEM", "test.native_trigger")
        )
    )
    before = owner.call(lambda writer: writer.query("SELECT * FROM audit_log ORDER BY seq"))
    before_head = owner.call(lambda writer: Audit(writer, owner.clock).verify())
    if operation == "UPDATE":
        statement = "UPDATE audit_log SET action='forged'"
        expected = r"^append-only row$"
    else:
        statement = "DELETE FROM audit_log"
        expected = r"^Phase5 rows cannot be deleted$"
    # This actual independent SQLite connection has no Store WriterAuthorizer.
    # Foreign keys remain enabled; the native audit row has no dependent effect.
    raw = sqlite3.connect(owner.settings.path, timeout=1, autocommit=True)
    try:
        raw.execute("PRAGMA foreign_keys=ON")
        assert raw.execute("SELECT * FROM audit_log ORDER BY seq").fetchall() == before
        raw.execute("BEGIN")
        try:
            with pytest.raises(sqlite3.IntegrityError, match=expected):
                raw.execute(statement)
        finally:
            # Also clean a genuine mutant's accepted write before DIDNOTRAISE
            # propagates, so teardown cannot replace its named CALL witness.
            raw.execute("ROLLBACK")
        assert raw.execute("SELECT * FROM audit_log ORDER BY seq").fetchall() == before
    finally:
        raw.close()
    assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == before_head
