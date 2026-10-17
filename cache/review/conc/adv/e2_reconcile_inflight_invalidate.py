"""E2: a reconcile read that was IN FLIGHT when invalidate_all ran is promoted to a fresh proof.

The REST row set is computed when the call is MADE (it describes the market before the stall); the
answer arrives after invalidate_all. Does the hub seed the store / stamp a proof with it?
"""

import asyncio
import sys

import common
from common import run

from tests.unit.marketdata.hubrig import FakeMarketRest, make_hub
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import BookTopBatch

S = NS_PER_S


async def main() -> None:
    rig = make_hub()
    hub = rig.hub
    await hub.start()
    await rig.hold(15)
    store = hub._store
    rec = hub._reconciler
    before = store.snapshot("ETHUSDT")
    print("before: top id", None if before is None or before.top is None else before.top.update_id)

    rest: FakeMarketRest = rig.rest
    original = rest.fetch_book_tickers

    async def slow_snapshot_then_wait(venue):
        # the rows are fixed NOW (pre-stall data), the answer arrives 5 s later
        rest.set_top("ETHUSDT", 777, shift_ticks=0)
        batch = await original(venue)
        stale = BookTopBatch(
            venue=venue,
            tops=tuple(t for t in batch.tops),
            rejected_rows=0,
            fetched_utc_ns=batch.fetched_utc_ns,
        )
        await rig.waiter.wait_until(rig.clock.monotonic_ns() + 5 * S)
        return stale

    rest.fetch_book_tickers = slow_snapshot_then_wait  # type: ignore[method-assign]
    # wait until a reconcile read is in flight
    for _ in range(200):
        await rig.hold(1, step_s=1)
        if rest.in_flight and any(c.name == "book_tickers" for c in rest.calls[-3:]):
            break
    t_inval = rig.clock.monotonic_ns()
    print("invalidate_all while the read is in flight; in_flight =", rest.in_flight)
    hub.invalidate_all("test: PC resumed")
    snap = store.snapshot("ETHUSDT")
    print("right after invalidate: top =", None if snap is None else snap.top)
    print("proven USD_M after invalidate:", rec.proven(ContractVenue.USD_M), "tracked:", rec.tracked)
    await rig.hold(8, step_s=1)  # the stale answer lands here
    snap = store.snapshot("ETHUSDT")
    ls = rec.last_success_mono_ns(ContractVenue.USD_M)
    print("after the stale answer: top id =", None if snap is None or snap.top is None else snap.top.update_id,
          " last_success after invalidation:", ls is not None and ls >= t_inval,
          " tracked:", rec.tracked)
    for sym in ("ETHUSDT", "TSLAUSDT", "NVDAUSDT", "LGELECTRONICSUSDT"):
        v = hub.view.verdict(sym)
        s2 = store.snapshot(sym)
        print("verdict", sym, v.state.value, [str(r) for r in v.reasons][:3],
              "top id", None if s2 is None or s2.top is None else s2.top.update_id)
    await hub.stop()


run(main())
