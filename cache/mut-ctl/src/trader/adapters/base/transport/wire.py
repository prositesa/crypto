"""What both implementations put on the wire and accept from it, decided once.

The two implementations (``httpx2`` and stdlib ``http.client``) differ in how they open sockets
and read bytes. They must not differ in what they send, what they refuse, or what a framing
violation is, so those rules live here and each implementation calls them:

* ``prepare_request``: origin allow-list, plaintext-loopback rule, size cap, the exact header
  list and the request target.
* ``check_response_head``: no content encoding, exactly one body framing (``Content-Length`` or
  ``chunked``), declared size within the cap. A body delimited by connection close is refused: a
  truncated one cannot be told from a complete one.
* ``check_body_length``: the bytes received equal the declared ``Content-Length``.

The seam sends ``Connection: close`` and opens one connection per request. It never follows a
redirect (a 3XX is returned as the response it is) and never retries.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from trader.adapters.base.transport.constants import (
    ACCEPT_ENCODING_VALUE,
    ACCEPT_VALUE,
    BODYLESS_STATUSES,
    CONNECTION_VALUE,
    INFORMATIONAL_STATUS_MAX,
    LOOPBACK_HOSTS,
    MAX_RESPONSE_HEAD_BYTES,
    MAX_RESPONSE_HEADERS,
    SCHEME_HTTP,
    SCHEME_HTTPS,
)
from trader.adapters.base.transport.encoding import split_origin
from trader.adapters.base.transport.faults import (
    FaultClass,
    FaultPhase,
    FaultReason,
    RequestRefusedError,
    TransportFault,
)
from trader.adapters.base.transport.model import HttpRequest, TransportSettings
from trader.adapters.base.transport.secret import Secret

_CHUNKED = "chunked"
_IDENTITY = "identity"


@dataclass(frozen=True, slots=True)
class PreparedRequest:
    """A request that passed every local rule, in the form the implementations send.

    ``target`` and ``headers`` HOLD SECRETS (the signed query, the key header); ``description``
    does not and is what goes into faults and logs.
    """

    scheme: str
    host: str
    port: int
    target: str
    headers: tuple[tuple[str, str], ...]
    max_response_bytes: int
    description: str

    @property
    def url(self) -> str:
        """``scheme://host:port/target`` HOLDING SECRETS, for the HTTP library only."""
        return f"{self.scheme}://{self.host}:{self.port}{self.target}"

    def __repr__(self) -> str:
        """The description only."""
        return f"PreparedRequest({self.description})"


def prepare_request(request: HttpRequest, settings: TransportSettings) -> PreparedRequest:
    """Apply the local rules to ``request``.

    Raises:
        RequestRefusedError: the origin is not allowed, or plaintext HTTP names a host that is not
            loopback. Nothing has been sent.
    """
    if request.origin not in settings.allowed_origins:
        raise RequestRefusedError(f"origin {request.origin} is not in the allowed origins")
    scheme, host, port = split_origin(request.origin)
    if scheme != SCHEME_HTTPS and not (
        scheme == SCHEME_HTTP and settings.allow_plaintext_loopback and host in LOOPBACK_HOSTS
    ):
        raise RequestRefusedError("plaintext HTTP is allowed only to loopback hosts in tests")
    cap = settings.max_response_bytes
    if request.max_response_bytes is not None:
        cap = min(cap, request.max_response_bytes)
    return PreparedRequest(
        scheme=scheme,
        host=host,
        port=port,
        target=request.target(),
        headers=wire_headers(request, settings.user_agent),
        max_response_bytes=cap,
        description=request.describe(),
    )


def wire_headers(request: HttpRequest, user_agent: str) -> tuple[tuple[str, str], ...]:
    """The headers sent besides ``Host``: the fixed set of the seam, then the caller's own."""
    fixed = (
        ("User-Agent", user_agent),
        ("Accept", ACCEPT_VALUE),
        ("Accept-Encoding", ACCEPT_ENCODING_VALUE),
        ("Connection", CONNECTION_VALUE),
    )
    given = tuple(
        (name, value.reveal() if isinstance(value, Secret) else value)
        for name, value in request.headers
    )
    return fixed + given


def check_response_head(
    status: int, headers: Sequence[tuple[str, str]], max_response_bytes: int, description: str
) -> int | None:
    """Judge the status line and headers before any body byte is read.

    Returns the declared ``Content-Length`` (None for a chunked or bodyless response).

    Raises:
        TransportFault: READ phase, class PROTOCOL: an unexpected content encoding, a missing or
            conflicting framing, a malformed length, or a declared length above the cap.
    """
    if len(headers) > MAX_RESPONSE_HEADERS or (
        sum(len(name) + len(value) for name, value in headers) > MAX_RESPONSE_HEAD_BYTES
    ):
        raise _violation(FaultReason.MALFORMED_RESPONSE, description)
    lowered = [(name.lower(), value.strip()) for name, value in headers]
    encodings = [value.lower() for name, value in lowered if name == "content-encoding"]
    if any(item not in ("", _IDENTITY) for item in encodings):
        raise _violation(FaultReason.UNSUPPORTED_CONTENT_ENCODING, description)
    if status <= INFORMATIONAL_STATUS_MAX or status in BODYLESS_STATUSES:
        return None
    lengths = {value for name, value in lowered if name == "content-length"}
    transfer = [value.lower() for name, value in lowered if name == "transfer-encoding"]
    if transfer:
        if lengths or transfer != [_CHUNKED]:
            raise _violation(FaultReason.MALFORMED_RESPONSE, description)
        return None
    if len(lengths) != 1:
        raise _violation(FaultReason.MALFORMED_RESPONSE, description)
    (raw_length,) = lengths
    if not raw_length.isascii() or not raw_length.isdecimal():
        raise _violation(FaultReason.MALFORMED_RESPONSE, description)
    declared = int(raw_length)
    if declared > max_response_bytes:
        raise _violation(FaultReason.RESPONSE_TOO_LARGE, description)
    return declared


def check_body_length(declared: int | None, received: int, description: str) -> None:
    """The body is complete: the bytes received equal the declared ``Content-Length``.

    Raises:
        TransportFault: READ phase, class RESET: the peer closed before the declared length.
    """
    if declared is not None and received != declared:
        raise TransportFault(
            FaultPhase.READ,
            FaultClass.RESET,
            FaultReason.PEER_CLOSED,
            description,
        )


def oversize_fault(description: str) -> TransportFault:
    """The fault for a body that grew beyond the cap while it was being read."""
    return _violation(FaultReason.RESPONSE_TOO_LARGE, description)


def _violation(reason: FaultReason, description: str) -> TransportFault:
    return TransportFault(FaultPhase.READ, FaultClass.PROTOCOL, reason, description)
