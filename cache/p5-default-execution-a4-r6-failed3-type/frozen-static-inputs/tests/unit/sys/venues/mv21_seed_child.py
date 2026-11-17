"""MV21 / MV-0 product kill witness: one core start whose seeds go to the REAL Store, SIGKILLed.

Started by test_seed_kill.py as ``python -I mv21_seed_child.py DIRECTORY MODE`` over a directory
holding only the four fake venues' ledgers (mv21_support.ledger_directory: no account file). It
opens the real Core writer on DIRECTORY/core.db, runs the real ``VenueStart`` with every venue's
``persist`` handed to the product ``AccountSeedStore`` (trader.store.repos.account_seed) and
waits until every seed is durable (``flush``, bounded by FUNCTIONAL_JOURNAL_WAIT_MS). Then:

* ``COMMITTED``: prints ``READY <pid>`` and blocks on stdin;
* ``IN_FLIGHT``: hands a NEWER Bybit account (``NEWER_QUANTITY``) to ``persist`` and prints
  ``READY <pid>`` from INSIDE that write's transaction, on the Store's writer thread, after the
  row's UPDATE and before its COMMIT (the pattern of tests/unit/store/e4_crash_child.py), and
  blocks there.

The parent SIGKILLs the interpreter through a pidfd (tests/unit/store/support.py): no
``finally``, no close and no COMMIT runs here. A failed seed exits ``FAILED``; a state that never
comes exits ``MISSED``; a watchdog ends a forgotten child.
"""

import asyncio
import os
import sys
import threading
from pathlib import Path
from typing import Final

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]  # -I leaves the repository off sys.path

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: E402
from tests.unit.risk.input_support import NOW_UTC_NS  # noqa: E402
from tests.unit.sys.venues.mv21_support import (  # noqa: E402
    BOOK,
    OUTER_S,
    SPECS,
    START_MONO_NS,
    Ledger,
    account_of,
    make_world,
)
from trader.store import core_database_settings  # noqa: E402
from trader.store.repos import account_seed  # noqa: E402
from trader.store.repos.account_seed import AccountSeedError, AccountSeedStore  # noqa: E402
from trader.store.writer_thread import WriterThread  # noqa: E402
from trader.sys.venues.start import VenueStart  # noqa: E402
from trader_domain.clock import NS_PER_S, ManualClock  # noqa: E402
from trader_domain.venues import VenueId  # noqa: E402

WATCHDOG_S: Final = 180
FORGOTTEN: Final = 3
NOT_KILLED: Final = 5
MISSED: Final = 6
FAILED: Final = 7
MODES: Final = ("COMMITTED", "IN_FLIGHT")
NEWER_QUANTITY: Final = "0.05"
"""Bybit's quantity in the newer account whose write the IN_FLIGHT child never commits."""


def hold() -> None:
    """At the armed state: say READY, then wait for the parent's SIGKILL."""
    sys.stdout.write(f"READY {os.getpid()}\n")
    sys.stdout.flush()
    sys.stdin.read()  # the parent kills the process before this returns
    os._exit(NOT_KILLED)


def hold_inside_the_next_replace() -> None:
    """The next seed REPLACE holds after its UPDATE, inside its transaction (before COMMIT)."""
    namespace = vars(account_seed)
    original = namespace["replace_pending"]

    def held(*args: object, **kwargs: object) -> int:
        sequence: int = original(*args, **kwargs)
        hold()
        return sequence

    namespace["replace_pending"] = held


def main() -> None:
    timer = threading.Timer(WATCHDOG_S, os._exit, args=(FORGOTTEN,))
    timer.daemon = True
    timer.start()
    directory, mode = Path(sys.argv[1]), sys.argv[2]
    if mode not in MODES:
        os._exit(MISSED)
    clock = ManualClock(NOW_UTC_NS, START_MONO_NS)
    owner = WriterThread(core_database_settings(directory, busy_timeout_ms=500), clock)
    failures: list[AccountSeedError] = []
    seeds = AccountSeedStore(owner, books=frozenset({BOOK}), on_failure=failures.append)
    world = make_world(directory=directory, clock=clock, persist=lambda _venue: seeds.persist)
    registry = world.registry()

    async def run() -> None:
        start = VenueStart(registry, world.ports(deadline_s=OUTER_S))
        await start.run()
        await start.join()
        await seeds.flush(timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        if failures:
            os._exit(FAILED)
        if mode == "COMMITTED":
            hold()
        symbol = SPECS[VenueId.BYBIT].symbol
        newer = account_of(
            VenueId.BYBIT,
            Ledger(VenueId.BYBIT, positions={symbol: NEWER_QUANTITY}),
            clock.now_utc_ns() + NS_PER_S,
        )
        hold_inside_the_next_replace()
        seeds.persist(BOOK, newer)
        await seeds.flush(timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)  # the writer holds: never here

    asyncio.run(run())
    sys.stdout.write(f"MISSED {mode}\n")
    sys.stdout.flush()
    os._exit(MISSED)


if __name__ == "__main__":
    main()
