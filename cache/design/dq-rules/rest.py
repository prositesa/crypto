"""Scratch REST helper for the data-quality investigator. Public GET only, counted, logged."""
import http.client, json, ssl, time, sys, os
from urllib.parse import urlencode

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "rest_log.jsonl")
MAX_REQ = 60
ctx = ssl.create_default_context()
_conns = {}

def count():
    if not os.path.exists(LOG):
        return 0
    with open(LOG, encoding="utf-8") as f:
        return sum(1 for _ in f)

def get(host, path, params=None, save=None, keep=True):
    n = count()
    if n >= MAX_REQ:
        raise SystemExit(f"REST budget exhausted ({n}/{MAX_REQ})")
    q = "?" + urlencode(params) if params else ""
    c = _conns.get(host)
    t_conn0 = time.perf_counter()
    if c is None or not keep:
        c = http.client.HTTPSConnection(host, timeout=20, context=ctx)
        _conns[host] = c
    t0_wall = time.time_ns()
    t0 = time.perf_counter()
    c.request("GET", path + q, headers={"Accept-Encoding": "identity", "User-Agent": "dq-design-probe/1"})
    r = c.getresponse()
    t_head = time.perf_counter()
    body = r.read()
    t1 = time.perf_counter()
    t1_wall = time.time_ns()
    hdrs = {k.lower(): v for k, v in r.getheaders()}
    rec = {
        "n": n + 1, "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": host, "path": path + q, "status": r.status, "bytes": len(body),
        "rtt_ms": round((t1 - t0) * 1000, 1), "ttfb_ms": round((t_head - t0) * 1000, 1),
        "used_weight_1m": hdrs.get("x-mbx-used-weight-1m"),
        "t0_wall_ns": t0_wall, "t1_wall_ns": t1_wall,
    }
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    if save:
        with open(os.path.join(HERE, save), "wb") as f:
            f.write(body)
    if r.status in (418, 429):
        raise SystemExit(f"STOP: HTTP {r.status} from {host}{path}")
    return r.status, hdrs, body, rec
