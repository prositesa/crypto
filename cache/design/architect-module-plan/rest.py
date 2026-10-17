"""Scratch GET helper for the design investigation: public fapi/dapi only, counted, no key."""
import json, sys, time, urllib.request, urllib.error, pathlib
ALLOWED = {"https://fapi.binance.com", "https://dapi.binance.com"}
LEDGER = pathlib.Path(__file__).with_name("rest_ledger.jsonl")
def get(url: str, save: str | None = None, note: str = ""):
    origin = "/".join(url.split("/")[:3])
    assert origin in ALLOWED, origin
    req = urllib.request.Request(url, headers={"User-Agent": "trader-desktop-design-probe", "Accept": "application/json"}, method="GET")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    t0 = time.perf_counter()
    try:
        with opener.open(req, timeout=20) as r:
            body = r.read(); status = r.status; headers = dict(r.headers.items())
    except urllib.error.HTTPError as e:
        body = e.read(); status = e.code; headers = dict(e.headers.items())
    dt = (time.perf_counter() - t0) * 1000
    used = {k: v for k, v in headers.items() if k.lower().startswith("x-mbx-used-weight")}
    rec = {"t": time.strftime("%H:%M:%S", time.gmtime()), "url": url.split("binance.com")[1][:90], "status": status, "bytes": len(body), "ms": round(dt), "used": used, "note": note}
    with LEDGER.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    if save:
        pathlib.Path(__file__).with_name(save).write_bytes(body)
    print(json.dumps(rec))
    return status, headers, body
if __name__ == "__main__":
    get(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
