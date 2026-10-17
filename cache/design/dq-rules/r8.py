import json, sys, time
sys.path.insert(0, ".cache/design/dq-rules")
import rest
for path, params in (("/fapi/v1/ticker/bookTicker", {"symbol": "BTCUSDT"}), ("/fapi/v1/premiumIndex", {"symbol": "BTCUSDT"}), ("/fapi/v1/exchangeInfo", None)):
    st, h, b, rec = rest.get("fapi.binance.com", path, params)
    keep = {k: v[:90] for k, v in h.items() if k in ("age","x-cache","via","cache-control","date","x-response-time","x-mbx-used-weight-1m","last-modified","etag","content-encoding")}
    body = b[:300].decode() if len(b) < 400 else f"<{len(b)} bytes>"
    print(rec["n"], path, st, rec["rtt_ms"], keep, body)
    if path == "/fapi/v1/exchangeInfo":
        j = json.loads(b); print("   exchangeInfo serverTime", j["serverTime"], "age_h", round((time.time()*1000 - j["serverTime"])/3.6e6, 2), "n symbols", len(j["symbols"]))
