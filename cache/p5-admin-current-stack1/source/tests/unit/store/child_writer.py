"""Helper process of the Store fault tests. Run as ``python -I child_writer.py MODE DATA_DIR [S]``.

``S`` is the lifetime in seconds after which the helper ends itself (``DEFAULT_LIFETIME_S``
without it): a helper that nobody released, or that is stuck inside ``open_writer`` on a lock that
never frees, must not outlive a hung test run (review finding SWSC-16). The parent's own waits
(``CHILD_TIMEOUT_S`` in ``support.py``) expire first; this is the net underneath them.

Modes:
    hold             open the writer of core.db, commit three rows, print READY, wait for stdin to
                     close, then close the Store cleanly.
    hold-open-txn    like ``hold`` but leave one more row in an uncommitted transaction (the test
                     kills the process in that state).
    try-open         try to open the writer of core.db and print OPENED or REFUSED <refusal code>.
    idle             open nothing, print READY, wait for stdin to close (tests of this helper).

Output is ASCII, one line per message, flushed at once. The parent reads lines instead of
sleeping, so nothing here depends on timing.
"""

import math
import os
import sys
import threading
from pathlib import Path

from trader.store import Store, StoreError, core_database_settings
from trader_domain.clock import SystemClock

# Large enough that no automatic checkpoint runs: every committed row stays in the -wal file.
NO_AUTOCHECKPOINT_PAGES = 1_000_000
COMMITTED_ROWS = 3
ARGUMENT_COUNTS = (3, 4)  # script + MODE + DATA_DIR, and optionally the lifetime
LIFETIME_ARGUMENT = 3
USAGE_EXIT_CODE = 2
# Engineering margin, not a document id: three times the parent's wait (60 s), far above the
# few seconds a helper needs to import the Store and open one file.
DEFAULT_LIFETIME_S = 180.0
WATCHDOG_EXIT_CODE = 3


def _say(text: str) -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def _start_watchdog(lifetime_s: float) -> None:
    """End this process, without cleanup, once ``lifetime_s`` have passed.

    A daemon timer thread waits on an event (no polling, no sleep). ``os._exit`` is used because
    the main thread may be blocked inside the Store, where an exception could not reach it; the
    operating system then releases the writer lock and the pipes.
    """
    timer = threading.Timer(lifetime_s, os._exit, args=(WATCHDOG_EXIT_CODE,))
    timer.daemon = True
    timer.start()


def _hold(data_dir: Path, *, leave_transaction_open: bool) -> None:
    settings = core_database_settings(data_dir, wal_autocheckpoint_pages=NO_AUTOCHECKPOINT_PAGES)
    with Store(SystemClock()) as store:
        writer = store.open_writer(settings, wait_for_dead_holder=True)
        writer.execute(
            "CREATE TABLE IF NOT EXISTS kv (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT"
        )
        for index in range(COMMITTED_ROWS):
            with writer.transaction():
                writer.execute("INSERT INTO kv (v) VALUES (?)", (f"committed-{index}",))
        if leave_transaction_open:
            writer.execute("BEGIN IMMEDIATE")
            writer.execute("INSERT INTO kv (v) VALUES (?)", ("uncommitted",))
        _say(f"READY {os.getpid()}")
        sys.stdin.readline()


def _try_open(data_dir: Path) -> None:
    settings = core_database_settings(data_dir)
    with Store(SystemClock()) as store:
        try:
            store.open_writer(settings)
        except StoreError as exc:
            _say(f"REFUSED {exc.refusal.value}")
        else:
            _say("OPENED")


def _idle() -> None:
    _say(f"READY {os.getpid()}")
    sys.stdin.readline()


def _lifetime_of(argv: list[str]) -> float | None:
    """The lifetime in seconds, ``DEFAULT_LIFETIME_S`` if none is given, ``None`` if it is bad."""
    if len(argv) <= LIFETIME_ARGUMENT:
        return DEFAULT_LIFETIME_S
    try:
        value = float(argv[LIFETIME_ARGUMENT])
    except ValueError:
        return None
    return value if math.isfinite(value) and value > 0 else None


def main(argv: list[str]) -> int:
    """Dispatch on the mode."""
    lifetime_s = _lifetime_of(argv)
    if len(argv) not in ARGUMENT_COUNTS or lifetime_s is None:
        _say("usage: child_writer.py MODE DATA_DIR [LIFETIME_SECONDS > 0]")
        return USAGE_EXIT_CODE
    mode, data_dir = argv[1], Path(argv[2])
    _start_watchdog(lifetime_s)
    if mode == "hold":
        _hold(data_dir, leave_transaction_open=False)
    elif mode == "hold-open-txn":
        _hold(data_dir, leave_transaction_open=True)
    elif mode == "try-open":
        _try_open(data_dir)
    elif mode == "idle":
        _idle()
    else:
        _say(f"unknown mode {mode}")
        return USAGE_EXIT_CODE
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
