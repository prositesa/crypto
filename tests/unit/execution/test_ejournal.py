"""Real E5 filesystem writes, safety routing and bounded single-writer waits."""

import errno
import hashlib
import json
import os
import stat
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import cast

import pytest

from tests.unit.execution.test_journal_model import make_record as ordinary_record
from tests.unit.execution.test_journal_model import wire_json
from trader.execution import ejournal
from trader.execution.ejournal import EmergencyJournal, JournalChain
from trader.execution.volatile import VolatileJournal
from trader.store import core_database_settings
from trader.store.journal_db import DbJournal
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.exec_journal import (
    DispatchRecord,
    JournalConflictError,
    JournalSink,
    JournalSource,
    SinkFailureError,
    ej_chain_verify,
    ej_replay,
)
from trader_domain.exec_machine import LocalAction, LocalEvidence
from trader_domain.guard_wire import GateOrigin


def safety_record(seed: int = 0, /, **changes: object) -> DispatchRecord:
    base = ordinary_record(seed)
    key = DispatchKey(base.key.intent_id, DispatchPurpose.EXCESS_CLOSE, 0, 0)
    cid = changes.get(
        "client_id", client_id(key, ClientIdRole.XSC, BookLetter.LIVE, base.scope.segment, 0)
    )
    request = json.loads(base.canonical_request)
    request["client_id"] = cid
    request["params"]["reduceOnly"] = True
    request["params"]["side"] = "SELL"
    values: dict[str, object] = {
        "key": key,
        "client_id": cid,
        "canonical_request": wire_json(request),
        "request_hash": hashlib.sha256(wire_json(request)).hexdigest(),
        "reduce_only": True,
        "origin": GateOrigin.SYSTEM,
        "safety_exit": True,
        "side": Side.SELL,
        "journal_source": "EMERGENCY",
    }
    values.update(changes)
    return ordinary_record(seed, **values)


def private_directory(tmp_path: Path, name: str = "emergency") -> Path:
    directory = tmp_path / name
    directory.mkdir(mode=0o700)
    return directory


def physical(directory: Path, boot: str = "boot-one", *, spares: int = 0) -> EmergencyJournal:
    return EmergencyJournal(
        directory,
        boot,
        ManualClock(1_000_000_000),
        owner_uid=os.geteuid(),
        prealloc_mb=1,
        spare_files=spares,
    )


class FaultSink:
    def __init__(self, name: JournalSource) -> None:
        self.name = name
        self.calls: list[str] = []
        self.records: dict[DispatchKey, DispatchRecord] = {}
        self.sent: set[DispatchKey] = set()
        self.fail: str | None = None

    def reserve(self, rec: DispatchRecord) -> None:
        self.calls.append("reserve")
        if self.fail == "reserve":
            raise SinkFailureError("TEST_RESERVE_FAILED")
        old = self.records.get(rec.key)
        if old is not None and old != rec:
            raise JournalConflictError("TEST_KEY_CONFLICT")
        if any(
            row.key != rec.key and row.client_id == rec.client_id for row in self.records.values()
        ):
            raise JournalConflictError("TEST_CLIENT_CONFLICT")
        self.records[rec.key] = rec

    def mark_sent(self, key: DispatchKey) -> None:
        if self.fail == "mark_sent":
            raise SinkFailureError("TEST_SENT_FAILED")
        if key not in self.records:
            raise JournalConflictError("TEST_UNRESERVED_KEY")
        self.sent.add(key)

    def note(self, key: DispatchKey, _evidence: object) -> None:
        if self.fail == "note":
            raise SinkFailureError("TEST_NOTE_FAILED")
        if key not in self.records:
            raise JournalConflictError("TEST_UNRESERVED_KEY")

    def load_keys(self) -> tuple[DispatchKey, ...]:
        return tuple(self.records)


def chain(
    db: FaultSink,
    emergency: object,
    volatile: object,
    clock: ManualClock | None = None,
    *,
    emergency_open: bool = False,
) -> JournalChain:
    return JournalChain(
        db,
        cast("JournalSink", emergency),
        cast("JournalSink", volatile),
        clock or ManualClock(1_000_000_000),
        db_retry_s=30,
        emergency_open=emergency_open,
        observe=lambda _event, _record: None,
    )


def test_reserve_and_mark_sent_are_real_fsynced_chain_before_a_send_witness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = private_directory(tmp_path)
    journal = physical(directory)
    events: list[str] = []
    native = os.fsync
    inode = (directory / "boot-one.ejl").stat().st_ino

    def fsync(fd: int) -> None:
        native(fd)
        if os.fstat(fd).st_ino == inode:
            events.append("fsync")

    monkeypatch.setattr(ejournal.os, "fsync", fsync)
    try:
        record = safety_record()
        journal.reserve(record)
        journal.mark_sent(record.key)
        events.append("send-witness-only")
        assert events == ["fsync", "fsync", "send-witness-only"]
        rows = ej_chain_verify(journal.read_bytes())
        assert rows.verified
        assert not rows.torn_tail
        assert [row.kind.value for row in rows.rows] == ["INTENT", "DISPATCH"]
        assert (directory / "boot-one.ejl").stat().st_size == 1024 * 1024
        assert stat.S_IMODE(directory.stat().st_mode) == 0o700
        assert stat.S_IMODE((directory / "boot-one.ejl").stat().st_mode) == 0o600
    finally:
        journal.close()


def test_reopen_is_key_idempotent_and_does_not_rewrite_previous_rows(tmp_path: Path) -> None:
    directory = private_directory(tmp_path)
    journal = physical(directory)
    record = safety_record()
    journal.reserve(record)
    journal.mark_sent(record.key)
    before = journal.read_bytes()
    journal.close()
    reopened = physical(directory)
    try:
        reopened.reserve(record)
        reopened.mark_sent(record.key)
        assert reopened.read_bytes() == before
        assert tuple(reopened.load_keys()) == (record.key,)
        assert ej_replay(before).dispatches[0].marked_sent
    finally:
        reopened.close()


def test_torn_tail_refuses_append_and_preserves_every_original_byte(tmp_path: Path) -> None:
    directory = private_directory(tmp_path)
    journal = physical(directory)
    journal.reserve(safety_record())
    data = journal.read_bytes()
    end = data.index(b"\0")
    journal.close()
    target = directory / "boot-one.ejl"
    with target.open("r+b") as stream:
        stream.seek(end)
        stream.write(b'{"ej_seq":2,')
    before = target.read_bytes()
    assert ej_chain_verify(before).torn_tail
    with pytest.raises(SinkFailureError):
        physical(directory)
    assert target.read_bytes() == before


@pytest.mark.parametrize("kind", ["directory_mode", "file_mode", "symlink", "hardlink", "fifo"])
def test_unsafe_file_or_directory_refuses_without_following_or_blocking(
    tmp_path: Path, kind: str
) -> None:
    directory = private_directory(tmp_path)
    target = directory / "boot-one.ejl"
    if kind == "directory_mode":
        directory.chmod(0o755)
    elif kind == "symlink":
        outside = tmp_path / "outside"
        outside.write_bytes(b"held")
        target.symlink_to(outside)
    elif kind == "fifo":
        os.mkfifo(target, 0o600)
    else:
        target.write_bytes(b"held")
        target.chmod(0o644 if kind == "file_mode" else 0o600)
        if kind == "hardlink":
            os.link(target, directory / "other")
    with pytest.raises(SinkFailureError):
        physical(directory)
    if kind == "symlink":
        assert (tmp_path / "outside").read_bytes() == b"held"


def test_live_journal_flock_prevents_a_second_writer(tmp_path: Path) -> None:
    directory = private_directory(tmp_path)
    journal = physical(directory)
    try:
        with pytest.raises(SinkFailureError):
            physical(directory, "boot-two")
    finally:
        journal.close()


def test_preallocated_spare_is_adopted_when_new_active_allocation_is_full(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = private_directory(tmp_path)
    first = physical(directory, spares=1)
    first.close()
    spare_inode = (directory / ".spare-0.ejl").stat().st_ino

    def full(_fd: int, _offset: int, _length: int) -> None:
        raise OSError(errno.ENOSPC, "synthetic allocation full")

    monkeypatch.setattr(ejournal.os, "posix_fallocate", full)
    next_boot = physical(directory, "boot-two", spares=1)
    try:
        next_boot.reserve(safety_record())
        assert (directory / "boot-two.ejl").stat().st_ino == spare_inode
        assert not next_boot.spares_ready
        assert ej_chain_verify(next_boot.read_bytes()).verified
    finally:
        next_boot.close()


def test_fsync_refusal_prevents_mark_sent_but_keeps_readable_key_fenced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    journal = physical(private_directory(tmp_path))
    record = safety_record()

    def fail(_fd: int) -> None:
        raise OSError(errno.EIO, "synthetic fsync failure")

    monkeypatch.setattr(ejournal.os, "fsync", fail)
    try:
        with pytest.raises(SinkFailureError):
            journal.reserve(record)
        with pytest.raises(JournalConflictError):
            journal.mark_sent(record.key)
        assert record.key in journal.load_keys()
        assert not ej_replay(journal.read_bytes()).dispatches[0].marked_sent
    finally:
        journal.close()


def test_short_writes_are_completed_before_a_successful_reservation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    journal = physical(private_directory(tmp_path))
    native = os.pwrite
    calls: list[int] = []

    def partial(fd: int, data: bytes, offset: int) -> int:
        calls.append(offset)
        return native(fd, data[:79], offset)

    monkeypatch.setattr(ejournal.os, "pwrite", partial)
    try:
        journal.reserve(safety_record())
        assert len(calls) > 1
        assert ej_chain_verify(journal.read_bytes()).verified
    finally:
        journal.close()


@pytest.mark.parametrize(
    "record",
    [ordinary_record(), safety_record(origin=GateOrigin.AI), safety_record(safety_exit=False)],
)
def test_entries_and_every_ai_action_never_fall_back(record: DispatchRecord) -> None:
    database = FaultSink("DB")
    database.fail = "reserve"
    emergency = FaultSink("EMERGENCY")
    volatile = VolatileJournal()
    selected = chain(database, emergency, volatile)
    with pytest.raises(SinkFailureError):
        selected.reserve(record)
    assert emergency.calls == []
    assert tuple(volatile.load_keys()) == ()


def test_db_reserve_failure_reaches_actual_emergency_fsync(tmp_path: Path) -> None:
    journal = physical(private_directory(tmp_path))
    database = FaultSink("DB")
    database.fail = "reserve"
    selected = chain(database, journal, VolatileJournal())
    try:
        record = safety_record(journal_source="DB")
        selected.reserve(record)
        selected.mark_sent(record.key)
        assert selected.selected_record(record.key).journal_source == "EMERGENCY"
        assert ej_replay(journal.read_bytes()).dispatches[0].marked_sent
    finally:
        journal.close()


def test_tx2_failure_copies_the_whole_reservation_to_the_next_sink(tmp_path: Path) -> None:
    journal = physical(private_directory(tmp_path))
    database = FaultSink("DB")
    selected = chain(database, journal, VolatileJournal())
    try:
        record = safety_record(journal_source="DB")
        selected.reserve(record)
        database.fail = "mark_sent"
        selected.mark_sent(record.key)
        replay = ej_replay(journal.read_bytes(), tuple(database.records.values()))
        assert not replay.halted
        assert len(replay.dispatches) == 1
        assert replay.dispatches[0].sources == frozenset({"DB", "EMERGENCY"})
        assert replay.dispatches[0].marked_sent
    finally:
        journal.close()


def test_note_migration_retries_mark_sent_failure_before_using_volatile() -> None:
    database = FaultSink("DB")
    emergency = FaultSink("EMERGENCY")
    volatile = VolatileJournal()
    selected = chain(database, emergency, volatile)
    record = safety_record(journal_source="DB")
    selected.reserve(record)
    selected.mark_sent(record.key)
    database.fail = "note"
    emergency.fail = "mark_sent"
    selected.note(record.key, LocalEvidence(LocalAction.TX2_COMMITTED, 1))
    assert selected.selected_record(record.key).journal_source == "VOLATILE"
    assert tuple(volatile.load_keys()) == (record.key,)
    assert record.key in volatile._sent


def test_collision_never_turns_into_an_io_fallback() -> None:
    database = FaultSink("DB")
    emergency = FaultSink("EMERGENCY")
    selected = chain(database, emergency, VolatileJournal())
    selected.reserve(safety_record(journal_source="DB"))
    with pytest.raises(JournalConflictError):
        selected.reserve(safety_record(1, client_id=safety_record().client_id, journal_source="DB"))
    assert emergency.calls == []


def test_sticky_timeout_skips_db_for_safety_only_then_retries_at_exact_deadline() -> None:
    clock = ManualClock(1_000_000_000)
    database = FaultSink("DB")
    database.fail = "reserve"
    selected = chain(database, FaultSink("EMERGENCY"), VolatileJournal(), clock)
    selected.reserve(safety_record())
    database.fail = None
    selected.reserve(safety_record(1))
    assert database.calls == ["reserve"]
    selected.reserve(ordinary_record(2))
    assert database.calls == ["reserve", "reserve"]
    clock.advance_ns(30_000_000_000)
    selected.reserve(safety_record(3))
    assert selected.selected_record(safety_record(3).key).journal_source == "DB"


def test_emergency_open_starts_at_file_but_does_not_reroute_an_ai_action() -> None:
    database = FaultSink("DB")
    selected = chain(database, FaultSink("EMERGENCY"), VolatileJournal(), emergency_open=True)
    record = safety_record()
    selected.reserve(record)
    assert database.calls == []
    selected.reserve(ordinary_record(1))
    assert database.calls == ["reserve"]


@pytest.mark.parametrize("sink_kind", ["physical", "volatile", "chain"])
def test_native_boolean_key_cannot_alias_an_existing_integer_key(
    tmp_path: Path, sink_kind: str
) -> None:
    journal = physical(private_directory(tmp_path))
    sink = (
        journal
        if sink_kind == "physical"
        else VolatileJournal()
        if sink_kind == "volatile"
        else chain(FaultSink("DB"), journal, VolatileJournal())
    )
    record = safety_record(journal_source="VOLATILE" if sink_kind == "volatile" else "EMERGENCY")
    try:
        sink.reserve(record)
        forged = DispatchKey(record.key.intent_id, record.key.purpose, 0, 0)
        object.__setattr__(forged, "attempt", False)
        with pytest.raises((TypeError, ValueError)):
            sink.mark_sent(forged)
    finally:
        journal.close()


def test_real_single_writer_queue_timeout_allows_late_db_commit_without_a_second_writer(
    tmp_path: Path,
) -> None:
    directory = tmp_path / "db"
    directory.mkdir()
    owner = WriterThread(
        core_database_settings(directory, busy_timeout_ms=500), ManualClock(1_000_000_000)
    )
    started = threading.Event()
    release = threading.Event()

    def block(_writer: object) -> None:
        started.set()
        if not release.wait(5):
            raise AssertionError("bounded fixture release was not signaled")

    with ThreadPoolExecutor(max_workers=1) as executor:
        blocker = executor.submit(owner.call, block)
        assert started.wait(5)
        journal = DbJournal(owner, timeout_ms=20)
        record = safety_record(journal_source="DB")
        try:
            with pytest.raises(SinkFailureError):
                journal.reserve(record)
            assert not blocker.done()
            release.set()
            blocker.result(timeout=5)
            assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM dispatch")) == [
                (1,)
            ]
            assert tuple(journal.load_keys()) == (record.key,)
        finally:
            release.set()
            owner.close()
