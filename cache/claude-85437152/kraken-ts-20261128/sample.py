"""Three executions pages at several points of PF_XBTUSD history: element vs execution timestamp
(range of element - execution), and whether each timestamp is non-decreasing in page order."""

import json
import time
import urllib.parse
import urllib.request
from datetime import UTC, datetime

POINTS = [(2022, 4, 1), (2023, 6, 1), (2024, 6, 1), (2025, 6, 1), (2026, 3, 1), (2026, 10, 3),
          (2026, 10, 6), (2026, 10, 7), (2026, 11, 2)]


def get(symbol, since, token):
    params = {"since": since, "sort": "asc", "count": 1000}
    if token:
        params["continuation_token"] = token
    url = (f"https://futures.kraken.com/api/history/v3/market/{symbol}/executions?"
           + urllib.parse.urlencode(params))
    req = urllib.request.Request(url, headers={"User-Agent": "history-measure"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


for y, m, d in POINTS:
    since = int(datetime(y, m, d, tzinfo=UTC).timestamp() * 1000)
    token, deltas, el, ex = "", [], [], []
    for _ in range(3):
        body = get("PF_XBTUSD", since, token)
        for e in body.get("elements", []):
            a = e["timestamp"]
            b = e["event"]["Execution"]["execution"]["timestamp"]
            el.append(a)
            ex.append(b)
            deltas.append(a - b)
        token = body.get("continuationToken") or ""
        time.sleep(1.0)
        if not token:
            break
    diff = [x for x in deltas if x]
    el_sorted = all(el[i] <= el[i + 1] for i in range(len(el) - 1))
    ex_sorted = all(ex[i] <= ex[i + 1] for i in range(len(ex) - 1))
    span = (f"{datetime.fromtimestamp(el[0] / 1000, UTC):%Y-%m-%d %H:%M}.."
            f"{datetime.fromtimestamp(el[-1] / 1000, UTC):%H:%M}") if el else "-"
    rng = f"min {min(diff)} max {max(diff)}" if diff else "-"
    print(f"{y}-{m:02d}-{d:02d} {span}: rows {len(deltas)}, differ {len(diff)} ({rng}), "
          f"element sorted {el_sorted}, execution sorted {ex_sorted}")
