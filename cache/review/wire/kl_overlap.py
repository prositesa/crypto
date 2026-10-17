import collections, glob, gzip, json, os, re, sys
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/wire")
from frames import all_frames
D = "C:/Users/NSDAA/CRYPTO/.cache/design"
# REST bars keyed by (symbol, interval, open)
rest = {}
def add(sym, itv, rows, src):
    for r in rows:
        rest.setdefault((sym, itv, r[0]), []).append((src, r))
def load_log(path, root):
    for line in open(path, encoding="utf-8"):
        try: o = json.loads(line)
        except Exception: continue
        q = o.get("query") or ""
        p = o.get("path") or o.get("url") or ""
        if "klines" not in p.lower(): continue
        m = re.search(r"symbol=([^&]+)", q); i = re.search(r"interval=([^&]+)", q)
        if not (m and i) or o.get("status") != 200: continue
        label = o.get("label")
        # body file is out/NN_label.json
        n = o.get("n")
        cand = glob.glob(f"{root}/out/{int(n):02d}_*.json") if n is not None else []
        for c in cand:
            if label and label in os.path.basename(c):
                try: rows = json.load(open(c, encoding="utf-8"))
                except Exception: continue
                if isinstance(rows, list) and rows and isinstance(rows[0], list):
                    add(m.group(1), i.group(1), rows, os.path.basename(c))
for root in ("usdm-rest",):
    load_log(f"{D}/{root}/log.jsonl", f"{D}/{root}")
print("REST kline bars indexed:", len(rest))
# the simple files by hand
add("BTCUSDT", "1m", json.load(open(f"{D}/architect-module-plan/fapi_klines.json")), "arch/fapi_klines")
add("BTCUSD_PERP", "1m", json.load(open(f"{D}/architect-module-plan/dapi_klines.json")), "arch/dapi_klines")
add("BTCUSD_PERP", "1m", json.load(open(f"{D}/coinm/out/12_klines_perp.json")), "coinm/12")
add("BTCUSD_PERP", "1m", json.load(open(f"{D}/coinm/out/30_CM_klines.json")), "coinm/30")
add("NETUSDT", "1m", json.load(open(f"{D}/dq-rules/klines_NETUSDT.json")), "dq/NET")
add("USDBRLUSDT", "1m", json.load(open(f"{D}/dq-rules/klines_USDBRLUSDT.json")), "dq/USDBRL")
print("with simple files:", len(rest))
hits = 0; diffs = 0
for fr in all_frames():
    if '"e":"kline"' not in fr.text: continue
    try: d = json.loads(fr.text)
    except Exception: continue
    data = d.get("data", d)
    if data.get("e") != "kline": continue
    k = data["k"]
    key = (data["s"], k["i"], k["t"])
    if key in rest:
        hits += 1
        for src, r in rest[key]:
            stream = [k["t"], k["o"], k["h"], k["l"], k["c"], k["v"], k["T"], k["q"], k["n"], k["V"], k["Q"], k["B"]]
            same = [str(a) == str(b) for a, b in zip(stream, r)]
            print(fr.src, fr.idx, "x=", k["x"], key, "vs", src, "match" if all(same) else f"DIFF slots {[i for i,s in enumerate(same) if not s]}")
print("overlaps", hits)
