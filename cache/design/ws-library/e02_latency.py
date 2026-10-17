"""Latency added per frame on loopback: send -> data_received (stamp at socket read) -> recv() return."""
import asyncio, collections, json, sys, time
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from websockets.asyncio.client import ClientConnection, connect
from websockets.asyncio.server import serve
from websockets.frames import Frame, TEXT, BINARY, CONT

N = int(sys.argv[3]) if len(sys.argv) > 3 else 3000
PAYLOAD = "x" * 250


class Stamped(ClientConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.stamps = collections.deque()
        self._rx = 0
    def data_received(self, data):
        self._rx = time.monotonic_ns()
        super().data_received(data)
    def process_event(self, event):
        super().process_event(event)
        if isinstance(event, Frame) and event.opcode in (TEXT, BINARY, CONT) and event.fin:
            self.stamps.append(self._rx)


async def scenario(tls: bool, gap_s: float):
    async def handler(ws):
        for i in range(N):
            await ws.send(json.dumps({"i": i, "t": time.monotonic_ns(), "p": PAYLOAD}))
            if gap_s:
                await asyncio.sleep(gap_s)
        await ws.close()
    kw = {"ssl": common.server_ctx()} if tls else {}
    async with serve(handler, "127.0.0.1", 0, compression=None, ping_interval=None, **kw) as server:
        port = server.sockets[0].getsockname()[1]
        ckw = {"ssl": common.client_ctx(), "server_hostname": "localhost"} if tls else {}
        uri = f"{'wss' if tls else 'ws'}://127.0.0.1:{port}/"
        sent_to_dr, dr_to_recv, sent_to_recv = [], [], []
        async with connect(uri, create_connection=Stamped, compression=None, ping_interval=None, proxy=None, **ckw) as ws:
            while True:
                try:
                    msg = await ws.recv(decode=False)
                except Exception:
                    break
                t_recv = time.monotonic_ns()
                t_dr = ws.stamps.popleft()
                t_sent = json.loads(msg)["t"]
                sent_to_dr.append(t_dr - t_sent); dr_to_recv.append(t_recv - t_dr); sent_to_recv.append(t_recv - t_sent)
        return sent_to_dr, dr_to_recv, sent_to_recv


async def main():
    loopname = type(asyncio.get_running_loop()).__name__
    tls = sys.argv[2] == "tls"; gap = float(sys.argv[4]) if len(sys.argv) > 4 else 0.002
    a, b, c = await scenario(tls, gap)
    print(json.dumps({"loop": loopname, "tls": tls, "gap_s": gap, "n": len(a),
                      "send_to_data_received_us": common.summ_us(a),
                      "data_received_to_recv_return_us": common.summ_us(b),
                      "send_to_recv_return_us": common.summ_us(c)}))

common.run(main, sys.argv[1])
