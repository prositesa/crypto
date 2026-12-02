"""The gate journal: write.status with the boot-id rule, the chain, JOURNAL_TAIL_CUT (SI5)."""

import json
import os
import sys
from pathlib import Path

import pytest

from tests.safebox.gate.fakes import BOOT_A, BOOT_B, NOW_UTC_NS, FakeClock, own_id
from trader_safebox.gate import journal as journal_module
from trader_safebox.gate.journal import (
    Journal,
    JournalError,
    StatusAnswer,
    StatusKind,
    WriteAction,
    WriteKey,
    WriteState,
)

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux journal (O_NOFOLLOW)")

DAY_NS = 86_400 * 1_000_000_000


def key(client_id: str | None = None) -> WriteKey:
    return WriteKey("BINANCE", "USD_M", "BTCUSDT", client_id or own_id())


def day_files(directory: Path) -> list[Path]:
    return sorted(directory.glob("*.jsonl"))


def test_status_classes_follow_the_boot_id_rule(tmp_path: Path) -> None:
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=FakeClock())
    sent, refused, unknown, held, faulted = (key(own_id("cls", n)) for n in range(1, 6))
    journal.record(sent, "r1", WriteState.INTENT, action=WriteAction.PLACE)
    journal.record(
        sent, "r1", WriteState.SENT, action=WriteAction.PLACE, status=200, body='{"ok":1}'
    )
    journal.record(refused, "r2", WriteState.NOT_SENT, action=WriteAction.PLACE, phase="CONNECT")
    journal.record(unknown, "r3", WriteState.INTENT, action=WriteAction.PLACE)
    journal.record(held, "r4", WriteState.WAITING_CLOCK, action=WriteAction.PLACE)
    journal.record(faulted, "r5", WriteState.FAULT, action=WriteAction.PLACE, phase="WRITE")
    never = own_id("cls", 9)
    assert journal.status(sent.client_id, BOOT_A) == StatusAnswer(StatusKind.SENT, 200, '{"ok":1}')
    assert journal.status(sent.client_id, BOOT_B) == StatusAnswer(StatusKind.SENT, 200, '{"ok":1}')
    assert journal.status(refused.client_id, BOOT_A).kind is StatusKind.NEVER_SENT
    assert journal.status(never, BOOT_A).kind is StatusKind.NEVER_SENT
    # NEVER_SENT is never answered across a boot-id change (PLAT-13).
    assert journal.status(refused.client_id, BOOT_B).kind is StatusKind.UNKNOWN
    assert journal.status(never, BOOT_B).kind is StatusKind.UNKNOWN
    for row in (unknown, held, faulted):
        assert journal.status(row.client_id, BOOT_A).kind is StatusKind.UNKNOWN
    with pytest.raises(JournalError):
        journal.status(never, "not-a-boot-id")
    journal.close()


def test_scoped_status_uses_original_full_key_across_reopen(tmp_path: Path) -> None:
    """A later placement under the same CID cannot replace a scoped original."""
    clock = FakeClock()
    first = Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    client = own_id("ent")
    original = WriteKey("BINANCE", "USD_M", "ETHUSDT", client)
    newer = WriteKey("BINANCE", "USD_M", "BTCUSDT", client)
    absent = WriteKey("BINANCE", "USD_M", "SOLUSDT", client)
    pending = WriteKey("BINANCE", "USD_M", "ADAUSDT", client)
    first.record(pending, client, WriteState.INTENT, action=WriteAction.PLACE)
    for scope, body in ((original, '{"symbol":"ETHUSDT"}'), (newer, '{"symbol":"BTCUSDT"}')):
        first.record(scope, client, WriteState.INTENT, action=WriteAction.PLACE)
        first.record(
            scope, client, WriteState.SENT, action=WriteAction.PLACE, status=200, body=body
        )
    first.close()
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    try:
        assert journal.status(client, BOOT_A).body == '{"symbol":"BTCUSDT"}'
        assert journal.status_scoped(original, BOOT_A) == StatusAnswer(
            StatusKind.SENT, 200, '{"symbol":"ETHUSDT"}'
        )
        assert journal.status_scoped(newer, BOOT_A).body == '{"symbol":"BTCUSDT"}'
        assert journal.status_scoped(absent, BOOT_A).kind is StatusKind.NEVER_SENT
        assert journal.status_scoped(absent, BOOT_B).kind is StatusKind.UNKNOWN
        assert journal.status_scoped(pending, BOOT_A).kind is StatusKind.UNKNOWN
        with pytest.raises(JournalError):
            journal.status_scoped(original, "not-a-boot-id")
    finally:
        journal.close()


def test_scoped_status_is_unknown_if_original_sent_body_file_disappears(tmp_path: Path) -> None:
    """A retained placement index cannot establish an unreadable original SENT body."""
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=FakeClock())
    client = own_id("ent")
    original = WriteKey("BINANCE", "USD_M", "ETHUSDT", client)
    journal.record(original, client, WriteState.INTENT, action=WriteAction.PLACE)
    journal.record(
        original,
        client,
        WriteState.SENT,
        action=WriteAction.PLACE,
        status=200,
        body='{"symbol":"ETHUSDT"}',
    )
    (body_file,) = day_files(tmp_path)
    moved = body_file.with_suffix(".unavailable")
    try:
        body_file.rename(moved)
        assert journal.status_scoped(original, BOOT_A).kind is StatusKind.UNKNOWN
    finally:
        if moved.exists():
            moved.rename(body_file)
        journal.close()


def test_rows_are_written_at_once_and_survive_a_reopen(tmp_path: Path) -> None:
    clock = FakeClock()
    first = Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    row = key()
    first.record(row, "r1", WriteState.INTENT, action=WriteAction.PLACE)
    (path,) = day_files(tmp_path)
    assert path.read_bytes().count(b"\n") == 1  # write(2) before any sync
    first.record(row, "r1", WriteState.SENT, action=WriteAction.PLACE, status=200, body="{}")
    first.close()
    second = Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    assert second.tail_cut is None
    assert second.status(row.client_id, BOOT_A) == StatusAnswer(StatusKind.SENT, 200, "{}")
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    second.close()


def test_power_cut_answers_unknown_never_never_sent_and_sbox_starts(tmp_path: Path) -> None:
    clock = FakeClock()
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    kept, lost = key(own_id("cls", 1)), key(own_id("cls", 2))
    journal.record(kept, "r1", WriteState.SENT, action=WriteAction.PLACE, status=200, body="{}")
    journal.sync()
    (path,) = day_files(tmp_path)
    synced = path.stat().st_size
    journal.record(lost, "r2", WriteState.INTENT, action=WriteAction.PLACE)
    journal.record(lost, "r2", WriteState.SENT, action=WriteAction.PLACE, status=200, body="{}")
    journal.close()
    whole = path.read_bytes()
    path.write_bytes(whole[:synced] + whole[synced : synced + 40])  # last fdatasync + torn half
    assert journal_module.inspect(tmp_path) is not None
    assert path.stat().st_size == synced + 40  # inspect changes nothing
    after = Journal(tmp_path, boot_id=BOOT_B, clock=clock)
    assert after.tail_cut is not None
    assert (after.tail_cut.file, after.tail_cut.offset, after.tail_cut.cut_bytes) == (
        path.name,
        synced,
        40,
    )
    assert after.status(lost.client_id, BOOT_A).kind is StatusKind.UNKNOWN
    assert after.status(kept.client_id, BOOT_A).kind is StatusKind.SENT
    lines = path.read_bytes().splitlines()
    cut_row = json.loads(lines[-1])
    assert cut_row["kind"] == "JOURNAL_TAIL_CUT"
    assert cut_row["row"] == {"bytes": 40, "file": path.name, "offset": synced}
    assert cut_row["boot_id"] == BOOT_B
    after.close()
    again = Journal(tmp_path, boot_id=BOOT_B, clock=clock)  # the chain continues from the cut
    assert again.tail_cut is None
    again.close()


def test_a_changed_middle_row_or_a_torn_older_file_refuses_the_start(tmp_path: Path) -> None:
    clock = FakeClock()
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    for n in range(1, 4):
        journal.record(key(own_id("cls", n)), f"r{n}", WriteState.INTENT, action=WriteAction.PLACE)
    journal.close()
    (path,) = day_files(tmp_path)
    original = path.read_bytes()
    path.write_bytes(original.replace(b'"r2"', b'"rX"'))
    with pytest.raises(JournalError, match="corrupt"):
        Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    with pytest.raises(JournalError, match="corrupt"):
        journal_module.inspect(tmp_path)
    path.write_bytes(original + b'{"torn')
    later = tmp_path / "2099-01-01.jsonl"
    later.write_bytes(b"")
    with pytest.raises(JournalError, match="corrupt"):
        Journal(tmp_path, boot_id=BOOT_A, clock=clock)


def test_foreign_entries_symlinks_and_hard_links_are_refused(tmp_path: Path) -> None:
    clock = FakeClock()
    Journal(tmp_path, boot_id=BOOT_A, clock=clock).close()
    (path,) = day_files(tmp_path)
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    with pytest.raises(JournalError, match="foreign"):
        Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    (tmp_path / "notes.txt").unlink()
    other = tmp_path.parent / (tmp_path.name + "-outside")
    other.write_bytes(b"")
    link = tmp_path / "2026-12-31.jsonl"
    link.symlink_to(other)
    with pytest.raises(JournalError, match="refused"):
        Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    link.unlink()
    os.link(path, other.with_suffix(".hard"))
    with pytest.raises(JournalError, match="refused"):
        Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    with pytest.raises(JournalError, match="boot id"):
        Journal(tmp_path, boot_id="nope", clock=clock)


def test_cancel_rows_never_hide_the_placement_and_unresolved_rows_resolve(tmp_path: Path) -> None:
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=FakeClock())
    placed, never, unclear = key(own_id("ent", 1)), key(own_id("ent", 2)), key(own_id("ent", 3))
    assert not journal.may_be_live(placed)
    journal.record(placed, "p", WriteState.SENT, action=WriteAction.PLACE, status=200, body="{}")
    journal.record(placed, "c", WriteState.NOT_SENT, action=WriteAction.CANCEL)
    assert journal.may_be_live(placed)
    assert not journal.outcome_unknown(placed)
    journal.record(never, "p", WriteState.NOT_SENT, action=WriteAction.PLACE)
    assert not journal.may_be_live(never)
    journal.record(unclear, "p", WriteState.INTENT, action=WriteAction.PLACE)
    assert journal.outcome_unknown(unclear)
    assert journal.unresolved() == (unclear,)
    journal.resolve(unclear, seen=False)
    assert journal.unresolved() == ()
    assert not journal.may_be_live(unclear)
    with pytest.raises(JournalError, match="nothing to resolve"):
        journal.resolve(unclear, seen=True)
    journal.close()


def test_the_chain_runs_across_utc_day_files(tmp_path: Path) -> None:
    clock = FakeClock(utc_ns=NOW_UTC_NS + DAY_NS - 1)
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    journal.record(key(own_id("cls", 1)), "r1", WriteState.INTENT, action=WriteAction.PLACE)
    clock.advance(2)
    journal.record(key(own_id("cls", 2)), "r2", WriteState.INTENT, action=WriteAction.PLACE)
    journal.close()
    assert [path.name for path in day_files(tmp_path)] == ["2027-01-01.jsonl", "2027-01-02.jsonl"]
    second = json.loads(day_files(tmp_path)[1].read_bytes())
    first = json.loads(day_files(tmp_path)[0].read_bytes())
    assert (second["seq"], second["prev"]) == (2, first["sha"])
    Journal(tmp_path, boot_id=BOOT_A, clock=clock).close()


def test_an_oversize_row_is_refused_before_it_is_written(tmp_path: Path) -> None:
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=FakeClock())
    with pytest.raises(JournalError, match="over the cap"):
        journal.record(
            key(), "r", WriteState.SENT, action=WriteAction.PLACE, status=200, body="x" * 140_000
        )
    journal.close()
    (path,) = day_files(tmp_path)
    assert path.read_bytes() == b""


def test_status_and_unresolved_read_placements_never_their_cancels_or_amends(
    tmp_path: Path,
) -> None:
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=FakeClock())
    resting, faulted = key(own_id("ent", 1)), key(own_id("ent", 2))
    placed = StatusAnswer(StatusKind.SENT, 200, '{"placed":1}')
    journal.record(
        resting, "p", WriteState.SENT, action=WriteAction.PLACE, status=200, body='{"placed":1}'
    )
    journal.record(resting, "c", WriteState.NOT_SENT, action=WriteAction.CANCEL, phase="CONNECT")
    assert journal.status(resting.client_id, BOOT_A) == placed  # never NEVER_SENT: it rests
    journal.record(
        resting, "c", WriteState.SENT, action=WriteAction.CANCEL, status=200, body='{"c":1}'
    )
    journal.record(resting, "a", WriteState.FAULT, action=WriteAction.AMEND, phase="WRITE")
    assert journal.status(resting.client_id, BOOT_A) == placed
    assert journal.unresolved() == ()
    journal.record(faulted, "p", WriteState.FAULT, action=WriteAction.PLACE, phase="WRITE")
    journal.record(
        faulted, "c", WriteState.SENT, action=WriteAction.CANCEL, status=200, body='{"c":2}'
    )
    journal.record(faulted, "a", WriteState.NOT_SENT, action=WriteAction.AMEND)
    assert journal.unresolved() == (faulted,)
    assert journal.outcome_unknown(faulted)
    assert journal.status(faulted.client_id, BOOT_A).kind is StatusKind.UNKNOWN
    journal.close()
    reopened = Journal(tmp_path, boot_id=BOOT_A, clock=FakeClock())
    assert reopened.status(resting.client_id, BOOT_A) == placed
    assert reopened.unresolved() == (faulted,)
    reopened.close()


def test_a_backward_clock_step_across_midnight_keeps_the_newest_file(tmp_path: Path) -> None:
    clock = FakeClock(utc_ns=NOW_UTC_NS + DAY_NS - 2_000_000_000)  # 23:59:58
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    journal.record(key(own_id("cls", 1)), "r1", WriteState.INTENT, action=WriteAction.PLACE)
    clock.advance(3_000_000_000)  # 00:00:01
    journal.record(key(own_id("cls", 2)), "r2", WriteState.INTENT, action=WriteAction.PLACE)
    clock.utc_ns -= 4_000_000_000  # an NTP step back to 23:59:57
    journal.record(key(own_id("cls", 3)), "r3", WriteState.INTENT, action=WriteAction.PLACE)
    journal.close()
    first, second = day_files(tmp_path)
    assert (first.name, second.name) == ("2027-01-01.jsonl", "2027-01-02.jsonl")
    assert [json.loads(line)["seq"] for line in second.read_bytes().splitlines()] == [2, 3]
    again = Journal(tmp_path, boot_id=BOOT_A, clock=clock)  # still before midnight by the clock
    again.record(key(own_id("cls", 4)), "r4", WriteState.INTENT, action=WriteAction.PLACE)
    again.close()
    assert [path.name for path in day_files(tmp_path)] == [first.name, second.name]
    Journal(tmp_path, boot_id=BOOT_A, clock=clock).close()


def test_a_symlink_planted_at_the_next_day_is_refused_at_rollover(tmp_path: Path) -> None:
    clock = FakeClock(utc_ns=NOW_UTC_NS + DAY_NS - 1_000_000_000)
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    journal.record(key(own_id("cls", 1)), "r1", WriteState.INTENT, action=WriteAction.PLACE)
    target = tmp_path.parent / (tmp_path.name + "-target")
    target.write_bytes(b"")
    (tmp_path / "2027-01-02.jsonl").symlink_to(target)
    clock.advance(2_000_000_000)
    with pytest.raises(JournalError, match="refused"):
        journal.record(key(own_id("cls", 2)), "r2", WriteState.INTENT, action=WriteAction.PLACE)
    assert target.read_bytes() == b""
    journal.close()  # the open day file is still the one it closes
    (first,) = (path for path in day_files(tmp_path) if not path.is_symlink())
    assert len(first.read_bytes().splitlines()) == 1


def test_start_reads_only_the_days_after_the_anchor_and_holds_one_day(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = FakeClock()
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    old_sent, old_unclear, old_never = key("old-sent"), key("old-unclear"), key("old-never")
    journal.record(old_sent, "r", WriteState.INTENT, action=WriteAction.PLACE)
    journal.record(
        old_sent, "r", WriteState.SENT, action=WriteAction.PLACE, status=200, body='{"orderId":7}'
    )
    journal.record(old_sent, "c", WriteState.NOT_SENT, action=WriteAction.CANCEL)
    journal.record(old_unclear, "r", WriteState.FAULT, action=WriteAction.PLACE, phase="WRITE")
    journal.record(old_never, "r", WriteState.NOT_SENT, action=WriteAction.PLACE)
    for day in range(1, 31):
        clock.advance(DAY_NS)
        for number in range(20):
            journal.record(
                key(f"day{day}-{number}"),
                "r",
                WriteState.SENT,
                action=WriteAction.PLACE,
                status=200,
                body="{}",
            )
        journal.sync()
        assert len(journal._recent) == 20  # the open day only, and no body is kept
    journal.close()
    assert len(day_files(tmp_path)) == 31
    read: list[str] = []
    real = journal_module._read_file

    def counting(path: Path) -> bytes:
        read.append(path.name)
        return real(path)

    monkeypatch.setattr(journal_module, "_read_file", counting)
    again = Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    assert [name for name in read if name.endswith(".jsonl")] == [day_files(tmp_path)[-1].name]
    assert len(again._recent) == 20
    assert again.status(old_sent.client_id, BOOT_A) == StatusAnswer(
        StatusKind.SENT, 200, '{"orderId":7}'
    )
    assert again.status(old_never.client_id, BOOT_A).kind is StatusKind.NEVER_SENT
    assert again.status(old_unclear.client_id, BOOT_A).kind is StatusKind.UNKNOWN
    assert again.status("day3-4", BOOT_A) == StatusAnswer(StatusKind.SENT, 200, "{}")
    assert again.may_be_live(old_sent)
    assert not again.may_be_live(old_never)
    assert again.outcome_unknown(old_unclear)
    assert again.placement_symbols("BINANCE", "USD_M", old_sent.client_id) == {"BTCUSDT"}
    assert again.unresolved() == (old_unclear,)
    again.resolve(old_unclear, seen=True)
    assert again.unresolved() == ()
    assert again.status(old_unclear.client_id, BOOT_A).kind is StatusKind.UNKNOWN  # SEEN
    first = day_files(tmp_path)[0]
    first.write_bytes(first.read_bytes().replace(b'{\\"orderId\\":7}', b'{\\"orderId\\":8}'))
    # A folded row that no longer matches its sha is never answered SENT.
    assert again.status(old_sent.client_id, BOOT_A).kind is StatusKind.UNKNOWN
    again.close()


def test_a_lost_index_replays_every_day_and_a_wrong_anchor_refuses_the_start(
    tmp_path: Path,
) -> None:
    clock = FakeClock()
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    old = key("old")
    journal.record(old, "r", WriteState.SENT, action=WriteAction.PLACE, status=200, body='{"a":1}')
    for number in range(3):
        clock.advance(DAY_NS)
        journal.record(key(f"later-{number}"), "r", WriteState.INTENT, action=WriteAction.PLACE)
        journal.sync()
    journal.close()
    anchor = json.loads((tmp_path / journal_module.ANCHOR_FILE).read_bytes())
    assert anchor["file"] == "2027-01-03.jsonl"
    (tmp_path / journal_module.INDEX_FILE).unlink()
    again = Journal(tmp_path, boot_id=BOOT_A, clock=clock)  # the anchor is ahead of the index
    assert again.status(old.client_id, BOOT_A) == StatusAnswer(StatusKind.SENT, 200, '{"a":1}')
    assert [found.client_id for found in again.unresolved()] == ["later-0", "later-1", "later-2"]
    again.close()
    path = tmp_path / journal_module.ANCHOR_FILE
    wrong = dict(anchor, sha="f" * 64)
    path.write_bytes(json.dumps(wrong, sort_keys=True, separators=(",", ":")).encode())
    with pytest.raises(JournalError, match="corrupt"):
        Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    with pytest.raises(JournalError, match="corrupt"):
        journal_module.inspect(tmp_path)
    for broken in (b"not json", b'{"file":"2027-02-30.jsonl","seq":1,"sha":"' + b"a" * 64 + b'"}'):
        path.write_bytes(broken)
        with pytest.raises(JournalError, match="corrupt"):
            Journal(tmp_path, boot_id=BOOT_A, clock=clock)


def test_an_index_that_is_not_a_single_regular_file_is_refused(tmp_path: Path) -> None:
    clock = FakeClock()
    Journal(tmp_path, boot_id=BOOT_A, clock=clock).close()
    index = tmp_path / journal_module.INDEX_FILE
    other = tmp_path.parent / (tmp_path.name + "-index")
    index.rename(other)
    index.symlink_to(other)
    with pytest.raises(JournalError, match="refused"):
        Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    with pytest.raises(JournalError, match="refused"):
        journal_module.inspect(tmp_path)
