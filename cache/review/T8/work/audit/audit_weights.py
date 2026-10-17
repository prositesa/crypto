"""Independent recomputation of Appendix B weights: oracle table (written from the plan text, not
from the code) versus what the client really charges to the shared budget."""
import asyncio
import sys
from decimal import Decimal

from tests.unit.binance_market.rest_support import (
    LATE_NOW_MS, decoded, raw_body, scripted_market,
)
from tests.unit.binance_read.scripted import response
from trader.adapters.binance.endpoints import HostKind
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError

U, C = ContractVenue.USD_M, ContractVenue.COIN_M

def oracle_klines(limit):
    # plan D1 / DOC: [1,100)=1, [100,500)=2, [500,1000]=5, >1000=10
    if limit < 100: return 1
    if limit < 500: return 2
    if limit <= 1000: return 5
    return 10

ORACLE_DEPTH = {5: 2, 10: 2, 20: 2, 50: 2, 100: 5, 500: 10, 1000: 20}

async def charged(rig, coro):
    before = rig.used()
    try:
        await coro
    except MarketRestError as e:
        pass
    return rig.used() - before

async def main():
    problems = []
    rig = scripted_market(now_ms=LATE_NOW_MS)
    s = rig.scripted
    # script every path with a body that may or may not parse: charge happens at admit anyway
    for p in ("/fapi/v1/time","/fapi/v1/exchangeInfo","/dapi/v1/exchangeInfo","/fapi/v1/depth","/dapi/v1/depth",
              "/fapi/v1/klines","/dapi/v1/klines","/fapi/v1/ticker/bookTicker","/dapi/v1/ticker/bookTicker",
              "/fapi/v1/premiumIndex","/dapi/v1/premiumIndex","/fapi/v1/tradingSchedule"):
        s.on(p, response([]))
    cases = []
    def chk(name, got, want):
        ok = got == want
        cases.append((name, got, want, ok))
        if not ok: problems.append((name, got, want))
    c = rig.client
    chk("time", await charged(rig, c.fetch_server_time()), 1)
    chk("exchangeInfo fapi", await charged(rig, c.fetch_listing(U)), 1)
    chk("exchangeInfo dapi", await charged(rig, c.fetch_listing(C)), 1)
    chk("bookTicker all fapi", await charged(rig, c.fetch_book_tickers(U)), 5)
    chk("bookTicker all dapi", await charged(rig, c.fetch_book_tickers(C)), 5)
    chk("premiumIndex all fapi", await charged(rig, c.fetch_mark_prices(U)), 10)
    chk("premiumIndex all dapi", await charged(rig, c.fetch_mark_prices(C)), 10)
    chk("tradingSchedule", await charged(rig, c.fetch_trading_schedule()), 5)
    for v, sym in ((U, "BTCUSDT"), (C, "BTCUSD_PERP")):
        for lim in range(-3, 1100):
            rig.clock.advance_ns(61 * 10**9)   # keep the cap out of the way
            got = await charged(rig, c.fetch_depth(v, sym, lim))
            want = ORACLE_DEPTH.get(lim, 0)
            chk(f"depth {v.name} {lim}", got, want)
        for lim in range(-3, 1600):
            rig.clock.advance_ns(61 * 10**9)
            got = await charged(rig, c.fetch_klines(v, sym, "1m", lim, None))
            want = oracle_klines(lim) if 1 <= lim <= 1500 else 0
            chk(f"klines {v.name} {lim}", got, want)
    bad = [x for x in cases if not x[3]]
    print("cases", len(cases), "bad", len(bad))
    for b in bad[:20]: print(b)
    # which requests were sent for the klines weight probes: confirm param names
    ks = [r for r in s.requests if r.path.endswith("/klines")]
    names = set()
    for r in ks:
        for n, _ in r.query: names.add(n)
    print("klines params seen:", sorted(names))
    ds = [r for r in s.requests if r.path.endswith("/depth")]
    names = set()
    for r in ds:
        for n, _ in r.query: names.add(n)
    print("depth params seen:", sorted(names))
    # limits sent for klines equal the requested
    return problems

if __name__ == "__main__":
    p = asyncio.run(main())
    sys.exit(1 if p else 0)
