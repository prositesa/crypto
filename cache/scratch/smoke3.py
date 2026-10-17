import asyncio, sys
sys.path.insert(0, ".")
from tests.unit.marketdata.hubrig import make_hub
from tests.unit.marketdata.support import run_async

rig = make_hub()

async def main():
    await rig.hub.start()
    for i in range(15):
        rig.push_marks()
        rig.push_beat()
        await rig.driver.seconds(1)
    d = rig.hub.diagnostics()
    print("passes", d.publisher_passes, "crash", d.crash_count, d.crash_samples, d.job_restarts)
    for l in d.links: print(l.connection_id, l.phase, l.last_canary_mono_ns, l.frames, l.canary)
    await rig.hub.stop()

run_async(main())
