"""Is executions paging complete and consistent in an unsorted era? One window fetched exactly as
venues.kraken_executions does (since=start-1, before=end, asc, continuation token), then the same
window with sort=desc, then as four sub-windows; compare the execution-uid sets, count repeats,
and check every element timestamp against the window. 1 request a second, keyless."""

import collections
import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import UTC, datetime

symbol = sys.argv[1]
start = int(datetime.fromisoformat(sys.argv[2]).replace(tzinfo=UTC).timestamp() * 1000)
end = int(datetime.fromisoformat(sys.argv[3]).replace(tzinfo=UTC).timestamp() * 1000)


def get(params):
    url = (f"https://futures.kraken.com/api/history/v3/market/{symbol}/executions?"
           + urllib.parse.urlencode(params))
    req = urllib.request.Request(url, headers={"User-Agent": "history-measure"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                time.sleep(1.0)
                return json.loads(r.read())
        except OSError:
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("no answer")


def walk(s, e, sort):
    out, token, pages = [], "", 0
    while True:
        params = {"since": s - 1, "before": e, "sort": sort, "count": 1000}
        if token:
            params["continuation_token"] = token
        body = get(params)
        pages += 1
        els = body.get("elements", [])
        for el in els:
            x = el["event"]["Execution"]["execution"]
            out.append((el["timestamp"], x["timestamp"], x["uid"], el["uid"]))
        token = body.get("continuationToken") or ""
        if not els or not token or pages > 400:
            return out, pages


def describe(name, rows, s, e):
    uids = collections.Counter(r[2] for r in rows)
    outside_el = sum(1 for r in rows if not s <= r[0] < e)
    outside_ex = sum(1 for r in rows if not s <= r[1] < e)
    back = [rows[i - 1][0] - rows[i][0] for i in range(1, len(rows)) if rows[i][0] < rows[i - 1][0]]
    return {"walk": name, "rows": len(rows), "unique_uids": len(uids),
            "repeated_uids": sum(1 for c in uids.values() if c > 1),
            "outside_by_element": outside_el, "outside_by_execution": outside_ex,
            "back_steps": len(back), "back_max_ms": max(back, default=0)}


asc, pa = walk(start, end, "asc")
print(json.dumps(describe(f"asc ({pa} pages)", asc, start, end)), flush=True)
desc, pd = walk(start, end, "desc")
print(json.dumps(describe(f"desc ({pd} pages)", list(reversed(desc)), start, end)), flush=True)
parts = []
step = (end - start) // 4
for k in range(4):
    s = start + k * step
    e = end if k == 3 else s + step
    rows, _ = walk(s, e, "asc")
    parts.extend(rows)
print(json.dumps(describe("four sub-windows", parts, start, end)), flush=True)
A, D, P = ({r[2] for r in x} for x in (asc, desc, parts))
print(json.dumps({"asc_minus_desc": len(A - D), "desc_minus_asc": len(D - A),
                  "asc_minus_parts": len(A - P), "parts_minus_asc": len(P - A)}), flush=True)
missing = sorted(D - A)[:3] + sorted(P - A)[:3]
by_uid = {r[2]: r for r in desc + parts}
for u in missing:
    r = by_uid[u]
    print("missing from asc:", r[0], r[1], u, flush=True)
