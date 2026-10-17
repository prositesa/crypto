import asyncio, sys
import common
from common import run
from a1_cancel_sweep import make_fast_rotation_rig, forward, fine_step

async def main():
    rig = make_fast_rotation_rig()
    rig.carry(["BTCUSDT", "BTCUSD_PERP"])
    await rig.supervisor.start()
    for t in (14, 226, 232, 240, 250):
        await forward(rig, t - (0 if t == 14 else prev))
        prev = t
        st = [ (s.connection_id, s.phase.value, s.rotations) for s in rig.supervisor.statuses()]
        print(t, st)
    print(rig.events[-12:])
    await rig.supervisor.stop()
prev = 0
run(main())
