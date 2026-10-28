"""OKX documented sign-string order; integer UTC timestamp formatting."""

import base64
import hashlib
import hmac

import pytest

from tests.safebox.sign import hmac_key, request
from trader_safebox.sign import SigningRefusedError, okx


@pytest.mark.parametrize(
    ("milliseconds", "expected"),
    [(0, "1970-01-01T00:00:00.000Z"), (1607405621003, "2020-12-08T05:33:41.003Z")],
)
def test_timestamp_exact_millisecond_iso8601(milliseconds: int, expected: str) -> None:
    assert okx.timestamp(milliseconds) == expected


def test_doc_sign_string_keeps_query_then_exact_body() -> None:
    key = hmac_key(b"public-okx-doc-test-secret", phrase=b"public-passphrase")
    original = request(path="/api/v5/account/balance", query="ccy=BTC")
    result = okx.sign(original, key, timestamp_ms=1607405621003)
    payload = b"2020-12-08T05:33:41.003ZGET/api/v5/account/balance?ccy=BTC"
    assert (
        dict(result.headers)["OK-ACCESS-SIGN"]
        == base64.b64encode(
            hmac.new(b"public-okx-doc-test-secret", payload, hashlib.sha256).digest()
        ).decode()
    )
    assert dict(result.headers)["OK-ACCESS-PASSPHRASE"] == "public-passphrase"
    assert result.query == original.query
    assert result.body == b""
    assert "public-passphrase" not in repr(result)
    key.close()


@pytest.mark.parametrize("value", [True, -1, 2**64])
def test_timestamp_refuses_non_native_or_out_of_range(value: int) -> None:
    with pytest.raises(SigningRefusedError):
        okx.timestamp(value)
