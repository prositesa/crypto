"""MV4.6 sealed HMAC intake inside the separate SafeBox vault.

This primitive binds caller-supplied device/configuration DATA; it authenticates
neither a device nor a policy profile. SI8 must provide its real paired-device
check. Candidates are opaque existing HmacSigningKey holders for future in-box
read-only checks. No value is saved, activated, sent or returned as plaintext.

WebCrypto v1: P-256 raw SEC1 points; HKDF-SHA256 salt is UTF-8 intake_id and
info is trader-venue-key-v1|venue|purpose. AAD is canonical JSON of exactly
v/intake_id/venue/purpose. AES-256-GCM uses a 12-byte IV and ciphertext||128-bit
tag. Binary envelope fields use canonical unpadded base64url. The whole envelope
is at most 8 KiB. The caller explicitly supplies the human-owned TTL (MV: 600s).

Owned Secret buffers are wiped on refusal/close. Python strings/bytes, Masker
patterns and opaque SDK copies cannot be promised erased. No private SDK key
leaves this vault module; a session is consumed before any decryption attempt.
"""

from __future__ import annotations

import base64
import binascii
import hmac
import json
import re
import secrets
import threading
from dataclasses import dataclass
from typing import TYPE_CHECKING, NoReturn, Self

from trader_safebox.vault.keys import HmacSigningKey, validate_api_key_id
from trader_safebox.vault.scrub import Masker
from trader_safebox.vault.secret import Secret

if TYPE_CHECKING:
    from types import TracebackType

    from cryptography.hazmat.primitives.asymmetric import ec

    from trader_safebox.vault.clock import Clock

_MAX_BYTES = 8192
_POINT_BYTES = 65
_UNCOMPRESSED_POINT = 4
_DEVICE_BINDING_BYTES = 32
_IV_BYTES = 12
_TAG_BYTES = 16
_NANOSECONDS = 1_000_000_000
_BINARY = re.compile(r"[A-Za-z0-9_-]+\Z", re.ASCII)
_IDENTIFIER = re.compile(r"[0-9a-f]{32}\Z", re.ASCII)
_VENUES = frozenset({"bybit", "okx", "kraken"})
_PURPOSES = frozenset({"CONNECT", "RENEW"})
_REFUSAL = "sealed intake refused"
_NO_EXPORT = "sealed intake cannot be copied or pickled"


class IntakeRefusedError(ValueError):
    """One constant refusal; no cryptographic or credential details are returned."""


def _refuse() -> NoReturn:
    raise IntakeRefusedError(_REFUSAL)


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in items:
        if name in result:
            _refuse()
        result[name] = value
    return result


def _non_integer(_text: str) -> NoReturn:
    _refuse()


def _json(data: bytes) -> object:
    return json.loads(
        data.decode("utf-8"),
        object_pairs_hook=_pairs,
        parse_float=_non_integer,
        parse_constant=_non_integer,
    )


def _binary(value: object) -> bytes:
    if type(value) is not str or _BINARY.fullmatch(value) is None:
        _refuse()
    try:
        result = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
    except (ValueError, binascii.Error):
        _refuse()
    if base64.urlsafe_b64encode(result).rstrip(b"=").decode("ascii") != value:
        _refuse()
    return result


def _now(clock: Clock) -> int | None:
    result = None
    try:
        value = clock.monotonic_ns()
        if type(value) is int and value >= 0:
            result = value
    except Exception:  # noqa: BLE001 -- Foreign clock exceptions never carry values across the boundary.
        result = None
    return result


def _new_id() -> str:
    return secrets.token_hex(16)


def _new_private() -> ec.EllipticCurvePrivateKey:
    from cryptography.hazmat.primitives.asymmetric import ec  # noqa: PLC0415 -- Crypto loads only at the vault operation boundary.

    return ec.generate_private_key(ec.SECP256R1())


def _public(private: ec.EllipticCurvePrivateKey) -> bytes:
    from cryptography.hazmat.primitives import serialization  # noqa: PLC0415 -- Crypto loads only at the vault operation boundary.

    return private.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )


@dataclass(frozen=True, slots=True)
class IntakeOffer:
    """Public encryption metadata only; not an authentication or readiness proof."""

    intake_id: str
    venue: str
    purpose: str
    public_key: str
    ttl_s: int

    def aad(self) -> bytes:
        return _canonical(
            {"v": 1, "intake_id": self.intake_id, "venue": self.venue, "purpose": self.purpose}
        )

    def encode(self) -> bytes:
        return _canonical(
            {
                "v": 1,
                "intake_id": self.intake_id,
                "venue": self.venue,
                "purpose": self.purpose,
                "public_key": self.public_key,
                "ttl_s": self.ttl_s,
            }
        )


@dataclass(frozen=True, slots=True)
class _Envelope:
    public_key: bytes
    iv: bytes
    ciphertext: bytes


def _envelope(data: bytes, offer: IntakeOffer) -> _Envelope:
    if type(data) is not bytes or not 0 < len(data) <= _MAX_BYTES:
        _refuse()
    value = _json(data)
    if not isinstance(value, dict) or set(value) != {
        "v",
        "intake_id",
        "venue",
        "purpose",
        "ephemeral_public_key",
        "iv",
        "ciphertext",
    }:
        _refuse()
    if (
        type(value["v"]) is not int
        or value["v"] != 1
        or value["intake_id"] != offer.intake_id
        or value["venue"] != offer.venue
        or value["purpose"] != offer.purpose
        or _canonical(value) != data
    ):
        _refuse()
    public_key, iv, ciphertext = (
        _binary(value["ephemeral_public_key"]),
        _binary(value["iv"]),
        _binary(value["ciphertext"]),
    )
    if (
        len(public_key) != _POINT_BYTES
        or public_key[0] != _UNCOMPRESSED_POINT
        or len(iv) != _IV_BYTES
        or len(ciphertext) <= _TAG_BYTES
    ):
        _refuse()
    return _Envelope(public_key, iv, ciphertext)


def _text(value: object) -> str:
    if type(value) is not str or not value or len(value.encode("utf-8")) > _MAX_BYTES:
        _refuse()
    return value


def _holder(plaintext: bytes, venue: str, masker: Masker) -> HmacSigningKey:
    value = _json(plaintext)
    names = {"api_key_id", "secret", "passphrase"} if venue == "okx" else {"api_key_id", "secret"}
    if not isinstance(value, dict) or set(value) != names:
        _refuse()
    secret = passphrase = None
    try:
        api_key_id = _text(value["api_key_id"])
        secret = Secret.from_text(_text(value["secret"]))
        if venue == "okx":
            passphrase = Secret.from_text(_text(value["passphrase"]))
        masker.add(api_key_id)
        masker.add(secret)
        if venue == "kraken":
            # Match the original native hmac_signer(base64_secret=True) exactly.
            with secret.view() as window:
                decoded = base64.b64decode(window, validate=True)
            secret.wipe()
            secret = Secret(decoded)
            del decoded
            masker.add(secret)
        if passphrase is not None:
            masker.add(passphrase)
        validate_api_key_id(api_key_id)
        result = HmacSigningKey(secret, api_key_id, passphrase)
        if venue == "okx":
            result.passphrase()
        secret = passphrase = None  # Ownership transferred only after all local validation.
        return result
    finally:
        if secret is not None:
            secret.wipe()
        if passphrase is not None:
            passphrase.wipe()
        value.clear()


def _open(
    private: ec.EllipticCurvePrivateKey, envelope: _Envelope, offer: IntakeOffer, masker: Masker
) -> HmacSigningKey | None:
    result = None
    shared = key = plaintext = None
    try:
        from cryptography.hazmat.primitives import hashes  # noqa: PLC0415 -- Crypto loads only at the vault operation boundary.
        from cryptography.hazmat.primitives.asymmetric import ec  # noqa: PLC0415 -- Crypto loads only at the vault operation boundary.
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: PLC0415 -- Crypto loads only at the vault operation boundary.
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF  # noqa: PLC0415 -- Crypto loads only at the vault operation boundary.

        peer = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), envelope.public_key)
        shared = private.exchange(ec.ECDH(), peer)
        key = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=offer.intake_id.encode("utf-8"),
            info=f"trader-venue-key-v1|{offer.venue}|{offer.purpose}".encode(),
        ).derive(shared)
        plaintext = AESGCM(key).decrypt(envelope.iv, envelope.ciphertext, offer.aad())
        result = _holder(plaintext, offer.venue, masker)
    except Exception:  # noqa: BLE001 -- SDK/codec errors are collapsed before the public fixed refusal.
        result = None
    finally:
        shared = key = plaintext = None
        del private, envelope
    return result


class SealedIntake:
    """One vault-owned ephemeral key, one exact device binding and one submit.

    ttl_s and the cookie hash are explicit DATA from the future real SI8 caller;
    this class does not validate device pairing, key permissions or live consent.
    """

    __slots__ = (
        "_clock",
        "_created",
        "_deadline",
        "_device",
        "_lock",
        "_masker",
        "_offer",
        "_private",
        "_used",
    )

    def __init__(
        self,
        venue: str,
        purpose: str,
        *,
        device_binding: bytes,
        ttl_s: int,
        clock: Clock,
        masker: Masker,
    ) -> None:
        if (
            type(venue) is not str
            or venue not in _VENUES
            or type(purpose) is not str
            or purpose not in _PURPOSES
            or type(device_binding) is not bytes
            or len(device_binding) != _DEVICE_BINDING_BYTES
            or type(ttl_s) is not int
            or ttl_s <= 0
            or type(masker) is not Masker
        ):
            _refuse()
        created = _now(clock)
        if created is None:
            _refuse()
        private = None
        intake_id = ""
        public_key = b""
        try:
            intake_id = _new_id()
            if type(intake_id) is not str or _IDENTIFIER.fullmatch(intake_id) is None:
                _refuse()
            private = _new_private()
            public_key = _public(private)
            if len(public_key) != _POINT_BYTES or public_key[0] != _UNCOMPRESSED_POINT:
                _refuse()
        except Exception:  # noqa: BLE001 -- No SDK/identifier error value crosses the public boundary.
            private = None
        if private is None:
            _refuse()
        self._clock, self._created, self._deadline = clock, created, created + ttl_s * _NANOSECONDS
        self._device, self._masker = device_binding, masker
        self._offer = IntakeOffer(
            intake_id,
            venue,
            purpose,
            base64.urlsafe_b64encode(public_key).rstrip(b"=").decode("ascii"),
            ttl_s,
        )
        self._private: ec.EllipticCurvePrivateKey | None = private
        self._used = False
        self._lock = threading.Lock()

    @property
    def offer(self) -> IntakeOffer:
        return self._offer

    @property
    def consumed(self) -> bool:
        with self._lock:
            return self._used

    def _take_private(self, device_binding: bytes) -> ec.EllipticCurvePrivateKey | None:
        with self._lock:
            if (
                self._used
                or type(device_binding) is not bytes
                or not hmac.compare_digest(device_binding, self._device)
            ):
                return None
            now = _now(self._clock)
            self._used = True
            private, self._private = self._private, None
            if now is None or now < self._created or now >= self._deadline:
                return None
            return private

    def consume(self, data: bytes, *, device_binding: bytes) -> HmacSigningKey:
        private = self._take_private(device_binding)
        if private is None:
            _refuse()
        result = None
        try:
            envelope = _envelope(data, self._offer)
            result = _open(private, envelope, self._offer, self._masker)
        except Exception:  # noqa: BLE001 -- Parse failures consume the session and never echo input.
            result = None
        finally:
            private = None
        if result is None:
            _refuse()
        return result

    def close(self) -> None:
        with self._lock:
            self._used, self._private = True, None

    def __enter__(self) -> Self:
        with self._lock:
            if self._used:
                _refuse()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def __repr__(self) -> str:
        return "***"

    def __str__(self) -> str:
        return "***"

    def __format__(self, _spec: str) -> str:
        return "***"

    def __copy__(self) -> NoReturn:
        raise TypeError(_NO_EXPORT)

    def __deepcopy__(self, _memo: object) -> NoReturn:
        raise TypeError(_NO_EXPORT)

    def __reduce__(self) -> NoReturn:
        raise TypeError(_NO_EXPORT)

    def __reduce_ex__(self, _protocol: object) -> NoReturn:
        raise TypeError(_NO_EXPORT)
