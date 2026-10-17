import json, sys
sys.path.insert(0, ".cache/design/dq-rules")
import rest
# 5 time probes on a kept connection (first is warm-up)
for i in range(5):
    st, h, b, rec = rest.get("fapi.binance.com", "/fapi/v1/time")
    print(rec["rtt_ms"], rec["ttfb_ms"], rec["used_weight_1m"], json.loads(b), rec["t0_wall_ns"], rec["t1_wall_ns"])
