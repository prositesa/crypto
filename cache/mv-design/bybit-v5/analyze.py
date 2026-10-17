import json, os, statistics as st, collections as co
D = os.path.dirname(os.path.abspath(__file__))
ins = json.load(open(os.path.join(D, "instruments_linear.json")))["result"]["list"]
tk = {t["symbol"]: t for t in json.load(open(os.path.join(D, "tickers_linear.json")))["result"]["list"]}
print("linear instruments:", len(ins))
print("by contractType/settle/status:", co.Counter((i["contractType"], i["settleCoin"], i["status"]) for i in ins).most_common())
perp = [i for i in ins if i["contractType"] == "LinearPerpetual" and i["settleCoin"] == "USDT" and i["quoteCoin"] == "USDT"]
trad = [i for i in perp if i["status"] == "Trading"]
print("USDT linear perps:", len(perp), "Trading:", len(trad))
print("symbolType:", co.Counter(i.get("symbolType") for i in trad).most_common())
print("isPreListing:", co.Counter(i.get("isPreListing") for i in trad))
print("fundingInterval (min):", co.Counter(i["fundingInterval"] for i in trad).most_common())
print("minNotionalValue:", co.Counter(i["lotSizeFilter"].get("minNotionalValue") for i in trad).most_common(8))
print("maxLeverage:", co.Counter(i["leverageFilter"]["maxLeverage"] for i in trad).most_common(10))
print("upper/lowerFundingRate sample BTC:", [(i["symbol"], i["upperFundingRate"], i["lowerFundingRate"], i["fundingInterval"], i["priceFilter"], i["lotSizeFilter"], i["leverageFilter"], i.get("riskParameters"), i.get("tags")) for i in trad if i["symbol"] in ("BTCUSDT",)])
print("keys of one instrument:", sorted(ins[0].keys()))
# spreads
spreads = []; turn = []
for i in trad:
    t = tk.get(i["symbol"])
    if not t: continue
    b, a = float(t["bid1Price"] or 0), float(t["ask1Price"] or 0)
    if b > 0 and a > 0:
        spreads.append(((a - b) / ((a + b) / 2) * 1e4, i["symbol"], float(t["turnover24h"])))
    turn.append(float(t["turnover24h"]))
spreads.sort()
vals = [s[0] for s in spreads]
print("n with book:", len(vals), "spread bps median", round(st.median(vals), 2), "p25", round(vals[len(vals)//4], 2), "p75", round(vals[3*len(vals)//4], 2), "p90", round(vals[int(.9*len(vals))], 2))
print("BTC/ETH/SOL spread bps:", [(s[1], round(s[0], 3)) for s in spreads if s[1] in ("BTCUSDT", "ETHUSDT", "SOLUSDT")])
turn.sort()
print("turnover24h USD median", round(st.median(turn)), "p10", round(turn[len(turn)//10]), "p90", round(turn[int(.9*len(turn))]), "n<1M", sum(1 for x in turn if x < 1e6), "n<100k", sum(1 for x in turn if x < 1e5))
print("fundingIntervalHour in tickers:", co.Counter(t.get("fundingIntervalHour") for s, t in tk.items() if s in {i['symbol'] for i in trad}).most_common())
print("fundingCap sample:", [(s, tk[s].get("fundingCap"), tk[s].get("fundingRate"), tk[s].get("nextFundingTime")) for s in ("BTCUSDT", "ETHUSDT")])
fr = sorted(abs(float(tk[i["symbol"]]["fundingRate"] or 0)) for i in trad if i["symbol"] in tk)
print("abs current fundingRate median", fr[len(fr)//2], "p90", fr[int(.9*len(fr))], "max", fr[-1])
print("ticker keys:", sorted(tk["BTCUSDT"].keys()))
rl = json.load(open(os.path.join(D, "risk_limit_btcusdt.json")))["result"]
print("BTCUSDT risk tiers:", len(rl["list"]), [(x["id"], x["riskLimitValue"], x["maintenanceMargin"], x["initialMargin"], x["maxLeverage"], x["mmDeduction"], x["isLowestRisk"]) for x in rl["list"][:5]])
print("cursor:", rl.get("nextPageCursor"))
# compare to Binance USD-M universe file if present
