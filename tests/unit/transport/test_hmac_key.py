"""The HMAC-SHA256 signing key (multi-venue plan MV5: "hex or base64 output, constant-time compare
in tests only").

Known answers, each from a published source and never computed by the code under test:

* RFC 4231 section 4.2 and 4.3 (HMAC-SHA-256 test cases 1 and 2), in hex; their base64 forms are
  the standard base64 of the same 32 bytes (RFC 4648 section 4).
* The Binance USD-M REST General Info HMAC example (the published sample secret, signed string and
  lower-case hex signature), the payload rule Bybit's HMAC uses too (lower-case hex, MV9).

Every comparison of a MAC is ``hmac.compare_digest``: the comparison lives here, the key itself
never compares.
"""

import ast
import base64
import copy
import hmac
import pickle
from pathlib import Path

import pytest

from trader.adapters.base.transport import Secret, SigningKey
from trader.adapters.base.transport import hmac_key as module
from trader.adapters.base.transport.hmac_key import HMAC_DIGEST, HmacOutput, HmacSha256Key

# Each case: the key, the data and the HMAC-SHA-256 in hex.
RFC4231 = [
    (
        chr(0x0B) * 20,
        b"Hi There",
        "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7",
    ),
    (
        "Jefe",
        b"what do ya want for nothing?",
        "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843",
    ),
]
RFC4231_BASE64 = [
    "sDRMYdjbOFNcqK/OrwvxK4gdwgDJgz2nJuk3bC4yz/c=",
    "W9zBRr9gdU5qBCQmCJV1x1oAPwidJzmDnexYuWTsOEM=",
]
DOC_SECRET = "2b5eb11e18796d12d88f13dc27dbbd02c2cc51ff7059765ed9821957d82bb4d9"
DOC_SIGNED_STRING = (
    "symbol=BTCUSDT&side=BUY&type=LIMIT&quantity=1&price=9000&timeInForce=GTC"
    "&recvWindow=5000&timestamp=1591702613943"
)
DOC_SIGNATURE = "3c661234138461fcc7a7d8746c6558c9842d4e10870d2ecbedf7777cad694af9"


def same(left: str, right: str) -> bool:
    """Constant-time equality of two MAC texts (the plan: compare in tests only)."""
    return hmac.compare_digest(left.encode("ascii"), right.encode("ascii"))


@pytest.mark.parametrize(("key", "data", "expected"), RFC4231, ids=["case-1", "case-2"])
def test_the_hex_output_is_the_rfc_4231_answer(key: str, data: bytes, expected: str) -> None:
    signature = HmacSha256Key(Secret(key), HmacOutput.HEX).sign(data)
    assert same(signature, expected)
    assert signature == signature.lower()
    assert len(signature) == 64


@pytest.mark.parametrize(
    ("case", "expected"), list(zip(RFC4231, RFC4231_BASE64, strict=True)), ids=["case-1", "case-2"]
)
def test_the_base64_output_is_the_same_mac_in_base64(
    case: tuple[str, bytes, str], expected: str
) -> None:
    key, data, hex_answer = case
    signature = HmacSha256Key(Secret(key), HmacOutput.BASE64).sign(data)
    assert same(signature, expected)
    assert base64.b64decode(signature, validate=True) == bytes.fromhex(hex_answer)
    assert len(signature) == 44


def test_the_published_binance_hmac_example_is_reproduced() -> None:
    signature = HmacSha256Key(Secret(DOC_SECRET), HmacOutput.HEX).sign(
        DOC_SIGNED_STRING.encode("ascii")
    )
    assert same(signature, DOC_SIGNATURE)


def test_hex_and_base64_are_not_swapped() -> None:
    key, data, hex_answer = RFC4231[1]
    hex_text = HmacSha256Key(Secret(key), HmacOutput.HEX).sign(data)
    base64_text = HmacSha256Key(Secret(key), HmacOutput.BASE64).sign(data)
    assert not same(hex_text, base64_text)
    assert same(hex_text, hex_answer)
    assert HmacSha256Key(Secret(key), HmacOutput.BASE64).output is HmacOutput.BASE64


def test_the_secret_is_read_as_utf8() -> None:
    secret = "sécret-ключ-秘密"  # synthetic; the venues document UTF-8 bytes of the secret text
    signature = HmacSha256Key(Secret(secret), HmacOutput.HEX).sign(b"payload")
    expected = hmac.new(secret.encode("utf-8"), b"payload", "sha256").hexdigest()
    assert same(signature, expected)


def test_it_is_a_signing_key_of_the_request_signer() -> None:
    key: SigningKey = HmacSha256Key(Secret(DOC_SECRET), HmacOutput.HEX)  # mypy: structural
    assert same(key.sign(DOC_SIGNED_STRING.encode("ascii")), DOC_SIGNATURE)


@pytest.mark.parametrize("secret", [DOC_SECRET, b"raw", None, 1])
def test_the_secret_must_be_a_secret_object(secret: object) -> None:
    with pytest.raises(TypeError, match="Secret"):
        HmacSha256Key(secret, HmacOutput.HEX)  # type: ignore[arg-type]


@pytest.mark.parametrize("output", ["HEX", "hex", None, 0])
def test_the_output_must_be_a_member(output: object) -> None:
    with pytest.raises(TypeError, match="HmacOutput"):
        HmacSha256Key(Secret(DOC_SECRET), output)  # type: ignore[arg-type]


@pytest.mark.parametrize("payload", ["text", bytearray(b"x"), memoryview(b"x"), None])
def test_the_payload_must_be_bytes(payload: object) -> None:
    key = HmacSha256Key(Secret(DOC_SECRET), HmacOutput.HEX)
    with pytest.raises(TypeError, match="bytes"):
        key.sign(payload)  # type: ignore[arg-type]


def test_no_key_material_in_repr_str_or_a_pickle() -> None:
    key = HmacSha256Key(Secret(DOC_SECRET), HmacOutput.BASE64)
    assert repr(key) == "HmacSha256Key(***)"
    assert DOC_SECRET not in str(key)
    with pytest.raises(TypeError):
        pickle.dumps(key)
    assert DOC_SECRET not in repr(copy.copy(key))


def test_the_module_only_signs() -> None:
    """No compare, no verify, no payload rule: the MAC and its text form, nothing else."""
    assert HMAC_DIGEST == "sha256"
    assert [member.value for member in HmacOutput] == ["HEX", "BASE64"]
    assert {name for name in vars(HmacSha256Key) if not name.startswith("_")} == {"output", "sign"}
    source = Path(module.__file__).read_text(encoding="utf-8")
    calls = {
        node.func.attr
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert "compare_digest" not in calls
    assert "digest" in calls
