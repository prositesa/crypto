"""TCP_NODELAY when the URL carries a host NAME (the real case): asyncio only sets it when sock.proto == IPPROTO_TCP,
and getaddrinfo on this Windows returns proto 0 for names."""
import asyncio
import json
import os
import socket
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import ts
from websockets.asyncio.client import connect


def info(ws):
    sock = ws.transport.get_extra_info("socket")
    return {"TCP_NODELAY": sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY), "sock.proto": sock.proto,
            "TransportSocket_has_ioctl": hasattr(sock, "ioctl"), "has_SIO_KEEPALIVE_VALS": hasattr(socket, "SIO_KEEPALIVE_VALS")}


async def main():
    out = {"loop": type(asyncio.get_running_loop()).__name__}

    async def h(ws):
        await asyncio.sleep(0.5)

    s, port = await ts.start(h)
    for label, host, kw in (("ip_literal", "127.0.0.1", {}), ("hostname_localhost", "localhost", {"family": socket.AF_INET}),
                            ("hostname_localhost_proto_tcp", "localhost", {"family": socket.AF_INET, "proto": socket.IPPROTO_TCP})):
        ws = await connect(f"ws://{host}:{port}/", compression=None, ping_interval=None, proxy=None, **kw)
        out[label] = info(ws)
        if label == "hostname_localhost":
            sock = ws.transport.get_extra_info("socket")
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            out["after_explicit_setsockopt"] = info(ws)["TCP_NODELAY"]
            try:
                sock.ioctl(socket.SIO_KEEPALIVE_VALS, (1, 30000, 5000))
                out["ioctl_keepalive_on_TransportSocket"] = "ok"
            except Exception as e:  # noqa: BLE001
                out["ioctl_keepalive_on_TransportSocket"] = f"{type(e).__name__}: {e}"
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, 30)
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, 5)
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, 3)
                out["setsockopt_TCP_KEEP*"] = {"SO_KEEPALIVE": sock.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE),
                                               "TCP_KEEPIDLE": sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE),
                                               "TCP_KEEPINTVL": sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL),
                                               "TCP_KEEPCNT": sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT)}
            except Exception as e:  # noqa: BLE001
                out["setsockopt_TCP_KEEP*"] = f"{type(e).__name__}: {e}"
        ws.transport.abort()
    s.close()
    print(json.dumps(out, indent=1))


common.run(main, sys.argv[1])
