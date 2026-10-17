"""H6 r2: does the market path adopt the live pool size of exchangeInfo.rateLimits (BX-RL-01)?

The captured fapi and dapi bodies are served with REQUEST_WEIGHT lowered from 2400 to 1000; the
market client reads both listings (as the hub's UniverseRefresher does every 300 s); then the pool
size and the lane cap of the shared budget are printed, and 60 depth-1000 snapshots are tried.
"""

import asyncio
import json

from tests.unit.binance_market.rest_support import LATE_NOW_MS, raw_body, scripted_market
from tests.unit.binance_read.scripted import response
from trader.adapters.binance.endpoints import HostKind
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError


def lowered(name: str) -> bytes:
    body = json.loads(raw_body(name))
    for item in body["rateLimits"]:
        if item["rateLimitType"] == "REQUEST_WEIGHT":
            item["limit"] = 1000
    return json.dumps(body).encode("utf-8")


async def main() -> None:
    rig = scripted_market(now_ms=LATE_NOW_MS)
    rig.scripted.on("/fapi/v1/exchangeInfo", response(lowered("exchange_info_fapi.json")))
    rig.scripted.on("/dapi/v1/exchangeInfo", response(lowered("exchange_info_dapi.json")))
    rig.scripted.on("/fapi/v1/depth", response(raw_body("depth_btcusdt_l100.json")))
    for venue in ContractVenue:
        listing = await rig.client.fetch_listing(venue)
        print(venue.value, "records", len(listing.records))
    snap = rig.budgets[HostKind.FUTURES].snapshot()
    print("exchange says REQUEST_WEIGHT 1000; budget limit_per_minute =", snap.limit_per_minute,
          "cap_non_protect =", snap.cap_non_protect)
    admitted = 0
    for _ in range(60):
        try:
            await rig.client.fetch_depth(ContractVenue.USD_M, "BTCUSDT", 1000)
        except MarketRestError as error:
            if error.fault.value == "BUDGET_REFUSED":
                break
        admitted += 1
    print("depth-1000 snapshots admitted in one minute:", admitted, "=", admitted * 20,
          "weight (the exchange's pool would be 1000)")


asyncio.run(main())
