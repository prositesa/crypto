"""ONE public GET of exchangeInfo per host (weight 1 each). Review scratch."""
import json, sys, time, urllib.request, urllib.error, ssl
OUT = "C:/Users/NSDAA/CRYPTO/.cache/review/wire/live"
for host, path, name in (("https://fapi.binance.com", "/fapi/v1/exchangeInfo", "fapi"),
                         ("https://dapi.binance.com", "/dapi/v1/exchangeInfo", "dapi")):
    req = urllib.request.Request(host + path, headers={"Accept-Encoding": "identity", "User-Agent": "phase3-wire-audit/1"}, method="GET")
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=30, context=ssl.create_default_context()) as resp:
            body = resp.read()
            hdr = {k: v for k, v in resp.headers.items() if k.lower().startswith(("x-mbx-used-weight", "retry-after", "date", "content-length"))}
            print(name, resp.status, len(body), "bytes", round(time.time() - t0, 2), "s", hdr)
            open(f"{OUT}/{name}_exchangeInfo_live.json", "wb").write(body)
    except urllib.error.HTTPError as exc:
        print(name, "HTTP", exc.code, exc.read()[:200])
        sys.exit(2)
    except Exception as exc:  # noqa: BLE001
        print(name, "ERR", repr(exc))
        sys.exit(3)
    time.sleep(2)
