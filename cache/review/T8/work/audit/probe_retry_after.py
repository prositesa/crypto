import asyncio
from tests.unit.binance_market.rest_support import scripted_market
from tests.unit.binance_read.scripted import response
from trader_domain.market_ports import MarketRestError

async def probe(status, headers):
    rig = scripted_market()
    rig.scripted.on("/fapi/v1/time", response({}, status=status, headers=headers))
    try:
        await rig.client.fetch_server_time()
    except MarketRestError as e:
        return f"{e.fault.name} wait={e.retry_after_ns / 1e9:.1f}s"

async def main():
    for status in (429, 418):
        for hdr in ([], [("Retry-After", "0")], [("Retry-After", "1")], [("Retry-After", "999999999")], [("Retry-After", "10000000000")],
                    [("Retry-After", "-5")], [("Retry-After", "abc")], [("Retry-After", "5.5")], [("Retry-After", " 7 ")],
                    [("Retry-After", "٣")], [("Retry-After", "5"), ("Retry-After", "50")], [("retry-after", "9")],
                    [("Retry-After", "Wed, 21 Oct 2026 07:28:00 GMT")]):
            print(status, hdr, "->", await probe(status, hdr))
asyncio.run(main())
