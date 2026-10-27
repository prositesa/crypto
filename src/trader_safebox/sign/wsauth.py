"""SI4 bounded private-stream authentication values, never a connection/admission."""

import base64
import hashlib

from trader_safebox.sign import SigningRefusedError, integer
from trader_safebox.vault.keys import HmacSigningKey, KeyAlgorithm, SigningKey


_MAX_CHALLENGE = 1024


def bybit(key: SigningKey | HmacSigningKey, *, expires_ms: int) -> tuple[str, str, str]:
    if type(key) not in (SigningKey, HmacSigningKey) or (
        type(key) is SigningKey and key.algorithm is not KeyAlgorithm.RSA_2048
    ):
        raise SigningRefusedError
    expires = integer(expires_ms)
    value = key.sign(("GET/realtime" + expires).encode("ascii"))
    signature = (
        value.hex() if type(key) is HmacSigningKey else base64.b64encode(value).decode("ascii")
    )
    return key.api_key_id, expires, signature


def okx(key: HmacSigningKey, *, timestamp_s: int) -> tuple[str, str, str, str]:
    if type(key) is not HmacSigningKey:
        raise SigningRefusedError
    stamp = integer(timestamp_s)
    value = key.sign((stamp + "GET/users/self/verify").encode("ascii"))
    return key.api_key_id, key.passphrase(), stamp, base64.b64encode(value).decode("ascii")


def kraken(key: HmacSigningKey, *, challenge: str) -> tuple[str, str]:
    if (
        type(key) is not HmacSigningKey
        or type(challenge) is not str
        or not 0 < len(challenge) <= _MAX_CHALLENGE
        or not challenge.isascii()
    ):
        raise SigningRefusedError
    value = key.sign(hashlib.sha256(challenge.encode("ascii")).digest(), sha512=True)
    return key.api_key_id, base64.b64encode(value).decode("ascii")
