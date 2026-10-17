import asyncio, sys
sys.path.insert(0, ".")
from tests.unit.marketdata.test_supervisor_rotation import *  # noqa
from tests.unit.marketdata.support import run_async

rig = rotating_rig()
gate = asyncio.Event()

async def scenario():
    await until_rotation_starts(rig)
    [old] = [s for s in rig.transport.logged if s.label == f"{MARKET}#1"]
    real = old.close
    async def slow():
        await gate.wait()
        return await real()
    old.close = slow
    for _ in range(20):
        rig.push_canary()
        await rig.driver.seconds(1)
        if rig.status(FSTREAM_MARKET).generation == 2:
            break
    print("gen", rig.status(FSTREAM_MARKET).generation, rig.status(FSTREAM_MARKET).phase)
    print("peers", [(i, p.closed) for i, p in enumerate(rig.endpoint(FSTREAM_MARKET).peers)])
    rig.endpoint(FSTREAM_MARKET).peers[-1].reset_peer()
    for k in range(6):
        await rig.driver.seconds(1)
        st = rig.status(FSTREAM_MARKET)
        print(k, st.phase, st.generation, rig.listener.lost[-1:] )
    gate.set()
    await rig.driver.seconds(1)
    print("after gate", rig.status(FSTREAM_MARKET).phase, rig.events[-6:])

run(rig, scenario)
