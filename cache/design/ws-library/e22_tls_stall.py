"""TLS-phase failures: a server that accepts TCP and never answers the ClientHello (open_timeout), and a plaintext server facing a TLS client."""
import asyncio
import json
import os
import socket
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from websockets.asyncio.client import connect


def raw_server(mode, box, ready):
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    box.append(srv.getsockname()[1])
    ready.set()
    conn, _ = srv.accept()
    if mode == "blackhole":
        time.sleep(6)
    elif mode == "plaintext":
        conn.recv(4096)
        conn.sendall(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
        time.sleep(0.3)
    conn.close()
    srv.close()


async def attempt(mode, **kw):
    box, ready = [], threading.Event()
    threading.Thread(target=raw_server, args=(mode, box, ready), daemon=True).start()
    ready.wait()
    t0 = time.monotonic()
    try:
        ws = await connect(f"wss://127.0.0.1:{box[0]}/", ssl=common.client_ctx(), compression=None, ping_interval=None, proxy=None, **kw)
        ws.transport.abort()
        return {"result": "connected?!"}
    except BaseException as e:  # noqa: BLE001
        return {"exc": f"{type(e).__module__}.{type(e).__name__}", "msg": str(e)[:100], "s": round(time.monotonic() - t0, 2),
                "is_OSError": isinstance(e, OSError)}


async def main():
    out = {"loop": type(asyncio.get_running_loop()).__name__}
    out["tls_blackhole_open_timeout_1.5s"] = await attempt("blackhole", open_timeout=1.5)
    out["plaintext_server_vs_tls_client"] = await attempt("plaintext", open_timeout=5)
    print(json.dumps(out, indent=1))


common.run(main, sys.argv[1])
