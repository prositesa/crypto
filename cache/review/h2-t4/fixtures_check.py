import json, os, sys, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from replay import all_sources
srcs = {s["name"]: s for s in all_sources()}
MAP = {
 "btcusdt_straddle": "w7:BTCUSDT", "btcusdt_261225_equal_end": "w7:BTCUSDT_261225", "xauusdt_chain": "w7:XAUUSDT",
 "nvdausdt_equal_end": "c2.log:NVDAUSDT", "naverusdt_single_id": "c2.log:NAVERUSDT", "btcusd_perp_coinm": "c3.log:BTCUSD_PERP",
 "lgelectronicsusdt_prev_id": "c8:LGELECTRONICSUSDT",
}
ROOT = "C:/Users/NSDAA/CRYPTO/tests/unit/domain/data"
tot_bad = 0
for case, name in MAP.items():
    fx = json.load(open(f"{ROOT}/ob_{case}.json", encoding="utf-8"))
    raw = {(d["U"], d["u"]): d for _, d in srcs[name]["events"]}
    bad = 0; missing = 0
    for e in fx["events"]:
        r = raw.get((e["U"], e["u"]))
        if r is None:
            missing += 1; continue
        for k in ("b", "a", "pu", "E", "T", "s"):
            if k in e and e[k] != r[k]:
                bad += 1; break
    # snapshot: fixture snapshot levels must be a prefix of raw snapshot levels, same id
    label, body, limit, t = srcs[name]["snaps"][0]
    snap_ok = fx["snapshot"]["lastUpdateId"] == body["lastUpdateId"] and fx["snapshot"]["bids"] == body["bids"][:len(fx["snapshot"]["bids"])] and fx["snapshot"]["asks"] == body["asks"][:len(fx["snapshot"]["asks"])]
    # chain order preserved: events contiguous in raw order
    keys = [(e["U"], e["u"]) for e in fx["events"]]
    order = [(d["U"], d["u"]) for _, d in srcs[name]["events"]]
    idx = [order.index(k) for k in keys if k in order]
    contiguous = idx == list(range(idx[0], idx[0] + len(idx))) if idx else False
    print(f"{case:28} events={len(fx['events']):4d} missing_in_raw={missing} content_diff={bad} snapshot_matches_raw_prefix={snap_ok} contiguous_window={contiguous} snapshot_after={fx['snapshot_after_events']}")
    tot_bad += bad + missing + (0 if snap_ok else 1)
    if "next_snapshot" in fx and fx["next_snapshot"]:
        print("   next_snapshot id", fx["next_snapshot"]["lastUpdateId"])
print("TOTAL PROBLEMS", tot_bad)
