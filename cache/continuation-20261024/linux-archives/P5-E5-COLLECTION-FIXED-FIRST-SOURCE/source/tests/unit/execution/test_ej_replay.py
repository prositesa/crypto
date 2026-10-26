"""Real FULL SQL merge and audit checkpoints; no adapter or exchange sends."""

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from tests.unit.execution.test_ejournal import physical, private_directory, safety_record
from trader.admin.audit.audit import Audit
from trader.admin.audit.replay import EmergencyReplay
from trader.store import core_database_settings
from trader.store.journal_db import DbJournal
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.exec_journal import JournalConflictError, ej_chain_verify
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
    replay = EmergencyReplay(owner, db_timeout_ms=500)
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
    journal = DbJournal(owner, timeout_ms=500)
    journal.reserve(safety_record(journal_source="DB"))
    result = EmergencyReplay(owner, db_timeout_ms=500).merge("boot-one.ejl", data)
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
    DbJournal(owner, timeout_ms=500).reserve(
        replace(safety_record(journal_source="DB"), horizon_local_ns=9_000_000_001)
    )
    before = owner.call(lambda writer: Audit(writer, owner.clock).verify())
    # Conflict is data, never overwritten or replayed into an authoritative result.
    result = EmergencyReplay(owner, db_timeout_ms=500).merge("boot-one.ejl", data)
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
    result = EmergencyReplay(owner, db_timeout_ms=500).merge("boot-one.ejl", torn)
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
    replay = EmergencyReplay(owner, db_timeout_ms=500)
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
    result = EmergencyReplay(owner, db_timeout_ms=500).merge("boot-fragment.ejl", torn)
    assert record.key in result.readable_keys
    assert record.key in result.unresolved_keys
    assert record.client_id in result.readable_client_ids
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM dispatch")) == [(0,)]


def test_same_file_sequence_with_different_immutable_bytes_is_not_overwritten(
    tmp_path: Path, owner: WriterThread
) -> None:
    data = source(tmp_path)
    replay = EmergencyReplay(owner, db_timeout_ms=500)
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
        EmergencyReplay(owner, db_timeout_ms=500).merge("../foreign.ejl", b"")
    assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == before
