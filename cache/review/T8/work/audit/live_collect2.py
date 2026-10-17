"""LIVE part 2 (7 requests): klines paging with endTime on both hosts, and a Chinese-named symbol."""
import asyncio
import json
import time
from pathlib import Path

from trader.adapters.base.transport import PatternScrubber, TransportKind, create_transport
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.market_client import BinanceMarketClient, ExchangeNow
from trader_domain.candles import earlier_page_end_ms
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError

OUT = Path(r"C:\Users\NSDAA\CRYPTO\.cache\review\T8\live")
U, C = ContractVenue.USD_M, ContractVenue.COIN_M


class Counting:
    def __init__(self, inner):
        self.inner, self.n = inner, 0

    async def send(self, request, deadlines):
        self.n += 1
        if self.n > 8:
            raise RuntimeError("request budget of part 2 used up")
        response = await self.inner.send(request, deadlines)
        print(f"  #{self.n} {request.path} {[(k, v if isinstance(v, str) else '?') for k, v in request.query]} -> {response.status} "
              f"{len(response.body)}B used={dict(response.headers).get('x-mbx-used-weight-1m')}", flush=True)
        if response.status in (418, 429):
            raise RuntimeError(f"HTTP {response.status}: stop")
        await asyncio.sleep(1.1)
        return response

    async def aclose(self):
        await self.inner.aclose()


async def main():
    clock = SystemClock()
    settings = BinanceReadSettings(futures_origin="https://fapi.binance.com", coin_m_origin="https://dapi.binance.com",
                                   sync_clock_on_connect=False)
    inner = create_transport(TransportKind.HTTPX2, settings.transport_settings(), clock, PatternScrubber(secrets=()))
    counting = Counting(inner)
    budgets = default_budgets(settings, clock)
    rc = ReadClient(settings=settings, transport=counting, budgets=budgets, signer=None, on_clock_refused=lambda: None)
    st = {"ms": None, "mono": None}

    def now():
        return ExchangeNow(now_ms=st["ms"] + int((time.monotonic() - st["mono"]) * 1000), uncertainty_ms=250)

    market = BinanceMarketClient(rc, budgets=budgets, clock=clock, exchange_now=now)
    out = {}
    try:
        st["ms"], st["mono"] = await market.fetch_server_time(), time.monotonic()
        # a past bar: two hours ago, aligned to the minute
        end1 = (st["ms"] // 60_000) * 60_000 - 2 * 3_600_000 - 1  # close time of a 1m bar
        for venue, symbol in ((U, "BTCUSDT"), (C, "BTCUSD_PERP")):
            page1 = await market.fetch_klines(venue, symbol, "1m", 499, end1)
            first = page1.bars[0].open_time_ms
            end2 = earlier_page_end_ms(first)
            page2 = await market.fetch_klines(venue, symbol, "1m", 499, end2)
            out[venue.name] = {
                "end1": end1, "p1_bars": len(page1.bars), "p1_first": first, "p1_last_open": page1.bars[-1].open_time_ms,
                "p1_last_close": page1.bars[-1].close_time_ms, "p1_forming_dropped": page1.forming_dropped,
                "end2": end2, "p2_bars": len(page2.bars), "p2_first": page2.bars[0].open_time_ms,
                "p2_last_open": page2.bars[-1].open_time_ms, "p2_last_close": page2.bars[-1].close_time_ms,
                "p2_forming_dropped": page2.forming_dropped,
                "contiguous": page2.bars[-1].close_time_ms + 1 == first,
                "overlap": page2.bars[-1].open_time_ms >= first,
            }
            print(venue.name, json.dumps(out[venue.name]))
        snap = await market.fetch_depth(U, "币安人生USDT", 5)
        out["chinese_depth"] = {"bids": len(snap.bids), "asks": len(snap.asks), "id": snap.last_update_id}
        print("chinese depth", out["chinese_depth"])
        page = await market.fetch_klines(U, "币安人生USDT", "1h", 3, None)
        out["chinese_klines"] = {"bars": len(page.bars), "forming_dropped": page.forming_dropped, "symbol": page.symbol}
        print("chinese klines", out["chinese_klines"])
    except MarketRestError as error:
        print("MarketRestError", error.fault, error.http_status, error.exchange_code, error)
    finally:
        await counting.aclose()
        (OUT / "part2.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
        print("requests:", counting.n)


asyncio.run(main())
