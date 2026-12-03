"""Real DbJournal crash witness, conflict rollback, and restart fences."""

import sqlite3
import sys
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_journal_model import make_record
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - pytest fixture registration
from tests.unit.store.support import Child, spawn
from trader.admin.audit.audit import Audit, AuditContext
from trader.store import core_database_settings
from trader.store.connection import WriterConnection
from trader.store.journal_db import DbJournal, key_text
from trader.store.migrate import MigrationError
from trader.store.repos.base import Repository, RepositoryError, load_row, replace_pending
from trader.store.repos.models import DispatchRow
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.exec_journal import JournalConflictError
from trader_domain.risk_intent import RiskBook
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
        assert tuple(DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).load_keys()) == (
            record.key,
        )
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
    journal = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    first = make_record()
    journal.reserve(first)
    before = owner.call(lambda writer: Audit(writer, owner.clock).head())
    with pytest.raises(JournalConflictError):
        journal.reserve(make_record(1, client_id=first.client_id))
    assert tuple(journal.load_keys()) == (first.key,)
    assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == before


def test_native_dispatch_key_constraint_is_independent_and_rolls_back_sql_duplicate(
    data_dir: Path,
    clock: ManualClock,
) -> None:
    """M5-07: native creation is part of this call-phase uniqueness witness."""
    try:
        owner = WriterThread(
            core_database_settings(  # guard-ok: SQLite busy setting
                data_dir, busy_timeout_ms=500
            ),
            clock,
        )
    except (sqlite3.Error, MigrationError) as failure:
        pytest.fail(f"native dispatch schema admission failed: {type(failure).__name__}")
    try:
        record = make_record()
        journal = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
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

        with pytest.raises(
            sqlite3.IntegrityError, match=r"^UNIQUE constraint failed: dispatch\.dk$"
        ):
            owner.call(duplicate)
        assert owner.call(lambda writer: writer.query("SELECT * FROM dispatch")) == before
        assert (
            owner.call(lambda writer: writer.query("SELECT * FROM event_outbox")) == before_events
        )
        assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == before_audit
        # Independent native schema evidence; SQL above is the first causal oracle.
        assert [(row[1], row[5]) for row in columns if row[1] == "dk"] == [("dk", 1)]
    finally:
        owner.close()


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


@pytest.mark.parametrize(
    "assignment",
    [
        "state='CREATED',sent_utc_ns=NULL",
        "state='CREATED'",
        "state='NOT_SENT'",
        "canonical_request='{}'",
        "client_id=NULL",
        "gate_request_sha256='" + "b" * 64 + "'",
        "tx2_boot_id='boot-other'",
        "sent_utc_ns=sent_utc_ns+1",
    ],
)
def test_sent_dispatch_cannot_be_rearmed_or_rebound_by_any_sql_writer(
    owner: WriterThread, assignment: str
) -> None:
    """TX2 CREATED->SENT is the only duplicate-send fence; SQL itself keeps it one-way."""
    journal = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    record = make_record()
    journal.reserve(record)
    assert journal.claim_sent(record) is True
    before = owner.call(lambda writer: writer.query("SELECT * FROM dispatch"))
    head = owner.call(lambda writer: Audit(writer, owner.clock).verify())

    def regress(writer: WriterConnection) -> None:
        with writer.transaction():
            writer.execute(
                "UPDATE dispatch SET "  # noqa: S608 - fixed test assignments; values are literals
                + assignment
                + ",revision=revision+1 WHERE dk=?",
                (key_text(record.key),),
            )

    with pytest.raises(sqlite3.IntegrityError, match=r"^dispatch progression refused$"):
        owner.call(regress)
    assert owner.call(lambda writer: writer.query("SELECT * FROM dispatch")) == before
    assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == head
    # Still SENT: a second claim of the same key is ALREADY handed, never a new send.
    assert journal.claim_sent(record) is False


def test_typed_audited_dispatch_regression_is_refused_and_leaves_no_audit(
    owner: WriterThread,
) -> None:
    journal = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    record = make_record()
    journal.reserve(record)
    assert journal.claim_sent(record) is True
    head = owner.call(lambda writer: Audit(writer, owner.clock).verify())

    def regress(writer: WriterConnection) -> None:
        with writer.transaction():
            old = load_row(writer, DispatchRow, (key_text(record.key),), owner.clock)
            assert old is not None
            assert old.state == "SENT"
            rearmed = DispatchRow.model_validate(
                {
                    **vars(old),
                    "state": "CREATED",
                    "sent_utc_ns": None,
                    "revision": old.revision + 1,
                },
                strict=True,
            )
            replace_pending(
                writer,
                rearmed,
                old,
                owner.clock,
                AuditContext("SYSTEM", "synthetic.rearm"),
                "ROW_REPLACE",
            )

    with pytest.raises(sqlite3.IntegrityError, match=r"^dispatch progression refused$"):
        owner.call(regress)
    with pytest.raises(RepositoryError, match=r"^OWNED_WRITER_REQUIRED$"):
        Repository(owner, AuditContext("HUMAN", "synthetic.rearm", RiskBook.LIVE)).replace(
            journal._row(record),
            expected_revision=1,
            event_kind=None,
        )
    assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == head
    assert journal.claim_sent(record) is False


@pytest.mark.parametrize(
    ("setup", "assignment"),
    [
        ("SENT", "state='CREATED'"),
        ("FILLED", "state='ACKED'"),
        ("FILLED", "state='UNKNOWN'"),
        ("CANCELED", "state='PARTIALLY_FILLED'"),
        ("PARTIALLY_FILLED", "cum_qty='0.5'"),
        ("SENT", "intent_id='other-intent'"),
        ("SENT", "symbol='ETHUSDT'"),
        ("SENT", "origin='MANUAL'"),
        ("SENT", "revision=revision+5"),
    ],
)
def test_order_state_regression_or_identity_change_is_refused_by_sql(
    owner: WriterThread, setup: str, assignment: str
) -> None:
    journal = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    record = make_record()
    journal.reserve(record)
    journal.mark_sent(record.key)
    client = record.client_id

    def prepare(writer: WriterConnection) -> None:
        with writer.transaction():
            if setup != "SENT":
                writer.execute(
                    "UPDATE \"order\" SET state=?,cum_qty='0.75',revision=revision+1 "
                    "WHERE client_id=?",
                    (setup, client),
                )

    owner.call(prepare)
    before = owner.call(lambda writer: writer.query('SELECT * FROM "order"'))
    revision = "" if "revision" in assignment else ",revision=revision+1"

    def regress(writer: WriterConnection) -> None:
        with writer.transaction():
            writer.execute(
                'UPDATE "order" SET '  # noqa: S608 - fixed test assignments; values are literals
                + assignment
                + revision
                + " WHERE client_id=?",
                (client,),
            )

    with pytest.raises(sqlite3.IntegrityError, match=r"^order progression refused$"):
        owner.call(regress)
    assert owner.call(lambda writer: writer.query('SELECT * FROM "order"')) == before


@pytest.mark.parametrize(
    ("setup", "assignment"),
    [
        ("SENT", "state='ACKED'"),
        ("ACKED", "state='PARTIALLY_FILLED',cum_qty='0.8'"),
        ("PARTIALLY_FILLED", "state='FILLED',cum_qty='1'"),
        ("ABSENT", "state='PARTIALLY_FILLED',cum_qty='0.75'"),
        ("CANCELED", "cum_qty='0.8',terminal_unfilled_qty='0.2'"),
        ("UNKNOWN", "state='CANCELED'"),
    ],
)
def test_order_guard_keeps_every_legal_machine_step_writable(
    owner: WriterThread, setup: str, assignment: str
) -> None:
    """The guard is no stricter than the L0 machine (O4-O18 and terminal fill deltas)."""
    journal = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    record = make_record()
    journal.reserve(record)
    journal.mark_sent(record.key)
    client = record.client_id

    def step(writer: WriterConnection) -> None:
        with writer.transaction():
            if setup != "SENT":
                writer.execute(
                    "UPDATE \"order\" SET state=?,cum_qty='0.75',revision=revision+1 "
                    "WHERE client_id=?",
                    (setup, client),
                )
            writer.execute(
                'UPDATE "order" SET '  # noqa: S608 - fixed test assignments; values are literals
                + assignment
                + ",revision=revision+1 WHERE client_id=?",
                (client,),
            )

    owner.call(step)
