"""What the seam reports when no complete response arrived (ARCHITECTURE.md AR-D-06).

A fault names the PHASE reached and a CLASS:

* ``CONNECT``: DNS, TCP or TLS, before any request byte left. EX-41: the request was NOT sent
  (an inference, not a proof).
* ``WRITE``: the first request byte may have left, the request is not known to be fully written.
* ``READ``: the request is fully written and no complete response arrived.

EX-41 then maps phase to outcome for a state-changing call: CONNECT is NOT_SENT, WRITE and READ
are INDETERMINATE (BX-ERR-02, BX-ERR-06). The phase is the safety-critical field and each
implementation reports the LATER phase when it cannot tell (a bias toward INDETERMINATE). The
class is diagnostic. ``reason`` is a fixed vocabulary; it never carries library exception text,
which can contain a URL.

The fault text is built from fixed words, the phase, class, reason, the request description of
``HttpRequest.describe`` (path and parameter NAMES, never values) and the type name of the cause.
It is passed through the scrubber hook as well (``scrub.py``). The cause itself is not chained
(``raise ... from None``), because a traceback prints the cause.
"""

import socket
import ssl
from enum import StrEnum
from typing import Final

_CHAIN_DEPTH: Final = 8


class FaultPhase(StrEnum):
    """How far the request got (AR-D-06)."""

    CONNECT = "CONNECT"
    WRITE = "WRITE"
    READ = "READ"


class FaultClass(StrEnum):
    """What kind of failure it was (AR-D-06).

    ``RESET`` covers a connection that was refused, reset, closed by the peer or the network, or
    could not be set up (the reason says which); ``PROTOCOL`` a response that is not valid
    HTTP/1.1 or breaks a rule of the seam (size cap, encoding, framing).
    """

    TIMEOUT = "TIMEOUT"
    RESET = "RESET"
    PROTOCOL = "PROTOCOL"
    TLS = "TLS"


class FaultReason(StrEnum):
    """A fixed vocabulary for the cause of a fault."""

    CONNECTION_REFUSED = "connection_refused"
    NAME_RESOLUTION_FAILED = "name_resolution_failed"
    NETWORK_UNREACHABLE = "network_unreachable"
    DEADLINE_EXPIRED = "deadline_expired"
    PEER_CLOSED = "peer_closed"
    CONNECTION_RESET = "connection_reset"
    TLS_CERTIFICATE_REJECTED = "tls_certificate_rejected"
    TLS_HANDSHAKE_FAILED = "tls_handshake_failed"
    MALFORMED_RESPONSE = "malformed_response"
    RESPONSE_TOO_LARGE = "response_too_large"
    UNSUPPORTED_CONTENT_ENCODING = "unsupported_content_encoding"
    UNEXPECTED_ERROR = "unexpected_error"


class TransportFault(Exception):  # noqa: N818 - the name is the vocabulary of AR-D-06
    """No complete response arrived. Nothing here is retried by the seam (EX-40)."""

    def __init__(
        self,
        phase: FaultPhase,
        fault_class: FaultClass,
        reason: FaultReason,
        description: str,
        cause_type: str = "",
    ) -> None:
        """Create the fault. ``description`` and ``cause_type`` are already scrubbed."""
        suffix = f" cause={cause_type}" if cause_type else ""
        super().__init__(f"{phase.value}/{fault_class.value}/{reason.value}: {description}{suffix}")
        self.phase = phase
        self.fault_class = fault_class
        self.reason = reason
        self.description = description
        self.cause_type = cause_type

    @property
    def request_may_have_been_sent(self) -> bool:
        """False only for CONNECT (EX-41 inference); True for WRITE and READ."""
        return self.phase is not FaultPhase.CONNECT


class RequestRefusedError(ValueError):
    """The seam refused the request locally, before any I/O. Nothing was sent (NOT_SENT)."""


class TransportClosedError(RuntimeError):
    """``send`` was called on a transport that was closed."""


def exception_chain(exc: BaseException) -> list[BaseException]:
    """``exc`` and its causes and contexts, outermost first, bounded and without repeats."""
    seen: list[BaseException] = []
    pending: list[BaseException | None] = [exc]
    while pending and len(seen) < _CHAIN_DEPTH:
        current = pending.pop(0)
        if current is None or any(current is item for item in seen):
            continue
        seen.append(current)
        pending.extend((current.__cause__, current.__context__))
    return seen


_CONNECT_RULES: Final[tuple[tuple[type[BaseException], FaultClass, FaultReason], ...]] = (
    (ssl.SSLCertVerificationError, FaultClass.TLS, FaultReason.TLS_CERTIFICATE_REJECTED),
    (ssl.SSLEOFError, FaultClass.RESET, FaultReason.PEER_CLOSED),
    (ssl.SSLZeroReturnError, FaultClass.RESET, FaultReason.PEER_CLOSED),
    (ssl.SSLError, FaultClass.TLS, FaultReason.TLS_HANDSHAKE_FAILED),
    (ConnectionRefusedError, FaultClass.RESET, FaultReason.CONNECTION_REFUSED),
    (ConnectionError, FaultClass.RESET, FaultReason.CONNECTION_RESET),
    (socket.gaierror, FaultClass.RESET, FaultReason.NAME_RESOLUTION_FAILED),
)
_STREAM_RULES: Final[tuple[tuple[type[BaseException], FaultClass, FaultReason], ...]] = (
    (ssl.SSLEOFError, FaultClass.RESET, FaultReason.PEER_CLOSED),
    (ssl.SSLZeroReturnError, FaultClass.RESET, FaultReason.PEER_CLOSED),
    (ssl.SSLCertVerificationError, FaultClass.TLS, FaultReason.TLS_CERTIFICATE_REJECTED),
    (ssl.SSLError, FaultClass.TLS, FaultReason.TLS_HANDSHAKE_FAILED),
)


def _first_match(
    exc: BaseException,
    rules: tuple[tuple[type[BaseException], FaultClass, FaultReason], ...],
    default: tuple[FaultClass, FaultReason],
) -> tuple[FaultClass, FaultReason]:
    for item in exception_chain(exc):
        for kind, fault_class, reason in rules:
            if isinstance(item, kind):
                return fault_class, reason
    return default


def classify_connect_error(exc: BaseException) -> tuple[FaultClass, FaultReason]:
    """Class and reason of an error raised while the connection was being set up."""
    return _first_match(exc, _CONNECT_RULES, (FaultClass.RESET, FaultReason.NETWORK_UNREACHABLE))


def classify_stream_error(exc: BaseException) -> tuple[FaultClass, FaultReason]:
    """Class and reason of an error raised after the connection was established."""
    return _first_match(exc, _STREAM_RULES, (FaultClass.RESET, FaultReason.CONNECTION_RESET))
