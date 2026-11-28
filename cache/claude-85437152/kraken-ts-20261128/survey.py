"""Month-by-month survey of a Kraken futures executions history (keyless, 1 request a second):
for the first PAGES pages of each month, element-vs-execution timestamp differences, backward steps
of the element timestamp in page order (inside a page and across the page boundary), uid repeats,
and the continuation token's decoded form. Output: one JSON line per month."""

import base64
import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import UTC, datetime

symbol = sys.argv[1]
first = (int(sys.argv[2]), int(sys.argv[3]))
last = (int(sys.argv[4]), int(sys.argv[5]))
PAGES = int(sys.argv[6]) if len(sys.argv) > 6 else 3


def get(since, token):
    params = {"since": since, "sort": "asc", "count": 1000}
    if token:
        params["continuation_token"] = token
    url = (f"https://futures.kraken.com/api/history/v3/market/{symbol}/executions?"
           + urllib.parse.urlencode(params))
    req = urllib.request.Request(url, headers={"User-Agent": "history-measure"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except OSError:
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("no answer")


def months():
    y, m = first
    while (y, m) <= last:
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


for y, m in months():
    since = int(datetime(y, m, 1, tzinfo=UTC).timestamp() * 1000)
    token, prev, rows = "", None, 0
    diffs, dmax, back, bmax, boundary_back, repeats = 0, 0, 0, 0, 0, 0
    seen = set()
    tokens = []
    for page in range(PAGES):
        body = get(since, token)
        els = body.get("elements", [])
        for i, e in enumerate(els):
            a = e["timestamp"]
            x = e["event"]["Execution"]["execution"]
            d = a - x["timestamp"]
            if d:
                diffs += 1
                dmax = max(dmax, abs(d)) if d > 0 else -max(abs(dmax), abs(d))
            if prev is not None and a < prev:
                back += 1
                bmax = max(bmax, prev - a)
                if i == 0:
                    boundary_back += 1
            uid = x["uid"]
            if uid in seen:
                repeats += 1
            seen.add(uid)
            prev = a
            rows += 1
        token = body.get("continuationToken") or ""
        if token:
            try:
                tokens.append(base64.b64decode(token + "=" * (-len(token) % 4)).decode())
            except (ValueError, UnicodeDecodeError):
                tokens.append("undecodable")
        time.sleep(1.0)
        if not token or not els:
            break
    print(json.dumps({"month": f"{y}-{m:02d}", "rows": rows, "differ": diffs, "delta_max_ms": dmax,
                      "back_steps": back, "back_max_ms": bmax, "boundary_back": boundary_back,
                      "uid_repeats": repeats, "tokens": tokens[:2]}), flush=True)
