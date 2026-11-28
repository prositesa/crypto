"""Walk whole months of one Kraken futures executions history exactly like venues.kraken_executions
(since=start-1, before=end, asc, continuation token; keyless, 1 request a second) and measure: rows,
backward steps of the element timestamp (largest, and across page boundaries), the reorder depth a
buffer of B ms would need, repeated execution uids, element-vs-execution differences, rows outside
the month. One JSON line per month."""

import collections
import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import UTC, datetime

symbol = sys.argv[1]
months = [tuple(int(v) for v in arg.split("-")) for arg in sys.argv[2:]]


def get(params):
    url = (f"https://futures.kraken.com/api/history/v3/market/{symbol}/executions?"
           + urllib.parse.urlencode(params))
    req = urllib.request.Request(url, headers={"User-Agent": "history-measure"})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = json.loads(r.read())
            time.sleep(1.0)
            return body
        except OSError:
            time.sleep(10 * (attempt + 1))
    raise RuntimeError("no answer")


for y, m in months:
    start = int(datetime(y, m, 1, tzinfo=UTC).timestamp() * 1000)
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    end = int(datetime(ny, nm, 1, tzinfo=UTC).timestamp() * 1000)
    token, pages, rows = "", 0, 0
    high = None
    back = collections.Counter()
    bmax = bnd = 0
    seen: set[str] = set()
    repeats = diffs = dmax = outside = 0
    t0 = time.time()
    while True:
        params = {"since": start - 1, "before": end, "sort": "asc", "count": 1000}
        if token:
            params["continuation_token"] = token
        body = get(params)
        pages += 1
        els = body.get("elements", [])
        for i, e in enumerate(els):
            a = e["timestamp"]
            x = e["event"]["Execution"]["execution"]
            if not start <= a < end:
                outside += 1
            d = a - x["timestamp"]
            if d:
                diffs += 1
                dmax = max(dmax, abs(d))
            if high is not None and a < high:
                step = high - a  # how far below the highest timestamp seen so far
                bmax = max(bmax, step)
                back[min(step // 1000, 60)] += 1
                if i == 0:
                    bnd += 1
            high = a if high is None else max(high, a)
            if x["uid"] in seen:
                repeats += 1
            seen.add(x["uid"])
            rows += 1
        token = body.get("continuationToken") or ""
        if not els or not token or els[-1]["timestamp"] >= end:
            break
    print(json.dumps({"symbol": symbol, "month": f"{y}-{m:02d}", "pages": pages, "rows": rows,
                      "below_high_rows": sum(back.values()), "below_high_max_ms": bmax,
                      "below_high_by_second": dict(sorted(back.items())), "page_boundary": bnd,
                      "uid_repeats": repeats, "differ": diffs, "differ_max_ms": dmax,
                      "outside": outside, "seconds": round(time.time() - t0)}), flush=True)
