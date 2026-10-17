import json, sys
sys.path.insert(0, ".cache/design/dq-rules")
import rest
for path, save in (("/fapi/v1/exchangeInfo","fapi_exchangeInfo.json"),("/fapi/v1/ticker/bookTicker","fapi_bookTicker.json"),("/fapi/v1/premiumIndex","fapi_premiumIndex.json")):
    st, h, b, rec = rest.get("fapi.binance.com", path, save=save)
    print(rec["n"], path, st, rec["bytes"], rec["rtt_ms"], "used_w", rec["used_weight_1m"])
