"""Walk one Kraken futures executions month and report elements whose element timestamp differs
from the execution timestamp (venues.py refuses them). Public endpoint, 1 request a second."""

import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import UTC, datetime

symbol = sys.argv[1]
start = int(datetime(int(sys.argv[2]), int(sys.argv[3]), 1, tzinfo=UTC).timestamp() * 1000)
y, m = int(sys.argv[2]), int(sys.argv[3]) + 1
if m == 13:
    y, m = y + 1, 1
end = int(datetime(y, m, 1, tzinfo=UTC).timestamp() * 1000)
max_pages = int(sys.argv[4]) if len(sys.argv) > 4 else 400

token = ""
total = 0
diffs = []
first_ts = last_ts = None
pages = 0
while pages < max_pages:
    params = {"since": start - 1, "before": end, "sort": "asc", "count": 1000}
    if token:
        params["continuation_token"] = token
    url = (
        f"https://futures.kraken.com/api/history/v3/market/{symbol}/executions?"
        + urllib.parse.urlencode(params)
    )
    req = urllib.request.Request(url, headers={"User-Agent": "history-measure"})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.loads(r.read())
    pages += 1
    els = body.get("elements", [])
    for el in els:
        ets = el["timestamp"]
        ex = el["event"]["Execution"]["execution"]
        xts = ex["timestamp"]
        total += 1
        if first_ts is None:
            first_ts = ets
        last_ts = ets
        if ets != xts:
            diffs.append((ets, xts, ets - xts, ex.get("uid"), sorted(ex)))
    token = body.get("continuationToken") or ""
    if not els or not token or els[-1]["timestamp"] >= end:
        break
    time.sleep(1.0)


def iso(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat()


print(f"{symbol} {sys.argv[2]}-{sys.argv[3]}: pages {pages}, elements {total}")
if first_ts is not None:
    print(f"  first {iso(first_ts)} last {iso(last_ts)}")
print(f"  element != execution timestamp: {len(diffs)}")
if diffs:
    deltas = sorted(d[2] for d in diffs)
    print(f"  delta ms (element - execution): min {deltas[0]} max {deltas[-1]}")
    print(f"  first diff at {iso(diffs[0][0])}, last diff at {iso(diffs[-1][0])}")
    for d in diffs[:5]:
        print("  ", iso(d[0]), iso(d[1]), d[2], d[3], d[4])
