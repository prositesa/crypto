"""H3-R1: the 23 h rotation with the DEFAULT stream.rotate_after_h on ManualClock (hub over fakes).

Runs a supervisor-style owner for HOURS simulated hours (default 25; 47 for two rotations) with a
beat every 2 s, samples once per simulated minute: link generations, rotation counters, reconnects,
the BTCUSDT and BTCUSD_PERP gates, live sessions of the fake transport, hub tasks; and prints what
changed around each rotation. Optional 2nd argument 'failrep' makes every replacement connect of the
first rotation fail (the fake refuses the handshake) to see the retry and the 24 h horizon.
"""

import asyncio
import gc
import pathlib
import sys
import time

_WORK = pathlib.Path(__file__).resolve().parents[1] / "work"
sys.path[:0] = [str(_WORK / "src"), str(_WORK)]

from tests.unit.marketdata.hubkit import ALL_KEYS  # noqa: E402
from tests.unit.marketdata.hubrig import QuickDriver, make_hub  # noqa: E402
from tests.unit.marketdata.test_hub_day import small_universe  # noqa: E402
from trader_domain.clock import NS_PER_S  # noqa: E402

HOURS = float(sys.argv[1]) if len(sys.argv) > 1 else 25.0
MODE = sys.argv[2] if len(sys.argv) > 2 else ""
MINUTE = 60


async def main() -> None:
    rig = make_hub()
    small_universe(rig)
    hub = rig.hub
    print("rotate_after_h =", rig.settings.rotate_after_h, "reconnect.max_per_h =",
          rig.settings.reconnect_max_per_h if hasattr(rig.settings, "reconnect_max_per_h") else "?")
    await hub.start()
    await rig.hold(8 * MINUTE, step_s=2)
    driver = rig.driver
    assert isinstance(driver, QuickDriver)
    driver.rounds = 8
    t0 = time.perf_counter()
    last_gen: dict[str, int] = {}
    closed_gates = []
    max_sessions = 0
    max_tasks = 0
    minutes = int(HOURS * 60)
    for minute in range(minutes):
        await rig.hold(MINUTE, step_s=2)
        sessions = len(rig.transport.live_sessions)
        max_sessions = max(max_sessions, sessions)
        max_tasks = max(max_tasks, hub.live_tasks)
        gates = {s: hub.view.verdict(s).gate_open for s in ("BTCUSDT", "BTCUSD_PERP")}
        if not all(gates.values()):
            closed_gates.append((minute, gates, [r for s in gates for r in hub.view.verdict(s).reasons]))
        for status in hub._supervisor.statuses():
            gen = status.generation
            if last_gen.get(status.connection_id) not in (None, gen):
                print(f"  minute {minute + 8} ({(minute + 8) / 60:.2f} h): {status.connection_id} "
                      f"g{last_gen[status.connection_id]} -> g{gen} phase={status.phase.value} "
                      f"reconnects_1h={status.reconnects_1h} rotations={status.rotations} "
                      f"sessions={sessions}")
            last_gen[status.connection_id] = gen
        if minute % 120 == 0:
            print(f"t={(minute + 8) / 60:5.2f} h sessions={sessions} tasks={hub.live_tasks} "
                  f"cpu={time.perf_counter() - t0:.0f}s", flush=True)
    diag = hub.diagnostics()
    print("closed gate minutes:", len(closed_gates), closed_gates[:10])
    print("max sessions:", max_sessions, "max tasks:", max_tasks)
    for link in diag.links:
        print("  ", link.connection_id, "gen", link.generation, "rotations", link.rotations,
              "reconnects_1h", link.reconnects_1h, "attempts_1h", link.attempts_1h,
              "flags", sorted(f.value for f in link.flags))
    print("crashes", diag.crash_count, diag.crash_samples, "leaked", diag.leaked_tasks)
    print("transport closes:", [e for e in rig.events if "close" in e.lower()][-12:])
    await hub.stop()
    print("after stop: tasks", hub.live_tasks, "sessions", len(rig.transport.live_sessions))


asyncio.run(main())
gc.collect()
