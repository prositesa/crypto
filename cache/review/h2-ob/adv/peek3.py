import json
from collections import Counter

D = "C:/Users/NSDAA/CRYPTO/.cache/design/"
c = Counter()
first_last = {}
for line in open(D + "coinm/out/ws_c6_all_dump.jsonl", encoding="utf-8"):
    r = json.loads(line)
    st = r.get("stream", "?")
    c[st if not st.startswith("!") else st] += 1
    d = r.get("data")
    if isinstance(d, dict) and d.get("e") == "depthUpdate":
        first_last.setdefault(st, [d["U"], d["u"], 0])
        first_last[st][1] = d["u"]
        first_last[st][2] += 1
print("c6 streams", c.most_common(30))
print("c6 depth ranges", first_last)
for p in ["architect-module-plan/ws_ws4_dstream_public_ws.jsonl", "architect-module-plan/ws_ws8_public_families.jsonl",
          "architect-module-plan/ws_ws1_public_ws.jsonl"]:
    k = Counter()
    for line in open(D + p, encoding="utf-8"):
        r = json.loads(line)
        t = json.loads(r["text"])
        if isinstance(t, dict):
            k[(t.get("stream") or t.get("e"), t.get("s") if "s" in t else (t.get("data") or {}).get("s"))] += 1
    print(p, k.most_common(12))
for line in open(D + "live-shapes/captures/rest-log.jsonl", encoding="utf-8"):
    r = json.loads(line)
    if r["tag"].startswith("snap"):
        print("rest-log", r["tag"], r["path"], r["t_recv_ns"])
for name in ["coinm/out/51_snap_BTCUSD_PERP.json", "coinm/out/51_snap_BTCUSD_261225.json"]:
    o = json.load(open(D + name, encoding="utf-8"))
    print(name, o["lastUpdateId"], o["E"], len(o["bids"]), len(o["asks"]))
