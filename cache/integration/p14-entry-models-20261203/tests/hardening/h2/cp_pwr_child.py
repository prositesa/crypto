"""CP-PWR witness: ONE core process that the parent SIGKILLs right after the send.

Started by test_kill_loop.py as ``python -I cp_pwr_child.py DIRECTORY SERIAL``. It opens the
real FULL Store (ExecutionStoreRuntime) over ``DIRECTORY/core.db``, runs one entry intent through
the real ExecEngine on the E11 crash-point harness and a SimExchange, and stops at CP-2b: TX2 is
committed and the venue has taken (and filled) the order, the reply has not been handled yet.
There it prints what the venue saw as one JSON line, then ``READY <pid>``, and blocks on stdin.
The parent kills the interpreter with SIGKILL through a pidfd (tests/unit/store/support.py):
no ``finally``, no Store close, no WAL checkpoint, no lock release runs here (the pattern of
tests/unit/store/e4_crash_child.py and test_fault_kill.py). A watchdog ends a forgotten child.
"""

import json
import os
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]  # -I leaves the repository off sys.path

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: E402
from tests.unit.execution.e11_support import (  # noqa: E402
    Crash,
    CrashPoint,
    SimRig,
    sim_clock,
    sim_entry,
    sim_venue,
)
from trader.adapters.binance.trade_endpoints import WRITE_TABLE  # noqa: E402
from trader.adapters.sim.exchange import SimExchange  # noqa: E402
from trader.store import core_database_settings  # noqa: E402
from trader.store.runtime import ExecutionStoreRuntime  # noqa: E402
from trader_domain.clock import ManualClock  # noqa: E402

WATCHDOG_S = 180
"""A child the parent forgot ends by itself (the e4_crash_child bound)."""
FORGOTTEN = 3
NOT_KILLED = 5


@dataclass
class HoldAtSend(Crash):
    """At the armed crash point: report, say READY, then wait for the parent's SIGKILL."""

    venue: SimExchange | None = None
    clock: ManualClock | None = None
    boot: str = ""
    boots: int = 0

    def hit(self, point: CrashPoint) -> None:
        if self.point is not point:
            return
        assert self.venue is not None
        assert self.clock is not None
        facts = {
            "posts": [c.client_id for c in self.venue.log if c.operation == "submit_order"],
            "fills": sum(len(core.fills) for core in self.venue.cores.values()),
            "wall_ns": self.clock.now_utc_ns(),
            "mono_ns": self.clock.monotonic_ns(),
            "boot": self.boot,
            "boots": self.boots,
        }
        sys.stdout.write(json.dumps(facts, sort_keys=True) + "\n")
        sys.stdout.write(f"READY {os.getpid()}\n")
        sys.stdout.flush()
        sys.stdin.read()  # the parent kills the process before this returns
        os._exit(NOT_KILLED)


def main() -> None:
    timer = threading.Timer(WATCHDOG_S, os._exit, args=(FORGOTTEN,))
    timer.daemon = True
    timer.start()
    directory, serial = Path(sys.argv[1]), int(sys.argv[2])
    world = sim_clock()
    venue = sim_venue(world, liquid=True)
    runtime = ExecutionStoreRuntime(world, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    runtime.open_writer(
        core_database_settings(directory, busy_timeout_ms=500), wait_for_dead_holder=True
    )
    hold = HoldAtSend(point=CrashPoint.CP2B, venue=venue, clock=world)
    rig = SimRig(world, venue, runtime.journal, WRITE_TABLE, crash=hold)
    engine = rig.engine()
    hold.boot, hold.boots = rig.boot_id(), rig.boots
    rig.submit(engine, sim_entry(serial)[0])
    os._exit(NOT_KILLED)  # never reached: the hold point is on the send path


if __name__ == "__main__":
    main()
