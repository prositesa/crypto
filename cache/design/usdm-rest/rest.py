"""Scratch REST helper: GET-only, fapi.binance.com only, no key, logs every attempt."""
import sys, json, time, gzip, os, urllib.request, urllib.error, urllib.parse
from datetime import datetime, timezone
BASE = "https://fapi.binance.com"
HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "log.jsonl")
STOP = os.path.join(HERE, "STOP")
MAX_REQ = 60

def _log_rows():
    if not os.path.exists(LOG):
        return []
    with open(LOG, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]

def get(label, path, params=None, show_headers=False, gzip_ok=True):
    if os.path.exists(STOP):
        print("STOP file present; refusing"); sys.exit(3)
    rows = _log_rows()
    if len(rows) >= MAX_REQ:
        print("REQUEST BUDGET EXHAUSTED"); sys.exit(4)
    # self-throttle: if last reading in this UTC minute is high, wait for the next minute
    if rows:
        last = rows[-1]
        now = datetime.now(timezone.utc)
        if last.get("uw1m") and last["uw1m"] > 450 and last.get("minute") == now.strftime("%H:%M"):
            wait = 61 - now.second
            print(f"throttle: sleeping {wait}s"); time.sleep(wait)
    q = urllib.parse.urlencode(params or {})
    url = BASE + path + (("?" + q) if q else "")
    n = len(rows) + 1
    req = urllib.request.Request(url, method="GET", headers={
        "User-Agent": "trader-design-research/0.1",
        "Accept": "application/json",
        **({"Accept-Encoding": "gzip"} if gzip_ok else {}),
    })
    t0 = time.perf_counter()
    t_local = datetime.now(timezone.utc)
    status = None; headers = {}; raw = b""
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            status = r.status; headers = {k.lower(): v for k, v in r.getheaders()}; raw = r.read()
    except urllib.error.HTTPError as e:
        status = e.code; headers = {k.lower(): v for k, v in e.headers.items()}; raw = e.read()
    except Exception as e:
        status = -1; raw = repr(e).encode()
    elapsed = (time.perf_counter() - t0) * 1000
    wire = len(raw)
    if headers.get("content-encoding") == "gzip":
        raw = gzip.decompress(raw)
    body_path = os.path.join(HERE, "out", f"{n:02d}_{label}.json")
    with open(body_path, "wb") as f:
        f.write(raw)
    uw = {k: v for k, v in headers.items() if k.startswith("x-mbx-used-weight") or k.startswith("x-mbx-order")}
    uw1m = int(uw["x-mbx-used-weight-1m"]) if "x-mbx-used-weight-1m" in uw else None
    err = None
    try:
        j = json.loads(raw)
        if isinstance(j, dict) and "code" in j and "msg" in j:
            err = {"code": j["code"], "msg": j["msg"]}
    except Exception:
        pass
    row = {"n": n, "label": label, "path": path, "query": q, "status": status,
           "elapsed_ms": round(elapsed), "wire_bytes": wire, "body_bytes": len(raw),
           "uw1m": uw1m, "uw": uw, "date": headers.get("date"),
           "minute": t_local.strftime("%H:%M"), "local_utc": t_local.strftime("%H:%M:%S.%f")[:-3],
           "retry_after": headers.get("retry-after"), "err": err,
           "content_encoding": headers.get("content-encoding"),
           "cache_control": headers.get("cache-control"), "age": headers.get("age"),
           "x_cache": headers.get("x-cache"), "etag": headers.get("etag")}
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    if status in (418, 429):
        open(STOP, "w").write(f"{status} at n={n} {path}")
    print(f"#{n:02d} {label:28s} {status} {elapsed:5.0f}ms wire={wire:>7} body={len(raw):>7} uw1m={uw1m} date={headers.get('date')} err={err}")
    if show_headers:
        for k, v in sorted(headers.items()):
            print("   H", k, "=", v)
    return status, headers, raw

if __name__ == "__main__":
    label, path = sys.argv[1], sys.argv[2]
    params = {}
    sh = False
    for a in sys.argv[3:]:
        if a == "--headers":
            sh = True
        else:
            k, v = a.split("=", 1); params[k] = v
    get(label, path, params, show_headers=sh)
