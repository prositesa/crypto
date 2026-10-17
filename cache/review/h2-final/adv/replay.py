"""Replay the raw captured Binance depth streams through LocalOrderBook (T4 adversary review)."""

import gzip
import json
import os
import random
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ref_book import RefBook  # noqa: E402
from trader_domain import order_book as ob  # noqa: E402

DESIGN = "C:/Users/NSDAA/CRYPTO/.cache/design"
D = Decimal


def levels(raw):
    return tuple((D(p), D(q)) for p, q in raw)


def to_delta(data, rejected):
    try:
        return ob.DepthDelta(
            symbol=data["s"],
            first_id=data["U"],
            last_id=data["u"],
            prev_id=data["pu"],
            event_ms=data["E"],
            tx_ms=data["T"],
            bids=levels(data["b"]),
            asks=levels(data["a"]),
        )
    except ValueError as exc:
        rejected.append((data.get("U"), str(exc)))
        return None


def to_snapshot(body, limit):
    return ob.DepthSnapshot(
        last_update_id=body["lastUpdateId"],
        event_ms=body["E"],
        tx_ms=body["T"],
        bids=levels(body["bids"]),
        asks=levels(body["asks"]),
        requested_limit=limit,
    )


# --------------------------------------------------------------------------------------------
# sources: each is dict(name, symbol, events=[(recv_ns, data)], snaps=[(label, body, limit, t_recv_ns|None)])
# --------------------------------------------------------------------------------------------


def src_w7():
    rows = [json.loads(line) for line in gzip.open(f"{DESIGN}/ws-streams/w7_orderbook.jsonl.gz", "rt", encoding="utf-8")]
    streams = {
        "BTCUSDT": "btcusdt@depth@100ms",
        "ATOMUSDT": "atomusdt@depth@100ms",
        "XAUUSDT": "xauusdt@depth@100ms",
        "BTCUSDT_261225": "btcusdt_261225@depth@100ms",
    }
    out = []
    for sym, st in streams.items():
        events = []
        for r in rows:
            m = json.loads(r["m"])
            if m.get("stream") == st:
                events.append((r["r"], m["data"]))
        snaps = []
        for tag in ("a", "b"):
            rec = json.load(open(f"{DESIGN}/ws-streams/ob_snap_{sym}_{tag}.json", encoding="utf-8"))
            snaps.append((tag, json.loads(rec["body"]), rec["limit"], rec["t1"]))
        out.append(dict(name=f"w7:{sym}", symbol=sym, events=events, snaps=snaps))
    return out


def src_c_log(log, snaps_spec):
    """live-shapes captures: lines 'recv_ns TAB frame'; snapshot timing from rest-log.jsonl."""
    timing = {}
    for line in open(f"{DESIGN}/live-shapes/captures/rest-log.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r["tag"].startswith("snap:"):
            timing[r["tag"]] = r["t_recv_ns"]
    events = {}
    with open(f"{DESIGN}/live-shapes/captures/{log}", encoding="utf-8") as f:
        for line in f:
            if "depthUpdate" not in line or line.startswith("#"):
                continue
            ts, _, frame = line.partition("\t")
            m = json.loads(frame)
            st = m.get("stream", "")
            if st.endswith("@depth@100ms"):
                events.setdefault(m["data"]["s"], []).append((int(ts), m["data"]))
    out = []
    for sym, file, tag, limit in snaps_spec:
        body = json.load(open(f"{DESIGN}/live-shapes/captures/{file}", encoding="utf-8"))
        out.append(
            dict(name=f"{log}:{sym}", symbol=sym, events=events[sym], snaps=[("a", body, limit, timing.get(tag))])
        )
    return out


def src_c8():
    out = {}
    snaps = {}
    with open(f"{DESIGN}/dq-rules/ws_c8.jsonl", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r.get("kind") == "msg" and r.get("e") == "depthUpdate" and "@depth@" in r.get("st", ""):
                data = {k: r[k] for k in ("s", "E", "T", "U", "u", "pu", "b", "a")}
                out.setdefault(r["s"], []).append((r["rw"], data))
    res = []
    for sym in out:
        path = f"{DESIGN}/dq-rules/snap_c8_{sym}.json"
        if not os.path.exists(path):
            continue
        body = json.load(open(path, encoding="utf-8"))
        res.append(dict(name=f"c8:{sym}", symbol=sym, events=out[sym], snaps=[("a", body, 100, None)]))
    return res


def all_sources():
    srcs = []
    srcs += src_w7()
    srcs += src_c_log(
        "c2.log",
        [
            ("BTCUSDT", "c2-snap-BTCUSDT.json", "snap:c2:BTCUSDT", 1000),
            ("BTCUSDT_261225", "c2-snap-BTCUSDT_261225.json", "snap:c2:BTCUSDT_261225", 1000),
            ("NAVERUSDT", "c2-snap-NAVERUSDT.json", "snap:c2:NAVERUSDT", 1000),
            ("NVDAUSDT", "c2-snap-NVDAUSDT.json", "snap:c2:NVDAUSDT", 1000),
        ],
    )
    srcs += src_c_log("c3.log", [("BTCUSD_PERP", "c3-snap-BTCUSD_PERP.json", "snap:c3:BTCUSD_PERP", 1000)])
    srcs += src_c8()
    return srcs


# --------------------------------------------------------------------------------------------


def oracle(snapshot, deltas):
    """Independent plain-dict replay: returns (join_kind, final_bids, final_asks, last, chain_ok)."""
    L = snapshot.last_update_id
    kept = [d for d in deltas if d.last_id >= L]
    bids = dict(snapshot.bids)
    asks = dict(snapshot.asks)
    if not kept:
        return ("none", bids, asks, L, True)
    first = kept[0]
    if first.first_id <= L <= first.last_id:
        kind = "U<=L<=u" + ("(u==L)" if first.last_id == L else "")
    elif first.prev_id == L:
        kind = "pu==L"
    else:
        return ("stale", bids, asks, L, False)
    last = None
    chain_ok = True
    for d in kept:
        if last is not None:
            if d.last_id <= last:
                continue
            if d.prev_id != last:
                chain_ok = False
                break
        for p, q in d.bids:
            if q == 0:
                bids.pop(p, None)
            else:
                bids[p] = q
        for p, q in d.asks:
            if q == 0:
                asks.pop(p, None)
            else:
                asks[p] = q
        last = d.last_id
    return (kind, bids, asks, last, chain_ok)


def frontier(snapshot, side):
    levels_ = snapshot.bids if side == "b" else snapshot.asks
    lim = snapshot.requested_limit
    if not levels_ or (lim is not None and len(levels_) < lim):
        return None
    return levels_[-1][0]


def restrict(book, front, is_bid):
    if front is None:
        return dict(book)
    return {p: q for p, q in book.items() if (p >= front if is_bid else p <= front)}


def main():
    sources = all_sources()
    total_events = 0
    problems = []
    print(f"{'source':26} {'events':>6} {'rej':>3} {'chain':>5} {'join':>12} {'ignored':>7} {'unk_rm':>6} {'beyond':>6} {'k-runs':>6} {'k-diverge':>9}")
    for src in sources:
        rejected = []
        deltas = [to_delta(d, rejected) for _, d in src["events"]]
        recv = [t for t, _ in src["events"]]
        keep = [(t, d) for t, d in zip(recv, deltas, strict=True) if d is not None]
        deltas = [d for _, d in keep]
        recv = [t for t, _ in keep]
        total_events += len(deltas)
        chain_breaks = sum(1 for i in range(1, len(deltas)) if deltas[i].prev_id != deltas[i - 1].last_id)
        label, body, limit, t_snap = src["snaps"][0]
        snapshot = to_snapshot(body, limit)
        kind, o_bids, o_asks, o_last, chain_ok = oracle(snapshot, deltas)
        # --- run for every split k: events 0..k-1 arrive before the snapshot
        diverge = 0
        runs = 0
        n = len(deltas)
        ks = sorted(set(list(range(0, min(n, 40) + 1)) + list(range(0, n + 1, max(1, n // 25))) + [n]))
        finals = set()
        counters = None
        for k in ks:
            real = ob.LocalOrderBook(src["symbol"], 10_000, 10)
            ref = RefBook(src["symbol"], 10_000, 10)
            for d in deltas[:k]:
                real.buffer(d)
                ref.buffer(d)
            out = real.load_snapshot(snapshot)
            rout = ref.load_snapshot(snapshot)
            assert out.value == rout, (src["name"], k, out, rout)
            for d in deltas[k:]:
                if real.state.value in ("EMPTY", "BUFFERING", "STALE_SNAPSHOT"):
                    a = real.buffer(d).value
                    b = ref.buffer(d)
                else:
                    a = real.apply(d).value
                    b = ref.apply(d)
                if a != b:
                    problems.append((src["name"], k, "real/ref outcome", a, b))
            runs += 1
            bids_real = dict(real._bids.quantities)  # noqa: SLF001
            asks_real = dict(real._asks.quantities)  # noqa: SLF001
            if bids_real != ref.bids or asks_real != ref.asks:
                problems.append((src["name"], k, "real/ref content differs"))
            if real.state.value != ref.state:
                problems.append((src["name"], k, "state", real.state.value, ref.state))
            sig = (real.state.value, real.last_update_id, len(bids_real), len(asks_real))
            finals.add(sig)
            if kind not in ("stale", "none") and chain_ok:
                want_b = restrict(o_bids, frontier(snapshot, "b"), True)
                want_a = restrict(o_asks, frontier(snapshot, "a"), False)
                if bids_real != want_b or asks_real != want_a or real.state.value != "SYNCED":
                    diverge += 1
                    problems.append((src["name"], k, "final differs from oracle", real.state.value, out.value))
            counters = real.counters
        print(
            f"{src['name']:26} {n:6d} {len(rejected):3d} {chain_breaks:5d} {kind:>12} "
            f"{counters.events_ignored_old:7d} {counters.unknown_level_removals:6d} {counters.levels_beyond_frontier:6d} {runs:6d} {diverge:9d}"
        )
        if rejected:
            problems.append((src["name"], "constructor rejected real events", rejected[:3]))
        if len(finals) != 1 and kind not in ("stale",):
            problems.append((src["name"], "finals differ over k", sorted(finals)[:4]))
    print(f"total depth events replayed: {total_events}")
    print(f"problems: {len(problems)}")
    for p in problems[:12]:
        print("  ", p)
    return 1 if problems else 0


def second_snapshot_alignment():
    """w7: snapshot a joins, events follow, compare with the REAL snapshot b at its update id."""
    rows = []
    for src in src_w7():
        rejected = []
        deltas = [to_delta(d, rejected) for _, d in src["events"]]
        (_, body_a, lim_a, t_a), (_, body_b, lim_b, t_b) = src["snaps"]
        snap_a = to_snapshot(body_a, lim_a)
        snap_b = to_snapshot(body_b, lim_b)
        recv = [t for t, _ in src["events"]]
        k = sum(1 for t in recv if t < t_a)  # events that had arrived when the response arrived
        real = ob.LocalOrderBook(src["symbol"], 10_000, 10)
        for d in deltas[:k]:
            real.buffer(d)
        out = real.load_snapshot(snap_a)
        applied_to = None
        Lb = snap_b.last_update_id
        exact = None
        touched_inside = None
        for i in range(k, len(deltas)):
            d = deltas[i]
            if real.state.value in ("BUFFERING", "EMPTY", "STALE_SNAPSHOT"):
                real.buffer(d)
            else:
                real.apply(d)
            if real.state.value == "SYNCED" and d.last_id >= Lb and applied_to is None:
                applied_to = i
                exact = d.last_id == Lb
                touched_inside = (d.first_id <= Lb <= d.last_id) and d.last_id != Lb
                break
            if real.state.value in ("DESYNC", "STALE_SNAPSHOT"):
                break
        # also catch the case where the replay inside load_snapshot already passed Lb
        res = dict(sym=src["symbol"], a_out=out.value, state=real.state.value, k=k, stopped_at=applied_to)
        if real.state.value == "SYNCED" and applied_to is None and real.last_update_id is not None and real.last_update_id >= Lb:
            res["note"] = "snapshot a replay already passed Lb"
        if applied_to is not None:
            fb = frontier(snap_b, "b")
            fa = frontier(snap_b, "a")
            fb2 = real._bids.frontier  # noqa: SLF001
            fa2 = real._asks.frontier  # noqa: SLF001
            lo = max([x for x in (fb, fb2) if x is not None], default=None)
            hi = min([x for x in (fa, fa2) if x is not None], default=None)
            b_local = restrict(dict(real._bids.quantities), lo, True)  # noqa: SLF001
            a_local = restrict(dict(real._asks.quantities), hi, False)  # noqa: SLF001
            b_snap = restrict(dict(snap_b.bids), lo, True)
            a_snap = restrict(dict(snap_b.asks), hi, False)
            touched_b = {p for p, _ in deltas[applied_to].bids} if touched_inside else set()
            touched_a = {p for p, _ in deltas[applied_to].asks} if touched_inside else set()
            diff_b = {p for p in set(b_local) | set(b_snap) if b_local.get(p) != b_snap.get(p) and p not in touched_b}
            diff_a = {p for p in set(a_local) | set(a_snap) if a_local.get(p) != a_snap.get(p) and p not in touched_a}
            top = real.top()
            sb_best = max(snap_b.bids)[0]
            sa_best = min(snap_b.asks)[0]
            top_equal = (top.bid, top.ask) == (sb_best, sa_best) if not touched_inside else None
            res.update(
                Lb=Lb,
                exact=exact,
                inside=touched_inside,
                diff_bid_levels=len(diff_b),
                diff_ask_levels=len(diff_a),
                compared_bid=len(b_snap),
                compared_ask=len(a_snap),
                top_equal=top_equal,
                version=real.version,
            )
        rows.append(res)
    return rows


if __name__ == "__main__":
    code = main()
    print()
    print("snapshot b alignment (real snapshot b against the local book at its update id):")
    for row in second_snapshot_alignment():
        print("  ", row)
    sys.exit(code)
