"""Signing of READ requests for Binance USD-M (research/binance.md BX-SEC-01/02, BX-TIME-01).

Rules, with their source:

* The key goes in the header ``X-MBX-APIKEY`` (BX-SEC-01, REST General Info).
* A SIGNED request carries ``timestamp`` (milliseconds) and optionally ``recvWindow``; the server
  accepts it if ``timestamp < serverTime + 1000`` and ``serverTime - timestamp <= recvWindow``;
  ``recvWindow`` defaults to 5000, "5000 or less" is recommended, the account endpoints list 60000
  as the maximum (BX-TIME-01).
* The signature is computed over the query string concatenated with the request body, and
  ``signature`` must be the LAST parameter (BX-SEC-02). A read is a ``GET`` with no body, so the
  payload is the query string. The signed string is the string that goes on the wire, percent-
  encoded (``encoding.py``); the Spot Ed25519 page states that non-ASCII characters are encoded
  BEFORE signing, and the published HMAC example signs exactly the transmitted string.
* Ed25519: the payload is signed with the pure Ed25519 algorithm of RFC 8032 (no pre-hash), and
  the 64-byte signature is base64-encoded and then percent-encoded when it is written into the
  query, as the documented RSA flow does ("base64 then URL-encode", BX-SEC-02).
* RSA (``RsaSigningKey``, the RD-Q-28 fallback): RSASSA-PKCS1-v1_5 with SHA-256 over the same
  payload, base64, then percent-encoded when it is written into the query (BX-SEC-02, VERIFIED
  against the REST General Info page). It is the SECOND PATH if the exchange answers BX-PROBE-14
  with ``-1022`` or ``-2014`` for the Ed25519 signature: the same ``RequestSigner`` and the same
  query, a different key (``key generate <label> rsa-2048`` in the Vault).

WHAT IS NOT PROVEN (RV, BX-SEC-03, SC-RV-04): the REST General Info page of the futures API
documents HMAC and RSA only. The Ed25519 payload and encoding above are the ones the Spot REST
page and the WebSocket API page document for Ed25519 keys. Whether ``fapi`` REST accepts an
Ed25519 signature is answered by BX-PROBE-14, a signed read made by the USER with the user's own
key. The RSA flow is the documented one, but this package has not sent an RSA signature either.
Nothing in this package has ever sent a signature to the exchange.

The timestamp comes from an ``ExchangeTimeSource``: the local UTC clock corrected by the offset
measured against ``GET /fapi/v1/time`` (BX-DC-10, GL D-23). This module does not measure it. If
the source cannot answer (never measured, stale, over the alarm) the request is NOT signed
(fail closed) and ``SigningRefusedError`` is raised: a local-clock timestamp is never a fallback.
"""

import base64
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final, Protocol, Self

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from cryptography.hazmat.primitives.serialization import (
    load_der_private_key,
    load_pem_private_key,
)

from trader.adapters.base.transport.encoding import encode_query
from trader.adapters.base.transport.model import HttpRequest
from trader.adapters.base.transport.secret import Secret

API_KEY_HEADER: Final = "X-MBX-APIKEY"
TIMESTAMP_PARAM: Final = "timestamp"
RECV_WINDOW_PARAM: Final = "recvWindow"
SIGNATURE_PARAM: Final = "signature"
# BX-TIME-01: the account endpoints list 60000 ms as the largest recvWindow.
RECV_WINDOW_MAX_MS: Final = 60_000
# BX-TIME-01: "5000 or less" is recommended; the default of the configuration key
# exec.recv_window_ms (BX-CFG-02, EXECUTION.md section 13).
RECV_WINDOW_RECOMMENDED_MAX_MS: Final = 5_000
# Engineering bound (no document names a size): 2048 bits is the smallest RSA modulus that gives
# 112-bit security (NIST SP 800-57 part 1) and the size the Vault generates. A smaller key is
# refused rather than signed with, so a weak key cannot be put into service by a loading mistake.
RSA_MIN_KEY_BITS: Final = 2048
_RESERVED_PARAMS: Final = frozenset(
    {TIMESTAMP_PARAM.lower(), RECV_WINDOW_PARAM.lower(), SIGNATURE_PARAM}
)


class SigningRefusedError(RuntimeError):
    """The request was not signed. Nothing was sent."""


class ExchangeTimeSource(Protocol):
    """The clock-offset-corrected exchange clock.

    ``trader_domain.clock.ClockOffsetEstimator`` satisfies this protocol as it is (same method
    name and meaning), so the composition root passes the estimator itself.
    """

    def signing_timestamp_ms(self) -> int:
        """UTC milliseconds since the epoch as the exchange will see them now (BX-DC-10).

        Local UTC time plus the offset measured against ``GET /fapi/v1/time``. An implementation
        that has no valid offset (never measured, stale, over the cap) must raise, not guess: the
        signer turns any exception into ``SigningRefusedError``.
        """
        ...


class SigningKey(Protocol):
    """A key that signs a payload and returns the signature as text."""

    def sign(self, payload: bytes) -> str:
        """The signature of ``payload`` in the encoding Binance expects BEFORE percent-encoding.

        Ed25519 and RSA: base64. (HMAC SHA256 would be lower-case hex; this package has no HMAC
        key, the documents do not require one.)
        """
        ...


class RawSigner(Protocol):
    """Anything that signs bytes and returns the raw signature bytes (the Vault's signer)."""

    def sign(self, message: bytes) -> bytes:
        """The raw signature of ``message``."""
        ...


class Base64SigningKey:
    """Adapts a ``RawSigner`` (for example ``trader.admin.vault.Ed25519Signer``) to ``SigningKey``.

    The Vault keeps the private key; this class only turns its raw signature into the text
    Binance expects (base64) and holds no key material itself.
    """

    __slots__ = ("_signer",)

    def __init__(self, signer: RawSigner) -> None:
        """Wrap ``signer``."""
        self._signer = signer

    def sign(self, payload: bytes) -> str:
        """Base64 of the signature that ``signer`` makes of ``payload``."""
        return base64.b64encode(self._signer.sign(payload)).decode("ascii")

    def __repr__(self) -> str:
        """No key material."""
        return "Base64SigningKey(***)"


class Ed25519SigningKey:
    """An Ed25519 private key that signs payloads. The key never leaves the object."""

    __slots__ = ("_key",)

    def __init__(self, private_key: Ed25519PrivateKey) -> None:
        """Wrap an Ed25519 private key object."""
        self._key = private_key

    @classmethod
    def from_private_bytes(cls, raw: bytes) -> Self:
        """From the 32 raw private key bytes.

        Raises:
            ValueError: ``raw`` is not 32 bytes.
        """
        return cls(Ed25519PrivateKey.from_private_bytes(raw))

    @classmethod
    def from_pkcs8_der(cls, der: bytes) -> Self:
        """From an unencrypted PKCS#8 DER private key.

        Raises:
            ValueError: the data is not a PKCS#8 private key.
            TypeError: the key is not an Ed25519 key.
        """
        return cls(_ed25519_only(load_der_private_key(der, password=None)))

    @classmethod
    def from_pkcs8_pem(cls, pem: bytes) -> Self:
        """From an unencrypted PKCS#8 PEM private key.

        Raises:
            ValueError: the data is not a PKCS#8 private key.
            TypeError: the key is not an Ed25519 key.
        """
        return cls(_ed25519_only(load_pem_private_key(pem, password=None)))

    def sign(self, payload: bytes) -> str:
        """Base64 of the pure Ed25519 signature of ``payload``."""
        return Base64SigningKey(self._key).sign(payload)

    def __repr__(self) -> str:
        """No key material."""
        return "Ed25519SigningKey(***)"


def _ed25519_only(key: object) -> Ed25519PrivateKey:
    if not isinstance(key, Ed25519PrivateKey):
        raise TypeError("the key is not an Ed25519 private key")
    return key


class RsaSigningKey:
    """An RSA private key that signs payloads with RSASSA-PKCS1-v1_5 and SHA-256 (BX-SEC-02).

    The second path of RD-Q-28, built so that a ``-1022`` for the Ed25519 signature (BX-PROBE-14)
    is answered by a different key and not by a different release. The signature is the base64 of
    the PKCS#1 v1.5 signature; ``RequestSigner`` percent-encodes it when it writes the query. The
    key never leaves the object.
    """

    __slots__ = ("_key",)

    def __init__(self, private_key: RSAPrivateKey) -> None:
        """Wrap an RSA private key object.

        Raises:
            ValueError: the modulus is smaller than ``RSA_MIN_KEY_BITS``.
        """
        if private_key.key_size < RSA_MIN_KEY_BITS:
            raise ValueError(f"an RSA key must have at least {RSA_MIN_KEY_BITS} bits")
        self._key = private_key

    @classmethod
    def from_pkcs8_der(cls, der: bytes) -> Self:
        """From an unencrypted PKCS#8 DER private key.

        Raises:
            ValueError: the data is not a PKCS#8 private key, or the key is too small.
            TypeError: the key is not an RSA key.
        """
        return cls(_rsa_only(load_der_private_key(der, password=None)))

    @classmethod
    def from_pkcs8_pem(cls, pem: bytes) -> Self:
        """From an unencrypted PKCS#8 PEM private key (the form the exchange documents).

        Raises:
            ValueError: the data is not a PKCS#8 private key, or the key is too small.
            TypeError: the key is not an RSA key.
        """
        return cls(_rsa_only(load_pem_private_key(pem, password=None)))

    def sign(self, payload: bytes) -> str:
        """Base64 of the RSASSA-PKCS1-v1_5 signature of ``payload`` over its SHA-256 digest."""
        signature = self._key.sign(payload, padding.PKCS1v15(), hashes.SHA256())
        return base64.b64encode(signature).decode("ascii")

    def __repr__(self) -> str:
        """No key material."""
        return "RsaSigningKey(***)"


def _rsa_only(key: object) -> RSAPrivateKey:
    if not isinstance(key, RSAPrivateKey):
        raise TypeError("the key is not an RSA private key")
    return key


class RequestSigner:
    """Turns a READ request into a signed one: key header, recvWindow, timestamp, signature."""

    def __init__(
        self,
        signing_key: SigningKey,
        api_key: Secret,
        time_source: ExchangeTimeSource,
        recv_window_ms: int,
    ) -> None:
        """Create the signer. ``recv_window_ms`` comes from ``exec.recv_window_ms`` (BX-CFG-02).

        Raises:
            ValueError: ``recv_window_ms`` is outside 1 to 60000 (BX-TIME-01).
        """
        if not 0 < recv_window_ms <= RECV_WINDOW_MAX_MS:
            raise ValueError(f"recv_window_ms must be in 1..{RECV_WINDOW_MAX_MS}")
        self._signing_key = signing_key
        self._api_key = api_key
        self._time_source = time_source
        self._recv_window_ms = recv_window_ms

    def require_time_source(self, expected: ExchangeTimeSource) -> None:
        """Require the actual stored source, without reading it or accessing keys."""
        if self._time_source is not expected:
            raise ValueError("signer does not use the required owned time source")

    def sign(self, request: HttpRequest) -> HttpRequest:
        """A copy of ``request`` with ``recvWindow``, ``timestamp`` and ``signature`` appended to
        the query (in that order, signature last) and the key header added.

        Raises:
            SigningRefusedError: the request already holds one of those parameters or the key
                header, or the exchange clock cannot give a time.
        """
        self._refuse_preset(request)
        timestamp_ms = self._timestamp_ms()
        revealed = [
            (name, value.reveal() if isinstance(value, Secret) else value)
            for name, value in request.query
        ]
        revealed += [
            (RECV_WINDOW_PARAM, str(self._recv_window_ms)),
            (TIMESTAMP_PARAM, str(timestamp_ms)),
        ]
        payload = encode_query(revealed).encode("ascii")
        signature = self._signing_key.sign(payload)
        signed_query = (
            *request.query,
            (RECV_WINDOW_PARAM, str(self._recv_window_ms)),
            (TIMESTAMP_PARAM, str(timestamp_ms)),
            (SIGNATURE_PARAM, Secret(signature)),
        )
        return request.with_query(signed_query).with_headers(
            (*request.headers, (API_KEY_HEADER, self._api_key))
        )

    @staticmethod
    def _refuse_preset(request: HttpRequest) -> None:
        for name, _ in request.query:
            if name.lower() in _RESERVED_PARAMS:
                raise SigningRefusedError(f"the request already has the parameter {name}")
        if any(name.lower() == API_KEY_HEADER.lower() for name, _ in request.headers):
            raise SigningRefusedError("the request already has the API key header")

    def _timestamp_ms(self) -> int:
        failure: str | None = None
        try:
            reported: object = self._time_source.signing_timestamp_ms()
        except Exception as exc:  # noqa: BLE001 - whatever the estimator raises, do not sign
            failure = type(exc).__name__
            reported = None
        if failure is not None:
            # Raised outside the except block on purpose: ``from None`` inside it would only hide
            # the estimator's exception from the default traceback while ``__context__`` still
            # held it (and its message can carry a secret). Only the type name is kept.
            raise SigningRefusedError(f"exchange clock unavailable ({failure})")
        if isinstance(reported, bool) or not isinstance(reported, int) or reported <= 0:
            raise SigningRefusedError("exchange clock returned an invalid time")
        return reported


def _capture_native_exports() -> Callable[[], Mapping[str, object]]:
    """Retain the original public objects before any caller can replace module attributes."""
    exports: Mapping[str, object] = MappingProxyType(
        {
            "API_KEY_HEADER": API_KEY_HEADER,
            "Base64SigningKey": Base64SigningKey,
            "Ed25519SigningKey": Ed25519SigningKey,
            "ExchangeTimeSource": ExchangeTimeSource,
            "RawSigner": RawSigner,
            "RequestSigner": RequestSigner,
            "SigningKey": SigningKey,
            "SigningRefusedError": SigningRefusedError,
        }
    )

    def captured() -> Mapping[str, object]:
        return exports

    return captured


_native_signing_exports = _capture_native_exports()
