import asyncio
import common
from common import run
from realkit import make_real_world

async def main():
    w = await make_real_world()
    try:
        w.carry(["BTCUSDT", "BTCUSD_PERP"])
        await w.supervisor.start()
        await w.hold(14)
        for s in w.supervisor.statuses():
            print(s.connection_id, s.phase.value, s.frames, s.streams, s.compression, s.last_failure)
        print("listener live", w.listener.live)
        print("peers", {h.value: len(srv.peers) for h, srv in w.servers.items()})
    finally:
        await w.close()
run(main())
