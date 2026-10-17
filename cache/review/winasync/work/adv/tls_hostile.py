import asyncio, base64, hashlib, socket, ssl, tempfile, threading, time
from pathlib import Path
from adv.common import *

TLS = make_tls(Path(tempfile.mkdtemp(prefix="advtls-")))

def tls_server(mode, ready, port_box, done):
    ctx = TLS.server_context()
    ls = socket.socket(); ls.bind(("127.0.0.1", 0)); ls.listen(1); ls.settimeout(10)
    port_box.append(ls.getsockname()[1]); ready.set()
    try:
        conn, _ = ls.accept()
    except TimeoutError:
        done.set(); return
    try:
        if mode == "garbage-after-accept":
            conn.settimeout(3); conn.recv(100); conn.sendall(b"\x15\x03\x03\x00\x02\x02\x28")  # fake alert record header-ish
            time.sleep(0.2); conn.close(); return
        s = ctx.wrap_socket(conn, server_side=True)
        s.settimeout(5)
        req = b""
        while b"\r\n\r\n" not in req:
            req += s.recv(4096)
        key = next(l.split(b":", 1)[1].strip() for l in req.split(b"\r\n") if l.lower().startswith(b"sec-websocket-key"))
        acc = base64.b64encode(hashlib.sha1(key + WS_GUID).digest())
        s.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + acc + b"\r\n\r\n")
        if mode == "abrupt-no-close-notify":
            s.sendall(raw_frame(OP_TEXT, b"one"))
            time.sleep(0.1)
            raw = socket.socket(fileno=s.detach())   # close the raw socket without close_notify
            raw.close()
            return
        if mode == "close-notify-only":
            s.sendall(raw_frame(OP_TEXT, b"one")); time.sleep(0.1)
            s = s.unwrap(); s.close(); return
        if mode == "rst-after-frame":
            s.sendall(raw_frame(OP_TEXT, b"one")); time.sleep(0.1)
            raw = socket.socket(fileno=s.detach()); rst_close(raw); raw.close(); return
    except Exception as e:  # noqa: BLE001
        print("   server err", mode, repr(e)[:120])
    finally:
        done.set(); ls.close()

async def case(mode):
    ready, done, box = threading.Event(), threading.Event(), []
    t = threading.Thread(target=tls_server, args=(mode, ready, box, done), daemon=True); t.start(); ready.wait(5)
    origin = f"wss://127.0.0.1:{box[0]}"
    clock = ManualClock(1_791_619_681_137_000_000, start_monotonic_ns=5_000_000_000)
    transport = WebSocketStreamTransport(settings_for(origin, trust_anchor_file=TLS.ca_file), clock)
    out = {}
    try:
        session = await transport.connect(StreamTarget(origin, StreamRoute.PUBLIC), StreamDeadlines(connect_ms=3000, close_ms=500))
        try:
            async with asyncio.timeout(4):
                f = await session.receive()
            out["first"] = f.text
            async with asyncio.timeout(4):
                await session.receive()
            out["second"] = "frame?!"
        except StreamFault as exc:
            out["fault"] = f"{exc.fault_class.name}/{exc.reason.name}/code={exc.close_code}"
        except TimeoutError:
            out["fault"] = "TIMEOUT(waiting)"
    except StreamFault as exc:
        out["connect_fault"] = f"{exc.phase.name}/{exc.fault_class.name}/{exc.reason.name}"
    except BaseException as exc:  # noqa: BLE001
        out["LEAKED"] = f"{type(exc).__module__}.{type(exc).__name__}: {str(exc)[:80]}"
    await transport.aclose()
    done.wait(5); t.join(5)
    return out

for mode in ("garbage-after-accept", "abrupt-no-close-notify", "close-notify-only", "rst-after-frame"):
    o = run_isolated(lambda: case(mode), name=mode)
    print(mode, o.get("result"), {x: o[x] for x in ("exc", "warnings", "unraisables", "tasks_left") if o.get(x)})
