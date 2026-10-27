"""SI4 Kraken Authent over exact postData+nonce+endpointPath (QR2-11)."""

import base64
import hashlib
from enum import StrEnum

from trader_safebox.si.common import CanonicalRequest
from trader_safebox.sign import SigningRefusedError, integer, signed, snapshot
from trader_safebox.vault.keys import HmacSigningKey


class PathMode(StrEnum):
    FULL = "FULL"
    SHORT = "SHORT"


def endpoint_path(path: str, mode: PathMode) -> str:
    if type(mode) is not PathMode:
        raise SigningRefusedError
    if path.startswith("/derivatives/api/v3/"):
        return path.removeprefix("/derivatives")
    if path.startswith(("/api/history/v3/", "/api/auth/v1/")):
        return path if mode is PathMode.FULL else "/" + path.rsplit("/", 1)[1]
    raise SigningRefusedError


def sign(request: CanonicalRequest, key: HmacSigningKey, *, nonce: int, path_mode: PathMode):
    current = snapshot(request)
    if type(key) is not HmacSigningKey:
        raise SigningRefusedError
    value = integer(nonce)
    # SI2 already selected query/form encoding; never re-encode the preimage.
    post_data = current.query.encode("ascii") + current.body
    digest = hashlib.sha256(post_data + value.encode("ascii") + endpoint_path(current.path, path_mode).encode("ascii")).digest()
    signature = base64.b64encode(key.sign(digest, sha512=True)).decode("ascii")
    return signed(current, (("APIKey", key.api_key_id), ("Authent", signature), ("Nonce", value)))
