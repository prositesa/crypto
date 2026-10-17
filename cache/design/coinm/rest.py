"""Scratch REST helper for the COIN-M investigator: GET only, fapi/dapi.binance.com only, no key.

Every attempt is logged to log.jsonl; the budget is 60 requests in all. Stops on 418/429 (STOP file).
"""
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

HOSTS = {"d": "https://dapi.binance.com", "f": "https://fapi.binance.com"}
HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "log.jsonl")
STOP = os.path.join(HERE, "STOP")
OUT = os.path.join(HERE, "out")
MAX_REQ = 60
os.makedirs(OUT, exist_ok=True)


def _rows():
    if not os.path.exists(LOG):
        return []
    with open(LOG, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def get(host, label, path, params=None, show=False):
    """host: 'd' (dapi) or 'f' (fapi). Returns (status, headers, parsed_json_or_raw)."""
    if os.path.exists(STOP):
        print("STOP file present; refusing")
        sys.exit(3)
    rows = _rows()
    if len(rows) >= MAX_REQ:
        print("REQUEST BUDGET EXHAUSTED")
        sys.exit(4)
    if rows:
        last = rows[-1]
        now = datetime.now(timezone.utc)
        if (last.get("uw1m") or 0) > 450 and last.get("minute") == now.strftime("%H:%M"):
            wait = 62 - now.second
            print(f"throttle: shared pool shows {last['uw1m']}, sleeping {wait}s")
            time.sleep(wait)
    q = urllib.parse.urlencode(params or {})
    url = HOSTS[host] + path + (("?" + q) if q else "")
    n = len(rows) + 1
    req = urllib.request.Request(
        url, method="GET",
        headers={"User-Agent": "trader-design-research-coinm/0.1", "Accept": "application/json",
                 "Accept-Encoding": "gzip"},
    )
    t0 = time.perf_counter()
    t_local = datetime.now(timezone.utc)
    status = None
    headers = {}
    raw = b""
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            status = r.status
            headers = {k.lower(): v for k, v in r.getheaders()}
            raw = r.read()
    except urllib.error.HTTPError as e:
        status = e.code
        headers = {k.lower(): v for k, v in e.headers.items()}
        raw = e.read()
    except Exception as e:  # noqa: BLE001
        status = -1
        raw = repr(e).encode()
    ms = (time.perf_counter() - t0) * 1000
    wire = len(raw)
    if headers.get("content-encoding") == "gzip":
        raw = gzip.decompress(raw)
    with open(os.path.join(OUT, f"{n:02d}_{label}.json"), "wb") as f:
        f.write(raw)
    uw = {k: v for k, v in headers.items() if k.startswith("x-mbx-used-weight") or k.startswith("x-mbx-order")}
    uw1m = int(uw["x-mbx-used-weight-1m"]) if "x-mbx-used-weight-1m" in uw else None
    err = None
    parsed = None
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict) and "code" in parsed and "msg" in parsed:
            err = {"code": parsed["code"], "msg": parsed["msg"]}
    except Exception:  # noqa: BLE001
        parsed = raw
    row = {"n": n, "host": host, "label": label, "path": path, "query": q, "status": status,
           "ms": round(ms), "wire": wire, "body": len(raw), "uw1m": uw1m, "uw": uw,
           "date": headers.get("date"), "minute": t_local.strftime("%H:%M"),
           "local_utc": t_local.strftime("%H:%M:%S.%f")[:-3], "err": err,
           "retry_after": headers.get("retry-after")}
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    if status in (418, 429):
        open(STOP, "w").write(f"{status} at n={n} {host}{path}")
    print(f"#{n:02d} {host} {label:26s} {status} {ms:5.0f}ms body={len(raw):>7} uw1m={uw1m} err={err}")
    if show:
        for k, v in sorted(headers.items()):
            print("   H", k, "=", v)
    return status, headers, parsed
