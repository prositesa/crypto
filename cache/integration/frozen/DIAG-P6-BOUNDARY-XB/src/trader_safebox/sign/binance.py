"""SI4 Binance exact query+body signing, signature last; no clock or send."""

import base64
from urllib.parse import unquote

from trader_safebox.sign import (
    SignedRequest,
    SigningRefusedError,
    append_auth,
    integer,
    signed,
    snapshot,
)
from trader_safebox.vault.keys import HmacSigningKey, SigningKey
from trader_safebox.venues.common import CanonicalRequest, canonical_query

_AUTH = frozenset({"timestamp", "recvWindow", "signature"})
_MAX_WINDOW_MS = 60000


def sign(
    request: CanonicalRequest,
    key: SigningKey | HmacSigningKey,
    *,
    timestamp_ms: int,
    recv_window_ms: int,
) -> SignedRequest:
    current = snapshot(request)
    if (
        type(key) not in (SigningKey, HmacSigningKey)
        or type(recv_window_ms) is not int
        or not 1 <= recv_window_ms <= _MAX_WINDOW_MS
    ):
        raise SigningRefusedError
    fields = {"timestamp": integer(timestamp_ms), "recvWindow": str(recv_window_ms)}
    key_id = key.api_key_id
    query, body = current.query, current.body
    if body:
        try:
            text = body.decode("ascii")
        except UnicodeError:
            raise SigningRefusedError from None
        body = append_auth(text, fields, forbidden=_AUTH).encode("ascii")
        if any(unquote(part.split("=", 1)[0]) in _AUTH for part in query.split("&") if part):
            raise SigningRefusedError
    else:
        query = append_auth(query, fields, forbidden=_AUTH)
    payload = query.encode("ascii") + body
    signature = key.sign(payload)
    text = (
        signature.hex()
        if type(key) is HmacSigningKey
        else base64.b64encode(signature).decode("ascii")
    )
    suffix = canonical_query({"signature": text})
    if body:
        body += b"&" + suffix.encode("ascii")
    else:
        query += "&" + suffix
    return signed(current, (("X-MBX-APIKEY", key_id),), query=query, body=body)
