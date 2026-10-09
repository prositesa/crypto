"""RSA signing of READ requests: the second path of RD-Q-28 (F11), research/binance.md BX-SEC-02.

BX-SEC-02 (VERIFIED against the REST General Info page): RSA keys are supported in PKCS#8, the
signature is RSASSA-PKCS1-v1_5 over SHA-256, base64, then URL-encoded. Why this file exists: the
Ed25519 signature may be refused by ``fapi`` REST (BX-SEC-03, BX-PROBE-14 REQUIRES_VERIFICATION),
and a ``-1022`` on the user's first signed read must be answered by another key, not another
release.

Evidence used, and its limits:

* The signature is checked three ways: with the public key through ``cryptography`` (which also
  proves it is not PSS and not another digest); by an independent computation of RFC 8017
  section 8.2.1 and 9.2 written out below with ``pow`` and ``hashlib`` (a known-answer check that
  does not use the library's padding code); and through ``RequestSigner`` end to end, where the
  wire form is decoded again and verified.
* NOT proven: that the exchange accepts the signature. Nothing here talks to it.
"""

import base64
import hashlib
from urllib.parse import unquote

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
)

from trader.adapters.base.transport import (
    Ed25519SigningKey,
    HttpRequest,
    RequestSigner,
    Secret,
)
from trader.adapters.base.transport.signing import RSA_MIN_KEY_BITS, RsaSigningKey

ORIGIN = "https://fapi.binance.com"
API_KEY = "test-api-key-not-a-credential-0123456789abcdef"
TIMESTAMP_MS = 1_591_702_613_943
PUBLIC_EXPONENT = 65_537
KEY_BITS = 2_048
BELOW_MINIMUM_BITS = 1_024
# RFC 8017 section 9.2, note 1: the DER DigestInfo prefix of SHA-256.
SHA256_DIGEST_INFO = bytes.fromhex("3031300d060960864801650304020105000420")
PAYLOAD = b"symbol=BTCUSDT&recvWindow=5000&timestamp=1591702613943"


@pytest.fixture(scope="module")
def private_key() -> rsa.RSAPrivateKey:
    """One RSA-2048 key for the module (generation takes a moment)."""
    return rsa.generate_private_key(public_exponent=PUBLIC_EXPONENT, key_size=KEY_BITS)


class FixedTime:
    def signing_timestamp_ms(self) -> int:
        return TIMESTAMP_MS


def emsa_pkcs1_v1_5_sha256(message: bytes, em_len: int) -> bytes:
    """RFC 8017 section 9.2 for SHA-256, written out: 00 01 FF..FF 00 DigestInfo || hash."""
    digest_info = SHA256_DIGEST_INFO + hashlib.sha256(message).digest()
    padding_length = em_len - len(digest_info) - 3
    return b"\x00\x01" + b"\xff" * padding_length + b"\x00" + digest_info


def independent_signature(key: rsa.RSAPrivateKey, message: bytes) -> bytes:
    """RFC 8017 section 8.2.1 RSASSA-PKCS1-V1_5-SIGN by the private exponent; no library padding."""
    numbers = key.private_numbers()
    modulus = numbers.public_numbers.n
    length = (modulus.bit_length() + 7) // 8
    encoded = int.from_bytes(emsa_pkcs1_v1_5_sha256(message, length), "big")
    return pow(encoded, numbers.d, modulus).to_bytes(length, "big")


def signed(key: rsa.RSAPrivateKey) -> HttpRequest:
    request = HttpRequest(origin=ORIGIN, path="/fapi/v3/account", query=(("symbol", "BTCUSDT"),))
    signer = RequestSigner(RsaSigningKey(key), Secret(API_KEY), FixedTime(), 5_000)
    return signer.sign(request)


# --- the primitive ---------------------------------------------------------------------------


def test_the_signature_equals_an_independent_rfc_8017_computation(
    private_key: rsa.RSAPrivateKey,
) -> None:
    for message in (b"", b"a", PAYLOAD, b"x" * 1_000):
        produced = base64.b64decode(RsaSigningKey(private_key).sign(message))
        assert produced == independent_signature(private_key, message), message[:12]


def test_the_signature_is_pkcs1_v1_5_with_sha256_and_nothing_else(
    private_key: rsa.RSAPrivateKey,
) -> None:
    public = private_key.public_key()
    signature = base64.b64decode(RsaSigningKey(private_key).sign(PAYLOAD))
    public.verify(signature, PAYLOAD, padding.PKCS1v15(), hashes.SHA256())
    with pytest.raises(InvalidSignature):
        public.verify(signature, PAYLOAD + b"x", padding.PKCS1v15(), hashes.SHA256())
    with pytest.raises(InvalidSignature):
        public.verify(signature, PAYLOAD, padding.PKCS1v15(), hashes.SHA1())  # noqa: S303
    with pytest.raises(InvalidSignature):
        public.verify(signature, PAYLOAD, padding.PKCS1v15(), hashes.SHA512())
    with pytest.raises(InvalidSignature):
        public.verify(
            signature,
            PAYLOAD,
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.AUTO),
            hashes.SHA256(),
        )


def test_the_signature_is_the_base64_of_one_modulus_length_and_is_repeatable(
    private_key: rsa.RSAPrivateKey,
) -> None:
    key = RsaSigningKey(private_key)
    first = key.sign(PAYLOAD)
    assert first == key.sign(PAYLOAD)  # PKCS#1 v1.5 is deterministic: no salt
    raw = base64.b64decode(first, validate=True)
    assert len(raw) == KEY_BITS // 8
    assert first.isascii()
    assert key.sign(PAYLOAD + b"1") != first


# --- loading ---------------------------------------------------------------------------------


def test_the_documented_pkcs8_forms_load_and_sign_the_same(private_key: rsa.RSAPrivateKey) -> None:
    der = private_key.private_bytes(Encoding.DER, PrivateFormat.PKCS8, NoEncryption())
    pem = private_key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    expected = RsaSigningKey(private_key).sign(PAYLOAD)
    assert RsaSigningKey.from_pkcs8_der(der).sign(PAYLOAD) == expected
    assert RsaSigningKey.from_pkcs8_pem(pem).sign(PAYLOAD) == expected


def test_a_key_that_is_not_rsa_is_a_type_error() -> None:
    ed_der = Ed25519PrivateKey.generate().private_bytes(
        Encoding.DER, PrivateFormat.PKCS8, NoEncryption()
    )
    ec_pem = ec.generate_private_key(ec.SECP256R1()).private_bytes(
        Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()
    )
    with pytest.raises(TypeError, match="not an RSA"):
        RsaSigningKey.from_pkcs8_der(ed_der)
    with pytest.raises(TypeError, match="not an RSA"):
        RsaSigningKey.from_pkcs8_pem(ec_pem)


def test_data_that_is_not_a_private_key_is_a_value_error() -> None:
    with pytest.raises(ValueError):  # noqa: PT011 - the library's own message is not stable
        RsaSigningKey.from_pkcs8_der(b"not der")
    with pytest.raises(ValueError):  # noqa: PT011
        RsaSigningKey.from_pkcs8_pem(b"-----BEGIN PRIVATE KEY-----\nnot a key\n")


def test_a_key_below_the_minimum_size_is_refused_not_used() -> None:
    weak = rsa.generate_private_key(public_exponent=PUBLIC_EXPONENT, key_size=BELOW_MINIMUM_BITS)
    assert BELOW_MINIMUM_BITS < RSA_MIN_KEY_BITS
    with pytest.raises(ValueError, match="at least 2048 bits"):
        RsaSigningKey(weak)
    der = weak.private_bytes(Encoding.DER, PrivateFormat.PKCS8, NoEncryption())
    with pytest.raises(ValueError, match="at least 2048 bits"):
        RsaSigningKey.from_pkcs8_der(der)


def test_the_key_object_never_shows_or_exposes_the_key(private_key: rsa.RSAPrivateKey) -> None:
    key = RsaSigningKey(private_key)
    assert repr(key) == "RsaSigningKey(***)"
    assert str(key) == "RsaSigningKey(***)"
    assert not hasattr(key, "__dict__")
    modulus_hex = format(private_key.public_key().public_numbers().n, "x")
    private_hex = format(private_key.private_numbers().d, "x")
    assert modulus_hex not in repr(key)
    assert private_hex not in repr(key)


# --- through the request signer, as the documented flow ---------------------------------------


def test_a_signed_read_carries_a_signature_that_verifies_over_the_transmitted_string(
    private_key: rsa.RSAPrivateKey,
) -> None:
    request = signed(private_key)
    query = request.target().split("?", 1)[1]
    payload, _, wire_signature = query.rpartition("&signature=")
    assert payload == f"symbol=BTCUSDT&recvWindow=5000&timestamp={TIMESTAMP_MS}"
    # base64 then URL-encode (BX-SEC-02): 256 bytes always end in '==', so '%3D%3D' is certain.
    assert wire_signature.endswith("%3D%3D")
    assert "=" not in wire_signature
    assert "+" not in wire_signature
    assert "/" not in wire_signature
    raw = base64.b64decode(unquote(wire_signature), validate=True)
    private_key.public_key().verify(
        raw, payload.encode("ascii"), padding.PKCS1v15(), hashes.SHA256()
    )
    assert raw == independent_signature(private_key, payload.encode("ascii"))


def test_the_signature_is_the_last_parameter_and_the_key_header_is_set(
    private_key: rsa.RSAPrivateKey,
) -> None:
    request = signed(private_key)
    names = [name for name, _ in request.query]
    assert names == ["symbol", "recvWindow", "timestamp", "signature"]
    assert [name for name, _ in request.headers] == ["X-MBX-APIKEY"]
    assert API_KEY not in repr(request)
    assert API_KEY not in request.describe()


def test_the_rsa_and_the_ed25519_flows_differ_only_in_the_key(
    private_key: rsa.RSAPrivateKey,
) -> None:
    base = HttpRequest(origin=ORIGIN, path="/fapi/v3/account", query=(("symbol", "BTCUSDT"),))
    rsa_target = (
        RequestSigner(RsaSigningKey(private_key), Secret(API_KEY), FixedTime(), 5_000)
        .sign(base)
        .target()
    )
    ed_target = (
        RequestSigner(
            Ed25519SigningKey(Ed25519PrivateKey.generate()), Secret(API_KEY), FixedTime(), 5_000
        )
        .sign(base)
        .target()
    )
    assert rsa_target.rpartition("&signature=")[0] == ed_target.rpartition("&signature=")[0]
    assert rsa_target.rpartition("&signature=")[2] != ed_target.rpartition("&signature=")[2]
