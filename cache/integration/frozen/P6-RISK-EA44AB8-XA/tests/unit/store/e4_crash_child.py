"""Bounded E4 crash witness; parent SIGKILLs after committed tx1 and uncommitted tx2."""

import os
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]  # -I leaves the repository off sys.path

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: E402
from trader.store import WriterConnection, core_database_settings  # noqa: E402
from trader.store.journal_db import DbJournal, key_text  # noqa: E402
from trader.store.repos.base import load_row  # noqa: E402
from trader.store.repos.models import DispatchRow  # noqa: E402
from trader.store.writer_thread import WriterThread  # noqa: E402
from trader_domain.canonical_json import loads_strict  # noqa: E402
from trader_domain.clock import ManualClock  # noqa: E402
from trader_domain.exec_journal import DispatchRecord  # noqa: E402


def main() -> None:
    timer = threading.Timer(180, os._exit, args=(3,))
    timer.daemon = True
    timer.start()
    directory = Path(sys.argv[1])
    record = DispatchRecord.from_body(
        loads_strict((directory / "synthetic-record.json").read_bytes())
    )
    owner = WriterThread(
        core_database_settings(directory, busy_timeout_ms=500), ManualClock(1_000_000_000)
    )
    journal = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    journal.reserve(record)

    def interrupted_tx2(writer: WriterConnection) -> None:
        old = load_row(writer, DispatchRow, (key_text(record.key),), owner.clock)
        if old is None:
            raise ValueError("tx1 witness absent")
        with writer.transaction():
            row = DispatchRow.model_validate(
                {**vars(old), "state": "SENT", "revision": 2, "sent_utc_ns": 1_000_000_001},
                strict=True,
            )
            journal._replace_pending(writer, row, old, "TX2_UNCOMMITTED_WITNESS")
            sys.stdout.write(f"READY {os.getpid()}\n")
            sys.stdout.flush()
            sys.stdin.read()

    try:
        owner.call(interrupted_tx2)
    finally:
        owner.close()


if __name__ == "__main__":
    main()
