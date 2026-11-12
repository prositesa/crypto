"""H2-D1: an unterminated final EJ row is a torn tail of the physical journal, never a verified row.

The real preallocated, fsynced EmergencyJournal (Linux). A final row whose JSON is complete but
whose terminating newline is still the 0x00 filler (a write that stopped one byte short) must be
judged exactly like the existing torn tail: the same-boot reopen refuses and changes no byte, so
no later append lands on that row's line, and the preserved bytes still read every possibly-sent
DISPATCH as sent (never NOT_SENT).
"""

import errno
import os
from pathlib import Path

import pytest

from tests.unit.execution.test_ejournal import physical, private_directory, safety_record
from trader_domain.exec_ids import DispatchKey
from trader_domain.exec_journal import DispatchRecord, SinkFailureError, ej_chain_verify, ej_replay

ACTIVE = "boot-one.ejl"


def write_exits(directory: Path, count: int, *, last_sent: bool = True) -> list[DispatchRecord]:
    """INTENT and DISPATCH rows of ``count`` safety exits (the last DISPATCH only if asked)."""
    records = [safety_record(seed) for seed in range(count)]
    journal = physical(directory)
    try:
        for index, record in enumerate(records):
            journal.reserve(record)
            if index < count - 1 or last_sent:
                assert journal.claim_sent(record)
    finally:
        journal.close()
    return records


def content_end(data: bytes) -> int:
    """The first filler byte; everything after it is still the zero preallocation."""
    end = data.index(b"\0")
    assert not any(data[end:])
    return end


def marked(data: bytes) -> dict[DispatchKey, bool]:
    return {item.key: item.marked_sent for item in ej_replay(data).dispatches}


def refuse_reopen_for_replay(directory: Path) -> None:
    """The reopen refuses BECAUSE the journal needs replay, not for an unrelated reason (lock,
    directory, preallocation, spare): __init__ maps every refusal to one generic code `from
    None`, which still keeps the original refusal as __context__."""
    with pytest.raises(SinkFailureError) as refused:
        physical(directory)
    assert refused.value.args == ("EMERGENCY_JOURNAL_UNAVAILABLE",)
    context = refused.value.__context__
    assert type(context) is SinkFailureError
    assert context.args == ("JOURNAL_REPLAY_REQUIRED",)


@pytest.mark.parametrize("last_row", ["dispatch", "intent"])
def test_final_row_without_its_newline_is_a_torn_tail_and_the_reopen_refuses(
    tmp_path: Path, last_row: str
) -> None:
    directory = private_directory(tmp_path)
    first, second = write_exits(directory, 2, last_sent=last_row == "dispatch")
    target = directory / ACTIVE
    end = content_end(target.read_bytes())
    with target.open("r+b") as stream:  # lose ONLY the newline that ends the final row
        stream.seek(end - 1)
        stream.write(b"\0")
    cut = target.read_bytes()
    assert cut[end - 2 : end] == b"}\0"  # the final row's JSON is complete (cut == end)
    refuse_reopen_for_replay(directory)
    assert target.read_bytes() == cut
    sent = marked(cut)
    assert sent[first.key] is True
    # A complete DISPATCH row may have left: it reads sent, never NOT_SENT.
    assert sent[second.key] is (last_row == "dispatch")


def test_a_dispatch_write_one_byte_short_then_failing_refuses_the_same_boot_reopen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = private_directory(tmp_path)
    first, second = safety_record(0), safety_record(1)
    journal = physical(directory)
    native = os.pwrite
    calls: list[int] = []

    def short(fd: int, data: bytes, offset: int) -> int:
        calls.append(offset)
        if len(calls) == 1:
            return native(fd, data[:-1], offset)  # the row's JSON, not its newline
        raise OSError(errno.EIO, "synthetic second pwrite failure")

    try:
        journal.reserve(first)
        assert journal.claim_sent(first)
        journal.reserve(second)
        with monkeypatch.context() as patched:
            patched.setattr(os, "pwrite", short)
            with pytest.raises(SinkFailureError):
                journal.claim_sent(second)
        assert len(calls) == 2  # the short write and the failing completion
    finally:
        journal.close()
    target = directory / ACTIVE
    cut = target.read_bytes()
    end = content_end(cut)
    assert cut[end - 1 : end] == b"}"
    refuse_reopen_for_replay(directory)
    assert target.read_bytes() == cut
    sent = marked(cut)
    assert sent[first.key] is True
    assert sent[second.key] is True  # possibly handed onward by the chain: never NOT_SENT


@pytest.mark.parametrize("form", ["joined", "zeroed"])
def test_a_missing_newline_on_a_non_final_row_is_still_an_invalid_journal(
    tmp_path: Path, form: str
) -> None:
    directory = private_directory(tmp_path)
    write_exits(directory, 2)
    target = directory / ACTIVE
    data = target.read_bytes()
    end = content_end(data)
    assert data[:end].count(b"\n") == 4  # INTENT a, DISPATCH a, INTENT b, DISPATCH b
    newline = data.index(b"\n", data.index(b"\n") + 1)  # the end of DISPATCH a, not the final row
    if form == "joined":  # DISPATCH a and INTENT b on one line; the filler keeps the size
        broken = data[:newline] + data[newline + 1 :] + b"\0"
        expected = "EJ_INVALID_ROW"
    else:
        broken = data[:newline] + b"\0" + data[newline + 1 :]
        expected = "EJ_NONZERO_AFTER_SPARE_TAIL"
    assert len(broken) == len(data)
    target.write_bytes(broken)
    checked = ej_chain_verify(broken)
    assert not checked.verified
    assert not checked.torn_tail
    assert expected in checked.problems
    refuse_reopen_for_replay(directory)
    assert target.read_bytes() == broken


def test_a_well_terminated_journal_reopens_unchanged_and_appends_on_a_new_line(
    tmp_path: Path,
) -> None:
    directory = private_directory(tmp_path)
    first, second = write_exits(directory, 2)
    third = safety_record(2)
    target = directory / ACTIVE
    before = target.read_bytes()
    end = content_end(before)
    assert before[end - 1 : end] == b"\n"
    reopened = physical(directory)
    try:
        assert reopened.read_bytes() == before
        assert not reopened.claim_sent(second)  # reloaded DISPATCH: already handed
        reopened.reserve(third)
        assert reopened.claim_sent(third)
        after = reopened.read_bytes()
    finally:
        reopened.close()
    assert after[:end] == before[:end]
    grown = content_end(after)
    assert after[grown - 1 : grown] == b"\n"
    checked = ej_chain_verify(after)
    assert checked.verified
    assert not checked.torn_tail
    assert len(checked.rows) == 6  # two rows for each of the three exits
    assert not ej_replay(after).halted
    assert marked(after) == {first.key: True, second.key: True, third.key: True}


def test_an_empty_preallocated_journal_still_reopens_and_appends(tmp_path: Path) -> None:
    directory = private_directory(tmp_path)
    physical(directory).close()
    target = directory / ACTIVE
    assert not any(target.read_bytes())
    record = safety_record()
    reopened = physical(directory)
    try:
        reopened.reserve(record)
        assert reopened.claim_sent(record)
        data = reopened.read_bytes()
    finally:
        reopened.close()
    assert ej_chain_verify(data).verified
    assert marked(data) == {record.key: True}
