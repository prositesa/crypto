"""Scratch: build trimmed order-book replay fixtures from captured public data (T4)."""

import gzip
import json
import os

D = "C:/Users/NSDAA/CRYPTO/.cache/design/"
OUT = "C:/Users/NSDAA/CRYPTO/tests/unit/domain/data/"
os.makedirs(OUT, exist_ok=True)


def dump(name, obj):
    path = OUT + name
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(obj, handle, separators=(",", ":"), ensure_ascii=True)
        handle.write("\n")
    print(name, os.path.getsize(path))


def trim(snapshot, limit):
    out = dict(snapshot)
    out["bids"] = snapshot["bids"][:limit]
    out["asks"] = snapshot["asks"][:limit]
    return out


def snap_obj(body):
    return {k: body[k] for k in ("lastUpdateId", "E", "T", "bids", "asks")}


# ---- w7 (ws-streams): BTCUSDT, BTCUSDT_261225, XAUUSDT, ATOMUSDT
rows = [
    json.loads(line)
    for line in gzip.open(D + "ws-streams/w7_orderbook.jsonl.gz", "rt", encoding="utf-8")
]
STREAMS = {
    "BTCUSDT": "btcusdt@depth@100ms",
    "ATOMUSDT": "atomusdt@depth@100ms",
    "XAUUSDT": "xauusdt@depth@100ms",
    "BTCUSDT_261225": "btcusdt_261225@depth@100ms",
}
events = {s: [] for s in STREAMS}
for row in rows:
    msg = json.loads(row["m"])
    if "stream" not in msg:
        continue
    for sym, stream in STREAMS.items():
        if msg["stream"] == stream:
            events[sym].append((row["r"], msg["data"]))


def w7_snap(sym, tag):
    rec = json.load(open(D + f"ws-streams/ob_snap_{sym}_{tag}.json", encoding="utf-8"))
    return rec, json.loads(rec["body"])


def before_response(sym, rec):
    return sum(1 for r, _ in events[sym] if r < rec["t1"])


# 1. BTCUSDT straddle (snapshot a, 1000 levels)
rec, body = w7_snap("BTCUSDT", "a")
first = 40
last = 60
evs = [d for _, d in events["BTCUSDT"][first:last]]
dump(
    "ob_btcusdt_straddle.json",
    {
        "case": "btcusdt_straddle",
        "symbol": "BTCUSDT",
        "stream": "btcusdt@depth@100ms",
        "requested_limit": 1000,
        "source": "ws-streams/w7_orderbook.jsonl.gz events %d..%d + ob_snap_BTCUSDT_a.json"
        % (first, last - 1),
        "snapshot": snap_obj(body),
        "snapshot_after_events": before_response("BTCUSDT", rec) - first,
        "events": evs,
    },
)

# 2. BTCUSDT_261225 (quarterly): snapshot a trimmed to 100 levels, u == L
rec, body = w7_snap("BTCUSDT_261225", "a")
first = 40
last = 58
evs = [d for _, d in events["BTCUSDT_261225"][first:last]]
dump(
    "ob_btcusdt_261225_equal_end.json",
    {
        "case": "btcusdt_261225_equal_end",
        "symbol": "BTCUSDT_261225",
        "stream": "btcusdt_261225@depth@100ms",
        "requested_limit": 100,
        "source": "ws-streams/w7_orderbook.jsonl.gz events %d..%d + "
        "ob_snap_BTCUSDT_261225_a.json (top 100 levels per side)" % (first, last - 1),
        "snapshot": trim(snap_obj(body), 100),
        "snapshot_after_events": before_response("BTCUSDT_261225", rec) - first,
        "events": evs,
    },
)

# 3. XAUUSDT full chain a -> b (snapshot a top 500, snapshot b top 100)
reca, bodya = w7_snap("XAUUSDT", "a")
recb, bodyb = w7_snap("XAUUSDT", "b")
la = bodya["lastUpdateId"]
lb = bodyb["lastUpdateId"]
ev_all = events["XAUUSDT"]
end = next(i for i, (_, d) in enumerate(ev_all) if d["u"] == lb)
first = 34
evs = [d for _, d in ev_all[first : end + 1]]
dump(
    "ob_xauusdt_chain.json",
    {
        "case": "xauusdt_chain",
        "symbol": "XAUUSDT",
        "stream": "xauusdt@depth@100ms",
        "requested_limit": 500,
        "source": "ws-streams/w7_orderbook.jsonl.gz events %d..%d + ob_snap_XAUUSDT_a.json "
        "(top 500 levels per side) and ob_snap_XAUUSDT_b.json (top 100 levels per side)"
        % (first, end),
        "snapshot": trim(snap_obj(bodya), 500),
        "snapshot_after_events": before_response("XAUUSDT", reca) - first,
        "events": evs,
        "next_snapshot": trim(snap_obj(bodyb), 100),
        "next_snapshot_covers_events": len(evs),
    },
)
print("XAU", la, lb, len(evs))


# ---- live-shapes c2 (NVDAUSDT, NAVERUSDT)
def load_log(name):
    out = []
    marks = {}
    for line in open(D + "live-shapes/captures/" + name, encoding="utf-8"):
        line = line.rstrip("\n")
        stamp, _, body = line.partition("\t")
        if stamp.startswith("#"):
            info = json.loads(body.partition("\t")[2])
            if info.get("k") == "snap_done":
                marks[info["label"]] = info["t_recv_ns"]
            continue
        try:
            out.append((int(stamp), json.loads(body)))
        except ValueError:
            continue
    return out, marks


c2, marks2 = load_log("c2.log")


def c2_events(stream):
    return [(t, m["data"]) for t, m in c2 if m.get("stream") == stream]


def c2_snap(sym):
    return json.load(open(D + f"live-shapes/captures/c2-snap-{sym}.json", encoding="utf-8"))


# 4. NVDAUSDT (u == L, covering event buffered before the response), snapshot top 100
body = c2_snap("NVDAUSDT")
ev = c2_events("nvdausdt@depth@100ms")
done = marks2["NVDAUSDT"]
before = sum(1 for t, _ in ev if t < done)
first = 14
last = 40
dump(
    "ob_nvdausdt_equal_end.json",
    {
        "case": "nvdausdt_equal_end",
        "symbol": "NVDAUSDT",
        "stream": "nvdausdt@depth@100ms",
        "requested_limit": 100,
        "source": "live-shapes/captures/c2.log events %d..%d + c2-snap-NVDAUSDT.json "
        "(top 100 levels per side)" % (first, last - 1),
        "snapshot": trim(snap_obj(body), 100),
        "snapshot_after_events": before - first,
        "events": [d for _, d in ev[first:last]],
    },
)

# 5. NAVERUSDT (U == u == L; fewer levels than the limit, so both sides are complete)
body = c2_snap("NAVERUSDT")
ev = c2_events("naverusdt@depth@100ms")
done = marks2["NAVERUSDT"]
before = sum(1 for t, _ in ev if t < done)
dump(
    "ob_naverusdt_single_id.json",
    {
        "case": "naverusdt_single_id",
        "symbol": "NAVERUSDT",
        "stream": "naverusdt@depth@100ms",
        "requested_limit": 1000,
        "source": "live-shapes/captures/c2.log (all 24 events) + c2-snap-NAVERUSDT.json "
        "(all levels: %d bids, %d asks)" % (len(body["bids"]), len(body["asks"])),
        "snapshot": snap_obj(body),
        "snapshot_after_events": before,
        "events": [d for _, d in ev],
    },
)

# ---- live-shapes c3: COIN-M BTCUSD_PERP via dstream
c3, marks3 = load_log("c3.log")
body = json.load(open(D + "live-shapes/captures/c3-snap-BTCUSD_PERP.json", encoding="utf-8"))
ev = [(t, m["data"]) for t, m in c3 if m.get("stream") == "btcusd_perp@depth@100ms"]
print("c3 marks", marks3)
done = marks3.get("BTCUSD_PERP")
if done is None:
    raise SystemExit("no snap_done for BTCUSD_PERP")
before = sum(1 for t, _ in ev if t < done)
first = 36
last = 60
dump(
    "ob_btcusd_perp_coinm.json",
    {
        "case": "btcusd_perp_coinm",
        "symbol": "BTCUSD_PERP",
        "stream": "btcusd_perp@depth@100ms",
        "requested_limit": 1000,
        "source": "live-shapes/captures/c3.log events %d..%d (dstream) + "
        "c3-snap-BTCUSD_PERP.json (dapi depth)" % (first, last - 1),
        "snapshot": snap_obj(body),
        "snapshot_after_events": before - first,
        "events": [d for _, d in ev[first:last]],
    },
)

# ---- dq-rules ws_c8: LGELECTRONICSUSDT (pu == L, no covering event)
rows8 = [json.loads(line) for line in open(D + "dq-rules/ws_c8.jsonl", encoding="utf-8")]
snap_row = next(r for r in rows8 if r["kind"] == "snapshot" and r["sym"] == "LGELECTRONICSUSDT")
body = json.load(open(D + "dq-rules/snap_c8_LGELECTRONICSUSDT.json", encoding="utf-8"))
t1 = snap_row["rest"]["t1_wall_ns"]
lg = [r for r in rows8 if r["kind"] == "msg" and r.get("st", "").startswith("lgelectronics")]
before = sum(1 for r in lg if r["rw"] < t1)
evs = [
    {
        "e": r["e"],
        "E": r["E"],
        "T": r["T"],
        "s": r["s"],
        "U": r["U"],
        "u": r["u"],
        "pu": r["pu"],
        "b": r["b"],
        "a": r["a"],
    }
    for r in lg
]
dump(
    "ob_lgelectronicsusdt_prev_id.json",
    {
        "case": "lgelectronicsusdt_prev_id",
        "symbol": "LGELECTRONICSUSDT",
        "stream": "lgelectronicsusdt@depth@500ms",
        "requested_limit": 100,
        "source": "dq-rules/ws_c8.jsonl (29 events of lgelectronicsusdt@depth@500ms; the capture "
        "kept E, T, U, u, pu, b and a but not ps and st) + snap_c8_LGELECTRONICSUSDT.json",
        "snapshot": snap_obj(body),
        "snapshot_after_events": before,
        "events": evs,
    },
)
