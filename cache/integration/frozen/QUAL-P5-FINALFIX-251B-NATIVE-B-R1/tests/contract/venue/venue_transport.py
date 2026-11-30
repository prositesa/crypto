"""E6 in-memory native READ seam adapter; write DTOs never cross the GET-only seam."""

from tests.contract.venue.binance_venue import FakeBinance
from tests.contract.venue.faults import WireFaultError
from tests.contract.venue.wire_facts import WireRequest
from trader.adapters.base.transport import Deadlines, HttpRequest, HttpResponse
from trader.adapters.base.transport.faults import (
    FaultClass,
    FaultPhase,
    FaultReason,
    RequestRefusedError,
    TransportClosedError,
    TransportFault,
)
from trader.adapters.base.transport.secret import Secret

ORIGIN = "https://synthetic.invalid"


def _wire(value: str | Secret) -> str:
    if type(value) is str:
        return value
    if type(value) is Secret:
        raw = value.reveal()
        if not raw.startswith("SYNTHETIC_"):
            raise RequestRefusedError("only synthetic secrets belong in this test adapter")
        return raw
    raise RequestRefusedError("native wire text required")


class VenueTransport:
    """Implements native HttpTransport GET without I/O, retries or production write grants."""

    def __init__(self, venue: FakeBinance) -> None:
        self.venue = venue
        self.closed = False

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        if self.closed:
            raise TransportClosedError("synthetic transport closed")
        if type(request) is not HttpRequest or type(deadlines) is not Deadlines:
            raise RequestRefusedError("native request and deadlines required")
        if request.origin != ORIGIN or request.method.value != "GET":
            raise RequestRefusedError("synthetic GET origin only")
        raw = WireRequest(
            "GET",
            request.path,
            tuple((k, _wire(v)) for k, v in request.query),
            tuple((k, _wire(v)) for k, v in request.headers),
        )
        try:
            response = self.venue.handle(raw)
        except WireFaultError as error:
            phase = FaultPhase(error.phase)
            reason = (
                FaultReason.CONNECTION_REFUSED
                if phase is FaultPhase.CONNECT
                else FaultReason.PEER_CLOSED
            )
            raise TransportFault(phase, FaultClass.RESET, reason, "synthetic wire fault") from None
        if (
            request.max_response_bytes is not None
            and len(response.body) > request.max_response_bytes
        ):
            raise TransportFault(
                FaultPhase.READ,
                FaultClass.PROTOCOL,
                FaultReason.RESPONSE_TOO_LARGE,
                "synthetic response cap exceeded",
            )
        return HttpResponse(
            status=response.status,
            reason="Synthetic",
            http_version="HTTP/1.1",
            headers=response.headers,
            body=response.body,
            elapsed_ms=0,
            body_available_mono_ns=self.venue.clock.monotonic_ns(),
        )

    async def aclose(self) -> None:
        self.closed = True
