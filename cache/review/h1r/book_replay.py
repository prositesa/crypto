"""H1: depth chains, snapshot joins and book contents against every capture (review scratch).

Run: python -I -X utf8 book_replay.py
"""

from __future__ import annotations

import collections
import glob
import json
import random
import sys
from decimal import Decimal

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h1r")
from loader import DESIGN, all_timed  # noqa: E402

from trader.adapters.binance.parse_market_rest import parse_depth_snapshot  # noqa: E402
from trader.adapters.binance.parse_stream import BinanceStreamDecoder  # noqa: E402
from trader_domain.market_ports import BookTopEvent, DepthEvent  # noqa: E402
from trader_domain.order_book import (  # noqa: E402
    ApplyOutcome,
    BookSide,
    BookState,
    DepthDelta,
    LocalOrderBook,
    SyncOutcome,
)

DEC = BinanceStreamDecoder()
random.seed(20261011)


def build_events():
    """(src, symbol, stream) -> list[(r_ns, DepthDelta)] and per-symbol bookTicker rows."""
    events = collections.defaultdict(list)
    tickers = collections.defaultdict(list)  # (src, symbol) -> [(r_ns, u, bid, ask, bq, aq)]
    raw_stream_by_src = {}
    for fr in all_timed():
        text = fr.text
        if '"depthUpdate"' not in text and '"bookTicker"' not in text:
            continue
        stream_name = None
        if text.startswith('{"stream"'):
            decoded = DEC.decode(text)
        else:
            # raw mode: wrap with the catalog name for @depth@100ms
            try:
                doc = json.loads(text)
            except ValueError:
                continue
            if not isinstance(doc, dict) or doc.get("e") not in ("depthUpdate", "bookTicker"):
                continue
            nm = "depth@100ms" if doc["e"] == "depthUpdate" else "bookTicker"
            wrapped = '{"stream":"%s@%s","data":%s}' % (doc["s"].lower() if doc["s"].isascii() else doc["s"], nm, text)
            decoded = DEC.decode(wrapped)
        if isinstance(decoded, DepthEvent):
            events[(fr.src, decoded.delta.symbol, decoded.stream)].append((fr.r_ns, decoded.delta))
        elif isinstance(decoded, BookTopEvent) and decoded.stream != "!bookTicker":
            t = decoded.top
            tickers[(fr.src, t.symbol)].append((fr.r_ns, t.update_id, t.bid, t.ask, t.bid_qty, t.ask_qty))
    # dq-rules c3 / c8 msg rows (500ms depth) with full b/a
    for path in sorted(glob.glob(f"{DESIGN}/dq-rules/ws_c*.jsonl")):
        src = "dq-rules/" + path.replace("\\", "/").split("/")[-1][:-6]
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                if '"depthUpdate"' not in line:
                    continue
                row = json.loads(line, parse_float=Decimal)
                if row.get("kind") != "msg" or row.get("e") != "depthUpdate" or "b" not in row:
                    continue
                data = {"e": "depthUpdate", "E": row["E"], "T": row["T"], "s": row["s"], "U": row["U"], "u": row["u"], "pu": row["pu"], "b": row["b"], "a": row["a"]}
                wrapped = json.dumps({"stream": row["st"], "data": data}, ensure_ascii=False)
                decoded = DEC.decode(wrapped)
                if isinstance(decoded, DepthEvent):
                    events[(src, decoded.delta.symbol, decoded.stream)].append((row["rw"], decoded.delta))
                else:
                    print("   dq msg not decoded:", type(decoded).__name__, wrapped[:100])
    return events, tickers


def snapshots():
    """(symbol, venue, label, t_recv_ns, DepthSnapshot, requested_limit, raw_body)."""
    out = []
    for path in sorted(glob.glob(f"{DESIGN}/ws-streams/ob_snap_*.json")):
        wrapper = json.load(open(path, encoding="utf-8"))
        body = json.loads(wrapper["body"], parse_float=Decimal)
        out.append((wrapper["sym"], path.split("/")[-1], wrapper["t1"], body, wrapper["limit"]))
    # live-shapes c2 / c3 snapshots: timing from rest-log.jsonl
    timing = {}
    with open(f"{DESIGN}/live-shapes/captures/rest-log.jsonl", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if str(row.get("tag", "")).startswith("snap:"):
                timing[row["tag"].split(":")[2]] = row["t_recv_ns"]
    for path in sorted(glob.glob(f"{DESIGN}/live-shapes/captures/c*-snap-*.json")):
        name = path.replace("\\", "/").split("/")[-1]
        sym = name.split("-snap-")[1][:-5]
        body = json.load(open(path, encoding="utf-8"), parse_float=Decimal)
        out.append((sym, name, timing.get(sym, 0), body, 1000))
    # dq-rules snapshots (c3 BTCUSDT/NETUSDT/PUNDIXUSDT limit 500? c8 limit 100): timing from rest_log
    dq_timing = {}
    with open(f"{DESIGN}/dq-rules/rest_log.jsonl", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            path_text = row.get("path", "")
            if "/depth?" in path_text:
                sym = path_text.split("symbol=")[1].split("&")[0]
                dq_timing.setdefault(sym, []).append((row["t1_wall_ns"], path_text))
    for path in sorted(glob.glob(f"{DESIGN}/dq-rules/snap_*.json")):
        name = path.replace("\\", "/").split("/")[-1]
        parts = name[:-5].split("_", 2)
        sym = parts[2] if len(parts) > 2 else "BTCUSDT"
        body = json.load(open(path, encoding="utf-8"), parse_float=Decimal)
        times = dq_timing.get(sym, [])
        # choose the t1 whose lastUpdateId plausibly matches: nearest to body E (ms)
        e_ns = body["E"] * 1_000_000
        t1 = min((t for t, _ in times), key=lambda t: abs(t - e_ns), default=0)
        limit = 100 if "c8" in name else 1000
        # limit from path text
        if times:
            for t, ptext in times:
                if t == t1 and "limit=" in ptext:
                    limit = int(ptext.split("limit=")[1].split("&")[0])
        out.append((sym, name, t1, body, limit))
    return out


def level_dict(side_levels):
    return {p: q for p, q in side_levels}


def reference_book(snapshot_body, events_after, snap_id):
    """Binance's documented procedure, written independently: snapshot, then events with u >= L."""
    bids = {Decimal(p): Decimal(q) for p, q in snapshot_body["bids"]}
    asks = {Decimal(p): Decimal(q) for p, q in snapshot_body["asks"]}
    last = snap_id
    first = True
    for delta in events_after:
        if delta.last_id < snap_id:
            continue
        if first:
            if not (delta.first_id <= snap_id <= delta.last_id or delta.prev_id == snap_id):
                return None, "no-join"
            first = False
        elif delta.prev_id != last:
            return None, f"gap@{delta.first_id}"
        for side, levels in ((bids, delta.bids), (asks, delta.asks)):
            for p, q in levels:
                if q == 0:
                    side.pop(p, None)
                else:
                    side[p] = q
        last = delta.last_id
    return (bids, asks, last), "ok"


def main() -> None:
    events, tickers = build_events()
    print("depth streams (src, symbol, stream): events, window s, chain stats")
    summary = collections.Counter()
    for key in sorted(events):
        src, sym, stream = key
        seq = events[key]
        n = len(seq)
        breaks = 0
        ordering = 0
        contiguous = 0
        dup = 0
        bad_fields = collections.Counter()
        max_levels = 0
        zeroq = 0
        prev = None
        for r_ns, d in seq:
            max_levels = max(max_levels, len(d.bids), len(d.asks))
            zeroq += sum(1 for _, q in d.bids + d.asks if q == 0)
            if d.event_ms < d.tx_ms:
                bad_fields["E<T"] += 1
            if not d.prev_id < d.first_id:
                bad_fields["pu>=U"] += 1
            if d.prev_id == d.first_id - 1:
                contiguous += 1
            if prev is not None:
                if d.last_id <= prev.last_id:
                    dup += 1
                elif d.prev_id != prev.last_id:
                    breaks += 1
            prev = d
        window = (seq[-1][0] - seq[0][0]) / 1e9 if n > 1 else 0
        flag = " <-- BREAKS" if breaks else ""
        print(f"  {src:42s} {sym:20s} {stream:34s} n={n:6d} win={window:6.1f}s breaks={breaks} dup/old={dup} U==pu+1:{contiguous} maxlev={max_levels} zeroq={zeroq} bad={dict(bad_fields)}{flag}")
        summary["streams"] += 1
        summary["events"] += n
        summary["breaks"] += breaks
        summary["bad_fields"] += sum(bad_fields.values())

    print()
    print("summary:", dict(summary))
    print()
    print("== snapshot joins")
    snaps = snapshots()
    results = []
    for sym, label, t_ns, body, limit in snaps:
        try:
            snap = parse_depth_snapshot(body, symbol=sym, requested_limit=limit)
        except Exception as exc:  # noqa: BLE001
            print("  snapshot parse error", label, exc)
            continue
        L = snap.last_update_id
        cands = [(k, v) for k, v in events.items() if k[1] == sym]
        if not cands:
            print(f"  {label:36s} {sym:20s} L={L}: no depth stream for this symbol in any capture")
            continue
        for (src, symbol, stream), seq in cands:
            first_u, last_u = seq[0][1].first_id, seq[-1][1].last_id
            t_first, t_last = seq[0][0], seq[-1][0]
            if not (t_first - 5e9 <= t_ns <= t_last + 5e9) or t_ns == 0:
                continue
            speed_ok = True
            book = LocalOrderBook(sym, 1000, 10)
            before = [d for r, d in seq if r <= t_ns]
            after = [d for r, d in seq if r > t_ns]
            for d in before:
                book.buffer(d)
            outcome = book.load_snapshot(snap)
            join = book.last_join
            rule = join.rule.value if join and join.rule else None
            applied = collections.Counter()
            for d in after:
                if book.state not in (BookState.SEEDED, BookState.SYNCED):
                    break
                applied[book.apply(d).value] += 1
            ref, why = reference_book(body, [d for _, d in seq], L)
            cmp = ""
            if ref is not None and book.is_usable:
                bids, asks, last = ref
                view = book.view(None)
                # compare inside the known range
                mism = 0
                n_cmp = 0
                for price, qty in view.bids:
                    n_cmp += 1
                    if bids.get(price) != qty:
                        mism += 1
                for price, qty in view.asks:
                    n_cmp += 1
                    if asks.get(price) != qty:
                        mism += 1
                cmp = f"levels compared={n_cmp} mismatches={mism} last_id local={book.last_update_id} ref={last}"
            print(f"  {label:36s} {sym:20s} L={L} req={limit} src={src} stream={stream}: before={len(before)} after={len(after)} -> {outcome.value} rule={rule} first=(U={join.first_id if join else None} u={join.last_id if join else None} pu={join.prev_id if join else None}) dropped_old={join.dropped_old if join else None} applied={dict(applied)} state={book.state.value} ref={why} {cmp}")
            results.append((label, sym, src, stream, outcome.value, rule, book.state.value))

            # all positions
            if before or after:
                idxs = list(range(0, len(seq) + 1))
                random.shuffle(idxs)
                idxs = sorted(set(idxs[:40] + [0, len(seq)]))
                finals = collections.Counter()
                states = collections.Counter()
                top_hashes = set()
                for k in idxs:
                    b2 = LocalOrderBook(sym, 1000, 10)
                    for _, d in seq[:k]:
                        b2.buffer(d)
                    o2 = b2.load_snapshot(snap)
                    for _, d in seq[k:]:
                        if b2.state not in (BookState.SEEDED, BookState.SYNCED):
                            break
                        b2.apply(d)
                    states[(o2.value, b2.state.value)] += 1
                    if b2.state is BookState.SYNCED:
                        v = b2.view(None)
                        top_hashes.add((b2.last_update_id, hash(tuple(v.bids[:50])), hash(tuple(v.asks[:50]))))
                print(f"      all-positions: {len(idxs)} runs, (sync outcome, final state) = {dict(states)}; distinct final SYNCED books: {len(top_hashes)}")


if __name__ == "__main__":
    main()
