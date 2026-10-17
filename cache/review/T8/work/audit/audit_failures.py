"""Failure matrix on the loopback fake hosts: requests the server saw per call, weight charged
(shared pool), fault reported, wait reported, follow-up behaviour."""
import asyncio
import gc

from tests.unit.binance_market.rest_support import loopback_market, raw_body
from tests.unit.binance_read.fake_exchange import Fault, Reply, error_reply
from tests.unit.binance_read.rig import loopback_rig
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError

U, C = ContractVenue.USD_M, ContractVenue.COIN_M
HTML = raw_body("html_404_cloudfront.html")


async def one(market, label, call, expect_charge):
    before = market.used()
    n_before = len(market.futures.requests) + len(market.coin_m.requests)
    try:
        await call()
        result = "OK"
    except MarketRestError as e:
        w = None if e.retry_after_ns is None else round(e.retry_after_ns / 1e9, 2)
        result = f"{e.fault.name} http={e.http_status} code={e.exchange_code} wait_s={w}"
    except Exception as e:  # anything else is a finding
        result = f"!!! FOREIGN {type(e).__name__}: {e}"
    sent = len(market.futures.requests) + len(market.coin_m.requests) - n_before
    charged = market.used() - before
    flag = "" if (charged == expect_charge) else f"   <-- charge {charged} != expected {expect_charge}"
    if sent > 1:
        flag += "   <-- RETRIED"
    print(f"{label:62s} sent={sent} charged={charged:3d} {result}{flag}")


def scenario_runner(body):
    async def main():
        with loopback_rig() as rig:
            market = loopback_market(rig, now_ms=9_999_999_999_999)
            try:
                await body(market)
            finally:
                await market.transport.aclose()
                await market.adapter.close()
                gc.collect()

    asyncio.run(main())


def mk(status, headers=(), code=-1003, body=None):
    if body is not None:
        return Reply(status=status, body=body, headers=tuple(headers))
    return error_reply(status, code, "x", headers=tuple(headers))


CASES = [
    ("429 + Retry-After 5  (bookTicker fapi)", "f", "/fapi/v1/ticker/bookTicker", mk(429, [("Retry-After", "5")]), lambda m: m.client.fetch_book_tickers(U), 5),
    ("429 no Retry-After  (premiumIndex dapi)", "c", "/dapi/v1/premiumIndex", mk(429), lambda m: m.client.fetch_mark_prices(C), 10),
    ("418 + Retry-After 300 (depth 1000 fapi)", "f", "/fapi/v1/depth", mk(418, [("Retry-After", "300")]), lambda m: m.client.fetch_depth(U, "BTCUSDT", 1000), 20),
    ("418 no Retry-After (klines 499 dapi)", "c", "/dapi/v1/klines", mk(418), lambda m: m.client.fetch_klines(C, "BTCUSD_PERP", "1m", 499, None), 2),
    ("403 WAF (exchangeInfo dapi)", "c", "/dapi/v1/exchangeInfo", mk(403, code=0), lambda m: m.client.fetch_listing(C), 1),
    ("500 (tradingSchedule)", "f", "/fapi/v1/tradingSchedule", mk(500, code=-1000), lambda m: m.client.fetch_trading_schedule(), 5),
    ("502 html body (exchangeInfo fapi)", "f", "/fapi/v1/exchangeInfo", mk(502, body=HTML), lambda m: m.client.fetch_listing(U), 1),
    ("503 text body (time)", "f", "/fapi/v1/time", mk(503, body=b"Service Unavailable."), lambda m: m.client.fetch_server_time(), 1),
    ("503 + Retry-After 30 (time)", "f", "/fapi/v1/time", mk(503, [("Retry-After", "30")], body=b"{}"), lambda m: m.client.fetch_server_time(), 1),
    ("504 (depth 100 dapi)", "c", "/dapi/v1/depth", mk(504, code=-1000), lambda m: m.client.fetch_depth(C, "BTCUSD_PERP", 100), 5),
    ("200 with error body -1121 (depth)", "f", "/fapi/v1/depth", mk(200, code=-1121), lambda m: m.client.fetch_depth(U, "BTCUSDT", 5), 2),
    ("200 with error body -1003 (bookTicker dapi)", "c", "/dapi/v1/ticker/bookTicker", mk(200, code=-1003), lambda m: m.client.fetch_book_tickers(C), 5),
    ("400 -1121 (klines fapi)", "f", "/fapi/v1/klines", mk(400, code=-1121), lambda m: m.client.fetch_klines(U, "NOPEUSDT", "1m", 499, None), 2),
    ("404 HTML (tradingSchedule)", "f", "/fapi/v1/tradingSchedule", mk(404, body=HTML), lambda m: m.client.fetch_trading_schedule(), 5),
    ("200 HTML (premiumIndex fapi)", "f", "/fapi/v1/premiumIndex", mk(200, body=HTML), lambda m: m.client.fetch_mark_prices(U), 10),
    ("RESET (bookTicker fapi)", "f", "/fapi/v1/ticker/bookTicker", Reply(fault=Fault.RESET), lambda m: m.client.fetch_book_tickers(U), 5),
    ("CLOSE no answer (bookTicker dapi)", "c", "/dapi/v1/ticker/bookTicker", Reply(fault=Fault.CLOSE), lambda m: m.client.fetch_book_tickers(C), 5),
    ("SILENCE -> read timeout (time)", "f", "/fapi/v1/time", Reply(fault=Fault.SILENCE), lambda m: m.client.fetch_server_time(), 1),
    ("TRUNCATE (depth dapi)", "c", "/dapi/v1/depth", Reply(body=b"[", fault=Fault.TRUNCATE), lambda m: m.client.fetch_depth(C, "BTCUSD_PERP", 5), 2),
    ("body above the TIME cap (time 5 KiB)", "f", "/fapi/v1/time", Reply(body=b'{"serverTime":1,"pad":"' + b"x" * 5000 + b'"}'), lambda m: m.client.fetch_server_time(), 1),
]

if __name__ == "__main__":
    for label, host, path, reply, call, charge in CASES:

        async def body(market, label=label, host=host, path=path, reply=reply, call=call, charge=charge):
            fake = market.futures if host == "f" else market.coin_m
            fake.fail(path, reply)
            await one(market, label, lambda: call(market), charge)
            n = len(market.futures.requests) + len(market.coin_m.requests)
            market.futures.respond("/fapi/v1/time", {"serverTime": 1_791_619_348_938})
            try:
                await market.client.fetch_server_time()
                follow = "time OK"
            except MarketRestError as e:
                w = None if e.retry_after_ns is None else round(e.retry_after_ns / 1e9, 1)
                follow = f"time {e.fault.name} wait_s={w}"
            sent_after = len(market.futures.requests) + len(market.coin_m.requests) - n
            print(f"      follow-up on fapi time: {follow}, sent={sent_after}")

        scenario_runner(body)
