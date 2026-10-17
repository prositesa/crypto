"""Paced public GET helper for the quant-xarb research (keyless, read-only).

Budgets (per rolling 60 s, shared across processes through reqlog.jsonl):
  kraken (futures.kraken.com + api.kraken.com together) <= 18  (task cap 20)
  binance (fapi, dapi, api) <= 25 requests and <= 250 weight (task cap 30 / 300)
  bybit <= 9 (task cap 10), okx <= 9 (task cap 10)
Every request is logged with host, path, status, elapsed ms and weight.
"""
import json, os, time, urllib.request, urllib.error, ssl, gzip, io

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "reqlog.jsonl")
CAPS = {"kraken": (17, None), "binance": (24, 240), "bybit": (8, None), "okx": (8, None)}
UA = "Mozilla/5.0 (research; keyless public read)"


def venue_of(url):
    if "kraken.com" in url:
        return "kraken"
    if "binance.com" in url:
        return "binance"
    if "bybit.com" in url:
        return "bybit"
    if "okx.com" in url:
        return "okx"
    raise ValueError("host not allowed: " + url)


def _recent(venue, now):
    out = []
    if not os.path.exists(LOG):
        return out
    with open(LOG, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("venue") == venue and now - r.get("t", 0) < 60.0:
                out.append(r)
    return out


LOCK = os.path.join(HERE, "reqlog.lock")


def _acquire():
    while True:
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            return
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(LOCK) > 30:
                    os.remove(LOCK)
            except OSError:
                pass
            time.sleep(0.05)


def get(url, weight=1, timeout=20):
    """Reserve a budget slot under a lock (the reservation row counts), then send."""
    venue = venue_of(url)
    nmax, wmax = CAPS[venue]
    while True:
        _acquire()
        try:
            now = time.time()
            rec = _recent(venue, now)
            n = len(rec)
            w = sum(r.get("w", 1) for r in rec)
            if n + 1 <= nmax and (wmax is None or w + weight <= wmax):
                with open(LOG, "a", encoding="utf-8") as f:
                    f.write(json.dumps({"t": now, "venue": venue, "url": url.split("?")[0], "w": weight, "kind": "reserve"}) + chr(10))
                break
            oldest = min(r["t"] for r in rec)
        finally:
            os.remove(LOCK)
        time.sleep(max(0.5, 60.5 - (now - oldest)))
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    t0 = time.time()
    status = None
    body = b""
    hdrs = {}
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as resp:
            status = resp.status
            body = resp.read()
            hdrs = dict(resp.headers)
            if resp.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
    except urllib.error.HTTPError as e:
        status = e.code
        body = e.read()
    except Exception as e:  # network error
        status = -1
        body = str(e).encode()
    el = (time.time() - t0) * 1000.0
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"t": t0, "rv": venue, "url": url.split("?")[0], "q": url.split("?")[1] if "?" in url else "",
                            "status": status, "ms": round(el, 1), "w": weight,
                            "usedw": hdrs.get("X-MBX-USED-WEIGHT-1M") or hdrs.get("x-mbx-used-weight-1m")}) + chr(10))
    if status != 200:
        raise RuntimeError(f"{venue} {url} -> {status}: {body[:300]!r}")
    return json.loads(body), t0, el, hdrs
