"""Real E5 filesystem writes, safety routing and bounded single-writer waits."""

import asyncio
import errno
import hashlib
import json
import os
import sqlite3
import stat
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_dispatch import BOUNDS
from tests.unit.execution.test_journal_model import make_record as ordinary_record
from tests.unit.execution.test_journal_model import wire_json
from trader.execution.ejournal import ClaimingSink, EmergencyJournal, JournalChain
from trader.execution.volatile import VolatileJournal
from trader.store import core_database_settings
from trader.store.connection import WriterConnection
from trader.store.journal_db import DbJournal
from trader.store.writer_thread import WriterThread
from trader.sys.service.production_ports import DispatchContextError, StoreDispatchContexts
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.exec_journal import (
    DispatchRecord,
    JournalConflictError,
    JournalSource,
    SinkFailureError,
    ej_chain_verify,
    ej_replay,
)
from trader_domain.exec_machine import LocalAction, LocalEvidence
from trader_domain.guard_wire import GateOrigin, WriteRequest, decode


def safety_record(seed: int = 0, /, **changes: object) -> DispatchRecord:
    base = ordinary_record(seed)
    key = DispatchKey(base.key.intent_id, DispatchPurpose.EXCESS_CLOSE, 0, 0)
    cid = changes.get(
        "client_id", client_id(key, ClientIdRole.XSC, BookLetter.LIVE, base.scope.segment, 0)
    )
    request = json.loads(base.canonical_request)
    request["client_id"] = cid
    request["params"]["reduceOnly"] = "true"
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


def non_reducing_exit() -> DispatchRecord:
    """A trusted SYSTEM safety purpose whose actual request is NOT reduce-only."""
    base = safety_record()
    request = json.loads(base.canonical_request)
    request["params"]["reduceOnly"] = "false"
    encoded = wire_json(request)
    record = safety_record(
        reduce_only=False,
        canonical_request=encoded,
        request_hash=hashlib.sha256(encoded).hexdigest(),
    )
    assert record.key.purpose is DispatchPurpose.EXCESS_CLOSE
    assert record.safety_exit
    assert record.origin is GateOrigin.SYSTEM
    return record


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

    def claim_sent(self, rec: DispatchRecord) -> bool:
        self.calls.append("claim_sent")
        if self.fail == "claim_sent":
            raise SinkFailureError("TEST_CLAIM_FAILED")
        if rec.key not in self.records:
            raise JournalConflictError("TEST_UNRESERVED_KEY")
        if rec.key in self.sent:
            return False
        self.sent.add(rec.key)
        return True

    def handed(self, key: DispatchKey) -> bool:
        if self.fail == "handed":
            raise SinkFailureError("TEST_HANDED_FAILED")
        return key in self.sent

    def load_keys(self) -> tuple[DispatchKey, ...]:
        return tuple(self.records)


def chain(
    db: object,
    emergency: object,
    volatile: object,
    clock: ManualClock | None = None,
    *,
    emergency_open: bool = False,
) -> JournalChain:
    return JournalChain(
        cast("ClaimingSink", db),
        cast("ClaimingSink", emergency),
        cast("ClaimingSink", volatile),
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

    monkeypatch.setattr(os, "fsync", fsync)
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


def test_new_active_journal_entry_is_directory_fsynced_even_when_no_spare_can_allocate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The core.db-full path: the boot journal's directory entry is durable on its own."""
    directory = private_directory(tmp_path)
    directory_inode = directory.stat().st_ino
    events: list[tuple[str, int, bool]] = []
    native_fsync, native_fallocate = os.fsync, os.posix_fallocate

    def fsync(fd: int) -> None:
        info = os.fstat(fd)
        events.append(("fsync", info.st_ino, stat.S_ISDIR(info.st_mode)))
        native_fsync(fd)

    def fallocate(fd: int, offset: int, length: int) -> None:
        events.append(("fallocate", os.fstat(fd).st_ino, False))
        if sum(event[0] == "fallocate" for event in events) > 1:
            # The active journal took the last free space; the spare cannot allocate.
            raise OSError(errno.ENOSPC, "synthetic spare allocation full")
        native_fallocate(fd, offset, length)

    monkeypatch.setattr(os, "fsync", fsync)
    monkeypatch.setattr(os, "posix_fallocate", fallocate)
    journal = physical(directory, spares=1)
    try:
        active = (directory / "boot-one.ejl").stat().st_ino
        assert not journal.spares_ready
        # fallocate(active) -> fsync(active) -> fsync(directory) before any spare work.
        assert events[:3] == [
            ("fallocate", active, False),
            ("fsync", active, False),
            ("fsync", directory_inode, True),
        ]
        constructed = len(events)
        record = safety_record()
        journal.reserve(record)
        assert events[constructed:] == [("fsync", active, False)]
        assert ej_chain_verify(journal.read_bytes()).verified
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

    monkeypatch.setattr(os, "posix_fallocate", full)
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

    monkeypatch.setattr(os, "fsync", fail)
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

    monkeypatch.setattr(os, "pwrite", partial)
    try:
        journal.reserve(safety_record())
        assert len(calls) > 1
        assert ej_chain_verify(journal.read_bytes()).verified
    finally:
        journal.close()


@pytest.mark.parametrize(
    "record",
    [
        ordinary_record(),
        safety_record(origin=GateOrigin.AI),
        safety_record(safety_exit=False),
        non_reducing_exit(),
    ],
    ids=["entry", "ai-exit", "not-safety", "non-reducing-excess-close"],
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


def test_emergency_claim_is_exclusive_and_a_reloaded_dispatch_is_already_handed(
    tmp_path: Path,
) -> None:
    directory = private_directory(tmp_path)
    journal = physical(directory)
    record = safety_record()
    try:
        with pytest.raises(JournalConflictError, match="UNRESERVED"):
            journal.claim_sent(record)
        journal.reserve(record)
        assert journal.handed(record.key) is False
        assert journal.claim_sent(record) is True
        sent = journal.read_bytes()
        assert journal.claim_sent(record) is False
        assert journal.handed(record.key) is True
        assert journal.read_bytes() == sent
        assert [row.kind.value for row in ej_chain_verify(sent).rows] == ["INTENT", "DISPATCH"]
    finally:
        journal.close()
    reopened = physical(directory)
    try:
        # A restart re-issues the same deterministic key: reserve is idempotent, but the
        # reloaded DISPATCH row means ALREADY_HANDED, never a second send.
        reopened.reserve(record)
        assert reopened.claim_sent(record) is False
        assert reopened.read_bytes() == sent
    finally:
        reopened.close()


def test_volatile_claim_is_exclusive_and_safety_only() -> None:
    volatile = VolatileJournal()
    record = safety_record(journal_source="VOLATILE")
    with pytest.raises(JournalConflictError, match="UNRESERVED"):
        volatile.claim_sent(record)
    volatile.reserve(record)
    assert volatile.claim_sent(record) is True
    assert volatile.claim_sent(record) is False
    assert volatile.handed(record.key) is True
    with pytest.raises(JournalConflictError, match="VOLATILE_SAFETY_RECORD_REQUIRED"):
        volatile.claim_sent(safety_record(1, journal_source="VOLATILE", safety_exit=False))


def test_chain_claim_is_exclusive_and_uses_only_the_selected_sink() -> None:
    database = FaultSink("DB")
    emergency = FaultSink("EMERGENCY")
    selected = chain(database, emergency, VolatileJournal())
    record = safety_record(journal_source="DB")
    with pytest.raises(JournalConflictError, match="UNRESERVED"):
        selected.claim_sent(record)
    selected.reserve(record)
    assert selected.claim_sent(record) is True
    assert selected.claim_sent(record) is False
    assert database.calls == ["reserve", "claim_sent"]
    assert emergency.calls == []
    entry = ordinary_record(1)
    selected.reserve(entry)
    database.fail = "claim_sent"
    with pytest.raises(SinkFailureError, match="JOURNAL_CHAIN_UNAVAILABLE"):
        selected.claim_sent(entry)
    assert emergency.calls == []


def test_key_sent_through_the_emergency_journal_before_a_restart_is_already_handed_after(
    tmp_path: Path,
) -> None:
    directory = private_directory(tmp_path)
    unavailable = FaultSink("DB")
    unavailable.fail = "reserve"
    journal = physical(directory)
    record = safety_record(journal_source="DB")
    try:
        first = chain(unavailable, journal, VolatileJournal())
        first.reserve(record)
        assert first.selected_record(record.key).journal_source == "EMERGENCY"
        assert first.claim_sent(record) is True
    finally:
        journal.close()
    database = FaultSink("DB")
    reopened = physical(directory)
    try:
        # core.db is writable again; the deterministic key re-reserves there as CREATED.
        second = chain(database, reopened, VolatileJournal())
        second.reserve(record)
        assert second.selected_record(record.key).journal_source == "DB"
        assert second.claim_sent(record) is False
        assert "claim_sent" not in database.calls
        assert database.sent == set()
    finally:
        reopened.close()


def test_rc_ft23_full_core_db_claims_a_safety_exit_once_through_the_emergency_journal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real DbJournal on a full core.db: the protective exit is still claimed exactly once."""
    directory = tmp_path / "db"
    directory.mkdir()
    owner = WriterThread(
        core_database_settings(directory, busy_timeout_ms=500), ManualClock(1_000_000_000)
    )
    journal = physical(private_directory(tmp_path))
    events: list[str] = []
    native_execute = WriterConnection.execute

    def full(self: WriterConnection, sql: str, params: object = ()) -> object:
        if sql.lstrip().upper().startswith(("INSERT", "UPDATE")):
            error = sqlite3.OperationalError("database or disk is full")
            error.sqlite_errorcode = sqlite3.SQLITE_FULL
            raise error
        return native_execute(self, sql, params)  # type: ignore[arg-type]

    try:
        database = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        selected = JournalChain(
            database,
            journal,
            VolatileJournal(),
            ManualClock(1_000_000_000),
            db_retry_s=30,
            emergency_open=False,
            observe=lambda event, _record: events.append(event),
        )
        record = safety_record(journal_source="DB")
        with monkeypatch.context() as patch:
            patch.setattr(WriterConnection, "execute", full)
            selected.reserve(record)
            assert selected.selected_record(record.key).journal_source == "EMERGENCY"
            assert selected.claim_sent(record) is True
            assert selected.claim_sent(record) is False
        assert events == ["DB_DEGRADED", "AUDIT_EXIT_VIA_JOURNAL"]
        replay = ej_replay(journal.read_bytes())
        assert [item.marked_sent for item in replay.dispatches] == [True]
        assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM dispatch")) == [(0,)]
        assert database.handed(record.key) is False
    finally:
        journal.close()
        owner.close()


def test_rc_ft23_face_context_serves_the_emergency_claimed_exit_without_core_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The trade face's context supplier serves the chain-claimed EJ record while core.db is
    full and cannot be read; an unclaimed, entry or DB-routed key still needs core.db."""
    directory = tmp_path / "db"
    directory.mkdir()
    owner = WriterThread(
        core_database_settings(directory, busy_timeout_ms=500), ManualClock(1_000_000_000)
    )
    journal = physical(private_directory(tmp_path))
    native_execute = WriterConnection.execute
    native_run = WriterThread.run
    store_calls: list[object] = []

    async def counted(self: WriterThread, operation: object) -> object:
        store_calls.append(operation)
        return await native_run(self, operation)  # type: ignore[arg-type]

    def full(self: WriterConnection, sql: str, params: object = ()) -> object:
        if sql.lstrip().upper().startswith(("INSERT", "UPDATE")):
            error = sqlite3.OperationalError("database or disk is full")
            error.sqlite_errorcode = sqlite3.SQLITE_FULL
            raise error
        return native_execute(self, sql, params)  # type: ignore[arg-type]

    try:
        database = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        selected = chain(database, journal, VolatileJournal())
        record = safety_record(journal_source="DB")
        record = safety_record(journal_source="DB", gate_request_sha256=record.request_hash)
        source = StoreDispatchContexts(
            database, boot_id=record.tx2_boot_id, bounds=BOUNDS, chain=selected
        )
        with monkeypatch.context() as patch:
            patch.setattr(WriterConnection, "execute", full)
            patch.setattr(WriterThread, "run", counted)
            selected.reserve(record)
            assert asyncio.run(source.context(record.key, deadline_ns=5_000_000_000)) is None
            assert len(store_calls) == 1  # An unclaimed key still reads core.db.
            assert selected.claim_sent(record) is True
            store_calls.clear()
            served = asyncio.run(source.context(record.key, deadline_ns=5_000_000_000))
            assert store_calls == []  # Served from the EJ record alone, no core.db I/O.
        assert served is not None
        wire = decode(WriteRequest, record.canonical_request)
        assert served.key == record.key
        assert served.client_id == wire.client_id == record.client_id
        assert served.request_id == wire.request_id
        assert served.gate_request_sha256 == record.request_hash
        assert selected.fallback_handed(record.key) == selected.selected_record(record.key)
        # Another boot or an expired horizon never serves the old emergency claim.
        other = StoreDispatchContexts(database, boot_id="next-boot", bounds=BOUNDS, chain=selected)
        with pytest.raises(DispatchContextError, match="DISPATCH_CONTEXT_STALE_TX2"):
            asyncio.run(other.context(record.key, deadline_ns=5_000_000_000))
    finally:
        journal.close()
        owner.close()


def test_only_this_chains_non_db_claim_is_served_from_the_chain(tmp_path: Path) -> None:
    """A DB-claimed key is read from core.db only; an ALREADY_HANDED key is never served."""
    directory = tmp_path / "db"
    directory.mkdir()
    owner = WriterThread(
        core_database_settings(directory, busy_timeout_ms=500), ManualClock(1_000_000_000)
    )
    journal = physical(private_directory(tmp_path))
    try:
        database = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        selected = chain(database, journal, VolatileJournal())
        record = ordinary_record(journal_source="DB")
        selected.reserve(record)
        assert selected.claim_sent(record) is True
        assert selected.fallback_handed(record.key) is None
        assert database.handed(record.key) is True
        # A key the EJ had already handed (ALREADY_HANDED) was never claimed by this chain.
        opened = chain(database, journal, VolatileJournal(), emergency_open=True)
        handed = safety_record(1, journal_source="DB")
        opened.reserve(handed)
        assert journal.claim_sent(opened.selected_record(handed.key)) is True
        assert opened.claim_sent(handed) is False
        assert opened.fallback_handed(handed.key) is None
        # A chain over another DbJournal is refused before any read.
        with pytest.raises(DispatchContextError, match="DISPATCH_CONTEXT_OWNER_REFUSED"):
            StoreDispatchContexts(
                DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
                boot_id=record.tx2_boot_id,
                bounds=BOUNDS,
                chain=selected,
            )
    finally:
        journal.close()
        owner.close()


class _SyncCancelled(BaseException):
    """An interruption outside the ordinary Exception hierarchy."""


def _leaf_errors(error: BaseException) -> tuple[BaseException, ...]:
    if isinstance(error, BaseExceptionGroup):
        return tuple(leaf for child in error.exceptions for leaf in _leaf_errors(child))
    return (error,)


@pytest.mark.parametrize(
    "stage", ["active_file", "active_directory", "new_spare", "spares_directory", "promoted_spare"]
)
@pytest.mark.parametrize("error_code", [errno.ENOSPC, errno.EDQUOT, errno.EIO])
def test_constructor_sync_failure_is_terminal_and_retires_every_owned_descriptor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str, error_code: int
) -> None:
    _constructor_sync_failure(tmp_path, monkeypatch, stage, OSError(error_code, "sync failed"))


@pytest.mark.parametrize(
    "stage", ["active_file", "active_directory", "new_spare", "spares_directory", "promoted_spare"]
)
def test_constructor_sync_cancellation_retires_every_owned_descriptor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    _constructor_sync_failure(tmp_path, monkeypatch, stage, _SyncCancelled("cancelled"))


def test_constructor_preserves_cancellation_and_every_cleanup_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _constructor_sync_failure(
        tmp_path, monkeypatch, "active_file", _SyncCancelled("cancelled"), close_errors=True
    )


def _constructor_sync_failure(  # noqa: C901, PLR0915 -- One real syscall fault and owned-FD ledger.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
    failure: BaseException,
    *,
    close_errors: bool = False,
) -> None:
    directory = private_directory(tmp_path)
    if stage == "promoted_spare":
        prepared = physical(directory, "older-boot", spares=1)
        prepared.close()
    native_open, native_close = os.open, os.close
    native_sync, native_allocate = os.fsync, os.posix_fallocate
    native_unlink, native_link = os.unlink, os.link
    native_write, native_pwrite = os.write, os.pwrite
    owned: set[int] = set()
    mutations_after_failure: list[str] = []
    cleanup_failures: list[OSError] = []
    sync_failed = False
    directory_syncs = 0

    def mutation(operation: str) -> None:
        if sync_failed:
            mutations_after_failure.append(operation)

    def opened(
        path: str | bytes | os.PathLike[str],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        if flags & (os.O_CREAT | os.O_TRUNC):
            mutation("create/truncate")
        descriptor = native_open(path, flags, mode, dir_fd=dir_fd)
        owned.add(descriptor)
        return descriptor

    def closed(descriptor: int) -> None:
        native_close(descriptor)
        owned.discard(descriptor)
        if sync_failed and close_errors:
            error = OSError(errno.EIO, "close completed but cleanup reported failure")
            cleanup_failures.append(error)
            raise error

    def allocated(descriptor: int, offset: int, length: int) -> None:
        mutation("fallocate")
        if stage == "promoted_spare":
            raise OSError(errno.ENOSPC, "allocation full before any sync")
        native_allocate(descriptor, offset, length)

    def synced(descriptor: int) -> None:
        nonlocal sync_failed, directory_syncs
        mutation("fsync")
        info = os.fstat(descriptor)
        is_directory = stat.S_ISDIR(info.st_mode)
        if is_directory:
            directory_syncs += 1
        target = (
            (stage == "active_file" and not is_directory)
            or (stage == "active_directory" and is_directory)
            or (stage == "spares_directory" and is_directory and directory_syncs == 2)
            or (stage == "promoted_spare" and is_directory)
            or (
                stage == "new_spare"
                and not is_directory
                and info.st_ino != (directory / "failed-boot.ejl").stat().st_ino
            )
        )
        if target and not sync_failed:
            sync_failed = True
            raise failure
        native_sync(descriptor)

    def unlinked(path: str, *, dir_fd: int | None = None) -> None:
        mutation("unlink")
        native_unlink(path, dir_fd=dir_fd)

    def linked(
        source: str,
        destination: str,
        *,
        src_dir_fd: int | None = None,
        dst_dir_fd: int | None = None,
        follow_symlinks: bool = True,
    ) -> None:
        mutation("link")
        native_link(
            source,
            destination,
            src_dir_fd=src_dir_fd,
            dst_dir_fd=dst_dir_fd,
            follow_symlinks=follow_symlinks,
        )

    def written(descriptor: int, data: bytes) -> int:
        mutation("write")
        return native_write(descriptor, data)

    def pwritten(descriptor: int, data: bytes, offset: int) -> int:
        mutation("pwrite")
        return native_pwrite(descriptor, data, offset)

    expected_error: type[BaseException] = (
        BaseExceptionGroup
        if close_errors
        else SinkFailureError
        if isinstance(failure, OSError)
        else _SyncCancelled
    )
    opened_journal: EmergencyJournal | None = None
    outcome_error: BaseException | None = None
    try:
        with monkeypatch.context() as patcher:
            patcher.setattr(os, "open", opened)
            patcher.setattr(os, "close", closed)
            patcher.setattr(os, "posix_fallocate", allocated)
            patcher.setattr(os, "fsync", synced)
            patcher.setattr(os, "unlink", unlinked)
            patcher.setattr(os, "link", linked)
            patcher.setattr(os, "write", written)
            patcher.setattr(os, "pwrite", pwritten)
            try:
                with pytest.raises(expected_error) as raised:
                    opened_journal = physical(directory, "failed-boot", spares=1)
            finally:
                if opened_journal is not None:
                    opened_journal.close()
            assert sync_failed
            assert owned == set()
            assert mutations_after_failure == []
            if cleanup_failures:
                assert _leaf_errors(raised.value) == (failure, *cleanup_failures)
            elif isinstance(failure, OSError):
                assert type(raised.value) is SinkFailureError
                assert raised.value.args == ("EMERGENCY_JOURNAL_UNAVAILABLE",)
                assert raised.value.__cause__ is failure
            else:
                assert raised.value is failure
    except BaseException as error:
        outcome_error = error
        raise
    finally:
        # An old-negative/mutant may leak a retained FD; retire only those owned here.
        cleanup_errors: list[BaseException] = []
        for descriptor in tuple(owned):
            try:
                native_close(descriptor)
            except BaseException as error:  # noqa: BLE001 - Keep original test failure and all cleanup errors.
                cleanup_errors.append(error)
            finally:
                owned.discard(descriptor)
        if cleanup_errors:
            errors = (
                [*cleanup_errors] if outcome_error is None else [outcome_error, *cleanup_errors]
            )
            raise BaseExceptionGroup("sync regression descriptor cleanup failed", errors) from None
    # A successful real second construction proves the actual flock was retired.
    reopened = physical(directory, "later-boot", spares=1)
    reopened.close()
