import asyncio
from tests.unit.binance_market.rest_support import START_UTC_NS, START_MONO_NS, SCRIPTED_FUTURES, SCRIPTED_COIN_M, fixed_exchange_now, settings_for
from tests.unit.binance_read.scripted import ScriptedTransport, response
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.market_client import BinanceMarketClient
from trader_domain.clock import ManualClock
from trader_domain.market_ports import MarketRestError

async def main():
    clock = ManualClock(start_utc_ns=START_UTC_NS, start_monotonic_ns=START_MONO_NS)
    sc = ScriptedTransport(clock)
    settings = settings_for(SCRIPTED_FUTURES, SCRIPTED_COIN_M)
    real = default_budgets(settings, clock)
    other = default_budgets(settings, clock)   # a mis-wired second set
    rc = ReadClient(settings=settings, transport=sc, budgets=real, signer=None, on_clock_refused=lambda: None)
    client = BinanceMarketClient(rc, budgets=other, clock=clock, exchange_now=fixed_exchange_now(1))
    for status, hdr in ((429, []), (429, [("Retry-After", "30")]), (418, [])):
        sc.on("/fapi/v1/time", response({}, status=status, headers=hdr))
        try:
            await client.fetch_server_time()
        except MarketRestError as e:
            print(status, hdr, "->", e.fault.name, "retry_after_ns =", e.retry_after_ns)
        break_ = None
asyncio.run(main())
