"""Subscribed-versus-delivered per connection, against the catalog (review scratch)."""
import collections, glob, gzip, json, os, re, sys
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/wire")
from frames import DESIGN, classify_url
from trader.adapters.binance.stream_names import BinanceStreamCatalog, kind_of
from trader_domain.market_models import StreamHost
CAT = BinanceStreamCatalog()

conns = []  # (label, url, subscribed names, delivered counter)

def delivered_from(texts):
    c = collections.Counter()
    for t in texts:
        try: d = json.loads(t)
        except Exception: continue
        if isinstance(d, dict) and isinstance(d.get("stream"), str):
            c[d["stream"]] += 1
    return c

def sub_params(payload):
    try: p = json.loads(payload) if isinstance(payload, str) else payload
    except Exception: return []
    if isinstance(p, dict) and p.get("method") == "SUBSCRIBE":
        return [x for x in p.get("params", []) if isinstance(x, str)]
    return []

# ws-streams
for path in sorted(glob.glob(f"{DESIGN}/ws-streams/w*.jsonl.gz")):
    base = os.path.basename(path).replace(".jsonl.gz", "")
    meta = json.load(open(path.replace(".jsonl.gz", ".meta.json"), encoding="utf-8"))
    subs = []
    q = re.search(r"streams=(.*)$", meta["url"])
    if q: subs += q.group(1).split("/")
    m = re.search(r"/ws/(.*)$", meta["url"])
    if m: subs += m.group(1).split("/")
    for s in meta.get("sent", []): subs += sub_params(s["payload"])
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        texts = [json.loads(l)["m"] for l in fh]
    conns.append((f"ws-streams/{base}", meta["url"], subs, delivered_from(texts)))
# live-shapes
for path in sorted(glob.glob(f"{DESIGN}/live-shapes/captures/c*.log")):
    base = os.path.basename(path).replace(".log", "")
    mp = f"{DESIGN}/live-shapes/out/{base}-meta.json"
    url = json.load(open(mp, encoding="utf-8"))["url"] if os.path.exists(mp) else ""
    subs = []
    q = re.search(r"streams=(.*)$", url)
    if q: subs += q.group(1).split("/")
    texts = []
    for raw in open(path, "rb"):
        line = raw.decode("utf-8").rstrip("\n")
        if line.startswith("#\t"):
            try: j = json.loads(line.split("\t", 2)[2])
            except Exception: continue
            if j.get("k") == "send": subs += sub_params(j["frame"])
        else:
            texts.append(line.partition("\t")[2])
    conns.append((f"live-shapes/{base}", url, subs, delivered_from(texts)))
# coinm summaries
for path in sorted(glob.glob(f"{DESIGN}/coinm/out/ws_c*_summary.json")):
    o = json.load(open(path, encoding="utf-8"))
    deliv = collections.Counter({k: v["n"] for k, v in o["summary"].items() if not k.startswith("<raw>")})
    conns.append((f"coinm/{os.path.basename(path)}", o["url"], list(o.get("subscribed", [])), deliv))
# architect (raw): sent lists only; delivered unknown for raw -> skip delivered
for line in open(f"{DESIGN}/architect-module-plan/ws_ledger.jsonl", encoding="utf-8"):
    o = json.loads(line)
    subs = [n for s in o["sent"] for n in sub_params(s)]
    q = re.search(r"streams=(.*)$", o["url"])
    if q: subs += q.group(1).split("/")
    path = f"{DESIGN}/architect-module-plan/ws_{o['label']}.jsonl"
    texts = [json.loads(l)["text"] for l in open(path, encoding="utf-8") if l.strip()]
    conns.append((f"architect/{o['label']}", o["url"], subs, delivered_from(texts)))

rows = []
for label, url, subs, deliv in conns:
    host, route, mode = classify_url(url)
    for name in dict.fromkeys(subs):
        kind = kind_of(name)
        n = deliv.get(name, 0)
        cat_route = None
        if kind is not None and host in ("fstream", "dstream"):
            cat_route = CAT.route_for(StreamHost(host), kind).value
        rows.append((label, host, route, mode, name, n, kind.value if kind else None, cat_route))

print("connections:", len(conns), " subscribed names:", len(rows))
print("\n--- names the catalog CAN build (kind_of != None) that were SILENT:")
for r in rows:
    label, host, route, mode, name, n, kind, cat = r
    if kind is not None and n == 0 and mode != "raw":
        flag = "route-mismatch(expected silent)" if (cat or "").lower() != route and route in ("public","market") else ("legacy/unknown route" if route not in ("public","market") else "SAME ROUTE")
        print(f"  {label:45s} {host:7s} {route:7s} {name:40s} catalog_route={cat} -> {flag}")
print("\n--- names the catalog CANNOT build that DELIVERED (pattern summary):")
pat = collections.Counter()
for r in rows:
    label, host, route, mode, name, n, kind, cat = r
    if kind is None and n > 0:
        pat[(re.sub(r"^[^!@]+(?=@)", "<sym>", name), host, route)] += 1
for k, v in sorted(pat.items()): print("  ", k, v)
print("\n--- names the catalog CANNOT build that were SILENT (should be: bad forms):")
pat = collections.Counter()
for r in rows:
    label, host, route, mode, name, n, kind, cat = r
    if kind is None and n == 0 and mode != "raw":
        pat[(re.sub(r"^[^!@]+(?=@)", "<sym>", name), host, route)] += 1
for k, v in sorted(pat.items()): print("  ", k, v)
