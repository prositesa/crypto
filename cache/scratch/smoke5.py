import asyncio, sys, collections, time
sys.path.insert(0, ".")
from tests.unit.marketdata.hubrig import make_hub
from tests.unit.marketdata.support import run_async

rig = make_hub()

def show(sym):
    v = rig.hub.view.verdict(sym)
    print(sym, v.state.value, v.gate_open, [ (i.kind.value, i.state.value, [r.value for r in i.reasons]) for i in v.inputs if i.kind.value in ("BOOK_TOP","BOOK")])

async def main():
    t0 = time.time()
    await rig.hub.start()
    await rig.hold(15)
    show("TSLAUSDT"); show("XAUUSDT"); show("AAVEUSD_PERP")
    for minute in range(10):
        await rig.hold(60)
        print(minute, rig.hub.view.global_verdict().state.value, end=" | ")
        show("TSLAUSDT")
    show("XAUUSDT"); show("AAVEUSD_PERP"); show("BTCUSDT")
    d = rig.hub.diagnostics()
    print(d.reconcile)
    print(d.clock, d.schedule)
    print("wall", time.time()-t0)
    await rig.hub.stop()

run_async(main())
