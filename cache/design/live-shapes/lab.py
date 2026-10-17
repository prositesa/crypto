"""Live-shapes lab: read-only public Binance futures experiments (collector side).

Run (isolated mode, UTF-8):
  PYTHONUTF8=1 C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -I lab.py <command> [args]

Commands:
  info                 GET exchangeInfo (fapi, dapi) + fapi bookTicker; writes out/symbols-*.json
  offset <tag> <n>     estimate exchange clock offset with n GET /fapi/v1/time calls (+ dapi if tag has 'dapi')
  ws <experiment>      run one WebSocket experiment (c1..c8), writes captures/<exp>.log + out/<exp>-meta.json

Safety: GET only for REST (host allow-list fapi/dapi), hard budget of 60 REST requests counted in
captures/rest-log.jsonl, WebSocket control frames limited to SUBSCRIBE / UNSUBSCRIBE / LIST_SUBSCRIPTIONS
(at most 5 per second), never /private, never a listenKey.
"""
from __future__ import annotations

import asyncio
import http.client
import json
import socket
import sys
import time
from pathlib import Path

ROOT = Path(r"C:/Users/NSDAA/CRYPTO/.cache/design/live-shapes")
CAPS = ROOT / "captures"
OUT = ROOT / "out"
REST_LOG = CAPS / "rest-log.jsonl"
REST_BUDGET = 60
ALLOWED_HOSTS = {"fapi.binance.com", "dapi.binance.com"}
WS_HOSTS = {"fstream.binance.com", "dstream.binance.com"}
ALLOWED_METHODS = {"SUBSCRIBE", "UNSUBSCRIBE", "LIST_SUBSCRIPTIONS"}
UA = "ai-trader-research-livelab/1.0"


def now_ms() -> float:
    return time.time_ns() / 1e6


def rest_count() -> int:
    if not REST_LOG.exists():
        return 0
    return sum(1 for _ in REST_LOG.open("r", encoding="utf-8"))


class Rest:
    """GET-only persistent HTTPS connection with a hard request budget and an audit log."""

    def __init__(self, host: str) -> None:
        if host not in ALLOWED_HOSTS:
            raise ValueError(host)
        self.host = host
        self.conn: http.client.HTTPSConnection | None = None

    def get(self, path: str, tag: str = ""):
        if rest_count() >= REST_BUDGET:
            raise RuntimeError("REST budget exhausted")
        if (CAPS / f"STOP-{self.host}").exists():
            raise RuntimeError("host stopped after 418/429")
        if self.conn is None:
            self.conn = http.client.HTTPSConnection(self.host, timeout=20)
        t_send = time.time_ns()
        p0 = time.perf_counter()
        try:
            self.conn.request("GET", path, headers={"User-Agent": UA, "Accept": "application/json"})
            resp = self.conn.getresponse()
            body = resp.read()
        except Exception as exc:  # stale keep-alive etc.
            self._log(tag, path, t_send, time.time_ns(), -1, 0, None, repr(exc))
            self.conn = None
            raise
        t_recv = time.time_ns()
        rtt = (time.perf_counter() - p0) * 1e3
        weight = resp.getheader("x-mbx-used-weight-1m")
        self._log(tag, path, t_send, t_recv, resp.status, len(body), weight, None, rtt)
        if resp.status in (418, 429):
            (CAPS / f"STOP-{self.host}").write_text(str(resp.status))
            raise RuntimeError(f"HTTP {resp.status} from {self.host}: stop")
        return resp.status, body, t_send, t_recv, rtt, dict(resp.getheaders())

    def _log(self, tag, path, t_send, t_recv, status, nbytes, weight, err, rtt=None):
        rec = dict(tag=tag, host=self.host, path=path, t_send_ns=t_send, t_recv_ns=t_recv,
                   status=status, bytes=nbytes, used_weight_1m=weight, rtt_ms=rtt, err=err)
        with REST_LOG.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")


def estimate_offset(rest: Rest, path: str, n: int, tag: str) -> dict:
    """Sound offset method. offset = server - local, in ms.
    For each call: offset in [serverTime - t_recv, serverTime + 1 - t_send]; intersect; centre."""
    samples = []
    for i in range(n):
        status, body, t_send, t_recv, rtt, _ = rest.get(path, tag=f"time:{tag}")
        s = json.loads(body)["serverTime"]
        ts, tr = t_send / 1e6, t_recv / 1e6
        samples.append(dict(i=i, server=s, t_send=ts, t_recv=tr, rtt_ms=rtt,
                            lo=s - tr, hi=s + 1 - ts))
        time.sleep(0.25)
    lo = max(x["lo"] for x in samples)
    hi = min(x["hi"] for x in samples)
    consistent = lo <= hi
    res = dict(tag=tag, path=path, n=n, lo=lo, hi=hi, consistent=consistent,
               centre=(lo + hi) / 2, width=hi - lo,
               rtt_min=min(x["rtt_ms"] for x in samples),
               rtt_median=sorted(x["rtt_ms"] for x in samples)[len(samples) // 2],
               rtt_max=max(x["rtt_ms"] for x in samples),
               t_mid_local_ms=sum(x["t_recv"] for x in samples) / len(samples),
               samples=samples)
    if not consistent:
        # drift or odd sample: fall back to the interval that overlaps most samples
        pts = sorted({x["lo"] for x in samples} | {x["hi"] for x in samples})
        best, best_c = None, -1
        for a, b in zip(pts, pts[1:]):
            m = (a + b) / 2
            c = sum(1 for x in samples if x["lo"] <= m <= x["hi"])
            if c > best_c:
                best, best_c = (a, b), c
        res["fallback"] = dict(interval=best, overlap_count=best_c, centre=(best[0] + best[1]) / 2)
    return res


def cmd_offset(tag: str, n: int) -> None:
    CAPS.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    r = Rest("fapi.binance.com")
    res = estimate_offset(r, "/fapi/v1/time", n, tag)
    if "dapi" in tag:
        rd = Rest("dapi.binance.com")
        res["dapi"] = estimate_offset(rd, "/dapi/v1/time", 4, tag + "-dapi")
    (OUT / f"offset-{tag}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    short = {k: v for k, v in res.items() if k not in ("samples", "dapi")}
    print(json.dumps(short, indent=1))
    if "dapi" in res:
        print("dapi:", json.dumps({k: v for k, v in res["dapi"].items() if k != "samples"}, indent=1))


def cmd_info() -> None:
    CAPS.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    keep = ("symbol", "pair", "contractType", "status", "deliveryDate", "onboardDate", "quoteAsset",
            "baseAsset", "marginAsset", "underlyingType", "underlyingSubType", "contractSize",
            "contractStatus", "pricePrecision", "quantityPrecision", "equalQtyPrecision")
    rf = Rest("fapi.binance.com")
    st, body, *_ = rf.get("/fapi/v1/exchangeInfo", tag="info")
    d = json.loads(body)
    (OUT / "symbols-fapi.json").write_text(json.dumps(
        [{k: s.get(k) for k in keep} for s in d["symbols"]], indent=0))
    print("fapi symbols", len(d["symbols"]), "top-level keys", list(d.keys()))
    rd = Rest("dapi.binance.com")
    st, body, *_ = rd.get("/dapi/v1/exchangeInfo", tag="info")
    d2 = json.loads(body)
    (OUT / "symbols-dapi.json").write_text(json.dumps(
        [{k: s.get(k) for k in keep} for s in d2["symbols"]], indent=0))
    print("dapi symbols", len(d2["symbols"]), "top-level keys", list(d2.keys()))
    st, body, t_send, t_recv, rtt, hdr = rf.get("/fapi/v1/ticker/bookTicker", tag="info")
    (OUT / "rest-bookTicker-fapi.json").write_text(body.decode("utf-8"), encoding="utf-8")
    (OUT / "rest-bookTicker-fapi.meta.json").write_text(json.dumps(
        dict(t_send_ns=t_send, t_recv_ns=t_recv, rtt_ms=rtt, headers=hdr)), encoding="utf-8")
    print("bookTicker rows", len(json.loads(body)), "bytes", len(body), "weight hdr", hdr.get("x-mbx-used-weight-1m"))


# --------------------------------------------------------------------------------------
# WebSocket side
# --------------------------------------------------------------------------------------
import websockets  # noqa: E402
from websockets.asyncio.client import connect  # noqa: E402
from websockets.exceptions import ConnectionClosed  # noqa: E402

MAX_CONN_SECONDS = 86.0  # hard cap; the budget is 90 s per connection

from websockets.asyncio.client import ClientConnection  # noqa: E402


class CountingConn(ClientConnection):
    """Counts bytes that arrive from the TLS layer (WebSocket frame bytes, compressed if permessage-deflate)."""
    raw_bytes = 0

    def data_received(self, data):
        self.raw_bytes += len(data)
        super().data_received(data)


class Session:
    close_timeout = 2.0

    def __init__(self, name: str, url: str, compression: str | None = None) -> None:
        host = url.split("/")[2]
        if host not in WS_HOSTS or "/private" in url or "listenKey" in url:
            raise ValueError(url)
        self.name, self.url, self.compression = name, url, compression
        self.cap = (CAPS / f"{name}.log").open("w", encoding="utf-8", newline="\n")
        self.meta: dict = dict(name=name, url=url, compression_offered=compression, marks=[])
        self.ws = None
        self.t_open_mono = 0.0
        self.last_send = 0.0
        self.waiters: dict = {}
        self.n_msgs = 0
        self.n_bytes = 0
        self.n_data_msgs = 0
        self.first_data_mono: float | None = None
        self.close_info: dict | None = None
        self.reader_task: asyncio.Task | None = None
        self.pings: list = []
        self.sent_methods: list = []

    # -- capture helpers
    def mark(self, kind: str, **kw) -> None:
        t = time.time_ns()
        if self.ws is not None and hasattr(self.ws, "raw_bytes"):
            kw["raw_bytes"] = self.ws.raw_bytes
            kw["payload_bytes"] = self.n_bytes
        self.cap.write(f"#\t{t}\t{json.dumps(dict(k=kind, **kw))}\n")

    def since_open(self) -> float:
        return time.perf_counter() - self.t_open_mono

    async def open(self) -> None:
        t0 = time.perf_counter()
        wall0 = time.time_ns()
        self.mark("connect_start")
        self.ws = await connect(self.url, compression=self.compression, max_size=None, max_queue=None,
                                ping_interval=None, proxy=None, open_timeout=15,
                                close_timeout=self.close_timeout, user_agent_header=UA,
                                create_connection=CountingConn)
        self.t_open_mono = time.perf_counter()
        self.meta["connect_ms"] = (self.t_open_mono - t0) * 1e3
        self.meta["connect_wall_start_ns"] = wall0
        try:
            hdrs = {k: v for k, v in self.ws.response.headers.raw_items()} if hasattr(self.ws.response.headers, "raw_items") else dict(self.ws.response.headers.items())
        except Exception:
            hdrs = dict(self.ws.response.headers.items())
        self.meta["response_status"] = self.ws.response.status_code
        self.meta["response_headers"] = hdrs
        self.meta["remote"] = str(self.ws.remote_address)
        self.meta["extensions_negotiated"] = [str(e) for e in getattr(self.ws.protocol, "extensions", [])]
        self.mark("open", connect_ms=self.meta["connect_ms"])
        self.reader_task = asyncio.create_task(self._reader())

    async def _reader(self) -> None:
        try:
            async for msg in self.ws:
                t = time.time_ns()
                if isinstance(msg, bytes):
                    self.cap.write(f"#\t{t}\t{json.dumps(dict(k='binary', n=len(msg)))}\n")
                    continue
                n = len(msg.encode("utf-8")) if not msg.isascii() else len(msg)
                self.n_msgs += 1
                self.n_bytes += n
                if "\n" in msg or "\t" in msg:
                    msg = msg.replace("\n", " ").replace("\t", " ")
                if self.capture_raw:
                    self.cap.write(f"{t}\t{msg}\n")
                head = msg[:12]
                is_ctl = head.startswith('{"result"') or head.startswith('{"id"') or head.startswith('{"code"') or head.startswith('{"error"')
                if is_ctl:
                    try:
                        obj = json.loads(msg)
                    except Exception:
                        obj = None
                    if self.capture_raw is False:
                        self.cap.write(f"{t}\t{msg[:4000]}\n")
                    if isinstance(obj, dict) and "id" in obj and obj["id"] in self.waiters:
                        fut = self.waiters.pop(obj["id"])
                        if not fut.done():
                            fut.set_result((obj, t))
                else:
                    self.n_data_msgs += 1
                    if self.first_data_mono is None:
                        self.first_data_mono = time.perf_counter()
                        self.meta["first_data_after_open_ms"] = (self.first_data_mono - self.t_open_mono) * 1e3
                    self.last_data_t = t
        except ConnectionClosed as exc:
            self.close_info = dict(code=getattr(exc.rcvd, "code", None), reason=getattr(exc.rcvd, "reason", None),
                                   sent=getattr(exc.sent, "code", None), exc=type(exc).__name__,
                                   at_s=self.since_open())
            self.mark("closed", **self.close_info)
        except Exception as exc:  # pragma: no cover
            self.close_info = dict(exc=repr(exc), at_s=self.since_open())
            self.mark("reader_error", err=repr(exc))
        if self.close_info is None and getattr(self.ws, "close_code", None) is not None:
            self.close_info = dict(code=self.ws.close_code, reason=self.ws.close_reason, exc="normal-iteration-end",
                                   at_s=self.since_open())
            self.mark("closed", **self.close_info)
        for fut in list(self.waiters.values()):
            if not fut.done():
                fut.set_result((None, None))

    capture_raw = True

    async def send(self, obj: dict, wait: float | None = 3.0):
        """Send one control frame (SUBSCRIBE / UNSUBSCRIBE / LIST_SUBSCRIPTIONS only), <= 4 per second."""
        if obj.get("method") not in ALLOWED_METHODS:
            raise ValueError("forbidden frame")
        if set(obj) - {"method", "params", "id"}:
            raise ValueError("unexpected keys")
        gap = time.perf_counter() - self.last_send
        if gap < 0.26:
            await asyncio.sleep(0.26 - gap)
        fut = None
        if wait is not None and "id" in obj:
            fut = asyncio.get_running_loop().create_future()
            self.waiters[obj["id"]] = fut
        self.last_send = time.perf_counter()
        txt = json.dumps(obj, separators=(",", ":"))
        self.mark("send", frame=txt if len(txt) < 600 else txt[:600] + "...", n_params=len(obj.get("params", [])))
        self.sent_methods.append(obj["method"])
        t_send = time.perf_counter()
        await self.ws.send(txt)
        if fut is None:
            return None, None
        try:
            obj_r, t_r = await asyncio.wait_for(fut, wait)
        except asyncio.TimeoutError:
            self.waiters.pop(obj["id"], None)
            self.mark("response_timeout", id=obj["id"])
            return "TIMEOUT", None
        ack_ms = (time.perf_counter() - t_send) * 1e3
        self.mark("ack", id=obj["id"], ack_ms=ack_ms)
        return obj_r, ack_ms

    async def ping(self) -> float | None:
        try:
            lat = await asyncio.wait_for(await self.ws.ping(), 10)
        except Exception as exc:
            self.mark("ping_fail", err=repr(exc))
            return None
        self.pings.append(lat * 1e3)
        self.mark("ping", rtt_ms=lat * 1e3)
        return lat * 1e3

    async def sleep_until(self, t_s: float) -> None:
        """Sleep until t_s seconds after open, never beyond the hard cap, stop early if closed."""
        t_s = min(t_s, MAX_CONN_SECONDS)
        while self.since_open() < t_s:
            if self.reader_task.done():
                return
            await asyncio.sleep(min(0.05, max(0.0, t_s - self.since_open())))

    async def finish(self) -> None:
        self.mark("closing", at_s=self.since_open())
        t_c = time.perf_counter()
        try:
            await asyncio.wait_for(self.ws.close(), 20)
        except Exception:
            pass
        self.meta["close_handshake_ms"] = (time.perf_counter() - t_c) * 1e3
        if self.reader_task:
            try:
                await asyncio.wait_for(self.reader_task, 5)
            except Exception:
                pass
        self.meta.update(dict(n_msgs=self.n_msgs, n_bytes=self.n_bytes, n_data_msgs=self.n_data_msgs,
                              raw_bytes=getattr(self.ws, "raw_bytes", None),
                              duration_s=self.since_open(), close_info=self.close_info,
                              pings_ms=self.pings, sent_methods=self.sent_methods))
        self.cap.close()
        (OUT / f"{self.name}-meta.json").write_text(json.dumps(self.meta, indent=1, default=str), encoding="utf-8")
        print(json.dumps({k: v for k, v in self.meta.items() if k not in ("response_headers", "marks")}, default=str, indent=1))
        print("response headers:", json.dumps(self.meta.get("response_headers"), default=str))


def load_symbols():
    fapi = json.loads((OUT / "symbols-fapi.json").read_text(encoding="utf-8"))
    return fapi


async def snapshots(sess: Session, items, delay_first: float = 4.0) -> None:
    """Official procedure step: after buffering started, GET depth limit=1000 once per item (blocking REST in a thread)."""
    await sess.sleep_until(delay_first)
    loop = asyncio.get_running_loop()
    rests: dict = {}
    for host, path, label in items:
        r = rests.setdefault(host, Rest(host))
        sess.mark("snap_start", label=label, path=path)
        status, body, t_send, t_recv, rtt, hdr = await loop.run_in_executor(None, r.get, path, f"snap:{sess.name}:{label}")
        (CAPS / f"{sess.name}-snap-{label}.json").write_bytes(body)
        sess.mark("snap_done", label=label, status=status, t_send_ns=t_send, t_recv_ns=t_recv, rtt_ms=rtt,
                  bytes=len(body), weight=hdr.get("x-mbx-used-weight-1m"))
        await asyncio.sleep(0.3)


async def ping_at(sess: Session, times) -> None:
    for t in times:
        await sess.sleep_until(t)
        if sess.reader_task.done() or sess.since_open() >= MAX_CONN_SECONDS - 1:
            return
        await sess.ping()


SYM_FUT = ["btcusdt", "nvdausdt", "xauusdt", "naverusdt", "btcusdt_261225", "anthropicusdt"]


async def exp_c1() -> None:
    """/market combined, streams in URL: per-symbol aggTrade, markPrice@1s, kline_1m, forceOrder + extras."""
    streams = []
    for s in SYM_FUT:
        streams += [f"{s}@aggTrade", f"{s}@markPrice@1s", f"{s}@kline_1m", f"{s}@forceOrder"]
    streams += ["btcusdt@markPrice", "!forceOrder@arr", "tradingSession", "!contractInfo"]
    url = "wss://fstream.binance.com/market/stream?streams=" + "/".join(streams)
    s = Session("c1", url)
    s.meta["streams"] = streams
    await s.open()
    pt = asyncio.create_task(ping_at(s, [15, 45]))
    await s.sleep_until(80)
    await pt
    await s.finish()


async def exp_c2() -> None:
    """/public combined, SUBSCRIBE after connect: bookTicker + depth@100ms; official snapshot + buffer on real books."""
    streams = [f"{x}@bookTicker" for x in ("btcusdt", "nvdausdt", "xauusdt", "naverusdt", "btcusdt_261225")]
    streams += [f"{x}@depth@100ms" for x in ("btcusdt", "nvdausdt", "naverusdt", "btcusdt_261225")]
    s = Session("c2", "wss://fstream.binance.com/public/stream")
    s.meta["streams"] = streams
    await s.open()
    t_sub = time.perf_counter()
    resp, ack = await s.send(dict(method="SUBSCRIBE", params=streams, id=1))
    s.meta["subscribe_ack"] = resp
    s.meta["subscribe_ack_ms"] = ack
    t_wait = time.perf_counter()
    while s.first_data_mono is None and time.perf_counter() - t_wait < 10:
        await asyncio.sleep(0.005)
    s.meta["first_data_after_subscribe_send_ms"] = ((s.first_data_mono or time.perf_counter()) - t_sub) * 1e3
    items = [("fapi.binance.com", f"/fapi/v1/depth?symbol={x.upper()}&limit=1000", x.upper())
             for x in ("btcusdt", "nvdausdt", "btcusdt_261225", "naverusdt")]
    st = asyncio.create_task(snapshots(s, items, 4.0))
    pt = asyncio.create_task(ping_at(s, [15, 45]))
    await s.sleep_until(80)
    await st
    await pt
    await s.finish()


async def exp_c3() -> None:
    """dstream combined (documented unrouted form), streams in URL: BTCUSD_PERP six stream types + snapshot."""
    streams = [f"btcusd_perp@{x}" for x in ("bookTicker", "aggTrade", "markPrice@1s", "kline_1m", "depth@100ms", "forceOrder")]
    streams += ["!forceOrder@arr"]
    url = "wss://dstream.binance.com/stream?streams=" + "/".join(streams)
    s = Session("c3", url)
    s.meta["streams"] = streams
    await s.open()
    items = [("dapi.binance.com", "/dapi/v1/depth?symbol=BTCUSD_PERP&limit=1000", "BTCUSD_PERP")]
    st = asyncio.create_task(snapshots(s, items, 4.0))
    pt = asyncio.create_task(ping_at(s, [15, 45]))
    await s.sleep_until(80)
    await st
    await pt
    await s.finish()


async def exp_c4() -> None:
    """/public raw (/ws) mode: !bookTicker 30 s, UNSUBSCRIBE, then control-frame edge cases on /public."""
    s = Session("c4", "wss://fstream.binance.com/public/ws", compression="deflate")
    await s.open()
    res = {}
    t0 = time.perf_counter()
    r, a = await s.send(dict(method="SUBSCRIBE", params=["!bookTicker"], id=1))
    res["sub_bookTicker"] = (r, a)
    t_sub_done = s.since_open()
    s.mark("window_start", name="!bookTicker")
    await s.sleep_until(t_sub_done + 30)
    s.mark("window_end", name="!bookTicker")
    res["unsub"] = await s.send(dict(method="UNSUBSCRIBE", params=["!bookTicker"], id=2))
    await s.sleep_until(s.since_open() + 2)
    for i, (m, p) in enumerate([
        ("SUBSCRIBE", ["btcusdt@bookTicker"]),                     # raw-mode wrapper check
        ("SUBSCRIBE", ["btcusdt@bookTicker"]),                     # duplicate
        ("SUBSCRIBE", ["btcusdt@bogus"]),                          # invalid stream type
        ("SUBSCRIBE", ["BTCUSDT@bookTicker"]),                     # upper case symbol
        ("SUBSCRIBE", ["btcusdt@aggTrade"]),                       # market stream on public route
        ("LIST_SUBSCRIPTIONS", None),
        ("SUBSCRIBE", ["btcusd_perp@bookTicker"]),                 # COIN-M symbol on fstream (cross-host)
        ("SUBSCRIBE", ["btcusd_perp@depth@100ms"]),
        ("LIST_SUBSCRIPTIONS", None),
    ], start=3):
        if s.since_open() > 78 or s.reader_task.done():
            break
        fr = dict(method=m, id=i)
        if p is not None:
            fr["params"] = p
        res[f"e{i}_{m}_{','.join(p) if p else ''}"] = await s.send(fr)
        await s.sleep_until(s.since_open() + 2.5)
    s.meta["results"] = res
    await s.sleep_until(min(s.since_open() + 3, 80))
    await s.finish()


async def exp_c5() -> None:
    """/market combined (no URL streams): !markPrice@arr (3 s) 30 s, !markPrice@arr@1s 30 s, cross-host COIN-M streams."""
    s = Session("c5", "wss://fstream.binance.com/market/stream", compression="deflate")
    await s.open()
    res = {}
    res["sub_arr"] = await s.send(dict(method="SUBSCRIBE", params=["!markPrice@arr"], id=1))
    t = s.since_open()
    s.mark("window_start", name="!markPrice@arr")
    await s.sleep_until(t + 30)
    s.mark("window_end", name="!markPrice@arr")
    res["unsub_arr"] = await s.send(dict(method="UNSUBSCRIBE", params=["!markPrice@arr"], id=2))
    res["sub_arr1s"] = await s.send(dict(method="SUBSCRIBE", params=["!markPrice@arr@1s"], id=3))
    t = s.since_open()
    s.mark("window_start", name="!markPrice@arr@1s")
    await s.sleep_until(t + 30)
    s.mark("window_end", name="!markPrice@arr@1s")
    res["unsub_arr1s"] = await s.send(dict(method="UNSUBSCRIBE", params=["!markPrice@arr@1s"], id=4))
    if s.since_open() < 80:
        res["sub_cm"] = await s.send(dict(method="SUBSCRIBE", params=["btcusd_perp@markPrice@1s", "btcusd_perp@aggTrade", "btcusd_perp@kline_1m"], id=5))
    await s.sleep_until(min(s.since_open() + 4, 84))
    s.meta["results"] = res
    await s.finish()


async def exp_c6() -> None:
    """/market combined: subscription edge cases, then up to 1100 streams on this one connection (stop at first refusal)."""
    fapi = load_symbols()
    trading = [x["symbol"].lower() for x in fapi if x["status"] == "TRADING"]
    s = Session("c6", "wss://fstream.binance.com/market/stream")
    s.capture_raw = False  # control frames only are written in full; data frames are only counted
    await s.open()
    res: dict = {}
    seq = [
        ("list0", dict(method="LIST_SUBSCRIPTIONS", id=1)),
        ("sub_ok", dict(method="SUBSCRIBE", params=["btcusdt@aggTrade"], id=2)),
        ("sub_duplicate", dict(method="SUBSCRIBE", params=["btcusdt@aggTrade"], id=3)),
        ("sub_bogus_type", dict(method="SUBSCRIBE", params=["btcusdt@bogus"], id=4)),
        ("sub_bogus_symbol", dict(method="SUBSCRIBE", params=["nosuchusdt@aggTrade"], id=5)),
        ("sub_uppercase", dict(method="SUBSCRIBE", params=["BTCUSDT@aggTrade"], id=6)),
        ("sub_public_stream_on_market", dict(method="SUBSCRIBE", params=["btcusdt@bookTicker"], id=7)),
        ("sub_mixed_valid_invalid", dict(method="SUBSCRIBE", params=["btcusdt@markPrice@1s", "garbage@@"], id=8)),
        ("list1", dict(method="LIST_SUBSCRIPTIONS", id=9)),
        ("unsub_not_subscribed", dict(method="UNSUBSCRIBE", params=["ethusdt@aggTrade"], id=10)),
        ("sub_string_id", dict(method="SUBSCRIBE", params=["ethusdt@aggTrade"], id="e9d6b4349871b40611412680b3445fac")),
        ("sub_empty_params", dict(method="SUBSCRIBE", params=[], id=12)),
        # AS RUN: this frame made the server close the connection with 1008 "Invalid request" (no error frame),
        # which ended experiment c6 before the limit test; the 1100-stream limit test was then run alone as c7.
        ("sub_param_not_list_item_int", dict(method="SUBSCRIBE", params=[123], id=13)),
        ("list2", dict(method="LIST_SUBSCRIPTIONS", id=14)),
    ]
    for name, fr in seq:
        r, ack = await s.send(fr, wait=3.0)
        if isinstance(r, dict) and isinstance(r.get("result"), list) and len(r["result"]) > 30:
            r = dict(r, result=f"<list of {len(r['result'])}>")
        res[name] = dict(frame=fr, resp=r, ack_ms=ack)
        if s.reader_task.done():
            break
    # unsubscribe what is left so the limit test starts from zero
    left = ["btcusdt@aggTrade", "btcusdt@markPrice@1s", "ethusdt@aggTrade"]
    res["unsub_all_left"] = await s.send(dict(method="UNSUBSCRIBE", params=left, id=20))
    r, _ = await s.send(dict(method="LIST_SUBSCRIPTIONS", id=21))
    res["list_after_unsub"] = r
    # limit test: 1100 distinct valid streams
    names = [f"{x}@markPrice@1s" for x in trading]
    extra = [f"{x}@miniTicker" for x in trading]
    allnames = (names + extra)[:1100]
    res["limit_test_total_names"] = len(allnames)
    accepted = 0
    refusal = None
    nid = 100
    t_limit = s.since_open()
    for i in range(0, len(allnames), 50):
        batch = allnames[i:i + 50]
        nid += 1
        r, ack = await s.send(dict(method="SUBSCRIBE", params=batch, id=nid), wait=8.0)
        if isinstance(r, dict) and r.get("result", 1) is None and "error" not in r and "code" not in r:
            accepted += len(batch)
            continue
        refusal = dict(batch_first_index=i, batch_len=len(batch), resp=r, ack_ms=ack, closed=s.close_info)
        break
    res["limit_test"] = dict(accepted_before_refusal=accepted, refusal=refusal, took_s=s.since_open() - t_limit)
    s.mark("limit_test_done", accepted=accepted, refusal=refusal)
    n_before = s.n_data_msgs
    t_b = time.perf_counter()
    if not s.reader_task.done() and s.since_open() < 80:
        r, _ = await s.send(dict(method="LIST_SUBSCRIPTIONS", id=nid + 1), wait=8.0)
        if isinstance(r, dict) and isinstance(r.get("result"), list):
            res["list_at_end_count"] = len(r["result"])
            res["list_at_end_first5"] = r["result"][:5]
        else:
            res["list_at_end"] = r
        await s.sleep_until(min(s.since_open() + 6, 84))
    dt = time.perf_counter() - t_b
    res["data_after_limit_test"] = dict(msgs=s.n_data_msgs - n_before, seconds=dt,
                                        msgs_per_s=(s.n_data_msgs - n_before) / dt if dt else None)
    s.meta["results"] = res
    await s.finish()


async def exp_c7() -> None:
    """/market combined: up to 1100 distinct valid streams on this one connection, stop at the first refusal."""
    fapi = load_symbols()
    trading = [x["symbol"].lower() for x in fapi if x["status"] == "TRADING"]
    s = Session("c7", "wss://fstream.binance.com/market/stream")
    s.capture_raw = False  # control frames only are written in full; data frames are only counted
    await s.open()
    res: dict = {}
    allnames = ([f"{x}@markPrice@1s" for x in trading] + [f"{x}@miniTicker" for x in trading])[:1100]
    res["limit_test_total_names"] = len(allnames)
    res["distinct_names"] = len(set(allnames))
    accepted = 0
    refusal = None
    nid = 100
    t_limit = s.since_open()
    for i in range(0, len(allnames), 50):
        batch = allnames[i:i + 50]
        nid += 1
        r, ack = await s.send(dict(method="SUBSCRIBE", params=batch, id=nid), wait=8.0)
        if isinstance(r, dict) and r.get("result", 1) is None and "error" not in r and "code" not in r:
            accepted += len(batch)
            s.mark("batch_ok", accepted=accepted, ack_ms=ack)
            continue
        refusal = dict(batch_first_index=i, batch_len=len(batch), resp=r, ack_ms=ack, closed=s.close_info)
        break
    res["limit_test"] = dict(accepted_before_refusal=accepted, refusal=refusal, took_s=s.since_open() - t_limit)
    s.mark("limit_test_done", accepted=accepted, refusal=refusal)
    n_before, b_before = s.n_data_msgs, s.n_bytes
    t_b = time.perf_counter()
    if not s.reader_task.done() and s.since_open() < 70:
        r, _ = await s.send(dict(method="LIST_SUBSCRIPTIONS", id=nid + 1), wait=8.0)
        if isinstance(r, dict) and isinstance(r.get("result"), list):
            res["list_at_end_count"] = len(r["result"])
            res["list_at_end_first5"] = r["result"][:5]
        else:
            res["list_at_end"] = r
        await s.sleep_until(min(s.since_open() + 8, 80))
    dt = time.perf_counter() - t_b
    res["data_after_limit_test"] = dict(msgs=s.n_data_msgs - n_before, bytes=s.n_bytes - b_before, seconds=dt,
                                        msgs_per_s=(s.n_data_msgs - n_before) / dt if dt else None)
    s.meta["results"] = res
    await s.finish()


async def exp_c8() -> None:
    """dstream routed form probe: does wss://dstream.binance.com/market/stream exist? (also times the natural close)."""
    streams = ["btcusd_perp@markPrice@1s", "btcusd_perp@aggTrade", "btcusd_perp@kline_1m"]
    Session.close_timeout = 15.0  # let the natural close handshake play out and time it
    s = Session("c8", "wss://dstream.binance.com/market/stream?streams=" + "/".join(streams))
    s.meta["streams"] = streams
    await s.open()
    await s.sleep_until(15)
    await s.finish()


EXPS = {f"c{i}": globals()[f"exp_c{i}"] for i in range(1, 9)}


def cmd_ws(name: str) -> None:
    CAPS.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    asyncio.run(EXPS[name]())


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "ws":
        cmd_ws(sys.argv[2])
        raise SystemExit(0)
    if cmd == "info":
        cmd_info()
    elif cmd == "bt":
        rf = Rest("fapi.binance.com")
        st, body, t_send, t_recv, rtt, hdr = rf.get("/fapi/v1/ticker/bookTicker", tag="bt")
        (OUT / "rest-bookTicker-fapi.json").write_text(body.decode("utf-8"), encoding="utf-8")
        (OUT / "rest-bookTicker-fapi.meta.json").write_text(json.dumps(
            dict(t_send_ns=t_send, t_recv_ns=t_recv, rtt_ms=rtt, headers=hdr)), encoding="utf-8")
        print("bookTicker rows", len(json.loads(body)), "bytes", len(body), "weight hdr", hdr.get("x-mbx-used-weight-1m"))
    elif cmd == "offset":
        cmd_offset(sys.argv[2], int(sys.argv[3]))
    else:
        raise SystemExit("unknown command")
