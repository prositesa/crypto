"""P5 H2: the kill loop on the in-process crash-point harness, and the power-cut model.

Owner document: .cache/p5-design/PLAN.md task H2 ("the kill -9 loop at 200 on the real child
core"; "the power-cut model with minute-scale clock jumps") and P5 AMENDMENT 5 (H2 adds CP-PWR:
"host power cut within 1 s after the send: the dispatch ends FILLED by venue query, with no
NOT_SENT and no second attempt"). Written by a non-author of the code under test.

The real SIGKILL loop of a CHILD core process needs a child that runs ExecEngine against a
venue at every crash point (E19's campaign harness), which does not exist yet (reported
UNCOVERED; the Store-level SIGKILL children tests/unit/store/e4_crash_child.py and
child_writer.py kill a Store, not an engine with a venue, and CP-PWR below adds one such child
for one crash point). The loop uses E11's in-process crash-point harness: a SimulatedCrash
(a BaseException no ``except Exception`` swallows) at CP-1, CP-2a, CP-2b, CP-3 or CP-C, then a
NEW ExecEngine instance over the SAME durable journal and the SAME SimExchange. This module
drives that harness 200 times in a row on ONE journal and ONE venue: every crash point with
both a supervisor restart (same kernel boot id) and a host reboot (a new one), a minute-scale
outage between every death and the next start, and the request log of the venue as the oracle.

After every restart, whatever happened before:
* no client id ever reaches the venue twice, and the restarted instance sends nothing for an
  old row (the same intent again is DUPLICATE);
* a row that may have left (SENT) stays SENT and is reported UNKNOWN_OUTCOME, for ever, until
  reconciliation; it is never settled NOT_SENT, whatever the boot id;
* only a row that never committed TX2 (CREATED) is settled NOT_SENT, once;
* a second scan before the first submit is idempotent.

CP-PWR runs on the real FULL Store in a CHILD process (cp_pwr_child.py, the pattern of
tests/unit/store/e4_crash_child.py): the child commits TX2, the venue takes and fills the order,
and the child is SIGKILLed at that point (CP-2b, after the send, before the reply), with no Store
close, no checkpoint and no lock release. The router stays down for minutes, and the test process
(a new process on a NEW kernel boot id, its monotonic clock restarted lower) opens the SAME
core.db. What a SIGKILL cannot show is a lost page cache: the kernel keeps the dead process's
written pages, so the durability of TX2 against a real power loss rests on the store-level
synchronous=FULL checks, not on this test (reported UNCOVERED). The venue is a remote party that
the host's power cut does not touch; its view of the send is reported by the child before it dies,
and the new process's venue facade records any write it makes (there must be none).
"""

import asyncio
import json
import random
import signal
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.e11_support import (
    START_MONO,
    CrashPoint,
    MemoryJournal,
    SimRig,
    SimulatedCrash,
    SinkLike,
    observe,
    sim_clock,
    sim_entry,
    sim_venue,
)
from tests.unit.store.support import spawn
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.sim.exchange import SimExchange
from trader.execution.engine import ExecEngine, ExecStatus
from trader.store import HolderInfo, core_database_settings, lock_path_for
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.clock import ManualClock
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.risk_codes import RiskCode

NS: Final = 1_000_000_000
MINUTE_NS: Final = 60 * NS
CYCLES: Final = 200
SEED: Final = 20_261_105
SERIAL_BASE: Final = 7_000
"""Intent serials of this module (one fresh intent per cycle)."""
POINTS: Final[tuple[CrashPoint | None, ...]] = (
    None,
    CrashPoint.CP1,
    CrashPoint.CP2A,
    CrashPoint.CP2B,
    CrashPoint.CP3,
    CrashPoint.CPC,
)
"""None: the dispatch completed, then the process was killed anyway."""
STATE_AT_DEATH: Final[dict[CrashPoint | None, frozenset[str]]] = {
    None: frozenset({"SENT", "OUTCOME"}),
    CrashPoint.CP1: frozenset({"CREATED"}),
    CrashPoint.CP2A: frozenset({"SENT"}),
    CrashPoint.CP2B: frozenset({"SENT"}),
    CrashPoint.CP3: frozenset({"SENT"}),
    CrashPoint.CPC: frozenset({"SENT", "OUTCOME"}),
}
"""The journal state of the dying cycle's row, per crash point."""
REACHED_VENUE: Final = frozenset({None, CrashPoint.CP2B, CrashPoint.CP3, CrashPoint.CPC})


def key_of(serial: int) -> DispatchKey:
    return DispatchKey(sim_entry(serial)[0].intent_id, DispatchPurpose.PRIMARY, 0, 0)


def posts(venue: SimExchange) -> list[str | None]:
    """The venue's request log: the client id of every order write that reached it."""
    return [call.client_id for call in venue.log if call.operation == "submit_order"]


def states(sink: SinkLike, wanted: str) -> set[DispatchKey]:
    return {key for key in sink.load_keys() if sink.dispatch_state(key) == wanted}


def _restart_checks(
    rig: SimRig, serial: int, ever_sent: set[DispatchKey], *, reboot: bool
) -> ExecEngine:
    """A NEW engine instance: its scan, a second scan, then the same intent again; the
    instance then serves the next cycle."""
    sink = rig.sink
    created, sent = states(sink, "CREATED"), states(sink, "SENT")
    before = posts(rig.venue)
    engine = rig.engine(reboot=reboot)
    reports = asyncio.run(engine.resume())
    found = {(DispatchKey(r.intent_id, DispatchPurpose.PRIMARY, 0, 0), r.status) for r in reports}
    assert found == {(key, ExecStatus.NOT_SENT) for key in created} | {
        (key, ExecStatus.UNKNOWN_OUTCOME) for key in sent
    }
    assert len(found) == len(reports)
    again = asyncio.run(engine.resume())
    assert {(DispatchKey(r.intent_id, DispatchPurpose.PRIMARY, 0, 0), r.status) for r in again} == {
        (key, ExecStatus.UNKNOWN_OUTCOME) for key in sent
    }
    assert states(sink, "CREATED") == set()
    assert all(sink.dispatch_state(key) == "SENT" for key in ever_sent)
    repeat = rig.submit(engine, sim_entry(serial)[0])
    assert (repeat.status, repeat.code) == (ExecStatus.DUPLICATE, RiskCode.DUPLICATE_INTENT)
    assert posts(rig.venue) == before
    return engine


def check_kill_loop(cycles: int = CYCLES, seed: int = SEED) -> None:
    """The in-process kill loop; raises AssertionError at the first broken invariant."""
    clock = sim_clock()
    venue = sim_venue(clock, liquid=False)
    sink = MemoryJournal()
    rig = SimRig(clock, venue, sink, WRITE_TABLE)
    rng = random.Random(seed)  # noqa: S311 - a seeded, reproducible outage schedule
    engine = rig.engine()
    assert asyncio.run(engine.resume()) == ()
    planned: list[CrashPoint] = []
    ever_sent: set[DispatchKey] = set()
    boots = {rig.boot_id()}
    for cycle in range(cycles):
        point = POINTS[cycle % len(POINTS)]
        reboot = (cycle // len(POINTS)) % 2 == 1
        serial = SERIAL_BASE + cycle
        intent = sim_entry(serial)[0]
        key = key_of(serial)
        before = posts(venue)
        rig.crash.point = point
        if point is None:
            rig.submit(engine, intent)
        else:
            planned.append(point)
            try:
                rig.submit(engine, intent)
            except SimulatedCrash:
                pass
            else:
                raise AssertionError(f"cycle {cycle}: the process did not die at {point}")
        record = sink.record(key)
        assert record is not None
        assert record.client_id is not None
        assert sink.dispatch_state(key) in STATE_AT_DEATH[point]
        assert posts(venue)[len(before) :] == ([record.client_id] if point in REACHED_VENUE else [])
        if sink.dispatch_state(key) == "SENT":
            ever_sent.add(key)
        # The outage: minutes pass for the venue and the host alike, the book moves on.
        clock.advance_ns(rng.randint(1, 15) * MINUTE_NS + rng.randint(0, NS))
        observe(venue, liquid=False, sequence=cycle + 2)
        engine = _restart_checks(rig, serial, ever_sent, reboot=reboot)
        boots.add(rig.boot_id())
        log = posts(venue)
        assert len(log) == len(set(log)), "a client id reached the venue twice"
    assert rig.crash.fired == planned
    assert len(boots) > 1  # host reboots happened, not only supervisor restarts


def test_the_kill_loop_200_deaths_never_duplicate_never_lose_an_unknown() -> None:
    check_kill_loop()


# --- CP-PWR on the real Store -----------------------------------------------------------------


@contextmanager
def store(directory: Path, clock: ManualClock) -> Iterator[ExecutionStoreRuntime]:
    """One process's FULL Store over ``directory`` (core.db survives the process)."""
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        runtime.open_writer(
            core_database_settings(directory, busy_timeout_ms=500), wait_for_dead_holder=True
        )
        yield runtime
    finally:
        runtime.close()


CHILD: Final = Path(__file__).with_name("cp_pwr_child.py")


def check_power_cut_after_the_send(directory: Path, *, outage_minutes: int = 7) -> None:
    """CP-PWR: the child core took TX2 and the venue took the entry; SIGKILL; a new boot."""
    serial = SERIAL_BASE + CYCLES + 1
    intent = sim_entry(serial)[0]
    key = key_of(serial)
    child = spawn([sys.executable, "-I", str(CHILD), str(directory), str(serial)])
    try:
        seen = json.loads(child.read_line())
        pid = child.read_ready()
        child.kill()  # SIGKILL through a pidfd while it holds the Store, right after the send
    finally:
        child.dispose()
    assert child.process.returncode == -signal.SIGKILL
    settings = core_database_settings(directory, busy_timeout_ms=500)
    holder = lock_path_for(settings.path).read_text(encoding="utf-8")
    assert HolderInfo.model_validate_json(holder).pid == pid  # no clean close blanked it
    (cid,) = seen["posts"]  # one POST reached the venue before the death
    assert seen["fills"] == 1
    # Within a second the power is gone; minutes later a NEW kernel boot starts core again. Its
    # monotonic clock restarted (lower than the dead process's); the wall clock moved on.
    wall = seen["wall_ns"] + NS // 2 + outage_minutes * MINUTE_NS
    core = ManualClock(wall, START_MONO // 2)
    assert core.monotonic_ns() < seen["mono_ns"]
    venue = sim_venue(core, liquid=True)  # what this process writes to the venue, if anything
    with store(directory, core) as second:
        record = second.journal.record(key)
        assert record is not None
        assert record.client_id == cid
        assert record.tx2_boot_id == seen["boot"]
        assert second.journal.dispatch_state(key) == "SENT"  # TX2 survived the SIGKILL
        reborn = SimRig(core, venue, second.journal, WRITE_TABLE, boots=seen["boots"])
        engine = reborn.engine(reboot=True)
        assert reborn.boot_id() != record.tx2_boot_id
        resumed = asyncio.run(engine.resume())
        assert [(item.status, item.client_id) for item in resumed] == [
            (ExecStatus.UNKNOWN_OUTCOME, cid)
        ]
        assert second.journal.dispatch_state(key) == "SENT"  # never NOT_SENT
        repeat = reborn.submit(engine, intent)
        assert (repeat.status, repeat.code) == (ExecStatus.DUPLICATE, RiskCode.DUPLICATE_INTENT)
        assert posts(venue) == []  # no second attempt from the new boot


def test_cp_pwr_core_sigkilled_after_the_send_restarts_on_a_new_boot_unknown_never_resent(
    tmp_path: Path,
) -> None:
    check_power_cut_after_the_send(tmp_path)
