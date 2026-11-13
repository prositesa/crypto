"""P5 H2: an EmergencyJournal torn tail, at every byte INSIDE the last append.

Owner document: .cache/p5-design/PLAN.md task H2 ("an EmergencyJournal torn tail"), E5 (the
physical emergency journal: preallocated, fsynced before the send; "a torn source is preserved
for replay"), 7.6 S3 ("merge any pending EmergencyJournal file (EJ_REPLAY, idempotent)") and N7.
Written by a non-author of the code under test.

The real EmergencyJournal writes two safety exits on a real preallocated file: INTENT a,
DISPATCH a, INTENT b, DISPATCH b (each row fsynced before the call returns, so before any byte
of that exit could leave). The power then fails in the middle of an append: the file keeps a
prefix of the row and the preallocated zeros after it.

Exactly which cuts are covered: a row of ``n`` bytes plus its newline is cut so that 1 to
``n - 1`` of its bytes remain. For the last DISPATCH row that is every such cut; for the INTENT
row before it every third one (the domain checks), and about four evenly spaced ones per row for
the physical reopen. NOT covered: a cut that keeps 0 bytes of the row (that is simply the
previous complete journal) and the cut that keeps all ``n`` bytes but not the newline
(``cut == end``: a complete final row without its terminating newline). That last boundary is
product defect H2-D1 (owner E5): the physical journal reopens over it and appends the next row
onto the same line, and the durable DISPATCH row before it then reads back NOT sent. Reproducer:
C:/Users/NSDAA/CRYPTO/.cache/hardening/h2/defects/ej_unterminated_row_append.py. No test here
asserts on it, so this module stays green until E5 fixes it; the case belongs here then.

For each covered cut of the last DISPATCH row and of the INTENT row before it:

* the chain verifies, the tail is reported torn (never a chain break), and every complete row is
  read back;
* the replay keeps every complete row's dispatch; a torn DISPATCH row never counts as sent (its
  fsync never returned, so its exit never left: N7 settles it NOT_SENT), while the complete
  DISPATCH row of the other exit still counts as sent (it may have left: never NOT_SENT);
* the physical journal refuses to open over a torn tail (JOURNAL_REPLAY_REQUIRED, no append
  after a torn row) and leaves every byte of the file as it was, for the replay.

The control: nonzero bytes after the zeros are not a torn append but a broken source.
"""

from pathlib import Path
from typing import Final

from tests.unit.execution.test_ejournal import physical, private_directory, safety_record
from trader_domain import exec_journal
from trader_domain.exec_journal import DispatchRecord, SinkFailureError

FILE_NAME: Final = "boot-one.ejl"
SAMPLED_CUTS: Final = 4
"""Physical reopen attempts per torn row (each reads the whole preallocated file)."""
INTENT_STEP: Final = 3
"""Every third prefix of the INTENT row (the DISPATCH row, the one that decides whether an exit
may have left, is cut at every byte)."""


def written(directory: Path) -> tuple[bytes, list[int], DispatchRecord, DispatchRecord]:
    """The journal's bytes up to its preallocated zeros, the row starts, the two exits."""
    first, second = safety_record(0), safety_record(1)
    journal = physical(directory)
    try:
        journal.reserve(first)
        assert journal.claim_sent(first)
        journal.reserve(second)
        assert journal.claim_sent(second)
        data = journal.read_bytes()
    finally:
        journal.close()
    content = data[: data.index(b"\0")]
    starts = [0]
    starts.extend(index + 1 for index, byte in enumerate(content) if byte == ord("\n"))
    assert len(starts) == 5  # four rows and the end
    return content, starts, first, second


def _replayed(data: bytes) -> dict[object, tuple[DispatchRecord | None, bool]]:
    replay = exec_journal.ej_replay(data)
    assert not replay.halted, replay.problems
    return {item.key: (item.record, item.marked_sent) for item in replay.dispatches}


def check_every_torn_prefix(
    content: bytes,
    starts: list[int],
    first: DispatchRecord,
    second: DispatchRecord,
    *,
    intent_step: int = INTENT_STEP,
) -> int:
    """The domain half of the module docstring: every cut strictly inside the DISPATCH row
    (1 to n - 1 of its n bytes kept), every ``intent_step``-th such cut of the INTENT row before
    it; returns the cuts checked. ``cut == end`` (the row complete, its newline lost) is defect
    H2-D1 and deliberately outside this range."""
    cuts = 0
    for row, step in ((2, intent_step), (3, 1)):  # INTENT b, then DISPATCH b
        begin, end = starts[row], starts[row + 1] - 1  # ``end`` is the row's newline
        for cut in range(begin + 1, end, step):  # never ``end`` itself: defect H2-D1
            torn = content[:cut] + b"\0" * 64
            checked = exec_journal.ej_chain_verify(torn)
            assert checked.verified, (row, cut - begin, checked.problems)
            assert checked.torn_tail, (row, cut - begin)
            assert len(checked.rows) == row
            seen = _replayed(torn)
            assert seen[first.key] == (first, True)  # complete DISPATCH a: it may have left
            if row == 3:
                assert seen[second.key] == (second, False)  # torn DISPATCH b: never left
            else:
                assert second.key not in seen  # torn INTENT b: nothing of b is durable
            cuts += 1
    return cuts


def tear(path: Path, at: int, end: int) -> None:
    """The append at ``at`` was cut by the power failure: zeros from ``at`` to ``end``."""
    with path.open("r+b") as stream:
        stream.seek(at)
        stream.write(b"\0" * (end - at))


def check_physical_reopen_refuses(directory: Path, content: bytes, starts: list[int]) -> None:
    """For about four evenly spaced cuts strictly inside each torn row (never ``cut == end``,
    defect H2-D1): no open, and not one byte of the file changes."""
    path = directory / FILE_NAME
    original = path.read_bytes()
    for row in (2, 3):
        begin, end = starts[row], starts[row + 1] - 1
        step = max(1, (end - begin) // SAMPLED_CUTS)
        for cut in range(begin + 1, end, step):
            path.write_bytes(original)
            tear(path, cut, len(content))
            before = path.read_bytes()
            assert exec_journal.ej_chain_verify(before).torn_tail
            try:
                reopened = physical(directory)
            except SinkFailureError:
                pass
            else:
                reopened.close()
                raise AssertionError(f"opened over a torn row {row} cut at {cut - begin}")
            assert path.read_bytes() == before, (row, cut - begin)
    path.write_bytes(original)


def test_a_torn_tail_at_every_byte_keeps_every_complete_row_and_never_counts_a_torn_send(
    tmp_path: Path,
) -> None:
    content, starts, first, second = written(private_directory(tmp_path))
    cuts = check_every_torn_prefix(content, starts, first, second)
    intent_cuts = len(range(starts[2] + 1, starts[3] - 1, INTENT_STEP))
    assert cuts == intent_cuts + (starts[4] - starts[3] - 2)


def test_the_physical_journal_never_appends_after_a_torn_tail_and_keeps_its_bytes(
    tmp_path: Path,
) -> None:
    directory = private_directory(tmp_path)
    content, starts, _first, _second = written(directory)
    check_physical_reopen_refuses(directory, content, starts)
    assert (directory / FILE_NAME).stat().st_size > len(content)  # the preallocation stays


def test_nonzero_bytes_after_the_zeros_are_a_broken_source_not_a_torn_tail(
    tmp_path: Path,
) -> None:
    content, starts, _first, _second = written(private_directory(tmp_path))
    broken = content[: starts[3] + 5] + b"\0" * 16 + b"{garbage}" + b"\0" * 16
    checked = exec_journal.ej_chain_verify(broken)
    assert not checked.verified
    assert "EJ_NONZERO_AFTER_SPARE_TAIL" in checked.problems
    assert exec_journal.ej_replay(broken).halted
