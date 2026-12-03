"""R13 native durable behavior before the own-seal parser-cost assertion.

Only the parser counter is observed: it forwards the actual parser first.
No write, fsync, clock, recovery or ownership operation is replaced.
"""

import fcntl
import os
import stat
from pathlib import Path

import pytest

from tests.unit.brain.test_journal import START_NS, path_of, state_digest, transition
from trader.agent.brain import journal
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader_domain.brain_records import (
    GENESIS_HASH,
    CheckpointRecord,
    DayAnchorRecord,
    JournalEntry,
    read_entry,
    verify_chain,
)
from trader_domain.clock import ManualClock


def test_native_append_recovers_before_one_boundary_parser_call_is_required(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ManualClock(START_NS)
    record = transition(clock)
    before = record.body()
    original_read = read_entry
    reads = 0

    def observed_read(line: bytes, *, position: int = 0) -> JournalEntry:
        nonlocal reads
        entry = original_read(line, position=position)
        reads += 1
        return entry

    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        assert owner.replay() == ()
        with monkeypatch.context() as observed:
            observed.setattr(journal, "read_entry", observed_read)
            accepted = owner.append(record)
            append_reads = reads
        assert accepted.record == record
        assert record.body() == before
        prefix = owner.replay()
        assert len(prefix) == 2
        assert isinstance(prefix[0].record, DayAnchorRecord)
        assert prefix[0].prev_hash == GENESIS_HASH
        assert accepted.prev_hash == prefix[0].record_hash
        assert verify_chain(path_of(tmp_path, clock).read_bytes().splitlines()) == prefix
        checkpoint = owner.checkpoint()
        assert isinstance(checkpoint.record, CheckpointRecord)
        assert checkpoint.record.state_sha256 == state_digest(prefix)
        assert checkpoint.record.records == len(prefix)
        expected = owner.replay()
    with pytest.raises(JournalBrokenError, match=r"^JOURNAL_BROKEN$"):
        owner.replay()
    path = path_of(tmp_path, clock)
    saved = path.read_bytes()
    assert saved.endswith(b"\n")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert verify_chain(saved.splitlines()) == expected
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as recovered:
        assert recovered.replay() == expected
        assert recovered.tip == checkpoint.record_hash
        assert state_digest(recovered.replay()) == checkpoint.record.state_sha256
    with pytest.raises(JournalBrokenError, match=r"^JOURNAL_BROKEN$"):
        recovered.replay()
    assert path.read_bytes() == saved
    # Old source reaches this only after real close/recovery, then reports 3 != 1.
    assert append_reads == 1


def test_external_corrupt_persisted_bytes_still_refuse_and_release_native_lock(
    tmp_path: Path,
) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        owner.append(transition(clock))
        owner.checkpoint()
    path = path_of(tmp_path, clock)
    clean = path.read_bytes()
    needle = b'"consecutive_faults":0'
    assert clean.count(needle) == 1
    damaged = clean.replace(needle, b'"consecutive_faults":1')
    assert damaged != clean
    path.write_bytes(damaged)
    with pytest.raises(JournalBrokenError, match=r"^JOURNAL_BROKEN$"):
        BrainJournal.open(tmp_path, clock, state_digest=state_digest)
    assert path.read_bytes() == damaged
    fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    finally:
        os.close(fd)
    assert path.read_bytes() == damaged
