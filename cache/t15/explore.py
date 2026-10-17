import asyncio, sys, time
sys.path.insert(0, '.')
from dataclasses import dataclass
from tests.unit.marketdata.hubrig import make_hub, dumps
from tests.unit.marketdata.hubkit import FSTREAM_MARKET
from trader.sys.marketcheck.runner import CheckPlan, collect_market_facts, run_market_check
from trader.sys.marketcheck.report import evaluate_market_check

@dataclass(frozen=True)
class Runtime:
    hub: object; rest: object; clock: object; waiter: object; policy: object

async def main():
    rig = make_hub()
    runtime = Runtime(rig.hub, rig.rest, rig.clock, rig.waiter, rig.policy)
    task = asyncio.ensure_future(collect_market_facts(runtime, CheckPlan(), 30))
    steps = 0
    while not task.done() and steps < 200:
        now = rig.now_ms
        rig.push(FSTREAM_MARKET, dumps({"stream":"tradingSession","data":{"e":"EquityUpdate","E":now,"t":now-1000,"T":now+1000,"S":"NO_TRADING"}}))
        await rig.hold(1)
        steps += 1
    facts = await task
    print('steps', steps, 'observed', facts.observed_s, 'ready', facts.ready, facts.ready_missing)
    report = evaluate_market_check(facts)
    for c in report.checks:
        print(c.status.value, c.check_id, '|', c.observed[:100], '|', c.detail[:200])
    print(report.counts())
    print(rig.hub.running, rig.hub.live_tasks, rig.transport.live_sessions)

t=time.time()
asyncio.run(main())
print('wall', time.time()-t)
