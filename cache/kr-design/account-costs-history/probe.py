"""Keyless public GET probe of Kraken Derivatives (research only, 2026-10-16).
Paced at one request every 4.2 s (about 14 per minute) across futures.kraken.com and api.kraken.com.
Usage: python -I probe.py <outdir> <name>=<url> [<name>=<url> ...]
Writes <outdir>/<name>.json (body) and appends one line per request to <outdir>/probe-log.jsonl."""
import gzip, json, sys, time, urllib.request, urllib.error, datetime as dt, pathlib

out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
PACE = 4.2
last = 0.0
for arg in sys.argv[2:]:
    name, url = arg.split("=", 1)
    wait = last + PACE - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    last = time.monotonic()
    req = urllib.request.Request(url, headers={"User-Agent": "research-probe/1", "Accept-Encoding": "gzip"})
    t0 = time.perf_counter(); status = None; hdrs = {}; body = b""
    try:
        with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 fixed https hosts
            status = r.status; hdrs = dict(r.headers); body = r.read()
    except urllib.error.HTTPError as e:
        status = e.code; hdrs = dict(e.headers); body = e.read()
    except Exception as e:  # noqa: BLE001
        status = f"ERR {e!r}"
    ms = round((time.perf_counter() - t0) * 1000)
    wire = len(body)
    if hdrs.get("Content-Encoding", hdrs.get("content-encoding", "")) == "gzip":
        body = gzip.decompress(body)
    (out / f"{name}.json").write_bytes(body)
    keep = {k: v for k, v in hdrs.items() if k.lower() in ("date", "cf-ray", "server", "content-type", "x-cache", "via", "next-continuation-token", "content-encoding", "cf-cache-status", "age", "x-amz-cf-pop")}
    rec = {"utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), "name": name, "url": url, "status": status,
           "ms": ms, "wire_bytes": wire, "bytes": len(body), "headers": keep}
    with open(out / "probe-log.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    print(json.dumps(rec)[:400])
