"""Which MarketRestFault does each HTTP status / exchange code produce, with a JSON error body and
with an HTML body? Scripted transport, ManualClock."""
import asyncio

from tests.unit.binance_market.rest_support import raw_body, scripted_market
from tests.unit.binance_read.scripted import response
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError

HTML = raw_body("html_404_cloudfront.html")
STATUSES = [100, 204, 301, 302, 304, 307, 400, 401, 403, 404, 405, 408, 409, 413, 414, 415, 418, 422, 429, 431,
            451, 500, 501, 502, 503, 504, 511, 520, 521, 522, 524, 530]
CODES = [None, -1000, -1001, -1002, -1003, -1006, -1007, -1008, -1013, -1015, -1021, -1022, -1100, -1102, -1111,
         -1121, -2014, -2015, -4003, -4046, -5028, 0, 200, 1, 2**31]


async def probe(status, body):
    rig = scripted_market()
    rig.scripted.on("/fapi/v1/time", response(body, status=status))
    try:
        await rig.client.fetch_server_time()
        return "OK"
    except MarketRestError as e:
        w = "" if e.retry_after_ns is None else f" wait={e.retry_after_ns // 10**9}s"
        return f"{e.fault.name}{w}"
    except Exception as e:  # noqa: BLE001
        return f"FOREIGN {type(e).__name__}: {e}"


async def main():
    print("status | json {} | html")
    for s in STATUSES:
        a = await probe(s, {})
        b = await probe(s, HTML)
        print(f"{s:4d} | {a:28s} | {b}")
    print("\nexchange code on HTTP 400 / 200 / 500 / 503")
    for c in CODES:
        row = []
        for s in (400, 200, 500, 503):
            row.append(await probe(s, {} if c is None else {"code": c, "msg": "x"}))
        print(f"{str(c):>11s} | " + " | ".join(f"{r:22s}" for r in row))


asyncio.run(main())
