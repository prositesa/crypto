import asyncio, sys
sys.path.insert(0, ".")
from tests.unit.marketdata.hubrig import make_hub, run_hub
from tests.unit.marketdata.support import run_async

rig = make_hub()

async def main():
    await rig.hub.start()
    for i in range(14):
        rig.push_beat()
        await rig.driver.seconds(1)
        r = rig.hub.readiness()
        print(i, r.ready, r.missing, rig.hub.live_tasks)
    print(rig.hub.diagnostics().links[0])
    print([ (c.name, c.argument) for c in rig.rest.calls][:30])
    await rig.hub.stop()
    print("live", rig.hub.live_tasks, rig.transport.live_sessions)

run_async(main())
