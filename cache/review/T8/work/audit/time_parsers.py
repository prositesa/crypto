import time
from pathlib import Path
from trader.adapters.binance.parse_market_rest import *
from trader.adapters.binance.parsing import decode_json
from trader_domain.contract_family import ContractVenue
L = Path(r"C:\Users\NSDAA\CRYPTO\.cache\review\T8\live")
def t(label, n, fn, reps=5):
    raw = next(L.glob(f"{n:02d}_*")).read_bytes()
    best_d = best_p = 1e9
    for _ in range(reps):
        a = time.perf_counter(); d = decode_json(raw); b = time.perf_counter(); fn(d); c = time.perf_counter()
        best_d = min(best_d, b - a); best_p = min(best_p, c - b)
    print(f"{label:22s} bytes={len(raw):8d} decode={best_d*1000:7.1f} ms parse={best_p*1000:7.1f} ms")
U, C = ContractVenue.USD_M, ContractVenue.COIN_M
t("exchangeInfo fapi", 2, lambda d: parse_listing(U, d, 1))
t("exchangeInfo dapi", 3, lambda d: parse_listing(C, d, 1))
t("bookTicker fapi", 5, lambda d: parse_book_tickers_all(U, d, 1))
t("premiumIndex fapi", 8, lambda d: parse_mark_prices(U, d, 1))
t("klines 499", 11, parse_klines)
t("depth 1000 dapi", 25, lambda d: parse_depth_snapshot(d, symbol="BTCUSD_PERP", requested_limit=1000))
t("schedule", 15, lambda d: parse_trading_schedule(d, 1))
