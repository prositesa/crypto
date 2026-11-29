"""Which timestamp do since/before filter by, and are they inclusive? Keyless, 1 request a second.
1. Find, in PF_XBTUSD from 2026-01-01, a row R whose element timestamp is >= 2 ms after its execution
   timestamp X (element X+d), and a row S with equal stamps T alone at its millisecond.
2. Ask before=X+1 and since=X+d-1 windows around R: by element the first excludes R and the second
   includes it; by execution the reverse (independent of inclusiveness because d >= 2).
3. Ask before=T and since=T around S: whether each bound includes its own millisecond."""

import collections
import json
import time
import urllib.parse
import urllib.request
from datetime import UTC, datetime

SYM = "PF_XBTUSD"


def get(params):
    url = (f"https://futures.kraken.com/api/history/v3/market/{SYM}/executions?"
           + urllib.parse.urlencode(params))
    req = urllib.request.Request(url, headers={"User-Agent": "history-measure"})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.loads(r.read())
    time.sleep(1.0)
    return body.get("elements", []), body.get("continuationToken") or ""


def rows(els):
    return [(e["timestamp"], e["event"]["Execution"]["execution"]["timestamp"],
             e["event"]["Execution"]["execution"]["uid"]) for e in els]


since = int(datetime(2026, 1, 1, tzinfo=UTC).timestamp() * 1000)
token, found, pool = "", None, []
for _ in range(5):
    params = {"since": since, "sort": "asc", "count": 1000}
    if token:
        params["continuation_token"] = token
    els, token = get(params)
    pool += rows(els)
    cand = [r for r in pool if r[0] - r[1] >= 2]
    if cand:
        found = max(cand, key=lambda r: r[0] - r[1])
        break
counts = collections.Counter(r[0] for r in pool)
single = [r for r in pool if r[0] == r[1] and counts[r[0]] == 1]
S = single[len(single) // 2]
print("R element", found[0], "execution", found[1], "d", found[0] - found[1], "uid", found[2])
print("S stamp", S[0], "uid", S[2])


def has(uid, **window):
    params = {"sort": "asc", "count": 1000} | window
    els, _ = get(params)
    return any(r[2] == uid for r in rows(els))


X, d = found[1], found[0] - found[1]
print("before=X+1 (by element: absent, by execution: present):",
      has(found[2], since=X - 60_000, before=X + 1))
print("since=X+d-1 (by element: present, by execution: absent):",
      has(found[2], since=X + d - 1, before=X + 60_000))
T = S[0]
print("before=T includes T:", has(S[2], since=T - 60_000, before=T))
print("since=T includes T:", has(S[2], since=T, before=T + 60_000))
print("control before=T+1:", has(S[2], since=T - 60_000, before=T + 1),
      "since=T-1:", has(S[2], since=T - 1, before=T + 60_000))
