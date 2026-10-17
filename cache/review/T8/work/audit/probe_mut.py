"""Which hostile numeric values get through the models when the parser's own check is weakened?"""
import copy, sys, importlib
from pathlib import Path
from trader.adapters.binance.parsing import decode_json, ParseFailure
from trader_domain.contract_family import ContractVenue
L = Path(r"C:\Users\NSDAA\CRYPTO\.cache\review\T8\live")
U, C = ContractVenue.USD_M, ContractVenue.COIN_M
def load(n): return decode_json(next(L.glob(f"{n:02d}_*")).read_bytes())

def run(modname, hostile, label):
    m = importlib.import_module(modname)
    through = []
    # (parser, sample n, row picker, field list)
    book = load(5)[:3]
    mark = load(8)[:3]
    kl = load(11)[:5]
    dp = load(13)
    sched = load(15)
    cases = []
    for key in ("bidPrice", "bidQty", "askPrice", "askQty", "lastUpdateId", "time"):
        b = copy.deepcopy(book); b[1][key] = hostile(key); cases.append((f"book.{key}", lambda b=b: m.parse_book_tickers_all(U, b, 1), 3))
    for key in ("markPrice", "indexPrice", "estimatedSettlePrice", "lastFundingRate", "nextFundingTime", "time"):
        b = copy.deepcopy(mark); b[1][key] = hostile(key); cases.append((f"mark.{key}", lambda b=b: m.parse_mark_prices(U, b, 1), 3))
    for idx, name in ((0, "openTime"), (1, "open"), (2, "high"), (3, "low"), (4, "close"), (5, "volume"), (6, "closeTime"), (7, "quoteVolume"), (8, "trades"), (9, "takerBuyBase"), (10, "takerBuyQuote")):
        b = copy.deepcopy(kl); b[2][idx] = hostile(name); cases.append((f"kline.{name}", lambda b=b: m.parse_klines(b), 5))
    for key in ("lastUpdateId", "E", "T"):
        b = copy.deepcopy(dp); b[key] = hostile(key); cases.append((f"depth.{key}", lambda b=b: m.parse_depth_snapshot(b, symbol="BTCUSDT", requested_limit=100), None))
    b = copy.deepcopy(dp); b["bids"][3][0] = hostile("price"); cases.append(("depth.bid price", lambda b=b: m.parse_depth_snapshot(b, symbol="BTCUSDT", requested_limit=100), None))
    b = copy.deepcopy(dp); b["bids"][3][1] = hostile("qty"); cases.append(("depth.bid qty", lambda b=b: m.parse_depth_snapshot(b, symbol="BTCUSDT", requested_limit=100), None))
    for name, fn, total in cases:
        try:
            r = fn()
            if total is None:
                through.append(name)
            else:
                value = r.value if hasattr(r, "value") else r
                kept = len(getattr(value, "tops", getattr(value, "ticks", value)))
                if kept == total or (isinstance(value, tuple) and kept == total):
                    through.append(name)
        except (ParseFailure, ValueError):
            pass
    print(f"{modname} / {label}: values that got through the models: {through}")

for mod in ("pm_p09", "pm_p18", "trader.adapters.binance.parse_market_rest"):
    run(mod, lambda k: "-5", "negative text '-5'")
    run(mod, lambda k: True, "boolean true")
