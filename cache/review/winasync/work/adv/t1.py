import asyncio, time
from adv.common import *
from adv.hostile import *

async def probe(label, script, act):
    raw = AdvRaw(script)
    transport, clock, session = await connect_raw(raw, deadlines=StreamDeadlines(connect_ms=5000, close_ms=1500))
    await act(session)
    t0 = time.perf_counter()
    await transport.aclose()
    t_aclose = time.perf_counter() - t0
    t0 = time.perf_counter()
    raw.join()
    t_join = time.perf_counter() - t0
    print(f"{label}: aclose {t_aclose*1000:.0f} ms, join {t_join*1000:.0f} ms")

async def main():
    async def recv_fault(session):
        try:
            await session.receive()
        except StreamFault:
            pass
    await probe("peer-close-1008", lambda c, s: (c.sendall(close_frame(1008)), s.stop.wait(1.0)), recv_fault)
    async def nothing(session): pass
    await probe("no-fault", lambda c, s: s.stop.wait(1.0), nothing)
    async def do_close(session):
        await session.close()
    await probe("local-close-silent-server", lambda c, s: s.stop.wait(1.0), do_close)
    await probe("peer-close-then-local-close", lambda c, s: (c.sendall(close_frame(1008)), s.stop.wait(1.0)), lambda s: (recv_fault(s)))
asyncio.run(main())
