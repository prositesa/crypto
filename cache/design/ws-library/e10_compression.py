"""CPU and memory cost of permessage-deflate on the receive path (server in a separate process)."""
import asyncio
import json
import os
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

HERE = os.path.dirname(os.path.abspath(__file__))
loopname = sys.argv[1]
TLS = os.environ.get('TLS') == '1'
TLSKW = {'ssl': common.client_ctx(), 'server_hostname': 'localhost'} if TLS else {}
COUNT = int(sys.argv[2])


async def one(mode, server_compress, client_compress):
    proc = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "srv_payloads.py"), mode, str(COUNT), "1" if server_compress else "0"],
                            stdout=subprocess.PIPE, env={**os.environ, "PYTHONUTF8": "1", "TLS": "1" if TLS else "0"})
    events = []

    def pump():
        for line in proc.stdout:
            events.append(json.loads(line))

    threading.Thread(target=pump, daemon=True).start()
    while not any(e.get("ev") == "port" for e in events):
        await asyncio.sleep(0.02)
    port = next(e["port"] for e in events if e.get("ev") == "port")
    n = 0
    nbytes = 0
    cpu0, w0 = time.process_time(), time.perf_counter()
    mem0 = common.mem()[0]
    ws = await connect(f"{'wss' if TLS else 'ws'}://127.0.0.1:{port}/", compression="deflate" if client_compress else None, ping_interval=None, proxy=None, max_size=None, **TLSKW)
    negotiated = [str(e) for e in ws.protocol.extensions]
    hdr = ws.response.headers.get("Sec-WebSocket-Extensions")
    cpu1 = time.process_time()
    try:
        while True:
            m = await ws.recv(decode=False)
            n += 1
            nbytes += len(m)
    except ConnectionClosed:
        pass
    cpu, wall = time.process_time() - cpu1, time.perf_counter() - w0
    proc.kill()
    return {"mode": mode, "server_compress": server_compress, "client_compress": client_compress, "negotiated_extension_header": hdr, "n": n,
            "avg_msg_bytes": nbytes // max(n, 1), "client_cpu_s": round(cpu, 3), "wall_s": round(wall, 3),
            "client_cpu_us_per_msg": round(cpu / max(n, 1) * 1e6, 1), "msgs_per_s": round(n / wall)}


async def memory_per_connection(server_compress, client_compress, conns=30):
    proc = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "srv_payloads.py"), "book", "1", "1" if server_compress else "0"],
                            stdout=subprocess.PIPE, env={**os.environ, "PYTHONUTF8": "1", "TLS": "1" if TLS else "0"})
    events = []
    threading.Thread(target=lambda: [events.append(json.loads(l)) for l in proc.stdout], daemon=True).start()
    while not any(e.get("ev") == "port" for e in events):
        await asyncio.sleep(0.02)
    port = next(e["port"] for e in events if e.get("ev") == "port")
    import gc
    gc.collect()
    base = common.mem()[2]
    held = []
    for _ in range(conns):
        held.append(await connect(f"ws://127.0.0.1:{port}/", compression="deflate" if client_compress else None, ping_interval=None, proxy=None))
    gc.collect()
    after = common.mem()[2]
    for w in held:
        w.transport.abort()
    proc.kill()
    return {"server_compress": server_compress, "client_compress": client_compress, "connections": conns,
            "private_bytes_per_connection_KiB": round((after - base) * 1024 / conns, 1)}


async def main():
    out = {"loop": type(asyncio.get_running_loop()).__name__, "runs": []}
    for mode in ("book", "depth"):
        for sc, cc in (((False, False),) if TLS else ((False, False), (True, True))):
            out["runs"].append(await one(mode, sc, cc))
    if not TLS:
        out["memory"] = [await memory_per_connection(False, False), await memory_per_connection(True, True)]
    print(json.dumps(out, indent=1))


common.run(main, loopname)
