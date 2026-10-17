"""Scratch public-stream probe for the design investigation.

Rules enforced in code: only wss://fstream.binance.com or wss://dstream.binance.com; no /private path;
text frames sent ONLY if JSON with method in {SUBSCRIBE, UNSUBSCRIBE, LIST_SUBSCRIPTIONS}; at most 4 control
frames per second; one connection at a time; hard cap 90 s per connection. Records every received frame
with host receive times to a JSONL file.
"""
import asyncio, json, sys, time, pathlib, collections
from websockets.asyncio.client import connect
from websockets import exceptions as ex

HOSTS = {"fstream.binance.com", "dstream.binance.com"}
ALLOWED = {"SUBSCRIBE", "UNSUBSCRIBE", "LIST_SUBSCRIPTIONS"}
OUT = pathlib.Path(__file__).parent
LEDGER = OUT / "ws_ledger.jsonl"

class Probe:
    def __init__(self, url, label, duration=30, compression="deflate"):
        host = url.split("/")[2]
        assert url.startswith("wss://") and host in HOSTS, url
        assert "/private" not in url and "listenKey" not in url, url
        self.url, self.label, self.duration, self.compression = url, label, min(duration, 85), compression
        self.frames = []          # (mono_ns, wall_ns, text)
        self.sent = []
        self.last_send = 0.0
        self.info = {}

    async def control(self, ws, method, params=None, id_=1):
        assert method in ALLOWED, method
        msg = {"method": method, "id": id_}
        if params is not None: msg["params"] = params
        wait = 0.26 - (time.monotonic() - self.last_send)
        if wait > 0: await asyncio.sleep(wait)
        self.last_send = time.monotonic()
        await ws.send(json.dumps(msg, ensure_ascii=False))
        self.sent.append(msg)

    async def run(self, script):
        t0 = time.monotonic()
        try:
            ws = await connect(self.url, proxy=None, compression=self.compression, ping_interval=None,
                               open_timeout=10, close_timeout=3, max_size=4 * 2**20, user_agent_header="trader-desktop-design-probe")
        except Exception as e:  # noqa
            self.info["connect_error"] = f"{type(e).__name__}: {str(e)[:200]}"
            if hasattr(e, "response"):
                r = e.response
                self.info["http_status"] = r.status_code
                self.info["http_headers"] = dict(r.headers.items())
                self.info["http_body"] = (r.body or b"")[:300].decode("utf-8", "replace")
            self._finish(t0); return
        self.info["connected_ms"] = round((time.monotonic() - t0) * 1000)
        self.info["status"] = ws.response.status_code
        self.info["response_headers"] = {k: v for k, v in ws.response.headers.items()}
        self.info["extensions"] = [type(e).__name__ for e in ws.protocol.extensions]
        self.info["subprotocol"] = ws.subprotocol
        self.info["remote"] = str(ws.remote_address)
        reader = asyncio.create_task(self._read(ws))
        try:
            await asyncio.wait_for(script(self, ws), timeout=self.duration)
        except asyncio.TimeoutError:
            pass
        except Exception as e:  # noqa
            self.info["script_error"] = f"{type(e).__name__}: {str(e)[:200]}"
        await ws.close()
        reader.cancel()
        try: await reader
        except BaseException: pass
        self.info["close_code"] = ws.close_code
        self.info["close_reason"] = ws.close_reason
        self._finish(t0)

    async def _read(self, ws):
        try:
            async for m in ws:
                self.frames.append((time.monotonic_ns(), time.time_ns(), m if isinstance(m, str) else "<binary %d>" % len(m)))
        except ex.ConnectionClosed as e:
            self.info["read_ended"] = f"{type(e).__name__} rcvd={e.rcvd and (e.rcvd.code, e.rcvd.reason)}"

    def _finish(self, t0):
        self.info["elapsed_s"] = round(time.monotonic() - t0, 1)
        self.info["frames"] = len(self.frames)
        self.info["bytes"] = sum(len(f[2]) for f in self.frames)
        (OUT / f"ws_{self.label}.jsonl").write_text(
            "\n".join(json.dumps({"mono_ns": a, "wall_ns": b, "text": c}, ensure_ascii=False) for a, b, c in self.frames), encoding="utf-8")
        rec = {"label": self.label, "url": self.url, "sent": self.sent, **self.info}
        with LEDGER.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(json.dumps(rec, ensure_ascii=False, indent=1))

def summarize(p):
    kinds = collections.Counter()
    for _, _, t in p.frames:
        try:
            o = json.loads(t)
        except Exception:
            kinds["<non-json>"] += 1; continue
        d = o.get("data", o) if isinstance(o, dict) else o
        if isinstance(d, dict):
            kinds[d.get("e") or ("result" if "result" in d else "error" if "code" in d else "?")] += 1
        elif isinstance(d, list):
            kinds["array:" + str((d[0].get("e") if d and isinstance(d[0], dict) else "?"))] += 1
    return kinds
