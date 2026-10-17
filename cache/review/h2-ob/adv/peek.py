import gzip
import json
import sys

D = "C:/Users/NSDAA/CRYPTO/.cache/design/"


def head(path, n=3, gz=False):
    op = gzip.open if gz else open
    with op(D + path, "rt", encoding="utf-8") as f:
        for i, line in enumerate(f):
            if i >= n:
                break
            print(path, "|", line[:300].rstrip())


for p in ["dq-rules/ws_c3.jsonl", "dq-rules/ws_c8.jsonl", "dq-rules/ws_c2.jsonl",
          "architect-module-plan/ws_ws3_public_stream_combined.jsonl",
          "architect-module-plan/ws_ws4_dstream_public_ws.jsonl",
          "architect-module-plan/ws_ws8_public_families.jsonl", "coinm/out/ws_c6_all_dump.jsonl",
          "live-shapes/captures/c3.log", "live-shapes/captures/rest-log.jsonl"]:
    try:
        head(p)
    except Exception as e:  # noqa: BLE001
        print(p, "ERR", e)
head("ws-streams/w7_orderbook.jsonl.gz", 2, gz=True)
for p in ["dq-rules/snap_c3_BTCUSDT.json", "dq-rules/snap_c8_LGELECTRONICSUSDT.json", "dq-rules/snap_c2.json",
          "architect-module-plan/fapi_depth_btcusdt.json", "architect-module-plan/dapi_depth_btcusd_perp.json",
          "coinm/out/51_snap_BTCUSD_PERP.json", "ws-streams/ob_snap_BTCUSDT_a.json"]:
    with open(D + p, encoding="utf-8") as f:
        t = f.read()
    o = json.loads(t)
    if isinstance(o, dict):
        print(p, {k: (v if not isinstance(v, (list, dict, str)) or len(str(v)) < 80 else f"<{type(v).__name__} {len(v)}>") for k, v in o.items()})
    else:
        print(p, type(o).__name__, len(o))
sys.stdout.flush()
