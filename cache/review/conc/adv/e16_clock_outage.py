"""E16: the clock offset refresher during a /time outage: no hammering, UNKNOWN (never PASS), recovery."""

import common
from common import run

from tests.unit.marketdata.hubrig import make_hub
from trader_domain.clock import NS_PER_S
from trader_domain.market_ports import MarketRestError, MarketRestFault

S = NS_PER_S


async def main():
    rig = make_hub()
    hub = rig.hub
    await hub.start()
    await rig.hold(20)
    g = hub.view.global_verdict()
    print("start: global", g.state.value, " clock", hub.diagnostics().clock_estimate.state.value)
    rig.rest.broken["time"] = MarketRestError(MarketRestFault.UNREACHABLE, "net down")
    t0 = len(rig.rest.calls_of("time"))
    seen = []
    for minute in range(1, 41):
        await rig.hold(60, step_s=1)
        if minute in (5, 10, 11, 12, 15, 20, 30, 40):
            g = hub.view.global_verdict()
            est = hub.diagnostics().clock_estimate
            lat = next(i for i in g.inputs if i.kind.value == "LATENCY")
            if minute in (5, 15):
                print("   minute", minute, "non-PASS global inputs:", [(i.kind.value, i.state.value, [str(r) for r in i.reasons]) for i in g.inputs if i.status.value != "PASS"])
            seen.append((minute, est.state.value, lat.state.value, g.state.value, hub.view.verdict("BTCUSDT").state.value))
    n = len(rig.rest.calls_of("time")) - t0
    print("time requests during 40 minutes of outage:", n, "(rounds of 8 probes with backoff 5..60 s)")
    for row in seen:
        print("  minute %2d: estimator=%s latency=%s global=%s BTCUSDT=%s" % row)
    del rig.rest.broken["time"]
    t_rec = rig.clock.monotonic_ns()
    for sec in range(1, 200):
        await rig.hold(1, step_s=1)
        if hub.diagnostics().clock_estimate.usable_for_signing:
            print("estimate usable again", sec, "s after the outage ended")
            break
    await hub.stop()


run(main())
