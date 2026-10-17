import json, collections
d = json.load(open("dapi_exchangeInfo.json", encoding="utf-8"))
print("dapi top keys:", list(d.keys()))
print("rateLimits:", d.get("rateLimits"), "exchangeFilters", d.get("exchangeFilters"))
syms = d["symbols"]
print("n", len(syms))
print("symbol keys:", dict(collections.Counter(k for s in syms for k in s)))
for s in syms:
    fl = {x["filterType"]: x for x in s["filters"]}
    print(s["symbol"], s["contractType"], s.get("contractStatus"), s["contractSize"], s["marginAsset"], s["deliveryDate"], "mm%",s["maintMarginPercent"], "rq%",s["requiredMarginPercent"], "liqFee", s.get("liquidationFee"), "mtb", s.get("marketTakeBound"),
      "tick", fl["PRICE_FILTER"]["tickSize"], "lot", fl["LOT_SIZE"]["minQty"], fl["LOT_SIZE"]["maxQty"], fl["LOT_SIZE"]["stepSize"], "mlot", fl["MARKET_LOT_SIZE"]["maxQty"], "pp", fl["PERCENT_PRICE"]["multiplierUp"], fl["PERCENT_PRICE"]["multiplierDown"], "other", [k for k in fl if k not in ("PRICE_FILTER","LOT_SIZE","MARKET_LOT_SIZE","PERCENT_PRICE")])
print(json.dumps([s for s in syms if s["symbol"]=="BTCUSD_PERP"][0], indent=1))
