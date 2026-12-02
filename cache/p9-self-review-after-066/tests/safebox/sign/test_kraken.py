"""Kraken encoded postData and every normative endpointPath form, no nonce owner."""

import base64
import hashlib
import hmac

import pytest

from tests.safebox.sign import hmac_key, request
from trader_safebox.sign import SigningRefusedError, kraken


@pytest.mark.parametrize(
    ("path", "mode", "expected"),
    [
        ("/derivatives/api/v3/orderbook", kraken.PathMode.FULL, "/api/v3/orderbook"),
        ("/api/history/v3/account-log", kraken.PathMode.FULL, "/api/history/v3/account-log"),
        ("/api/history/v3/account-log", kraken.PathMode.SHORT, "/account-log"),
        ("/api/auth/v1/api-keys/v3/check", kraken.PathMode.FULL, "/api/auth/v1/api-keys/v3/check"),
        ("/api/auth/v1/api-keys/v3/check", kraken.PathMode.SHORT, "/api-keys/v3/check"),
    ],
)
def test_all_path_forms_literal(path: str, mode: kraken.PathMode, expected: str) -> None:
    assert kraken.endpoint_path(path, mode) == expected


@pytest.mark.parametrize(
    ("path", "constant", "mode", "expected"),
    [
        (
            "/derivatives/api/v3/orderbook",
            "KRAKEN_AUTH_PATH_FORM",
            kraken.PathMode.FULL,
            "/api/v3/orderbook",
        ),
        (
            "/api/history/v3/account-log",
            "KRAKEN_HISTORY_PATH_FORM",
            kraken.PathMode.FULL,
            "/api/history/v3/account-log",
        ),
        (
            "/api/history/v3/account-log",
            "KRAKEN_HISTORY_PATH_FORM",
            kraken.PathMode.SHORT,
            "/account-log",
        ),
        (
            "/api/auth/v1/api-keys/v3/check",
            "KRAKEN_AUTH_PATH_FORM",
            kraken.PathMode.FULL,
            "/api/auth/v1/api-keys/v3/check",
        ),
        (
            "/api/auth/v1/api-keys/v3/check",
            "KRAKEN_AUTH_PATH_FORM",
            kraken.PathMode.SHORT,
            "/api-keys/v3/check",
        ),
    ],
)
def test_authent_binds_exact_encoded_bytes_and_safe_box_service_constant(
    path: str, constant: str, mode: kraken.PathMode, expected: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(kraken, constant, mode)
    key = hmac_key()
    original = request(path=path, query="greeting=hello%20world")
    result = kraken.sign(original, key, nonce=1415957147987)
    digest = hashlib.sha256(("greeting=hello%20world1415957147987" + expected).encode()).digest()
    want = base64.b64encode(
        hmac.new(b"SI4-public-synthetic-key", digest, hashlib.sha512).digest()
    ).decode()
    assert dict(result.headers)["Authent"] == want
    assert dict(result.headers)["Nonce"] == "1415957147987"
    wrong = hashlib.sha256(("greeting=hello world1415957147987" + expected).encode()).digest()
    assert (
        want
        != base64.b64encode(
            hmac.new(b"SI4-public-synthetic-key", wrong, hashlib.sha512).digest()
        ).decode()
    )
    key.close()


def test_unrecognized_path_never_signed() -> None:
    key = hmac_key()
    with pytest.raises(SigningRefusedError):
        kraken.sign(request(path="/unrecognized"), key, nonce=10)
    key.close()
