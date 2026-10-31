"""Exact Binance preimages with published HMAC example and standard Ed verifier."""

import base64
import hashlib
import hmac
from urllib.parse import parse_qsl

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from tests.safebox.sign import hmac_key, request
from tests.safebox.vault.test_writer_runtime import World, world
from trader_safebox.sign import SigningRefusedError, binance
from trader_safebox.vault.keys import KeyManager
from trader_safebox.venues import build_read
from trader_safebox.wire import Venue

__all__ = ("world",)


def test_binance_published_hmac_signed_string() -> None:
    key = hmac_key(b"2b5eb11e18796d12d88f13dc27dbbd02c2cc51ff7059765ed9821957d82bb4d9")
    original = request(
        query="symbol=BTCUSDT&side=BUY&type=LIMIT&quantity=1&price=9000&timeInForce=GTC"
    )
    result = binance.sign(original, key, timestamp_ms=1591702613943, recv_window_ms=5000)
    assert result.query == original.query + (
        "&recvWindow=5000&timestamp=1591702613943&signature="
        "3c661234138461fcc7a7d8746c6558c9842d4e10870d2ecbedf7777cad694af9"
    )
    assert original.query.endswith("timeInForce=GTC")
    key.close()


def test_real_si2_built_read_with_vault_ed25519_key(world: World) -> None:
    manager = KeyManager(world.vault, world.clock)
    public = manager.generate("binance")
    manager.set_api_key_id("binance", "A" * 64)
    key = manager.signer("binance")
    original = build_read(Venue.BINANCE, "USD_M", "/fapi/v3/account", {})
    result = binance.sign(original, key, timestamp_ms=1700000000123, recv_window_ms=5000)
    payload, signature = result.query.rsplit("&signature=", 1)
    decoded = dict(parse_qsl("signature=" + signature))["signature"]
    verifier = load_pem_public_key(public.public_key_pem.encode())
    assert isinstance(verifier, Ed25519PublicKey)
    verifier.verify(base64.b64decode(decoded), payload.encode())
    assert result.host == original.host
    assert result.path == original.path
    assert dict(result.headers)["X-MBX-APIKEY"] == "A" * 64
    assert original.query == ""
    key.close()


def test_mixed_form_and_query_signs_exact_concatenation_and_signature_last() -> None:
    key = hmac_key()
    original = request(method="POST", query="symbol=BTCUSDT", body=b"side=BUY")
    result = binance.sign(original, key, timestamp_ms=10, recv_window_ms=5000)
    body, signature = result.body.rsplit(b"&signature=", 1)
    assert body == b"side=BUY&recvWindow=5000&timestamp=10"
    assert (
        signature.decode()
        == hmac.new(
            b"SI4-public-synthetic-key", result.query.encode() + body, hashlib.sha256
        ).hexdigest()
    )
    key.close()


@pytest.mark.parametrize("field", ["timestamp", "recvWindow", "signature", "sign%61ture"])
def test_authentication_field_injection_is_refused(field: str) -> None:
    key = hmac_key()
    with pytest.raises(SigningRefusedError):
        binance.sign(request(query=field + "=injected"), key, timestamp_ms=10, recv_window_ms=5000)
    key.close()


@pytest.mark.parametrize("window", [True, 0, 60001])
def test_window_refusal(window: int) -> None:
    key = hmac_key()
    with pytest.raises(SigningRefusedError):
        binance.sign(request(), key, timestamp_ms=10, recv_window_ms=window)
    key.close()


@pytest.mark.parametrize("field", ["timestamp", "recvWindow", "signature", "sign%61ture"])
@pytest.mark.parametrize("location", ["body", "mixed-query"])
def test_form_and_mixed_query_reject_auth_injection(field: str, location: str) -> None:
    key = hmac_key()
    query, body = (
        ("", (field + "=injected").encode())
        if location == "body"
        else (field + "=injected", b"side=BUY")
    )
    with pytest.raises(SigningRefusedError):
        binance.sign(
            request(method="POST", query=query, body=body),
            key,
            timestamp_ms=10,
            recv_window_ms=5000,
        )
    key.close()
