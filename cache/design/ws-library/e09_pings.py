"""Server-initiated ping handling with an idle consumer, client-initiated ping latency, unsolicited pong, ping_interval=None."""
import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import ts
from websockets.asyncio.client import ClientConnection, connect
from websockets.frames import PING, PONG, Frame


class Seen(ClientConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.control_log = []

    def process_event(self, event):
        super().process_event(event)
        if isinstance(event, Frame) and event.opcode in (PING, PONG):
            self.control_log.append((time.monotonic_ns(), event.opcode.name, bytes(event.data)))


async def main():
    out = {"loop": type(asyncio.get_running_loop()).__name__}
    server_obs = []

    async def h(ws):
        # server pings the client every 0.3 s; the client never calls recv() during this time
        for i in range(5):
            t = time.monotonic()
            fut = await ws.ping(b"srv%d" % i)
            lat = await fut
            server_obs.append({"payload": f"srv{i}", "server_measured_rtt_ms": round(lat * 1000, 2)})
            await asyncio.sleep(0.3)
        await ws.send("done")
        await asyncio.sleep(1.0)
        await ws.close()

    s, port = await ts.start(h)
    ws = await connect(f"ws://127.0.0.1:{port}/", create_connection=Seen, compression=None, ping_interval=None, proxy=None)
    await asyncio.sleep(2.2)   # idle: nobody calls recv()
    out["server_pings_answered_while_consumer_idle"] = server_obs
    out["client_saw_ping_frames_in_process_event"] = [(n, p.decode()) for _, n, p in ws.control_log]
    # client-initiated ping
    waiter = await ws.ping(b"cli1")
    lat = await asyncio.wait_for(waiter, 2)
    out["client_ping_latency_s_from_future"] = round(lat, 6)
    out["ws.latency"] = round(ws.latency, 6)
    out["ping_timestamp_source"] = "loop.time() == time.monotonic()"
    # ping with same payload twice concurrently
    w1 = await ws.ping(b"dup")
    try:
        await ws.ping(b"dup")
    except Exception as e:  # noqa: BLE001
        out["duplicate_payload_ping"] = type(e).__name__
    await w1
    # unsolicited pong
    await ws.pong(b"unsolicited")
    out["pong_sent"] = "ok"
    # pending pings after a timeout on the waiter: future cancelled by wait_for, pong arrives later
    w2 = await ws.ping(b"late")
    try:
        await asyncio.wait_for(w2, 0.0001)
    except TimeoutError:
        out["wait_for_on_ping_future"] = "timed out (future cancelled); pending_pings entries now: %d" % len(ws.pending_pings)
    await asyncio.sleep(0.2)
    out["pending_pings_after_late_pong"] = len(ws.pending_pings)
    msgs = []
    try:
        while True:
            msgs.append(await ws.recv())
    except Exception as e:  # noqa: BLE001
        out["end"] = type(e).__name__
    out["msgs"] = msgs
    s.close()
    print(json.dumps(out, indent=1))


common.run(main, sys.argv[1])
