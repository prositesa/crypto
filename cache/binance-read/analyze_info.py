import json, collections
from pathlib import Path
d = json.loads(Path(".cache/binance-read/exchangeInfo.json").read_text(encoding="utf-8"))
print({k: (type(v).__name__, (len(v) if hasattr(v, "__len__") else v)) for k, v in d.items()})
print("rateLimits", d["rateLimits"])
print("exchangeFilters", d["exchangeFilters"])
print("assets[0]", d["assets"][0], len(d["assets"]))
s0 = d["symbols"][0]
print(json.dumps(s0, indent=1)[:3500])
keysets = collections.Counter(tuple(sorted(s.keys())) for s in d["symbols"])
print("distinct symbol keysets", len(keysets))
allkeys = collections.Counter(k for s in d["symbols"] for k in s)
print(allkeys)
for field in ("status", "contractType", "quoteAsset", "marginAsset", "underlyingType", "underlyingSubType"):
    print(field, collections.Counter(str(s.get(field)) if not isinstance(s.get(field), list) else str(s.get(field)) for s in d["symbols"]).most_common(12))
ftypes = collections.Counter(f["filterType"] for s in d["symbols"] for f in s["filters"])
print("filter types", ftypes)
fkeys = collections.defaultdict(set)
for s in d["symbols"]:
    for f in s["filters"]:
        fkeys[f["filterType"]].update(f.keys())
print({k: sorted(v) for k, v in fkeys.items()})
print("orderTypes", collections.Counter(tuple(s["orderTypes"]) for s in d["symbols"]).most_common(4))
print("timeInForce", collections.Counter(tuple(s["timeInForce"]) for s in d["symbols"]).most_common(4))
# per symbol missing required filters
for need in ("PRICE_FILTER","LOT_SIZE","MARKET_LOT_SIZE","MIN_NOTIONAL"):
    miss = [s["symbol"] for s in d["symbols"] if need not in [f["filterType"] for f in s["filters"]]]
    print("missing", need, len(miss), miss[:8])
# duplicate filter types within symbol?
dups = [s["symbol"] for s in d["symbols"] if len({f["filterType"] for f in s["filters"]}) != len(s["filters"])]
print("symbols with duplicate filter types", len(dups))
# non-ascii / lowercase symbols
odd = [s["symbol"] for s in d["symbols"] if not s["symbol"].isascii() or s["symbol"] != s["symbol"].upper()]
print("odd symbols", ascii(odd[:10]), len(odd))
oddasset = [(s["symbol"], s["baseAsset"]) for s in d["symbols"] if not s["baseAsset"].isalnum() or s["baseAsset"]!=s["baseAsset"].upper()]
print("odd base assets", ascii(oddasset[:10]), len(oddasset))
print("numeric types", collections.Counter(type(s["pricePrecision"]).__name__ for s in d["symbols"]), collections.Counter(type(s["onboardDate"]).__name__ for s in d["symbols"]), collections.Counter(type(s.get("liquidationFee")).__name__ for s in d["symbols"]), collections.Counter(type(s.get("triggerProtect")).__name__ for s in d["symbols"]))
print("pair==symbol", sum(1 for s in d["symbols"] if s["pair"]==s["symbol"]), "of", len(d["symbols"]))
print("sample PERPETUAL USDT", next(s["symbol"] for s in d["symbols"] if s["contractType"]=="PERPETUAL" and s["quoteAsset"]=="USDT"))
