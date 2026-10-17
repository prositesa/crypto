"""E9: acknowledged-but-silent streams must be detected, never read as healthy.

Case 1: the canary stream of a link is silent (every other stream flows): the link must be torn down
        after data.first_msg_deadline_ms from the acknowledgement, and the link verdict must not be PASS.
Case 2: the canary flows but the depth stream of a watched symbol is silent while REST shows the
        market moving: the symbol's verdict must leave FRESH/QUIET and the recoveries must be rationed.
Case 3: everything silent but acknowledged (silent_accept) on one link of the hub.
"""

import asyncio
import sys

import common
from common import run

from tests.unit.marketdata.hubkit import FSTREAM_MARKET, FSTREAM_PUBLIC, make_rig
from tests.unit.marketdata.hubrig import make_hub
from trader_domain.clock import NS_PER_S
from trader_domain.market_quality import status_of

S = NS_PER_S


async def case1():
    rig = make_rig()
    rig.carry(["BTCUSDT"])
    await rig.supervisor.start()
    t0 = rig.clock.monotonic_ns()
    detected = None
    log = []
    for sec in range(1, 60):
        # all links get canaries EXCEPT fstream/market: it only gets a non-canary frame (a mark of ETH)
        rig.push_canary(*[k for k in (FSTREAM_PUBLIC,)])
        for peer in rig.endpoint(FSTREAM_MARKET).peers:
            if not peer.closed:
                peer.push_text(
                    '{"stream":"ethusdt@kline_1m","data":{"e":"kline","E":1,"s":"ETHUSDT","k":{}}}'
                )
        await rig.driver.advance(S)
        st = rig.status(FSTREAM_MARKET)
        if st.last_failure is not None and detected is None:
            detected = (sec, st.last_failure.kind.value)
        f = rig.facts(FSTREAM_MARKET)
        log.append((sec, st.phase.value, f.last_frame_mono_ns is not None))
    print("case1 detected at second:", detected, " (ack at ~1-2 s, deadline 10 s)")
    print("case1 phases:", [x[1] for x in log[:16]])
    await rig.supervisor.stop()


async def case2():
    rig = make_hub()
    hub = rig.hub
    await hub.start()
    await rig.hold(8)
    rig.rest.set_top("BTCUSDT", 5000)  # REST says the market moved on (ids are far ahead)
    rig.rest.snapshot_ids["BTCUSDT"] = 2000
    last = None
    trace = []
    for sec in range(1, 900):
        await rig.hold(1, step_s=1)
        v = hub.view.verdict("BTCUSDT")
        key = (v.state.value, tuple(str(r) for r in v.reasons[:2]))
        if key != last:
            trace.append((sec, *key))
            last = key
    d = hub.diagnostics()
    print("case2 verdict trace (second, state, reasons):")
    for t in trace[:14]:
        print("   ", t)
    print("   ... total changes:", len(trace))
    print("case2 reconcile: gaps", d.reconcile.gaps, "books_behind", d.reconcile.books_behind,
          "resubscribes", d.reconcile.resubscribes, "resyncs_demanded", d.reconcile.resyncs_demanded,
          "limited", d.reconcile.recoveries_limited)
    print("case2 sync: resyncs_scheduled", d.sync.resyncs_scheduled, "limited", d.sync.resyncs_limited,
          "snapshots_requested", d.sync.snapshots_requested, "desyncs", d.sync.desyncs)
    await hub.stop()


async def case3():
    rig = make_rig()
    rig.carry(["BTCUSDT"])
    rig.endpoint(FSTREAM_PUBLIC).silent_accept()
    await rig.supervisor.start()
    verdicts = []
    for sec in range(1, 45):
        rig.push_canary(FSTREAM_MARKET)
        await rig.driver.advance(S)
        f = rig.facts(FSTREAM_PUBLIC)
        st = rig.status(FSTREAM_PUBLIC)
        verdicts.append((sec, st.phase.value))
    fails = [(s.last_failure.kind.value if s.last_failure else None) for s in rig.supervisor.statuses() if s.connection_id == "fstream/public"]
    print("case3 phases:", verdicts[:14], "...", "failures:", fails,
          "reconnects:", rig.status(FSTREAM_PUBLIC).reconnects_1h)
    await rig.supervisor.stop()


async def main():
    await case1()
    await case2()
    await case3()


run(main())
