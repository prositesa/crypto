"""MV21 kill witness: ONE core start over four file-backed venues, SIGKILLed at one state.

Started by test_start_kill.py as ``python -I mv21_start_child.py DIRECTORY KILL_AT``. It runs the
real ``VenueStart`` over the ledgers in DIRECTORY (mv21_support.Ledger: every write the fake venue
takes is renamed into place before the start goes on) and, at the named state, prints
``READY <pid>`` and blocks on stdin. The parent kills the interpreter with SIGKILL through a pidfd
(tests/unit/store/support.py): no ``finally``, no close and no lane cancellation runs here (the
pattern of tests/hardening/h2/cp_pwr_child.py and tests/unit/store/e4_crash_child.py). A state
that never comes is reported as ``MISSED`` instead, which fails the parent. A watchdog ends a
forgotten child. No Core Store is opened, so no journal wait applies.

KILL_AT is a record label of the start (``S0``, ``S1``, ``S3``, ``BINANCE:S0``, ``BYBIT:S7``,
``AGGREGATE``), a write of a fake venue (``BYBIT:PLACED`` after a stop is taken,
``OKX:CANCELLED`` after an entry is cancelled) or ``END`` (after the start returned). For the marks
``BYBIT:UNKNOWN`` and ``BYBIT:LATE`` Bybit is stuck at its read until the start returned (it is
UNKNOWN at the deadline ``DEADLINE_S``, then released so its UNKNOWN clears late); every other
start has no stuck venue and a deadline (``OUTER_S``) wide enough for the fsynced writes, so no
venue is UNKNOWN before the aggregate opens.
"""

import asyncio
import os
import sys
import threading
from pathlib import Path
from typing import Final

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]  # -I leaves the repository off sys.path

from tests.unit.sys.venues.mv21_support import (  # noqa: E402
    DEADLINE_S,
    OUTER_S,
    label,
    make_world,
)
from trader.sys.venues.start import VenueStart, VenueStepRecord  # noqa: E402
from trader_domain.venues import VenueId  # noqa: E402

WATCHDOG_S: Final = 180
FORGOTTEN: Final = 3
NOT_KILLED: Final = 5
MISSED: Final = 6
STUCK_AT: Final = frozenset({"BYBIT:UNKNOWN", "BYBIT:LATE"})


def hold() -> None:
    """At the armed state: say READY, then wait for the parent's SIGKILL."""
    sys.stdout.write(f"READY {os.getpid()}\n")
    sys.stdout.flush()
    sys.stdin.read()  # the parent kills the process before this returns
    os._exit(NOT_KILLED)


def main() -> None:
    timer = threading.Timer(WATCHDOG_S, os._exit, args=(FORGOTTEN,))
    timer.daemon = True
    timer.start()
    directory, kill_at = Path(sys.argv[1]), sys.argv[2]

    def on_step(record: VenueStepRecord) -> None:
        if label(record) == kill_at:
            hold()

    def on_write(venue: VenueId, what: str) -> None:
        if f"{venue.value}:{what}" == kill_at:
            hold()

    stuck = frozenset({VenueId.BYBIT}) if kill_at in STUCK_AT else frozenset()
    world = make_world(directory=directory, hook=on_write, stuck=stuck)
    registry = world.registry()
    deadline_s = DEADLINE_S if stuck else OUTER_S

    async def run() -> None:
        start = VenueStart(registry, world.ports(deadline_s=deadline_s, on_step=on_step))
        await start.run()
        for gate in world.gates.values():
            gate.set()
        await start.join()

    asyncio.run(run())
    if kill_at == "END":
        hold()
    sys.stdout.write(f"MISSED {kill_at}\n")
    sys.stdout.flush()
    os._exit(MISSED)


if __name__ == "__main__":
    main()
