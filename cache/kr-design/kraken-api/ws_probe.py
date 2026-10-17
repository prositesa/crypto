"""One keyless public WebSocket session to wss://futures.kraken.com/ws/v1 (2026-10-16).

Subscribes (public feeds only, no key, no challenge): book for PF_XBTUSD and PF_ETHUSD, trade for every
PF_ perpetual, ticker for PF_XBTUSD, ticker_lite for every PF_ perpetual, heartbeat. Runs DURATION_S
seconds, then writes counts, sequence-gap checks, snapshot depth and first samples to <outdir>/ws-probe.json
and a book replay check (snapshot + deltas -> top of book) to the same file.

Run: .venv/Scripts/python.exe -I ws_probe.py <outdir> <instruments.json>
"""
import asyncio
import collections
import json
import sys
import time
from pathlib import Path

from websockets.asyncio.client import connect

URL = "wss://futures.kraken.com/ws/v1"
DURATION_S = 45
LOCAL_FAST_MS = 1265  # laptop clock measured ~1.27 s ahead of Binance and Kraken server time today


async def run(out, symbols):
    counts = collections.Counter()
    samples = {}
    lastseq = {}
    seq_gaps = collections.Counter()
    seq_backwards = collections.Counter()
    lag_ms = collections.defaultdict(list)
    books = {}
    bytes_total = 0
    trade_types = collections.Counter()
    events = []
    t_start = time.time()
    async with connect(URL, max_size=2 ** 24, ping_interval=20) as ws:
        subs = [
            {"event": "subscribe", "feed": "heartbeat"},
            {"event": "subscribe", "feed": "book", "product_ids": ["PF_XBTUSD", "PF_ETHUSD"]},
            {"event": "subscribe", "feed": "ticker", "product_ids": ["PF_XBTUSD"]},
            {"event": "subscribe", "feed": "ticker_lite", "product_ids": symbols},
            {"event": "subscribe", "feed": "trade", "product_ids": symbols},
        ]
        for s in subs:
            await ws.send(json.dumps(s))
        while time.time() - t_start < DURATION_S:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=5)
            except asyncio.TimeoutError:
                continue
            recv_ms = time.time() * 1000 - LOCAL_FAST_MS
            bytes_total += len(raw)
            m = json.loads(raw)
            if "event" in m:
                ev = {k: v for k, v in m.items() if k != "product_ids"}
                ev["n_products"] = len(m.get("product_ids") or [])
                events.append(ev)
                continue
            feed = m.get("feed")
            pid = m.get("product_id")
            counts[feed] += 1
            key = feed if feed not in samples else None
            if key and len(json.dumps(m)) < 20000:
                samples[feed] = m
            elif key:
                samples[feed] = {k: (v[:5] if isinstance(v, list) else v) for k, v in m.items()}
            seq = m.get("seq")
            if seq is not None and pid is not None:
                fam = "book" if feed in ("book", "book_snapshot") else ("trade" if feed in ("trade", "trade_snapshot") else feed)
                k2 = (fam, pid)
                if feed in ("book_snapshot", "trade_snapshot"):
                    lastseq[k2] = seq if feed == "book_snapshot" else max([t.get("seq", 0) for t in m.get("trades", [])] + [seq])
                elif k2 in lastseq:
                    d = seq - lastseq[k2]
                    if d > 1:
                        seq_gaps[fam] += 1
                    if d <= 0:
                        seq_backwards[fam] += 1
                    lastseq[k2] = max(seq, lastseq[k2])
                else:
                    lastseq[k2] = seq
            ts = m.get("timestamp") or m.get("time")
            if isinstance(ts, (int, float)) and ts > 1e12:
                lag_ms[feed].append(recv_ms - ts)
            if feed == "trade":
                trade_types[m.get("type")] += 1
            if feed == "trade_snapshot":
                for t in m.get("trades", []):
                    trade_types["snapshot:" + str(t.get("type"))] += 1
            if feed == "book_snapshot":
                books[pid] = {"bids": {b["price"]: b["qty"] for b in m["bids"]},
                              "asks": {a["price"]: a["qty"] for a in m["asks"]},
                              "depth": (len(m["bids"]), len(m["asks"])), "zero_qty_deltas": 0, "deltas": 0}
            elif feed == "book" and pid in books:
                side = "bids" if m["side"] == "buy" else "asks"
                books[pid]["deltas"] += 1
                if m["qty"] == 0:
                    books[pid]["zero_qty_deltas"] += 1
                    books[pid][side].pop(m["price"], None)
                else:
                    books[pid][side][m["price"]] = m["qty"]
    elapsed = time.time() - t_start
    book_summary = {}
    for pid, b in books.items():
        bb = max(b["bids"]) if b["bids"] else None
        ba = min(b["asks"]) if b["asks"] else None
        book_summary[pid] = {"snapshot_depth_bids_asks": b["depth"], "deltas": b["deltas"],
                             "zero_qty_deltas": b["zero_qty_deltas"], "final_best_bid": bb, "final_best_ask": ba,
                             "crossed": (bb is not None and ba is not None and bb >= ba),
                             "levels_now": (len(b["bids"]), len(b["asks"]))}

    def pct(v, q):
        v = sorted(v)
        return round(v[min(len(v) - 1, int(q * len(v)))], 1) if v else None

    res = {"url": URL, "duration_s": round(elapsed, 1), "n_symbols_trade_and_ticker_lite": len(symbols),
           "messages_by_feed": dict(counts), "bytes_total": bytes_total,
           "bytes_per_s": round(bytes_total / elapsed), "msgs_per_s": round(sum(counts.values()) / elapsed, 1),
           "seq_gaps": dict(seq_gaps), "seq_backwards_or_dup": dict(seq_backwards), "trade_types": dict(trade_types),
           "lag_ms_recv_minus_exchange_ts_after_clock_fix": {f: {"n": len(v), "p50": pct(v, .5), "p90": pct(v, .9), "p99": pct(v, .99)} for f, v in lag_ms.items()},
           "book_replay": book_summary, "events": events[:12], "samples": samples}
    (out / "ws-probe.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k not in ("samples",)}, indent=1))


def main():
    out = Path(sys.argv[1])
    ins = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))["instruments"]
    symbols = sorted(i["symbol"] for i in ins if i["symbol"].startswith("PF_"))
    asyncio.run(run(out, symbols))


if __name__ == "__main__":
    main()
