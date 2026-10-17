"""Is TCP_NODELAY set on the client socket (plain and TLS, both loops)? Nagle + delayed ACK can delay small writes (pongs, SUBSCRIBE)."""
import asyncio
import json
import os
import socket
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import ts
from websockets.asyncio.client import connect


async def main():
    out = {"loop": type(asyncio.get_running_loop()).__name__}

    async def h(ws):
        await asyncio.sleep(0.5)

    for tls in (False, True):
        kw = {"ssl": common.server_ctx()} if tls else {}
        s, port = await ts.start(h, **kw)
        ckw = {"ssl": common.client_ctx(), "server_hostname": "localhost"} if tls else {}
        ws = await connect(f"{'wss' if tls else 'ws'}://127.0.0.1:{port}/", compression=None, ping_interval=None, proxy=None, **ckw, **EXTRA)
        sock = ws.transport.get_extra_info("socket")
        out["tls" if tls else "plain"] = {"TCP_NODELAY": sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY),
                                          "SO_SNDBUF": sock.getsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF),
                                          "SO_RCVBUF": sock.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF),
                                          "SO_KEEPALIVE": sock.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE),
                                          "family": sock.family.name, "proto": sock.proto}
        ws.transport.abort()
        s.close()
    print(json.dumps(out))


EXTRA = {"happy_eyeballs_delay": 0.25} if len(sys.argv) > 2 else {}
common.run(main, sys.argv[1])
