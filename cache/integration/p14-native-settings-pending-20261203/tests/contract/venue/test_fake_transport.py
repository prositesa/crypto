"""Native READ seam witnesses; production write/private enums remain unchanged."""

import asyncio
import json

import pytest

from tests.contract.venue.faults import Fault, FaultKind
from tests.contract.venue.fixtures import order_request, world
from tests.contract.venue.suite import placed
from tests.contract.venue.venue_transport import ORIGIN, VenueTransport
from trader.adapters.base.transport import Deadlines, HttpRequest
from trader.adapters.base.transport.faults import (
    FaultPhase,
    RequestRefusedError,
    TransportClosedError,
    TransportFault,
)

BUDGET = Deadlines(connect_ms=1000, write_ms=1000, read_ms=1000, total_ms=3000)


def test_native_get_observes_independent_order_truth() -> None:
    async def scenario() -> None:
        venue, _ = world()
        identity = placed(venue, order_request())
        transport = VenueTransport(venue)
        response = await transport.send(
            HttpRequest(
                origin=ORIGIN,
                path="/fapi/v1/order",
                query=(("symbol", "BTCUSDT"), ("orderId", str(identity))),
            ),
            BUDGET,
        )
        assert response.status == 200
        assert json.loads(response.body)["status"] == "NEW"
        assert response.body_available_mono_ns == 0
        assert not venue.log[-1].executed
        await transport.aclose()
        with pytest.raises(TransportClosedError):
            await transport.send(HttpRequest(origin=ORIGIN, path="/fapi/v1/time"), BUDGET)

    asyncio.run(scenario())


def test_non_synthetic_origin_refused_before_model_observation() -> None:
    async def scenario() -> None:
        venue, _ = world()
        with pytest.raises(RequestRefusedError):
            await VenueTransport(venue).send(
                HttpRequest(origin="https://fapi.binance.com", path="/fapi/v1/time"), BUDGET
            )
        assert not venue.log

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("kind", "phase"),
    [(FaultKind.CONNECT_FAIL, FaultPhase.CONNECT), (FaultKind.DROP_RESPONSE, FaultPhase.READ)],
)
def test_native_fault_phase_preserves_send_uncertainty(kind: FaultKind, phase: FaultPhase) -> None:
    async def scenario() -> None:
        venue, _ = world()
        venue.faults.append(Fault(kind))
        with pytest.raises(TransportFault) as found:
            await VenueTransport(venue).send(
                HttpRequest(origin=ORIGIN, path="/fapi/v1/time"), BUDGET
            )
        assert found.value.phase is phase
        assert found.value.request_may_have_been_sent is (phase is not FaultPhase.CONNECT)
        assert not venue.log[-1].executed

    asyncio.run(scenario())


def test_response_cap_is_a_read_fault() -> None:
    async def scenario() -> None:
        venue, _ = world()
        with pytest.raises(TransportFault) as found:
            await VenueTransport(venue).send(
                HttpRequest(origin=ORIGIN, path="/fapi/v1/exchangeInfo", max_response_bytes=1),
                BUDGET,
            )
        assert found.value.phase is FaultPhase.READ

    asyncio.run(scenario())
