import gzip, json, sys, hashlib
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/wire")
from frames import all_frames
T = "C:/Users/NSDAA/CRYPTO/tests/unit/binance_market/data"
pool = {}
for fr in all_frames():
    pool.setdefault(hashlib.sha1(fr.text.encode("utf-8")).hexdigest(), (fr.src, fr.idx))
def check(label, texts):
    miss = []; hit = 0
    for name, t in texts:
        h = hashlib.sha1(t.encode("utf-8")).hexdigest()
        if h in pool: hit += 1
        else: miss.append(name)
    print(f"{label}: {hit}/{hit+len(miss)} verbatim in captures; missing: {miss[:10]}")
frames = json.load(open(f"{T}/stream_frames.json", encoding="utf-8"))["frames"]
check("stream_frames.json", [(f["id"], f["text"]) for f in frames])
runs = json.load(open(f"{T}/stream_runs.json", encoding="utf-8"))["runs"]
for name, run in runs.items():
    items = run["frames"]
    texts = [(f"{name}[{i}]", it if isinstance(it, str) else it["text"]) for i, it in enumerate(items)]
    check("run " + name, texts)
arr = json.load(gzip.open(f"{T}/mark_arrays.json.gz", "rt", encoding="utf-8"))["frames"]
check("mark_arrays", [(f"arr{i}", (a if isinstance(a, str) else a["text"])) for i, a in enumerate(arr)])
for i, a in enumerate(arr):
    t = a if isinstance(a, str) else a["text"]
    print("   array", i, "wire bytes", len(t.encode("utf-8")), "rows", t.count('"e":"markPriceUpdate"'))
