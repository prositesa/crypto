"""SI4 Bybit timestamp+key+window+exact GET query/POST body authentication."""

import base64

from trader_safebox.sign import SignedRequest, SigningRefusedError, integer, signed, snapshot
from trader_safebox.vault.keys import HmacSigningKey, KeyAlgorithm, SigningKey
from trader_safebox.venues.common import CanonicalRequest


def sign(
    request: CanonicalRequest,
    key: SigningKey | HmacSigningKey,
    *,
    timestamp_ms: int,
    recv_window_ms: int,
) -> SignedRequest:
    current = snapshot(request)
    if (
        current.method not in ("GET", "POST")
        or (current.method == "GET" and current.body)
        or (current.method == "POST" and current.query)
    ):
        raise SigningRefusedError
    if (
        type(key) not in (SigningKey, HmacSigningKey)
        or type(recv_window_ms) is not int
        or recv_window_ms <= 0
    ):
        raise SigningRefusedError
    if type(key) is SigningKey and key.algorithm is not KeyAlgorithm.RSA_2048:
        raise SigningRefusedError
    stamp, window, key_id = integer(timestamp_ms), integer(recv_window_ms), key.api_key_id
    payload = (stamp + key_id + window).encode("ascii") + (
        current.query.encode("ascii") if current.method == "GET" else current.body
    )
    signature = key.sign(payload)
    value = (
        signature.hex()
        if type(key) is HmacSigningKey
        else base64.b64encode(signature).decode("ascii")
    )
    headers = (
        ("X-BAPI-API-KEY", key_id),
        ("X-BAPI-SIGN", value),
        ("X-BAPI-TIMESTAMP", stamp),
        ("X-BAPI-RECV-WINDOW", window),
        ("X-BAPI-SIGN-TYPE", "2"),
    )
    return signed(current, headers)
