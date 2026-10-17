"""Offline analysis of the live-shapes captures (collector: lab.py).

Run:  C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -I -X utf8 analyze.py [section ...]
Sections: offsets rates latency chain sync shapes samples bytes (default: all)
Writes out/analysis-<section>.json and prints a summary.  Pure standard library.
"""
from __future__ import annotations

import bisect
import collections
import json
import math
import statistics
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(r"C:/Users/NSDAA/CRYPTO/.cache/design/live-shapes")
CAPS, OUT, SAMPLES = ROOT / "captures", ROOT / "out", ROOT / "samples"

FAMILY = {
    "BTCUSDT": "usdm-perp", "NVDAUSDT": "usdm-tradfi", "XAUUSDT": "usdm-tradfi", "NAVERUSDT": "usdm-tradfi",
    "ANTHROPICUSDT": "usdm-tradfi", "BTCUSDT_261225": "usdm-quarterly", "BTCUSD_PERP": "coinm",
}


def pct(vals, p):
    if not vals:
        return None
    s = sorted(vals)
    k = (len(s) - 1) * p / 100.0
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def dist(vals):
    if not vals:
        return None
    return dict(n=len(vals), min=min(vals), p1=pct(vals, 1), p5=pct(vals, 5), p25=pct(vals, 25), p50=pct(vals, 50),
                p75=pct(vals, 75), p95=pct(vals, 95), p99=pct(vals, 99), p999=pct(vals, 99.9), max=max(vals),
                mean=statistics.fmean(vals), stdev=statistics.pstdev(vals), neg_frac=sum(1 for v in vals if v < 0) / len(vals))


def load_capture(name):
    """-> (frames, marks, meta); frames = list of (t_recv_ms, raw, obj)."""
    frames, marks = [], []
    for ln in (CAPS / f"{name}.log").open("r", encoding="utf-8"):
        ln = ln.rstrip("\n")
        if ln.startswith("#\t"):
            _, t, js = ln.split("\t", 2)
            d = json.loads(js)
            d["t_ms"] = int(t) / 1e6
            marks.append(d)
            continue
        t, _, raw = ln.partition("\t")
        try:
            obj = json.loads(raw)
        except Exception:
            obj = None
        frames.append((int(t) / 1e6, raw, obj))
    meta = json.loads((OUT / f"{name}-meta.json").read_text(encoding="utf-8")) if (OUT / f"{name}-meta.json").exists() else {}
    return frames, marks, meta


def is_ctl(obj):
    return isinstance(obj, dict) and ("result" in obj or "error" in obj or ("id" in obj and "e" not in obj and "stream" not in obj))


def split_frame(obj):
    """-> (stream, data) for combined frames, (None, obj) for raw frames."""
    if isinstance(obj, dict) and "stream" in obj and "data" in obj:
        return obj["stream"], obj["data"]
    return None, obj


def stream_parts(stream, data):
    """-> (symbol, stype)."""
    if stream is None:  # raw mode: infer from event
        e = data.get("e") if isinstance(data, dict) else None
        s = data.get("s") if isinstance(data, dict) else None
        return s, {"depthUpdate": "depth@100ms"}.get(e, e)
    if stream.startswith("!") or stream == "tradingSession":
        return None, stream
    sym, _, st = stream.partition("@")
    return sym.upper(), st


def event_time(data):
    if isinstance(data, dict):
        return data.get("E")
    if isinstance(data, list) and data and isinstance(data[0], dict):
        return data[0].get("E")
    return None


# --------------------------------------------------------------------------------------
# offsets
# --------------------------------------------------------------------------------------
def offsets():
    res = {}
    for tag in ("pre", "mid", "post-dapi", "post"):
        p = OUT / f"offset-{tag}.json"
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            res[tag] = {k: v for k, v in d.items() if k not in ("samples",)}
    return res


def offset_fn():
    """Linear interpolation of the offset centre (server - local, ms) over local time; flat outside the range."""
    pts = []
    for tag in ("pre", "mid", "post-dapi", "post"):
        p = OUT / f"offset-{tag}.json"
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            c = d["centre"] if d.get("consistent") else d.get("fallback", {}).get("centre", d["centre"])
            pts.append((d["t_mid_local_ms"], c, d["lo"], d["hi"], tag))
    pts.sort()
    if not pts:
        return (lambda t: 0.0), []

    def f(t):
        if t <= pts[0][0]:
            return pts[0][1]
        if t >= pts[-1][0]:
            return pts[-1][1]
        for (t0, c0, *_), (t1, c1, *_) in zip(pts, pts[1:]):
            if t0 <= t <= t1:
                return c0 + (c1 - c0) * (t - t0) / (t1 - t0)
        return pts[-1][1]
    return f, pts


# --------------------------------------------------------------------------------------
# main passes over the captures
# --------------------------------------------------------------------------------------
EXPS = ["c1", "c2", "c3", "c4", "c5", "c7"]


def collect():
    """Return per (exp, family, stype) lists of (t_recv_ms, E, nbytes, data)."""
    store = collections.defaultdict(list)
    infos = {}
    for exp in EXPS:
        if not (CAPS / f"{exp}.log").exists():
            continue
        frames, marks, meta = load_capture(exp)
        infos[exp] = dict(marks=marks, meta=meta, n=len(frames))
        bt_win = None
        if exp == "c4":
            ws_ = [m for m in marks if m["k"] == "window_start" and m.get("name") == "!bookTicker"]
            we_ = [m for m in marks if m["k"] == "window_end" and m.get("name") == "!bookTicker"]
            if ws_ and we_:
                bt_win = (ws_[0]["t_ms"], we_[0]["t_ms"])
        for t, raw, obj in frames:
            if obj is None or is_ctl(obj):
                continue
            stream, data = split_frame(obj)
            sym, stype = stream_parts(stream, data)
            fam = FAMILY.get(sym, "all" if sym is None else "other")
            if sym is not None and sym not in FAMILY:
                fam = "other"
            if bt_win and stype == "bookTicker" and bt_win[0] <= t <= bt_win[1]:
                stype, fam = "!bookTicker", "all"  # raw-mode frames inside the !bookTicker window
            store[(exp, fam, stype)].append((t, event_time(data), len(raw.encode("utf-8")), data, sym))
    return store, infos


def window_of(exp, infos, name=None):
    marks = infos[exp]["marks"]
    if name:
        s = [m for m in marks if m["k"] == "window_start" and m.get("name") == name]
        e = [m for m in marks if m["k"] == "window_end" and m.get("name") == name]
        if s and e:
            return s[0]["t_ms"], e[0]["t_ms"]
    op = [m for m in marks if m["k"] == "open"]
    cl = [m for m in marks if m["k"] == "closing"]
    return (op[0]["t_ms"], cl[0]["t_ms"]) if op and cl else (None, None)


def split_by_symbol(store):
    """(exp, fam, stype) -> rows  ==>  (exp, fam, stype, sym) -> rows (sym None for whole-universe streams)."""
    out = collections.defaultdict(list)
    for (exp, fam, stype), rows in store.items():
        if fam == "all":
            out[(exp, fam, stype, None)] = rows
            continue
        for r in rows:
            out[(exp, fam, stype, r[4])].append(r)
    return out


def rates(store, infos):
    out = {}
    for (exp, fam, stype, sym), rows in sorted(split_by_symbol(store).items(), key=lambda kv: tuple(str(x) for x in kv[0])):
        if exp in ("c4", "c5", "c7") and stype in ("!bookTicker", "!markPrice@arr", "!markPrice@arr@1s"):
            t0, t1 = window_of(exp, infos, stype)
        else:
            t0, t1 = window_of(exp, infos)
        if t0 is None:
            continue
        inwin = [r for r in rows if t0 <= r[0] <= t1]
        ts = [r[0] for r in inwin]
        gaps = [b - a for a, b in zip(ts, ts[1:])]
        sz = [r[2] for r in inwin]
        out[f"{exp}|{fam}|{stype}|{sym}"] = dict(
            n=len(inwin), window_s=(t1 - t0) / 1e3, rate_per_s=len(inwin) / ((t1 - t0) / 1e3),
            first_after_open_ms=(ts[0] - t0) if ts else None,
            gap_ms=dict(p50=pct(gaps, 50), p95=pct(gaps, 95), p99=pct(gaps, 99), max=max(gaps) if gaps else None),
            bytes_per_msg=dict(p50=pct(sz, 50), max=max(sz) if sz else None), bytes_per_s=sum(sz) / ((t1 - t0) / 1e3))
    return out


def latency(store, infos):
    f, pts = offset_fn()
    out = {}
    for (exp, fam, stype, sym0), rows in sorted(split_by_symbol(store).items(), key=lambda kv: tuple(str(x) for x in kv[0])):
        vals = []
        vals_T = []
        for t, E, nb, data, sym in rows:
            if E is None:
                continue
            vals.append(t + f(t) - E)
            if isinstance(data, dict) and data.get("T") is not None and stype in ("bookTicker", "depth@100ms"):
                vals_T.append(t + f(t) - data["T"])
        if vals:
            d = dist(vals)
            if vals_T:
                d["vs_T"] = dist(vals_T)
            out[f"{exp}|{fam}|{stype}|{sym0}"] = d
    return out, [(p[4], p[1], p[2], p[3]) for p in pts]


# --------------------------------------------------------------------------------------
# depth chain + official synchronisation
# --------------------------------------------------------------------------------------
def load_snapshots(exp, marks):
    snaps = {}
    for m in marks:
        if m["k"] == "snap_done":
            lab = m["label"]
            body = json.loads((CAPS / f"{exp}-snap-{lab}.json").read_text(encoding="utf-8"))
            snaps[lab] = dict(body=body, t_send=m["t_send_ns"] / 1e6, t_recv=m["t_recv_ns"] / 1e6, rtt_ms=m["rtt_ms"])
    return snaps


def depth_events(rows):
    ev = []
    for t, E, nb, d, sym in rows:
        ev.append(dict(t=t, E=d.get("E"), T=d.get("T"), U=d["U"], u=d["u"], pu=d.get("pu"), b=d["b"], a=d["a"], nb=nb, s=d.get("s")))
    return ev


def chain_stats(ev):
    breaks, u_ne_next, dups, nonmono_E = [], 0, 0, 0
    for i in range(1, len(ev)):
        a, b = ev[i - 1], ev[i]
        if b["pu"] != a["u"]:
            breaks.append(dict(i=i, prev_u=a["u"], pu=b["pu"], U=b["U"], u=b["u"], gap_ms=b["t"] - a["t"]))
        if b["U"] != a["u"] + 1:
            u_ne_next += 1
        if b["u"] == a["u"]:
            dups += 1
        if b["E"] is not None and a["E"] is not None and b["E"] < a["E"]:
            nonmono_E += 1
    gaps = [b["t"] - a["t"] for a, b in zip(ev, ev[1:])]
    nlev = [len(e["b"]) + len(e["a"]) for e in ev]
    return dict(n=len(ev), span_s=(ev[-1]["t"] - ev[0]["t"]) / 1e3 if len(ev) > 1 else 0, pu_ne_prev_u=len(breaks),
                breaks_first=breaks[:5], U_ne_prev_u_plus_1=u_ne_next, duplicate_u=dups, E_non_monotone=nonmono_E,
                inter_arrival_ms=dict(p50=pct(gaps, 50), p95=pct(gaps, 95), p99=pct(gaps, 99), max=max(gaps) if gaps else None),
                levels_per_event=dict(p50=pct(nlev, 50), p95=pct(nlev, 95), max=max(nlev) if nlev else None),
                bytes_per_event=dict(p50=pct([e["nb"] for e in ev], 50), max=max([e["nb"] for e in ev]) if ev else None),
                E_minus_T_ms=dist([e["E"] - e["T"] for e in ev if e["E"] is not None and e["T"] is not None]))


def sync_book(exp, label, ev, snap, bt_rows):
    """Official procedure. Buffer = all events that arrived before the snapshot response; then apply the rest in order."""
    L = snap["body"]["lastUpdateId"]
    t_resp = snap["t_recv"]
    buffered = [e for e in ev if e["t"] <= t_resp]
    live_after = [e for e in ev if e["t"] > t_resp]
    dropped = [e for e in ev if e["u"] < L]  # rule: drop events with u < lastUpdateId (also later arrivals, normally none)
    kept = [e for e in ev if e["u"] >= L]
    res = dict(label=label, lastUpdateId=L, snapshot_rtt_ms=snap["rtt_ms"], snapshot_keys=sorted(snap["body"].keys()),
               n_events_total=len(ev), n_buffered_at_snapshot_response=len(buffered),
               n_live_after_response=len(live_after), n_dropped_u_lt_L=len(dropped), n_kept=len(kept),
               first_buffered_event=dict(U=ev[0]["U"], u=ev[0]["u"]) if ev else None)
    if buffered:
        res["buffer_u_range"] = (buffered[0]["u"], buffered[-1]["u"])
        res["snapshot_L_minus_first_buffered_U"] = L - buffered[0]["U"]
    if not kept:
        res["first_event_condition_met"] = None
        res["note"] = "no event with u >= L arrived in the capture"
        return res
    e0 = kept[0]
    res["first_kept_event"] = dict(U=e0["U"], u=e0["u"], pu=e0["pu"], arrived_before_snapshot_response=e0["t"] <= t_resp,
                                   arrival_minus_snapshot_response_ms=e0["t"] - t_resp)
    res["first_event_condition_met"] = bool(e0["U"] <= L <= e0["u"])
    res["spot_style_condition_met"] = bool(e0["U"] <= L + 1 <= e0["u"])
    res["u_ge_L_events_whose_U_gt_L"] = sum(1 for e in kept if e["U"] > L and e is e0)
    # book
    bids = {Decimal(p): Decimal(q) for p, q in snap["body"]["bids"]}
    asks = {Decimal(p): Decimal(q) for p, q in snap["body"]["asks"]}
    res["initial_book"] = dict(bids=len(bids), asks=len(asks), best_bid=str(max(bids)), best_ask=str(min(asks)),
                               crossed=max(bids) >= min(asks), crossed_or_locked=max(bids) >= min(asks))
    states = []  # (u, t, bid, bidq, ask, askq)
    crossed, locked, removals_unknown, chain_breaks, applied = 0, 0, 0, 0, 0
    prev_u = None
    crossed_examples = []
    for e in kept:
        if prev_u is not None and e["pu"] != prev_u:
            chain_breaks += 1
            res.setdefault("first_break", dict(applied=applied, prev_u=prev_u, pu=e["pu"], U=e["U"], u=e["u"]))
            break  # official rule: restart from the snapshot; stop here
        for side, upd in ((bids, e["b"]), (asks, e["a"])):
            for p, q in upd:
                dp, dq = Decimal(p), Decimal(q)
                if dq == 0:
                    if dp not in side:
                        removals_unknown += 1
                    side.pop(dp, None)
                else:
                    side[dp] = dq
        prev_u = e["u"]
        applied += 1
        if bids and asks:
            bb, ba = max(bids), min(asks)
            if bb >= ba:
                if bb == ba:
                    locked += 1
                else:
                    crossed += 1
                if len(crossed_examples) < 3:
                    crossed_examples.append(dict(u=e["u"], bid=str(bb), ask=str(ba)))
            states.append((e["u"], e["t"], bb, bids[bb], ba, asks[ba], e["U"]))
    res.update(dict(events_applied=applied, chain_breaks_after_first=chain_breaks, book_crossed_events=crossed,
                    book_locked_events=locked, crossed_examples=crossed_examples,
                    zero_qty_removals_of_unknown_level=removals_unknown,
                    final_book=dict(bids=len(bids), asks=len(asks)),
                    empty_side_events=sum(1 for e in kept[:applied] if not e["b"] and not e["a"])))
    # compare with the simultaneous bookTicker stream
    if bt_rows and states:
        by_u = {s[0]: s for s in states}
        u_list = [s[0] for s in states]
        exact_total = exact_eq = exact_diff = 0
        brk_total = brk_eq = 0
        diffs = []
        for t, E, nb, d, sym in bt_rows:
            ub = d["u"]
            if ub < kept[0]["U"] or ub > states[-1][0]:
                continue
            tup = (Decimal(d["b"]), Decimal(d["B"]), Decimal(d["a"]), Decimal(d["A"]))
            if ub in by_u:
                s = by_u[ub]
                exact_total += 1
                if (s[2], s[3], s[4], s[5]) == tup:
                    exact_eq += 1
                else:
                    exact_diff += 1
                    if len(diffs) < 5:
                        diffs.append(dict(u=ub, book=[str(s[2]), str(s[3]), str(s[4]), str(s[5])], ticker=[str(x) for x in tup]))
            else:
                k = bisect.bisect_left(u_list, ub)  # first state with u >= ub
                brk_total += 1
                before = states[k - 1] if k > 0 else None
                after = states[k] if k < len(states) else None
                ok = any(s is not None and (s[2], s[3], s[4], s[5]) == tup for s in (before, after))
                brk_eq += 1 if ok else 0
        # wall-clock aligned: latest local state whose arrival time <= bookTicker arrival
        ts = [s[1] for s in states]
        aligned_total = aligned_eq = aligned_px_eq = 0
        for t, E, nb, d, sym in bt_rows:
            k = bisect.bisect_right(ts, t) - 1
            if k < 0:
                continue
            s = states[k]
            aligned_total += 1
            if (s[2], s[4]) == (Decimal(d["b"]), Decimal(d["a"])):
                aligned_px_eq += 1
            if (s[2], s[3], s[4], s[5]) == (Decimal(d["b"]), Decimal(d["B"]), Decimal(d["a"]), Decimal(d["A"])):
                aligned_eq += 1
        # nearest-in-time local state with identical top-of-book (b,B,a,A): how far apart do the two feeds show the same value?
        idx = collections.defaultdict(list)
        for st_ in states:
            idx[(st_[2], st_[3], st_[4], st_[5])].append(st_[1])
        deltas, unmatched = [], 0
        for t, E, nb, d, sym in bt_rows:
            tup = (Decimal(d["b"]), Decimal(d["B"]), Decimal(d["a"]), Decimal(d["A"]))
            cand = idx.get(tup)
            if not cand or t < states[0][1] or t > states[-1][1]:
                unmatched += 1
                continue
            j = bisect.bisect_left(cand, t)
            near = min((cand[k] for k in (j - 1, j) if 0 <= k < len(cand)), key=lambda x: abs(x - t))
            if abs(near - t) <= 1000:
                deltas.append(near - t)
            else:
                unmatched += 1
        res["same_top_nearest_state_delta_ms"] = dict(matched=len(deltas), unmatched_or_beyond_1s=unmatched, dist=dist(deltas))
        res["vs_bookTicker"] = dict(
            n_bookTicker_msgs=len(bt_rows),
            exact_u_match=dict(total=exact_total, equal=exact_eq, different=exact_diff, examples=diffs),
            u_inside_event=dict(total=brk_total, equal_to_state_before_or_after=brk_eq),
            wall_clock_aligned=dict(total=aligned_total, price_equal=aligned_px_eq, price_and_qty_equal=aligned_eq),
            bookTicker_crossed=sum(1 for t, E, nb, d, s in bt_rows if Decimal(d["b"]) >= Decimal(d["a"])))
    return res


def chain_and_sync(store, infos):
    out = {}
    jobs = [("c2", "usdm-perp", "BTCUSDT"), ("c2", "usdm-tradfi", "NVDAUSDT"), ("c2", "usdm-tradfi", "NAVERUSDT"),
            ("c2", "usdm-quarterly", "BTCUSDT_261225"), ("c3", "coinm", "BTCUSD_PERP")]
    for exp, fam, sym in jobs:
        rows = [r for r in store.get((exp, fam, "depth@100ms"), []) if r[4] == sym]
        if not rows:
            out[f"{exp}|{sym}"] = dict(note="no depth frames")
            continue
        ev = depth_events(rows)
        st = chain_stats(ev)
        snaps = load_snapshots(exp, infos[exp]["marks"])
        snap = snaps.get(sym)
        bt_rows = [r for r in store.get((exp, fam, "bookTicker"), []) if r[4] == sym]
        item = dict(chain=st)
        if snap:
            item["sync"] = sync_book(exp, sym, ev, snap, bt_rows)
        out[f"{exp}|{sym}"] = item
    # cross-host COIN-M depth in c4 (no snapshot): chain only
    rows = [r for r in store.get(("c4", "coinm", "depth@100ms"), [])]
    if rows:
        out["c4|BTCUSD_PERP(via fstream /public)"] = dict(chain=chain_stats(depth_events(rows)))
    return out


# --------------------------------------------------------------------------------------
# shapes vs documented
# --------------------------------------------------------------------------------------
def tname(v):
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "float"
    if isinstance(v, str):
        return "str"
    if v is None:
        return "null"
    if isinstance(v, list):
        return "list"
    return "dict"


DOC = {  # documented fields (connector type files, 2026-10-10) -> type
    "aggTrade": dict(e="str", E="int", s="str", a="int", p="str", q="str", nq="str", f="int", l="int", T="int", m="bool", st="int"),
    "bookTicker": dict(e="str", u="int", E="int", T="int", s="str", ps="str", b="str", B="str", a="str", A="str", st="int"),
    "markPrice": dict(e="str", E="int", s="str", p="str", i="str", P="str", r="str", ap="str", T="int", st="int"),
    "kline": dict(e="str", E="int", s="str", k="dict", **{"k.t": "int", "k.T": "int", "k.s": "str", "k.i": "str", "k.f": "int", "k.L": "int",
                  "k.o": "str", "k.c": "str", "k.h": "str", "k.l": "str", "k.v": "str", "k.n": "int", "k.x": "bool", "k.q": "str",
                  "k.V": "str", "k.Q": "str", "k.B": "str"}),
    "depth": dict(e="str", E="int", T="int", s="str", U="int", u="int", pu="int", b="list", a="list", ps="str", st="int"),
    "forceOrder": dict(e="str", E="int", o="dict", **{"o.s": "str", "o.S": "str", "o.o": "str", "o.f": "str", "o.q": "str", "o.p": "str",
                       "o.ap": "str", "o.X": "str", "o.l": "str", "o.z": "str", "o.T": "int"}),
    "tradingSession": dict(e="str", E="int", t="int", T="int", S="str"),
}


def doc_key(stype):
    if stype in ("aggTrade", "bookTicker", "!bookTicker"):
        return "aggTrade" if stype == "aggTrade" else "bookTicker"
    if stype.startswith("markPrice") or stype.startswith("!markPrice"):
        return "markPrice"
    if stype.startswith("kline"):
        return "kline"
    if stype.startswith("depth"):
        return "depth"
    if stype in ("forceOrder", "!forceOrder@arr"):
        return "forceOrder"
    if stype == "tradingSession":
        return "tradingSession"
    return None


def shapes(store, infos):
    keyinfo = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    examples = {}
    evtypes = collections.defaultdict(collections.Counter)
    for (exp, fam, stype), rows in store.items():
        for t, E, nb, data, sym in rows:
            items = data if isinstance(data, list) else [data]
            for it in items[:50]:
                if not isinstance(it, dict):
                    continue
                evtypes[stype][it.get("e")] += 1
                for k, v in it.items():
                    keyinfo[stype][k][tname(v)] += 1
                    if isinstance(v, dict):
                        for k2, v2 in v.items():
                            keyinfo[stype][f"{k}.{k2}"][tname(v2)] += 1
                    if k in ("b", "a") and isinstance(v, list) and v:
                        keyinfo[stype][f"{k}[]"][tname(v[0])] += 1
                        if isinstance(v[0], list) and v[0]:
                            keyinfo[stype][f"{k}[][]"][tname(v[0][0])] += 1
    diffs = {}
    for stype, kd in keyinfo.items():
        dk = doc_key(stype)
        doc = DOC.get(dk) if dk else None
        seen = {k: dict(c) for k, c in kd.items()}
        d = dict(seen=seen, event_types=dict(evtypes[stype]))
        if doc:
            d["extra_vs_doc"] = sorted(k for k in kd if k not in doc and not k.endswith("[]") and not k.endswith("[][]"))
            d["missing_vs_doc"] = sorted(k for k in doc if k not in kd)
            d["type_mismatch"] = sorted(f"{k}: doc {doc[k]} real {dict(kd[k])}" for k in doc if k in kd and set(kd[k]) != {doc[k]})
        diffs[stype] = d
    return diffs


# --------------------------------------------------------------------------------------
# whole-universe streams: bytes and content
# --------------------------------------------------------------------------------------
def universe(store, infos):
    out = {}
    syms = json.loads((OUT / "symbols-fapi.json").read_text(encoding="utf-8"))
    trading = {s["symbol"] for s in syms if s["status"] == "TRADING"}
    settling = {s["symbol"] for s in syms if s["status"] != "TRADING"}
    cm = {s["symbol"] for s in json.loads((OUT / "symbols-dapi.json").read_text(encoding="utf-8"))}
    for exp, stype in (("c4", "!bookTicker"), ("c5", "!markPrice@arr"), ("c5", "!markPrice@arr@1s")):
        rows = store.get((exp, "all", stype), [])
        if not rows:
            continue
        t0, t1 = window_of(exp, infos, stype)
        marks = infos[exp]["marks"]
        ws = [m for m in marks if m["k"] == "window_start" and m.get("name") == stype]
        we = [m for m in marks if m["k"] == "window_end" and m.get("name") == stype]
        d = dict(window_s=(t1 - t0) / 1e3)
        if ws and we and "raw_bytes" in ws[0]:
            d["wire_bytes"] = we[0]["raw_bytes"] - ws[0]["raw_bytes"]
            d["payload_bytes_counter"] = we[0]["payload_bytes"] - ws[0]["payload_bytes"]
            d["wire_bytes_per_s"] = d["wire_bytes"] / d["window_s"]
        inwin = [r for r in rows if t0 <= r[0] <= t1]
        d["frames"] = len(inwin)
        d["payload_bytes_sum"] = sum(r[2] for r in inwin)
        d["payload_bytes_per_s"] = d["payload_bytes_sum"] / d["window_s"]
        seen = collections.Counter()
        stset = collections.Counter()
        per_sym_times = collections.defaultdict(list)
        elems = 0
        for t, E, nb, data, sym in inwin:
            items = data if isinstance(data, list) else [data]
            for it in items:
                elems += 1
                s = it.get("s")
                seen[s] += 1
                stset[it.get("st")] += 1
                per_sym_times[s].append(t)
        d["elements"] = elems
        d["distinct_symbols"] = len(seen)
        d["st_values"] = dict(stset)
        d["in_exchangeInfo_TRADING"] = len(set(seen) & trading)
        d["TRADING_not_seen"] = sorted(trading - set(seen))[:10]
        d["TRADING_not_seen_n"] = len(trading - set(seen))
        d["non_trading_seen"] = sorted(set(seen) & settling)[:10]
        d["non_trading_seen_n"] = len(set(seen) & settling)
        d["coinm_symbols_seen"] = len(set(seen) & cm)
        d["unknown_symbols"] = sorted(set(seen) - trading - settling - cm)[:10]
        d["per_symbol_msgs"] = dict(p50=pct(list(seen.values()), 50), min=min(seen.values()), max=max(seen.values()))
        # per symbol update spacing (median across symbols of median gap)
        med_gaps = []
        for s, ts in per_sym_times.items():
            g = [b - a for a, b in zip(ts, ts[1:])]
            if g:
                med_gaps.append(statistics.median(g))
        d["per_symbol_median_gap_ms_median_over_symbols"] = pct(med_gaps, 50)
        # frame arrival pattern
        ts = [r[0] for r in inwin]
        gaps = [b - a for a, b in zip(ts, ts[1:])]
        d["frame_gap_ms"] = dict(p50=pct(gaps, 50), p95=pct(gaps, 95), max=max(gaps) if gaps else None)
        out[f"{exp}|{stype}"] = d
    return out


# --------------------------------------------------------------------------------------
# samples
# --------------------------------------------------------------------------------------
SAMPLE_NAMES = {"aggTrade": "aggTrade", "bookTicker": "bookTicker", "markPrice@1s": "markPrice1s", "markPrice": "markPrice3s",
                "kline_1m": "kline1m", "depth@100ms": "depth100ms", "forceOrder": "forceOrder", "!forceOrder@arr": "forceOrderArr",
                "!markPrice@arr": "markPriceArr3s", "!markPrice@arr@1s": "markPriceArr1s", "!bookTicker": "bookTickerAll",
                "tradingSession": "tradingSession", "!contractInfo": "contractInfo"}


def trim(data, nmax=3):
    if isinstance(data, list):
        return dict(_array_len=len(data), _first=[trim(x) for x in data[:nmax]])
    if isinstance(data, dict):
        out = {}
        for k, v in data.items():
            if k in ("b", "a") and isinstance(v, list) and len(v) > 6:
                out[k] = v[:6] + [f"...{len(v)} levels in total"]
            else:
                out[k] = v
        return out
    return data


def samples(store, infos, nper=20):
    SAMPLES.mkdir(exist_ok=True)
    written = {}
    for (exp, fam, stype), rows in sorted(store.items()):
        name = SAMPLE_NAMES.get(stype)
        if name is None or fam == "other":
            continue
        if exp == "c4" and fam == "coinm":
            fam = "coinm-via-fstream"
        elif exp == "c4" and stype == "bookTicker":
            fam = fam + "-rawmode"
        elif exp == "c5" and fam == "coinm":
            fam = "coinm-via-fstream-market"
        if fam == "all":
            fam = {"!bookTicker": "usdm-all", "!markPrice@arr": "usdm-all", "!markPrice@arr@1s": "usdm-all"}.get(stype, "usdm-all")
            if exp == "c3":
                fam = "coinm-all"
        k = 3 if stype.startswith("!markPrice") else nper
        path = SAMPLES / f"{fam}-{name}.jsonl"
        mode = "a" if path in written else "w"
        # one file per (family, stream); if two experiments feed the same file, append and tag the experiment
        if path in written:
            continue
        sel = []
        if fam in ("usdm-tradfi",) and stype in ("aggTrade", "bookTicker", "markPrice@1s", "kline_1m", "depth@100ms", "forceOrder"):
            per_sym = collections.defaultdict(int)
            for r in rows:
                if per_sym[r[4]] < max(5, nper // 3):
                    per_sym[r[4]] += 1
                    sel.append(r)
        else:
            sel = rows[:k]
        with path.open("w", encoding="utf-8", newline="\n") as fh:
            for t, E, nb, data, sym in sel:
                fh.write(json.dumps(dict(exp=exp, t_recv_ms=round(t, 3), bytes=nb, frame=trim(data)), separators=(",", ":")) + "\n")
        written[path] = len(sel)
    # control-frame responses (all experiments) -- includes the error shapes
    ctl = []
    for exp in ("c2", "c4", "c5", "c6", "c7"):
        if not (CAPS / f"{exp}.log").exists():
            continue
        frames, marks, _ = load_capture(exp)
        sent = {}
        for m in marks:
            if m["k"] == "send":
                try:
                    fr = json.loads(m["frame"]) if not m["frame"].endswith("...") else None
                except Exception:
                    fr = None
                sent[fr["id"] if fr else None] = m["frame"][:300]
        for t, raw, obj in frames:
            if is_ctl(obj):
                r = obj
                if isinstance(r.get("result"), list) and len(r["result"]) > 12:
                    r = dict(r, result=r["result"][:6] + [f"...{len(r['result'])} names in total"])
                ctl.append(dict(exp=exp, t_recv_ms=round(t, 3), request=sent.get(obj.get("id")), response=r))
        for m in marks:
            if m["k"] == "closed":
                ctl.append(dict(exp=exp, t_ms=round(m["t_ms"], 3), close=dict(code=m.get("code"), reason=m.get("reason"))))
    with (SAMPLES / "control-responses.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
        for x in ctl:
            fh.write(json.dumps(x, separators=(",", ":")) + "\n")
    written[SAMPLES / "control-responses.jsonl"] = len(ctl)
    # REST samples: depth snapshots (trimmed) and the bookTicker rows
    for exp, sym, fam in (("c2", "BTCUSDT", "usdm-perp"), ("c2", "NVDAUSDT", "usdm-tradfi"), ("c2", "NAVERUSDT", "usdm-tradfi-quiet"),
                          ("c2", "BTCUSDT_261225", "usdm-quarterly"), ("c3", "BTCUSD_PERP", "coinm")):
        pth = CAPS / f"{exp}-snap-{sym}.json"
        if pth.exists():
            b = json.loads(pth.read_text(encoding="utf-8"))
            t = dict(b, bids=b["bids"][:5] + [f"...{len(b['bids'])} levels"], asks=b["asks"][:5] + [f"...{len(b['asks'])} levels"])
            out_p = SAMPLES / f"{fam}-restDepth1000.jsonl"
            out_p.write_text(json.dumps(t, separators=(",", ":")) + "\n", encoding="utf-8")
            written[out_p] = 1
    btp = OUT / "rest-bookTicker-fapi.json"
    if btp.exists():
        rows = json.loads(btp.read_text(encoding="utf-8"))
        keep = [r for r in rows if r["symbol"] in ("BTCUSDT", "NVDAUSDT", "XAUUSDT", "NAVERUSDT", "BTCUSDT_261225", "BTCUSDT_260925")][:20]
        out_p = SAMPLES / "usdm-all-restBookTicker.jsonl"
        out_p.write_text("\n".join(json.dumps(r, separators=(",", ":")) for r in keep) + "\n", encoding="utf-8")
        written[out_p] = len(keep)
    return {p.name: n for p, n in written.items()}


# --------------------------------------------------------------------------------------
# extras: liveness of quiet symbols, array chunking, forceOrder, tradingSession, connection timings
# --------------------------------------------------------------------------------------
def extras(store, infos):
    out = {}
    fapi = {x["symbol"]: x for x in json.loads((OUT / "symbols-fapi.json").read_text(encoding="utf-8"))}
    # (a) per-symbol liveness: markPrice@1s heartbeat vs event-driven streams
    live = {}
    for (exp, fam, stype, sym), rows in sorted(split_by_symbol(store).items(), key=lambda kv: tuple(str(x) for x in kv[0])):
        if exp not in ("c1", "c2") or sym is None or stype not in ("markPrice@1s", "bookTicker", "depth@100ms", "aggTrade", "kline_1m"):
            continue
        t0, t1 = window_of(exp, infos)
        ts = [r[0] for r in rows if t0 <= r[0] <= t1]
        gaps = [b - a for a, b in zip(ts, ts[1:])]
        edge_first = (ts[0] - t0) if ts else None
        edge_last = (t1 - ts[-1]) if ts else None
        live[f"{exp}|{sym}|{stype}"] = dict(n=len(ts), rate=len(ts) / ((t1 - t0) / 1e3), max_gap_ms=max(gaps) if gaps else None,
                                            p99_gap_ms=pct(gaps, 99), first_after_open_ms=edge_first, last_to_close_ms=edge_last)
    out["liveness"] = live
    # (b) mark price content for tradfi symbols: do index / mark prices move while the underlying market is closed?
    mp = {}
    for (exp, fam, stype, sym), rows in split_by_symbol(store).items():
        if exp == "c1" and stype == "markPrice@1s" and sym:
            ps = [r[3]["p"] for r in rows]
            idx = [r[3]["i"] for r in rows]
            mp[sym] = dict(n=len(rows), distinct_markPrice=len(set(ps)), distinct_index=len(set(idx)), first=rows[0][3], last=rows[-1][3],
                           E_minus_integer_second_ms=dist([r[3]["E"] % 1000 for r in rows]))
    out["markPrice_content"] = mp
    # (c) array chunking of !markPrice@arr
    ch = {}
    for st in ("!markPrice@arr", "!markPrice@arr@1s"):
        rows = store.get(("c5", "all", st), [])
        by_chunk = collections.defaultdict(list)
        for t, E, nb, data, sym in rows:
            first_syms = [x["s"] for x in data]
            key = len(data)
            ctypes = collections.Counter(fapi[s]["contractType"] if s in fapi else "not-in-fapi-exchangeInfo" for s in first_syms)
            sts = collections.Counter(x["st"] for x in data)
            by_chunk[key].append((t, E, nb, ctypes, sts))
        ch[st] = {str(k): dict(frames=len(v), bytes=v[0][2], contract_types=dict(v[0][3]), st=dict(v[0][4]),
                               E_minus_second_ms=dist([(x[1] % 1000) for x in v]),
                               recv_minus_E_raw_ms=dist([x[0] - x[1] for x in v])) for k, v in by_chunk.items()}
    out["markPrice_arr_chunks"] = ch
    # (d) liquidations
    fo = {}
    for (exp, fam, stype), rows in store.items():
        if stype in ("forceOrder", "!forceOrder@arr"):
            sts = collections.Counter(r[3]["o"].get("st") for r in rows)
            syms = collections.Counter(r[3]["o"].get("s") for r in rows)
            xs = collections.Counter(r[3]["o"].get("X") for r in rows)
            gaps_E = [b[1] - a[1] for a, b in zip(rows, rows[1:])]
            fo[f"{exp}|{fam}|{stype}"] = dict(n=len(rows), st=dict(sts), top_symbols=syms.most_common(5), X=dict(xs),
                                             min_gap_E_ms=min(gaps_E) if gaps_E else None, example=rows[0][3] if rows else None,
                                             unique_symbols=len(syms))
    out["forceOrder"] = fo
    # (e) tradingSession
    ts_rows = store.get(("c1", "all", "tradingSession"), [])
    sess = collections.defaultdict(lambda: dict(n=0, S=collections.Counter(), t=set(), T=set()))
    for t, E, nb, d, sym in ts_rows:
        x = sess[d["e"]]
        x["n"] += 1
        x["S"][d["S"]] += 1
        x["t"].add(d["t"])
        x["T"].add(d["T"])
    out["tradingSession"] = {k: dict(n=v["n"], S=dict(v["S"]), t_values=sorted(v["t"]), T_values=sorted(v["T"])) for k, v in sess.items()}
    # (f) connection timings from meta files
    conn = {}
    for exp in ("c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"):
        mp_ = OUT / f"{exp}-meta.json"
        if mp_.exists():
            m = json.loads(mp_.read_text(encoding="utf-8"))
            conn[exp] = {k: m.get(k) for k in ("url", "connect_ms", "first_data_after_open_ms", "first_data_after_subscribe_send_ms",
                                               "subscribe_ack_ms", "close_handshake_ms", "duration_s", "remote", "pings_ms", "n_msgs",
                                               "n_bytes", "raw_bytes")}
            conn[exp]["url"] = (conn[exp]["url"] or "")[:90]
            conn[exp]["extensions"] = (m.get("response_headers") or {}).get("Sec-WebSocket-Extensions")
            conn[exp]["close"] = m.get("close_info")
    out["connections"] = conn
    return out


def extras2(store, infos):
    out = {}
    f, pts = offset_fn()
    # (a) forceOrder: per-symbol spacing (documented: at most one snapshot per symbol per 1000 ms)
    fo = {}
    for exp in ("c1", "c3"):
        rows = store.get((exp, "all", "!forceOrder@arr"), [])
        by = collections.defaultdict(list)
        for r in rows:
            by[r[3]["o"]["s"]].append(r[3]["E"])
        gaps = [b - a for v in by.values() for a, b in zip(v, v[1:])]
        fo[exp] = dict(events=len(rows), symbols=len(by), per_symbol_gap_ms=dict(min=min(gaps) if gaps else None, p5=pct(gaps, 5), p50=pct(gaps, 50)),
                       n_gaps_below_1000ms=sum(1 for g in gaps if g < 1000), n_gaps=len(gaps))
    out["forceOrder_spacing"] = fo
    # (b) kline frames around candle boundaries for quiet / active symbols
    kl = {}
    for (exp, fam, stype, sym), rows in split_by_symbol(store).items():
        if exp == "c1" and stype == "kline_1m" and sym:
            xs = [r for r in rows if r[3]["k"]["x"]]
            kl[sym] = dict(n=len(rows), closed_frames=len(xs),
                           closed_example=xs[0][3] if xs else None,
                           first=rows[0][3], interval_distinct=sorted({r[3]["k"]["i"] for r in rows}),
                           E_minus_kT_for_closed_ms=[r[3]["E"] - r[3]["k"]["T"] for r in xs][:5],
                           t_start_values=sorted({r[3]["k"]["t"] for r in rows}))
    out["kline"] = kl
    # (c) sync freshness: REST depth E/T versus stream event E around L
    fr = {}
    for exp, sym, fam in (("c2", "BTCUSDT", "usdm-perp"), ("c2", "NVDAUSDT", "usdm-tradfi"), ("c2", "NAVERUSDT", "usdm-tradfi"),
                          ("c2", "BTCUSDT_261225", "usdm-quarterly"), ("c3", "BTCUSD_PERP", "coinm")):
        snaps = load_snapshots(exp, infos[exp]["marks"])
        sn = snaps.get(sym)
        if not sn:
            continue
        ev = depth_events([r for r in store.get((exp, fam, "depth@100ms"), []) if r[4] == sym])
        L = sn["body"]["lastUpdateId"]
        e0 = next((e for e in ev if e["u"] >= L), None)
        mid_local = (sn["t_send"] + sn["t_recv"]) / 2
        fr[f"{exp}|{sym}"] = dict(snapshot_E=sn["body"].get("E"), snapshot_T=sn["body"].get("T"),
                                  snapshot_recv_corrected_minus_E_ms=sn["t_recv"] + f(sn["t_recv"]) - sn["body"].get("E", 0),
                                  rtt_ms=sn["rtt_ms"], first_event_E=e0["E"] if e0 else None, first_event_T=e0["T"] if e0 else None,
                                  snapshot_E_minus_first_event_E_ms=(sn["body"].get("E", 0) - e0["E"]) if e0 else None,
                                  snapshot_T_minus_first_event_T_ms=(sn["body"].get("T", 0) - e0["T"]) if e0 else None,
                                  n_levels=(len(sn["body"]["bids"]), len(sn["body"]["asks"])),
                                  snapshot_bytes=len(json.dumps(sn["body"])),
                                  deepest_bid=sn["body"]["bids"][-1][0], deepest_ask=sn["body"]["asks"][-1][0],
                                  best_bid=sn["body"]["bids"][0][0], best_ask=sn["body"]["asks"][0][0])
    out["snapshot_freshness"] = fr
    # (d) peak message rates per second, per connection (data frames)
    peak = {}
    for exp in ("c1", "c2", "c3"):
        ts = collections.Counter()
        for (e, fam, st), rows in store.items():
            if e != exp:
                continue
            for r in rows:
                ts[int(r[0] // 1000)] += 1
        if ts:
            vals = sorted(ts.values())
            peak[exp] = dict(mean_per_s=statistics.fmean(vals), p50=pct(vals, 50), p99=pct(vals, 99), max=vals[-1])
    out["peak_msgs_per_s"] = peak
    # (e) connection timing for c6 / c7 from marks (their runs aborted before meta was written)
    conn = {}
    for exp in ("c6", "c7"):
        if not (CAPS / f"{exp}.log").exists():
            continue
        frames, marks, _ = load_capture(exp)
        op = [m for m in marks if m["k"] == "open"]
        cl = [m for m in marks if m["k"] == "closed"]
        conn[exp] = dict(connect_ms=op[0]["connect_ms"] if op else None, closed=cl[0] if cl else None,
                         acks=[(m["id"], round(m["ack_ms"])) for m in marks if m["k"] == "ack"][:40])
    out["aborted_runs"] = conn
    # (f) wrapper overhead in combined mode: bytes of '{"stream":"...","data":' + '}'
    ov = {}
    for exp in ("c1", "c2"):
        n = 0
        tot = 0
        wrap = 0
        for ln in (CAPS / f"{exp}.log").open("r", encoding="utf-8"):
            if ln.startswith("#"):
                continue
            _, _, raw = ln.rstrip("\n").partition("\t")
            if raw.startswith('{"stream"'):
                j = raw.index('"data":')
                wrap += len(raw[: j + 7]) + 1
                tot += len(raw)
                n += 1
        ov[exp] = dict(frames=n, mean_wrapper_bytes=wrap / n, mean_frame_bytes=tot / n, wrapper_fraction=wrap / tot)
    out["wrapper_overhead"] = ov
    # (g) REST bookTicker ages at the time of the call (quiet TradFi symbols)
    bt = json.loads((OUT / "rest-bookTicker-fapi.json").read_text(encoding="utf-8"))
    meta = json.loads((OUT / "rest-bookTicker-fapi.meta.json").read_text(encoding="utf-8"))
    fapi = {x["symbol"]: x for x in json.loads((OUT / "symbols-fapi.json").read_text(encoding="utf-8"))}
    now = meta["t_recv_ns"] / 1e6 + f(meta["t_recv_ns"] / 1e6)
    ages = collections.defaultdict(list)
    for r in bt:
        sx = fapi.get(r["symbol"])
        key = sx["contractType"] + "/" + sx["status"] if sx else "not-in-exchangeInfo"
        ages[key].append((now - r["time"]) / 1e3)
    out["rest_bookTicker_age_s"] = {k: dict(n=len(v), p50=pct(v, 50), p95=pct(v, 95), max=max(v), over_60s=sum(1 for x in v if x > 60), over_600s=sum(1 for x in v if x > 600))
                                    for k, v in ages.items()}
    out["rest_bookTicker_keys"] = sorted(bt[0].keys())
    return out


def main():
    want = sys.argv[1:] or ["offsets", "rates", "latency", "chain", "shapes", "universe", "extras", "extras2", "samples"]
    store, infos = collect()
    res = {}
    if "offsets" in want:
        res["offsets"] = offsets()
        f, pts = offset_fn()
        res["offsets_interp_points"] = [(p[4], round(p[1], 1), round(p[2], 1), round(p[3], 1)) for p in pts]
    if "rates" in want:
        res["rates"] = rates(store, infos)
    if "latency" in want:
        res["latency"], res["latency_offset_points"] = latency(store, infos)
    if "chain" in want:
        res["chain_sync"] = chain_and_sync(store, infos)
    if "shapes" in want:
        res["shapes"] = shapes(store, infos)
    if "universe" in want:
        res["universe"] = universe(store, infos)
    if "extras" in want:
        res["extras"] = extras(store, infos)
    if "extras2" in want:
        res["extras2"] = extras2(store, infos)
    if "samples" in want:
        res["samples"] = samples(store, infos)
    for k, v in res.items():
        (OUT / f"analysis-{k}.json").write_text(json.dumps(v, indent=1, default=str), encoding="utf-8")
    print(json.dumps(res, indent=1, default=str)[:200000])


if __name__ == "__main__":
    main()
