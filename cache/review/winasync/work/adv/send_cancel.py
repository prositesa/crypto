import asyncio, json, struct, time
from adv.common import *
from adv.hostile import connect_raw
import threading
from trader_domain.clock import NS_PER_S
from trader_domain.stream_seam import ControlMethod, StreamControl

def parse_client_frames(data: bytes):
    i = 0; frames = []
    while i < len(data):
        if len(data) - i < 2: return frames, "partial-header"
        b0, b1 = data[i], data[i+1]; i += 2
        ln = b1 & 0x7F
        if ln == 126:
            ln = struct.unpack("!H", data[i:i+2])[0]; i += 2
        elif ln == 127:
            ln = struct.unpack("!Q", data[i:i+8])[0]; i += 8
        mask = data[i:i+4]; i += 4
        payload = data[i:i+ln]; i += ln
        if len(payload) < ln: return frames, "partial-payload"
        payload = bytes(b ^ mask[j % 4] for j, b in enumerate(payload))
        frames.append((b0 & 0x0F, payload))
    return frames, "ok"

async def main():
    gate = threading.Event()
    received = bytearray()
    def script(c, s):
        gate.wait(20)          # do not read until released
        c.settimeout(0.7)
        try:
            while True:
                d = c.recv(65536)
                if not d: break
                received.extend(d)
        except TimeoutError:
            pass
    raw = AdvRaw(script)
    transport, clock, session = await connect_raw(raw, deadlines=StreamDeadlines(connect_ms=5000, close_ms=500))
    params = tuple(f"{'s' * 100}{i:03d}usdt@depth@100ms" for i in range(50))
    completed, cancelled_in_flight = [], []
    n = 0
    while True:
        n += 1
        clock.advance_ns(2 * NS_PER_S)
        task = asyncio.create_task(session.send_control(StreamControl(ControlMethod.SUBSCRIBE, params, n)))
        done, pending = await asyncio.wait({task}, timeout=0.4)
        if pending:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            cancelled_in_flight.append(n)
            break
        completed.append(n)
        if n > 500: break
    gate.set()
    # after the reader resumes, more frames must still be well formed
    for m in range(n + 1, n + 4):
        clock.advance_ns(2 * NS_PER_S)
        await asyncio.wait_for(session.send_control(StreamControl(ControlMethod.SUBSCRIBE, params, m)), 5)
        completed.append(m)
    await asyncio.sleep(0.3)
    await transport.aclose()
    raw.join()
    frames, state = parse_client_frames(bytes(received))
    ids = []
    for op, payload in frames:
        if op == 1:
            ids.append(json.loads(payload)["id"])
    return {"completed": len(completed), "cancelled_in_flight": cancelled_in_flight, "server_parse": state, "ids_seen": f"{ids[:2]}..{ids[-4:]} count={len(ids)}", "all_ids_contiguous": ids == sorted(ids) and len(set(ids)) == len(ids)}

out = run_isolated(main, name="send_cancel")
print(out.get("result"), {x: out[x] for x in ("exc", "warnings", "unraisables", "tasks_left", "logs") if out.get(x)})
