"""An in-memory ``HttpTransport`` for the deterministic tests (no socket, no thread, no network).

It stands where the seam stands (AR-D-06): a request and deadlines in, an ``HttpResponse`` or a
``TransportFault`` out. It advances a ``ManualClock`` by a scripted uplink and downlink time, so
the clock-offset estimator sees exact round trips, and it can read the exchange time off the same
clock, so that a test can say how far the host clock is from the exchange.

The responses are whatever the test scripts; fixtures are SYNTHETIC (``fixtures.py``).
"""

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from tests.unit.binance_read import fixtures
from trader.adapters.base.transport import (
    Deadlines,
    FaultClass,
    FaultPhase,
    FaultReason,
    HttpRequest,
    HttpResponse,
    Secret,
    TransportFault,
)
from trader_domain.clock import NS_PER_MS, ManualClock

Handler = Callable[[HttpRequest], "HttpResponse | TransportFault"]


def response(
    payload: object | bytes,
    status: int = 200,
    headers: Sequence[tuple[str, str]] = (),
) -> HttpResponse:
    """An ``HttpResponse`` with a JSON (or raw) body."""
    body = payload if isinstance(payload, bytes) else fixtures.encode(payload)
    return HttpResponse(
        status=status,
        reason="SYNTHETIC",
        http_version="HTTP/1.1",
        headers=tuple(headers),
        body=body,
        elapsed_ms=0,
    )


def fault(phase: FaultPhase, reason: FaultReason = FaultReason.UNEXPECTED_ERROR) -> TransportFault:
    """A transport fault of ``phase``; the class follows the reason's usual class."""
    fault_class = {
        FaultReason.DEADLINE_EXPIRED: FaultClass.TIMEOUT,
        FaultReason.MALFORMED_RESPONSE: FaultClass.PROTOCOL,
        FaultReason.TLS_HANDSHAKE_FAILED: FaultClass.TLS,
    }.get(reason, FaultClass.RESET)
    return TransportFault(phase, fault_class, reason, "SYNTHETIC fault")


def query_of(request: HttpRequest) -> dict[str, str]:
    """The query of a request with every value revealed (tests only)."""
    return {
        name: value.reveal() if isinstance(value, Secret) else value
        for name, value in request.query
    }


def header_names(request: HttpRequest) -> set[str]:
    """Lower-case names of the headers of a request."""
    return {name.lower() for name, _ in request.headers}


@dataclass
class ScriptedTransport:
    """Answers requests by path from a table. Records every request it was given."""

    clock: ManualClock
    uplink_ns: int = 0
    downlink_ns: int = 0
    server_offset_ns: int = 0
    latency_script: list[tuple[int, int]] = field(default_factory=list)
    """(uplink_ns, downlink_ns) for the next requests, consumed in order, then the defaults."""
    handlers: dict[str, Handler] = field(default_factory=dict)
    requests: list[HttpRequest] = field(default_factory=list)
    sent_at_utc_ns: list[int] = field(default_factory=list)
    """The host UTC reading at the moment each request was handed to the transport."""
    deadlines_seen: list[Deadlines] = field(default_factory=list)
    closed: bool = False
    hold: asyncio.Event | None = None
    """When set, ``send`` waits for it after recording the request (to cancel one in flight)."""
    arrived: asyncio.Event = field(default_factory=asyncio.Event)
    """Set when the first request has been handed to the transport."""

    def on(self, path: str, handler: Handler | HttpResponse | TransportFault) -> None:
        """Script ``path``: a fixed response, a fault, or a function of the request."""
        if callable(handler):
            self.handlers[path] = handler
        else:
            self.handlers[path] = lambda _request: handler

    def respond_time(self) -> None:
        """Script ``/fapi/v1/time`` from the clock: the exchange reads it after the uplink."""

        def answer(_request: HttpRequest) -> HttpResponse:
            exchange_ns = self.clock.now_utc_ns() + self.server_offset_ns
            return response(fixtures.time_body(exchange_ns // NS_PER_MS))

        self.handlers["/fapi/v1/time"] = answer

    def paths(self) -> list[str]:
        """The paths requested so far, in order."""
        return [request.path for request in self.requests]

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        """Record the request, advance the clock by the uplink, answer, advance by the downlink."""
        self.requests.append(request)
        self.arrived.set()
        self.sent_at_utc_ns.append(self.clock.now_utc_ns())
        self.deadlines_seen.append(deadlines)
        uplink_ns, downlink_ns = (
            self.latency_script.pop(0)
            if self.latency_script
            else (self.uplink_ns, self.downlink_ns)
        )
        if self.hold is not None:
            await self.hold.wait()
        self.clock.advance_ns(uplink_ns)
        handler = self.handlers.get(request.path)
        if handler is None:
            raise AssertionError(f"no script for {request.path}")
        outcome = handler(request)
        self.clock.advance_ns(downlink_ns)
        if isinstance(outcome, TransportFault):
            raise outcome
        return outcome

    async def aclose(self) -> None:
        """Mark the transport closed."""
        self.closed = True
