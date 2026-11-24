"""A scripted ``HttpTransport`` that can also open an ``HttpSession`` (no socket, no thread).

It extends ``ScriptedTransport`` with the one thing a kept connection changes for a clock probe:
the time to open a connection (DNS, TCP and TLS) passes BEFORE the exchange reads its clock, and
only for the first request of a connection. Every request, session or not, still takes its scripted
uplink and downlink time from the same ``ManualClock``, so the estimator sees exact round trips.

``session_faults`` kills the connection at chosen request numbers (counted over all session
requests of the transport, the warm-up being number 0): the request raises the scripted fault, the
connection is gone, and the next request opens a new one (and pays the set-up again).
"""

from dataclasses import dataclass, field

from tests.unit.binance_read.scripted import ScriptedTransport
from trader.adapters.base.transport import (
    Deadlines,
    HttpRequest,
    HttpResponse,
    HttpSession,
    TransportClosedError,
    TransportFault,
)


@dataclass
class ScriptedSessionTransport(ScriptedTransport):
    """``ScriptedTransport`` plus ``open_session``."""

    setup_ns: int = 0
    """Time to open a connection; it passes before the first request of the connection."""
    session_faults: dict[int, TransportFault] = field(default_factory=dict)
    """Fault to raise at the session request with this number (0 is the first request)."""
    opened_origins: list[str] = field(default_factory=list)
    sessions: list["ScriptedSession"] = field(default_factory=list)
    connections: int = 0
    session_requests: int = 0
    cold_flags: list[bool] = field(default_factory=list)
    """For each session request, in order: True if it had to open a connection."""

    def open_session(self, origin: str) -> HttpSession:
        """A session whose first request opens a connection."""
        self.opened_origins.append(origin)
        session = ScriptedSession(self)
        self.sessions.append(session)
        return session


class ScriptedSession:
    """One session of a ``ScriptedSessionTransport``."""

    def __init__(self, transport: ScriptedSessionTransport) -> None:
        self._transport = transport
        self.connected = False
        self.closed = False

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        """Pay the set-up if there is no connection, then behave like a plain scripted request."""
        transport = self._transport
        if self.closed:
            raise TransportClosedError("the session is closed")
        number = transport.session_requests
        transport.session_requests += 1
        cold = not self.connected
        transport.cold_flags.append(cold)
        if cold:
            transport.connections += 1
            transport.clock.advance_ns(transport.setup_ns)
            self.connected = True
        planned = transport.session_faults.get(number)
        if planned is not None:
            self.connected = False  # a fault ends the connection for good
            transport.requests.append(request)  # it may have reached the exchange
            transport.clock.advance_ns(transport.uplink_ns)  # the attempt took time
            raise planned
        return await transport.send(request, deadlines)

    async def aclose(self) -> None:
        """End the session."""
        self.closed = True
        self.connected = False
