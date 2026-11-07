"""Named constants of the HttpTransport seam. No other module of the package holds a bare number.

Where a number comes from a document it cites the id; where it is an engineering bound of this
package it says so. Every value that a deployment may want to change is a field of
``TransportSettings`` or ``Deadlines`` (a configuration key such as ``exec.http.write_timeout_ms``,
EXECUTION.md section 13) and not a constant here.
"""

from types import MappingProxyType
from typing import Final

MS_PER_S: Final = 1_000

# --- deadlines -------------------------------------------------------------------------------
# Engineering bound: ten minutes. The longest REST deadline any document names is the 10 000 ms
# of `exec.http.write_timeout_ms` (EXECUTION.md section 13); a larger value is a mistake or a
# disabled timeout, and the event loop timers also refuse absurd values.
MAX_DEADLINE_MS: Final = 600_000

# --- request limits (engineering bounds) -----------------------------------------------------
# Common HTTP servers refuse a request line above 8 KiB; a signed Binance query is a few hundred
# characters, so a longer target is a bug or an attack and is refused before any I/O.
MAX_TARGET_CHARS: Final = 8_192
MAX_QUERY_PARAMS: Final = 64
MAX_PARAM_NAME_CHARS: Final = 64
MAX_PARAM_VALUE_CHARS: Final = 2_048
MAX_HEADERS: Final = 16
MAX_HEADER_NAME_CHARS: Final = 64
MAX_HEADER_VALUE_CHARS: Final = 1_024
MAX_ORIGIN_CHARS: Final = 255

# --- response limits -------------------------------------------------------------------------
# Largest value TransportSettings.max_response_bytes may take: 256 MiB. A hard ceiling so that a
# configuration mistake cannot disable the cap; the real cap is the configured one.
MAX_RESPONSE_BYTES_CEILING: Final = 256 * 1024 * 1024
# One read from the socket. 64 KiB is also what httpcore reads at a time (READ_NUM_BYTES).
READ_CHUNK_BYTES: Final = 64 * 1024
# The limits http.client applies to a response head (its _MAXHEADERS and _MAXLINE). httpx2 has no
# header count limit and allows 100 KiB for the whole head, so both implementations are held to the
# stricter stdlib figures here (check_response_head in wire.py, applied to both). That shared check
# is what makes them agree on a hostile head; the contract matrix in
# tests/contract/transport/test_response_heads.py pins the agreement case by case, and names the few
# heads on which the two parsers still differ.
MAX_RESPONSE_HEADERS: Final = 100
MAX_RESPONSE_HEAD_BYTES: Final = 64 * 1024
MIN_STATUS: Final = 100
MAX_STATUS: Final = 599
# Statuses that never carry a message body (RFC 9110 section 6.4.1): 1xx, 204, 304.
BODYLESS_STATUSES: Final = frozenset({204, 304})
INFORMATIONAL_STATUS_MAX: Final = 199
FINAL_STATUS_MIN: Final = INFORMATIONAL_STATUS_MAX + 1
# Interim responses (RFC 9110 section 15.2): the client reads past 100 and 102 to 199 to the final
# response, as httpcore does; 101 is refused, as h11 does (the seam never asks for an upgrade).
CONTINUE_STATUS: Final = 100
SWITCHING_PROTOCOLS_STATUS: Final = 101
# The protocol versions a response may name. The seam speaks HTTP/1.1 only and offers nothing that
# a peer could answer with another version, so any other token (HTTP/2.0, HTTP/1.2, HTTP/0.9) is a
# peer that is not speaking to this request.
HTTP_VERSION_10: Final = "HTTP/1.0"
HTTP_VERSION_11: Final = "HTTP/1.1"
ALLOWED_RESPONSE_VERSIONS: Final = frozenset({HTTP_VERSION_10, HTTP_VERSION_11})
# The most digits a Content-Length may have: 20, the digits of 2**64 - 1, which is the limit h11
# 0.16 applies (CONTENT_LENGTH_MAX_DIGITS) and so what httpx2 refuses before the seam sees the
# head. Python's own int() refuses a string of more than 4300 digits with a ValueError, so the
# count is checked before the conversion and a longer value is a malformed response, not an
# unexpected error.
MAX_CONTENT_LENGTH_DIGITS: Final = 20

# --- concurrency (engineering bound) ---------------------------------------------------------
# The RateGovernor (EXECUTION.md section 12) serialises the lanes; this only bounds the worker
# threads and sockets the seam itself may hold. REST rates need a handful, never dozens.
MAX_CONCURRENT_REQUESTS_CEILING: Final = 32

# --- wire policy -----------------------------------------------------------------------------
DEFAULT_USER_AGENT: Final = "trader-desktop"
ACCEPT_VALUE: Final = "application/json"
# The seam asks for an unencoded body and refuses any other Content-Encoding: a compressed
# response would need a bounded decompressor in both implementations, and an unbounded one is a
# decompression bomb (AR-D-06: the response size cap is part of the contract).
ACCEPT_ENCODING_VALUE: Final = "identity"
CONNECTION_VALUE: Final = "close"
# A new connection per request: no pooling, no keep-alive, so a stale pooled connection can never
# turn a clean CONNECT failure into an ambiguous WRITE or READ fault (EX-41), and no cookie, auth
# or connection state survives from one request to the next.
#
# The one exception is an explicit HttpSession (protocol.py): sequential GETs to ONE origin on one
# kept-alive connection, opened by a caller that asked for it (the clock probes, whose round trip
# must not contain a connection set-up). It sends ``Connection: keep-alive``; any fault, timeout or
# cancellation ends the connection for good, so no later request can read a late answer to an
# earlier one, and no cookie is kept. Nothing that changes state will ever use a session.
CONNECTION_KEEP_ALIVE_VALUE: Final = "keep-alive"
# How long an idle session connection may be reused by httpx2 before it is replaced. A clock round
# sends its probes one after the other, so the gaps are a few hundred milliseconds; this only bounds
# a session that was forgotten open. The stdlib session needs no such bound (it checks the socket
# for a peer close before every reuse).
SESSION_KEEPALIVE_EXPIRY_S: Final = 30.0
# The path of the request that ``open_session`` builds only to run the origin rules on it. It is
# never sent.
SESSION_CHECK_PATH: Final = "/"
SCHEME_HTTP: Final = "http"
SCHEME_HTTPS: Final = "https"
DEFAULT_PORTS: Final = MappingProxyType({SCHEME_HTTP: 80, SCHEME_HTTPS: 443})
LOOPBACK_HOSTS: Final = frozenset({"127.0.0.1", "[::1]", "localhost"})

# Headers the seam sets itself. A caller that sends one of these (or a hop-by-hop or credential
# header it has no business with) is refused, so both implementations put the same bytes on the
# wire and a proxy-style or cookie-style surprise cannot be requested by a caller.
RESERVED_REQUEST_HEADERS: Final = frozenset(
    {
        "host", "content-length", "transfer-encoding", "connection", "accept-encoding",
        "user-agent", "te", "upgrade", "expect", "cookie", "authorization",
        "proxy-authorization", "proxy-connection", "keep-alive", "trailer",
        "x-http-method-override", "x-http-method", "x-method-override",
    }
)  # fmt: skip
# Header names whose values are never printed, whatever the value looks like (SECURITY.md
# section 12, rule 3).
SENSITIVE_HEADER_NAMES: Final = frozenset(
    {"x-mbx-apikey", "authorization", "proxy-authorization", "cookie", "set-cookie"}
)

# --- redaction -------------------------------------------------------------------------------
# A registered secret shorter than this is not replaced by exact match: it would corrupt ordinary
# text, and every credential this project handles is far longer (a Binance key is 64 characters,
# trader.config.secret_scan.LONG_TOKEN_MIN_CHARS).
MIN_REGISTERED_SECRET_CHARS: Final = 8
