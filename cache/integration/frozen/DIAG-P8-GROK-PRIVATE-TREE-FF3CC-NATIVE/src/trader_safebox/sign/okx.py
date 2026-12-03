"""SI4 OKX ISO8601 milliseconds + method + requestPath + exact body."""

import base64
from datetime import UTC, datetime, timedelta

from trader_safebox.sign import SignedRequest, SigningRefusedError, integer, signed, snapshot
from trader_safebox.vault.keys import HmacSigningKey
from trader_safebox.venues.common import CanonicalRequest


def timestamp(timestamp_ms: int) -> str:
    integer(timestamp_ms)
    seconds, milliseconds = divmod(timestamp_ms, 1000)
    try:
        value = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(seconds=seconds)
    except (OverflowError, ValueError):
        raise SigningRefusedError from None
    return value.strftime("%Y-%m-%dT%H:%M:%S") + f".{milliseconds:03d}Z"


def sign(request: CanonicalRequest, key: HmacSigningKey, *, timestamp_ms: int) -> SignedRequest:
    current = snapshot(request)
    if type(key) is not HmacSigningKey:
        raise SigningRefusedError
    stamp, key_id, phrase = timestamp(timestamp_ms), key.api_key_id, key.passphrase()
    path = current.path + (("?" + current.query) if current.query else "")
    payload = (stamp + current.method + path).encode("ascii") + current.body
    signature = base64.b64encode(key.sign(payload)).decode("ascii")
    return signed(
        current,
        (
            ("OK-ACCESS-KEY", key_id),
            ("OK-ACCESS-SIGN", signature),
            ("OK-ACCESS-TIMESTAMP", stamp),
            ("OK-ACCESS-PASSPHRASE", phrase),
        ),
    )
