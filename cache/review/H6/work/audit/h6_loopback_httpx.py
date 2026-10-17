"""H6 audit B2: 429/418 over a REAL socket with the PRODUCTION transport (httpx2), loopback only."""

import asyncio
import gc
import sys
import time
from typing import Any

from tests.unit.binance_market.rest_support import raw_body
from tests.unit.binance_read.fake_exchange import Reply, error_reply
from tests.unit.binance_read.rig import loopback_rig
from trader.adapters.base.transport import PatternScrubber, TransportKind, create_transport
from trader.adapters.binance import BinanceAdapter
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.market_client import BinanceMarketClient, ExchangeNow
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError, MarketRestFault

USD, COIN = ContractVenue.USD_M, ContractVenue.COIN_M
FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("ok   " if ok else "FAIL ") + name, detail)
    if not ok:
        FAILS.append(name)


async def attempt(call: Any) -> MarketRestError | None:
    try:
        await call()
    except MarketRestError as error:
        return error
    return None


async def run(kind: TransportKind) -> None:
    print(f"=== transport {kind.value}")
    with loopback_rig() as rig:
        settings = rig.settings()
        transport = create_transport(
            kind,
            settings.transport_settings(allow_plaintext_loopback=True),
            rig.clock,
            PatternScrubber(secrets=()),
        )
        budgets = default_budgets(settings, rig.clock)
        client = BinanceMarketClient(
            ReadClient(
                settings=settings, transport=transport, budgets=budgets, signer=None,
                on_clock_refused=lambda: None,
            ),
            budgets=budgets,
            clock=rig.clock,
            exchange_now=lambda: ExchangeNow(now_ms=2_000_000_000_000, uncertainty_ms=147),
        )
        adapter = BinanceAdapter(settings, transport, rig.clock, budgets=budgets)
        try:
            rig.coin_m.respond("/dapi/v1/ticker/bookTicker", __import__("json").loads(raw_body("book_tickers_dapi.json")))
            rig.futures.respond("/fapi/v1/time", {"serverTime": 1_791_619_348_938})
            # --- 418 with Retry-After 3 on fapi ----------------------------------------------
            rig.futures.fail(
                "/fapi/v1/premiumIndex",
                error_reply(418, -1003, "SYNTHETIC", headers=(("Retry-After", "3"),)),
            )
            started = time.monotonic()
            err = await attempt(lambda: client.fetch_mark_prices(USD))
            check("418 -> BANNED", err is not None and err.fault is MarketRestFault.BANNED, f"{err and err.fault}")
            check("418 -> wait ~3 s", err is not None and 2 * NS_PER_S < (err.retry_after_ns or 0) <= 3 * NS_PER_S, f"{err and err.retry_after_ns}")
            seen_coin = len(rig.coin_m.requests)
            err2 = await attempt(lambda: client.fetch_book_tickers(COIN))
            check("418 -> dapi refused locally", err2 is not None and err2.fault is MarketRestFault.BANNED and len(rig.coin_m.requests) == seen_coin)
            await asyncio.sleep(max(0.0, 3.2 - (time.monotonic() - started)))
            err3 = await attempt(lambda: client.fetch_book_tickers(COIN))
            check("after the ban the next read goes out and is served", err3 is None and len(rig.coin_m.requests) == seen_coin + 1)
            # --- 429 with Retry-After 2 on dapi ------------------------------------------------
            rig.coin_m.fail(
                "/dapi/v1/ticker/bookTicker",
                error_reply(429, -1003, "SYNTHETIC", headers=(("Retry-After", "2"),)),
            )
            started = time.monotonic()
            err = await attempt(lambda: client.fetch_book_tickers(COIN))
            check("429 -> THROTTLED", err is not None and err.fault is MarketRestFault.THROTTLED, f"{err and err.fault}")
            seen_fut = len(rig.futures.requests)
            err2 = await attempt(lambda: client.fetch_server_time())
            check("429 -> fapi refused locally", err2 is not None and err2.fault is MarketRestFault.THROTTLED and len(rig.futures.requests) == seen_fut)
            await asyncio.sleep(max(0.0, 2.2 - (time.monotonic() - started)))
            err3 = await attempt(lambda: client.fetch_server_time())
            check("after the throttle the time read goes out", err3 is None and len(rig.futures.requests) == seen_fut + 1)
            # --- 429 without Retry-After -> default 60 s (just look at the wait) -----------------
            rig.futures.fail("/fapi/v1/premiumIndex", error_reply(429, -1003, "SYNTHETIC"))
            err = await attempt(lambda: client.fetch_mark_prices(USD))
            check("429 without Retry-After names 60 s", err is not None and 59 * NS_PER_S < (err.retry_after_ns or 0) <= 60 * NS_PER_S, f"{err and err.retry_after_ns}")
        finally:
            await adapter.close()
            await transport.aclose()
            gc.collect()


async def main() -> None:
    for kind in (TransportKind.HTTPX2, TransportKind.STDLIB):
        await run(kind)
    sys.exit(1 if FAILS else 0)


asyncio.run(main())
