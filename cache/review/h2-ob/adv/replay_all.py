"""H2: replay the five capture sets through the REAL hub path, then perturb them.

Path: captured frame text -> BinanceStreamDecoder -> FrameIngest -> BookSynchroniser (+TopCrossCheck)
on a manual clock; the captured REST depth bodies go through parse_depth_snapshot (the real REST
parser) and are answered to the hub's request at their recorded arrival time.

Sets: ws-streams (w7 + ob_snap a/b), live-shapes (c2 fstream, c3 dstream), dq-rules (c2, c3, c8),
architect-module-plan (ws1, ws3, ws4, ws8: their REST snapshots are OLDER than the streams), coinm
(51_snap bodies; no aligned depth stream exists in that set, plus the live-shapes coinm samples).

Run: python -I -X utf8 replay_all.py [perturb_positions]
"""

import gzip
import json
import random
import sys
from collections import Counter, defaultdict
from decimal import Decimal as Dec

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h2-ob/adv")
import _boot  # noqa: E402,F401
from tests.unit.marketdata.bookkit import ok, universe_world  # noqa: E402
from trader.adapters.binance.parse_market_rest import parse_depth_snapshot  # noqa: E402
from trader.adapters.binance.parse_stream import BinanceStreamDecoder  # noqa: E402
from trader.marketdata.ingest import FrameIngest, IngestSource, LinkCounters  # noqa: E402
from trader_domain.contract_family import ContractVenue  # noqa: E402
from trader_domain.order_book import BookState, LocalOrderBook, SyncOutcome  # noqa: E402
from trader_domain.stream_seam import StreamFrame  # noqa: E402

DES = "C:/Users/NSDAA/CRYPTO/.cache/design/"
USABLE = {BookState.SEEDED, BookState.SYNCED}
FST = "fstream/public"
DST = "dstream/public"


def envelope(obj, speed="@100ms"):
    """Raw /ws frames carry no stream name: wrap them the way the combined route does."""
    if "stream" in obj or "result" in obj or "error" in obj:
        return obj
    s = obj.get("s", "")
    e = obj.get("e")
    if e == "depthUpdate":
        return {"stream": f"{s.lower()}@depth{speed}", "data": obj}
    if e == "bookTicker":
        return {"stream": f"{s.lower()}@bookTicker", "data": obj}
    return {"stream": f"{s.lower()}@unknown", "data": obj}


# ------------------------------------------------------------------------------------------------
# sources: dict(name, set, symbol, venue, link, limit, frames=[(ns, text)], snaps=[(ns, body)],
#               check_snaps=[(ns, body)])
# ------------------------------------------------------------------------------------------------


def src_w7():
    rows = [json.loads(line) for line in gzip.open(DES + "ws-streams/w7_orderbook.jsonl.gz", "rt", encoding="utf-8")]
    frames = [(r["r"], r["m"]) for r in rows if r.get("k") == "t"]
    out = []
    for sym in ("BTCUSDT", "ATOMUSDT", "XAUUSDT", "BTCUSDT_261225"):
        snaps = []
        for tag in ("a", "b"):
            rec = json.load(open(DES + f"ws-streams/ob_snap_{sym}_{tag}.json", encoding="utf-8"))
            snaps.append((rec["t1"], json.loads(rec["body"]), rec["limit"]))
        out.append(dict(name=f"ws-streams/w7 {sym}", set="ws-streams", symbol=sym, venue=ContractVenue.USD_M,
                        link=FST, limit=snaps[0][2], frames=frames, snaps=snaps[:1], check_snaps=snaps[1:]))
    return out


def src_live_shapes():
    timing = {}
    for line in open(DES + "live-shapes/captures/rest-log.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r["tag"].startswith("snap:"):
            timing[r["tag"]] = r["t_recv_ns"]
    out = []
    for log, link, venue, syms in (("c2", FST, ContractVenue.USD_M, ("BTCUSDT", "NVDAUSDT", "NAVERUSDT", "BTCUSDT_261225")),
                                   ("c3", DST, ContractVenue.COIN_M, ("BTCUSD_PERP",))):
        frames = []
        for line in open(DES + f"live-shapes/captures/{log}.log", encoding="utf-8"):
            if line.startswith("#"):
                continue
            ts, _, text = line.rstrip("\n").partition("\t")
            frames.append((int(ts), text))
        for sym in syms:
            body = json.load(open(DES + f"live-shapes/captures/{log}-snap-{sym}.json", encoding="utf-8"))
            out.append(dict(name=f"live-shapes/{log} {sym}", set="live-shapes", symbol=sym, venue=venue, link=link,
                            limit=1000, frames=frames, snaps=[(timing[f"snap:{log}:{sym}"], body, 1000)], check_snaps=[]))
    return out


def src_dq():
    out = []
    # dq-rules c2 keeps SUMMARIES of the depth frames (nb, na, b0, a0): not replayable as a book
    for cap, files in (("c3", {"BTCUSDT": "snap_c3_BTCUSDT.json", "NETUSDT": "snap_c3_NETUSDT.json",
                               "PUNDIXUSDT": "snap_c3_PUNDIXUSDT.json"}),
                       ("c8", {s: f"snap_c8_{s}.json" for s in ("NETUSDT", "ETHUSDT_270326", "ETHU",
                                                                "LGELECTRONICSUSDT", "USDBRLUSDT")})):
        frames = []
        snap_t = {}
        for line in open(DES + f"dq-rules/ws_{cap}.jsonl", encoding="utf-8"):
            r = json.loads(line)
            if r["kind"] == "msg":
                data = {k: v for k, v in r.items() if k not in ("kind", "rw", "rm", "st", "sz")}
                frames.append((r["rw"], json.dumps({"stream": r["st"], "data": data})))
            elif r["kind"] == "snapshot":
                snap_t[r["sym"]] = (r["rest"]["t1_wall_ns"], int(r["rest"]["path"].rsplit("limit=", 1)[1]))
        for sym, fname in files.items():
            body = json.load(open(DES + f"dq-rules/{fname}", encoding="utf-8"))
            t1, limit = snap_t[sym]
            out.append(dict(name=f"dq-rules/{cap} {sym}", set="dq-rules", symbol=sym, venue=ContractVenue.USD_M,
                            link=FST, limit=limit, frames=frames, snaps=[(t1, body, limit)], check_snaps=[]))
    return out


def src_architect():
    out = []
    specs = (("ws1", "ws_ws1_public_ws.jsonl", "BTCUSDT", FST, ContractVenue.USD_M, "fapi_depth_btcusdt.json"),
             ("ws3", "ws_ws3_public_stream_combined.jsonl", "BTCUSDT", FST, ContractVenue.USD_M, "fapi_depth_btcusdt.json"),
             ("ws4", "ws_ws4_dstream_public_ws.jsonl", "BTCUSD_PERP", DST, ContractVenue.COIN_M, "dapi_depth_btcusd_perp.json"),
             ("ws8", "ws_ws8_public_families.jsonl", "BTCUSDT", FST, ContractVenue.USD_M, "fapi_depth_btcusdt.json"))
    for tag, fname, sym, link, venue, snapf in specs:
        frames = []
        for line in open(DES + "architect-module-plan/" + fname, encoding="utf-8"):
            r = json.loads(line)
            obj = json.loads(r["text"])
            if isinstance(obj, dict):
                frames.append((r["wall_ns"], json.dumps(envelope(obj))))
        body = json.load(open(DES + "architect-module-plan/" + snapf, encoding="utf-8"))
        # the stored body is older than the stream: deliver it right when the hub asks
        out.append(dict(name=f"architect/{tag} {sym}", set="architect", symbol=sym, venue=venue, link=link,
                        limit=1000, frames=frames, snaps=[(0, body, 1000)] * 6, check_snaps=[]))
    return out


# ------------------------------------------------------------------------------------------------


class Replay:
    def __init__(self, src, fault=None):
        self.src = src
        self.fault = fault  # (kind, depth_index)
        self.sw = universe_world([(src["symbol"], src["venue"], src["link"])],
                                 book_snapshot_limit=src["limit"], book_min_levels=10)
        self.sync = self.sw.sync
        self.counters = LinkCounters()
        self.source = IngestSource(src["link"], 1, "!bookTicker", frozenset({"!bookTicker"}), self.counters)
        self.ingest = FrameIngest(BinanceStreamDecoder(), self.sw.world.store, depth_sink=self.sync.on_depth,
                                  book_top_sink=self.sync.on_book_top,
                                  sink_failure=lambda k, s: self.sync.on_sink_failure(k, s))
        self.seq = 0
        self.t0 = None
        self.requests = []
        self.snaps = list(src["snaps"])
        self.outcomes = Counter()
        self.compare = []
        self.detected = None
        self.fault_applied_at = None
        self.depth_seen = 0
        self.corrupt_price = None
        self.healed = None
        self.fault_ns = None
        self.detected_ms = None
        self.healed_ms = None

    def book(self):
        entry = self.sync._active_entry(self.src["symbol"])  # noqa: SLF001
        return None if entry is None else entry.reported()

    def deliver(self, text):
        self.seq += 1
        f = StreamFrame(text, self.sw.now, self.sw.world.clock.now_utc_ns(), self.seq, len(text.encode("utf-8")))
        return self.ingest.handle(f, self.source)

    def answer_due(self, now_ns):
        while self.requests and self.snaps and (self.snaps[0][0] <= now_ns):
            req = self.requests.pop(0)
            t1, body, limit = self.snaps.pop(0)
            snap = parse_depth_snapshot(body, symbol=self.src["symbol"], requested_limit=limit)
            self.sync.snapshot_arrived(req, ok(snap))
            b = self.book()
            self.outcomes[f"after-snapshot:{None if b is None else b.state.value}"] += 1

    def run(self):
        src = self.src
        sym = src["symbol"]
        frames = list(src["frames"])
        depth_idx = [i for i, (_, t) in enumerate(frames)
                     if f'"s":"{sym}"' in t.replace(" ", "") and "depthUpdate" in t]
        if self.fault is not None:
            kind, k = self.fault
            if k >= len(depth_idx) - 1:
                return None
            i, j = depth_idx[k], depth_idx[k + 1]
            if kind == "drop":
                frames[i] = (frames[i][0], None)
            elif kind == "swap":
                frames[i], frames[j] = (frames[i][0], frames[j][1]), (frames[j][0], frames[i][1])
        start = frames[0][0]
        self.sync.link_live(src["link"], 1)
        check_snaps = list(src["check_snaps"])
        for n, (ts, text) in enumerate(frames):
            if self.t0 is None:
                self.t0 = ts
            target = self.sw.world.clock.monotonic_ns() + max(0, ts - start) - (self.sw.now - self.base_now() if False else 0)
            delta = (ts - start) - (self.sw.now - self.sw_start)
            if delta > 0:
                self.sw.world.clock.advance_ns(delta)
            for req in self.sync.poll(self.sw.now):
                if req.symbol == sym:
                    self.requests.append(req)
            self.answer_due(ts if self.snaps and self.snaps[0][0] != 0 else 10**30)
            if text is None:
                continue
            is_depth = n in set(depth_idx[: len(depth_idx)]) if False else (f'"s":"{sym}"' in text.replace(" ", "") and "depthUpdate" in text)
            if is_depth and self.fault is not None and self.fault[0] in ("top", "deep"):
                text = self.corrupt(text)
            before = self.book()
            b_id = None if before is None or before.state not in USABLE else before.last_update_id
            self.deliver(text)
            if is_depth:
                self.depth_seen += 1
                b = self.book()
                if check_snaps and b is not None and b.state in USABLE:
                    self.try_compare(b, b_id, text, check_snaps)
                if self.fault_applied_at is not None and self.detected is None:
                    if b is None or b.state not in USABLE:
                        self.detected = self.depth_seen - self.fault_applied_at
                        self.detected_ms = (self.sw.now - self.fault_ns) // 1_000_000 if self.fault_ns else None
                if self.corrupt_price is not None and self.healed is None and self.depth_seen > self.fault_applied_at:
                    if any(Dec(p) == self.corrupt_price for p, _ in json.loads(text)["data"]["b"]):
                        self.healed = self.depth_seen - self.fault_applied_at
                        self.healed_ms = (self.sw.now - self.fault_ns) // 1_000_000
                if self.fault is not None and self.fault[0] in ("drop", "swap") and self.depth_seen == self.fault[1] and self.fault_applied_at is None:
                    self.fault_applied_at = self.depth_seen
        b = self.book()
        e = self.sync._active_entry(sym)  # noqa: SLF001
        tc = None if e is None or e.topcheck is None else e.topcheck.counters
        c = self.sync.counters
        return dict(state=None if b is None else b.state.value, last_id=None if b is None else b.last_update_id,
                    join=None if b is None or b.last_join is None else (b.last_join.rule and b.last_join.rule.value, b.last_join.outcome.value, b.last_join.dropped_old, b.last_join.replayed),
                    applied=c.events_applied, ignored=c.events_ignored_old, desyncs=dict(c.desyncs),
                    snapshots=c.snapshots_loaded, stale=c.snapshots_stale,
                    top=None if tc is None else (tc.matched, tc.mismatched, tc.uncovered, tc.expired, tc.ticker_regressions),
                    malformed=self.counters.malformed, compare=self.compare,
                    book_counters=None if b is None else (b.counters.unknown_level_removals, b.counters.levels_beyond_frontier),
                    detected_after_events=self.detected, outcomes=dict(self.outcomes),
                    detected_ms=self.detected_ms, healed_after_events=self.healed, healed_ms=self.healed_ms,
                    fault_applied=self.fault_applied_at is not None,
                    open_ms=(self.sw.now - self.fault_ns) // 1_000_000 if self.fault_ns else None)

    @property
    def sw_start(self):
        if not hasattr(self, "_sw_start"):
            self._sw_start = self.sw.now
        return self._sw_start

    def base_now(self):
        return self.sw_start

    def corrupt(self, text):
        """Corrupt the quantity of the best bid (top) or the 50th bid (deep), chain kept intact."""
        kind, k = self.fault
        if self.depth_seen + 1 != k:
            return text
        b = self.book()
        if b is None or b.state not in USABLE:
            return text
        view = b.view(None)
        if view is None or len(view.bids) < (60 if kind == "deep" else 1):
            return text
        price, qty = view.bids[0] if kind == "top" else view.bids[50]
        obj = json.loads(text)
        data = obj["data"]
        data["b"] = [lv for lv in data["b"] if Dec(lv[0]) != price] + [[str(price), str(qty + Dec("0.001"))]]
        self.fault_applied_at = k
        self.corrupt_price = price
        self.fault_ns = self.sw.now
        return json.dumps(obj)

    def try_compare(self, b, b_id, text, check_snaps):
        t1, body, limit = check_snaps[0]
        lb = body["lastUpdateId"]
        if b.last_update_id < lb:
            return
        check_snaps.pop(0)
        data = json.loads(text)["data"]
        touched = set()
        if not (b.last_update_id == lb):
            if data["U"] <= lb <= data["u"]:
                touched = {Dec(p) for p, _ in data["b"]} | {Dec(p) for p, _ in data["a"]}
            else:
                self.compare.append(("no exact alignment", b_id, data["U"], data["u"], lb))
                return
        snap = parse_depth_snapshot(body, symbol=self.src["symbol"], requested_limit=limit)
        view = b.view(None)
        fb = max(b._bids.frontier or Dec(0), snap.bids[-1][0])  # noqa: SLF001
        fa = min(b._asks.frontier or Dec(10**12), snap.asks[-1][0])  # noqa: SLF001
        lb_ = {p: q for p, q in view.bids if p >= fb and p not in touched}
        la_ = {p: q for p, q in view.asks if p <= fa and p not in touched}
        sb = {p: q for p, q in snap.bids if p >= fb and p not in touched}
        sa = {p: q for p, q in snap.asks if p <= fa and p not in touched}
        db = sum(1 for p in set(lb_) | set(sb) if lb_.get(p) != sb.get(p))
        da = sum(1 for p in set(la_) | set(sa) if la_.get(p) != sa.get(p))
        self.compare.append(dict(Lb=lb, exact=b.last_update_id == lb, compared=(len(sb), len(sa)), diff=(db, da)))


def coinm_set():
    """The coinm set: the two 51_snap bodies through the parser and a book; the samples' chains."""
    rows = []
    for name, limit in (("51_snap_BTCUSD_PERP.json", 1000), ("51_snap_BTCUSD_261225.json", 1000)):
        body = json.load(open(DES + "coinm/out/" + name, encoding="utf-8"))
        sym = body["symbol"]
        snap = parse_depth_snapshot(body, symbol=sym, requested_limit=limit)
        book = LocalOrderBook(sym, 10, 10)
        out = book.load_snapshot(snap)
        v = book.view(None)
        rows.append((name, out.value, len(snap.bids), len(snap.asks), v.complete_bid, v.complete_ask,
                     v.known_depth_bps_bid, v.known_depth_bps_ask))
        try:
            parse_depth_snapshot(body, symbol="BTCUSD_XXX", requested_limit=limit)
            rows.append((name, "WRONG SYMBOL ACCEPTED"))
        except Exception as exc:  # noqa: BLE001
            rows.append((name, "other symbol refused:", type(exc).__name__))
    for fname in ("coinm-depth100ms.jsonl", "coinm-via-fstream-depth100ms.jsonl", "usdm-perp-depth100ms.jsonl",
                  "usdm-quarterly-depth100ms.jsonl", "usdm-tradfi-depth100ms.jsonl"):
        dec = BinanceStreamDecoder()
        last = {}
        breaks = 0
        n = 0
        bad = 0
        for line in open(DES + "live-shapes/samples/" + fname, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            frame = obj.get("frame", obj) if isinstance(obj, dict) else obj
            if isinstance(frame, str):
                frame = json.loads(frame)
            text = json.dumps(envelope(frame) if "stream" not in frame else frame)
            d = dec.decode(text)
            if type(d).__name__ != "DepthEvent":
                bad += 1
                continue
            n += 1
            s = d.delta.symbol
            if s in last and d.delta.prev_id != last[s]:
                breaks += 1
            last[s] = d.delta.last_id
        rows.append((fname, "events", n, "pu breaks", breaks, "not decoded", bad))
    return rows


def main():
    positions = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    sources = src_w7() + src_live_shapes() + src_dq() + src_architect()
    print("=== clean replays through the hub ===")
    clean = {}
    for src in sources:
        r = Replay(src).run()
        clean[src["name"]] = r
        print(src["name"], "->", r)
    print("=== coinm set ===")
    for row in coinm_set():
        print("  ", row)
    if not positions:
        return
    print("=== perturbations (one fault per replay) ===")
    rng = random.Random(5)
    table = defaultdict(Counter)
    lat = defaultdict(list)
    for src in sources:
        if clean[src["name"]]["state"] not in ("SYNCED", "SEEDED"):
            continue
        n = clean[src["name"]]["applied"]
        if n < 10:
            continue
        for kind in ("drop", "swap", "top", "deep"):
            for k in rng.sample(range(3, n - 2), min(positions, n - 5)):
                r = Replay(src, fault=(kind, k)).run()
                if r is None:
                    continue
                if Replay(src).fault is None and False:
                    pass
                det = r["detected_after_events"]
                applied = "applied" if (kind in ("drop", "swap") or r["detected_after_events"] is not None or True) else ""
                table[kind]["runs"] += 1
                if det is None:
                    table[kind]["UNDETECTED"] += 1
                    table[kind]["undetected-final-" + str(r["state"])] += 1
                else:
                    table[kind]["detected"] += 1
                    lat[kind].append(det)
                for reason, cnt in r["desyncs"].items():
                    table[kind]["reason-" + reason] += 1
    for kind, c in table.items():
        ls = sorted(lat[kind])
        print(kind, dict(c), "latency events p50/max:", (ls[len(ls) // 2], ls[-1]) if ls else None)


if __name__ == "__main__":
    main()
