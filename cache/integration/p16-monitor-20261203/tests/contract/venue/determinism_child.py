"""Bounded deterministic E6 scenario, executed under three explicit Python hash seeds.

mv-design MV11 adds the FakeBybit and FakeOKX scenarios beside FakeBinance's.
"""

import hashlib
import sys
from dataclasses import asdict

from tests.contract.venue import bybit_venue, okx_venue
from tests.contract.venue.faults import Fault, FaultKind
from tests.contract.venue.fixtures import algo_request, order_request, request, world
from tests.contract.venue.suite import placed
from tests.contract.venue.wire_facts import json_bytes


def trace_bytes() -> bytes:
    venue, clock = world()
    identity = placed(venue, order_request(client_id="det-entry"))
    clock.advance_ns(10_000_000)
    venue.fill(identity, "0.005", "59000", commission="0.1", commission_asset="USDT")
    venue.faults.append(Fault(FaultKind.QUERY_LAG))
    stale = venue.handle(
        request("GET", "order", {"symbol": "BTCUSDT", "orderId": str(identity)})
    ).json()
    clock.advance_ns(10_000_000)
    venue.fill(identity, "0.005", "60000", commission="0.2", commission_asset="BNB")
    venue.handle(algo_request(client_id="det-stop"))
    venue.trigger("fapi", "BTCUSDT", mark="58000", contract="58000")
    return json_bytes(
        {
            "events": venue.events,
            "log": [asdict(row) for row in venue.log],
            "orders": [row.body() for _, row in sorted(venue.orders.items())],
            "algos": [row.body() for _, row in sorted(venue.algos.items())],
            "stale": stale,
            "fills": venue.fills,
            "positions": [
                [segment, symbol, str(qty)]
                for (segment, symbol), qty in sorted(venue.positions.items())
            ],
        }
    )


def venue_traces() -> bytes:
    """FakeBinance (E6), FakeBybit and FakeOKX (MV11): one trace of all three."""
    return json_bytes(
        {
            "binance": trace_bytes().decode("utf-8"),
            "bybit": bybit_venue.determinism_trace().decode("utf-8"),
            "okx": okx_venue.determinism_trace().decode("utf-8"),
        }
    )


def main() -> None:
    trace = venue_traces()
    sys.stdout.buffer.write(
        json_bytes(
            {
                "sha256": hashlib.sha256(trace).hexdigest(),
                "trace": trace.decode("utf-8"),
                "hash_probe": hash("SYNTHETIC_E6_HASH_SEED_PROBE"),
            }
        )
        + b"\n"
    )


if __name__ == "__main__":
    main()
