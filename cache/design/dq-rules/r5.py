import json, sys, collections
sys.path.insert(0, ".cache/design/dq-rules")
import rest
st, h, b, rec = rest.get("fapi.binance.com", "/fapi/v1/fundingInfo", save="fapi_fundingInfo.json")
j = json.loads(b)
print(rec["n"], st, rec["bytes"], "w", rec["used_weight_1m"], "rows", len(j), j[:2])
print(collections.Counter(r["fundingIntervalHours"] for r in j))
