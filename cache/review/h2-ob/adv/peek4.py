import json
import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h2-ob/adv")
import _boot  # noqa: E402,F401
from trader.adapters.binance.parse_stream import BinanceStreamDecoder  # noqa: E402

DES = "C:/Users/NSDAA/CRYPTO/.cache/design/"
n = 0
for line in open(DES + "dq-rules/ws_c2.jsonl", encoding="utf-8"):
    r = json.loads(line)
    if r["kind"] == "msg" and r.get("e") == "depthUpdate":
        print({k: (v if len(str(v)) < 60 else str(v)[:60]) for k, v in r.items()})
        data = {k: v for k, v in r.items() if k not in ("kind", "rw", "rm", "st", "sz")}
        print(BinanceStreamDecoder().decode(json.dumps({"stream": r["st"], "data": data})))
        n += 1
        if n >= 2:
            break
for fname in ("coinm-depth100ms.jsonl", "usdm-perp-depth100ms.jsonl"):
    with open(DES + "live-shapes/samples/" + fname, encoding="utf-8") as f:
        for i, line in enumerate(f):
            if i < 2:
                print(fname, line[:300])
