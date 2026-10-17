import asyncio
from tests.unit.binance_market.rest_support import LATE_NOW_MS, scripted_market
from tests.unit.binance_read.scripted import response
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError
U = ContractVenue.USD_M

async def main():
    for n in (10, 20, 60, 64):
        for ch in ("龙", "A"):
            sym = ch * n
            rig = scripted_market(now_ms=LATE_NOW_MS)
            rig.scripted.on("/fapi/v1/depth", response({}))
            rig.scripted.on("/fapi/v1/klines", response([]))
            for name, call in (("depth", lambda: rig.client.fetch_depth(U, sym, 5)), ("klines", lambda: rig.client.fetch_klines(U, sym, "1m", 499, None))):
                try:
                    await call(); r = "OK"
                except MarketRestError as e:
                    r = f"{e.fault.name}"
                except Exception as e:
                    r = f"FOREIGN {type(e).__name__}: {str(e)[:100]}"
                print(f"{name:7s} symbol={ch}x{n:<3d} -> {r:50s} sent={len(rig.scripted.requests)} charged={rig.used()}")
asyncio.run(main())
