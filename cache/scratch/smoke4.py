import asyncio, sys, collections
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
    c = collections.Counter()
    ex = {}
    for sym in rig.hub.view.symbols(None):
        v = rig.hub.view.verdict(sym)
        if v.excluded: c["EXCLUDED"] += 1; continue
        key = (v.own_state.value, tuple(r.value for r in v.reasons))
        c[key] += 1
        ex.setdefault(key, sym)
    for k, n in c.most_common(): print(n, k, ex.get(k))
    await rig.hub.stop()

run_async(main())
