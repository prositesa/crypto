"""Reusable EX15/17 JournalSink semantics; the in-memory fake proves no durability.

E4/E5 append real sinks to sink_factory and add their own native fsync/crash proof.
Neither this fake nor successful method return is an implementation of that I/O.
"""

import sys
from collections.abc import Callable, Iterable, Iterator
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_ejournal import physical, private_directory, safety_record
from tests.unit.execution.test_journal_model import make_key, make_record
from trader.execution.volatile import VolatileJournal
from trader.store import core_database_settings
from trader.store.journal_db import DbJournal
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.exec_ids import DispatchKey
from trader_domain.exec_journal import (
    DispatchRecord,
    JournalConflictError,
    JournalEvidence,
    JournalSink,
    JournalSource,
    SinkFailureError,
    note_payload,
)
from trader_domain.exec_machine import LocalAction, LocalEvidence

if TYPE_CHECKING:
    from trader.execution.ejournal import EmergencyJournal


class MemoryJournal:
    name: JournalSource = "DB"

    def __init__(self) -> None:
        self.records: dict[DispatchKey, DispatchRecord] = {}
        self.clients: dict[str, DispatchKey] = {}
        self.sent: set[DispatchKey] = set()
        self.notes: list[tuple[DispatchKey, bytes]] = []
        self.events: list[str] = []
        self.fail: Literal["reserve", "mark_sent", "note"] | None = None

    def reserve(self, rec: DispatchRecord) -> None:
        if self.fail == "reserve":
            raise SinkFailureError("TEST_RESERVE_FAILED")
        rec = DispatchRecord.from_body(rec.body())
        previous = self.records.get(rec.key)
        if previous is not None:
            if previous != rec:
                raise JournalConflictError("TEST_KEY_CONFLICT")
            return
        if rec.client_id is not None and rec.client_id in self.clients:
            raise JournalConflictError("TEST_CLIENT_CONFLICT")
        self.records[rec.key] = rec
        if rec.client_id is not None:
            self.clients[rec.client_id] = rec.key
        self.events.append("reserve")

    def mark_sent(self, key: DispatchKey) -> None:
        if self.fail == "mark_sent":
            raise SinkFailureError("TEST_MARK_SENT_FAILED")
        if key not in self.records:
            raise JournalConflictError("TEST_UNRESERVED_KEY")
        if key not in self.sent:
            self.sent.add(key)
            self.events.append("mark_sent")

    def note(self, key: DispatchKey, ev: JournalEvidence) -> None:
        if self.fail == "note":
            raise SinkFailureError("TEST_NOTE_FAILED")
        if key not in self.records:
            raise JournalConflictError("TEST_UNRESERVED_KEY")
        self.notes.append((key, note_payload(key, ev)))
        self.events.append("note")

    def load_keys(self) -> Iterable[DispatchKey]:
        return frozenset(self.records)


@pytest.fixture(params=[MemoryJournal, "DbJournal", "EmergencyJournal", "VolatileJournal"])
def sink_factory(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Callable[[], JournalSink]]:
    owners: list[WriterThread] = []
    emergencies: list[EmergencyJournal] = []
    if request.param in {"EmergencyJournal", "VolatileJournal"}:
        # Same semantic assertions, with the E5 sink's admissible safety family.
        # Memory/DB inputs and all seven old test function ASTs remain unchanged.
        source: JournalSource = "EMERGENCY" if request.param == "EmergencyJournal" else "VOLATILE"

        def make_safety(seed: int = 0, /, **changes: object) -> DispatchRecord:
            return safety_record(seed, journal_source=source, **changes)

        monkeypatch.setattr(sys.modules[__name__], "make_record", make_safety)
        monkeypatch.setattr(
            sys.modules[__name__], "make_key", lambda seed=0: safety_record(seed).key
        )

    def factory() -> JournalSink:
        if request.param == "EmergencyJournal":
            result = physical(private_directory(tmp_path, "emergency-" + str(len(emergencies))))
            emergencies.append(result)
            return result
        if request.param == "VolatileJournal":
            return VolatileJournal()
        if request.param != "DbJournal":
            return MemoryJournal()
        directory = tmp_path / str(len(owners))
        directory.mkdir()
        owner = WriterThread(
            core_database_settings(directory, busy_timeout_ms=500), ManualClock(1_000_000_000)
        )
        owners.append(owner)
        return DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)

    try:
        yield factory
    finally:
        for owner in owners:
            owner.close()
        for emergency in emergencies:
            emergency.close()


def test_sink_reservation_is_key_idempotent_and_load_keys_is_a_detached_fence(
    sink_factory: Callable[[], JournalSink],
) -> None:
    sink = sink_factory()
    rec = make_record()
    assert tuple(sink.load_keys()) == ()
    sink.reserve(rec)
    old = tuple(sink.load_keys())
    sink.reserve(rec)
    assert frozenset(sink.load_keys()) == frozenset({rec.key})
    sink.reserve(make_record(1))
    assert old == (rec.key,)
    assert frozenset(sink.load_keys()) == frozenset({rec.key, make_key(1)})


def test_sink_refuses_same_key_different_payload_without_turning_it_into_fallback(
    sink_factory: Callable[[], JournalSink],
) -> None:
    sink = sink_factory()
    rec = make_record()
    sink.reserve(rec)
    with pytest.raises(JournalConflictError):
        sink.reserve(replace(rec, quantity=Decimal(2)))
    assert frozenset(sink.load_keys()) == frozenset({rec.key})
    assert not issubclass(JournalConflictError, SinkFailureError)


def test_sink_client_id_is_unique_even_across_two_valid_dispatch_keys(
    sink_factory: Callable[[], JournalSink],
) -> None:
    sink = sink_factory()
    rec = make_record()
    sink.reserve(rec)
    with pytest.raises(JournalConflictError):
        sink.reserve(make_record(1, client_id=rec.client_id))
    assert frozenset(sink.load_keys()) == frozenset({rec.key})


def test_sink_requires_reservation_before_mark_sent_or_note(
    sink_factory: Callable[[], JournalSink],
) -> None:
    sink = sink_factory()
    with pytest.raises(JournalConflictError):
        sink.mark_sent(make_key())
    with pytest.raises(JournalConflictError):
        sink.note(make_key(), LocalEvidence(LocalAction.TX1_COMMITTED, 0))
    assert tuple(sink.load_keys()) == ()


def test_sink_mark_sent_and_note_keep_the_existing_reservation_key(
    sink_factory: Callable[[], JournalSink],
) -> None:
    sink = sink_factory()
    rec = make_record()
    sink.reserve(rec)
    sink.mark_sent(rec.key)
    sink.mark_sent(rec.key)
    sink.note(rec.key, LocalEvidence(LocalAction.TX2_COMMITTED, 1, 2, 3))
    assert frozenset(sink.load_keys()) == frozenset({rec.key})


def test_fake_exposes_test_only_write_ahead_order_and_keeps_gate_metadata() -> None:
    fake = MemoryJournal()
    rec = make_record()
    fake.reserve(rec)
    fake.mark_sent(rec.key)
    fake.note(rec.key, LocalEvidence(LocalAction.TX2_COMMITTED, 1, 2, 3))
    assert fake.events == ["reserve", "mark_sent", "note"]
    assert fake.records[rec.key].tx2_boot_id == "boot-a"
    assert fake.records[rec.key].gate_request_sha256 == "a" * 64
    assert fake.records[rec.key].sign_ts_ms is None
    assert fake.notes[0][0] == rec.key


@pytest.mark.parametrize("stage", ["reserve", "mark_sent", "note"])
def test_fake_failure_never_claims_the_failed_operation_committed(
    stage: Literal["reserve", "mark_sent", "note"],
) -> None:
    fake = MemoryJournal()
    rec = make_record()
    if stage != "reserve":
        fake.reserve(rec)
    if stage == "note":
        fake.mark_sent(rec.key)
    before = (dict(fake.records), set(fake.sent), list(fake.notes), list(fake.events))
    fake.fail = stage
    actions: dict[str, Callable[[], None]] = {
        "reserve": lambda: fake.reserve(rec),
        "mark_sent": lambda: fake.mark_sent(rec.key),
        "note": lambda: fake.note(rec.key, LocalEvidence(LocalAction.TX1_COMMITTED, 0)),
    }
    with pytest.raises(SinkFailureError):
        actions[stage]()
    assert before == (fake.records, fake.sent, fake.notes, fake.events)
