"""Real FULL SQL merge and audit checkpoints; no adapter or exchange sends."""

import hashlib
import json
import os
import stat
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_ejournal import physical, private_directory, safety_record
from trader.admin.audit.audit import Audit, AuditContext, AuditHead
from trader.admin.audit.replay import DAY_NS, EmergencyReplay, JournalArchive
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.journal_db import DbJournal
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.exec_journal import (
    EjKind,
    EjRow,
    JournalConflictError,
    SinkFailureError,
    ej_chain_verify,
)
from trader_domain.exec_machine import LocalAction, LocalEvidence


@pytest.fixture
def owner(tmp_path: Path) -> Iterator[WriterThread]:
    directory = tmp_path / "db"
    directory.mkdir()
    writer = WriterThread(
        core_database_settings(directory, busy_timeout_ms=500), ManualClock(1_000_000_000)
    )
    try:
        yield writer
    finally:
        writer.close()


def source(tmp_path: Path) -> bytes:
    journal = physical(private_directory(tmp_path))
    try:
        record = safety_record()
        journal.reserve(record)
        journal.mark_sent(record.key)
        journal.note(record.key, LocalEvidence(LocalAction.TX2_COMMITTED, 1))
        return journal.read_bytes()
    finally:
        journal.close()


def test_merge_twice_is_idempotent_in_real_sql_and_keeps_original_source_immutable(
    tmp_path: Path, owner: WriterThread
) -> None:
    data = source(tmp_path)
    replay = EmergencyReplay(owner, db_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    first = replay.merge("boot-one.ejl", data)
    before = owner.call(lambda writer: Audit(writer, owner.clock).verify())
    outbox_before = owner.call(
        lambda writer: writer.query("SELECT event_id,payload_json FROM event_outbox ORDER BY seq")
    )
    second = replay.merge("boot-one.ejl", data)
    assert first.verified
    assert first.audit_rows_added == 3
    assert first.dispatches_imported == 1
    assert second.audit_rows_added == second.dispatches_imported == 0
    assert second.readable_keys == frozenset({safety_record().key})
    assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == before
    assert (
        owner.call(
            lambda writer: writer.query(
                "SELECT event_id,payload_json FROM event_outbox ORDER BY seq"
            )
        )
        == outbox_before
    )
    assert owner.call(lambda writer: writer.query("SELECT state,journal_source FROM dispatch")) == [
        ("SENT", "EMERGENCY")
    ]
    assert owner.call(lambda writer: writer.query('SELECT state FROM "order"')) == [("SENT",)]
    assert ej_chain_verify(data).verified


def test_late_db_commit_coalesces_by_key_with_emergency_sent_stage(
    tmp_path: Path, owner: WriterThread
) -> None:
    data = source(tmp_path)
    journal = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    journal.reserve(safety_record(journal_source="DB"))
    result = EmergencyReplay(owner, db_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).merge(
        "boot-one.ejl", data
    )
    assert result.verified
    assert result.dispatches_imported == 0
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM dispatch")) == [(1,)]
    assert owner.call(lambda writer: writer.query("SELECT state,journal_source FROM dispatch")) == [
        ("SENT", "DB")
    ]


def test_conflicting_late_commit_is_audited_unverified_without_overwriting_dispatch(
    tmp_path: Path, owner: WriterThread
) -> None:
    data = source(tmp_path)
    DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).reserve(
        replace(safety_record(journal_source="DB"), horizon_local_ns=9_000_000_001)
    )
    before = owner.call(lambda writer: Audit(writer, owner.clock).verify())
    # Conflict is data, never overwritten or replayed into an authoritative result.
    result = EmergencyReplay(owner, db_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).merge(
        "boot-one.ejl", data
    )
    assert not result.verified
    assert result.unresolved_keys == frozenset({safety_record().key})
    assert owner.call(lambda writer: writer.query("SELECT state FROM dispatch")) == [("CREATED",)]
    assert owner.call(lambda writer: Audit(writer, owner.clock).verify()).sequence > before.sequence


def test_torn_final_row_is_not_a_chain_break_and_last_durable_mark_sent_survives(
    tmp_path: Path, owner: WriterThread
) -> None:
    data = source(tmp_path)
    meaningful = data[: data.index(b"\0")]
    torn = meaningful + b'{"ej_seq":4,'
    result = EmergencyReplay(owner, db_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).merge(
        "boot-one.ejl", torn
    )
    assert result.verified
    assert result.torn_tail
    assert owner.call(lambda writer: writer.query("SELECT state FROM dispatch")) == [("SENT",)]


def test_broken_chain_keeps_every_readable_identity_without_materializing_a_valid_dispatch(
    tmp_path: Path, owner: WriterThread
) -> None:
    data = source(tmp_path)
    lines = data[: data.index(b"\0")].splitlines()
    row = json.loads(lines[0])
    row["row_hash"] = "0" * 64
    lines[0] = json.dumps(row, sort_keys=True, separators=(",", ":")).encode("utf-8")
    broken = b"\n".join(lines) + b"\n"
    replay = EmergencyReplay(owner, db_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    first = replay.merge("boot-one.ejl", broken)
    assert not first.verified
    assert first.unresolved_keys == frozenset({safety_record().key})
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM dispatch")) == [(0,)]
    head = owner.call(lambda writer: Audit(writer, owner.clock).verify())
    second = replay.merge("boot-one.ejl", broken)
    assert second.audit_rows_added == 0
    assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == head
    payload = owner.call(
        lambda writer: writer.query(
            "SELECT payload_json FROM audit_log WHERE action='EJ_SOURCE_FENCE'"
        )
    )[0][0]
    assert isinstance(payload, str)
    assert safety_record().key.intent_id in payload
    cid = safety_record().client_id
    assert cid is not None
    assert cid in payload


def test_malformed_complete_readable_identity_is_fenced_without_inventing_missing_native_facts(
    owner: WriterThread,
) -> None:
    record = safety_record()
    torn = (
        '{"payload":{"key":{"attempt":0,"intent_id":"'
        + record.key.intent_id
        + '","purpose":"EXCESS_CLOSE","slice":0},"client_id":"'
        + str(record.client_id)
        + '"},"unclosed":0}\n'
    ).encode("utf-8")
    result = EmergencyReplay(owner, db_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).merge(
        "boot-fragment.ejl", torn
    )
    assert record.key in result.readable_keys
    assert record.key in result.unresolved_keys
    assert record.client_id in result.readable_client_ids
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM dispatch")) == [(0,)]


def test_same_file_sequence_with_different_immutable_bytes_is_not_overwritten(
    tmp_path: Path, owner: WriterThread
) -> None:
    data = source(tmp_path)
    replay = EmergencyReplay(owner, db_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    replay.merge("boot-one.ejl", data)
    head = owner.call(lambda writer: Audit(writer, owner.clock).verify())
    other_dir = private_directory(tmp_path, "other")
    journal = physical(other_dir)
    try:
        journal.reserve(safety_record(1))
        with pytest.raises(JournalConflictError):
            replay.merge("boot-one.ejl", journal.read_bytes())
        assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == head
    finally:
        journal.close()


def test_replay_rejects_caller_path_as_source_identity(owner: WriterThread) -> None:
    before = owner.call(lambda writer: Audit(writer, owner.clock).verify())
    with pytest.raises(ValueError, match="JOURNAL_INVALID_FILE_ID"):
        EmergencyReplay(owner, db_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).merge(
            "../foreign.ejl", b""
        )
    assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == before


def archive(directory: Path, owner: WriterThread, *, boot: str = "boot-two") -> JournalArchive:
    return JournalArchive(
        directory,
        owner,
        owner_uid=os.geteuid(),
        prealloc_mb=1,
        current_boot_id=boot,
        retain_days=1,
        db_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def tear_source(directory: Path, *, first: bool = False) -> bytes:
    path = directory / "boot-one.ejl"
    data = path.read_bytes()
    end = 0 if first else data.index(b"\0")
    torn = b'{"ej_seq":4,"payload":'
    raw = data[:end] + torn + bytes(len(data) - end - len(torn))
    path.write_bytes(raw)
    return raw


def test_actual_archive_closes_chain_readonly_and_is_idempotent_without_replaying_a_send(
    tmp_path: Path, owner: WriterThread
) -> None:
    original = source(tmp_path)
    directory = tmp_path / "emergency"
    inode = (directory / "boot-one.ejl").stat().st_ino
    archiver = archive(directory, owner)
    try:
        receipt = archiver.finish("boot-one.ejl")
        path = directory / "archive" / receipt.archive_name
        data = path.read_bytes()
        checked = ej_chain_verify(data)
        assert checked.verified
        assert not checked.torn_tail
        assert data[: original.index(b"\0")] == original[: original.index(b"\0")]
        assert json.loads(checked.rows[-1].payload)["state"] == "MERGED"
        assert receipt.archive_sha256 == hashlib.sha256(data).hexdigest()
        assert path.stat().st_ino == inode
        assert stat.S_IMODE(path.stat().st_mode) == 0o400
        assert not (directory / "boot-one.ejl").exists()
        before = owner.call(lambda writer: Audit(writer, owner.clock).verify())
        assert archiver.finish("boot-one.ejl") == receipt
        assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == before
        assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM dispatch")) == [(1,)]
        assert owner.call(
            lambda writer: writer.query("SELECT COUNT(*) FROM audit_log WHERE action='EJ_ARCHIVED'")
        ) == [(1,)]
    finally:
        archiver.close()


@pytest.mark.parametrize("first", [False, True], ids=["after-valid-prefix", "first-row"])
def test_torn_original_is_durable_readonly_before_only_its_incomplete_tail_is_replaced(
    tmp_path: Path, owner: WriterThread, first: bool
) -> None:
    source(tmp_path)
    directory = tmp_path / "emergency"
    original = tear_source(directory, first=first)
    archiver = archive(directory, owner)
    try:
        receipt = archiver.finish("boot-one.ejl")
        assert receipt.raw_artifact is not None
        raw_path = directory / "archive" / receipt.raw_artifact
        assert raw_path.read_bytes() == original
        assert stat.S_IMODE(raw_path.stat().st_mode) == 0o400
        checked = ej_chain_verify((directory / "archive" / receipt.archive_name).read_bytes())
        assert checked.verified
        assert not checked.torn_tail
        marker = json.loads(checked.rows[-1].payload)
        assert marker["torn_bytes"] == len(b'{"ej_seq":4,"payload":')
        assert marker["torn_sha256"] == hashlib.sha256(b'{"ej_seq":4,"payload":').hexdigest()
        order = owner.call(
            lambda writer: writer.query(
                "SELECT action FROM audit_log WHERE action IN "
                "('EJ_TORN_CAPTURE','EJ_ARCHIVE_PREPARE','EJ_ARCHIVED') ORDER BY seq"
            )
        )
        assert order == [("EJ_TORN_CAPTURE",), ("EJ_ARCHIVE_PREPARE",), ("EJ_ARCHIVED",)]
        before = owner.call(lambda writer: Audit(writer, owner.clock).verify())
        assert archiver.finish("boot-one.ejl") == receipt
        assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == before
    finally:
        archiver.close()


def test_capture_fsync_failure_refuses_before_touching_original_tail(
    tmp_path: Path, owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    source(tmp_path)
    directory = tmp_path / "emergency"
    original = tear_source(directory)
    source_inode = (directory / "boot-one.ejl").stat().st_ino
    archiver = archive(directory, owner)
    native = os.fsync

    def fail_copy(fd: int) -> None:
        if stat.S_ISREG(os.fstat(fd).st_mode) and os.fstat(fd).st_ino != source_inode:
            raise OSError("synthetic raw capture fsync refused")
        native(fd)

    monkeypatch.setattr(os, "fsync", fail_copy)
    try:
        with pytest.raises(OSError, match="synthetic raw capture fsync refused"):
            archiver.finish("boot-one.ejl")
        assert (directory / "boot-one.ejl").read_bytes() == original
        assert owner.call(
            lambda writer: writer.query(
                "SELECT COUNT(*) FROM audit_log WHERE action IN "
                "('EJ_TORN_CAPTURE','EJ_ARCHIVE_PREPARE','EJ_ARCHIVED')"
            )
        ) == [(0,)]
    finally:
        archiver.close()


def test_capture_audit_failure_keeps_raw_artifact_and_original_before_marker(
    tmp_path: Path, owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    source(tmp_path)
    directory = tmp_path / "emergency"
    original = tear_source(directory)
    archiver = archive(directory, owner)
    native = AuditLog.append_pending

    def fail_capture(
        self: AuditLog, action: str, payload: object, context: AuditContext, **kwargs: str | None
    ) -> AuditHead:
        if action == "EJ_TORN_CAPTURE":
            raise OSError("synthetic capture audit refused")
        return native(self, action, payload, context, **kwargs)

    monkeypatch.setattr(AuditLog, "append_pending", fail_capture)
    try:
        with pytest.raises(OSError, match="synthetic capture audit refused"):
            archiver.finish("boot-one.ejl")
        assert (directory / "boot-one.ejl").read_bytes() == original
        copies = list((directory / "archive").glob("*.raw-*.ejl"))
        assert len(copies) == 1
        assert copies[0].read_bytes() == original
        assert stat.S_IMODE(copies[0].stat().st_mode) == 0o400
        monkeypatch.undo()
        assert archiver.finish("boot-one.ejl").raw_artifact == copies[0].name
    finally:
        archiver.close()


def test_marker_fsync_failure_has_no_archive_receipt_and_resumes_from_real_sql_lineage(
    tmp_path: Path, owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    source(tmp_path)
    directory = tmp_path / "emergency"
    original = tear_source(directory)
    source_inode = (directory / "boot-one.ejl").stat().st_ino
    archiver = archive(directory, owner)
    native = os.fsync

    def fail_marker(fd: int) -> None:
        if os.fstat(fd).st_ino == source_inode:
            raise OSError("synthetic marker fsync refused")
        native(fd)

    monkeypatch.setattr(os, "fsync", fail_marker)
    try:
        with pytest.raises(OSError, match="synthetic marker fsync refused"):
            archiver.finish("boot-one.ejl")
        assert owner.call(
            lambda writer: writer.query("SELECT COUNT(*) FROM audit_log WHERE action='EJ_ARCHIVED'")
        ) == [(0,)]
        copies = list((directory / "archive").glob("*.raw-*.ejl"))
        assert copies[0].read_bytes() == original
        monkeypatch.undo()
        archiver.finish("boot-one.ejl")
        assert owner.call(
            lambda writer: writer.query(
                "SELECT COUNT(*) FROM audit_log WHERE action='EJ_ARCHIVE_PREPARE'"
            )
        ) == [(1,)]
        assert owner.call(
            lambda writer: writer.query("SELECT COUNT(*) FROM audit_log WHERE action='EJ_ARCHIVED'")
        ) == [(1,)]
    finally:
        archiver.close()


@pytest.mark.parametrize("boundary", ["copy-link", "archive-link", "archive-chmod"])
def test_actual_copy_and_archive_publish_interruptions_resume_without_overwriting_foreign_files(
    tmp_path: Path, owner: WriterThread, monkeypatch: pytest.MonkeyPatch, boundary: str
) -> None:
    source(tmp_path)
    directory = tmp_path / "emergency"
    if boundary == "copy-link":
        tear_source(directory)
    archiver = archive(directory, owner)
    native_unlink = os.unlink
    native_chmod = os.fchmod
    inode = (directory / "boot-one.ejl").stat().st_ino

    def fail_unlink(path: str, *, dir_fd: int | None = None) -> None:
        if (boundary == "copy-link" and str(path).startswith(".copy-")) or (
            boundary == "archive-link" and str(path) == "boot-one.ejl"
        ):
            raise OSError("synthetic publish interruption")
        native_unlink(path, dir_fd=dir_fd)

    def fail_chmod(fd: int, mode: int) -> None:
        if boundary == "archive-chmod" and os.fstat(fd).st_ino == inode:
            raise OSError("synthetic publish interruption")
        native_chmod(fd, mode)

    monkeypatch.setattr(os, "unlink", fail_unlink)
    monkeypatch.setattr(os, "fchmod", fail_chmod)
    try:
        with pytest.raises(OSError, match="synthetic publish interruption"):
            archiver.finish("boot-one.ejl")
        monkeypatch.undo()
        receipt = archiver.finish("boot-one.ejl")
        assert stat.S_IMODE((directory / "archive" / receipt.archive_name).stat().st_mode) == 0o400
        assert not list((directory / "archive").glob(".copy-*.pending"))
        assert owner.call(
            lambda writer: writer.query("SELECT COUNT(*) FROM audit_log WHERE action='EJ_ARCHIVED'")
        ) == [(1,)]
    finally:
        archiver.close()


def test_archive_collision_preserves_foreign_target_and_source(
    tmp_path: Path, owner: WriterThread
) -> None:
    original = source(tmp_path)
    directory = tmp_path / "emergency"
    archiver = archive(directory, owner)
    target = directory / "archive/boot-one.merged.ejl"
    target.write_bytes(b"foreign fixture")
    target.chmod(0o400)
    try:
        with pytest.raises(SinkFailureError, match="ARCHIVE_COLLISION"):
            archiver.finish("boot-one.ejl")
        assert target.read_bytes() == b"foreign fixture"
        assert (directory / "boot-one.ejl").read_bytes() == original
    finally:
        archiver.close()


def test_archive_refuses_the_current_boot_without_reading_or_claiming_it_merged(
    tmp_path: Path, owner: WriterThread
) -> None:
    source(tmp_path)
    directory = tmp_path / "emergency"
    archiver = archive(directory, owner, boot="boot-one")
    before = owner.call(lambda writer: Audit(writer, owner.clock).verify())
    try:
        with pytest.raises(SinkFailureError, match="CURRENT_BOOT"):
            archiver.finish("boot-one.ejl")
        assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == before
    finally:
        archiver.close()


def test_expired_owned_archives_prune_on_later_run_but_never_unknown_or_current_files(
    tmp_path: Path, owner: WriterThread
) -> None:
    source(tmp_path)
    directory = tmp_path / "emergency"
    tear_source(directory)
    archiver = archive(directory, owner)
    receipt = archiver.finish("boot-one.ejl")
    cast("ManualClock", owner.clock).advance_ns(2 * DAY_NS)
    assert archiver.prune() == ()  # Never in the operation/run that merged it.
    archiver.close()
    unknown = directory / "archive/foreign.ejl"
    unknown.write_bytes(b"preserve unknown")
    current = directory / "boot-three.ejl"
    current.write_bytes(b"preserve current")
    later = archive(directory, owner, boot="boot-three")
    try:
        assert later.prune() == (receipt.archive_name,)
        assert unknown.read_bytes() == b"preserve unknown"
        assert current.read_bytes() == b"preserve current"
        assert receipt.raw_artifact is not None
        assert not (directory / "archive" / receipt.raw_artifact).exists()
        assert later.prune() == ()
    finally:
        later.close()


def test_tampered_or_unexplained_missing_archive_never_becomes_a_pruned_receipt(
    tmp_path: Path, owner: WriterThread
) -> None:
    source(tmp_path)
    directory = tmp_path / "emergency"
    archiver = archive(directory, owner)
    receipt = archiver.finish("boot-one.ejl")
    archiver.close()
    cast("ManualClock", owner.clock).advance_ns(2 * DAY_NS)
    target = directory / "archive" / receipt.archive_name
    later = archive(directory, owner, boot="boot-three")
    try:
        target.chmod(0o600)
        target.write_bytes(b"foreign replacement")
        target.chmod(0o400)
        with pytest.raises(SinkFailureError):
            later.prune()
        assert target.read_bytes() == b"foreign replacement"
        target.unlink()
        with pytest.raises(SinkFailureError, match="UNEXPLAINED_ABSENCE"):
            later.prune()
        assert owner.call(
            lambda writer: writer.query(
                "SELECT COUNT(*) FROM audit_log WHERE action='EJ_ARCHIVE_PRUNED'"
            )
        ) == [(0,)]
    finally:
        later.close()


def test_empty_boot_files_with_identical_bytes_do_not_collide_in_sql_archive_identity(
    tmp_path: Path, owner: WriterThread
) -> None:
    directory = private_directory(tmp_path)
    first = physical(directory, "boot-a")
    first.close()
    second = physical(directory, "boot-b")
    second.close()
    archiver = archive(directory, owner)
    try:
        left = archiver.finish("boot-a.ejl")
        right = archiver.finish("boot-b.ejl")
        assert left.source_sha256 == right.source_sha256
        assert left.archive_name != right.archive_name
        assert left.audit_sequence != right.audit_sequence
    finally:
        archiver.close()


def test_archive_resumes_a_fresh_copy_without_removing_an_unknown_pending_name(
    tmp_path: Path, owner: WriterThread
) -> None:
    source(tmp_path)
    directory = tmp_path / "emergency"
    original = tear_source(directory)
    archiver = archive(directory, owner)
    unknown = (
        directory
        / "archive"
        / (".copy-" + hashlib.sha256(original).hexdigest()[:16] + "-0-1.pending")
    )
    unknown.write_bytes(b"unknown old operation")
    unknown.chmod(0o600)
    try:
        receipt = archiver.finish("boot-one.ejl")
        assert receipt.raw_artifact is not None
        assert (directory / "archive" / receipt.raw_artifact).read_bytes() == original
        assert unknown.read_bytes() == b"unknown old operation"
    finally:
        archiver.close()


def test_physical_writer_leaves_bounded_space_for_real_merged_line_after_record_limit(
    tmp_path: Path, owner: WriterThread
) -> None:
    directory = private_directory(tmp_path)
    capacity = 1024 * 1024
    empty = EjRow.seal(
        ej_seq=1,
        ts_utc_ns=1_000_000_000,
        kind=EjKind.STATE,
        actor="SYSTEM",
        ref="fixture",
        payload=b'{"synthetic_padding":""}',
        prev_hash="0" * 64,
    )
    end = capacity - 4096 - 1
    padding = end - len(empty.encode()) - 1
    row = EjRow.seal(
        ej_seq=1,
        ts_utc_ns=1_000_000_000,
        kind=EjKind.STATE,
        actor="SYSTEM",
        ref="fixture",
        payload=(b'{"synthetic_padding":"' + b"x" * padding + b'"}'),
        prev_hash="0" * 64,
    )
    data = row.encode() + b"\n" + bytes(capacity - end)
    assert len(data) == capacity
    target = directory / "boot-one.ejl"
    target.write_bytes(data)
    target.chmod(0o600)
    journal = physical(directory)
    try:
        with pytest.raises(SinkFailureError, match="PREALLOCATION_FULL"):
            journal.reserve(safety_record())
        assert journal.read_bytes() == data
    finally:
        journal.close()
    archiver = archive(directory, owner)
    try:
        receipt = archiver.finish("boot-one.ejl")
        checked = ej_chain_verify((directory / "archive" / receipt.archive_name).read_bytes())
        assert checked.verified
        assert len(checked.rows) == 2
        assert json.loads(checked.rows[-1].payload)["state"] == "MERGED"
    finally:
        archiver.close()


def test_archive_operation_identity_is_persisted_in_real_audit_input_reference(
    tmp_path: Path, owner: WriterThread
) -> None:
    source(tmp_path)
    directory = tmp_path / "emergency"
    tear_source(directory)
    first = archive(directory, owner)
    try:
        first.finish("boot-one.ejl")
        rows = owner.call(
            lambda writer: writer.query(
                "SELECT action,input_ref FROM audit_log WHERE action IN "
                "('EJ_TORN_CAPTURE','EJ_ARCHIVE_PREPARE','EJ_ARCHIVED') ORDER BY seq"
            )
        )
        assert [row[0] for row in rows] == ["EJ_TORN_CAPTURE", "EJ_ARCHIVE_PREPARE", "EJ_ARCHIVED"]
        refs = [row[1] for row in rows]
        assert all(type(value) is str and len(value) == 64 for value in refs)
        assert len(set(refs)) == 1
        before = owner.call(lambda writer: Audit(writer, owner.clock).verify())
        first.finish("boot-one.ejl")
        assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == before
    finally:
        first.close()
    cast("ManualClock", owner.clock).advance_ns(2 * DAY_NS)
    later = archive(directory, owner, boot="boot-three")
    try:
        assert later.prune() == ("boot-one.merged.ejl",)
        after = owner.call(lambda writer: Audit(writer, owner.clock).verify())
        assert later.prune() == ()
        assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == after
        rows = owner.call(
            lambda writer: writer.query(
                "SELECT input_ref FROM audit_log WHERE action IN "
                "('EJ_ARCHIVE_PRUNE_PREPARE','EJ_ARCHIVE_PRUNED') ORDER BY seq"
            )
        )
        assert len(rows) == 2
        assert all(row[0] == refs[0] for row in rows)
    finally:
        later.close()
