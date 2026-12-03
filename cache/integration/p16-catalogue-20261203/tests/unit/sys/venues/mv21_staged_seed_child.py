"""MV21 staged registry kill witness: one core start with a FAILED venue over the REAL Store.

Started by test_staged_seed_kill.py as ``python -I mv21_staged_seed_child.py DIRECTORY`` over a
directory holding the four fake venues' ledgers and a core.db whose seeds an earlier session
made durable. It opens the real Core writer, loads the seeds (``AccountSeedStore.load``), STAGES
the registry with them (``stage_registry``) and finalizes it with Bybit's finisher raising (its
genuine Guard cannot be built: Bybit is FAILED, Root/UID 2026-11-07 09:24), runs the real
``VenueStart`` (the three other venues reconcile and hand newer accounts to ``persist``), waits
until every seed is durable (``flush``), prints ``READY <pid>`` and blocks on stdin. The parent
SIGKILLs it through a pidfd (tests/unit/store/support.py): no ``finally`` and no close runs
here. A failed seed exits ``FAILED``; a finalize that is not exactly "Bybit FAILED" exits
``MISSED``; a watchdog ends a forgotten child.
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
    START_MONO_NS,
    VENUES,
    finisher,
    make_world,
    staged_registry,
)
from trader.store import core_database_settings  # noqa: E402
from trader.store.repos.account_seed import AccountSeedError, AccountSeedStore  # noqa: E402
from trader.store.writer_thread import WriterThread  # noqa: E402
from trader.sys.venues.registry import VenueFinished, VenueParts  # noqa: E402
from trader.sys.venues.start import VenueStart  # noqa: E402
from trader_domain.clock import NS_PER_S, ManualClock  # noqa: E402
from trader_domain.venues import VenueId  # noqa: E402

WATCHDOG_S: Final = 180
FORGOTTEN: Final = 3
NOT_KILLED: Final = 5
MISSED: Final = 6
FAILED: Final = 7
FAILED_VENUE: Final = VenueId.BYBIT
CHILD_LATER_NS: Final = 3_600 * NS_PER_S
"""The child starts an hour after the earlier session (its reconciled accounts are newer)."""


def hold() -> None:
    """At the armed state: say READY, then wait for the parent's SIGKILL."""
    sys.stdout.write(f"READY {os.getpid()}\n")
    sys.stdout.flush()
    sys.stdin.read()  # the parent kills the process before this returns
    os._exit(NOT_KILLED)


def no_guard(_parts: VenueParts) -> VenueFinished:
    """Bybit's finisher: its genuine Guard cannot be built in this process."""
    raise RuntimeError("BYBIT_GUARD_UNAVAILABLE")


def main() -> None:
    timer = threading.Timer(WATCHDOG_S, os._exit, args=(FORGOTTEN,))
    timer.daemon = True
    timer.start()
    directory = Path(sys.argv[1])
    clock = ManualClock(NOW_UTC_NS + CHILD_LATER_NS, START_MONO_NS)
    owner = WriterThread(core_database_settings(directory, busy_timeout_ms=500), clock)
    failures: list[AccountSeedError] = []
    seeds = AccountSeedStore(owner, books=frozenset({BOOK}), on_failure=failures.append)

    async def run() -> None:
        loaded = await seeds.load(VENUES, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        seeded = {venue: loaded[venue][BOOK] for venue in VENUES if BOOK in loaded.get(venue, {})}
        if set(seeded) != set(VENUES):
            os._exit(MISSED)
        world = make_world(
            directory=directory, clock=clock, seed=seeded, persist=lambda _venue: seeds.persist
        )
        registry = staged_registry(world)
        chosen = {venue: finisher(world, venue) for venue in VENUES}
        chosen[FAILED_VENUE] = no_guard
        result = registry.finalize(chosen)
        if tuple(result.failed) != (FAILED_VENUE,):
            os._exit(MISSED)
        start = VenueStart(registry, world.ports(deadline_s=OUTER_S))
        await start.run()
        await start.join()
        await seeds.flush(timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        if failures:
            os._exit(FAILED)
        hold()

    asyncio.run(run())
    sys.stdout.write("MISSED\n")
    sys.stdout.flush()
    os._exit(MISSED)


if __name__ == "__main__":
    main()
