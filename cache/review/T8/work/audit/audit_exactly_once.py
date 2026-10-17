"""Property: the shared budget is charged exactly the oracle weight of every request the SERVER saw
(failed ones included), for a random mix of market-client reads and BinanceAdapter reads."""
import asyncio
import gc
import random
import sys

from tests.unit.binance_market.rest_support import loopback_market, raw_body
from tests.unit.binance_read.fake_exchange import Fault, Reply, error_reply
from tests.unit.binance_read.rig import loopback_rig
from trader.adapters.binance import BinanceAdapter
from trader.adapters.binance.endpoints import HostKind
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError
from trader_domain.outcomes import ExchangeReadError

U, C = ContractVenue.USD_M, ContractVenue.COIN_M
SEED = int(sys.argv[1]) if len(sys.argv) > 1 else 7
rnd = random.Random(SEED)
HTML = raw_body("html_404_cloudfront.html")

OK_BODY = {
    "/fapi/v1/time": raw_body("server_time.json"),
    "/fapi/v1/exchangeInfo": raw_body("exchange_info_fapi.json"),
    "/dapi/v1/exchangeInfo": raw_body("exchange_info_dapi.json"),
    "/fapi/v1/depth": raw_body("depth_btcusdt_l100.json"),
    "/dapi/v1/depth": raw_body("depth_btcusd_perp_l5.json"),
    "/fapi/v1/klines": raw_body("klines_btcusdt_1m_last40.json"),
    "/dapi/v1/klines": raw_body("klines_btcusd_perp_1m_l3.json"),
    "/fapi/v1/ticker/bookTicker": raw_body("book_tickers_fapi.json"),
    "/dapi/v1/ticker/bookTicker": raw_body("book_tickers_dapi.json"),
    "/fapi/v1/premiumIndex": raw_body("premium_index_fapi.json"),
    "/dapi/v1/premiumIndex": raw_body("premium_index_dapi.json"),
    "/fapi/v1/tradingSchedule": raw_body("trading_schedule.json"),
}


def oracle(path, query):
    if path.endswith("/time") or path.endswith("/exchangeInfo"):
        return 1
    if path.endswith("/depth"):
        return {5: 2, 10: 2, 20: 2, 50: 2, 100: 5, 500: 10, 1000: 20}[int(query["limit"])]
    if path.endswith("/klines"):
        lim = int(query["limit"])
        return 1 if lim < 100 else 2 if lim < 500 else 5 if lim <= 1000 else 10
    if path.endswith("/ticker/bookTicker"):
        return 2 if "symbol" in query else 5
    if path.endswith("/premiumIndex"):
        return 1 if ("symbol" in query and path.startswith("/fapi")) else 10
    if path.endswith("/tradingSchedule"):
        return 5
    raise AssertionError(path)


def chaotic(path):
    def route(_request):
        r = rnd.random()
        if r < 0.62:
            return Reply(body=OK_BODY[path])
        if r < 0.72:
            return error_reply(500, -1000, "x")
        if r < 0.77:
            return Reply(fault=Fault.RESET)
        if r < 0.85:
            return Reply(status=404, body=HTML)
        if r < 0.93:
            return error_reply(400, -1121, "x")
        return Reply(body=b"[[[not json")
    return route


async def main():
    with loopback_rig() as rig:
        market = loopback_market(rig, now_ms=9_999_999_999_999)
        # a second adapter sharing the same budgets, as the composition root would build it
        adapter = BinanceAdapter(rig.settings(), market.transport, rig.clock, budgets=market.budgets)
        for fake in (rig.futures, rig.coin_m):
            for path in OK_BODY:
                if path.startswith("/fapi") == (fake is rig.futures):
                    fake.route(path, chaotic(path))
        c = market.client
        ops = [
            lambda: c.fetch_server_time(),
            lambda: c.fetch_listing(U), lambda: c.fetch_listing(C),
            lambda: c.fetch_book_tickers(U), lambda: c.fetch_book_tickers(C),
            lambda: c.fetch_mark_prices(U), lambda: c.fetch_mark_prices(C),
            lambda: c.fetch_trading_schedule(),
            lambda: c.fetch_depth(U, "BTCUSDT", rnd.choice([5, 10, 20, 50, 100, 500, 1000])),
            lambda: c.fetch_depth(C, "BTCUSD_PERP", rnd.choice([5, 10, 20, 50, 100])),
            lambda: c.fetch_klines(U, "BTCUSDT", "1m", rnd.choice([2, 99, 100, 499, 500, 1000, 1001, 1500]), None),
            lambda: c.fetch_klines(C, "BTCUSD_PERP", "4h", rnd.choice([3, 499]), 1_791_619_999_999),
            lambda: adapter.exchange_info(),
            lambda: adapter.book_tickers(),
            lambda: adapter.server_time_ms(),
            # local refusals: must send and charge nothing
            lambda: c.fetch_depth(U, "BTCUSDT", 250),
            lambda: c.fetch_klines(U, "BT CUSDT", "1m", 499, None),
        ]
        n_ok = n_fail = 0
        for _ in range(160):
            op = rnd.choice(ops)
            try:
                await op()
                n_ok += 1
            except (MarketRestError, ExchangeReadError):
                n_fail += 1
        seen = [*rig.futures.requests, *rig.coin_m.requests]
        expected = sum(oracle(r.path, r.query) for r in seen)
        actual = market.used()
        # the adapter's exchange_info adopts the pool size; make sure we never hit the cap
        snap = market.budgets[HostKind.FUTURES].snapshot()
        print(f"seed={SEED} ok={n_ok} failed={n_fail} server_saw={len(seen)} oracle_weight={expected} "
              f"budget_own={actual} cap={snap.cap_non_protect} -> {'EQUAL' if expected == actual else 'MISMATCH'}")
        methods = {r.method for r in seen}
        print("methods seen:", methods, "| signed/key headers:", any(r.has_api_key_header for r in seen))
        await market.transport.aclose()
        await adapter.close()
        await market.adapter.close()
        gc.collect()
        return expected == actual


if __name__ == "__main__":
    ok = asyncio.run(main())
    sys.exit(0 if ok else 1)
