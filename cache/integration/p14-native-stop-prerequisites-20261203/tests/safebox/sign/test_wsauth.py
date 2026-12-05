"""Published Kraken challenge KAT and bounded Bybit/OKX WS preimages."""

import base64
import hashlib
import hmac

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from tests.safebox.vault.test_writer_runtime import World, world
from trader_safebox.vault.keys import KeyAlgorithm, KeyManager

__all__ = ("world",)

from tests.safebox.sign import API_ID, hmac_key
from trader_safebox.sign import SigningRefusedError, wsauth


def test_kraken_official_challenge_known_answer() -> None:
    # Public DOC fixture, not an account credential: Kraken Sign challenge page.
    raw = base64.b64decode(
        "7zxMEF5p/Z8l2p2U7Ghv6x14Af+Fx+92tPgUdVQ748FOIrEoT9bgT+bTRfXc5pz8na+hL/QdrCVG7bh9KpT0eMTm"
    )
    key = hmac_key(raw)
    result = wsauth.kraken(key, challenge="c100b894-1729-464d-ace1-52dbce11db42")
    assert result == (
        API_ID,
        "4JEpF3ix66GA2B+ooK128Ift4XQVtc137N9yeg4Kqsn9PI0Kpzbysl9M1IeCEdjg0zl00wkVqcsnG4bmnlMb3A==",
    )
    key.close()


def test_bybit_hmac_auth_signs_get_realtime_expiry() -> None:
    key = hmac_key()
    want = hmac.new(
        b"SI4-public-synthetic-key", b"GET/realtime1700000000123", hashlib.sha256
    ).hexdigest()
    assert wsauth.bybit(key, expires_ms=1700000000123) == (API_ID, "1700000000123", want)
    key.close()


def test_okx_ws_uses_seconds_not_rest_iso_format() -> None:
    key = hmac_key(phrase=b"public-phrase")
    want = base64.b64encode(
        hmac.new(
            b"SI4-public-synthetic-key", b"1700000000GET/users/self/verify", hashlib.sha256
        ).digest()
    ).decode()
    assert wsauth.okx(key, timestamp_s=1700000000) == (API_ID, "public-phrase", "1700000000", want)
    key.close()


@pytest.mark.parametrize("challenge", ["", "non-ascii-\u00e9", "x" * 1025])
def test_challenge_shape_refuses(challenge: str) -> None:
    key = hmac_key()
    with pytest.raises(SigningRefusedError):
        wsauth.kraken(key, challenge=challenge)
    key.close()


def test_bybit_websocket_rsa_uses_same_native_vault_key(world: World) -> None:
    manager = KeyManager(world.vault, world.clock)
    public = manager.generate("bybit", KeyAlgorithm.RSA_2048)
    manager.set_api_key_id("bybit", API_ID)
    key = manager.signer("bybit")
    key_id, expires, signature = wsauth.bybit(key, expires_ms=1700000000123)
    assert key_id == API_ID
    assert expires == "1700000000123"
    verifier = load_pem_public_key(public.public_key_pem.encode())
    assert isinstance(verifier, RSAPublicKey)
    verifier.verify(
        base64.b64decode(signature),
        b"GET/realtime1700000000123",
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    key.close()
