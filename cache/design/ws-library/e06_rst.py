"""Does a real TCP RST (blocking-socket server thread, SO_LINGER 0) surface as ConnectionResetError in the client?"""
import asyncio
import base64
import hashlib
import json
import os
import socket
import struct
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import ts
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def raw_server(mode, ready, port_box):
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port_box.append(srv.getsockname()[1])
    ready.set()
    conn, _ = srv.accept()
    data = b""
    while b"\r\n\r\n" not in data:
        data += conn.recv(4096)
    key = [l.split(b":", 1)[1].strip() for l in data.split(b"\r\n") if l.lower().startswith(b"sec-websocket-key")][0]
    accept = base64.b64encode(hashlib.sha1(key + GUID).digest())
    conn.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + accept + b"\r\n\r\n")
    conn.sendall(ts.raw_frame(ts.OP_TEXT, b"hello"))
    time.sleep(0.3)
    if mode == "rst":
        conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh", 1, 0))
        conn.close()
    elif mode == "fin":
        conn.shutdown(socket.SHUT_RDWR)
        conn.close()
    elif mode == "half_open_silence":
        time.sleep(6)
        conn.close()
    elif mode == "partial_frame_then_rst":
        conn.sendall(ts.raw_frame(ts.OP_TEXT, b"x" * 100)[:50])
        time.sleep(0.2)
        conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh", 1, 0))
        conn.close()
    srv.close()


async def one(mode):
    ready, port_box = threading.Event(), []
    th = threading.Thread(target=raw_server, args=(mode, ready, port_box), daemon=True)
    th.start()
    ready.wait()
    out = {}
    t0 = time.monotonic()
    async with asyncio.timeout(10):
        ws = await connect(f"ws://127.0.0.1:{port_box[0]}/", compression=None, ping_interval=None, proxy=None)
        try:
            while True:
                await ws.recv()
        except ConnectionClosed as e:
            chain, x = [], e
            while x is not None:
                item = {"type": type(x).__name__, "msg": str(x)[:80]}
                if isinstance(x, OSError):
                    item["winerror"] = getattr(x, "winerror", None)
                chain.append(item)
                x = x.__cause__
            out.update(dt=round(time.monotonic() - t0, 3), chain=chain, ws_close_code=ws.close_code, parser_exc=repr(ws.protocol.parser_exc),
                       recv_exc=repr(ws.recv_exc))
    th.join(1)
    return out


async def main():
    res = {"loop": type(asyncio.get_running_loop()).__name__}
    for mode in ("rst", "fin", "partial_frame_then_rst"):
        res[mode] = await one(mode)
    print(json.dumps(res, indent=1))


common.run(main, sys.argv[1])
