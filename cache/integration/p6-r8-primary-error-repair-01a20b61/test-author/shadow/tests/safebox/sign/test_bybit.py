"""Bybit V5 DOC preimage examples and actual RSA PKCS1v15 verification."""

import base64
import hashlib
import hmac

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from tests.safebox.sign import API_ID, hmac_key, request
from tests.safebox.vault.test_writer_runtime import World, world
from trader_safebox.sign import SigningRefusedError, bybit
from trader_safebox.vault.keys import KeyAlgorithm, KeyManager

__all__ = ("world",)


@pytest.mark.parametrize(
    ("method", "query", "body", "suffix"),
    [
        (
            "GET",
            "category=option&symbol=BTC-29JUL22-25000-C",
            b"",
            b"category=option&symbol=BTC-29JUL22-25000-C",
        ),
        ("POST", "", b'{"category": "option"}', b'{"category": "option"}'),
    ],
)
def test_doc_exact_preimage_and_hmac(method: str, query: str, body: bytes, suffix: bytes) -> None:
    key = hmac_key()
    result = bybit.sign(
        request(method=method, query=query, body=body),
        key,
        timestamp_ms=1658384314791,
        recv_window_ms=5000,
    )
    headers = dict(result.headers)
    want = hmac.new(
        b"SI4-public-synthetic-key",
        ("1658384314791" + API_ID + "5000").encode() + suffix,
        hashlib.sha256,
    ).hexdigest()
    assert headers["X-BAPI-SIGN"] == want
    assert headers["X-BAPI-SIGN-TYPE"] == "2"
    assert result.body == body
    assert result.query == query
    key.close()


def test_rsa_uses_pkcs1v15_sha256_not_pss(world: World) -> None:
    manager = KeyManager(world.vault, world.clock)
    public = manager.generate("bybit", KeyAlgorithm.RSA_2048)
    manager.set_api_key_id("bybit", API_ID)
    key = manager.signer("bybit")
    result = bybit.sign(request(query="category=linear"), key, timestamp_ms=10, recv_window_ms=5000)
    signature = base64.b64decode(dict(result.headers)["X-BAPI-SIGN"])
    verifier = load_pem_public_key(public.public_key_pem.encode())
    assert isinstance(verifier, RSAPublicKey)
    payload = ("10" + API_ID + "5000category=linear").encode()
    verifier.verify(signature, payload, padding.PKCS1v15(), hashes.SHA256())
    with pytest.raises(InvalidSignature):
        verifier.verify(
            signature,
            payload,
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
            hashes.SHA256(),
        )
    key.close()


@pytest.mark.parametrize(
    ("method", "query", "body"), [("GET", "", b"{}"), ("POST", "x=1", b"{}"), ("DELETE", "", b"")]
)
def test_unsupported_preimage_shape_refuses(method: str, query: str, body: bytes) -> None:
    key = hmac_key()
    with pytest.raises(SigningRefusedError):
        bybit.sign(
            request(method=method, query=query, body=body),
            key,
            timestamp_ms=10,
            recv_window_ms=5000,
        )
    key.close()
