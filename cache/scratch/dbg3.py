import asyncio, sys
sys.path.insert(0, ".")
from tests.unit.marketdata.hubrig import make_hub
from tests.unit.marketdata.support import run_async
from trader_domain.contract_family import ContractVenue

rig = make_hub()
hub = rig.hub

async def main():
    await hub.start()
    await rig.hold(12)
    await hub.stop()
    await hub.start()
    start = rig.clock.monotonic_ns()
    for t in range(45):
        await rig.hold(1)
        if t % 3 == 2:
            g = hub.view.global_verdict()
            facts = hub._supervisor.link_facts()
            since = hub._resume._since
            print(t, g.state.value, "pending", hub._resume.pending, "since", since and (since-start)/1e9,
                  [(n, f.phase.value, f.last_frame_mono_ns and (f.last_frame_mono_ns-start)/1e9) for n,f in facts.items()],
                  {v.value: (hub._reconciler.last_success_mono_ns(v) and (hub._reconciler.last_success_mono_ns(v)-start)/1e9) for v in ContractVenue},
                  {k: v.value for k,v in hub._sync.book_states().items()})
    await hub.stop()

run_async(main())
