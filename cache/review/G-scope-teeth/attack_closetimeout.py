import asyncio, sys, time
sys.argv = ["x", "none"]
from tests.contract.stream.loopback_kit import LOOPBACK_DEADLINES, run, settings_for
from tests.contract.stream.scripted_server import OP_CLOSE, raw_frame
from trader.adapters.base.transport.ws_transport import WebSocketStreamTransport
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.stream_seam import StreamDeadlines, StreamFault, StreamRoute, StreamTarget
import threading, socket, base64, hashlib
from tests.contract.stream.scripted_server import WS_GUID

def server(port_box, hold_s):
    ls = socket.socket(); ls.bind(("127.0.0.1", 0)); ls.listen(1); ls.settimeout(8)
    port_box.append(ls.getsockname()[1])
    c, _ = ls.accept(); c.settimeout(hold_s)
    req = b""
    while b"\r\n\r\n" not in req: req += c.recv(4096)
    key = next(l.split(b":",1)[1].strip() for l in req.split(b"\r\n") if l.lower().startswith(b"sec-websocket-key"))
    acc = base64.b64encode(hashlib.sha1(key+WS_GUID).digest())
    c.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: "+acc+b"\r\n\r\n")
    c.sendall(raw_frame(OP_CLOSE, (1000).to_bytes(2, "big")))
    try:
        while c.recv(4096): pass     # keep TCP open until the client goes away or hold_s passes
    except Exception: pass
    c.close(); ls.close()

async def main(close_ms):
    box=[]
    t = threading.Thread(target=server, args=(box, 6), daemon=True); t.start()
    while not box: await asyncio.sleep(0.01)
    origin = f"ws://127.0.0.1:{box[0]}"
    tr = WebSocketStreamTransport(settings_for(origin), ManualClock(1, start_monotonic_ns=NS_PER_S))
    s = await tr.connect(StreamTarget(origin, StreamRoute.PUBLIC), StreamDeadlines(connect_ms=5000, close_ms=close_ms))
    t0=time.perf_counter()
    try:
        await asyncio.wait_for(s.receive(), 9)
    except StreamFault as f:
        print(f"close_ms={close_ms}: fault {f.reason.value} code {f.close_code} after {time.perf_counter()-t0:.2f}s")
    except asyncio.TimeoutError:
        print(f"close_ms={close_ms}: receive still waiting after 9s")
    s.abort(); await tr.aclose(); t.join(10)

run(main(300))
