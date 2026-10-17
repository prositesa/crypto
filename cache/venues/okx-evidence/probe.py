import json, sys, time, urllib.request, urllib.error, os
OUT = sys.argv[1]
BASE = "https://www.okx.com"
UA = {"User-Agent": "personal-research-probe/0.1 (stdlib urllib)"}
def get(path, name):
    url = BASE + path
    t0 = time.time()
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read(); code = r.status; hdrs = dict(r.headers)
    except urllib.error.HTTPError as e:
        body = e.read(); code = e.code; hdrs = dict(e.headers)
    dt = time.time() - t0
    with open(os.path.join(OUT, name + ".json"), "wb") as f: f.write(body)
    with open(os.path.join(OUT, name + ".hdr.json"), "w") as f: json.dump({"url": url, "code": code, "secs": round(dt,3), "bytes": len(body), "headers": hdrs}, f, indent=1)
    print(f"{name}: HTTP {code} {len(body)} B {dt:.2f}s  {url}")
    time.sleep(1.2)
    return body
for spec in sys.argv[2:]:
    name, path = spec.split("=", 1)
    get(path, name)
