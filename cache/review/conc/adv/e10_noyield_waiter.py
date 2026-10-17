"""E10: the Waiter port says a deadline in the past 'returns at once'. A Waiter that does exactly that
(no loop turn for a deadline in the past) turns `while True: work; await wait_until(start + period)`
into a livelock as soon as one pass overruns its period. Virtual time; the publisher pass is made to
take 2 virtual seconds (clock advanced inside the pass). A real-time watchdog (faulthandler) dumps the
stack if the loop never comes back.
"""

import asyncio
import faulthandler
import sys

import common
from common import run

from tests.unit.marketdata.hubkit import VirtualWaiter
from tests.unit.marketdata.hubrig import make_hub
from trader_domain.clock import NS_PER_S

MODE = sys.argv[1] if len(sys.argv) > 1 else "noyield"


async def wait_until_no_yield(self, deadline_mono_ns: int) -> None:
    self.waits += 1
    self.deadlines.append(deadline_mono_ns)
    if deadline_mono_ns <= self._clock.monotonic_ns():
        return  # 'a deadline in the past returns at once' - taken literally
    future = asyncio.get_running_loop().create_future()
    self._counter += 1
    import heapq
    heapq.heappush(self._heap, (deadline_mono_ns, self._counter, future))
    await future


async def main():
    rig = make_hub()
    if MODE == "noyield":
        VirtualWaiter.wait_until = wait_until_no_yield  # type: ignore[method-assign]
    original = rig.hub._publisher.run_pass
    passes = 0

    def slow_pass():
        nonlocal passes
        passes += 1
        rig.clock.advance_ns(2 * NS_PER_S)  # the pass 'took' 2 s: the next deadline is already past
        return original()

    rig.hub._publisher.run_pass = slow_pass  # type: ignore[method-assign]
    faulthandler.dump_traceback_later(10, exit=True)
    await rig.hub.start()
    for i in range(5):
        await rig.driver.advance(NS_PER_S)
        print(f"driver advance {i} returned; publisher passes so far = {passes}", flush=True)
    await rig.hub.stop()
    faulthandler.cancel_dump_traceback_later()
    print("clean stop")


run(main())
