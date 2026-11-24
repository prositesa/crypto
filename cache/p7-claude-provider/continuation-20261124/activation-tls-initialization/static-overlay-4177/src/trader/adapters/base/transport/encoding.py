"""Exact bytes of a request target: percent-encoding and origin normalisation.

Binance signs the query string EXACTLY as it is sent (BX-SEC-02: "HMAC SHA256 over the
concatenated query string and body"; the Spot Ed25519 page adds that non-ASCII characters are
percent-encoded BEFORE signing). So the signature must be computed over the very string that
goes on the wire, and the string must be a pure function of the parameters: this module is that
function. Every character except the RFC 3986 unreserved set (letters, digits, ``-``, ``_``,
``.``, ``~``) is written as ``%XX`` of its UTF-8 bytes with upper-case hex; a space is ``%20``,
never ``+``. A symbol with non-ASCII characters (BX-ENV-07) therefore needs no special case.
The order of the parameters is the order the caller gave.
"""

import re
from collections.abc import Iterable
from typing import Final
from urllib.parse import quote, urlsplit

from trader.adapters.base.transport.constants import (
    DEFAULT_PORTS,
    MAX_ORIGIN_CHARS,
    SCHEME_HTTP,
    SCHEME_HTTPS,
)

_FORBIDDEN_ORIGIN_CHARS: Final = re.compile(r"[\s\\@?#\x00-\x1f\x7f]")
_HOST: Final = re.compile(
    r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*$"
)
_IPV6_LITERAL: Final = re.compile(r"^[0-9a-f:.]+$")


def percent_encode(text: str) -> str:
    """Percent-encode ``text`` as UTF-8, keeping only the RFC 3986 unreserved characters.

    Raises:
        UnicodeEncodeError: ``text`` holds a lone surrogate (it has no UTF-8 form).
    """
    return quote(text, safe="")


def encode_query(pairs: Iterable[tuple[str, str]]) -> str:
    """``name=value`` pairs joined by ``&``, names and values percent-encoded, order kept."""
    return "&".join(f"{percent_encode(name)}={percent_encode(value)}" for name, value in pairs)


def normalize_origin(text: str) -> str:
    """The canonical ``scheme://host[:port]`` of an origin, or a ValueError.

    Canonical means lower-case scheme and host, the default port left out, no trailing slash. An
    origin with credentials, a path (other than ``/``), a query or a fragment is refused, as is
    any character that URL parsers disagree about (backslash, whitespace, ``@``).
    """
    if not text or len(text) > MAX_ORIGIN_CHARS or _FORBIDDEN_ORIGIN_CHARS.search(text):
        raise ValueError("origin is empty, too long or holds a forbidden character")
    parts = urlsplit(text)
    scheme = parts.scheme.lower()
    if scheme not in (SCHEME_HTTP, SCHEME_HTTPS):
        raise ValueError("origin scheme must be https (or http for a loopback test host)")
    if parts.path not in ("", "/") or parts.username or parts.password:
        raise ValueError("origin must be scheme://host[:port] only")
    host = (parts.hostname or "").lower()
    if not host:
        raise ValueError("origin has no host")
    port = parts.port
    if port == 0:
        raise ValueError("origin port 0 is not a port")
    if ":" in host:
        if not _IPV6_LITERAL.fullmatch(host):
            raise ValueError("origin host is not a valid IPv6 literal")
        host = f"[{host}]"
    elif not _HOST.fullmatch(host):
        raise ValueError("origin host is not a valid host name")
    suffix = "" if port is None or port == DEFAULT_PORTS[scheme] else f":{port}"
    return f"{scheme}://{host}{suffix}"


def split_origin(origin: str) -> tuple[str, str, int]:
    """``(scheme, host, port)`` of a canonical origin; an IPv6 host keeps its brackets.

    The port is the explicit one or the default of the scheme.
    """
    parts = urlsplit(origin)
    host = parts.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    port = parts.port if parts.port is not None else DEFAULT_PORTS[parts.scheme]
    return parts.scheme, host, port
