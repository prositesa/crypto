"""H6 audit A: recompute every weight of Appendix B against the code, by measurement.

The ORACLE below is typed from Appendix B of the plan (and the DOC kline table); it does not import
any weight table of the product. The client under test is the real BinanceMarketClient over the real
ReadClient and the real WeightBudget; only the transport is scripted (no socket).
"""

import asyncio
import sys
from decimal import Decimal  # noqa: F401
from typing import Any

from tests.unit.binance_market.rest_support import (
    LATE_NOW_MS,
    ScriptedMarket,
    raw_body,
    scripted_market,
)
from tests.unit.binance_read.scripted import query_of, response
from trader.adapters.binance.endpoints import HostKind
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError

ORACLE_DEPTH = {5: 2, 10: 2, 20: 2, 50: 2, 100: 5, 500: 10, 1000: 20}


def oracle_klines(limit: int) -> int:
    if 1 <= limit < 100:
        return 1
    if 100 <= limit < 500:
        return 2
    if 500 <= limit <= 1000:
        return 5
    if 1000 < limit <= 1500:
        return 10
    raise ValueError(limit)


USD, COIN = ContractVenue.USD_M, ContractVenue.COIN_M
PATHS = {
    USD: {
        "time": "/fapi/v1/time",
        "info": "/fapi/v1/exchangeInfo",
        "depth": "/fapi/v1/depth",
        "klines": "/fapi/v1/klines",
        "book": "/fapi/v1/ticker/bookTicker",
        "mark": "/fapi/v1/premiumIndex",
        "schedule": "/fapi/v1/tradingSchedule",
    },
    COIN: {
        "info": "/dapi/v1/exchangeInfo",
        "depth": "/dapi/v1/depth",
        "klines": "/dapi/v1/klines",
        "book": "/dapi/v1/ticker/bookTicker",
        "mark": "/dapi/v1/premiumIndex",
    },
}

FAILURES: list[str] = []
ROWS: list[tuple[str, str, int, int, int]] = []  # name, params, expected, charged, sent


def serve(rig: ScriptedMarket) -> None:
    sc = rig.scripted
    sc.on("/fapi/v1/time", response(raw_body("server_time.json")))
    sc.on("/fapi/v1/exchangeInfo", response(raw_body("exchange_info_fapi.json")))
    sc.on("/dapi/v1/exchangeInfo", response(raw_body("exchange_info_dapi.json")))
    sc.on("/fapi/v1/depth", response(raw_body("depth_btcusdt_l100.json")))
    sc.on("/dapi/v1/depth", response(raw_body("depth_btcusd_perp_l5.json")))
    sc.on("/fapi/v1/klines", response(raw_body("klines_btcusdt_1m_last40.json")))
    sc.on("/dapi/v1/klines", response(raw_body("klines_btcusd_perp_1m_l3.json")))
    sc.on("/fapi/v1/ticker/bookTicker", response(raw_body("book_tickers_fapi.json")))
    sc.on("/dapi/v1/ticker/bookTicker", response(raw_body("book_tickers_dapi.json")))
    sc.on("/fapi/v1/premiumIndex", response(raw_body("premium_index_fapi.json")))
    sc.on("/dapi/v1/premiumIndex", response(raw_body("premium_index_dapi.json")))
    sc.on("/fapi/v1/tradingSchedule", response(raw_body("trading_schedule.json")))


async def measure(rig: ScriptedMarket, label: str, params_text: str, expected: int, call: Any) -> None:
    budget = rig.budgets[HostKind.FUTURES]
    rig.clock.advance_ns(61 * NS_PER_S)  # empty the sliding window
    before = budget.snapshot().own_in_window
    sent_before = len(rig.scripted.requests)
    try:
        await call()
    except MarketRestError:
        pass
    charged = budget.snapshot().own_in_window - before
    sent = len(rig.scripted.requests) - sent_before
    ROWS.append((label, params_text, expected, charged, sent))
    if charged != expected:
        FAILURES.append(f"{label} {params_text}: expected {expected} charged {charged} (sent {sent})")
    if expected > 0 and sent != 1:
        FAILURES.append(f"{label} {params_text}: expected 1 request on the wire, saw {sent}")
    if expected == 0 and sent != 0:
        FAILURES.append(f"{label} {params_text}: expected NOTHING on the wire, saw {sent}")


async def main() -> None:
    rig = scripted_market(
        now_ms=LATE_NOW_MS, ip_weight_limit_per_minute=2400, ip_weight_fraction=1.0
    )
    serve(rig)
    c = rig.client
    await measure(rig, "time", "", 1, c.fetch_server_time)
    for venue in (USD, COIN):
        await measure(rig, f"listing {venue.value}", "", 1, lambda v=venue: c.fetch_listing(v))
        await measure(rig, f"book_tickers {venue.value}", "no symbol", 5, lambda v=venue: c.fetch_book_tickers(v))
        await measure(rig, f"mark_prices {venue.value}", "no symbol", 10, lambda v=venue: c.fetch_mark_prices(v))
    await measure(rig, "trading_schedule", "", 5, c.fetch_trading_schedule)
    sym = {USD: "BTCUSDT", COIN: "BTCUSD_PERP"}
    for venue in (USD, COIN):
        for limit, weight in ORACLE_DEPTH.items():
            await measure(rig, f"depth {venue.value}", f"limit={limit}", weight, lambda v=venue, n=limit: c.fetch_depth(v, sym[v], n))
        for bad in (0, 1, 3, 4, 6, 19, 21, 25, 51, 99, 101, 499, 501, 999, 1001, 1500, -5, True, "5", 5.0, None):
            await measure(rig, f"depth {venue.value} REFUSED", f"limit={bad!r}", 0, lambda v=venue, n=bad: c.fetch_depth(v, sym[v], n))
        for limit in list(range(1, 1501)):
            expected = oracle_klines(limit)
            await measure(rig, f"klines {venue.value}", f"limit={limit}", expected, lambda v=venue, n=limit: c.fetch_klines(v, sym[v], "1m", n, None))
        for bad in (0, -1, 1501, 2000, True, "100", 100.0, None):
            await measure(rig, f"klines {venue.value} REFUSED", f"limit={bad!r}", 0, lambda v=venue, n=bad: c.fetch_klines(v, sym[v], "1m", n, None))
    # query strings
    seen: dict[str, set[tuple[str, ...]]] = {}
    for request in rig.scripted.requests:
        seen.setdefault(request.path, set()).add(tuple(sorted(query_of(request))))
    print("QUERY KEYS BY PATH")
    for path in sorted(seen):
        print("  ", path, sorted(seen[path]))
    total = len(ROWS)
    print(f"measured {total} calls; failures: {len(FAILURES)}")
    for line in FAILURES[:40]:
        print("FAIL", line)
    # print a compact table: one line per (label) summarising
    by_label: dict[str, list[tuple[str, int, int]]] = {}
    for label, params, expected, charged, sent in ROWS:
        by_label.setdefault(label, []).append((params, expected, charged))
    for label, items in by_label.items():
        if label.startswith("klines"):
            tiers: dict[int, tuple[str, str]] = {}
            for params, expected, charged in items:
                n = int(params.split("=")[1]) if params.split("=")[1].lstrip("-").isdigit() else -1
                lo, hi = tiers.get(charged, (n, n))
                tiers[charged] = (min(lo, n), max(hi, n))  # type: ignore[assignment]
            print(label, "weight -> limit range:", {w: tiers[w] for w in sorted(tiers)})
        elif "REFUSED" in label:
            print(label, "all refused with 0 charge and 0 sent:", all(e == c == 0 for _, e, c in items), f"({len(items)} cases)")
        else:
            print(label, [(p, c) for p, _, c in items])
    sys.exit(1 if FAILURES else 0)


asyncio.run(main())
