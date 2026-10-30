"""Review-only probe: bytes per allOrders row of FakeBinance, against sbox's 32 KiB body cap."""

import json
from urllib.parse import parse_qsl

from tests.contract.venue.fixtures import order_request, world
from tests.contract.venue.wire_facts import WireRequest
from trader_safebox.gate.server import RESPONSE_BODY_CAP_BYTES

venue, clock = world()
for n in range(5):
    assert venue.handle(order_request(client_id=f"fixture-order-{n}")).status == 200
reply = venue.handle(WireRequest("GET", "/fapi/v1/openOrders", tuple(parse_qsl("symbol=BTCUSDT"))))
rows = json.loads(reply.body)
per_row = len(reply.body) / max(1, len(rows))
print("rows", len(rows), "bytes", len(reply.body), "per_row", round(per_row))
print("cap", RESPONSE_BODY_CAP_BYTES, "rows_that_fit", int(RESPONSE_BODY_CAP_BYTES // per_row))
