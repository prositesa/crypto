"""Signing of READ requests (research/binance.md BX-SEC-01, BX-SEC-02, BX-TIME-01).

Evidence used, and its limits:

* RFC 8032 section 7.1 test vectors prove the Ed25519 primitive of the ``cryptography`` library
  (the signer adds nothing to it).
* The Binance General Info page publishes one HMAC example (secret, parameters, timestamp and
  signature, "DOC EXAMPLE" below). It is used with a TEST HMAC key to prove the payload rule
  independently of this package: the signed string is the transmitted query string, with
  ``recvWindow`` and ``timestamp`` before ``signature``, and ``signature`` last. The example is a
  documented order request; only its signed string is used, no endpoint is involved.
* NOT proven: that ``fapi`` REST accepts an Ed25519 signature (BX-SEC-03, BX-PROBE-14). This file
  proves what the signer produces, verified here with the public key; the exchange has never seen
  one.
"""

import base64
import hashlib
import hmac
import traceback
from urllib.parse import parse_qsl, unquote

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

from trader.adapters.base.transport import (
    API_KEY_HEADER,
    Base64SigningKey,
    Ed25519SigningKey,
    ExchangeTimeSource,
    HttpRequest,
    RequestSigner,
    Secret,
    SigningRefusedError,
)
from trader_domain.clock import NS_PER_MS, ClockOffsetEstimator, FakeTimeSource, ManualClock

ORIGIN = "https://fapi.binance.com"
API_KEY = "test-api-key-not-a-credential-0123456789abcdef"

# RFC 8032 section 7.1, TEST 1 and TEST 2.
RFC8032 = [
    (
        "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
        "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a",
        "",
        "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b",
    ),
    (
        "4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
        "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c",
        "72",
        "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00",
    ),
]

# DOC EXAMPLE: Binance USD-M REST General Info, "SIGNED Endpoint Examples", example 1 (HMAC).
# The secret is the page's published sample value, not a credential.
DOC_SECRET = "2b5eb11e18796d12d88f13dc27dbbd02c2cc51ff7059765ed9821957d82bb4d9"
DOC_PARAMS = (
    ("symbol", "BTCUSDT"),
    ("side", "BUY"),
    ("type", "LIMIT"),
    ("quantity", "1"),
    ("price", "9000"),
    ("timeInForce", "GTC"),
)
DOC_RECV_WINDOW = 5000
DOC_TIMESTAMP = 1591702613943
DOC_SIGNED_STRING = (
    "symbol=BTCUSDT&side=BUY&type=LIMIT&quantity=1&price=9000&timeInForce=GTC"
    "&recvWindow=5000&timestamp=1591702613943"
)
DOC_SIGNATURE = "3c661234138461fcc7a7d8746c6558c9842d4e10870d2ecbedf7777cad694af9"


class FixedTime:
    def __init__(self, value: int) -> None:
        self.value = value

    def signing_timestamp_ms(self) -> int:
        return self.value


class CountingTime:
    def __init__(self) -> None:
        self.calls = 0

    def signing_timestamp_ms(self) -> int:
        self.calls += 1
        return 1_700_000_000_000 + self.calls


class BrokenTime:
    def signing_timestamp_ms(self) -> int:
        raise RuntimeError("offset never measured: " + API_KEY)


class HmacHexKey:
    """TEST ONLY: the HMAC variant, to check the payload rule against the documented example."""

    def __init__(self, secret: str) -> None:
        self._secret = secret.encode("ascii")

    def sign(self, payload: bytes) -> str:
        return hmac.new(self._secret, payload, hashlib.sha256).hexdigest()


def read_request(**overrides: object) -> HttpRequest:
    fields: dict[str, object] = {"origin": ORIGIN, "path": "/fapi/v3/account"}
    fields.update(overrides)
    return HttpRequest(**fields)  # type: ignore[arg-type]


def generated_signer(
    time_source: object = None, recv_window_ms: int = 5000
) -> tuple[RequestSigner, Ed25519PrivateKey]:
    private = Ed25519PrivateKey.generate()
    signer = RequestSigner(
        Ed25519SigningKey(private),
        Secret(API_KEY),
        time_source or FixedTime(DOC_TIMESTAMP),  # type: ignore[arg-type]
        recv_window_ms,
    )
    return signer, private


def split_target(request: HttpRequest) -> tuple[str, str]:
    """(signed payload, signature as it is on the wire) from a signed request's target."""
    query = request.target().split("?", 1)[1]
    payload, _, signature = query.rpartition("&signature=")
    return payload, signature


# --- the primitive ---------------------------------------------------------------------------


@pytest.mark.parametrize(("secret", "public", "message", "signature"), RFC8032)
def test_ed25519_matches_the_rfc_8032_vectors(
    secret: str, public: str, message: str, signature: str
) -> None:
    key = Ed25519SigningKey.from_private_bytes(bytes.fromhex(secret))
    produced = base64.b64decode(key.sign(bytes.fromhex(message)))
    assert produced.hex() == signature
    private = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(secret))
    assert private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex() == public


def test_signatures_are_deterministic_base64_of_64_bytes() -> None:
    key = Ed25519SigningKey(Ed25519PrivateKey.generate())
    first = key.sign(b"payload")
    assert first == key.sign(b"payload")
    assert first != key.sign(b"payload2")
    assert len(base64.b64decode(first, validate=True)) == 64


def test_a_signing_key_never_shows_its_material() -> None:
    private = Ed25519PrivateKey.generate()
    raw = private.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    key = Ed25519SigningKey(private)
    assert repr(key) == "Ed25519SigningKey(***)"
    assert raw.hex() not in repr(key)
    assert raw.hex() not in str(key)


def test_loaders_accept_ed25519_pkcs8_only() -> None:
    private = Ed25519PrivateKey.generate()
    der = private.private_bytes(Encoding.DER, PrivateFormat.PKCS8, NoEncryption())
    pem = private.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    expected = Ed25519SigningKey(private).sign(b"x")
    assert Ed25519SigningKey.from_pkcs8_der(der).sign(b"x") == expected
    assert Ed25519SigningKey.from_pkcs8_pem(pem).sign(b"x") == expected
    with pytest.raises(ValueError, match=r"32 bytes|key"):
        Ed25519SigningKey.from_private_bytes(b"short")
    with pytest.raises(ValueError, match=r".*"):
        Ed25519SigningKey.from_pkcs8_der(b"not der")


def test_a_non_ed25519_key_is_refused() -> None:
    pem = ec.generate_private_key(ec.SECP256R1()).private_bytes(
        Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()
    )
    with pytest.raises(TypeError, match="Ed25519"):
        Ed25519SigningKey.from_pkcs8_pem(pem)


# --- the payload rule, against the documented example ----------------------------------------


def test_the_signed_string_is_the_transmitted_string_as_in_the_documented_example() -> None:
    signer = RequestSigner(
        HmacHexKey(DOC_SECRET), Secret(API_KEY), FixedTime(DOC_TIMESTAMP), DOC_RECV_WINDOW
    )
    signed = signer.sign(read_request(path="/fapi/v1/example", query=DOC_PARAMS))
    payload, signature = split_target(signed)
    assert payload == DOC_SIGNED_STRING
    assert signature == DOC_SIGNATURE
    assert signed.target() == f"/fapi/v1/example?{DOC_SIGNED_STRING}&signature={DOC_SIGNATURE}"


def test_the_documented_example_would_fail_if_the_order_or_encoding_changed() -> None:
    """Guards the guard: a different order or a changed parameter gives a different signature."""
    signer = RequestSigner(
        HmacHexKey(DOC_SECRET), Secret(API_KEY), FixedTime(DOC_TIMESTAMP), DOC_RECV_WINDOW
    )
    reordered = signer.sign(read_request(path="/x", query=tuple(reversed(DOC_PARAMS))))
    assert split_target(reordered)[1] != DOC_SIGNATURE
    other_time = RequestSigner(
        HmacHexKey(DOC_SECRET), Secret(API_KEY), FixedTime(DOC_TIMESTAMP + 1), DOC_RECV_WINDOW
    ).sign(read_request(path="/x", query=DOC_PARAMS))
    assert split_target(other_time)[1] != DOC_SIGNATURE


# --- Ed25519 end to end ----------------------------------------------------------------------


def test_an_ed25519_signed_read_verifies_with_the_public_key() -> None:
    signer, private = generated_signer()
    signed = signer.sign(read_request(query=(("symbol", "BTCUSDT"), ("note", "a b&c"))))
    payload, wire_signature = split_target(signed)
    assert payload == "symbol=BTCUSDT&note=a%20b%26c&recvWindow=5000&timestamp=1591702613943"
    raw = base64.b64decode(unquote(wire_signature), validate=True)
    private.public_key().verify(raw, payload.encode("ascii"))  # raises InvalidSignature if wrong


def test_signature_is_last_and_recv_window_then_timestamp_follow_the_callers_parameters() -> None:
    signer, _ = generated_signer()
    signed = signer.sign(read_request(query=(("a", "1"), ("b", "2"))))
    names = [name for name, _ in parse_qsl(signed.target().split("?", 1)[1])]
    assert names == ["a", "b", "recvWindow", "timestamp", "signature"]


def test_the_base64_signature_is_percent_encoded_on_the_wire() -> None:
    signer, _ = generated_signer()
    _, wire_signature = split_target(signer.sign(read_request()))
    assert wire_signature.endswith("%3D%3D")  # 64 bytes -> 88 base64 characters ending "=="
    assert "=" not in wire_signature
    assert "+" not in wire_signature
    assert "/" not in wire_signature


def test_the_key_goes_in_the_documented_header_and_stays_secret() -> None:
    signer, _ = generated_signer()
    signed = signer.sign(read_request(headers=(("X-Other", "1"),)))
    assert API_KEY_HEADER == "X-MBX-APIKEY"
    header = dict(signed.headers)
    assert isinstance(header[API_KEY_HEADER], Secret)
    assert header[API_KEY_HEADER].reveal() == API_KEY
    assert header["X-Other"] == "1"
    assert API_KEY not in repr(signed)
    assert API_KEY not in str(signed.model_dump())


def test_the_signature_value_does_not_show_in_a_repr_either() -> None:
    signer, _ = generated_signer()
    signed = signer.sign(read_request())
    _, wire_signature = split_target(signed)
    assert wire_signature not in repr(signed)
    assert unquote(wire_signature) not in repr(signed)


def test_the_timestamp_comes_from_the_exchange_clock_on_every_call() -> None:
    source = CountingTime()
    signer, _ = generated_signer(source)
    first = signer.sign(read_request())
    second = signer.sign(read_request())
    assert source.calls == 2
    assert "timestamp=1700000000001" in first.target()
    assert "timestamp=1700000000002" in second.target()


def test_the_response_cap_of_the_request_survives_signing() -> None:
    signer, _ = generated_signer()
    assert signer.sign(read_request(max_response_bytes=123)).max_response_bytes == 123


# --- fail closed -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name", ["timestamp", "recvWindow", "signature", "Timestamp", "RECVWINDOW", "SIGNATURE"]
)
def test_a_request_that_already_has_a_signing_parameter_is_not_signed(name: str) -> None:
    signer, _ = generated_signer()
    with pytest.raises(SigningRefusedError, match="already has"):
        signer.sign(read_request(query=((name, "1"),)))


def test_a_request_that_already_has_the_key_header_is_not_signed() -> None:
    signer, _ = generated_signer()
    with pytest.raises(SigningRefusedError, match="API key header"):
        signer.sign(read_request(headers=(("x-mbx-apikey", "other"),)))


def test_an_unavailable_exchange_clock_means_no_signature_and_no_secret_in_the_error() -> None:
    signer, _ = generated_signer(BrokenTime())
    with pytest.raises(SigningRefusedError) as caught:
        signer.sign(read_request())
    assert "RuntimeError" in str(caught.value)
    assert API_KEY not in str(caught.value)  # the estimator's message is not repeated
    assert caught.value.__cause__ is None


def test_an_unavailable_exchange_clock_chains_no_exception_that_could_carry_a_secret() -> (
    None
):
    """H3 finding: ``from None`` inside ``except`` only hides the context from the default
    traceback; ``__context__`` still holds the estimator's exception (here carrying the API key),
    so any code that walks the chain (a logger, an error reporter) could print it."""
    signer, _ = generated_signer(BrokenTime())
    with pytest.raises(SigningRefusedError) as caught:
        signer.sign(read_request())
    assert caught.value.__context__ is None
    rendered = "".join(
        traceback.format_exception(caught.value, chain=True)
        + traceback.format_exception(caught.value, chain=False)
    )
    assert API_KEY not in rendered
    assert "offset never measured" not in rendered


@pytest.mark.parametrize("bad", [0, -1, True, False, 1.5, "1591702613943", None])
def test_an_invalid_exchange_time_is_refused(bad: object) -> None:
    class Bad:
        def signing_timestamp_ms(self) -> object:
            return bad

    signer, _ = generated_signer(Bad())
    with pytest.raises(SigningRefusedError, match="invalid time"):
        signer.sign(read_request())


@pytest.mark.parametrize("window", [0, -1, 60_001])
def test_recv_window_outside_the_documented_range_is_refused(window: int) -> None:
    with pytest.raises(ValueError, match="recv_window_ms"):
        generated_signer(recv_window_ms=window)


@pytest.mark.parametrize("window", [1, 5_000, 60_000])
def test_recv_window_inside_the_documented_range_is_written_into_the_query(window: int) -> None:
    signer, _ = generated_signer(recv_window_ms=window)
    assert f"recvWindow={window}&" in signer.sign(read_request()).target()


# --- adapting the Vault's signer -----------------------------------------------------------------


class RawVaultLikeSigner:
    """The shape of ``trader.admin.vault.Ed25519Signer``: bytes in, raw signature bytes out."""

    def __init__(self, key: Ed25519PrivateKey) -> None:
        self._key = key

    def sign(self, message: bytes) -> bytes:
        return self._key.sign(message)


def test_a_raw_signer_is_adapted_to_the_same_base64_text() -> None:
    private = Ed25519PrivateKey.generate()
    adapted = Base64SigningKey(RawVaultLikeSigner(private))
    assert adapted.sign(b"payload") == Ed25519SigningKey(private).sign(b"payload")
    assert repr(adapted) == "Base64SigningKey(***)"


def test_a_request_signed_through_the_adapter_verifies_with_the_public_key() -> None:
    private = Ed25519PrivateKey.generate()
    signer = RequestSigner(
        Base64SigningKey(RawVaultLikeSigner(private)),
        Secret(API_KEY),
        FixedTime(DOC_TIMESTAMP),
        5000,
    )
    payload, wire_signature = split_target(signer.sign(read_request()))
    private.public_key().verify(
        base64.b64decode(unquote(wire_signature), validate=True), payload.encode("ascii")
    )


# --- the real clock-offset estimator is a valid time source ----------------------------------


def test_the_clock_offset_estimator_is_a_valid_time_source_and_corrects_the_timestamp() -> None:
    clock = ManualClock(start_utc_ns=1_700_000_000_000 * NS_PER_MS)
    exchange = FakeTimeSource(clock, true_offset_ns=2_000 * NS_PER_MS)  # PC clock 2 s behind
    estimator = ClockOffsetEstimator(clock)
    assert estimator.measure_round(exchange).estimate.samples_usable > 0
    source: ExchangeTimeSource = estimator  # structural fit, checked by mypy
    signer = RequestSigner(
        Base64SigningKey(RawVaultLikeSigner(Ed25519PrivateKey.generate())),
        Secret(API_KEY),
        source,
        5000,
    )
    signed = signer.sign(read_request())
    stamp = int(dict(parse_qsl(signed.target().split("?", 1)[1]))["timestamp"])
    exchange_now_ms = exchange.server_now_ns // NS_PER_MS
    assert 0 <= exchange_now_ms - stamp < 50  # never ahead of the exchange, within its uncertainty
    assert stamp - clock.now_utc_ns() // NS_PER_MS > 1_900  # the 2 s correction is applied


def test_an_estimator_that_never_measured_means_no_signature() -> None:
    estimator = ClockOffsetEstimator(ManualClock(start_utc_ns=1_700_000_000_000 * NS_PER_MS))
    signer = RequestSigner(
        Base64SigningKey(RawVaultLikeSigner(Ed25519PrivateKey.generate())),
        Secret(API_KEY),
        estimator,
        5000,
    )
    with pytest.raises(SigningRefusedError, match="ClockOffsetUnavailableError"):
        signer.sign(read_request())
