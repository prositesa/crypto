"""What both implementations put on the wire and accept from it, decided once.

The two implementations (``httpx2`` and stdlib ``http.client``) differ in how they open sockets
and read bytes. They must not differ in what they send, what they refuse, or what a framing
violation is, so those rules live here and each implementation calls them:

* ``prepare_request``: origin allow-list, plaintext-loopback rule, size cap, the exact header
  list and the request target.
* ``check_response_head``: the protocol version, a final status in range, a reason phrase and header
  fields free of control characters, header names that are tokens, no content encoding, exactly
  one body framing (``Content-Length`` or ``chunked``) with a bounded number of digits, declared
  size within the cap. A body delimited by connection close is refused: a truncated one cannot be
  told from a complete one.
* ``unfold_header_value``, ``ascii_reason`` and ``is_ignored_interim``: what the stdlib path does
  to deliver what ``httpx2`` (h11 and httpcore) already delivers for an obsolete line fold, a
  reason phrase with non-ASCII bytes and an interim response.
* ``check_body_length``: the bytes received equal the declared ``Content-Length``.

What is and is not guaranteed. ``check_response_head`` runs on the head AFTER each library has
parsed it, so every head the two parsers both deliver is judged by one rule and the two agree on
it. That is checked, not assumed: the contract matrix
(``tests/contract/transport/test_response_heads.py``) sends the same hostile heads to both and
fails on any difference it does not list. It lists the heads on which the parsers themselves
still differ, because the difference is decided before the seam sees the head: h11 refuses a
status line with doubled separators and a header line with an empty name or leading white space,
which ``http.client`` silently drops or tolerates (the response it delivers is the one without
the dropped line); h11 collapses a list of identical ``Content-Length`` values into one, which the
stdlib path refuses (the stricter outcome). Neither difference can put a different header value
in front of a caller. Both libraries accept a bare LF as line end; that is the same on both and
is not detectable above the parser.

The seam sends ``Connection: close`` and opens one connection per request, except inside an
``HttpSession`` (``Connection: keep-alive``, see ``protocol.py``). It never follows a redirect (a
3XX is returned as the response it is) and never retries.
"""

import re
from dataclasses import dataclass
from typing import Final

from trader.adapters.base.transport.constants import (
    ACCEPT_ENCODING_VALUE,
    ACCEPT_VALUE,
    ALLOWED_RESPONSE_VERSIONS,
    BODYLESS_STATUSES,
    CONNECTION_KEEP_ALIVE_VALUE,
    CONNECTION_VALUE,
    CONTINUE_STATUS,
    FINAL_STATUS_MIN,
    INFORMATIONAL_STATUS_MAX,
    LOOPBACK_HOSTS,
    MAX_CONTENT_LENGTH_DIGITS,
    MAX_RESPONSE_HEAD_BYTES,
    MAX_RESPONSE_HEADERS,
    MAX_STATUS,
    SCHEME_HTTP,
    SCHEME_HTTPS,
    SESSION_CHECK_PATH,
    SWITCHING_PROTOCOLS_STATUS,
)
from trader.adapters.base.transport.encoding import split_origin
from trader.adapters.base.transport.faults import (
    FaultClass,
    FaultPhase,
    FaultReason,
    RequestRefusedError,
    TransportFault,
)
from trader.adapters.base.transport.model import (
    HttpMethod,
    HttpRequest,
    TransportSettings,
    native_model_fields,
)
from trader.adapters.base.transport.secret import Secret

_CHUNKED = "chunked"
_IDENTITY = "identity"
# RFC 9110 section 5.6.2: a field name is a token. Anything else (an empty name, a space, a
# bracket, a control or non-ASCII character) is not a header the seam can interpret.
_FIELD_NAME: Final = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
# RFC 9110 section 5.5 and 15.1: a field value or reason phrase holds visible characters, spaces,
# tabs and obs-text (0x80-0xFF, which both libraries decode as Latin-1). Every other control
# character, NUL, CR, LF and DEL included, is refused, so no value can carry a line break or a
# NUL into a log line, a parser or a later header-based decision.
_CONTROL: Final = re.compile(r"[\x00-\x08\x0a-\x1f\x7f]")
# RFC 9112 section 5.2: an obsolete line fold is a line break followed by white space; a client
# replaces each one with a single space before it reads the value. h11 does this; http.client
# hands the value on with the break inside.
_OBS_FOLD: Final = re.compile(r"\r?\n[ \t]+")


@dataclass(frozen=True, slots=True)
class ResponseHead:
    """The status line and header fields of a response as a library delivered them.

    ``http_version`` is the token the peer wrote (``HTTP/1.1``), not a number a library derived
    from it. ``headers`` are in the order received, names with their case, values after any
    obsolete line fold was replaced.
    """

    http_version: str
    status: int
    reason: str
    headers: tuple[tuple[str, str], ...]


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
    method: HttpMethod = HttpMethod.GET

    @property
    def url(self) -> str:
        """``scheme://host:port/target`` HOLDING SECRETS, for the HTTP library only."""
        return f"{self.scheme}://{self.host}:{self.port}{self.target}"

    def __repr__(self) -> str:
        """The description only."""
        return f"PreparedRequest({self.description})"


def prepare_request(
    request: HttpRequest, settings: TransportSettings, *, keep_alive: bool = False
) -> PreparedRequest:
    """Apply the local rules to ``request``. ``keep_alive`` is set by a session only.

    Raises:
        RequestRefusedError: the origin is not allowed, or plaintext HTTP names a host that is not
            loopback. Nothing has been sent.
    """
    validated: tuple[HttpRequest, TransportSettings] | None = None
    try:
        validated = (
            HttpRequest.model_validate(native_model_fields(request, HttpRequest), strict=True),
            TransportSettings.model_validate(
                native_model_fields(settings, TransportSettings), strict=True
            ),
        )
    except (ValueError, TypeError, AttributeError):
        validated = None
    if validated is None:
        # Outside the except block: no validator exception chain can carry a caller value.
        raise RequestRefusedError("native transport inputs refused")
    request, settings = validated
    if request.method is not HttpMethod.GET:
        if keep_alive:
            raise RequestRefusedError("a kept session admits reads only")
        identity = request.origin, request.method, request.path
        if not any(
            target.identity == identity
            for target in (*settings.write_targets, *settings.stream_session_targets)
        ):
            raise RequestRefusedError("write target is not allowed")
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
        headers=wire_headers(request, settings.user_agent, keep_alive=keep_alive),
        max_response_bytes=cap,
        description=request.describe(),
        method=request.method,
    )


def session_origin(origin: str, settings: TransportSettings) -> str:
    """The normalised ``origin`` for a new session, after the rules of ``prepare_request``.

    A session is bound to one origin for its whole life, so the allow-list and the
    plaintext-loopback rule are judged once here and once more, by ``prepare_request``, for every
    request on it.

    Raises:
        RequestRefusedError: ``origin`` is malformed, not in the allowed origins, or plaintext HTTP
            to a host that is not loopback. Nothing was sent.
    """
    try:
        probe = HttpRequest(origin=origin, path=SESSION_CHECK_PATH)
    except ValueError:
        raise RequestRefusedError("the session origin is not a valid origin") from None
    prepare_request(probe, settings, keep_alive=True)
    return probe.origin


def check_session_origin(request: HttpRequest, origin: str) -> None:
    """Refuse a request that names another origin than the session's own.

    Raises:
        RequestRefusedError: the origins differ. Nothing was sent.
    """
    if request.origin != origin:
        raise RequestRefusedError(
            f"origin {request.origin} is not the origin {origin} of this session"
        )


def wire_headers(
    request: HttpRequest, user_agent: str, *, keep_alive: bool = False
) -> tuple[tuple[str, str], ...]:
    """The headers sent besides ``Host``: the fixed set of the seam, then the caller's own.

    The fixed set differs between a plain request and a session request in the ``Connection`` value
    alone: ``close`` or ``keep-alive``.
    """
    fixed = (
        ("User-Agent", user_agent),
        ("Accept", ACCEPT_VALUE),
        ("Accept-Encoding", ACCEPT_ENCODING_VALUE),
        ("Connection", CONNECTION_KEEP_ALIVE_VALUE if keep_alive else CONNECTION_VALUE),
    )
    given = tuple(
        (name, value.reveal() if isinstance(value, Secret) else value)
        for name, value in request.headers
    )
    return fixed + given


def unfold_header_value(value: str) -> str:
    """Replace each obsolete line fold in ``value`` with one space (RFC 9112 section 5.2)."""
    return _OBS_FOLD.sub(" ", value)


def ascii_reason(reason: str) -> str:
    """``reason`` without its non-ASCII characters, as ``httpx2`` delivers a reason phrase.

    RFC 9112 section 4: a client should ignore the reason phrase, so what is kept is only what is
    printed in a message; what is dropped is the obs-text that ``http.client`` decodes as Latin-1.
    """
    return reason.encode("ascii", errors="ignore").decode("ascii")


def is_ignored_interim(status: int) -> bool:
    """True for an interim response the client reads past to the final one (RFC 9110 15.2).

    100 and 102 to 199. 101 is not ignored and not accepted either: ``check_response_head``
    refuses it, as h11 does, because the seam never sends an ``Upgrade`` that could justify one.
    """
    return CONTINUE_STATUS <= status <= INFORMATIONAL_STATUS_MAX and (
        status != SWITCHING_PROTOCOLS_STATUS
    )


def check_response_head(
    head: ResponseHead, max_response_bytes: int, description: str
) -> int | None:
    """Judge the status line and headers before any body byte is read.

    Returns the declared ``Content-Length`` (None for a chunked or bodyless response).

    Raises:
        TransportFault: READ phase, class PROTOCOL: a version other than HTTP/1.0 or HTTP/1.1; a
            status outside 200 to 599 (an interim response is read past before this check, so a
            1xx that reaches it is a peer answering with one, as 101 without an upgrade); a
            control character in the reason phrase or a field value; a field name that is not a
            token; too many or too large headers; an unexpected content encoding; a missing or
            conflicting framing; a malformed length (including one of more than
            ``MAX_CONTENT_LENGTH_DIGITS`` digits); or a declared length above the cap.
    """
    _check_syntax(head, description)
    lowered = [(name.lower(), value.strip()) for name, value in head.headers]
    encodings = [value.lower() for name, value in lowered if name == "content-encoding"]
    if any(item not in ("", _IDENTITY) for item in encodings):
        raise _violation(FaultReason.UNSUPPORTED_CONTENT_ENCODING, description)
    if head.status in BODYLESS_STATUSES:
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
    if (
        not raw_length.isascii()
        or not raw_length.isdecimal()
        or len(raw_length) > MAX_CONTENT_LENGTH_DIGITS
    ):
        raise _violation(FaultReason.MALFORMED_RESPONSE, description)
    declared = int(raw_length)
    if declared > max_response_bytes:
        raise _violation(FaultReason.RESPONSE_TOO_LARGE, description)
    return declared


def _check_syntax(head: ResponseHead, description: str) -> None:
    """The rules about the shape of the head, before any rule about what it means."""
    headers = head.headers
    if len(headers) > MAX_RESPONSE_HEADERS or (
        sum(len(name) + len(value) for name, value in headers) > MAX_RESPONSE_HEAD_BYTES
    ):
        raise _violation(FaultReason.MALFORMED_RESPONSE, description)
    if (
        head.http_version not in ALLOWED_RESPONSE_VERSIONS
        or not FINAL_STATUS_MIN <= head.status <= MAX_STATUS
        or _CONTROL.search(head.reason) is not None
    ):
        raise _violation(FaultReason.MALFORMED_RESPONSE, description)
    for name, value in headers:
        if _FIELD_NAME.fullmatch(name) is None or _CONTROL.search(value) is not None:
            raise _violation(FaultReason.MALFORMED_RESPONSE, description)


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
