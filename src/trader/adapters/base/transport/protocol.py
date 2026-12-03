"""The HttpTransport protocol: the only way the exchange adapter reaches HTTP (AR-D-06).

"A request plus deadlines in, a response or a fault out."

* A response is ANY complete HTTP response, including 3XX, 4XX, 418, 429 and 5XX. The seam does
  not interpret a status: the adapter classifies it (BX-ERR-01..06).
* A fault is a ``TransportFault``: no complete response arrived. It names the phase reached
  (CONNECT, WRITE, READ) and a class (TIMEOUT, RESET, PROTOCOL, TLS). EX-41 turns phase into an
  outcome: CONNECT is NOT_SENT, WRITE and READ on a state-changing call are INDETERMINATE.
* ``RequestRefusedError`` means the seam refused the request before any I/O; nothing was sent.
* The seam NEVER retries, never follows a redirect, never sleeps and, for ``send``, never reuses a
  connection. Whether and when to try again is the decision of the caller (EX-40, BX-CFG-07).
* Cancelling the awaiting task cancels the request: the connection is closed and no request byte
  is written afterwards.

The one way to reuse a connection is an ``HttpSession`` (``SessionTransport.open_session``), which
a caller asks for by name. It exists because a request on a fresh connection takes the DNS, TCP and
TLS set-up inside its round trip, and a clock probe must measure the request alone (BX-DC-10): from
the user's PC the set-up added about 45 ms to a 291 ms round trip. A session is deliberately small:

* one origin, fixed when it is opened, from the allow-list of ``TransportSettings``;
* GET only (the seam has no other method) and one request at a time;
* the connection is made by the first request, not by ``open_session``, so the caller decides which
  request pays for it (a throw-away warm-up);
* every request keeps its own deadlines and its own phase: a request on an already open connection
  has no CONNECT phase, so any fault of it is WRITE or READ and "request may have been sent";
* NO RETRY, NO REPAIR INSIDE A REQUEST: a fault, a timeout, a cancellation, a response that asks for
  the connection to be closed, or a connection the peer has closed ends that connection for good.
  The next ``send`` opens a new one and answers on it. A connection that saw a fault is never
  used again, so a late answer to an earlier request can never be read as the answer to a later
  one (for a clock probe that would be an unsound sample);
* no cookie and no other state is kept from one request to the next.

A session is for reads only and for the clock probes in practice. Nothing that changes state may use
one: EX-41 depends on a CONNECT fault meaning "nothing was sent", which a reused connection cannot
promise.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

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


class HttpSession(Protocol):
    """Sequential GETs to one origin over a kept-alive connection. See the module docstring."""

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        """Send ``request`` on the session's connection (opening one if there is none).

        Same contract as ``HttpTransport.send`` plus: the request must name the session's origin,
        and a second request while one is in flight is refused.

        Raises:
            RequestRefusedError: a local rule refused the request (another origin, a request
                already in flight, the allow-list); nothing was sent.
            TransportClosedError: the session or its transport was closed.
            TransportFault: no complete response arrived. The connection is gone; the next call
                opens a new one.
        """
        ...

    async def aclose(self) -> None:
        """Abort the request in flight, close the connection. Idempotent."""
        ...


@runtime_checkable
class SessionTransport(Protocol):
    """A transport that can open an ``HttpSession``. Both real implementations do."""

    def open_session(self, origin: str) -> HttpSession:
        """A session to ``origin``. No I/O happens here; the first request connects.

        Raises:
            RequestRefusedError: ``origin`` is not in the allowed origins, or is plaintext HTTP to
                anything but loopback in a test.
            TransportClosedError: the transport was closed.
        """
        ...


class HttpAttemptObserver(Protocol):
    """Append-only metadata/lifetime observer; no request, response or permission is exposed.

    Lifecycle callbacks delimit an actual send, including its existing retirement. They are
    synchronous and bounded. None of their return values controls the original wire operation.
    """

    def attempt_started(self) -> None: ...
    def observe_attempt(self, *, method: str, path: str, policy_allowed: bool | None) -> None: ...
    def attempt_finished(self) -> None: ...


@dataclass(frozen=True, slots=True)
class HttpObservationError:
    """Narrow diagnostic DATA: no exception object, args, context or traceback."""

    exception_type: str
    event: str


class HttpAttemptObservation:
    """One installed metadata observation, with a retained visible observer failure."""

    def __init__(self, observer: HttpAttemptObserver) -> None:
        self._observer = observer
        self._error: HttpObservationError | None = None
        self._closed = False

    @property
    def error(self) -> HttpObservationError | None:
        return self._error

    @property
    def closed(self) -> bool:
        return self._closed

    def close(self) -> None:
        """Retire only this observation; never close the physical transport."""
        self._closed = True

    def mark_incomplete_start(self) -> None:
        """Retain the missing metadata of sends already active at installation."""
        if self._error is None:
            self._error = HttpObservationError(
                "IncompleteTraceError", "ATTACHED_DURING_ACTIVE_ATTEMPT"
            )

    def _call(self, event: str, call: Callable[[], None]) -> None:
        try:
            call()
        except Exception as error:  # noqa: BLE001 -- DATA failure cannot replace a wire outcome.
            if self._error is None:
                self._error = HttpObservationError(type(error).__name__, event)

    @contextmanager
    def attempt(self, method: str, path: str) -> Iterator["_AttemptPolicy"]:
        self._call("ATTEMPT_STARTED", self._observer.attempt_started)
        policy = _AttemptPolicy(self, method, path)
        try:
            yield policy
        finally:
            if not policy.recorded:
                policy.policy(allowed=None)
            self._call("ATTEMPT_FINISHED", self._observer.attempt_finished)


class _AttemptPolicy:
    def __init__(self, owner: HttpAttemptObservation, method: str, path: str) -> None:
        self._owner, self._method, self._path = owner, method, path
        self.recorded = False

    def policy(self, *, allowed: bool | None) -> None:
        self.recorded = True
        self._owner._call(  # noqa: SLF001 -- Same-module metadata delivery, no wire authority.
            "POLICY_VERDICT",
            lambda: self._owner._observer.observe_attempt(  # noqa: SLF001
                method=self._method, path=self._path, policy_allowed=allowed
            ),
        )
