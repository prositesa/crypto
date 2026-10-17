"""LIVE public GETs through the product's own market client (read only, unsigned, <= 40 requests).

Every response is recorded (status, selected headers, raw body saved to .cache/review/T8/live) by a
wrapper around the real transport. Stops at the first 418/429. Run once; analysis is offline.
"""
import asyncio
import json
import sys
import time
from pathlib import Path

from trader.adapters.base.transport import PatternScrubber, TransportKind, create_transport
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.endpoints import BOOK_TICKER, HostKind
from trader.adapters.binance.market_client import BinanceMarketClient, ExchangeNow
from trader.adapters.binance.market_endpoints import COIN_M_BOOK_TICKER, COIN_M_PREMIUM_INDEX, PREMIUM_INDEX
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError

OUT = Path(r"C:\Users\NSDAA\CRYPTO\.cache\review\T8\live")
OUT.mkdir(parents=True, exist_ok=True)
MAX_REQUESTS = 38
U, C = ContractVenue.USD_M, ContractVenue.COIN_M
KEEP_HEADERS = ("date", "content-length", "content-type", "x-mbx-used-weight-1m", "x-mbx-used-weight",
                "x-mbx-order-count-1m", "retry-after", "server", "via", "x-cache", "content-encoding")


class Stop(Exception):
    pass


class Recorder:
    def __init__(self, inner):
        self.inner = inner
        self.log = []
        self.n = 0

    async def send(self, request, deadlines):
        if self.n >= MAX_REQUESTS:
            raise Stop("request budget used up")
        self.n += 1
        t0 = time.time()
        response = await self.inner.send(request, deadlines)
        entry = {
            "n": self.n,
            "t_utc": time.strftime("%H:%M:%S", time.gmtime()),
            "path": request.path,
            "query": [[k, (v if isinstance(v, str) else "?")] for k, v in request.query],
            "origin": request.origin,
            "status": response.status,
            "elapsed_ms": int((time.time() - t0) * 1000),
            "body_bytes": len(response.body),
            "headers": {k.lower(): v for k, v in response.headers if k.lower() in KEEP_HEADERS},
        }
        name = f"{self.n:02d}_{request.path.strip('/').replace('/', '_')}.json"
        (OUT / name).write_bytes(response.body)
        entry["file"] = name
        self.log.append(entry)
        print(json.dumps({k: entry[k] for k in ("n", "t_utc", "path", "query", "status", "elapsed_ms", "body_bytes")}),
              entry["headers"].get("x-mbx-used-weight-1m"), flush=True)
        if response.status in (418, 429):
            raise Stop(f"HTTP {response.status}: stop")
        await asyncio.sleep(1.1)
        return response

    async def aclose(self):
        await self.inner.aclose()


async def main():
    clock = SystemClock()
    settings = BinanceReadSettings(
        futures_origin="https://fapi.binance.com",
        coin_m_origin="https://dapi.binance.com",
        sync_clock_on_connect=False,
    )
    inner = create_transport(TransportKind.HTTPX2, settings.transport_settings(), clock, PatternScrubber(secrets=()))
    rec = Recorder(inner)
    budgets = default_budgets(settings, clock)
    read_client = ReadClient(settings=settings, transport=rec, budgets=budgets, signer=None,
                             on_clock_refused=lambda: None)
    state = {"server_ms": None, "mono": None}

    def exchange_now():
        if state["server_ms"] is None:
            raise RuntimeError("no server time yet")
        elapsed_ms = int((time.monotonic() - state["mono"]) * 1000)
        return ExchangeNow(now_ms=state["server_ms"] + elapsed_ms, uncertainty_ms=250)

    market = BinanceMarketClient(read_client, budgets=budgets, clock=clock, exchange_now=exchange_now)
    summary = []

    def snap(label):
        b = budgets[HostKind.FUTURES].snapshot()
        summary.append({"after": label, "own_in_window": b.own_in_window, "observed_used": b.observed_used,
                        "used_estimate": b.used_estimate, "missing_hdr": b.missing_weight_headers})
        print("   budget:", summary[-1], flush=True)

    async def step(label, coro):
        try:
            result = await coro
        except MarketRestError as error:
            print("   !! MarketRestError", error.fault.name, error.http_status, error.exchange_code, flush=True)
            summary.append({"after": label, "error": error.fault.name})
            return None
        snap(label)
        return result

    try:
        async def time_():
            ms = await market.fetch_server_time()
            state["server_ms"], state["mono"] = ms, time.monotonic()
            return ms
        await step("time", time_())
        await step("exchangeInfo fapi", market.fetch_listing(U))
        await step("exchangeInfo dapi", market.fetch_listing(C))
        await step("time2", time_())
        await step("bookTicker all fapi", market.fetch_book_tickers(U))
        await step("bookTicker all dapi", market.fetch_book_tickers(C))
        await step("time3", time_())
        await step("premiumIndex all fapi", market.fetch_mark_prices(U))
        await step("premiumIndex all dapi", market.fetch_mark_prices(C))
        await step("time4", time_())
        await step("klines fapi BTCUSDT 1m 499", market.fetch_klines(U, "BTCUSDT", "1m", 499, None))
        await step("klines dapi BTCUSD_PERP 1m 499", market.fetch_klines(C, "BTCUSD_PERP", "1m", 499, None))
        await step("depth fapi BTCUSDT 100", market.fetch_depth(U, "BTCUSDT", 100))
        await step("depth dapi BTCUSD_PERP 100", market.fetch_depth(C, "BTCUSD_PERP", 100))
        await step("tradingSchedule", market.fetch_trading_schedule())
        await step("time5", time_())
        # single-symbol shapes (object on fapi, array on dapi), through the same read client
        for label, endpoint, symbol in (
            ("bookTicker single fapi", BOOK_TICKER, "BTCUSDT"),
            ("bookTicker single dapi", COIN_M_BOOK_TICKER, "BTCUSD_PERP"),
            ("premiumIndex single fapi", PREMIUM_INDEX, "BTCUSDT"),
            ("premiumIndex single dapi", COIN_M_PREMIUM_INDEX, "BTCUSD_PERP"),
        ):
            try:
                await read_client.get(endpoint, (("symbol", symbol),))
            except Exception as error:  # noqa: BLE001
                print("   !!", type(error).__name__, error)
            snap(label)
        await step("time6", time_())
        # short history and 1d frames, TradFi and COIN-M
        await step("klines fapi TSLAUSDT 1d 499", market.fetch_klines(U, "TSLAUSDT", "1d", 499, None))
        await step("klines dapi BTCUSD_PERP 4h 499", market.fetch_klines(C, "BTCUSD_PERP", "4h", 499, None))
        await step("depth fapi NAVERUSDT 1000", market.fetch_depth(U, "NAVERUSDT", 1000))
        await step("depth dapi BTCUSD_PERP 1000", market.fetch_depth(C, "BTCUSD_PERP", 1000))
        await step("time7", time_())
    except Stop as stop:
        print("STOPPED:", stop)
    finally:
        await rec.aclose()
        (OUT / "log.json").write_text(json.dumps({"requests": rec.log, "budget": summary}, indent=1), encoding="utf-8")
        print("requests made:", rec.n)
        print("diagnostics:", market.diagnostics())


if __name__ == "__main__":
    asyncio.run(main())
