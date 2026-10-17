"""Delayed / trickled frames: a message split across TCP writes. The stamp (data_received) of the message is the arrival of its LAST bytes."""
import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import ts
from proto_link import make_connection_class
from websockets.asyncio.client import connect


class Clock:
    def monotonic_ns(self):
        return time.monotonic_ns()


async def main():
    out = {"loop": type(asyncio.get_running_loop()).__name__}
    sent_times = {}

    async def h(ws):
        frame = ts.raw_frame(ts.OP_TEXT, b"x" * 300)
        t = time.monotonic_ns()
        sent_times["first_part"] = t
        ts.send_raw(ws, frame[:10])
        await asyncio.sleep(0.2)
        ts.send_raw(ws, frame[10:150])
        await asyncio.sleep(0.2)
        sent_times["last_part"] = time.monotonic_ns()
        ts.send_raw(ws, frame[150:])
        # byte-by-byte trickle of a second frame
        frame2 = ts.raw_frame(ts.OP_TEXT, b"y" * 40)
        for i in range(len(frame2)):
            ts.send_raw(ws, frame2[i:i + 1])
            await asyncio.sleep(0.005)
        sent_times["trickle_done"] = time.monotonic_ns()
        await asyncio.sleep(0.2)
        await ws.close()

    s, port = await ts.start(h)
    ws = await connect(f"ws://127.0.0.1:{port}/", create_connection=make_connection_class(Clock()), compression=None, ping_interval=None, proxy=None)
    rows = []
    cpu0 = time.process_time()
    try:
        while True:
            m = await ws.recv(decode=False)
            now = time.monotonic_ns()
            stamp = ws.stamps.popleft()
            rows.append({"len": len(m), "stamp_minus_first_part_ms": round((stamp - sent_times["first_part"]) / 1e6, 1),
                         "stamp_minus_last_part_ms": round((stamp - sent_times.get("last_part", stamp)) / 1e6, 2) if rows == [] else None,
                         "recv_minus_stamp_us": round((now - stamp) / 1e3, 1)})
    except Exception as e:  # noqa: BLE001
        out["end"] = type(e).__name__
    out["messages"] = rows
    out["cpu_ms_for_trickle"] = round((time.process_time() - cpu0) * 1e3, 1)
    out["trickle_total_ms"] = round((sent_times["trickle_done"] - sent_times["last_part"]) / 1e6, 1)
    s.close()
    print(json.dumps(out, indent=1))


common.run(main, sys.argv[1])
