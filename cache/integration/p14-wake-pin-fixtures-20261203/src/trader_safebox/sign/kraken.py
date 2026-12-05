"""SI4 Kraken Authent over exact postData+nonce+endpointPath (QR2-11)."""

import base64
import hashlib
from enum import StrEnum

from trader_safebox.sign import SignedRequest, SigningRefusedError, integer, signed, snapshot
from trader_safebox.vault.keys import HmacSigningKey
from trader_safebox.venues.common import CanonicalRequest


class PathMode(StrEnum):
    FULL = "FULL"
    SHORT = "SHORT"


# SafeBox release constants, not a Core/user per-request flag (KR15/U-KR-2).
KRAKEN_HISTORY_PATH_FORM = PathMode.FULL
KRAKEN_AUTH_PATH_FORM = PathMode.FULL


def endpoint_path(path: str, mode: PathMode) -> str:
    if type(mode) is not PathMode:
        raise SigningRefusedError
    if path.startswith("/derivatives/api/v3/"):
        return path.removeprefix("/derivatives")
    if path.startswith(("/api/history/v3/", "/api/auth/v1/")):
        prefix = "/api/history/v3" if path.startswith("/api/history/v3/") else "/api/auth/v1"
        return path if mode is PathMode.FULL else path.removeprefix(prefix)
    raise SigningRefusedError


def sign(request: CanonicalRequest, key: HmacSigningKey, *, nonce: int) -> SignedRequest:
    current = snapshot(request)
    if type(key) is not HmacSigningKey:
        raise SigningRefusedError
    value = integer(nonce)
    path_mode = (
        KRAKEN_HISTORY_PATH_FORM
        if current.path.startswith("/api/history/v3/")
        else KRAKEN_AUTH_PATH_FORM
    )
    # SI2 already selected query/form encoding; never re-encode the preimage.
    post_data = current.query.encode("ascii") + current.body
    digest = hashlib.sha256(
        post_data + value.encode("ascii") + endpoint_path(current.path, path_mode).encode("ascii")
    ).digest()
    signature = base64.b64encode(key.sign(digest, sha512=True)).decode("ascii")
    return signed(current, (("APIKey", key.api_key_id), ("Authent", signature), ("Nonce", value)))
