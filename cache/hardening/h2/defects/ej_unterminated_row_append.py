"""P5 H2 defect H2-D1 reproducer: EmergencyJournal reopens over an unterminated final row.

Owner of the code: E5 (src/trader/execution/ejournal.py, EmergencyJournal._reload and _append).
Found by the independent H2 review (cut == end, a boundary the H2 torn-tail test does not cover).

Exit status: 1 while the defect is present, 0 once it is fixed, 2 when it cannot run here.

What it does, on the REAL physical journal (Linux only: posix_fallocate, a private directory fd,
os.geteuid; run it in the gate image or on trader-test):

1. A real preallocated EmergencyJournal writes two safety exits: INTENT a, DISPATCH a,
   INTENT b, DISPATCH b (each fsynced).
2. Only the newline byte that ends the last row (DISPATCH b) is lost: it becomes 0x00, the
   preallocated filler. The row's JSON is complete. ``_write_all`` can leave exactly this after a
   partial ``pwrite`` that stopped one byte short, followed by a same-boot reopen.
3. ej_chain_verify judges that file verified=True, torn_tail=False and ej_replay does not halt,
   so the journal of the same boot is reopened (no JOURNAL_REPLAY_REQUIRED).
4. The reopened journal appends the next exit (INTENT c, DISPATCH c). ``_end`` is the first zero
   byte, so INTENT c is written onto the SAME line as DISPATCH b.
5. The file no longer verifies (EJ_INVALID_ROW / EJ_CHAIN_BREAK), the replay halts, and the
   durable, fsynced DISPATCH row of b (an exit that may have left) no longer reads back as
   sent: an exit that may have reached the venue looks NOT_SENT to N7. Observed in the gate
   image (python 3.14.8, worktree at daf307e45): before the reopen verified=True
   torn_tail=False; after the append verified=False, problems EJ_CHAIN_BREAK + EJ_INVALID_ROW,
   replay halted, marked sent a=True b=False c=True.

Fixed means either: the reopen in step 3 refuses (SinkFailureError), or the appended journal
verifies, does not halt and reads a, b and c back as sent.

Usage:  python -I ej_unterminated_row_append.py <repository root>
"""

import sys
import tempfile
from pathlib import Path

DEFECT = 1
FIXED = 0
CANNOT_RUN = 2
FILE_NAME = "boot-one.ejl"


def main() -> int:
    if len(sys.argv) != 2:  # noqa: PLR2004 - the script name and the repository root
        print("usage: ej_unterminated_row_append.py <repository root>")
        return CANNOT_RUN
    if not sys.platform.startswith("linux"):
        print("CANNOT RUN: the physical EmergencyJournal is Linux only")
        return CANNOT_RUN
    root = Path(sys.argv[1]).resolve()
    sys.path[:0] = [str(root / "src"), str(root)]

    from tests.unit.execution.test_ejournal import physical, safety_record  # noqa: PLC0415
    from trader_domain import exec_journal  # noqa: PLC0415
    from trader_domain.exec_journal import SinkFailureError  # noqa: PLC0415

    first, second, third = safety_record(0), safety_record(1), safety_record(2)
    with tempfile.TemporaryDirectory() as scratch:
        directory = Path(scratch) / "emergency"
        directory.mkdir(mode=0o700)
        journal = physical(directory)
        try:
            for record in (first, second):
                journal.reserve(record)
                assert journal.claim_sent(record)
        finally:
            journal.close()
        path = directory / FILE_NAME
        data = path.read_bytes()
        end = data.index(b"\0")
        assert data[end - 1 : end] == b"\n", "the last row does not end with its newline"
        with path.open("r+b") as stream:  # lose ONLY the final newline byte
            stream.seek(end - 1)
            stream.write(b"\0")
        cut = path.read_bytes()
        checked = exec_journal.ej_chain_verify(cut)
        halted = exec_journal.ej_replay(cut).halted
        print(
            f"before the reopen: verified={checked.verified} torn_tail={checked.torn_tail} "
            f"rows={len(checked.rows)} replay_halted={halted}"
        )
        try:
            reopened = physical(directory)
        except SinkFailureError as error:
            print(f"FIXED: the reopen refused ({error})")
            return FIXED
        try:
            reopened.reserve(third)
            sent_c = reopened.claim_sent(third)
        finally:
            reopened.close()
        after = path.read_bytes()
        verified = exec_journal.ej_chain_verify(after)
        replay = exec_journal.ej_replay(after)
        marked = {item.key: item.marked_sent for item in replay.dispatches}
        print(
            f"after the append: claim_sent(c)={sent_c} verified={verified.verified} "
            f"problems={sorted(verified.problems)} replay_halted={replay.halted}"
        )
        print(
            "marked sent: a={} b={} c={}".format(
                marked.get(first.key), marked.get(second.key), marked.get(third.key)
            )
        )
        healthy = (
            verified.verified
            and not replay.halted
            and all(marked.get(record.key) is True for record in (first, second, third))
        )
        if healthy:
            print("FIXED: the reopen newline-terminated the row; every exit reads back as sent")
            return FIXED
        print("DEFECT H2-D1: appended onto an unterminated row; durable sends no longer read sent")
        return DEFECT


if __name__ == "__main__":
    sys.exit(main())
