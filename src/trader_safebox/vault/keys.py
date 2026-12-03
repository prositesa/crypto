"""SI4 vault-owned key custody, generation and opaque signing capabilities.

Crypto algorithms and public SPKI/fingerprint formats reuse CORE keypairs;
imports bind only the separate SafeBox vault. Crypto loads at operation time.
Private SDK objects never leave this module. Immutable SDK/Python copies cannot
be promised erased; owned Secret buffers are wiped and never rendered.

Atomic generation/activation uses ROOT's existing FileVault.batch: one CAS and
one publication. No compensating deletion after an uncertain commit. A batch is
consistency, not approval or the SI5 safe-point/admission proof.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Literal, NoReturn

from trader_safebox.vault.errors import (
    InvalidApiKeyIdError,
    InvalidNameError,
    KeyExistsError,
    KeyMismatchError,
    KeyNotFoundError,
    KeyRecordCorruptError,
    SecretNotFoundError,
    VaultGenerationChangedError,
)
from trader_safebox.vault.filevault import CommitReceipt, FileVault
from trader_safebox.vault.secret import Secret

if TYPE_CHECKING:
    from trader_safebox.vault.clock import Clock

_LABEL = re.compile(r"[a-z][a-z0-9_]{1,23}")
_API_ID = re.compile(r"[A-Za-z0-9_-]{16,128}")
_FINGERPRINT = re.compile(r"[0-9a-f]{64}")
_MAX_RECORD = 16384
_MAX_UINT64 = 2**64 - 1
_RSA_BITS = 2048
_RSA_EXPONENT = 65537
_NEXT = "_next"
_MAX_HEADER_CHARS = 256
_HEADER_LOW = 33
_HEADER_HIGH = 126


class KeyAlgorithm(StrEnum):
    ED25519 = "ed25519"
    RSA_2048 = "rsa-2048"


def validate_label(value: str) -> str:
    if type(value) is not str or _LABEL.fullmatch(value) is None:
        raise InvalidNameError("key label refused")
    return value


def validate_api_key_id(value: str) -> str:
    if type(value) is not str or _API_ID.fullmatch(value) is None:
        raise InvalidApiKeyIdError("API key id refused")
    return value


def _boolean(value: object) -> bool:
    return type(value) is bool


def _name(label: str, part: str, *, staged: bool) -> str:
    if not _boolean(staged):
        raise KeyMismatchError("key slot refused")
    return "key_" + validate_label(label) + "_" + part + (_NEXT if staged else "")


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key record field")
    return result


def _constant(value: str) -> object:
    del value
    raise ValueError("nonfinite key record value")


@dataclass(frozen=True, slots=True, repr=False)
class _KeyRecord:
    schema_version: int
    label: str
    algorithm: KeyAlgorithm
    public_key_spki_der_b64: str
    fingerprint_sha256: str
    created_utc_ns: int
    api_key_id: str | None

    def __post_init__(self) -> None:
        if (
            type(self.schema_version) is not int
            or self.schema_version != 1
            or type(self.algorithm) is not KeyAlgorithm
        ):
            raise KeyRecordCorruptError("key record refused")
        validate_label(self.label)
        if (
            type(self.created_utc_ns) is not int
            or not 0 <= self.created_utc_ns <= _MAX_UINT64
            or type(self.public_key_spki_der_b64) is not str
            or len(self.public_key_spki_der_b64) > _MAX_RECORD
            or type(self.fingerprint_sha256) is not str
            or _FINGERPRINT.fullmatch(self.fingerprint_sha256) is None
        ):
            raise KeyRecordCorruptError("key record refused")
        if self.api_key_id is not None:
            validate_api_key_id(self.api_key_id)
        public = base64.b64decode(self.public_key_spki_der_b64, validate=True)
        if not public or hashlib.sha256(public).hexdigest() != self.fingerprint_sha256:
            raise KeyRecordCorruptError("key record fingerprint refused")
        _public_pem(public, self.algorithm)

    def __repr__(self) -> str:
        return "***"

    def encode(self) -> bytes:
        return json.dumps(
            {
                "schema_version": self.schema_version,
                "label": self.label,
                "algorithm": self.algorithm.value,
                "public_key_spki_der_b64": self.public_key_spki_der_b64,
                "fingerprint_sha256": self.fingerprint_sha256,
                "created_utc_ns": self.created_utc_ns,
                "api_key_id": self.api_key_id,
            },
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("ascii")


def _record(raw: bytes) -> _KeyRecord:
    if type(raw) is not bytes or not 0 < len(raw) <= _MAX_RECORD:
        raise KeyRecordCorruptError("key record refused")
    result = None
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
        if (
            type(data) is dict
            and set(data)
            == {
                "schema_version",
                "label",
                "algorithm",
                "public_key_spki_der_b64",
                "fingerprint_sha256",
                "created_utc_ns",
                "api_key_id",
            }
            and type(data["algorithm"]) is str
        ):
            data["algorithm"] = KeyAlgorithm(data["algorithm"])
            result = _KeyRecord(**data)
    except Exception:  # noqa: BLE001 -- Foreign crypto/codec text never escapes fixed refusals.
        result = None
    finally:
        del raw
        data = None
    if result is None:
        raise KeyRecordCorruptError("key record refused")
    return result


def _snapshot_record(value: _KeyRecord) -> _KeyRecord:
    result = None
    try:
        if type(value) is _KeyRecord:
            result = _KeyRecord(
                value.schema_version,
                value.label,
                value.algorithm,
                value.public_key_spki_der_b64,
                value.fingerprint_sha256,
                value.created_utc_ns,
                value.api_key_id,
            )
    except Exception:  # noqa: BLE001 -- Revalidate native instances without leaking foreign codec text.
        result = None
    if result is None:
        raise KeyRecordCorruptError("key record refused")
    return result


def _header_id(value: object) -> str:
    if (
        type(value) is not str
        or not 0 < len(value) <= _MAX_HEADER_CHARS
        or not all(_HEADER_LOW <= ord(ch) <= _HEADER_HIGH for ch in value)
    ):
        raise KeyMismatchError("HMAC holder refused")
    return value


def _public_pem(public: bytes, algorithm: KeyAlgorithm) -> str:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey  # noqa: PLC0415 -- SI4 loads crypto only at an operation boundary.
    from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey  # noqa: PLC0415 -- SI4 loads crypto only at an operation boundary.
    from cryptography.hazmat.primitives.serialization import (  # noqa: PLC0415 -- SI4 loads crypto only at an operation boundary.
        Encoding,
        PublicFormat,
        load_der_public_key,
    )

    key = load_der_public_key(public)
    if (algorithm is KeyAlgorithm.ED25519 and isinstance(key, Ed25519PublicKey)) or (
        algorithm is KeyAlgorithm.RSA_2048
        and isinstance(key, RSAPublicKey)
        and key.key_size == _RSA_BITS
    ):
        return key.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo).decode("ascii")
    raise KeyRecordCorruptError("public key algorithm refused")


def _new_private(algorithm: KeyAlgorithm) -> tuple[bytes, bytes]:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: PLC0415 -- SI4 loads crypto only at an operation boundary.
    from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey, generate_private_key  # noqa: PLC0415 -- SI4 loads crypto only at an operation boundary.
    from cryptography.hazmat.primitives.serialization import (  # noqa: PLC0415 -- SI4 loads crypto only at an operation boundary.
        Encoding,
        NoEncryption,
        PrivateFormat,
        PublicFormat,
    )

    key: Ed25519PrivateKey | RSAPrivateKey
    if algorithm is KeyAlgorithm.ED25519:
        key = Ed25519PrivateKey.generate()
    elif algorithm is KeyAlgorithm.RSA_2048:
        key = generate_private_key(public_exponent=_RSA_EXPONENT, key_size=_RSA_BITS)
    else:
        raise KeyMismatchError("key algorithm refused")
    return key.private_bytes(
        Encoding.DER, PrivateFormat.PKCS8, NoEncryption()
    ), key.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)


def _signature(private: Secret, record: _KeyRecord, message: bytes) -> bytes:
    from cryptography.hazmat.primitives import hashes  # noqa: PLC0415 -- SI4 loads crypto only at an operation boundary.
    from cryptography.hazmat.primitives.asymmetric import padding  # noqa: PLC0415 -- SI4 loads crypto only at an operation boundary.
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: PLC0415 -- SI4 loads crypto only at an operation boundary.
    from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey  # noqa: PLC0415 -- SI4 loads crypto only at an operation boundary.
    from cryptography.hazmat.primitives.serialization import (  # noqa: PLC0415 -- SI4 loads crypto only at an operation boundary.
        Encoding,
        PublicFormat,
        load_der_private_key,
    )

    if type(private) is not Secret:
        raise KeyMismatchError("key holder refused")
    record = _snapshot_record(record)
    key = None
    result = None
    try:
        with private.view() as value:
            key = load_der_private_key(value, password=None)
        public = key.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
        if public == base64.b64decode(record.public_key_spki_der_b64, validate=True):
            if record.algorithm is KeyAlgorithm.ED25519 and isinstance(key, Ed25519PrivateKey):
                result = key.sign(message)
            elif (
                record.algorithm is KeyAlgorithm.RSA_2048
                and isinstance(key, RSAPrivateKey)
                and key.key_size == _RSA_BITS
            ):
                result = key.sign(message, padding.PKCS1v15(), hashes.SHA256())
    except Exception:  # noqa: BLE001 -- Foreign crypto/codec text never escapes fixed refusals.
        result = None
    finally:
        key = None
        del private, record, message
    if type(result) is not bytes:
        raise KeyMismatchError("key operation refused")
    return result


@dataclass(frozen=True, slots=True)
class GeneratedKey:
    label: str
    algorithm: KeyAlgorithm
    public_key_pem: str
    fingerprint_sha256: str
    generation: int


class KeyCustodyShape(StrEnum):
    COMPLETE = "COMPLETE"
    ABSENT = "ABSENT"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class KeyCustodyMetadata:
    """Nonsecret native index observation, never key validity or send authority."""

    generation: int | None
    shape: KeyCustodyShape


def _load_generation(value: int | None) -> int | None:
    if value is not None and (type(value) is not int or not 0 <= value <= _MAX_UINT64):
        raise KeyMismatchError("key load generation refused")
    return value


class _NoExport:
    __slots__ = ()

    def __format__(self, format_spec: str) -> str:
        del format_spec
        return "***"

    def __copy__(self) -> NoReturn:
        raise TypeError("signing keys cannot be copied")

    def __deepcopy__(self, memo: dict[int, object]) -> NoReturn:
        del memo
        raise TypeError("signing keys cannot be copied")

    def __reduce__(self) -> NoReturn:
        raise TypeError("signing keys cannot be pickled")

    def __reduce_ex__(self, protocol: object) -> NoReturn:
        del protocol
        raise TypeError("signing keys cannot be pickled")


class SigningKey(_NoExport):
    """Opaque vault-owned DER holder; not admission, safe-point or approval authority."""

    __slots__ = ("_load_generation", "_private", "_record")

    def __init__(
        self, private: Secret, record: _KeyRecord, *, load_generation: int | None = None
    ) -> None:
        if type(private) is not Secret or type(record) is not _KeyRecord:
            raise KeyMismatchError("key holder refused")
        self._private, self._record = private, _snapshot_record(record)
        self._load_generation = _load_generation(load_generation)

    def __repr__(self) -> str:
        return "***"

    def __str__(self) -> str:
        return "***"

    @property
    def algorithm(self) -> KeyAlgorithm:
        value = self._record.algorithm
        if type(value) is not KeyAlgorithm:
            raise KeyRecordCorruptError("key algorithm refused")
        return value

    @property
    def api_key_id(self) -> str:
        value = self._record.api_key_id
        if value is None:
            raise KeyNotFoundError("API key id unavailable")
        return validate_api_key_id(value)

    @property
    def fingerprint_sha256(self) -> str:
        return self._record.fingerprint_sha256

    @property
    def load_generation(self) -> int | None:
        return None if self._private.is_wiped else self._load_generation

    def sign(self, message: bytes) -> bytes:
        if type(message) is not bytes:
            raise KeyMismatchError("signing input refused")
        return _signature(self._private, self._record, message)

    def close(self) -> None:
        self._private.wipe()


@dataclass(frozen=True, slots=True)
class NativePublication:
    """Observed original native publication DATA, including its verbatim no-op CAS receipt."""

    relation_sha256: str
    generation: int
    receipt: CommitReceipt


class KeyManager:
    """Actual isolated FileVault consumer; all creation/swap writes are atomic batches."""

    def __init__(self, vault: FileVault, clock: Clock) -> None:
        if type(vault) is not FileVault:
            raise TypeError("native isolated FileVault required")
        self._vault, self._clock = vault, clock

    def _read_record(self, label: str, *, staged: bool = False) -> _KeyRecord:
        try:
            with self._vault.fetch(_name(label, "meta", staged=staged)) as value:
                row = _record(value.reveal())
        except SecretNotFoundError:
            raise KeyNotFoundError("key record unavailable") from None
        if row.label != label:
            raise KeyRecordCorruptError("key record label refused")
        return row

    def custody_metadata(
        self, label: str, *, hmac: bool, require_passphrase: bool = False
    ) -> KeyCustodyMetadata:
        """Observe fixed native record names without fetching any record value.

        Each native index read verifies the existing namespace. A stable empty
        set is absence; partial, staged or extra names cannot prove completeness.
        Material validity still belongs to the original successful key loader.
        """
        try:
            if (
                not _boolean(hmac)
                or not _boolean(require_passphrase)
                or (require_passphrase and not hmac)
            ):
                return KeyCustodyMetadata(None, KeyCustodyShape.UNKNOWN)
            parts: tuple[str, ...] = ("keyid", "secret") if hmac else ("private", "meta")
            if require_passphrase:
                parts = (*parts, "passphrase")
            expected = frozenset(_name(label, part, staged=False) for part in parts)
            prefix = "key_" + validate_label(label) + "_"
            before = self._vault.generation()
            names = self._vault.names(prefix)
            after = self._vault.generation()
            if (
                type(before) is not int
                or type(after) is not int
                or not 0 <= before <= _MAX_UINT64
                or before != after
            ):
                return KeyCustodyMetadata(None, KeyCustodyShape.UNKNOWN)
            if not names:
                return KeyCustodyMetadata(before, KeyCustodyShape.ABSENT)
            shape = (
                KeyCustodyShape.COMPLETE
                if len(names) == len(expected) and frozenset(names) == expected
                else KeyCustodyShape.UNKNOWN
            )
            return KeyCustodyMetadata(before, shape)
        except Exception:  # noqa: BLE001 -- Native metadata unavailability exposes no record or error text.
            return KeyCustodyMetadata(None, KeyCustodyShape.UNKNOWN)

    def public_key(self, label: str, *, staged: bool = False) -> GeneratedKey:
        generation = self._vault.generation()
        record = self._read_record(label, staged=staged)
        if self._vault.generation() != generation:
            raise KeyMismatchError("key generation changed")
        return GeneratedKey(
            label,
            record.algorithm,
            _public_pem(
                base64.b64decode(record.public_key_spki_der_b64, validate=True), record.algorithm
            ),
            record.fingerprint_sha256,
            generation,
        )

    def generate(
        self, label: str, algorithm: KeyAlgorithm = KeyAlgorithm.ED25519, *, staged: bool = False
    ) -> GeneratedKey:
        validate_label(label)
        if type(algorithm) is not KeyAlgorithm or type(staged) is not bool:
            raise KeyMismatchError("key generation input refused")
        generation = self._vault.generation()
        names = (_name(label, "private", staged=staged), _name(label, "meta", staged=staged))
        if any(self._vault.exists(name) for name in names):
            raise KeyExistsError("key pair already exists")
        private_bytes, public = _new_private(algorithm)
        private = Secret(private_bytes)
        del private_bytes
        metadata = None
        try:
            record = _KeyRecord(
                1,
                label,
                algorithm,
                base64.b64encode(public).decode("ascii"),
                hashlib.sha256(public).hexdigest(),
                self._clock.now_utc_ns(),
                None,
            )
            metadata = Secret(record.encode())
            receipt = self._vault.batch(
                expected_generation=generation,
                stores=((names[0], private), (names[1], metadata)),
                deletes=(),
            )
        finally:
            private.wipe()
            if metadata is not None:
                metadata.wipe()
        return GeneratedKey(
            label,
            algorithm,
            _public_pem(public, algorithm),
            record.fingerprint_sha256,
            receipt.generation,
        )

    def set_api_key_id(self, label: str, api_key_id: str, *, staged: bool = False) -> None:
        validate_api_key_id(api_key_id)
        generation = self._vault.generation()
        current = self._read_record(label, staged=staged)
        updated = _KeyRecord(
            current.schema_version,
            current.label,
            current.algorithm,
            current.public_key_spki_der_b64,
            current.fingerprint_sha256,
            current.created_utc_ns,
            api_key_id,
        )
        with Secret(updated.encode()) as value:
            self._vault.batch(
                expected_generation=generation,
                stores=((_name(label, "meta", staged=staged), value),),
                deletes=(),
            )

    def signer(self, label: str, *, staged: bool = False) -> SigningKey:
        generation = self._vault.generation()
        record = self._read_record(label, staged=staged)
        private = self._vault.fetch(_name(label, "private", staged=staged))
        result = None
        try:
            if self._vault.generation() == generation:
                # Check the actual stored private/public pair and native signing
                # operation, never a caller-supplied match/READY boolean.
                _signature(private, record, b"trader-sbox/key-pair-check/1")
                result = SigningKey(private, record, load_generation=generation)
        finally:
            if result is None:
                private.wipe()
        if result is None:
            raise KeyMismatchError("key generation changed")
        return result

    def activate_next(self, label: str, *, expected_generation: int) -> GeneratedKey:
        # SI5 owns safe point/permission/admission. This is only the atomic data swap.
        observed = self._vault.generation()
        if type(expected_generation) is not int or expected_generation != observed:
            raise VaultGenerationChangedError
        candidate = self._read_record(label, staged=True)
        private = self._vault.fetch(_name(label, "private", staged=True))
        metadata = None
        try:
            _signature(private, candidate, b"trader-sbox/key-pair-check/1")
            metadata = Secret(candidate.encode())
            # ROOT's genuine CAS decides stale generation with its distinct error.
            receipt = self._vault.batch(
                expected_generation=observed,
                stores=(
                    (_name(label, "private", staged=False), private),
                    (_name(label, "meta", staged=False), metadata),
                ),
                deletes=(_name(label, "private", staged=True), _name(label, "meta", staged=True)),
            )
        finally:
            private.wipe()
            if metadata is not None:
                metadata.wipe()
        del observed
        return GeneratedKey(
            label,
            candidate.algorithm,
            _public_pem(
                base64.b64decode(candidate.public_key_spki_der_b64, validate=True),
                candidate.algorithm,
            ),
            candidate.fingerprint_sha256,
            receipt.generation,
        )

    def generation(self) -> int:
        """The original authenticated Vault CAS value, never approval."""
        return self._vault.generation()

    def active_kind(self, label: str) -> Literal["ASYMMETRIC", "HMAC"] | None:
        """Observe only fixed active record names; signers still validate material."""
        prefix = "key_" + validate_label(label) + "_"
        names = set(self._vault.names(prefix))
        active = {name for name in names if not name.endswith(_NEXT)}
        active.discard(_name(label, "act", staged=False))
        asymmetric = {_name(label, part, staged=False) for part in ("private", "meta")}
        hmac_names = {_name(label, part, staged=False) for part in ("keyid", "secret")}
        if not active:
            return None
        if active == asymmetric:
            return "ASYMMETRIC"
        if active in (hmac_names, hmac_names | {_name(label, "passphrase", staged=False)}):
            return "HMAC"
        raise KeyMismatchError("active key shape unavailable")

    def pending_activation(self, label: str) -> str | None:
        """Read the nonsecret original ledger-row SHA relation, not key material."""
        name = _name(label, "act", staged=False)
        try:
            with self._vault.fetch(name) as value:
                raw = value.reveal()
        except SecretNotFoundError:
            return None
        try:
            relation = raw.decode("ascii")
        except UnicodeError:
            raise KeyMismatchError("key activation relation unavailable") from None
        if _FINGERPRINT.fullmatch(relation) is None:
            raise KeyMismatchError("key activation relation unavailable")
        return relation

    def publish_activation(  # noqa: C901, PLR0912, PLR0915 -- One native CAS and its complete owned-buffer cleanup.
        self,
        label: str,
        source: SigningKey | HmacSigningKey,
        *,
        intent_sha256: str,
        expected_generation: int,
    ) -> CommitReceipt:
        """Publish checked material, retained old slots and a native-row relation together.

        The relation is public consistency DATA, not a credential hash or authority.
        The original Consent owner must supply the actual durable paired intent.
        Native publication/cleanup uncertainty propagates without compensation.
        """
        if type(intent_sha256) is not str or _FINGERPRINT.fullmatch(intent_sha256) is None:
            raise KeyMismatchError("key activation relation unavailable")
        if type(expected_generation) is not int or self._vault.generation() != expected_generation:
            raise VaultGenerationChangedError
        if self.pending_activation(label) is not None:
            raise KeyMismatchError("key activation pending")
        prefix = "key_" + validate_label(label) + "_"
        parts = ("private", "meta", "keyid", "secret", "passphrase")
        known = {_name(label, part, staged=staged) for part in parts for staged in (False, True)}
        names = set(self._vault.names(prefix))
        if names - known:
            raise KeyMismatchError("key activation shape unavailable")
        old_kind = self.active_kind(label)
        old_parts = (
            ("private", "meta")
            if old_kind == "ASYMMETRIC"
            else tuple(
                part
                for part in ("keyid", "secret", "passphrase")
                if _name(label, part, staged=False) in names
            )
        )
        temporary: list[Secret] = []
        stores: list[tuple[str, Secret]] = []
        try:
            old: dict[str, Secret] = {}
            for part in old_parts:
                value = self._vault.fetch(_name(label, part, staged=False))
                temporary.append(value)
                old[part] = value
            if old_kind == "ASYMMETRIC":
                _signature(
                    old["private"], _record(old["meta"].reveal()), b"trader-sbox/key-pair-check/1"
                )
            candidate: dict[str, Secret]
            if isinstance(source, SigningKey):
                record = self._read_record(label, staged=True)
                if (
                    source.load_generation != expected_generation
                    or record.fingerprint_sha256 != source.fingerprint_sha256
                    or record.api_key_id != source.api_key_id
                ):
                    raise KeyMismatchError("checked key changed")
                private = self._vault.fetch(_name(label, "private", staged=True))
                temporary.append(private)
                _signature(private, record, b"trader-sbox/key-pair-check/1")
                metadata = Secret(record.encode())
                temporary.append(metadata)
                candidate = {"private": private, "meta": metadata}
                allowed_next = {_name(label, part, staged=True) for part in candidate}
            elif isinstance(source, HmacSigningKey):
                source.sign(b"trader-sbox/key-pair-check/1")
                key_id = Secret(source.api_key_id.encode("ascii"))
                temporary.append(key_id)
                secret = source._secret  # noqa: SLF001 -- Same native custody; borrow until physical retirement.
                if label == "kraken":
                    # The original native slot stores base64; its loader decodes exactly once.
                    with secret.view() as window:
                        encoded = base64.b64encode(window)
                    secret = Secret(encoded)
                    del encoded
                    temporary.append(secret)
                candidate = {"keyid": key_id, "secret": secret}
                if source._passphrase is not None:  # noqa: SLF001 -- Same native vault custody.
                    candidate["passphrase"] = source._passphrase  # noqa: SLF001 -- Same native vault custody.
                allowed_next = set()
            else:
                raise KeyMismatchError("checked key unavailable")
            if {name for name in names if name.endswith(_NEXT)} != allowed_next:
                raise KeyMismatchError("key activation staged shape unavailable")
            for part, value in candidate.items():
                stores.append((_name(label, part, staged=False), value))
            for part, value in old.items():
                stores.append((_name(label, part, staged=True), value))
            relation = Secret(intent_sha256.encode("ascii"))
            temporary.append(relation)
            stores.append((_name(label, "act", staged=False), relation))
            retained = {name for name, _value in stores}
            deletes = tuple(sorted(name for name in names if name not in retained))
            return self._vault.batch(
                expected_generation=expected_generation, stores=tuple(stores), deletes=deletes
            )
        finally:
            for value in temporary:
                value.wipe()

    def reconcile_activation(
        self,
        label: str,
        source: SigningKey | HmacSigningKey,
        *,
        intent_sha256: str,
        expected_generation: int,
    ) -> NativePublication:
        """Confirm the checked current pair and exact relation through the original CAS.

        A successful unchanged batch is an observation, never a fabricated
        committed=True receipt. Fixed-probe signatures compare native held
        material only; they are not stored, logged or used as account identity.
        """
        if (
            type(intent_sha256) is not str
            or _FINGERPRINT.fullmatch(intent_sha256) is None
            or self.pending_activation(label) != intent_sha256
        ):
            raise KeyMismatchError("key activation relation unavailable")
        if type(expected_generation) is not int or self.generation() != expected_generation:
            raise VaultGenerationChangedError
        native: SigningKey | HmacSigningKey
        if isinstance(source, SigningKey):
            native = self.signer(label)
        elif isinstance(source, HmacSigningKey):
            native = self.hmac_signer(
                label, base64_secret=label == "kraken", require_passphrase=label == "okx"
            )
        else:
            raise KeyMismatchError("checked key unavailable")
        try:
            if (
                native.load_generation != expected_generation
                or native.api_key_id != source.api_key_id
            ):
                raise KeyMismatchError("checked key changed")
            if isinstance(native, SigningKey) and isinstance(source, SigningKey):
                if native.fingerprint_sha256 != source.fingerprint_sha256:
                    raise KeyMismatchError("checked key changed")
            elif not hmac.compare_digest(
                native.sign(b"trader-sbox/key-reconcile/1"),
                source.sign(b"trader-sbox/key-reconcile/1"),
            ):
                raise KeyMismatchError("checked key changed")
            # Original native empty batch validates generation under its own flock
            # before the no-change return. Re-storing equal bytes would create a new
            # native generation, so no stores/deletes belong to this observation.
            receipt = self._vault.batch(
                expected_generation=expected_generation, stores=(), deletes=()
            )
            return NativePublication(intent_sha256, receipt.generation, receipt)
        finally:
            native.close()

    def finish_activation(
        self, label: str, *, intent_sha256: str, expected_generation: int
    ) -> CommitReceipt:
        """Delete retained encrypted slots only after the owner's genuine durable ACK.

        Cached native holders are not touched or relabelled. Their physical retirement
        remains with the original IO owner. A relation alone is never an ACK.
        """
        if type(intent_sha256) is not str or _FINGERPRINT.fullmatch(intent_sha256) is None:
            raise KeyMismatchError("key activation relation unavailable")
        if self.pending_activation(label) != intent_sha256:
            raise KeyMismatchError("key activation relation unavailable")
        parts = ("private", "meta", "keyid", "secret", "passphrase")
        deletes = tuple(_name(label, part, staged=True) for part in parts)
        return self._vault.batch(
            expected_generation=expected_generation,
            stores=(),
            deletes=(*deletes, _name(label, "act", staged=False)),
        )

    def discard_candidate(self, label: str, *, expected_generation: int) -> CommitReceipt:
        """Cancel only staged names after physical candidate use has retired."""
        if self.pending_activation(label) is not None:
            raise KeyMismatchError("key activation pending")
        parts = ("private", "meta", "keyid", "secret", "passphrase")
        return self._vault.batch(
            expected_generation=expected_generation,
            stores=(),
            deletes=tuple(_name(label, part, staged=True) for part in parts),
        )

    def hmac_signer(
        self, label: str, *, base64_secret: bool = False, require_passphrase: bool = False
    ) -> HmacSigningKey:
        if not all(_boolean(value) for value in (base64_secret, require_passphrase)):
            raise KeyMismatchError("credential input refused")
        generation = self._vault.generation()
        secret = passphrase = None
        result = None
        try:
            with self._vault.fetch(_name(label, "keyid", staged=False)) as value:
                key_id = value.reveal().decode("ascii")
            secret = self._vault.fetch(_name(label, "secret", staged=False))
            if base64_secret:
                with secret.view() as window:
                    decoded = base64.b64decode(window, validate=True)
                secret.wipe()
                secret = Secret(decoded)
                del decoded
            if require_passphrase:
                passphrase = self._vault.fetch(_name(label, "passphrase", staged=False))
            if self._vault.generation() != generation:
                raise VaultGenerationChangedError
            result = HmacSigningKey(secret, key_id, passphrase, load_generation=generation)
        finally:
            if result is None:
                if secret is not None:
                    secret.wipe()
                if passphrase is not None:
                    passphrase.wipe()
        return result


class HmacSigningKey(_NoExport):
    """Opaque HMAC material stays in vault-owned Secret buffers until close.

    API id/passphrase access is only for the in-box signer/sender. It is not a
    portal export or a device/venue admission proof. No HMAC key bytes leave.
    """

    __slots__ = ("_api_key_id", "_load_generation", "_passphrase", "_secret")

    def __init__(
        self,
        secret: Secret,
        api_key_id: str,
        passphrase: Secret | None,
        *,
        load_generation: int | None = None,
    ) -> None:
        if (
            type(secret) is not Secret
            or (passphrase is not None and type(passphrase) is not Secret)
            or type(api_key_id) is not str
            or not 0 < len(api_key_id) <= _MAX_HEADER_CHARS
            or not all(_HEADER_LOW <= ord(ch) <= _HEADER_HIGH for ch in api_key_id)
        ):
            raise KeyMismatchError("HMAC holder refused")
        self._secret, self._api_key_id, self._passphrase = (
            secret,
            _header_id(api_key_id),
            passphrase,
        )
        self._load_generation = _load_generation(load_generation)

    def __repr__(self) -> str:
        return "***"

    def __str__(self) -> str:
        return "***"

    @property
    def api_key_id(self) -> str:
        return _header_id(self._api_key_id)

    @property
    def load_generation(self) -> int | None:
        if self._secret.is_wiped or (self._passphrase is not None and self._passphrase.is_wiped):
            return None
        return self._load_generation

    def passphrase(self) -> str:
        if self._passphrase is None:
            raise KeyNotFoundError("passphrase unavailable")
        result = None
        try:
            with self._passphrase.view() as value:
                result = bytes(value).decode("ascii")
            if not 0 < len(result) <= _MAX_HEADER_CHARS or not all(
                _HEADER_LOW <= ord(ch) <= _HEADER_HIGH for ch in result
            ):
                result = None
        except Exception:  # noqa: BLE001 -- Foreign crypto/codec text never escapes fixed refusals.
            result = None
        if result is None:
            raise KeyMismatchError("passphrase refused")
        return result

    def sign(self, message: bytes, *, sha512: bool = False) -> bytes:
        from cryptography.hazmat.primitives import hashes, hmac  # noqa: PLC0415 -- SI4 loads crypto only at an operation boundary.

        if type(message) is not bytes or not _boolean(sha512) or type(self._secret) is not Secret:
            raise KeyMismatchError("HMAC input refused")
        result = None
        holder = None
        try:
            with self._secret.view() as value:
                holder = hmac.HMAC(value, hashes.SHA512() if sha512 else hashes.SHA256())
                holder.update(message)
                result = holder.finalize()
        except Exception:  # noqa: BLE001 -- Foreign crypto/codec text never escapes fixed refusals.
            result = None
        finally:
            holder = None
            del self, message
        if type(result) is not bytes:
            raise KeyMismatchError("HMAC operation refused")
        return result

    def close(self) -> None:
        self._secret.wipe()
        if self._passphrase is not None:
            self._passphrase.wipe()
