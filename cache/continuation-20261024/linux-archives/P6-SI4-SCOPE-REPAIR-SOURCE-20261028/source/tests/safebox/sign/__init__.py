"""Synthetic SI4 fixtures; no account, transport, clock or admission evidence."""

from dataclasses import replace

from trader_safebox.vault.keys import HmacSigningKey
from trader_safebox.vault.secret import Secret
from trader_safebox.venues.common import CanonicalRequest, Kind

API_ID = "Ab1" * 21 + "x"


def request(
    *, method: str = "GET", path: str = "/fapi/v3/account", query: str = "", body: bytes = b""
) -> CanonicalRequest:
    return CanonicalRequest(
        method, "unit.example", path, query, body, (), None, "UNIT", Kind.READ, "UNIT", 1
    )


def hmac_key(
    secret: bytes = b"SI4-public-synthetic-key", *, phrase: bytes | None = None
) -> HmacSigningKey:
    return HmacSigningKey(Secret(secret), API_ID, None if phrase is None else Secret(phrase))


def changed(value: CanonicalRequest, **fields: object) -> CanonicalRequest:
    return replace(value, **fields)
