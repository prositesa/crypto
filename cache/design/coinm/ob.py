"""Scratch: COIN-M local order book per the documented procedure (public streams only, REST snapshots via rest.get).
One WebSocket connection (<= 80 s incl. close). Control frames: one SUBSCRIBE only.
"""
import asyncio
import json
import os
import sys
import time
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rest  # noqa: E402
from websockets.asyncio.client import connect  # noqa: E402

URL = "wss://dstream.binance.com/stream"
PERP, DLV = "BTCUSD_PERP", "BTCUSD_261225"
STREAMS = [f"{PERP.lower()}@depth@100ms", f"{DLV.lower()}@depth@100ms", f"{PERP.lower()}@depth5@100ms"]
DURATION = 68.0


class Book:
    def __init__(self, sym):
        self.sym = sym
        self.bids = {}
        self.asks = {}
        self.buf = []          # events before sync
        self.synced = False
        self.last_u = None
        self.snapshot = None
        self.snap_t = None
        self.stats = dict(events=0, applied=0, dropped_old=0, gaps=0, first_event=None, candidates=0,
                          first_after_snap_ms=None, pu_ne_prev=[], zero_removals_missing=0, max_levels=(0, 0))
        self.hist = []         # (u, top5 bids, top5 asks)

    def apply_levels(self, side, levels):
        book = self.bids if side == "b" else self.asks
        for p, q in levels:
            pd, qd = Decimal(p), Decimal(q)
            if qd == 0:
                if pd not in book:
                    self.stats["zero_removals_missing"] += 1
                book.pop(pd, None)
            else:
                book[pd] = qd

    def top(self, n=5):
        b = sorted(self.bids.items(), key=lambda kv: -kv[0])[:n]
        a = sorted(self.asks.items(), key=lambda kv: kv[0])[:n]
        return [(str(p), str(q)) for p, q in b], [(str(p), str(q)) for p, q in a]

    def load_snapshot(self, snap):
        self.snapshot = snap
        self.bids = {Decimal(p): Decimal(q) for p, q in snap["bids"]}
        self.asks = {Decimal(p): Decimal(q) for p, q in snap["asks"]}

    def try_sync(self):
        L = self.snapshot["lastUpdateId"]
        keep = [e for e in self.buf if e["u"] >= L]
        self.stats["dropped_old"] = len(self.buf) - len(keep)
        cands = [e for e in keep if e["U"] <= L <= e["u"]]
        self.stats["candidates"] = len(cands)
        if not cands:
            # nothing yet that straddles L; wait for more events if all buffered events are older, else resync needed
            if keep and keep[0]["U"] > L:
                self.stats["first_event"] = ("GAP: first kept event U>L", keep[0]["U"], L)
                return "resync"
            return "wait"
        first = cands[0]
        idx = keep.index(first)
        self.stats["first_event"] = {"U": first["U"], "u": first["u"], "pu": first["pu"], "L": L,
                                     "pu_le_L": first["pu"] <= L, "n_buffered": len(self.buf)}
        prev_u = None
        for e in keep[idx:]:
            if prev_u is not None and e["pu"] != prev_u:
                self.stats["gaps"] += 1
                self.stats["pu_ne_prev"].append((prev_u, e["pu"]))
            self.apply_event(e)
            prev_u = e["u"]
        self.synced = True
        self.last_u = prev_u
        self.buf = []
        return "ok"

    def apply_event(self, e):
        self.apply_levels("b", e["b"])
        self.apply_levels("a", e["a"])
        self.stats["applied"] += 1
        self.hist.append((e["u"], self.top()))
        if len(self.hist) > 3000:
            self.hist = self.hist[-2000:]
        self.stats["max_levels"] = (max(self.stats["max_levels"][0], len(self.bids)), max(self.stats["max_levels"][1], len(self.asks)))

    def on_event(self, e):
        self.stats["events"] += 1
        if not self.synced:
            self.buf.append(e)
            return
        if e["pu"] != self.last_u:
            self.stats["gaps"] += 1
            self.stats["pu_ne_prev"].append((self.last_u, e["pu"]))
        self.apply_event(e)
        self.last_u = e["u"]


async def main():
    loop = asyncio.get_running_loop()
    books = {PERP: Book(PERP), DLV: Book(DLV)}
    partial = []   # partial depth5 events for PERP
    ws = await connect(URL, open_timeout=20, max_size=None, close_timeout=2, max_queue=None)
    print("connected", URL)
    await ws.send(json.dumps({"method": "SUBSCRIBE", "params": STREAMS, "id": 1}))
    t0 = time.monotonic()
    snap_tasks = {}
    snap_info = {}

    async def take_snapshot(sym, limit):
        t_req = time.time() * 1000
        st, h, j = await loop.run_in_executor(None, lambda: rest.get("d", f"snap_{sym}", "/dapi/v1/depth", {"symbol": sym, "limit": limit}))
        t_rsp = time.time() * 1000
        snap_info[sym] = (t_req, t_rsp, st)
        books[sym].snap_t = (t_req, t_rsp)
        books[sym].load_snapshot(j)
        print(f"snapshot {sym} limit={limit} status={st} lastUpdateId={j['lastUpdateId']} E={j.get('E')} T={j.get('T')} bids={len(j['bids'])} asks={len(j['asks'])} req->rsp {t_rsp - t_req:.0f} ms")

    final_check_done = False
    final_task = None
    final_snap = None
    while True:
        el = time.monotonic() - t0
        if el > DURATION:
            break
        if el > 3.0 and not snap_tasks:
            snap_tasks[PERP] = asyncio.create_task(take_snapshot(PERP, 1000))
            snap_tasks[DLV] = asyncio.create_task(take_snapshot(DLV, 500))
        if el > DURATION - 12 and final_task is None:
            async def final():
                nonlocal final_snap
                st, h, j = await loop.run_in_executor(None, lambda: rest.get("d", "snap5_final", "/dapi/v1/depth", {"symbol": PERP, "limit": 5}))
                final_snap = (j, time.time() * 1000)
            final_task = asyncio.create_task(final())
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout=0.5)
        except asyncio.TimeoutError:
            raw = None
        if raw is None:
            pass
        else:
            m = json.loads(raw)
            if "stream" not in m:
                print("ctl:", raw[:200])
            else:
                name, e = m["stream"], m["data"]
                if name.endswith("@depth@100ms"):
                    sym = e["s"]
                    b = books[sym]
                    b.on_event(e)
                elif "@depth5@" in name:
                    partial.append((time.time() * 1000, e))
        # attempt syncs once snapshots have landed
        for sym, b in books.items():
            if not b.synced and b.snapshot is not None:
                r = b.try_sync()
                if r == "ok":
                    print(f"SYNCED {sym}: first={b.stats['first_event']} candidates={b.stats['candidates']} dropped_old={b.stats['dropped_old']} applied_so_far={b.stats['applied']} gaps={b.stats['gaps']}")
                elif r == "resync":
                    print(f"{sym}: {b.stats['first_event']}")
                    b.snapshot = None
                    snap_tasks[sym] = asyncio.create_task(take_snapshot(sym, 500))  # extra REST (counted)
    try:
        await ws.close()
    except Exception as ex:  # noqa: BLE001
        print("close error", ex)
    # report
    for sym, b in books.items():
        s = dict(b.stats)
        s["pu_ne_prev"] = s["pu_ne_prev"][:5]
        print(f"\n== {sym}: {json.dumps(s, default=str)}")
        print("   local top5 now:", b.top())
        print("   levels now: bids", len(b.bids), "asks", len(b.asks))
    # validation against final REST limit=5
    if final_snap:
        j, t_rsp = final_snap
        L = j["lastUpdateId"]
        rest_top = ([tuple(x) for x in j["bids"]], [tuple(x) for x in j["asks"]])
        hist = books[PERP].hist
        exact = [h for h in hist if h[0] == L]
        before = [h for h in hist if h[0] <= L]
        print(f"\nFINAL CHECK: REST depth5 lastUpdateId={L}; hist covers u {hist[0][0]}..{hist[-1][0]}; exact match of an event u==L: {bool(exact)}")
        cand = exact[0] if exact else (before[-1] if before else None)
        if cand:
            lb, la = cand[1]
            def norm(lst):
                return [(str(Decimal(p)), str(Decimal(q))) for p, q in lst]
            print("   local (state after event u=%d):" % cand[0], (lb[:5], la[:5]))
            print("   REST :", (norm(rest_top[0]), norm(rest_top[1])))
            print("   TOP5 EQUAL:", (lb[:5], la[:5]) == (norm(rest_top[0]), norm(rest_top[1])))
            nxt = [h for h in hist if h[0] > L][:1]
            if nxt:
                lb2, la2 = nxt[0][1]
                print("   state after next event u=%d equal:" % nxt[0][0], (lb2[:5], la2[:5]) == (norm(rest_top[0]), norm(rest_top[1])))
    # partial depth vs local book consistency
    print(f"\npartial depth5 events: {len(partial)}; sample:", json.dumps(partial[0][1])[:300] if partial else None)
    if partial:
        bk = [e for _, e in partial]
        print("   partial pu chain intact? ", all(bk[i]["pu"] == bk[i - 1]["u"] for i in range(1, len(bk))), " (count pu!=prev u:", sum(1 for i in range(1, len(bk)) if bk[i]["pu"] != bk[i - 1]["u"]), ")")
        # match partial event with diff history by u
        hist = {u: t for u, t in books[PERP].hist}
        match = tot = 0
        for _, e in partial:
            if e["u"] in hist:
                tot += 1
                lb, la = hist[e["u"]]
                def n(lst):
                    return [(str(Decimal(p)), str(Decimal(q))) for p, q in lst]
                match += (lb[:5], la[:5]) == (n(e["b"]), n(e["a"]))
        print(f"   partial events whose u equals a diff event u: {tot}; of those top5 equal to local book: {match}")


asyncio.run(main())
