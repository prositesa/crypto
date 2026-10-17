"""Reviewer scratch: do the parsers raise anything except ParseFailure on hostile JSON?"""
import json, random, sys, collections, string
from decimal import Decimal
from trader.adapters.binance import parse_account as pa, parse_market as pm, parse_orders as po
from trader.adapters.binance.parsing import ParseFailure, ParseContext, decode_json, JsonError

rng = random.Random(1234)
KEYS = ["symbol","orderId","clientOrderId","side","type","status","positionSide","price","origQty","executedQty",
        "reduceOnly","closePosition","avgPrice","stopPrice","algoId","clientAlgoId","algoType","orderType","algoStatus",
        "quantity","triggerPrice","assets","asset","balance","walletBalance","availableBalance","positionAmt","entryPrice",
        "markPrice","unRealizedProfit","liquidationPrice","notional","updateTime","feeTier","canTrade","canDeposit",
        "canWithdraw","dualSidePosition","multiAssetsMargin","marginType","leverage","enableWithdrawals","ipRestrict",
        "serverTime","rateLimits","symbols","filters","filterType","tickSize","stepSize","minQty","maxQty","notional",
        "makerCommissionRate","takerCommissionRate","totalWalletBalance","totalMarginBalance","isAutoAddMargin","maxNotionalValue",
        "actualOrderId","goodTillDate","time","timezone","exchangeFilters","contractType","baseAsset","quoteAsset","marginAsset",
        "pricePrecision","quantityPrecision","orderTypes","timeInForce","onboardDate","deliveryDate","interval","intervalNum","limit","rateLimitType"]
STRS = ["", "0", "1", "-1", "NaN", "Infinity", "1e999999", "1e-999999", "0.0000000001", "BTCUSDT", "TRADING", "LONG", "BUY", "true", "false", "inf", "9"*30, "x"*5000, "\u0000", "‮", "٣", " 1 ", "1_0", "0x10", "+5", "١٢٣"]
def rnd(depth=0):
    r = rng.random()
    if depth > 4 or r < 0.35:
        return rng.choice([None, True, False, 0, 1, -1, 2**63, 2**200, Decimal("1.5"), Decimal("1E+400"), Decimal("-0"), Decimal("NaN") if False else Decimal("1E-400"), rng.choice(STRS)])
    if r < 0.6:
        return [rnd(depth+1) for _ in range(rng.randint(0,4))]
    return {rng.choice(KEYS): rnd(depth+1) for _ in range(rng.randint(0,12))}

def rows(n):
    return [ {k: rnd(3) for k in rng.sample(KEYS, rng.randint(5,40))} for _ in range(n)]

ctx = lambda: ParseContext(as_of_utc_ns=1_700_000_000_000_000_000)
FUNCS = {
 "balances": lambda v: pa.parse_balances(v),
 "account": lambda v: pa.parse_account(v, ctx()),
 "positions": lambda v: pa.parse_positions(v, ctx()),
 "account_config": lambda v: pa.parse_account_config(v),
 "symbol_configs": lambda v: pa.parse_symbol_configs(v, ctx()),
 "position_mode": lambda v: pa.parse_position_mode(v),
 "multi_assets": lambda v: pa.parse_multi_assets_mode(v),
 "commission": lambda v: pa.parse_commission_rate(v),
 "api_restrictions": lambda v: pa.parse_api_restrictions(v),
 "orders": lambda v: po.parse_orders(v, ctx()),
 "algo": lambda v: po.parse_algo_orders(v, ctx()),
 "server_time": lambda v: pm.parse_server_time(v),
 "exchange_info": lambda v: pm.parse_exchange_info(v, ctx()),
}
bad = collections.Counter(); examples = {}
accepted = collections.Counter()
for i in range(40000):
    name, fn = rng.choice(list(FUNCS.items()))
    shape = rng.random()
    v = rows(rng.randint(0,3)) if shape < 0.5 else (rnd() if shape < 0.7 else {k: rnd(2) for k in rng.sample(KEYS, rng.randint(1,30))})
    try:
        fn(v); accepted[name]+=1
    except ParseFailure:
        pass
    except Exception as e:
        key = (name, type(e).__name__)
        bad[key]+=1
        examples.setdefault(key, (repr(e)[:160]))
print("accepted (random input that parsed):", dict(accepted))
print("non-ParseFailure exceptions:", dict(bad))
for k,v in examples.items(): print(k, v)
