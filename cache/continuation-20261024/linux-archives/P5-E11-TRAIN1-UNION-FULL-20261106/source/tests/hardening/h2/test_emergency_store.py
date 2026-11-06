"""P5 H2: emergency mode with core.db absent, corrupt or full.

Owner document: .cache/p5-design/PLAN.md task H2 ("emergency mode with core.db absent, corrupt
or full"), E16 (emergency mode takes core's single-instance flock WITHOUT opening core.db; it
reads only the emergency configuration and the exchange listing) and RC-FT23/RC-FT29. Written
by a non-author of the code under test.

The REAL instance lock of emergency mode (``WriterInstanceLock``: core's L3 WriterLock with
``create_database=False``, a real flock on the core.db sidecar) and the REAL emergency
configuration (``EcSource`` over the A/B EmergencyConfigStore) are composed with the 7.7
procedures on a SimExchange account (BTC long protected, ETH long unprotected, a resting entry;
the procedures' own trade face is not composed before Phase 19, so the SIMULATION book stands
in, as in tests/unit/control/test_emergency_sim.py). core.db is, in turn:

* absent;
* corrupt: random bytes, a SQLite header over garbage, or an empty file;
* full: a real SQLite database whose disk accepts no more: a hot rollback journal and a WAL
  are pending (any open would have to write to roll them back) and the file is read-only; the
  dead core's lock sidecar is still there.

In every case CLOSE_ALL runs to its end (DONE, HALTED, the account flat) and core.db, its
journal and its WAL keep every byte, their size, inode and modification time: emergency mode
never creates or writes them (a read-only open or a read would leave no such trace, so this test
does not claim to prove "never opened or read"). Only the lock sidecar is new (or reused), and
while the procedures run, a second non-waiting acquire of core's WriterLock is refused
(WriterLockHeldError): the single-instance flock is really held.
"""

import asyncio
import os
import sqlite3
import stat
from pathlib import Path
from typing import Final

from tests.integration.service.test_emergency_entry import Immediate
from tests.unit.control.sim_support import BTC, DEADLINE, ETH, SimVenue
from tests.unit.control.support import RecordingFallback, clock
from tests.unit.control.test_emergency_mode import Gate, Reporter
from tests.unit.control.test_emergency_sim import RUN, book, procedures
from tests.unit.execution.test_emergency_config import snapshot
from trader.execution.emergency import EmergencyProcedures
from trader.execution.emergency_config import EmergencyConfigStore, EmergencySnapshot
from trader.store import WriterLockHeldError, core_database_settings
from trader.store.writer_lock import WriterLock, lock_path_for
from trader.sys.control.emergency_mode import (
    EXIT_STATE,
    EmergencyCommand,
    EmergencyModePorts,
    ModeResult,
    run_emergency_mode,
)
from trader.sys.service.emergency_entry import EC_DIRECTORY, EcSource, WriterInstanceLock
from trader_domain.clock import ManualClock

NOW: Final = 1_800_000_000_000_000_000
STATES: Final = ("absent", "garbage", "header", "empty", "full")
PAGE: Final = 4096
GARBAGE: Final = bytes(range(256)) * 16


def _family(core_db: Path) -> dict[str, tuple[bytes, int, int, int]]:
    """Every core.db file but the lock sidecar: bytes, size, inode, mtime."""
    found = {}
    lock = lock_path_for(core_db).name
    for path in core_db.parent.iterdir():
        if path.name.startswith(core_db.name) and path.name != lock:
            info = path.stat()
            found[path.name] = (path.read_bytes(), info.st_size, info.st_ino, info.st_mtime_ns)
    return found


def prepare(data: Path, state: str) -> Path:
    """The data directory of a dead core: the EC slots, and core.db in ``state``."""
    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory = data / EC_DIRECTORY
    directory.mkdir(mode=0o700)
    store = EmergencyConfigStore(directory, ManualClock(NOW), owner_uid=os.geteuid())
    try:
        store.save(snapshot())
    finally:
        store.close()
    core_db = core_database_settings(data).path
    if state == "garbage":
        core_db.write_bytes(GARBAGE)
    elif state == "header":
        core_db.write_bytes(b"SQLite format 3\x00" + b"\xff" * (PAGE - 16))
    elif state == "empty":
        core_db.write_bytes(b"")
    elif state == "full":
        connection = sqlite3.connect(core_db)
        try:
            connection.execute("CREATE TABLE filler (row INTEGER PRIMARY KEY, data BLOB)")
            connection.executemany(
                "INSERT INTO filler (data) VALUES (?)", [(GARBAGE,) for _ in range(64)]
            )
            connection.commit()
        finally:
            connection.close()
        core_db.with_name(core_db.name + "-journal").write_bytes(GARBAGE[:PAGE])
        core_db.with_name(core_db.name + "-wal").write_bytes(GARBAGE[: PAGE // 2])
        lock_path_for(core_db).write_bytes(b'{"pid": 4242}')  # the dead core's holder record
        lock_path_for(core_db).chmod(0o600)
        core_db.chmod(stat.S_IRUSR)
    elif state != "absent":
        raise ValueError(state)
    if core_db.exists():
        core_db.chmod(stat.S_IRUSR if state == "full" else stat.S_IRUSR | stat.S_IWUSR)
    return core_db


def check_close_all_without_core_db(data: Path, state: str) -> None:
    """CLOSE_ALL with core.db in ``state``: DONE and flat, core.db untouched."""
    core_db = prepare(data, state)
    before = _family(core_db)
    start = book()
    venue = SimVenue(start.exchange)
    probes: list[bool] = []

    def held_procedures(_config: EmergencySnapshot) -> EmergencyProcedures:
        """The 7.7 procedures, after proving that core's flock is held by emergency mode."""
        second = WriterLock(core_db, ManualClock(NOW))
        try:
            second.acquire(wait_for_dead_holder=False, create_database=False)
        except WriterLockHeldError:
            probes.append(True)
        else:
            second.release()
            probes.append(False)
        return procedures(venue)

    ports = EmergencyModePorts(
        lock=WriterInstanceLock(core_db, ManualClock(NOW), Immediate()),
        config=EcSource(data / EC_DIRECTORY, ManualClock(NOW)),
        gate=Gate(),
        procedures=held_procedures,
        reporter=Reporter(),
        marker=RecordingFallback(),
        clock=clock(),
    )
    report = asyncio.run(
        run_emergency_mode(EmergencyCommand.CLOSE_ALL, ports, run=RUN, deadline_ns=DEADLINE)
    )
    assert report.result is ModeResult.DONE, (state, report)
    assert report.exit_state == EXIT_STATE == "HALTED"
    assert report.procedure is not None
    assert report.procedure.flat is True
    assert asyncio.run(venue.position(BTC)) == asyncio.run(venue.position(ETH)) == 0
    assert _family(core_db) == before, state  # never created or written
    assert core_db.exists() is (state != "absent")
    assert probes == [True], state  # the single-instance flock was really held
    assert lock_path_for(core_db).is_file()


def test_close_all_runs_with_core_db_absent_corrupt_or_full(tmp_path: Path) -> None:
    for state in STATES:
        check_close_all_without_core_db(tmp_path / state, state)
