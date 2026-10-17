"""Cancellation safety: recv() under repeated cancellation, cancel in a fragmented message, cancel close(), cancel connect()."""
import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import ts
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed


async def recv_under_cancellation():
    N = 600

    async def h(ws):
        for i in range(N):
            await ws.send(f"{i}")
            await asyncio.sleep(0.003 if i % 7 else 0.02)
        await ws.close()

    s, port = await ts.start(h)
    got, cancels = [], 0
    async with connect(f"ws://127.0.0.1:{port}/", compression=None, ping_interval=None, proxy=None) as ws:
        try:
            while True:
                try:
                    async with asyncio.timeout(0.004):   # frequently shorter than the inter-arrival time
                        got.append(int(await ws.recv()))
                except TimeoutError:
                    cancels += 1
        except ConnectionClosed:
            pass
    s.close()
    return {"sent": N, "received": len(got), "cancellations": cancels, "in_order": got == sorted(got), "no_dup": len(set(got)) == len(got),
            "complete": got == list(range(N))}


async def cancel_inside_fragmented_message():
    async def h(ws):
        ts.send_raw(ws, ts.raw_frame(ts.OP_TEXT, b"AAA", fin=False))
        await asyncio.sleep(0.3)
        ts.send_raw(ws, ts.raw_frame(ts.OP_CONT, b"BBB", fin=False))
        await asyncio.sleep(0.3)
        ts.send_raw(ws, ts.raw_frame(ts.OP_CONT, b"CCC", fin=True))
        await ws.send("next")
        await asyncio.sleep(0.2)
        await ws.close()

    s, port = await ts.start(h)
    out = []
    async with connect(f"ws://127.0.0.1:{port}/", compression=None, ping_interval=None, proxy=None) as ws:
        for _ in range(3):
            try:
                async with asyncio.timeout(0.2):
                    out.append(await ws.recv())
            except TimeoutError:
                out.append("<cancelled>")
        try:
            while True:
                out.append(await ws.recv())
        except ConnectionClosed:
            pass
    s.close()
    return out


async def cancel_close_leaves_half_open():
    async def h(ws):
        ts.stop_answering_pings(ws)
        # swallow the client's Close frame: never reply, never close TCP
        ws.protocol.recv_frame_orig = ws.protocol.recv_frame
        await asyncio.sleep(30)

    # use a raw server that never completes the close handshake
    import base64, hashlib, socket, threading
    ready, box = threading.Event(), []

    def raw():
        srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1); box.append(srv.getsockname()[1]); ready.set()
        conn, _ = srv.accept(); data = b""
        while b"\r\n\r\n" not in data:
            data += conn.recv(4096)
        key = [l.split(b":", 1)[1].strip() for l in data.split(b"\r\n") if l.lower().startswith(b"sec-websocket-key")][0]
        acc = base64.b64encode(hashlib.sha1(key + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest())
        conn.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + acc + b"\r\n\r\n")
        conn.settimeout(8)
        try:
            while conn.recv(4096):
                pass
            box.append("peer-saw-eof")
        except Exception as e:  # noqa: BLE001
            box.append(f"peer-timeout-{type(e).__name__}")
        conn.close(); srv.close()

    th = threading.Thread(target=raw, daemon=True); th.start(); ready.wait()
    ws = await connect(f"ws://127.0.0.1:{box[0]}/", compression=None, ping_interval=None, proxy=None, close_timeout=3.0)
    out = {}
    t0 = time.monotonic()
    task = asyncio.create_task(ws.close())
    await asyncio.sleep(0.3)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        out["close_task"] = "cancelled"
    out["state_after_cancel"] = ws.state.name
    out["transport_closing_after_cancel"] = ws.transport.is_closing()
    await asyncio.sleep(4.0)   # longer than close_timeout (3 s): does anything abort the transport by itself?
    out["state_4s_after_cancel"] = ws.state.name
    out["transport_closing_4s_after_cancel"] = ws.transport.is_closing()
    out["peer_saw"] = box[1] if len(box) > 1 else "peer still waiting"
    ws.transport.abort()
    await asyncio.wait_for(ws.wait_closed(), 2)
    out["after_manual_abort_state"] = ws.state.name
    return out


async def uncancelled_close_with_unresponsive_peer():
    import base64, hashlib, socket, threading
    ready, box = threading.Event(), []

    def raw():
        srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1); box.append(srv.getsockname()[1]); ready.set()
        conn, _ = srv.accept(); data = b""
        while b"\r\n\r\n" not in data:
            data += conn.recv(4096)
        key = [l.split(b":", 1)[1].strip() for l in data.split(b"\r\n") if l.lower().startswith(b"sec-websocket-key")][0]
        acc = base64.b64encode(hashlib.sha1(key + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest())
        conn.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + acc + b"\r\n\r\n")
        time.sleep(6); conn.close(); srv.close()

    threading.Thread(target=raw, daemon=True).start(); ready.wait()
    ws = await connect(f"ws://127.0.0.1:{box[0]}/", compression=None, ping_interval=None, proxy=None, close_timeout=1.5)
    t0 = time.monotonic()
    await ws.close()
    return {"close_returned_after_s": round(time.monotonic() - t0, 3), "state": ws.state.name, "close_code": ws.close_code,
            "recv_exc": repr(ws.recv_exc)}


async def cancel_connect_stages():
    # server delays the handshake 5 s; cancel the client connect task after 0.5 s; does the server see the TCP connection go away?
    seen = {}

    async def h(ws):
        seen["handler_entered"] = True

    def pr(connection, request):
        seen["request_seen_at"] = time.monotonic()
        return None

    async def slow_pr(connection, request):
        seen["request_seen"] = True
        try:
            await asyncio.sleep(5)
        except asyncio.CancelledError:
            seen["server_side_handshake_cancelled_at_s"] = round(time.monotonic() - t0, 2)
            raise
        return None

    s, port = await ts.start(h, process_request=slow_pr)
    t0 = time.monotonic()
    async def go():
        return await connect(f"ws://127.0.0.1:{port}/", compression=None, ping_interval=None, proxy=None, open_timeout=None)

    task = asyncio.create_task(go())
    await asyncio.sleep(0.5)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        seen["client_connect"] = "cancelled"
    await asyncio.sleep(0.5)
    s.close()
    return seen


async def main():
    out = {"loop": type(asyncio.get_running_loop()).__name__}
    out["recv_under_cancellation"] = await recv_under_cancellation()
    out["cancel_inside_fragmented_message"] = await cancel_inside_fragmented_message()
    out["cancel_close_leaves_half_open"] = await cancel_close_leaves_half_open()
    out["close_with_unresponsive_peer"] = await uncancelled_close_with_unresponsive_peer()
    out["cancel_connect_during_handshake"] = await cancel_connect_stages()
    print(json.dumps(out, indent=1))


common.run(main, sys.argv[1])
