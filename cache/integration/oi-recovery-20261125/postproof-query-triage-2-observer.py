import base64
import json
import time
import urllib.error
import urllib.parse
import urllib.request

records = []
for end in (1795597499999, 1795597500000):
    params = {"symbol": "BTCUSDT", "period": "5m", "limit": 500,
              "startTime": 1795595546426, "endTime": end}
    url = "https://fapi.binance.com/futures/data/takerlongshortRatio?" + urllib.parse.urlencode(params)
    before = time.time_ns() // 1000000
    request = urllib.request.Request(url, headers={"User-Agent": "trader-vps-tape-recorder/1"})
    try:
        response = urllib.request.urlopen(request, timeout=8)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        raw = response.read(300001)
        headers = dict(response.headers)
        status = response.status
    body = json.loads(raw)
    times = [row["timestamp"] for row in body] if isinstance(body, list) else []
    records.append({"params": params, "before_ms": before, "after_ms": time.time_ns() // 1000000,
                    "status": status, "headers": headers, "body": body,
                    "raw_body_base64": base64.b64encode(raw).decode(),
                    "summary": {"count": len(body), "first_ms": min(times) if times else None,
                                "latest_ms": max(times) if times else None}})
    time.sleep(1.5)
print(json.dumps({"kind": "READONLY_OPERATIONAL_PUBLIC_PROVIDER_ENDPOINT_BOUNDARY_NOT_PRODUCT_TEST",
                  "mutations": False, "provider_requests": len(records), "records": records}))
