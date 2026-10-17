"""Scratch check of the T8 parsers against the unedited captures (not part of the product)."""

import time
from pathlib import Path

from trader.adapters.binance.parse_market_rest import (
    parse_book_tickers_all,
    parse_depth_snapshot,
    parse_klines,
    parse_listing,
    parse_mark_prices,
    parse_trading_schedule,
)
from trader.adapters.binance.parsing import decode_json
from trader_domain.contract_family import ContractFamily, ContractVenue

D = Path("C:/Users/NSDAA/CRYPTO/.cache/design")
FETCHED = 1_791_619_800_000_000_000


def load(path: str) -> object:
    return decode_json((D / path).read_bytes())


t = time.perf_counter()
listing = parse_listing(ContractVenue.USD_M, load("usdm-rest/out/02_exchangeInfo.json"), FETCHED)
print("fapi listing", len(listing.value.records), "skipped", listing.value.skipped_symbols, "rej", listing.rejected, listing.samples, f"{time.perf_counter() - t:.3f}s")
counts: dict[str, int] = {}
for rec in listing.value.records:
    counts[rec.family.value] = counts.get(rec.family.value, 0) + 1
print(counts)
dl = parse_listing(ContractVenue.COIN_M, load("coinm/dapi_exchangeInfo.json"), FETCHED)
print("dapi listing", len(dl.value.records), dl.value.skipped_symbols, dl.rejected, dl.samples)
counts = {}
for rec in dl.value.records:
    counts[rec.family.value] = counts.get(rec.family.value, 0) + 1
print(counts)
btc = dl.value.get("BTCUSD_PERP")
print(btc)

bt = parse_book_tickers_all(ContractVenue.USD_M, load("usdm-rest/out/31_bookTicker_all.json"), FETCHED)
print("fapi book", len(bt.value.tops), bt.rejected, [t.symbol for t in bt.value.tops if not t.is_two_sided])
bt = parse_book_tickers_all(ContractVenue.COIN_M, load("coinm/out/08_bookTicker_all.json"), FETCHED)
print("dapi book", len(bt.value.tops), bt.rejected, [t.symbol for t in bt.value.tops if not t.is_two_sided])
mp = parse_mark_prices(ContractVenue.USD_M, load("usdm-rest/out/30_premIdx_all.json"), FETCHED)
print("fapi marks", len(mp.value.ticks), mp.rejected, mp.samples)
mp = parse_mark_prices(ContractVenue.USD_M, load("usdm-rest/out/34_premIdx_btc.json"), FETCHED)
print("fapi single mark", len(mp.value.ticks))
mp = parse_mark_prices(ContractVenue.COIN_M, load("coinm/out/10_premiumIndex_all.json"), FETCHED)
print("dapi marks", len(mp.value.ticks), mp.rejected)
mp = parse_mark_prices(ContractVenue.COIN_M, load("coinm/out/27_premiumIndex_sym.json"), FETCHED)
print("dapi single mark", len(mp.value.ticks))
sched = parse_trading_schedule(load("usdm-rest/out/43_tradingSchedule.json"), FETCHED)
print("schedule", len(sched.value.sessions), sched.rejected, sched.samples, sched.value.update_ms)

snap = parse_depth_snapshot(load("usdm-rest/out/57_depth_btc_l1000.json"), symbol="BTCUSDT", requested_limit=1000)
print("depth", snap.last_update_id, len(snap.bids), len(snap.asks))
snap = parse_depth_snapshot(load("coinm/out/54_expired_depth.json"), symbol="BTCUSD_260925", requested_limit=5)
print("expired depth", snap)
kl = parse_klines(load("usdm-rest/out/05_klines_btc_1m_l499.json"))
print("klines", len(kl), kl[-1].open_time_ms, kl[-1].close_time_ms)
kl = parse_klines(load("coinm/out/12_klines_perp.json"))
print("dapi klines", len(kl))
print(ContractFamily.CRYPTO_PERPETUAL)
