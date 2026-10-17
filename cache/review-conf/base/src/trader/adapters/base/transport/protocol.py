"""The HttpTransport protocol: the only way the exchange adapter reaches HTTP (AR-D-06).

"A request plus deadlines in, a response or a fault out."

* A response is ANY complete HTTP response, including 3XX, 4XX, 418, 429 and 5XX. The seam does
  not interpret a status: the adapter classifies it (BX-ERR-01..06).
* A fault is a ``TransportFault``: no complete response arrived. It names the phase reached
  (CONNECT, WRITE, READ) and a class (TIMEOUT, RESET, PROTOCOL, TLS). EX-41 turns phase into an
  outcome: CONNECT is NOT_SENT, WRITE and READ on a state-changing call are INDETERMINATE.
* ``RequestRefusedError`` means the seam refused the request before any I/O; nothing was sent.
* The seam NEVER retries, never follows a redirect, never reuses a connection and never sleeps.
  Whether and when to try again is the decision of the caller (EX-40, BX-CFG-07).
* Cancelling the awaiting task cancels the request: the connection is closed and no request byte
  is written afterwards.
"""

from typing import Protocol

from trader.adapters.base.transport.model import Deadlines, HttpRequest, HttpResponse


class HttpTransport(Protocol):
    """The seam. Implemented by ``Httpx2Transport`` and ``StdlibHttpTransport``."""

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        """Send ``request`` once and return the response.

        Raises:
            RequestRefusedError: a local rule refused the request; nothing was sent.
            TransportClosedError: the transport was closed.
            TransportFault: no complete response arrived (phase and class say how far it got).
        """
        ...

    async def aclose(self) -> None:
        """Abort every request in flight and release the resources. Idempotent."""
        ...
