"""Actual bounded loopback HTTP/TLS observations, using retained harness/CA generators."""

import asyncio
import http.client
import json
import ssl
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from tests.contract.transport.tls_material import loopback_names, make_ca, make_server_certificate
from tests.contract.venue.faults import Fault, FaultKind
from tests.contract.venue.fixtures import order_request, request, world
from tests.contract.venue.suite import placed
from tests.contract.venue.venue_server import VenueServer
from tests.contract.venue.wire_facts import encoded
from trader.adapters.base.transport import (
    Deadlines,
    HttpRequest,
    PatternScrubber,
    TransportKind,
    TransportSettings,
    create_transport,
)
from trader_domain.clock import SystemClock


@pytest.mark.parametrize("secure", [False, True])
@pytest.mark.parametrize("kind", [TransportKind.STDLIB, TransportKind.HTTPX2])
def test_real_get_transports_observe_same_wire_truth(
    tmp_path: Path, secure: bool, kind: TransportKind
) -> None:
    venue, _ = world()
    identity = placed(venue, order_request())
    ca = make_ca(tmp_path, "e6-read")
    material = make_server_certificate(tmp_path, "e6-read", ca, loopback_names())
    with VenueServer(venue, tls=material.server_context() if secure else None) as server:

        async def scenario() -> None:
            settings = TransportSettings(
                allowed_origins=frozenset({server.origin}),
                max_response_bytes=65536,
                max_concurrent_requests=1,
                trust_anchor_file=material.ca_file if secure else None,
                allow_plaintext_loopback=True,
            )
            transport = create_transport(kind, settings, SystemClock(), PatternScrubber())
            try:
                response = await transport.send(
                    HttpRequest(
                        origin=server.origin,
                        path="/fapi/v1/order",
                        query=(("symbol", "BTCUSDT"), ("orderId", str(identity))),
                    ),
                    Deadlines(connect_ms=5000, write_ms=2000, read_ms=2000, total_ms=10000),
                )
                assert response.status == 200
                assert json.loads(response.body)["executedQty"] == "0.00000000"
                assert not venue.log[-1].executed
            finally:
                await transport.aclose()

        asyncio.run(scenario())
    assert [row.method for row in server.server.requests] == ["GET"]


def test_raw_loopback_write_and_unknown_response_never_resend(tmp_path: Path) -> None:
    venue, _ = world()
    venue.faults.append(Fault(FaultKind.HTTP_503_UNKNOWN))
    material = make_server_certificate(
        tmp_path, "e6-write", make_ca(tmp_path, "e6-write"), loopback_names()
    )
    with VenueServer(venue, tls=material.server_context()) as server:
        parsed = urlsplit(server.origin)
        client = http.client.HTTPSConnection(
            "127.0.0.1",
            parsed.port,
            timeout=3,
            context=ssl.create_default_context(cafile=str(material.ca_file)),
        )
        raw = order_request()
        try:
            client.request(raw.method, raw.path + "?" + encoded(raw.params), body=None)
            response = client.getresponse()
            assert response.status == 503
            assert b"Unknown error" in response.read(65536)
        finally:
            client.close()
    assert len(venue.orders) == 1
    assert len(venue.log) == 1
    assert venue.log[0].executed
    assert len(server.server.requests) == 1


def test_query_only_bridge_refuses_nonempty_body_before_truth() -> None:
    venue, _ = world()
    with VenueServer(venue) as server:
        parsed = urlsplit(server.origin)
        client = http.client.HTTPConnection("127.0.0.1", parsed.port, timeout=3)
        try:
            raw = request("POST", "order", dict(order_request().params))
            client.request("POST", raw.path, body=b"payload")
            response = client.getresponse()
            assert response.status == 400
            response.read(65536)
        finally:
            client.close()
    assert not venue.log
    assert not venue.orders
