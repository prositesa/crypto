import json, sys, time
sys.path.insert(0, ".cache/design/dq-rules")
import rest
st, h, b, rec = rest.get("fapi.binance.com", "/fapi/v1/time")
print(rec["n"], st, b, rec["rtt_ms"])
for k in sorted(h): print(" ", k, "=", h[k][:100])
print("PC utc now", time.strftime("%H:%M:%S", time.gmtime()))
