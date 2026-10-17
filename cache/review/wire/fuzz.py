import collections, copy, json, random, sys
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/wire")
from frames import all_frames
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader_domain.market_ports import *

dec = BinanceStreamDecoder()
rng = random.Random(7)
samples = {}
for fr in all_frames():
    if not fr.src.startswith(("live-shapes/c1", "live-shapes/c2", "live-shapes/c3", "ws-streams/w7", "ws-streams/w4", "ws-streams/w1_")): continue
    try: d = json.loads(fr.text)
    except Exception: continue
    if not (isinstance(d, dict) and "stream" in d): continue
    data = d["data"]
    if isinstance(data, dict):
        key = (data.get("e"), d["stream"].partition("@")[2] or d["stream"])
    elif isinstance(data, list) and data and isinstance(data[0], dict):
        key = ("array:" + str(data[0].get("e")), d["stream"])
    else: continue
    if key not in samples and len(samples) < 60:
        samples[key] = fr.text
print("frame families sampled:", len(samples))

# field-level mutations: (description, function(value)->new value or DELETE)
DELETE = object()
BAD_NUM_STR = ["", "NaN", "Infinity", "-1", "+1", "1e400", " 1", "1 ", "1_0", "١٢٣", "0x10", ".5", "5.", "1,5", "--1", "1e", "\u00a01"]
def muts(value, key, kind_hint):
    out = [("delete", DELETE), ("null", None), ("true", True), ("list", []), ("dict", {})]
    if isinstance(value, str):
        out += [("as-number", 12345), ("as-float", 1.5)] + [(f"str {s!r}", s) for s in BAD_NUM_STR]
    elif isinstance(value, bool):
        out += [("as-str", "true"), ("as-int", 1)]
    elif isinstance(value, int):
        out += [("as-str", str(value)), ("as-float", float(value)), ("negative", -1), ("int64+1", 2**63), ("huge", 10**30), ("float-int", value + 0.5)]
    return out

OPTIONAL = {"ps", "st", "P", "r", "ap", "f", "L", "B", "nq"}  # tolerated absent
IGNORED = {"e", "ap", "f", "L", "B"}  # not parsed as numbers; e is the dispatch key
accepted_bad = collections.Counter(); examples = {}; exceptions = 0; total = 0
for (ev, stream), text in samples.items():
    doc = json.loads(text)
    data = doc["data"]
    targets = []
    rows = data if isinstance(data, list) else [data]
    row = rows[0]
    paths = [(k,) for k in row if k != "k"]
    if "k" in row: paths += [("k", k) for k in row["k"]]
    for path in paths:
        container = row
        for p in path[:-1]: container = container[p]
        original = container[path[-1]]
        for desc, newv in muts(original, path[-1], ev):
            if newv is original: continue
            d2 = copy.deepcopy(doc)
            rows2 = d2["data"] if isinstance(d2["data"], list) else [d2["data"]]
            c2 = rows2[0]
            for p in path[:-1]: c2 = c2[p]
            if newv is DELETE: del c2[path[-1]]
            else: c2[path[-1]] = newv
            txt = json.dumps(d2, ensure_ascii=False)
            total += 1
            try:
                res = dec.decode(txt)
            except Exception as exc:
                exceptions += 1; print("EXC", ev, path, desc, repr(exc)); continue
            key = path[-1]
            is_array = isinstance(data, list)
            benign = key in IGNORED or key == "S" or (key in OPTIONAL and newv is DELETE) or (path[0] == "k" and key in ("f", "L", "B"))
            typed = not isinstance(res, (MalformedFrame, UnknownEvent, ControlReply))
            if typed and not benign:
                # an array element mutation is allowed to be skipped (counted) when the frame survives
                if is_array and isinstance(res, MarkPriceEvents) and res.rejected >= 1:
                    continue
                k = (ev, key, desc)
                accepted_bad[k] += 1; examples.setdefault(k, txt[:260])
print("mutations tried:", total, "exceptions:", exceptions, "typed events accepted despite a mutated field:", sum(accepted_bad.values()))
grp = collections.defaultdict(list)
for (ev, key, desc), n in sorted(accepted_bad.items()): grp[(ev.split(":")[-1], key)].append(desc)
for (ev, key), descs in sorted(grp.items()):
    print(f"  {ev:18s} {key:4s} accepted: {len(descs)} variants e.g. {descs[:6]}")
