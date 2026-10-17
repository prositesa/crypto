import json, collections
f = json.load(open("fapi_exchangeInfo.json", encoding="utf-8"))
syms = f["symbols"]
ft = collections.Counter(fl["filterType"] for s in syms for fl in s["filters"])
print("filter types:", ft)
prc = collections.Counter(fl.get("positionControlSide") for s in syms for fl in s["filters"] if fl["filterType"]=="POSITION_RISK_CONTROL")
print("positionControlSide values:", prc)
for s in syms:
    for fl in s["filters"]:
        if fl["filterType"]=="POSITION_RISK_CONTROL" and fl.get("positionControlSide")!="NONE":
            print("  PRC", s["symbol"], s["status"], fl)
print("--- quarterlies and non-USDT/USDC TRADING")
for s in syms:
    if s["contractType"] in ("CURRENT_QUARTER","NEXT_QUARTER") or (s["status"]=="TRADING" and s["marginAsset"] not in ("USDT","USDC")):
        print(s["symbol"], s["contractType"], s["status"], s["marginAsset"], s["deliveryDate"], s["maintMarginPercent"], s["requiredMarginPercent"], s["liquidationFee"], s["marketTakeBound"], s["underlyingType"])
print("--- maintMarginPercent/requiredMarginPercent distribution TRADING")
print(collections.Counter((s["maintMarginPercent"], s["requiredMarginPercent"]) for s in syms if s["status"]=="TRADING").most_common(10))
print("--- liquidationFee distribution TRADING")
print(collections.Counter((s["contractType"], s["liquidationFee"]) for s in syms if s["status"]=="TRADING").most_common(20))
print("--- marketTakeBound distribution")
print(collections.Counter((s["contractType"], s["marketTakeBound"]) for s in syms if s["status"]=="TRADING").most_common(20))
print("--- triggerProtect")
print(collections.Counter((s["contractType"], s["triggerProtect"]) for s in syms if s["status"]=="TRADING").most_common(10))
print("--- USDC perps sample")
print([s["symbol"] for s in syms if s["status"]=="TRADING" and s["marginAsset"]=="USDC"])
print("--- MIN_NOTIONAL distribution by margin asset")
mn = collections.Counter((s["marginAsset"], s["contractType"], fl["notional"]) for s in syms if s["status"]=="TRADING" for fl in s["filters"] if fl["filterType"]=="MIN_NOTIONAL")
print(mn.most_common(20))
print("--- PERCENT_PRICE distribution")
print(collections.Counter((s["contractType"], fl["multiplierUp"], fl["multiplierDown"]) for s in syms if s["status"]=="TRADING" for fl in s["filters"] if fl["filterType"]=="PERCENT_PRICE").most_common(12))
print("--- MAX_NUM_ORDERS")
print(collections.Counter(fl["limit"] for s in syms if s["status"]=="TRADING" for fl in s["filters"] if fl["filterType"]=="MAX_NUM_ORDERS"))
