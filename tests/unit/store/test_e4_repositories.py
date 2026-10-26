"""Audit-before-effect rollback, CAS, native validation, typed RO and outbox cursors."""

import sqlite3
import threading
from decimal import Decimal

import pytest

from tests.unit.store.e4_support import job, repository
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - pytest fixture registration
from trader.admin.audit.audit import Audit, AuditContext
from trader.store import StatementRefusedError, Store
from trader.store.repos.base import Repository, RepositoryConflictError
from trader.store.repos.events import Outbox
from trader.store.repos.models import ConfigRow, GuardJobRow
from trader.store.repos.reader import ReaderRepository
from trader.store.writer_thread import WriterClosedError, WriterThread
from trader_domain.clock import ManualClock
from trader_domain.risk_records import content_hash, plain_object


def test_one_thread_owns_every_operation(owner: WriterThread) -> None:
    parent = threading.get_ident()
    identifiers = [owner.call(lambda _writer: threading.get_ident()) for _ in range(4)]
    assert len(set(identifiers)) == 1
    assert identifiers[0] != parent
    assert owner.schema_fact().database_name == "core.db"


def test_row_audit_and_outbox_commit_together_and_retry_has_no_new_effect(
    owner: WriterThread,
) -> None:
    repo = repository(owner)
    assert repo.insert(job(), event_kind="GUARD_JOB_CREATED") == job()
    counts = owner.call(
        lambda writer: tuple(
            writer.query("SELECT COUNT(*) FROM " + table)[0][0]  # noqa: S608 - identifiers are fixed source constants; values are bound
            for table in ("guard_job", "audit_log", "event_outbox")
        )
    )
    assert counts == (1, 1, 1)
    assert repo.insert(job(), event_kind="GUARD_JOB_CREATED") == job()
    assert owner.call(lambda writer: Audit(writer, owner.clock).verify().sequence) == 1
    event = Outbox(owner).read(after=0, limit=10)[0]
    assert event.audit_sequence == 1
    assert plain_object(event.payload["after"])["state"] == "PENDING"


def test_audit_is_inserted_before_materialized_effect(owner: WriterThread) -> None:
    owner.call(
        lambda writer: writer.execute(
            "CREATE TRIGGER require_prior_audit BEFORE INSERT ON guard_job WHE"
            "N NOT EXISTS(SELECT 1 FROM audit_log WHERE seq=NEW.audit_seq AND "
            "action='ROW_INSERT') BEGIN SELECT RAISE(ABORT,'audit was late'); "
            "END"
        )
    )
    repository(owner).insert(job(), event_kind="GUARD_JOB_CREATED")
    assert owner.call(lambda writer: writer.query("SELECT state FROM guard_job")) == [("PENDING",)]


def test_effect_failure_rolls_back_audit_and_outbox(owner: WriterThread) -> None:
    owner.call(
        lambda writer: writer.execute(
            "CREATE TRIGGER reject_guard BEFORE INSERT ON guard_job BEGIN SELE"
            "CT RAISE(ABORT,'synthetic effect refusal'); END"
        )
    )
    with pytest.raises(sqlite3.IntegrityError, match="synthetic effect refusal"):
        repository(owner).insert(job(), event_kind="GUARD_JOB_CREATED")
    assert owner.call(
        lambda writer: [
            writer.query("SELECT COUNT(*) FROM " + table)[0][0]  # noqa: S608 - identifiers are fixed source constants; values are bound
            for table in ("guard_job", "audit_log", "event_outbox")
        ]
    ) == [0, 0, 0]


def test_cas_loser_cannot_overwrite_or_leave_audit(owner: WriterThread) -> None:
    repo = repository(owner)
    repo.insert(job(), event_kind="GUARD_JOB_CREATED")
    repo.replace(
        job(revision=2, state="RUNNING"), expected_revision=1, event_kind="GUARD_JOB_UPDATED"
    )
    before = owner.call(lambda writer: Audit(writer, owner.clock).head())
    with pytest.raises(RepositoryConflictError, match="CAS_LOST"):
        repo.replace(
            job(revision=2, state="CANCELLED"), expected_revision=1, event_kind="GUARD_JOB_UPDATED"
        )
    observed = repo.get(GuardJobRow, "guard-one")
    assert observed is not None
    assert observed.state == "RUNNING"
    assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == before


@pytest.mark.parametrize(
    ("field", "value"),
    [("revision", True), ("quantity", "1"), ("deadline_utc_ns", False), ("venue_id", "BINANCE")],
)
def test_unchecked_native_row_is_refused_before_any_effect(
    owner: WriterThread, field: str, value: object
) -> None:
    malformed = job().model_copy(update={field: value})
    with pytest.raises(ValueError, match=r"ROW_|validation"):
        repository(owner).insert(malformed, event_kind="GUARD_JOB_CREATED")
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM audit_log")) == [(0,)]


def test_money_text_is_exact_not_binary_float(owner: WriterThread) -> None:
    row = GuardJobRow.model_validate(
        {**vars(job()), "quantity": Decimal("0.000000000000000000123")}, strict=True
    )
    repository(owner).insert(row, event_kind="GUARD_JOB_CREATED")
    assert owner.call(
        lambda writer: writer.query("SELECT quantity,typeof(quantity) FROM guard_job")
    ) == [("0.000000000000000000123", "text")]


def test_read_only_repository_uses_real_query_only_handle(
    owner: WriterThread, clock: ManualClock
) -> None:
    repository(owner).insert(job(), event_kind="GUARD_JOB_CREATED")
    with Store(clock) as store:
        reader = store.open_reader(owner.settings)
        assert ReaderRepository(reader, clock).get(GuardJobRow, "guard-one") == job()
        assert reader.query("PRAGMA query_only") == [(1,)]
        with pytest.raises(StatementRefusedError, match="refused"):
            reader.query("DELETE FROM guard_job")


def test_cursor_ack_is_gap_bounded_cas_and_never_regresses(owner: WriterThread) -> None:
    repo, outbox = repository(owner), Outbox(owner)
    repo.insert(job("one"), event_kind="GUARD_JOB_CREATED")
    repo.insert(job("two"), event_kind="GUARD_JOB_CREATED")
    assert outbox.cursor("consumer") is None
    assert outbox.acknowledge("consumer", through=1, expected_revision=None) == (1, 1)
    with pytest.raises(RepositoryConflictError):
        outbox.acknowledge("consumer", through=2, expected_revision=99)
    assert outbox.acknowledge("consumer", through=2, expected_revision=1) == (2, 2)
    with pytest.raises(RepositoryConflictError):
        outbox.acknowledge("consumer", through=1, expected_revision=2)
    with pytest.raises(RepositoryConflictError):
        outbox.acknowledge("consumer", through=3, expected_revision=2)


def test_h_config_is_history_only_and_requires_human_actor(owner: WriterThread) -> None:
    row = ConfigRow(
        key="risk.test",
        version=1,
        class_tag="H",
        value_json='"0.1"',
        value_hash=content_hash("0.1"),
        actor="HUMAN",
        ts_utc_ns=1,
    )
    with pytest.raises(ValueError, match="HUMAN"):
        Repository(owner, AuditContext("AI", "config")).insert(row, event_kind="CONFIG_CHANGED")
    human = Repository(owner, AuditContext("HUMAN", "config"))
    human.insert(row, event_kind="CONFIG_CHANGED")
    with pytest.raises(ValueError, match="ROW_NOT_MUTABLE"):
        human.replace(row, expected_revision=1, event_kind="CONFIG_CHANGED")
    assert owner.call(
        lambda writer: writer.query("SELECT value_json FROM config_current WHERE key='risk.test'")
    ) == [('"0.1"',)]


def test_closed_writer_refuses_queued_work(owner: WriterThread) -> None:
    owner.close()
    with pytest.raises(WriterClosedError):
        repository(owner).insert(job(), event_kind="GUARD_JOB_CREATED")


@pytest.mark.parametrize("value", ["01", "-01", "1.0", "1e2", "NaN", "-0", "00.1", "1..2", "--1"])
def test_sql_canonical_money_check_bites_without_python_validator(
    owner: WriterThread, value: str
) -> None:
    repository(owner).insert(job(), event_kind="GUARD_JOB_CREATED")
    with pytest.raises(sqlite3.IntegrityError):
        owner.call(lambda writer: writer.execute("UPDATE guard_job SET quantity=?", (value,)))


@pytest.mark.parametrize("envelope", ["extra", "private", "unknown-field"])
def test_native_row_outer_envelope_is_refused(owner: WriterThread, envelope: str) -> None:
    row = job()
    if envelope == "unknown-field":
        vars(row)["unrecognized"] = 1
    else:
        object.__setattr__(row, "__pydantic_" + envelope + "__", {})
    with pytest.raises(ValueError, match="ROW_"):
        repository(owner).insert(row, event_kind="GUARD_JOB_CREATED")
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM audit_log")) == [(0,)]
