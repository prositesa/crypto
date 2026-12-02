"""B7's actual Core journal I/O, native replay and fail-closed durability boundaries.

The test digest is a small explicit derived provider-state projection, not the
future production ProviderBook or an attestation. All records and paths are
synthetic; no provider tool, credential, network or router is used.
"""

import os
import signal
import stat
import subprocess
import sys
from pathlib import Path
from typing import Final

import pytest

from trader.agent.brain import journal
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader_domain.brain_catalog import ProviderId, TermsStatus, VendorPlan
from trader_domain.brain_records import (
    GENESIS_HASH,
    MAX_LINE_BYTES,
    AccountOperationRecordV1,
    AdminVerb,
    BrainAdminRecord,
    BrainAdminRecordV2,
    CheckpointRecord,
    CheckpointRecordV2,
    DayAnchorRecord,
    JournalEntry,
    JournalRecord,
    KindCount,
    ProviderBookState,
    ProviderStateRecord,
    RecordKind,
    read_entry,
    verify_chain,
)
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import NS_PER_S, SECONDS_PER_DAY, ManualClock, utc_datetime_from_ns

DAY_NS: Final = NS_PER_S * SECONDS_PER_DAY
START_NS: Final = 20_000 * DAY_NS + NS_PER_S
ACCOUNT: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ0"
PRIVATE_FILE_MODE: Final = 0o600


def state_digest(entries: tuple[JournalEntry, ...]) -> str:
    """Independent tiny test state: the latest native state of each provider."""
    states = {}
    for entry in entries:
        if isinstance(entry.record, ProviderStateRecord):
            states[entry.record.provider_id.value] = entry.record.state.value
    return canonical_sha256(states)


def transition(
    clock: ManualClock,
    previous: ProviderBookState | None = None,
    state: ProviderBookState = ProviderBookState.NEW,
) -> ProviderStateRecord:
    return ProviderStateRecord(
        at_utc_ns=clock.now_utc_ns(),
        provider_id=ProviderId.CLAUDE_CLI,
        account_id=ACCOUNT,
        previous=previous,
        state=state,
        until_utc_ns=None,
        disabled_reason=None,
        cause=None,
        consecutive_faults=0,
    )


def admin(clock: ManualClock) -> BrainAdminRecord:
    return BrainAdminRecord(
        at_utc_ns=clock.now_utc_ns(),
        verb=AdminVerb.PROVIDER_ENABLE,
        actor="HUMAN",
        device_id="phone-1",
        provider_id=ProviderId.CLAUDE_CLI,
        account_id=ACCOUNT,
        before_sha256=canonical_sha256({"enabled": False}),
        after_sha256=canonical_sha256({"enabled": True}),
        terms_status=TermsStatus.UNCLEAR,
        switch_reason=None,
        code_chars=None,
    )


def path_of(directory: Path, clock: ManualClock) -> Path:
    return directory / utc_datetime_from_ns(clock.now_utc_ns()).strftime("brain-%Y%m%d.jsonl")


def native_lines(path: Path) -> tuple[JournalEntry, ...]:
    raw = path.read_bytes()
    assert raw.endswith(b"\n")
    return tuple(read_entry(line) for line in raw.splitlines())


def populated(directory: Path, clock: ManualClock) -> tuple[JournalEntry, ...]:
    with BrainJournal.open(directory, clock, state_digest=state_digest) as owner:
        owner.append(transition(clock))
        owner.append(transition(clock, ProviderBookState.NEW, ProviderBookState.CHECKING))
        owner.append(transition(clock, ProviderBookState.CHECKING, ProviderBookState.OK))
        owner.checkpoint()
        return owner.replay()


def test_verified_tail_starts_at_the_original_empty_genesis(tmp_path: Path) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        tail_from = getattr(owner, "tail_from", None)
        assert callable(tail_from), "the verified native journal has no tail port"
        assert tail_from(0, GENESIS_HASH) == ((), 0, GENESIS_HASH)


def test_verified_tail_keeps_original_prefix_across_append_dayroll_and_reopen(
    tmp_path: Path,
) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        with pytest.raises(ValueError, match="journal prefix is unavailable"):
            owner.tail_from(0, None)  # type: ignore[arg-type]
        first = owner.append(transition(clock))
        prefix = owner.replay()
        assert prefix[-1] == first
        assert owner.tail_from(0, GENESIS_HASH) == (prefix, len(prefix), first.record_hash)
        assert owner.tail_from(len(prefix), first.record_hash) == (
            (),
            len(prefix),
            first.record_hash,
        )
        second = owner.append(admin(clock))
        added, total, current_tip = owner.tail_from(len(prefix), first.record_hash)
        assert added == (second,)
        assert (total, current_tip) == (len(prefix) + 1, second.record_hash)
        clock.advance_ns(DAY_NS)
        third = owner.append(transition(clock, ProviderBookState.NEW, ProviderBookState.OK))
        expected = owner.replay()
        tail, total, current_tip = owner.tail_from(len(prefix), first.record_hash)
        assert tail == expected[len(prefix) :]
        assert (total, current_tip) == (len(expected), third.record_hash)
        assert len(tail) > 1  # Native day boundary records are included in the physical count.
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as restored:
        assert restored.tail_from(len(prefix), first.record_hash) == (
            expected[len(prefix) :],
            len(expected),
            third.record_hash,
        )
        assert restored.replay() == expected
    with pytest.raises(JournalBrokenError):
        restored.tail_from(len(expected), third.record_hash)


@pytest.mark.parametrize("count", [True, False, -1, 1.0, None])
def test_verified_tail_refuses_non_native_or_negative_prefix_counts(
    tmp_path: Path, count: object
) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        with pytest.raises(ValueError, match="journal prefix is unavailable"):
            owner.tail_from(count, GENESIS_HASH)  # type: ignore[arg-type]
        assert owner.replay() == ()


def test_verified_tail_refuses_missing_or_different_original_prefix(tmp_path: Path) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        first = owner.append(transition(clock))
        original = owner.replay()
        for count, tip in (
            (0, first.record_hash),
            (1, first.record_hash),
            (len(original) + 1, first.record_hash),
            (len(original), GENESIS_HASH),
        ):
            with pytest.raises(ValueError, match="journal prefix is unavailable"):
                owner.tail_from(count, tip)
        assert owner.replay() == original
        assert owner.tail_from(len(original), first.record_hash) == (
            (),
            len(original),
            first.record_hash,
        )


def test_append_is_native_hash_chain_and_actual_reopen_preserves_literal_state(
    tmp_path: Path,
) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        assert owner.replay() == ()
        assert owner.tip == GENESIS_HASH
        first = owner.append(transition(clock))
        second = owner.append(transition(clock, ProviderBookState.NEW, ProviderBookState.OK))
        prefix = owner.replay()
        checkpoint = owner.checkpoint()
        expected = owner.replay()
        assert first.prev_hash == prefix[0].record_hash
        assert second.prev_hash == first.record_hash
        assert checkpoint.prev_hash == second.record_hash
        assert isinstance(prefix[0].record, DayAnchorRecord)
        assert prefix[0].record.previous_last_hash == GENESIS_HASH
        assert prefix[0].record.previous_records == 0
        assert isinstance(checkpoint.record, CheckpointRecord)
        assert checkpoint.record.records == 3
        assert checkpoint.record.kind_counts == (
            KindCount(kind=RecordKind.DAY_ANCHOR, count=1),
            KindCount(kind=RecordKind.PROVIDER_STATE, count=2),
        )
        assert checkpoint.record.state_sha256 == canonical_sha256(
            {ProviderId.CLAUDE_CLI.value: "OK"}
        )
        assert checkpoint.record.state_sha256 == state_digest(prefix)
    path = path_of(tmp_path, clock)
    assert stat.S_IMODE(path.stat().st_mode) == PRIVATE_FILE_MODE
    assert verify_chain(path.read_bytes().splitlines()) == expected
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as recovered:
        assert recovered.replay() == expected
        assert recovered.tip == checkpoint.record_hash
        assert state_digest(recovered.replay()) == checkpoint.record.state_sha256


def test_admin_record_and_actual_fsync_finish_before_a_downstream_effect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ManualClock(START_NS)
    events: list[str] = []
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        owner.append(transition(clock))
        record = admin(clock)

        def observe_sync(fd: int) -> None:
            os.fsync(fd)
            if stat.S_ISREG(os.fstat(fd).st_mode):
                written = native_lines(path_of(tmp_path, clock))[-1]
                assert written.record == record
                events.append("record_fsynced")

        monkeypatch.setattr(journal, "_sync", observe_sync)
        accepted = owner.append(record)
        events.append("effect")
        assert accepted.record == record
        assert events == ["record_fsynced", "effect"]


def test_short_writes_complete_the_same_native_line_before_acknowledgement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ManualClock(START_NS)
    writes: list[int] = []
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        owner.append(transition(clock))

        def short_write(fd: int, value: bytes) -> int:
            count = os.write(fd, value[:7])
            writes.append(count)
            return count

        monkeypatch.setattr(journal, "_write", short_write)
        accepted = owner.append(admin(clock))
        assert len(writes) > 1
        assert native_lines(path_of(tmp_path, clock))[-1] == accepted
        assert not owner.broken


def test_partial_write_failure_latches_owner_and_preserves_unacknowledged_tail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ManualClock(START_NS)
    owner = BrainJournal.open(tmp_path, clock, state_digest=state_digest)
    owner.append(transition(clock))
    path = path_of(tmp_path, clock)
    before = path.read_bytes()
    writes = 0

    def partial_then_fail(fd: int, value: bytes) -> int:
        nonlocal writes
        writes += 1
        if writes == 1:
            return os.write(fd, value[:31])
        raise OSError("synthetic failure")

    monkeypatch.setattr(journal, "_write", partial_then_fail)
    with pytest.raises(JournalBrokenError, match=r"^JOURNAL_BROKEN$"):
        owner.append(admin(clock))
    assert owner.broken
    with pytest.raises(JournalBrokenError):
        owner.replay()
    with pytest.raises(JournalBrokenError):
        owner.tail_from(0, GENESIS_HASH)
    with pytest.raises(JournalBrokenError):
        owner.append(admin(clock))
    with pytest.raises(JournalBrokenError):
        owner.checkpoint()
    with pytest.raises(JournalBrokenError):
        _ = owner.tip
    owner.close()
    damaged = path.read_bytes()
    assert damaged.startswith(before)
    assert len(damaged) == len(before) + 31
    with pytest.raises(JournalBrokenError):
        BrainJournal.open(tmp_path, clock, state_digest=state_digest)
    assert path.read_bytes() == damaged


def test_zero_write_has_no_success_and_does_not_destroy_previous_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        owner.append(transition(clock))
        before = path_of(tmp_path, clock).read_bytes()
        monkeypatch.setattr(journal, "_write", lambda _fd, _value: 0)
        with pytest.raises(JournalBrokenError):
            owner.append(admin(clock))
        assert owner.broken
        assert path_of(tmp_path, clock).read_bytes() == before


def test_fsync_failure_never_acknowledges_then_verified_recovery_resyncs_exact_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ManualClock(START_NS)
    owner = BrainJournal.open(tmp_path, clock, state_digest=state_digest)
    owner.append(transition(clock))
    prefix = owner.replay()

    def refuse_sync(_fd: int) -> None:
        raise OSError("synthetic sync failure")

    monkeypatch.setattr(journal, "_sync", refuse_sync)
    with pytest.raises(JournalBrokenError):
        owner.append(admin(clock))
    assert owner.broken
    assert tuple(owner._entries) == prefix
    owner.close()
    raw = path_of(tmp_path, clock).read_bytes()
    assert native_lines(path_of(tmp_path, clock))[-1].record == admin(clock)
    monkeypatch.setattr(journal, "_sync", os.fsync)
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as recovered:
        assert recovered.replay()[-1].record == admin(clock)
    assert path_of(tmp_path, clock).read_bytes() == raw


def test_daily_rotation_has_real_checkpoint_anchor_counts_and_one_continuous_native_chain(
    tmp_path: Path,
) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        first = owner.append(transition(clock))
        old_path = path_of(tmp_path, clock)
        clock.advance_ns(DAY_NS)
        last = owner.append(transition(clock, ProviderBookState.NEW, ProviderBookState.OK))
        complete = owner.replay()
        second_path = path_of(tmp_path, clock)
    old, new = native_lines(old_path), native_lines(second_path)
    checkpoint = old[-1]
    assert isinstance(checkpoint.record, CheckpointRecord)
    assert checkpoint.prev_hash == first.record_hash
    assert checkpoint.record.records == 2
    assert checkpoint.record.kind_counts == (
        KindCount(kind=RecordKind.DAY_ANCHOR, count=1),
        KindCount(kind=RecordKind.PROVIDER_STATE, count=1),
    )
    anchor = new[0]
    assert isinstance(anchor.record, DayAnchorRecord)
    assert anchor.prev_hash == checkpoint.record_hash
    assert anchor.record.previous_last_hash == checkpoint.record_hash
    assert anchor.record.previous_records == 3
    assert anchor.record.utc_day == clock.now_utc_ns() // DAY_NS
    assert last.prev_hash == anchor.record_hash
    assert (
        verify_chain(old_path.read_bytes().splitlines() + second_path.read_bytes().splitlines())
        == complete
    )
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as recovered:
        assert recovered.replay() == complete


@pytest.mark.parametrize(
    "damage",
    ["bitflip", "space", "no_newline", "truncated", "oversize", "blank", "delete", "reorder"],
)
def test_corrupt_bytes_missing_links_and_noncanonical_lines_are_preserved_and_refused(
    tmp_path: Path, damage: str
) -> None:
    clock = ManualClock(START_NS)
    populated(tmp_path, clock)
    path = path_of(tmp_path, clock)
    lines = path.read_bytes().splitlines(keepends=True)
    if damage == "bitflip":
        lines[1] = lines[1].replace(b'"consecutive_faults":0', b'"consecutive_faults":1')
    elif damage == "space":
        lines[1] = b" " + lines[1]
    elif damage == "no_newline":
        lines[-1] = lines[-1][:-1]
    elif damage == "truncated":
        lines[-1] = lines[-1][:-15] + b"\n"
    elif damage == "oversize":
        lines[1] = b"x" * (MAX_LINE_BYTES + 1) + b"\n"
    elif damage == "blank":
        lines.insert(2, b"\n")
    elif damage == "delete":
        del lines[2]
    else:
        lines[1], lines[2] = lines[2], lines[1]
    damaged = b"".join(lines)
    path.write_bytes(damaged)
    with pytest.raises(JournalBrokenError, match=r"^JOURNAL_BROKEN$"):
        BrainJournal.open(tmp_path, clock, state_digest=state_digest)
    assert path.read_bytes() == damaged


def reseal(path: Path, records: list[JournalRecord], previous: str) -> None:
    result = []
    for record in records:
        sealed = JournalEntry.seal(previous, record)
        result.append(sealed.line() + b"\n")
        previous = sealed.record_hash
    path.write_bytes(b"".join(result))


@pytest.mark.parametrize("field", ["tip", "count", "day"])
def test_hash_valid_but_semantically_wrong_daily_anchor_is_refused(
    tmp_path: Path, field: str
) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        owner.append(transition(clock))
        clock.advance_ns(DAY_NS)
        owner.append(admin(clock))
    path = path_of(tmp_path, clock)
    entries = native_lines(path)
    records = [entry.record for entry in entries]
    anchor = records[0]
    assert isinstance(anchor, DayAnchorRecord)
    update: dict[str, object] = (
        {"previous_last_hash": GENESIS_HASH}
        if field == "tip"
        else {"previous_records": anchor.previous_records + 1}
        if field == "count"
        else {"utc_day": anchor.utc_day + 1}
    )
    records[0] = anchor.model_copy(update=update)
    reseal(path, records, entries[0].prev_hash)
    assert verify_chain(path.read_bytes().splitlines(), start=entries[0].prev_hash)
    before = path.read_bytes()
    with pytest.raises(JournalBrokenError):
        BrainJournal.open(tmp_path, clock, state_digest=state_digest)
    assert path.read_bytes() == before


@pytest.mark.parametrize("field", ["counts", "state", "day"])
def test_native_hash_valid_checkpoint_still_must_match_prefix_aggregates_and_state(
    tmp_path: Path, field: str
) -> None:
    clock = ManualClock(START_NS)
    entries = populated(tmp_path, clock)
    path = path_of(tmp_path, clock)
    records = [entry.record for entry in entries]
    checkpoint = records[-1]
    assert isinstance(checkpoint, CheckpointRecord)
    updates: dict[str, object]
    if field == "counts":
        updates = {
            "records": checkpoint.records + 1,
            "kind_counts": (
                KindCount(kind=RecordKind.DAY_ANCHOR, count=1),
                KindCount(kind=RecordKind.PROVIDER_STATE, count=4),
            ),
        }
    elif field == "state":
        updates = {"state_sha256": canonical_sha256({"wrong": "state"})}
    else:
        updates = {"utc_day": checkpoint.utc_day + 1}
    records[-1] = checkpoint.model_copy(update=updates)
    reseal(path, records, GENESIS_HASH)
    assert verify_chain(path.read_bytes().splitlines())
    before = path.read_bytes()
    with pytest.raises(JournalBrokenError):
        BrainJournal.open(tmp_path, clock, state_digest=state_digest)
    assert path.read_bytes() == before


def test_archived_day_without_checkpoint_is_refused_even_with_a_valid_cross_day_chain(
    tmp_path: Path,
) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        owner.append(transition(clock))
        old_path = path_of(tmp_path, clock)
        clock.advance_ns(DAY_NS)
        owner.append(admin(clock))
    old = native_lines(old_path)[:-1]
    old_path.write_bytes(b"".join(entry.line() + b"\n" for entry in old))
    new_path = path_of(tmp_path, clock)
    new = native_lines(new_path)
    anchor = new[0].record
    assert isinstance(anchor, DayAnchorRecord)
    changed = anchor.model_copy(
        update={"previous_last_hash": old[-1].record_hash, "previous_records": len(old)}
    )
    reseal(new_path, [changed, new[1].record], old[-1].record_hash)
    assert verify_chain(old_path.read_bytes().splitlines() + new_path.read_bytes().splitlines())
    before = (old_path.read_bytes(), new_path.read_bytes())
    with pytest.raises(JournalBrokenError):
        BrainJournal.open(tmp_path, clock, state_digest=state_digest)
    assert (old_path.read_bytes(), new_path.read_bytes()) == before


def test_failed_state_strategy_never_acknowledges_checkpoint_or_changes_bytes(
    tmp_path: Path,
) -> None:
    clock = ManualClock(START_NS)

    def broken_strategy(_entries: tuple[JournalEntry, ...]) -> str:
        raise RuntimeError("synthetic projection failure")

    with BrainJournal.open(tmp_path, clock, state_digest=broken_strategy) as owner:
        owner.append(transition(clock))
        before = path_of(tmp_path, clock).read_bytes()
        with pytest.raises(JournalBrokenError):
            owner.checkpoint()
        assert owner.broken
        assert path_of(tmp_path, clock).read_bytes() == before


def test_actual_directory_flock_excludes_second_owner_and_releases_on_close(tmp_path: Path) -> None:
    clock = ManualClock(START_NS)
    first = BrainJournal.open(tmp_path, clock, state_digest=state_digest)
    with pytest.raises(JournalBrokenError):
        BrainJournal.open(tmp_path, clock, state_digest=state_digest)
    first.append(transition(clock))
    expected = first.replay()
    first.close()
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as successor:
        assert successor.replay() == expected


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "fifo", "mode", "unknown", "empty"])
def test_filesystem_ambiguity_is_never_treated_as_an_empty_or_valid_journal(
    tmp_path: Path, kind: str
) -> None:
    clock = ManualClock(START_NS)
    path = path_of(tmp_path, clock)
    if kind == "symlink":
        target = tmp_path.parent / (tmp_path.name + "-target")
        target.write_bytes(b"not a journal\n")
        path.symlink_to(target)
    elif kind == "fifo":
        os.mkfifo(path, PRIVATE_FILE_MODE)
    elif kind == "unknown":
        (tmp_path / "renamed-journal.bak").write_bytes(b"preserved")
    else:
        populated(tmp_path, clock)
        if kind == "hardlink":
            os.link(path, tmp_path.parent / (tmp_path.name + "-link"))
        elif kind == "mode":
            path.chmod(0o644)
        elif kind == "empty":
            path.write_bytes(b"")
    with pytest.raises(JournalBrokenError, match=r"^JOURNAL_BROKEN$"):
        BrainJournal.open(tmp_path, clock, state_digest=state_digest)


def test_replaced_current_path_is_refused_before_appending_to_either_inode(tmp_path: Path) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        owner.append(transition(clock))
        path = path_of(tmp_path, clock)
        original = path.read_bytes()
        moved = tmp_path / "held-original"
        path.rename(moved)
        path.write_bytes(original)
        path.chmod(PRIVATE_FILE_MODE)
        with pytest.raises(JournalBrokenError):
            owner.append(admin(clock))
        assert owner.broken
        assert moved.read_bytes() == original == path.read_bytes()


def test_invalid_native_input_and_foreign_day_do_not_write_or_break_valid_owner(
    tmp_path: Path,
) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        invalid = transition(clock).model_copy(update={"consecutive_faults": -1})
        with pytest.raises(ValueError, match="native brain journal record"):
            owner.append(invalid)
        with pytest.raises(ValueError, match="journal-owned"):
            owner.append(
                DayAnchorRecord(
                    at_utc_ns=START_NS,
                    utc_day=20_000,
                    previous_last_hash=GENESIS_HASH,
                    previous_records=0,
                )
            )
        stale = transition(clock)
        clock.advance_ns(DAY_NS)
        with pytest.raises(ValueError, match="current journal day"):
            owner.append(stale)
        assert owner.replay() == ()
        assert not owner.broken
        assert list(tmp_path.iterdir()) == []


def test_recovery_requires_actual_fsync_success_and_preserves_existing_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ManualClock(START_NS)
    populated(tmp_path, clock)
    path = path_of(tmp_path, clock)
    before = path.read_bytes()

    def failed_sync(_fd: int) -> None:
        raise OSError("synthetic recovery sync failure")

    monkeypatch.setattr(journal, "_sync", failed_sync)
    with pytest.raises(JournalBrokenError):
        BrainJournal.open(tmp_path, clock, state_digest=state_digest)
    assert path.read_bytes() == before


def test_sigterm_in_actual_child_mid_write_preserves_tail_and_startup_refuses_it(
    tmp_path: Path,
) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        owner.append(transition(clock))
    path = path_of(tmp_path, clock)
    before = path.read_bytes()
    source = Path(__file__).resolve().parents[3] / "src"
    child = """
import os, signal, sys
from pathlib import Path
sys.path.insert(0, sys.argv[2])
from trader.agent.brain import journal
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_records import ProviderStateRecord, ProviderBookState
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import ManualClock
clock = ManualClock(int(sys.argv[3]))
def digest(entries):
    states = {}
    for entry in entries:
        if isinstance(entry.record, ProviderStateRecord):
            states[entry.record.provider_id.value] = entry.record.state.value
    return canonical_sha256(states)
owner = journal.BrainJournal.open(Path(sys.argv[1]), clock, state_digest=digest)
def terminate(fd, value):
    os.write(fd, value[:17])
    os.kill(os.getpid(), signal.SIGTERM)
    raise AssertionError('SIGTERM did not terminate child')
journal._write = terminate
owner.append(ProviderStateRecord(
    at_utc_ns=clock.now_utc_ns(), provider_id=ProviderId.CLAUDE_CLI,
    account_id=None, previous=ProviderBookState.NEW, state=ProviderBookState.OK,
    until_utc_ns=None, disabled_reason=None, cause=None, consecutive_faults=0,
))
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", child, str(tmp_path), str(source), str(START_NS)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == -signal.SIGTERM, (result.returncode, result.stderr)
    damaged = path.read_bytes()
    assert damaged.startswith(before)
    assert len(damaged) == len(before) + 17
    with pytest.raises(JournalBrokenError):
        BrainJournal.open(tmp_path, clock, state_digest=state_digest)
    assert path.read_bytes() == damaged


def operation_intent(clock: ManualClock) -> AccountOperationRecordV1:
    """Synthetic valid new-kind DATA, not HUMAN admission or native operation authority."""
    return AccountOperationRecordV1(
        at_utc_ns=clock.now_utc_ns(),
        stage="INTENT",
        provider_id=ProviderId.CLAUDE_CLI,
        account_id=ACCOUNT,
        purpose="LOGOUT",
        request_id="checkpoint-new-kind",
        operation_id="1" * 64,
        admin_record_hash="2" * 64,
        account_add_record_hash="3" * 64,
        previous_operation_record_hash=None,
        context_sha256=None,
        start_nonce=None,
        request=None,
        result=None,
    )


def existing_v2_admin(clock: ManualClock) -> BrainAdminRecordV2:
    return BrainAdminRecordV2.model_validate(
        {
            **admin(clock).body(),
            "v": 2,
            "verb": AdminVerb.ACCOUNT_ADD,
            "plan": VendorPlan.CLAUDE_TEAM,
        },
        strict=True,
    )


@pytest.mark.parametrize("history", ["legacy-only", "new-v1", "existing-v2", "mixed"])
def test_public_checkpoint_routes_native_history_and_reopens_exact_prefix(
    history: str, tmp_path: Path
) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        owner.append(transition(clock))
        if history in {"new-v1", "mixed"}:
            appended = owner.append(operation_intent(clock))
            assert appended.record.kind is RecordKind.ACCOUNT_OPERATION
            assert appended.record.v == 1  # New kind is not rewritten into a new record version.
        if history in {"existing-v2", "mixed"}:
            owner.append(existing_v2_admin(clock))
        prefix = owner.replay()
        checkpoint = owner.checkpoint()
        assert type(checkpoint.record) is (
            CheckpointRecord if history == "legacy-only" else CheckpointRecordV2
        )
        assert checkpoint.prev_hash == prefix[-1].record_hash
        record = checkpoint.record
        assert isinstance(record, (CheckpointRecord, CheckpointRecordV2))
        expected_counts = {
            kind: sum(entry.record.kind is kind for entry in prefix)
            for kind in {entry.record.kind for entry in prefix}
        }
        assert {row.kind: row.count for row in record.kind_counts} == expected_counts
        assert record.records == len(prefix)
        assert record.state_sha256 == state_digest(prefix)
        expected = tuple(entry.line() for entry in owner.replay())
        tip = owner.tip
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as reopened:
        assert tuple(entry.line() for entry in reopened.replay()) == expected
        assert reopened.tip == tip
        assert tuple(entry.line() for entry in reopened.replay())[:-1] == tuple(
            entry.line() for entry in prefix
        )


@pytest.mark.parametrize("mixed", [False, True])
def test_public_day_roll_with_new_v1_kind_preserves_both_daily_checkpoints_and_native_chain(
    mixed: bool, tmp_path: Path
) -> None:
    clock = ManualClock(START_NS)
    first_path = path_of(tmp_path, clock)
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        owner.append(transition(clock))
        if mixed:
            owner.append(existing_v2_admin(clock))
        owner.append(operation_intent(clock))
        prior_tip = owner.tip
        clock.advance_ns(DAY_NS)
        later = owner.append(transition(clock, ProviderBookState.NEW, ProviderBookState.CHECKING))
        first_day = native_lines(first_path)
        checkpoint = first_day[-1]
        assert type(checkpoint.record) is CheckpointRecordV2
        assert checkpoint.prev_hash == prior_tip
        second_path = path_of(tmp_path, clock)
        second_day = native_lines(second_path)
        anchor = second_day[0]
        assert type(anchor.record) is DayAnchorRecord
        assert anchor.prev_hash == checkpoint.record_hash
        assert anchor.record.previous_last_hash == checkpoint.record_hash
        assert anchor.record.previous_records == len(first_day)
        assert later.prev_hash == anchor.record_hash
        final = owner.checkpoint()
        assert type(final.record) is CheckpointRecordV2
        assert final.prev_hash == later.record_hash
        record = final.record
        assert isinstance(record, CheckpointRecordV2)
        assert record.records == 2
        assert {row.kind: row.count for row in record.kind_counts} == {
            RecordKind.DAY_ANCHOR: 1,
            RecordKind.PROVIDER_STATE: 1,
        }
        expected = tuple(entry.line() for entry in owner.replay())
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as reopened:
        assert tuple(entry.line() for entry in reopened.replay()) == expected
        assert reopened.tip == final.record_hash
        assert (
            tuple(entry.line() for entry in native_lines(first_path)) == expected[: len(first_day)]
        )


@pytest.mark.parametrize("damage", ["counts", "state", "legacy-routing"])
def test_hash_valid_modern_checkpoint_damage_is_refused_and_preserved_on_actual_reopen(
    damage: str, tmp_path: Path
) -> None:
    clock = ManualClock(START_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        owner.append(transition(clock))
        owner.append(operation_intent(clock))
        prefix = owner.replay()
        checkpoint = owner.checkpoint()
    assert type(checkpoint.record) is CheckpointRecordV2
    value = checkpoint.record.body()
    if damage == "counts":
        value["kind_counts"] = tuple(
            {"kind": kind, "count": count}
            for kind, count in sorted(
                {
                    RecordKind.DAY_ANCHOR: 1,
                    RecordKind.PROVIDER_STATE: 0,
                    RecordKind.ACCOUNT_OPERATION: 2,
                }.items()
            )
        )
    elif damage == "state":
        value["state_sha256"] = "0" * 64 if value["state_sha256"] != "0" * 64 else "1" * 64
    else:
        value.update(
            v=1,
            kind_counts=tuple(
                {"kind": kind, "count": count}
                for kind, count in sorted(
                    {RecordKind.DAY_ANCHOR: 1, RecordKind.PROVIDER_STATE: 2}.items()
                )
            ),
        )
    altered = (
        CheckpointRecord if damage == "legacy-routing" else CheckpointRecordV2
    ).model_validate(value, strict=True)
    sealed = JournalEntry.seal(checkpoint.prev_hash, altered)
    data = b"".join(entry.line() + b"\n" for entry in (*prefix, sealed))
    path = path_of(tmp_path, clock)
    path.write_bytes(data)
    # Canonical valid hashes alone do not authorize different aggregates, state or format.
    assert tuple(verify_chain(data.splitlines()))[-1].record_hash == sealed.record_hash
    with pytest.raises(JournalBrokenError, match="JOURNAL_BROKEN"):
        BrainJournal.open(tmp_path, clock, state_digest=state_digest)
    assert path.read_bytes() == data
