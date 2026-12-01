"""P5 H5 assembly rows (rows/assembly.json): killing tests no existing test provides.

Each test exercises the real production behaviour the plan line of its row states, on unmutated
code it passes; it names the row it was written for. Written by a non-author of the guards.

* NEW-E5-CF-01 (PLAN.md:1280 "then VolatileJournal (reduce-only and protective only)"): the
  memory-only last sink holds safety exits only. Its reserve refuses a record that is not a
  safety exit, and so does its claim_sent; the in-tree test only checks claim_sent on a record
  that was never reserved, so a mutant without both checks still answers it with another
  refusal code. This test hands the sink a non-safety record and asserts both refusals.
"""

import pytest

from tests.unit.execution.test_ejournal import safety_record
from trader.execution.volatile import VolatileJournal
from trader_domain.exec_journal import JournalConflictError


# --- NEW-E5-CF-01: the volatile sink holds safety exits only (E5) -------------------------------
def test_the_volatile_sink_holds_safety_exits_only() -> None:
    volatile = VolatileJournal()
    entry = safety_record(1, journal_source="VOLATILE", safety_exit=False)
    with pytest.raises(JournalConflictError, match="VOLATILE_SAFETY_RECORD_REQUIRED"):
        volatile.reserve(entry)
    assert tuple(volatile.load_keys()) == ()
    with pytest.raises(JournalConflictError, match="VOLATILE_SAFETY_RECORD_REQUIRED"):
        volatile.claim_sent(entry)
    assert volatile.handed(entry.key) is False
    # The control: a safety exit is reserved and claimed exactly once by the same sink.
    exit_record = safety_record(2, journal_source="VOLATILE")
    volatile.reserve(exit_record)
    assert volatile.claim_sent(exit_record) is True
    assert volatile.claim_sent(exit_record) is False
