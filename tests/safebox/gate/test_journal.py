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
    WriteKey,
    WriteState,
)

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux journal (O_NOFOLLOW)")

DAY_NS = 86_400 * 1_000_000_000


def key(client_id: str | None = None) -> WriteKey:
    return WriteKey("BINANCE", "USD_M", "BTCUSDT", client_id or own_id())


def day_files(directory: Path) -> list[Path]:
    return sorted(directory.iterdir())


def test_status_classes_follow_the_boot_id_rule(tmp_path: Path) -> None:
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=FakeClock())
    sent, refused, unknown, held, faulted = (key(own_id("cls", n)) for n in range(1, 6))
    journal.record(sent, "r1", WriteState.INTENT, cancel=False)
    journal.record(sent, "r1", WriteState.SENT, cancel=False, status=200, body='{"ok":1}')
    journal.record(refused, "r2", WriteState.NOT_SENT, cancel=False, phase="CONNECT")
    journal.record(unknown, "r3", WriteState.INTENT, cancel=False)
    journal.record(held, "r4", WriteState.WAITING_CLOCK, cancel=False)
    journal.record(faulted, "r5", WriteState.FAULT, cancel=False, phase="WRITE")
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


def test_rows_are_written_at_once_and_survive_a_reopen(tmp_path: Path) -> None:
    clock = FakeClock()
    first = Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    row = key()
    first.record(row, "r1", WriteState.INTENT, cancel=False)
    (path,) = day_files(tmp_path)
    assert path.read_bytes().count(b"\n") == 1  # write(2) before any sync
    first.record(row, "r1", WriteState.SENT, cancel=False, status=200, body="{}")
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
    journal.record(kept, "r1", WriteState.SENT, cancel=False, status=200, body="{}")
    journal.sync()
    (path,) = day_files(tmp_path)
    synced = path.stat().st_size
    journal.record(lost, "r2", WriteState.INTENT, cancel=False)
    journal.record(lost, "r2", WriteState.SENT, cancel=False, status=200, body="{}")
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
        journal.record(key(own_id("cls", n)), f"r{n}", WriteState.INTENT, cancel=False)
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
    (tmp_path / "notes.txt").write_text("x", encoding="ascii")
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
    journal.record(placed, "p", WriteState.SENT, cancel=False, status=200, body="{}")
    journal.record(placed, "c", WriteState.NOT_SENT, cancel=True)
    assert journal.may_be_live(placed)
    assert not journal.outcome_unknown(placed)
    journal.record(never, "p", WriteState.NOT_SENT, cancel=False)
    assert not journal.may_be_live(never)
    journal.record(unclear, "p", WriteState.INTENT, cancel=False)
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
    journal.record(key(own_id("cls", 1)), "r1", WriteState.INTENT, cancel=False)
    clock.advance(2)
    journal.record(key(own_id("cls", 2)), "r2", WriteState.INTENT, cancel=False)
    journal.close()
    assert [path.name for path in day_files(tmp_path)] == ["2027-01-01.jsonl", "2027-01-02.jsonl"]
    second = json.loads(day_files(tmp_path)[1].read_bytes())
    first = json.loads(day_files(tmp_path)[0].read_bytes())
    assert (second["seq"], second["prev"]) == (2, first["sha"])
    Journal(tmp_path, boot_id=BOOT_A, clock=clock).close()


def test_an_oversize_row_is_refused_before_it_is_written(tmp_path: Path) -> None:
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=FakeClock())
    with pytest.raises(JournalError, match="over the cap"):
        journal.record(key(), "r", WriteState.SENT, cancel=False, status=200, body="x" * 140_000)
    journal.close()
    (path,) = day_files(tmp_path)
    assert path.read_bytes() == b""
