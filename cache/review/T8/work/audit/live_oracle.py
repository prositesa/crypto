"""Offline oracle: compare the product parsers with an independent plain-json reading of the
LIVE bodies captured by live_collect.py (no network here)."""
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

from trader.adapters.binance.parse_market_rest import (
    parse_book_tickers_all, parse_depth_snapshot, parse_klines, parse_listing,
    parse_mark_prices, parse_trading_schedule,
)
from trader.adapters.binance.parsing import decode_json
from trader_domain.candles import drop_forming_bar
from trader_domain.contract_family import ContractVenue

LIVE = Path(r"C:\Users\NSDAA\CRYPTO\.cache\review\T8\live")
U, C = ContractVenue.USD_M, ContractVenue.COIN_M
log = json.loads((LIVE / "log.json").read_text(encoding="utf-8"))["requests"]
by_n = {e["n"]: e for e in log}
problems = []


def raw(n):
    return (LIVE / by_n[n]["file"]).read_bytes()


def plain(n):
    return json.loads(raw(n), parse_float=Decimal)


def prod(n):
    return decode_json(raw(n))


def check(cond, msg):
    if not cond:
        problems.append(msg)
        print("PROBLEM:", msg)


def D(x):
    return Decimal(x)


# ---------------- exchangeInfo ----------------
for n, venue in ((2, U), (3, C)):
    body = plain(n)
    parsed = parse_listing(venue, prod(n), 1)
    listing = parsed.value
    syms = body["symbols"]
    print(f"exchangeInfo {venue.name}: raw symbols={len(syms)} records={len(listing.records)} "
          f"skipped={len(listing.skipped_symbols)} rejected={parsed.rejected} samples={parsed.samples}")
    check(len(syms) == len(listing.records) + len(listing.skipped_symbols), f"{venue} symbol count")
    by_symbol = {r.symbol: r for r in listing.records}
    status_key = "status" if venue is U else "contractStatus"
    raw_status = Counter(s[status_key] for s in syms)
    print("   raw status counts:", dict(raw_status))
    print("   record status_raw counts:", dict(Counter(r.status_raw for r in listing.records)))
    print("   is_trading:", sum(r.is_trading for r in listing.records), "families:",
          dict(Counter(r.family.name for r in listing.records)))
    # keys present only on one host
    print("   keys of first symbol:", sorted(syms[0].keys()))
    for s in syms:
        r = by_symbol.get(s["symbol"])
        if r is None:
            continue
        f = {x["filterType"]: x for x in s["filters"]}
        check(r.status_raw == s[status_key], f"{s['symbol']} status")
        check(r.pair == s["pair"], f"{s['symbol']} pair")
        check(r.contract_type_raw == s["contractType"], f"{s['symbol']} contractType")
        check(r.tick_size == D(f["PRICE_FILTER"]["tickSize"]), f"{s['symbol']} tick")
        check(r.step_size == D(f["LOT_SIZE"]["stepSize"]), f"{s['symbol']} step")
        check(r.min_price == D(f["PRICE_FILTER"]["minPrice"]), f"{s['symbol']} minPrice")
        check(r.max_price == D(f["PRICE_FILTER"]["maxPrice"]), f"{s['symbol']} maxPrice")
        check(r.delivery_ms == s.get("deliveryDate"), f"{s['symbol']} delivery")
        check(r.onboard_ms == s.get("onboardDate"), f"{s['symbol']} onboard")
        if venue is C:
            check(r.contract_size == D(s["contractSize"]), f"{s['symbol']} contractSize")
            check("MIN_NOTIONAL" not in f, f"{s['symbol']} dapi has MIN_NOTIONAL")
        else:
            check(r.contract_size is None, f"{s['symbol']} fapi contract size")
            if "MIN_NOTIONAL" in f:
                check(r.min_notional == D(f["MIN_NOTIONAL"]["notional"]), f"{s['symbol']} notional")
        if "PERCENT_PRICE" in f:
            check(r.percent_price_up == D(f["PERCENT_PRICE"]["multiplierUp"]), f"{s['symbol']} pp up")
    # the non-ASCII symbols
    odd = [s["symbol"] for s in syms if not s["symbol"].isascii()]
    print("   non-ASCII symbols:", odd, "all parsed:", all(o in by_symbol for o in odd))
    # a symbol filtered out of trading statuses
    skipped_names = parsed.value.skipped_symbols
    print("   skipped:", skipped_names[:5])

# ---------------- bookTicker bulk ----------------
for n, venue in ((5, U), (6, C)):
    body = plain(n)
    parsed = parse_book_tickers_all(venue, prod(n), 1)
    batch = parsed.value
    print(f"bookTicker {venue.name}: raw rows={len(body)} tops={len(batch.tops)} rejected={parsed.rejected}")
    check(len(body) == len(batch.tops) + parsed.rejected, f"{venue} bookTicker count")
    tops = {t.symbol: t for t in batch.tops}
    zero = [t.symbol for t in batch.tops if not t.is_two_sided]
    print("   not two-sided rows:", zero)
    for row in body:
        t = tops.get(row["symbol"])
        if t is None:
            continue
        check(t.bid == D(row["bidPrice"]) and t.ask == D(row["askPrice"]), f"{row['symbol']} prices")
        check(t.bid_qty == D(row["bidQty"]) and t.ask_qty == D(row["askQty"]), f"{row['symbol']} qty")
        check(t.update_id == row["lastUpdateId"], f"{row['symbol']} update_id")
        check(t.event_ms == row["time"] == t.tx_ms, f"{row['symbol']} time")
    print("   keys:", sorted(body[0].keys()))
    # id equality across the non-zero rows: lastUpdateId monotonic?  (informational)

# ---------------- premiumIndex bulk ----------------
for n, venue in ((8, U), (9, C)):
    body = plain(n)
    parsed = parse_mark_prices(venue, prod(n), 1)
    batch = parsed.value
    print(f"premiumIndex {venue.name}: raw rows={len(body)} ticks={len(batch.ticks)} rejected={parsed.rejected}")
    check(len(body) == len(batch.ticks) + parsed.rejected, f"{venue} premium count")
    ticks = {t.symbol: t for t in batch.ticks}
    print("   keys:", sorted(body[0].keys()))
    empties = Counter()
    for row in body:
        for k, v in row.items():
            if v == "" or v is None:
                empties[k] += 1
        t = ticks.get(row["symbol"])
        if t is None:
            continue
        check(t.mark == D(row["markPrice"]), f"{row['symbol']} mark")
        check(t.index == D(row["indexPrice"]), f"{row['symbol']} index")
        check(t.next_funding_ms == row["nextFundingTime"], f"{row['symbol']} nextFunding")
        check(t.event_ms == row["time"], f"{row['symbol']} time")
        if row.get("lastFundingRate") not in (None, ""):
            check(t.funding_rate == D(row["lastFundingRate"]), f"{row['symbol']} rate")
        else:
            check(t.funding_rate is None, f"{row['symbol']} rate none")
    print("   empty-string/None fields per key:", dict(empties))
    print("   funding_rate None:", sum(t.funding_rate is None for t in batch.ticks),
          "next_funding 0:", sum(t.next_funding_ms == 0 for t in batch.ticks))

# ---------------- klines ----------------
for n, venue in ((11, U), (12, C), (22, U), (23, C)):
    body = plain(n)
    bars = parse_klines(prod(n))
    srv_ms = json.loads(raw(1))["serverTime"]
    print(f"klines n={n} {venue.name}: raw rows={len(body)} bars={len(bars)} first_open={bars[0].open_time_ms} "
          f"last_open={bars[-1].open_time_ms} last_close={bars[-1].close_time_ms} (server {srv_ms})")
    check(len(body) == len(bars), f"klines {n} count")
    for row, bar in zip(body, bars, strict=True):
        check(bar.open_time_ms == row[0] and bar.close_time_ms == row[6], f"klines {n} times")
        check(bar.open == D(row[1]) and bar.high == D(row[2]) and bar.low == D(row[3]) and bar.close == D(row[4]),
              f"klines {n} ohlc {row[0]}")
        check(bar.volume == D(row[5]) and bar.quote_volume == D(row[7]) and bar.trades == row[8], f"klines {n} vol")
        check(bar.taker_buy_volume == D(row[9]) and bar.taker_buy_quote_volume == D(row[10]), f"klines {n} taker")
    split = drop_forming_bar(bars, srv_ms + 3000, 250)
    print(f"   drop_forming_bar: closed={len(split.closed)} forming={len(split.forming)}")
    check(len(split.forming) <= 1, f"klines {n} forming count")
    check(all(b.close_time_ms < srv_ms for b in split.closed), f"klines {n} closed bars are in the past")
    gaps = [(a.open_time_ms, b.open_time_ms) for a, b in zip(bars, bars[1:]) if b.open_time_ms - a.open_time_ms != (bars[1].open_time_ms - bars[0].open_time_ms)]
    print("   irregular steps:", gaps[:3], "step:", bars[1].open_time_ms - bars[0].open_time_ms)

# ---------------- depth ----------------
for n, venue, symbol, limit in ((13, U, "BTCUSDT", 100), (14, C, "BTCUSD_PERP", 100),
                                (24, U, "NAVERUSDT", 1000), (25, C, "BTCUSD_PERP", 1000)):
    body = plain(n)
    snap = parse_depth_snapshot(prod(n), symbol=symbol, requested_limit=limit)
    print(f"depth n={n} {symbol} limit {limit}: bids={len(snap.bids)}/{len(body['bids'])} asks={len(snap.asks)}/{len(body['asks'])} "
          f"keys={sorted(body)} lastUpdateId={snap.last_update_id}")
    check(snap.last_update_id == body["lastUpdateId"], f"depth {n} id")
    check(snap.bids == tuple((D(p), D(q)) for p, q in body["bids"]), f"depth {n} bids")
    check(snap.asks == tuple((D(p), D(q)) for p, q in body["asks"]), f"depth {n} asks")
    check(snap.event_ms == body["E"] and snap.tx_ms == body["T"], f"depth {n} E/T")
    check(snap.requested_limit == limit, f"depth {n} limit")

# ---------------- tradingSchedule ----------------
body = plain(15)
parsed = parse_trading_schedule(prod(15), 1)
n_raw = sum(len(g["sessions"]) for g in body["marketSchedules"].values())
print(f"tradingSchedule: groups={list(body['marketSchedules'])} raw sessions={n_raw} parsed={len(parsed.value.sessions)} "
      f"rejected={parsed.rejected} update={body.get('updateTime')} types={dict(Counter(s['type'] for g in body['marketSchedules'].values() for s in g['sessions']))}")
check(n_raw == len(parsed.value.sessions) + parsed.rejected, "schedule count")

# ---------------- single answers ----------------
for n, venue in ((17, U), (18, C)):
    body = plain(n)
    shape = type(body).__name__
    parsed = parse_book_tickers_all(venue, prod(n), 1)
    print(f"bookTicker single {venue.name}: shape={shape} tops={len(parsed.value.tops)}")
for n, venue in ((19, U), (20, C)):
    body = plain(n)
    shape = type(body).__name__
    parsed = parse_mark_prices(venue, prod(n), 1)
    print(f"premiumIndex single {venue.name}: shape={shape} ticks={len(parsed.value.ticks)}")

print("\nTOTAL PROBLEMS:", len(problems))
