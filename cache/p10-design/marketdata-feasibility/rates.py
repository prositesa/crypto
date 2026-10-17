import json, math
ft = json.load(open("rest/fapi_24hr.json")); fx = json.load(open("rest/fapi_exchangeInfo.json"))
trading = {s["symbol"] for s in fx["symbols"] if s["status"] == "TRADING"}
lam = [int(r["count"]) / 86400 for r in ft if r["symbol"] in trading]
dt = json.load(open("rest/dapi_24hr.json")); dx = json.load(open("rest/dapi_exchangeInfo.json"))
dtr = {s["symbol"] for s in dx["symbols"] if s.get("contractStatus") == "TRADING"}
lam += [int(r["count"]) / 86400 for r in dt if r["symbol"] in dtr]
print("symbols", len(lam), "sum trades/s (24h avg)", round(sum(lam)))
for tpa in (3.0, 6.0):
    for stress in (1, 5, 10):
        agg = sum(l * stress / tpa for l in lam)
        kl = sum(4 * (1 - math.exp(-(l * stress / tpa) / 4)) for l in lam)
        print(f"trades/agg={tpa} stress x{stress}: aggTrade-all {agg:.0f} msg/s; kline_1m-all {kl:.0f} msg/s (cap {4*len(lam)})")
