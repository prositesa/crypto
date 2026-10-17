"""H3-R2: rotation when the replacement cannot connect (refused, then stalled), on ManualClock.

rotate_after_h = 1 (the minimum; the logic is the one of 23 h). From 0.9 h the fstream/public
endpoint refuses every upgrade (503) until 1.4 h, then STALLS every upgrade until 1.8 h, then
accepts. Expected: rotations abandoned and retried every 300 s, no reconnect counted, the old
connection keeps serving (gate open), then one rotation succeeds; no task or session growth.
"""

import asyncio
import gc
import pathlib
import sys

_WORK = pathlib.Path(__file__).resolve().parents[1] / "work"
sys.path[:0] = [str(_WORK / "src"), str(_WORK)]

from tests.unit.marketdata.hubkit import FSTREAM_PUBLIC  # noqa: E402
from tests.unit.marketdata.hubrig import QuickDriver, make_hub  # noqa: E402
from tests.unit.marketdata.test_hub_day import small_universe  # noqa: E402

MINUTE = 60


def link(hub, name):  # type: ignore[no-untyped-def]
    return next(s for s in hub._supervisor.statuses() if s.connection_id == name)


async def main() -> None:
    rig = make_hub(settings_overrides={"rotate_after_h": 1})
    small_universe(rig)
    hub = rig.hub
    await hub.start()
    await rig.hold(5 * MINUTE, step_s=2)
    driver = rig.driver
    assert isinstance(driver, QuickDriver)
    driver.rounds = 8
    endpoint = rig.endpoint(FSTREAM_PUBLIC)
    closed = 0
    max_sessions = 0
    max_tasks = 0
    for minute in range(5, 150):
        if minute == 54:
            endpoint.refuse_handshake(503, times=None)
            print("minute 54: fstream/public refuses every upgrade")
        if minute == 84:
            endpoint.clear_failures()
            endpoint.stall()
            print("minute 84: fstream/public stalls every upgrade")
        if minute == 108:
            endpoint.release()
            print("minute 108: fstream/public accepts again")
        await rig.hold(MINUTE, step_s=2)
        status = link(hub, "fstream/public")
        sessions = len(rig.transport.live_sessions)
        max_sessions = max(max_sessions, sessions)
        max_tasks = max(max_tasks, hub.live_tasks)
        gate = hub.view.verdict("BTCUSDT").gate_open
        closed += 0 if gate else 1
        if minute % 6 == 0 or minute in (55, 61, 85, 109, 110):
            print(f"minute {minute:3d}: g{status.generation} {status.phase.value} rot={status.rotations} "
                  f"reconnects_1h={status.reconnects_1h} attempts_1h={status.attempts_1h} "
                  f"flags={sorted(f.value for f in status.flags)} sessions={sessions} "
                  f"tasks={hub.live_tasks} gate={gate} live_count={rig.transport.live_session_count if hasattr(rig.transport, 'live_session_count') else '?'}")
    print("gate closed minutes:", closed, "max sessions:", max_sessions, "max tasks:", max_tasks)
    diag = hub.diagnostics()
    print("crashes", diag.crash_count, diag.crash_samples, "leaked", diag.leaked_tasks)
    await hub.stop()
    print("after stop: tasks", hub.live_tasks, "sessions", len(rig.transport.live_sessions))


asyncio.run(main())
gc.collect()
