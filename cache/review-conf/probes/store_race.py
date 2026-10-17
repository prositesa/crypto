"""Scratch: an algo order that triggers between the two store reads is seen in NEITHER store
when the normal store is read first (current order) and in BOTH when the algo store is read first."""
import asyncio
from tests.unit.binance_read import fixtures as fx
from tests.unit.binance_read.rig import scripted_rig
from tests.unit.binance_read.scripted import response

def scenario(read_normal_first: bool) -> tuple[int, int]:
    rig = scripted_rig()
    state = {"triggered": False}
    # time probes so signing works
    async def go() -> tuple[int, int]:
        adapter = rig.adapter()
        await adapter.server_time_offset()
        def normal(_req):
            body = [fx.order_row()] if state["triggered"] else []
            if read_normal_first:
                state["triggered"] = True        # the stop fires right AFTER the normal read
            return response(body)
        def algo(_req):
            body = [] if state["triggered"] else [fx.algo_row()]
            if not read_normal_first:
                state["triggered"] = True        # the stop fires right AFTER the algo read
            return response(body)
        rig.transport.on("/fapi/v1/openOrders", normal)
        rig.transport.on("/fapi/v1/openAlgoOrders", algo)
        orders = await adapter.open_orders()
        return len(orders.normal), len(orders.algo)
    return asyncio.run(go())

# The adapter reads normal first. Emulate the symmetrical case only by changing which handler flips.
print("current order (normal, then algo): the protective stop fires between the reads ->", scenario(True), "(normal, algo) rows seen; truth: 1 order existed throughout")
