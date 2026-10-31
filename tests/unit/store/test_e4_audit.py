"""Audit tamper/rollback/append-only and fsynced external per-file anchor evidence."""

import hashlib
import os
import sqlite3
import stat
from pathlib import Path

import pytest

from tests.unit.store.e4_support import job, repository
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - pytest fixture registration
from trader.admin.audit import anchor
from trader.admin.audit.anchor import Anchor
from trader.admin.audit.audit import Audit, AuditContext, AuditIntegrityError
from trader.store import StatementRefusedError, Store, WriterConnection, core_database_settings
from trader.store.migrate import migrate, paper_database_settings
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import GENESIS_HASH, canonical_json


def test_audit_hash_uses_previous_raw_digest_and_exact_canonical_body(owner: WriterThread) -> None:
    head = owner.call(
        lambda writer: Audit(writer, owner.clock).append(
            "ONE", {"v": "synthetic"}, AuditContext("HUMAN", "test", RiskBook.LIVE)
        )
    )
    body = {
        "seq": 1,
        "database_name": "core.db",
        "book": "LIVE",
        "ts_utc_ns": owner.clock.now_utc_ns(),
        "ts_ns": owner.clock.now_utc_ns(),
        "actor": "HUMAN",
        "component": "test",
        "user": None,
        "ai_provider": None,
        "ai_model": None,
        "action": "ONE",
        "input_ref": None,
        "decision": None,
        "risk_result": None,
        "execution_result": None,
        "risk_record_hash": None,
        "payload": {"v": "synthetic"},
    }
    assert (
        head.row_hash
        == hashlib.sha256(
            bytes.fromhex(GENESIS_HASH) + canonical_json(body).encode("ascii")
        ).hexdigest()
    )
    assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == head


@pytest.mark.parametrize(
    "statement", ["UPDATE audit_log SET action='forged'", "DELETE FROM audit_log"]
)
def test_audit_triggers_and_authorizer_both_refuse_mutation(
    owner: WriterThread, statement: str
) -> None:
    owner.call(
        lambda writer: Audit(writer, owner.clock).append("ONE", {}, AuditContext("SYSTEM", "test"))
    )
    with pytest.raises((sqlite3.DatabaseError, StatementRefusedError)):
        owner.call(lambda writer: writer.execute(statement))
    owner.call(lambda writer: writer.execute("DROP TRIGGER audit_log_no_update"))
    owner.call(lambda writer: writer.execute("DROP TRIGGER audit_log_no_delete"))
    with pytest.raises(StatementRefusedError, match="refused"):
        owner.call(lambda writer: writer.execute(statement))
    assert owner.call(lambda writer: Audit(writer, owner.clock).verify().sequence) == 1


def test_gap_or_bad_payload_never_verifies(owner: WriterThread) -> None:
    def corrupt(writer: WriterConnection) -> None:
        writer.execute("DROP TRIGGER audit_gap_free")
        writer.execute(
            (
                "INSERT INTO audit_log(seq,database_name,ts_utc_ns,ts_ns,actor,com"
                "ponent,action,payload_json,payload_hash,prev_hash,row_hash) VALUE"
                "S(2,'core.db',1,1,'SYSTEM','test','forged','{}',?,?,?)"
            ),
            ("0" * 64, "0" * 64, "1" * 64),
        )

    owner.call(corrupt)
    with pytest.raises(AuditIntegrityError):
        owner.call(lambda writer: Audit(writer, owner.clock).verify())


@pytest.mark.parametrize("column", ["action", "row_hash"])
def test_tampered_head_row_body_or_hash_never_verifies(owner: WriterThread, column: str) -> None:
    """The last row has no successor link: only its own row_hash check can see a rewrite."""

    def append(action: str) -> None:
        owner.call(
            lambda writer: Audit(writer, owner.clock).append(
                action, {"v": action}, AuditContext("SYSTEM", "test.head_tamper")
            )
        )

    append("ONE")
    append("TWO")
    head = owner.call(lambda writer: Audit(writer, owner.clock).verify())
    assert head.sequence == 2
    # An independent SQLite connection has no Store WriterAuthorizer; dropping the
    # append-only trigger models raw-file tampering of the newest (unlinked) row.
    raw = sqlite3.connect(owner.settings.path, timeout=1, autocommit=True)
    try:
        raw.execute("DROP TRIGGER audit_log_no_update")
        if column == "action":
            raw.execute("UPDATE audit_log SET action='forged' WHERE seq=2")
        else:
            raw.execute("UPDATE audit_log SET row_hash=? WHERE seq=2", ("1" * 64,))
        assert raw.execute("SELECT COUNT(*) FROM audit_log").fetchall() == [(2,)]
    finally:
        raw.close()
    with pytest.raises(AuditIntegrityError, match=r"^AUDIT_ROW_CHANGED$"):
        owner.call(lambda writer: Audit(writer, owner.clock).verify())


def test_paper_chain_is_separate_and_cannot_name_live(data_dir: Path, clock: ManualClock) -> None:
    with Store(clock) as store:
        writer = store.open_writer(paper_database_settings(data_dir, busy_timeout_ms=500))
        migrate(writer, clock)
        audit = Audit(writer, clock)
        assert audit.head().database_name == "paper.db"
        assert audit.head().sequence == 0
        with pytest.raises(AuditIntegrityError, match="PAPER"):
            audit.append("BAD", {}, AuditContext("SYSTEM", "test", RiskBook.LIVE))
        assert (
            audit.append("PAPER", {}, AuditContext("SYSTEM", "test", RiskBook.PAPER)).sequence == 1
        )


def test_external_anchor_is_real_fsynced_bytes_bound_to_database_head(
    owner: WriterThread, tmp_path: Path
) -> None:
    directory = tmp_path / "anchors"
    directory.mkdir(mode=0o700)
    repository(owner).insert(job(), event_kind="GUARD_JOB_CREATED")
    synced: list[tuple[int, int, bool, int]] = []
    native_fsync = os.fsync
    # fsync runs on the writer thread; an independent reader observes committed SQL.
    raw = sqlite3.connect(owner.settings.path, timeout=1, autocommit=True, check_same_thread=False)

    def witness(fd: int) -> None:
        info = os.fstat(fd)
        rows = raw.execute("SELECT COUNT(*) FROM audit_anchor").fetchall()
        synced.append((info.st_dev, info.st_ino, stat.S_ISDIR(info.st_mode), rows[0][0]))
        native_fsync(fd)

    try:
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(os, "fsync", witness)
            receipt = Anchor(owner, directory).save()
    finally:
        raw.close()
    path = directory / "core.db.audit-anchor.jsonl"
    file_info, directory_info = path.stat(), directory.stat()
    # Both the anchor file inode and its parent directory entry are fsynced, in that
    # order, while no audit_anchor SQL receipt exists yet (evidence before receipt).
    assert synced == [
        (file_info.st_dev, file_info.st_ino, False, 0),
        (directory_info.st_dev, directory_info.st_ino, True, 0),
    ]
    data = path.read_bytes()
    assert receipt.sequence == 1
    assert receipt.database_name == "core.db"
    assert hashlib.sha256(data).hexdigest() == receipt.file_sha256
    assert owner.call(
        lambda writer: writer.query(
            "SELECT anchored_seq,anchored_hash,file_sha256 FROM audit_anchor"
        )
    ) == [(1, receipt.row_hash, receipt.file_sha256)]
    assert (directory / "core.db.audit-anchor.jsonl").stat().st_mode & 0o077 == 0


def test_anchor_detects_a_swapped_database_history_and_writes_no_receipt(
    tmp_path: Path, clock: ManualClock
) -> None:
    """Every carried anchor line must still name this database's own audit row hash."""
    directory = tmp_path / "anchors"
    directory.mkdir(mode=0o700)
    first_dir, second_dir = tmp_path / "first", tmp_path / "second"
    first_dir.mkdir()
    second_dir.mkdir()
    first = WriterThread(core_database_settings(first_dir, busy_timeout_ms=500), clock)
    try:
        first.call(
            lambda writer: Audit(writer, first.clock).append(
                "FIRST_HISTORY", {"v": "first"}, AuditContext("SYSTEM", "test.anchor")
            )
        )
        receipt = Anchor(first, directory).save()
        assert receipt.sequence == 1
    finally:
        first.close()
    path = directory / "core.db.audit-anchor.jsonl"
    anchored = path.read_bytes()
    second = WriterThread(core_database_settings(second_dir, busy_timeout_ms=500), clock)
    try:
        second.call(
            lambda writer: Audit(writer, second.clock).append(
                "SECOND_HISTORY", {"v": "second"}, AuditContext("SYSTEM", "test.anchor")
            )
        )
        head = second.call(lambda writer: Audit(writer, second.clock).verify())
        # Same file name, same sequence, a different database history: never re-anchored.
        assert head.sequence == receipt.sequence
        assert head.row_hash != receipt.row_hash
        with pytest.raises(AuditIntegrityError, match=r"^ANCHOR_DATABASE_HISTORY_CHANGED$"):
            Anchor(second, directory).save()
        assert second.call(lambda writer: writer.query("SELECT COUNT(*) FROM audit_anchor")) == [
            (0,)
        ]
        assert second.call(lambda writer: Audit(writer, second.clock).verify()) == head
    finally:
        second.close()
    assert path.read_bytes() == anchored


def test_anchor_refuses_symlink_and_partial_file_without_sql_ack(
    owner: WriterThread, tmp_path: Path
) -> None:
    directory = tmp_path / "anchors"
    directory.mkdir(mode=0o700)
    victim = tmp_path / "unrelated"
    victim.write_bytes(b"untouched")
    path = directory / "core.db.audit-anchor.jsonl"
    path.symlink_to(victim)
    with pytest.raises(OSError, match=r"symbolic|Too many"):
        Anchor(owner, directory).save()
    assert victim.read_bytes() == b"untouched"
    path.unlink()
    path.write_bytes(b'{"partial":')
    path.chmod(0o600)
    with pytest.raises(AuditIntegrityError, match="PARTIAL"):
        Anchor(owner, directory).save()
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM audit_anchor")) == [(0,)]


@pytest.mark.parametrize("stage", ["directory", "append"])
def test_anchor_primary_crash_survives_owned_cleanup_close_error(
    stage: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[int] = []
    target: list[int] = []
    native_open, native_close = os.open, os.close

    def tracked_open(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        fd = native_open(path, flags, mode, dir_fd=dir_fd)
        opened.append(fd)
        return fd

    def fail_check(fd: int) -> None:
        target.append(fd)
        raise KeyboardInterrupt("SYNTHETIC_PRIMARY_CRASH")

    def fail_write(fd: int, data: bytes | memoryview) -> int:
        assert data
        target.append(fd)
        raise KeyboardInterrupt("SYNTHETIC_PRIMARY_CRASH")

    def closing(fd: int) -> None:
        native_close(fd)
        if fd in target:
            raise OSError("SYNTHETIC_CLEANUP_CLOSE_ERROR_AFTER_REAL_CLOSE")

    monkeypatch.setattr(os, "open", tracked_open)
    monkeypatch.setattr(os, "close", closing)
    if stage == "directory":
        monkeypatch.setattr(anchor, "_check_directory", fail_check)
    else:
        monkeypatch.setattr(os, "write", fail_write)

    def action() -> object:
        if stage == "directory":
            return anchor._directory(tmp_path)
        return anchor._append(tmp_path, "core.db", 0, GENESIS_HASH, 1, lambda _: GENESIS_HASH)

    with pytest.raises(KeyboardInterrupt, match="SYNTHETIC_PRIMARY_CRASH"):
        action()
    assert len(target) == 1
    assert opened
    for fd in set(opened):
        with pytest.raises(OSError, match=r"\[Errno 9\]"):
            os.fstat(fd)


def test_anchor_directory_success_returns_still_owned_open_descriptor(tmp_path: Path) -> None:
    descriptor = anchor._directory(tmp_path)
    try:
        assert os.fstat(descriptor).st_ino == tmp_path.stat().st_ino
    finally:
        os.close(descriptor)


def test_anchor_traversal_close_error_does_not_leak_new_child(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[int] = []
    native_open, native_close = os.open, os.close
    first = True

    def tracked_open(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        fd = native_open(path, flags, mode, dir_fd=dir_fd)
        opened.append(fd)
        return fd

    def closing(fd: int) -> None:
        nonlocal first
        native_close(fd)
        if first:
            first = False
            raise OSError("SYNTHETIC_TRAVERSAL_CLOSE_ERROR")

    monkeypatch.setattr(os, "open", tracked_open)
    monkeypatch.setattr(os, "close", closing)
    with pytest.raises(OSError, match="SYNTHETIC_TRAVERSAL_CLOSE_ERROR"):
        anchor._directory(tmp_path)
    assert len(opened) >= 2
    for fd in set(opened):
        with pytest.raises(OSError, match=r"\[Errno 9\]"):
            os.fstat(fd)
