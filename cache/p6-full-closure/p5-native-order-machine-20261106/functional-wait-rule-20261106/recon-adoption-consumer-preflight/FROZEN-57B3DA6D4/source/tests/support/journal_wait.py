"""The caller wait that functional tests give the Core writer (journal, intents, audit).

The product budget does not change: exec.journal.db_timeout_ms stays 500 ms
(.cache/p5-design/PLAN.md line 1251, "Keys: exec.journal.db_timeout_ms 500").

Functional tests pass FUNCTIONAL_JOURNAL_WAIT_MS as their rig's wait instead, because their
subject is not the wait: on a loaded development volume one FULL-sync COMMIT (fsync) was
measured holding the writer thread for the whole 500 ms (queue wait 0.3 ms, writer inside
connection.py COMMIT), and the test then failed with DB_WRITE_FAILED.

A test whose SUBJECT is the wait budget keeps its own small budget with a deterministic block
of the writer (for example test_ejournal.py, timeout_ms=20 and a block event); a test that
asserts the exact value or its validation keeps its value too.
"""

from typing import Final

FUNCTIONAL_JOURNAL_WAIT_MS: Final = 30_000
"""Milliseconds; below pytest's faulthandler_timeout (120 s), so a real hang still fails."""
