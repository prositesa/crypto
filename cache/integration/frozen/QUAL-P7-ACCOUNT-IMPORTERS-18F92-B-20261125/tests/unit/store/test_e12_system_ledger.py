"""P5 E12: the real DbJournal is the ExecEngine's SystemLedger (TX1 reserve and O2 never_sent).

never_sent settles only a CREATED row that no byte left; a SENT row is refused and stays SENT,
so a key that may be in flight can never be re-armed for a second send.
"""

from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_journal_model import make_record
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - pytest fixture registration
from trader.store.journal_db import DbJournal
from trader.store.writer_thread import WriterThread
from trader_domain.exec_journal import JournalConflictError

if TYPE_CHECKING:
    from trader.execution.system import SystemLedger


def test_db_journal_is_the_system_ledger_and_settles_a_created_row_never_sent(
    owner: WriterThread,
) -> None:
    journal = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    ledger: SystemLedger = journal
    record = make_record()
    ledger.reserve(record)
    assert journal.dispatch_state(record.key) == "CREATED"
    ledger.never_sent(record.key)
    assert journal.dispatch_state(record.key) == "NOT_SENT"
    ledger.never_sent(record.key)  # kept as first written
    assert journal.dispatch_state(record.key) == "NOT_SENT"
    # A NOT_SENT row is never handed: the next decision needs its NEXT attempt's key.
    assert journal.claim_sent(record) is False


def test_never_sent_refuses_a_sent_row_and_an_unreserved_key(owner: WriterThread) -> None:
    journal = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    record = make_record()
    journal.reserve(record)
    assert journal.claim_sent(record) is True
    with pytest.raises(JournalConflictError):
        journal.never_sent(record.key)
    assert journal.dispatch_state(record.key) == "SENT"
    with pytest.raises(JournalConflictError):
        journal.never_sent(make_record(1).key)
