from pathlib import Path
from trader.adapters.binance.parse_market_rest import parse_listing, parse_book_tickers_all, parse_mark_prices
from trader.adapters.binance.parsing import decode_json
from trader_domain.contract_family import ContractVenue
L = Path(r"C:\Users\NSDAA\CRYPTO\.cache\review\T8\live")
def load(n): return decode_json(next(L.glob(f"{n:02d}_*")).read_bytes())
U, C = ContractVenue.USD_M, ContractVenue.COIN_M
for venue, ln, bn, mn in ((U, 2, 5, 8), (C, 3, 6, 9)):
    listing = parse_listing(venue, load(ln), 1).value
    recs = {r.symbol: r for r in listing.records}
    for label, rows in (("bookTicker", parse_book_tickers_all(venue, load(bn), 1).value.tops), ("premiumIndex", parse_mark_prices(venue, load(mn), 1).value.ticks)):
        usable = sum(1 for t in rows if t.symbol in recs and recs[t.symbol].is_trading)
        not_trading = sum(1 for t in rows if t.symbol in recs and not recs[t.symbol].is_trading)
        unlisted = [t.symbol for t in rows if t.symbol not in recs]
        print(f"{venue.name} {label:12s} rows={len(rows)} usable(TRADING)={usable} listed-not-trading={not_trading} unlisted={len(unlisted)} {unlisted}")
