"""The portal's exact response headers and request-integrity decision (P17 PLAN FN2); pure L0.

Owner document: .cache/p17-design/PLAN.md FN2 "Headers (exact)" and "Request integrity", law 8
("Portal code rules": the CSP is exact; every write carries Host, Origin and CSRF checks, from a
paired device; nothing changes state on GET), C20 (HSTS), the key runtime.dash.allowed_clients
and AMENDMENT PORTAL-REACT-TS-20261108 (CSP and Host/Origin/CSRF retained for the React portal).
The later trader_dash security adapter (once LX-L12 opens that package) does the I/O: it reads
the raw request, looks up the device's synchronizer token, applies the decision, sends the
headers and raises the SECURITY_EVENT. This module only decides: no I/O, no host-clock read, no
configuration read and no authority. The only libraries are the standard hmac and re.

Response headers. ``response_headers(kind)`` answers, for every ``ResponseKind``, the exact FN2
set in a fixed order: ``CONTENT_SECURITY_POLICY`` (the plan text, verbatim), X-Frame-Options
DENY, X-Content-Type-Options nosniff, Referrer-Policy no-referrer, Permissions-Policy (camera,
microphone and geolocation off), Cross-Origin-Opener-Policy and Cross-Origin-Resource-Policy
same-origin, then Cache-Control: ``NO_STORE`` for the API, the stream, /healthz and the unhashed
shell document, ``IMMUTABLE_CACHE_CONTROL`` for content-hashed static files. CHOICE (the plan
says only "immutable"): ``max-age=31536000, immutable``, the RFC 8246 form; a content-hashed
name changes with its bytes, so a year-long lifetime is never stale, and no ``public`` or
``private`` is named because no shared cache sits inside the TLS connection. Never
Strict-Transport-Security (C20: RFC 6797 section 8.1.1 gives it no effect on an IP-literal host,
and there is no :80 listener). Never any Access-Control-* header (FN2: no CORS headers).

Request integrity. ``RequestFacts`` holds the raw values the adapter read (None when a header is
absent), the route's closed ``RequestKind`` and the peer address. ``check_request(facts, policy,
expected_csrf)`` answers a ``RequestDecision``: accepted, or one closed ``RequestRefusal`` with
its HTTP status, and ``security_event`` is True on every refusal (FN2: "A refusal raises
SECURITY_EVENT"). The checks run in this order and the first failure answers:

0. MALFORMED, 400 (every kind): the method is not an RFC 9110 token of at most
   ``MAX_METHOD_CHARS``, or a value is longer than ``MAX_FIELD_CHARS`` or leaves the RFC 9110
   field-value grammar (visible ASCII, space, tab, obs-text): CR, LF and NUL (RFC 9110 section
   5.5 calls them invalid and dangerous) and every character above U+00FF are refused, so the
   UTF-8 comparison below is always defined. The bounds are engineering bounds, no document id;
   8 KiB is the device-cookie header bound of portal_devices.
1. HOST, 400 (every kind): the Host value is not exactly ``policy.host`` (FN2).
2. CLIENT, 403 (every kind except HEALTHZ): the peer address is not in
   ``policy.allowed_clients`` (FN2). /healthz has no auth and no details, so the router's
   watchdog at 172.31.0.1 passes. The status 403 is the safe-box precedent
   (src/trader_safebox/approve/web.py, the SOURCE refusal), not plan text.
3. METHOD, 405: a method outside ``SAFE_METHODS`` (GET, HEAD) on a read kind (READ, STREAM,
   STATIC, HEALTHZ), or a safe method on WRITE (law 8: nothing changes state on GET). 405 is
   the safe-box precedent (web.py, the METHOD refusals), not plan text.
4. On WRITE only, in this order: ORIGIN, 403, when the Origin value is not ``https``, ``://``
   and exactly ``policy.host`` (FN2); the value is split at ``://`` and compared, never built
   from the host. SEC_FETCH_SITE, 403, when Sec-Fetch-Site is present and not exactly
   ``same-origin`` (FN2; 403 is the safe-box precedent of web.py). CHOICE: FN2 lists this line
   without naming writes; it is judged on WRITE only, as in web.py, because a typed address or a
   bookmark opens the shell with Sec-Fetch-Site ``none`` and a read changes nothing (law 8).
   MEDIA_TYPE, 415, when the
   media type (the Content-Type value before its first ``;``, space and tab stripped, lower
   case) is not ``application/json`` (FN2). CSRF_MISSING, CSRF_UNPAIRED or CSRF_MISMATCH, 403,
   when the X-Trader-CSRF value is absent, the device holds no synchronizer token
   (``expected_csrf`` None) or the two differ; they are compared with hmac.compare_digest on
   their UTF-8 bytes (FN2; 403 is the safe-box precedent of web.py, the CSRF refusal).

This kernel never names an HTTP write method, as a constant or as an identifier (SCOPE-STREAM of
the scope law): a WRITE only has to avoid the safe methods here. Pinning the single write method
of law 8 on each write route is the trader_dash route table's job, under its own future grant.

``PortalRequestPolicy`` holds the plan values (Host exactly 172.31.0.2:8443, the clients
192.168.0.100 and 10.77.0.2) because the runtime.dash.* keys are not registered yet; a
registered key replaces its default, as for ``portal_stream.DEFAULT_POLICY``. CHOICE: the policy
accepts a canonical dotted-quad IPv4 address with a port as its host and canonical dotted-quad
IPv4 addresses as clients only; a peer address is compared as exact text, so an IPv4-mapped IPv6
spelling of an allowed client is refused, never normalised.

No repr, str or error text holds a CSRF value: ``RequestFacts`` leaves it out of its repr, the
decision holds only its reason, and every error names the field, never its value.
"""

import hmac
import re
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Final

MAX_FIELD_CHARS: Final = 8_192
"""Engineering bound, no document id: the longest request value judged (8 KiB)."""
MAX_METHOD_CHARS: Final = 32
"""Engineering bound, no document id: the longest request method judged."""
MAX_PORT: Final = 65_535

BAD_REQUEST: Final = 400
FORBIDDEN: Final = 403
METHOD_NOT_ALLOWED: Final = 405
UNSUPPORTED_MEDIA_TYPE: Final = 415

CSRF_HEADER: Final = "X-Trader-CSRF"
SAME_ORIGIN: Final = "same-origin"
JSON_MEDIA_TYPE: Final = "application/json"
ORIGIN_SCHEME: Final = "https"
ORIGIN_SEPARATOR: Final = "://"
SAFE_METHODS: Final = frozenset({"GET", "HEAD"})

CONTENT_SECURITY_POLICY: Final = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self'; manifest-src 'self'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'"
)
NO_STORE: Final = "no-store"
IMMUTABLE_CACHE_CONTROL: Final = "max-age=31536000, immutable"

_TOKEN: Final = re.compile(r"[!#$%&'*+\-.^_`|~0-9A-Za-z]+")
_FIELD_VALUE: Final = re.compile(r"[\t\x20-\x7e\x80-\xff]*")
_OCTET: Final = r"(?:25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])"
_IPV4: Final = re.compile(_OCTET + r"(?:\." + _OCTET + r"){3}")
_PORT: Final = re.compile(r"[1-9][0-9]{0,4}")
_MEDIA_WHITESPACE: Final = " \t"

_COMMON_HEADERS: Final = (
    ("Content-Security-Policy", CONTENT_SECURITY_POLICY),
    ("X-Frame-Options", "DENY"),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
    ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
    ("Cross-Origin-Opener-Policy", "same-origin"),
    ("Cross-Origin-Resource-Policy", "same-origin"),
)


# --- response headers ---------------------------------------------------------------------------


class ResponseKind(StrEnum):
    """What a response carries; it selects the Cache-Control value only."""

    API = "API"
    STREAM = "STREAM"
    HEALTHZ = "HEALTHZ"
    SHELL = "SHELL"
    """The unhashed shell document (the entry HTML)."""
    HASHED_STATIC = "HASHED_STATIC"
    """A static file whose name embeds its content hash."""


_CACHE_CONTROL: Final = MappingProxyType(
    {
        ResponseKind.API: NO_STORE,
        ResponseKind.STREAM: NO_STORE,
        ResponseKind.HEALTHZ: NO_STORE,
        ResponseKind.SHELL: NO_STORE,
        ResponseKind.HASHED_STATIC: IMMUTABLE_CACHE_CONTROL,
    }
)


def response_headers(kind: ResponseKind) -> tuple[tuple[str, str], ...]:
    """The exact FN2 header set of one response kind, in a fixed order."""
    if type(kind) is not ResponseKind:
        raise ValueError("kind must be a ResponseKind")
    return (*_COMMON_HEADERS, ("Cache-Control", _CACHE_CONTROL[kind]))


# --- request integrity --------------------------------------------------------------------------


class RequestKind(StrEnum):
    """The route's class, fixed by the route table, never by the request."""

    READ = "READ"
    WRITE = "WRITE"
    STREAM = "STREAM"
    STATIC = "STATIC"
    HEALTHZ = "HEALTHZ"


class RequestRefusal(StrEnum):
    MALFORMED = "MALFORMED"
    HOST = "HOST"
    CLIENT = "CLIENT"
    METHOD = "METHOD"
    ORIGIN = "ORIGIN"
    SEC_FETCH_SITE = "SEC_FETCH_SITE"
    MEDIA_TYPE = "MEDIA_TYPE"
    CSRF_MISSING = "CSRF_MISSING"
    CSRF_UNPAIRED = "CSRF_UNPAIRED"
    CSRF_MISMATCH = "CSRF_MISMATCH"


REFUSAL_STATUS: Final = MappingProxyType(
    {
        RequestRefusal.MALFORMED: BAD_REQUEST,
        RequestRefusal.HOST: BAD_REQUEST,
        RequestRefusal.CLIENT: FORBIDDEN,
        RequestRefusal.METHOD: METHOD_NOT_ALLOWED,
        RequestRefusal.ORIGIN: FORBIDDEN,
        RequestRefusal.SEC_FETCH_SITE: FORBIDDEN,
        RequestRefusal.MEDIA_TYPE: UNSUPPORTED_MEDIA_TYPE,
        RequestRefusal.CSRF_MISSING: FORBIDDEN,
        RequestRefusal.CSRF_UNPAIRED: FORBIDDEN,
        RequestRefusal.CSRF_MISMATCH: FORBIDDEN,
    }
)
"""The HTTP status of each refusal (see the module text for plan text versus precedent)."""


def _host_with_port(value: object) -> bool:
    if type(value) is not str:
        return False
    address, separator, port = value.rpartition(":")
    return (
        separator == ":"
        and _IPV4.fullmatch(address) is not None
        and _PORT.fullmatch(port) is not None
        and int(port) <= MAX_PORT
    )


def _clients(value: object) -> bool:
    if type(value) is not tuple or not value:
        return False
    canonical = all(type(item) is str and _IPV4.fullmatch(item) is not None for item in value)
    return canonical and len(set(value)) == len(value)


@dataclass(frozen=True, slots=True)
class PortalRequestPolicy:
    """The exact Host value and the client allow-list, validated."""

    host: str = "172.31.0.2:8443"
    allowed_clients: tuple[str, ...] = ("192.168.0.100", "10.77.0.2")

    def __post_init__(self) -> None:
        if not _host_with_port(self.host):
            raise ValueError("host must be a canonical IPv4 address with a port")
        if not _clients(self.allowed_clients):
            raise ValueError("allowed_clients must be a non-empty tuple of distinct IPv4 addresses")


DEFAULT_REQUEST_POLICY: Final = PortalRequestPolicy()
"""The plan values of FN2 and of the key runtime.dash.allowed_clients; a registered key
replaces its default here."""

_OPTIONAL_TEXT: Final = ("host", "origin", "sec_fetch_site", "content_type", "csrf")


@dataclass(frozen=True, slots=True, kw_only=True)
class RequestFacts:
    """The raw request values the adapter read; a header value is None when it is absent."""

    method: str
    kind: RequestKind
    host: str | None
    origin: str | None
    sec_fetch_site: str | None
    content_type: str | None
    csrf: str | None = field(repr=False)
    """The X-Trader-CSRF value; never in the repr."""
    client_ip: str

    def __post_init__(self) -> None:
        if type(self.method) is not str or type(self.client_ip) is not str:
            raise ValueError("method and client_ip must be text")
        if type(self.kind) is not RequestKind:
            raise ValueError("kind must be a RequestKind")
        for what in _OPTIONAL_TEXT:
            value = getattr(self, what)
            if value is not None and type(value) is not str:
                raise ValueError(f"{what} must be text or None")


@dataclass(frozen=True, slots=True)
class RequestDecision:
    """Accepted (``reason`` None) or one refusal; the status and the event follow the reason."""

    reason: RequestRefusal | None

    def __post_init__(self) -> None:
        if self.reason is not None and type(self.reason) is not RequestRefusal:
            raise ValueError("reason must be a RequestRefusal or None")

    @property
    def accepted(self) -> bool:
        return self.reason is None

    @property
    def status(self) -> int | None:
        """The refusal's HTTP status; None when accepted (the route answers then)."""
        return None if self.reason is None else REFUSAL_STATUS[self.reason]

    @property
    def security_event(self) -> bool:
        """Every refusal raises a SECURITY_EVENT (FN2)."""
        return self.reason is not None


def _value_ok(value: str | None) -> bool:
    """Absent, or an RFC 9110 field value of at most MAX_FIELD_CHARS characters."""
    return value is None or (
        len(value) <= MAX_FIELD_CHARS and _FIELD_VALUE.fullmatch(value) is not None
    )


def _fields_well_formed(facts: RequestFacts) -> bool:
    method = facts.method
    method_ok = len(method) <= MAX_METHOD_CHARS and _TOKEN.fullmatch(method) is not None
    values = (
        facts.host,
        facts.origin,
        facts.sec_fetch_site,
        facts.content_type,
        facts.csrf,
        facts.client_ip,
    )
    return method_ok and all(_value_ok(value) for value in values)


def _method_allowed(method: str, kind: RequestKind) -> bool:
    if kind is RequestKind.WRITE:
        return method not in SAFE_METHODS
    return method in SAFE_METHODS


def _origin_matches(origin: str | None, host: str) -> bool:
    """``https``, ``://`` and exactly the host: split and compared, never built."""
    if origin is None:
        return False
    scheme, separator, authority = origin.partition(ORIGIN_SEPARATOR)
    return scheme == ORIGIN_SCHEME and separator == ORIGIN_SEPARATOR and authority == host


def _media_type(content_type: str | None) -> str:
    if content_type is None:
        return ""
    return content_type.split(";", 1)[0].strip(_MEDIA_WHITESPACE).lower()


def _csrf_refusal(sent: str | None, expected: str | None) -> RequestRefusal | None:
    if sent is None:
        return RequestRefusal.CSRF_MISSING
    if expected is None:
        return RequestRefusal.CSRF_UNPAIRED
    if hmac.compare_digest(sent.encode("utf-8"), expected.encode("utf-8")):
        return None
    return RequestRefusal.CSRF_MISMATCH


def _write_refusal(
    facts: RequestFacts, policy: PortalRequestPolicy, expected: str | None
) -> RequestRefusal | None:
    if not _origin_matches(facts.origin, policy.host):
        return RequestRefusal.ORIGIN
    if facts.sec_fetch_site is not None and facts.sec_fetch_site != SAME_ORIGIN:
        return RequestRefusal.SEC_FETCH_SITE
    if _media_type(facts.content_type) != JSON_MEDIA_TYPE:
        return RequestRefusal.MEDIA_TYPE
    return _csrf_refusal(facts.csrf, expected)


def _first_refusal(
    facts: RequestFacts, policy: PortalRequestPolicy, expected: str | None
) -> RequestRefusal | None:
    if not _fields_well_formed(facts):
        return RequestRefusal.MALFORMED
    if facts.host != policy.host:
        return RequestRefusal.HOST
    if facts.kind is not RequestKind.HEALTHZ and facts.client_ip not in policy.allowed_clients:
        return RequestRefusal.CLIENT
    if not _method_allowed(facts.method, facts.kind):
        return RequestRefusal.METHOD
    if facts.kind is RequestKind.WRITE:
        return _write_refusal(facts, policy, expected)
    return None


def _expected_csrf(value: object) -> str | None:
    if value is None:
        return None
    if type(value) is not str or not value or not _value_ok(value):
        raise ValueError("expected_csrf must be None or non-empty field text within the bound")
    return value


def check_request(
    facts: RequestFacts, policy: PortalRequestPolicy, expected_csrf: str | None
) -> RequestDecision:
    """Judge one request (order: malformed, Host, client, method, then the write checks).

    ``expected_csrf`` is the synchronizer token bound to the requesting device, or None when the
    device is not paired; it is judged on WRITE only.
    """
    if type(facts) is not RequestFacts:
        raise ValueError("facts must be RequestFacts")
    if type(policy) is not PortalRequestPolicy:
        raise ValueError("policy must be a PortalRequestPolicy")
    expected = _expected_csrf(expected_csrf)
    return RequestDecision(_first_refusal(facts, policy, expected))
