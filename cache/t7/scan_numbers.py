import json, re, collections, sys
sys.path.insert(0, ".")
from inventory_lib import iter_texts
PLAIN = re.compile(r"^-?[0-9]+(\.[0-9]+)?$")
bad = collections.Counter(); ex = {}
maxlen = 0
types = collections.Counter()
def check(field, v, ctx):
    global maxlen
    if isinstance(v, str):
        maxlen = max(maxlen, len(v))
        if not PLAIN.match(v):
            bad[(ctx, field)] += 1; ex.setdefault((ctx, field), v)
def handle(d):
    e = d.get("e")
    if e == "bookTicker":
        for f in "bBaA": check(f, d.get(f), e)
        for f in ("u","T","E","st"):
            types[(e,f,type(d.get(f,None)).__name__)] += 1
    elif e == "depthUpdate":
        for side in "ba":
            for lv in d[side]:
                if len(lv) != 2: bad[(e,"len")] += 1
                check("price", lv[0], e); check("qty", lv[1], e)
        for f in ("U","u","pu","T","E","st"):
            types[(e,f,type(d.get(f,None)).__name__)] += 1
    elif e == "markPriceUpdate":
        for f in "pPirap": check(f if f!="ap" else "ap", d.get(f), e) if f in d else None
        check("ap", d.get("ap"), e)
        for f in ("T","E","st"):
            types[(e,f,type(d.get(f,None)).__name__)] += 1
        for f in ("p","P","i","r","ap"):
            if f not in d: bad[(e, "missing:"+f)] += 1
    elif e == "kline":
        k = d["k"]
        for f in "ochlvqVQB": check(f, k.get(f), e)
        for f in ("t","T","f","L","n","x"):
            types[(e,f,type(k.get(f,None)).__name__)] += 1
for src, t, text in iter_texts():
    try: o = json.loads(text)
    except Exception: continue
    if not isinstance(o, dict): continue
    if "stream" in o:
        data = o["data"]
    elif "e" in o:
        data = o
    else: continue
    for d in (data if isinstance(data, list) else [data]):
        if isinstance(d, dict): handle(d)
print("maxlen", maxlen)
for k, c in bad.items(): print("BAD", k, c, repr(ex.get(k)))
for k, c in sorted(types.items()): print(k, c)
