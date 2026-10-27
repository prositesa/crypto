"""SI4 authentication assembly only; SI2 builders and SI5 own admission/provenance.

A public CanonicalRequest constructor is not authentication. SI5 must rebuild
and bind it to the actual allow-list, peer, clock, key and gate transaction.
This module sends nothing and contains no private crypto objects.
"""

from dataclasses import dataclass, replace

from trader_safebox.si.common import CanonicalRequest, canonical_query

_MAX_UINT64 = 2**64 - 1
_AUTH_HEADERS = frozenset({"authorization", "x-mbx-apikey", "x-bapi-api-key", "x-bapi-sign", "x-bapi-sign-type", "x-bapi-timestamp", "x-bapi-recv-window", "ok-access-key", "ok-access-sign", "ok-access-passphrase", "ok-access-timestamp", "apikey", "authent", "nonce"})


class SigningRefusedError(ValueError):
    def __init__(self) -> None:
        super().__init__("SIGNING_REFUSED")


@dataclass(frozen=True, slots=True, repr=False)
class SignedRequest:
    method: str
    host: str
    path: str
    query: str
    body: bytes
    headers: tuple[tuple[str, str], ...]

    def __repr__(self) -> str:
        return "SignedRequest(***)"

    def __str__(self) -> str:
        return "SignedRequest(***)"


def snapshot(value: CanonicalRequest) -> CanonicalRequest:
    if type(value) is not CanonicalRequest:
        raise SigningRefusedError
    if any(type(text) is not str for text in (value.method, value.host, value.path, value.query, value.segment, value.pool)) or type(value.body) is not bytes or type(value.nonsecret_headers) is not tuple:
        raise SigningRefusedError
    try:
        (value.query.encode("ascii"), value.path.encode("ascii"))
        valid = all(type(row) is tuple and len(row) == 2 and all(type(part) is str and "\r" not in part and "\n" not in part for part in row) and row[0].casefold() not in _AUTH_HEADERS for row in value.nonsecret_headers)
    except (ValueError, TypeError):
        valid = False
    if not valid:
        raise SigningRefusedError
    return replace(value)


def integer(value: int) -> str:
    if type(value) is not int or not 0 <= value <= _MAX_UINT64:
        raise SigningRefusedError
    return str(value)


def append_auth(original: str, fields: dict[str, str], *, forbidden: frozenset[str]) -> str:
    if any(part.split("=", 1)[0] in forbidden for part in original.split("&") if part):
        raise SigningRefusedError
    extra = canonical_query(fields)
    return original + ("&" if original else "") + extra


def signed(request: CanonicalRequest, headers: tuple[tuple[str, str], ...], *, query: str | None = None, body: bytes | None = None) -> SignedRequest:
    return SignedRequest(request.method, request.host, request.path, request.query if query is None else query, request.body if body is None else body, (*request.nonsecret_headers, *headers))
