import asyncio, logging, sys
from adv.common import *

records = []
class H(logging.Handler):
    def emit(self, r): records.append((r.name, r.getMessage()))

async def main():
    server = ScriptedWsServer()
    await server.start()
    origin = server.origin
    clock = ManualClock(1_791_619_681_137_000_000, start_monotonic_ns=5_000_000_000)
    transport = WebSocketStreamTransport(settings_for(origin), clock)
    session = await transport.connect(StreamTarget(origin, StreamRoute.PUBLIC), LOOPBACK_DEADLINES)
    await session.send_control(subscribe("btcusdt@bookTicker", 1))
    await server.latest.send_text('{"stream":"btcusdt@bookTicker","data":{"b":"1.0"}}')
    await session.receive()
    await session.close()
    await transport.aclose(); await server.stop()

root = logging.getLogger()
root.setLevel(logging.DEBUG)
root.addHandler(H())
asyncio.run(main())
for name, msg in records:
    if name.startswith("websockets.client"):
        print(name, "|", msg[:120])
