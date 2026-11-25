import base64
import datetime as dt
import json
import time
import urllib.error
import urllib.parse
import urllib.request

PERIOD = 300000
WINDOW = 500 * PERIOD
OBSERVED = {"BTCUSDT": 1795597646426, "ETHUSDT": 1795597662984}
records = []
for symbol, observed in OBSERVED.items():
    start = observed - 29 * 86400000
    end = observed - PERIOD
    while start + WINDOW - 1 < end:
        start += WINDOW
    cases = [("exact_final_window", {"startTime": start, "endTime": end, "limit": 500}),
             ("short_same_end", {"startTime": end - 6 * PERIOD, "endTime": end, "limit": 500}),
             ("latest5", {"limit": 5})]
    for label, bounds in cases:
        params = {"symbol": symbol, "period": "5m", **bounds}
        url = "https://fapi.binance.com/futures/data/takerlongshortRatio?" + urllib.parse.urlencode(params)
        before = time.time_ns() // 1000000
        request = urllib.request.Request(url, headers={"User-Agent": "trader-vps-tape-recorder/1"})
        try:
            response = urllib.request.urlopen(request, timeout=8)
        except urllib.error.HTTPError as error:
            response = error
        except (OSError, ValueError) as error:
            records.append({"symbol": symbol, "case": label, "params": params, "before_ms": before,
                            "after_ms": time.time_ns() // 1000000, "error": type(error).__name__ + ": " + str(error)})
            time.sleep(1.5)
            continue
        with response:
            raw = response.read(300001)
            headers = dict(response.headers)
            status = response.status
        record = {"symbol": symbol, "case": label, "params": params, "before_ms": before,
                  "after_ms": time.time_ns() // 1000000, "status": status, "headers": headers,
                  "raw_body_base64": base64.b64encode(raw).decode(), "body_bytes": len(raw)}
        try:
            body = json.loads(raw)
        except (ValueError, UnicodeDecodeError) as error:
            record["parse_error"] = str(error)
        else:
            record["body"] = body
            if isinstance(body, list):
                times = [row.get("timestamp") for row in body if isinstance(row, dict)]
                record["summary"] = {"count": len(body), "first_ms": min(times) if times else None,
                                     "latest_ms": max(times) if times else None}
        records.append(record)
        time.sleep(1.5)
print(json.dumps({"kind": "READONLY_OPERATIONAL_PUBLIC_PROVIDER_QUERY_COMPARISON_NOT_PRODUCT_TEST",
                  "observed_utc": dt.datetime.now(dt.UTC).isoformat(), "mutations": False,
                  "provider_requests": len(records), "source_observed_ms": OBSERVED, "records": records}))
