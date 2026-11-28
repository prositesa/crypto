import json, time, urllib.parse, urllib.request
from datetime import UTC, datetime
since = int(datetime(2023, 6, 1, tzinfo=UTC).timestamp() * 1000)
token = ""
prev = None
for page in range(3):
    params = {"since": since, "sort": "asc", "count": 1000}
    if token:
        params["continuation_token"] = token
    url = "https://futures.kraken.com/api/history/v3/market/PF_XBTUSD/executions?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "history-measure"}), timeout=30) as r:
        body = json.loads(r.read())
    els = body["elements"]
    for i, e in enumerate(els):
        a = e["timestamp"]
        if prev is not None and a < prev[0]:
            print(f"page {page} row {i}: {a} < previous {prev[0]} (page {prev[1]} row {prev[2]}), back {prev[0]-a} ms,",
                  datetime.fromtimestamp(a/1000, UTC).isoformat(), "uid", e["event"]["Execution"]["execution"]["uid"])
        prev = (a, page, i)
    print(f"page {page}: {len(els)} rows {els[0]['timestamp']}..{els[-1]['timestamp']} token {bool(body.get('continuationToken'))}")
    token = body.get("continuationToken") or ""
    time.sleep(1)
