import json, sys
sys.path.insert(0, ".cache/design/dq-rules")
import rest
for path, save in (("/dapi/v1/exchangeInfo","dapi_exchangeInfo.json"),("/dapi/v1/ticker/bookTicker","dapi_bookTicker.json"),("/dapi/v1/premiumIndex","dapi_premiumIndex.json"),("/dapi/v1/time",None)):
    st, h, b, rec = rest.get("dapi.binance.com", path, save=save)
    print(rec["n"], path, st, rec["bytes"], rec["rtt_ms"], "used_w", rec["used_weight_1m"], {k:v for k,v in h.items() if k.startswith("x-mbx")})
