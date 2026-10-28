"""Local key generation and the key-pair store: key pairs whose private half stays in the Vault.

Owner document: SECURITY.md SC-D03 (1) (trade key = self-generated Ed25519, fallback RSA, RD-Q-28;
    "a self-generated private key never leaves Core; only the public key is shown"), section 4,
    DEPLOYMENT_DESKTOP.md DP-W2 ("program generates key pairs locally and shows public keys");
    research/binance.md BX-SEC-03 (Ed25519 is documented for the WebSocket API; whether ``fapi``
    REST accepts it is BX-PROBE-14, still REQUIRES_VERIFICATION), BX-SEC-02 (RSA is documented for
    REST: PKCS#8, RSASSA-PKCS1-v1_5, SHA-256), BX-SEC-07 (``-4057`` invalid api public key).
Filled in: Phase 2 (AR-P-02, Vault).

Two algorithms (``KeyAlgorithm``). Ed25519 is the default (RD-Q-28). RSA-2048 is the fallback for
the case that BX-PROBE-14 shows ``fapi`` REST refusing an Ed25519 signature (``-1022`` or
``-2014`` on the first signed read): ``generate(label, KeyAlgorithm.RSA_2048)`` makes the pair,
``signer`` returns an ``RsaSigner`` (RSASSA-PKCS1-v1_5, SHA-256; the transport turns its raw
signature into the base64 text Binance expects). An RSA-2048 private key is about 1,2 KB as PKCS#8
DER; the native Linux FileVault stores it in the authenticated encrypted index. The retained
Windows implementation does not fit it in a Credential Manager blob (2,560 bytes, stored as
UTF-16 base64), so on the
real Windows vault it needs the DPAPI overflow directory (``WindowsVault(overflow_dir=...)``); a
vault without one refuses it (``SecretTooLargeError``) and ``generate`` leaves nothing behind.

Entries in the Vault (names follow ``ENTRY_NAME_PATTERN``, so a label can be recorded under a
``sec.target.<name>`` key):

    ``key_<label>_private``  the private key as PKCS#8 DER (48 bytes for Ed25519, about 1,2 KB for
                             RSA-2048), a secret
    ``key_<label>_meta``     JSON ``KeyRecord``: algorithm, PUBLIC key, fingerprint, creation time,
                             and the API key id once the user has set it (not a secret, stored
                             with the key as the task requires)

Who reads the private entry. ``KeyManager`` asks the Vault for ``key_<label>_private`` in these
places and no other: ``verify`` and ``signer`` (they load the key), ``generate`` (the read-back
check after the write, and the existence test that refuses to overwrite a leftover private entry
whose record is missing) and ``delete`` of a half pair by the ``key delete`` command (same existence
test). ``record``, ``public_key_pem``, ``api_key_id``, ``list_keys`` and ``set_api_key_id`` read the
``_meta`` entry only. The native Linux FileVault decrypts the authenticated index for existence
and names, but does not
decrypt an entry until fetch. Thus private-entry existence/list/delete do not decrypt the private
value; verify/signer fetch it once. Retained Windows-backend limits are historical:

* ``Vault.exists`` is not free of reads on Windows: ``CredRead`` has no existence-only form, so
  ``WindowsVault.exists`` loads the whole credential, and for a private key that is its base64 text
  in an ordinary ``str`` that cannot be wiped (see ``WindowsVault.exists``). This is why the checks
  above ask for the record first and why nothing here tests the private entry just to be thorough.
* ``Vault.names`` (``list_keys``) goes through ``CredEnumerate``, which returns the blobs of every
  matching credential together with their names; ``WindowsVault`` drops them undecoded, but the
  operating system API has already put them in this process.

A pair whose private entry is gone is therefore not detected by ``set_api_key_id`` or by the
``exchange`` read-key check; ``list_keys`` reports it as ``MISSING_PRIVATE`` and ``verify`` and
``signer`` refuse it (``KeyNotFoundError``).

The public key is exported in the form ``openssl pkey -pubout`` writes: a PEM ``PUBLIC KEY`` block
holding a DER ``SubjectPublicKeyInfo`` (for RSA also the form of ``openssl rsa -pubout``). That is
the form Binance's own Ed25519 guide shows for a self-generated key, as the authors recall it; the
official page was NOT read in this build (the Phase 2 network rule permits public futures endpoints
only), so the format is REQUIRES_VERIFICATION (SC-RV-04) until the user pastes it into Binance. A
rejection shows as error ``-4057``.

The fingerprint is the SHA-256 of the DER ``SubjectPublicKeyInfo`` (the bytes inside the PEM), in
lower-case hex, so the user can check it with
``openssl pkey -pubin -in public.pem -outform DER | openssl dgst -sha256``.
"""

import base64
import hashlib
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Literal

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey, RSAPublicKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
    load_der_private_key,
    load_der_public_key,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from trader.admin.vault.errors import (
    InvalidApiKeyIdError,
    InvalidNameError,
    KeyExistsError,
    KeyMismatchError,
    KeyNotFoundError,
    KeyRecordCorruptError,
    SecretNotFoundError,
    VaultError,
)
from trader.admin.vault.secret import Secret
from trader.admin.vault.vault import Vault, fits_pattern, printable_name
from trader_domain.clock import Clock

KEY_ENTRY_PREFIX: Final = "key_"
PRIVATE_ENTRY_SUFFIX: Final = "_private"
RECORD_ENTRY_SUFFIX: Final = "_meta"
# 2 to 24 characters: "key_" + label + "_private" stays inside the 41 characters of EB-08.
LABEL_PATTERN: Final = r"^[a-z][a-z0-9_]{1,23}$"
RECORD_SCHEMA_VERSION: Final = 1
# Engineering bound (no document id): Binance API keys are 64 alphanumeric characters (the
# comment of trader.config.secret_scan); the bounds leave room for a change of format and refuse
# an empty entry or a pasted paragraph.
API_KEY_ID_MIN_CHARS: Final = 16
API_KEY_ID_MAX_CHARS: Final = 128
API_KEY_ID_PATTERN: Final = rf"^[A-Za-z0-9_-]{{{API_KEY_ID_MIN_CHARS},{API_KEY_ID_MAX_CHARS}}}$"
# Engineering bounds (no document names a size): 2048 bits is the smallest RSA modulus with 112-bit
# security (NIST SP 800-57 part 1); 65537 is the public exponent OpenSSL and RFC 8017 recommend.
RSA_KEY_BITS: Final = 2048
RSA_PUBLIC_EXPONENT: Final = 65537


class KeyAlgorithm(StrEnum):
    """The key types the store can create: Ed25519 (RD-Q-28 default) and RSA-2048 (its fallback)."""

    ED25519 = "ed25519"
    RSA_2048 = "rsa-2048"


# How a message names the algorithm it expected (the texts of the Ed25519 case are the original
# ones; tests match on them).
_KEY_NAMES: Final = MappingProxyType(
    {KeyAlgorithm.ED25519: "an Ed25519", KeyAlgorithm.RSA_2048: "an RSA-2048"}
)

type PrivateKey = Ed25519PrivateKey | RSAPrivateKey
type PublicKey = Ed25519PublicKey | RSAPublicKey


class KeyStatus(StrEnum):
    """What a listing says about one label."""

    OK = "OK"
    MISSING_PRIVATE = "MISSING_PRIVATE"
    MISSING_RECORD = "MISSING_RECORD"
    CORRUPT_RECORD = "CORRUPT_RECORD"


class KeyRecord(BaseModel):
    """The public record stored next to a private key. Nothing in it is a secret."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    schema_version: Literal[1]
    label: str = Field(pattern=LABEL_PATTERN)
    algorithm: KeyAlgorithm
    public_key_spki_der_b64: str = Field(min_length=1)
    fingerprint_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    created_utc_ns: int = Field(ge=0)
    api_key_id: str | None = Field(default=None, pattern=API_KEY_ID_PATTERN, repr=False)

    def public_key_der(self) -> bytes:
        """The DER SubjectPublicKeyInfo of the public key."""
        return base64.b64decode(self.public_key_spki_der_b64, validate=True)


@dataclass(frozen=True, slots=True)
class GeneratedKey:
    """What ``generate`` returns: the record and the PEM to paste into the exchange."""

    record: KeyRecord
    public_key_pem: str


@dataclass(frozen=True, slots=True)
class KeySummary:
    """One line of a listing. Nothing in it is a secret; the API key id appears as a flag only."""

    label: str
    status: KeyStatus
    algorithm: KeyAlgorithm | None
    fingerprint_sha256: str | None
    created_utc_ns: int | None
    api_key_id_set: bool | None


def validate_label(label: str) -> str:
    """Return ``label`` when it is an acceptable key label.

    Raises:
        InvalidNameError: the label does not match ``LABEL_PATTERN``. The text is not echoed.
    """
    if not fits_pattern(LABEL_PATTERN, label):
        raise InvalidNameError(
            "invalid key label: use 2 to 24 characters, a-z 0-9 and underscore, "
            "starting with a letter"
        )
    return label


def validate_api_key_id(api_key_id: str) -> str:
    """Return ``api_key_id`` when it has the shape of an exchange API key id.

    Raises:
        InvalidApiKeyIdError: wrong characters or length. The text is not echoed.
    """
    if not fits_pattern(API_KEY_ID_PATTERN, api_key_id):
        raise InvalidApiKeyIdError(
            f"invalid API key id: use {API_KEY_ID_MIN_CHARS} to {API_KEY_ID_MAX_CHARS} "
            "characters, letters, digits, hyphen and underscore, no spaces"
        )
    return api_key_id


def private_entry(label: str) -> str:
    """The Vault entry that holds the private key of ``label``."""
    return f"{KEY_ENTRY_PREFIX}{validate_label(label)}{PRIVATE_ENTRY_SUFFIX}"


def record_entry(label: str) -> str:
    """The Vault entry that holds the public record of ``label``."""
    return f"{KEY_ENTRY_PREFIX}{validate_label(label)}{RECORD_ENTRY_SUFFIX}"


def public_key_der(public_key: PublicKey) -> bytes:
    """DER ``SubjectPublicKeyInfo`` of a public key."""
    return public_key.public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)


def fingerprint_sha256(spki_der: bytes) -> str:
    """SHA-256 of the DER ``SubjectPublicKeyInfo``, lower-case hex."""
    return hashlib.sha256(spki_der).hexdigest()


def _is_public_key_of(key: object, algorithm: KeyAlgorithm) -> bool:
    if algorithm is KeyAlgorithm.ED25519:
        return isinstance(key, Ed25519PublicKey)
    return isinstance(key, RSAPublicKey) and key.key_size == RSA_KEY_BITS


def _is_private_key_of(key: object, algorithm: KeyAlgorithm) -> bool:
    if algorithm is KeyAlgorithm.ED25519:
        return isinstance(key, Ed25519PrivateKey)
    return isinstance(key, RSAPrivateKey) and key.key_size == RSA_KEY_BITS


def public_key_pem(spki_der: bytes, algorithm: KeyAlgorithm = KeyAlgorithm.ED25519) -> str:
    """The PEM ``PUBLIC KEY`` block (SubjectPublicKeyInfo) for a DER public key of ``algorithm``.

    Raises:
        KeyRecordCorruptError: ``spki_der`` is not a public key, or not one of ``algorithm`` (an
            RSA key under an Ed25519 record is damage, not a second kind of record).
    """
    try:
        loaded = load_der_public_key(spki_der)
    except (ValueError, UnsupportedAlgorithm):
        raise KeyRecordCorruptError("the stored public key is not a valid public key") from None
    if not _is_public_key_of(loaded, algorithm):
        raise KeyRecordCorruptError(f"the stored public key is not {_KEY_NAMES[algorithm]} key")
    return loaded.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo).decode("ascii")


def _load_private(secret: Secret, algorithm: KeyAlgorithm) -> PrivateKey:
    """Load the private key of ``algorithm`` from its PKCS#8 DER; the bytes are read via a view.

    Raises:
        KeyMismatchError: the bytes are not a private key, or not one of ``algorithm``.
    """
    try:
        with secret.view() as window:
            loaded = load_der_private_key(window, password=None)
    except (ValueError, TypeError, UnsupportedAlgorithm):
        raise KeyMismatchError("the stored private key cannot be read") from None
    if isinstance(loaded, Ed25519PrivateKey | RSAPrivateKey) and _is_private_key_of(
        loaded, algorithm
    ):
        return loaded
    raise KeyMismatchError(f"the stored private key is not {_KEY_NAMES[algorithm]} key")


def _generate_rsa_2048() -> RSAPrivateKey:
    """A new RSA-2048 private key from the operating system's CSPRNG through OpenSSL."""
    return rsa.generate_private_key(public_exponent=RSA_PUBLIC_EXPONENT, key_size=RSA_KEY_BITS)


class Ed25519Signer:
    """Signs with a private key loaded from the Vault. It never exposes the key.

    The key sits inside OpenSSL memory owned by ``cryptography``; this code cannot overwrite it.
    """

    __slots__ = ("_key", "fingerprint_sha256", "label", "public_key_pem")

    def __init__(
        self, *, label: str, key: Ed25519PrivateKey, public_key_pem: str, fingerprint: str
    ) -> None:
        """Keep the loaded key together with the public facts that identify it."""
        self._key = key
        self.label = label
        self.public_key_pem = public_key_pem
        self.fingerprint_sha256 = fingerprint

    def sign(self, message: bytes) -> bytes:
        """The 64-byte Ed25519 signature of ``message``."""
        return self._key.sign(message)

    def __repr__(self) -> str:
        """Label and fingerprint only."""
        return f"Ed25519Signer(label={self.label!r}, fingerprint={self.fingerprint_sha256[:16]}...)"


class RsaSigner:
    """Signs with an RSA-2048 private key loaded from the Vault. It never exposes the key.

    RSASSA-PKCS1-v1_5 over SHA-256 (BX-SEC-02); ``sign`` returns the raw signature (256 bytes) and
    the transport turns it into base64. The key sits inside OpenSSL memory owned by
    ``cryptography``; this code cannot overwrite it.
    """

    __slots__ = ("_key", "fingerprint_sha256", "label", "public_key_pem")

    def __init__(
        self, *, label: str, key: RSAPrivateKey, public_key_pem: str, fingerprint: str
    ) -> None:
        """Keep the loaded key together with the public facts that identify it."""
        self._key = key
        self.label = label
        self.public_key_pem = public_key_pem
        self.fingerprint_sha256 = fingerprint

    def sign(self, message: bytes) -> bytes:
        """The RSASSA-PKCS1-v1_5 signature of ``message`` over its SHA-256 digest."""
        return self._key.sign(message, padding.PKCS1v15(), hashes.SHA256())

    def __repr__(self) -> str:
        """Label and fingerprint only."""
        return f"RsaSigner(label={self.label!r}, fingerprint={self.fingerprint_sha256[:16]}...)"


type VaultSigner = Ed25519Signer | RsaSigner


class KeyManager:
    """Creates, lists, shows and deletes the key pairs held in a ``Vault``."""

    def __init__(
        self,
        vault: Vault,
        clock: Clock,
        *,
        key_source: Callable[[], Ed25519PrivateKey] = Ed25519PrivateKey.generate,
        rsa_key_source: Callable[[], RSAPrivateKey] = _generate_rsa_2048,
        secret_observer: Callable[[Secret], None] | None = None,
    ) -> None:
        """Use ``vault`` for storage and ``clock`` for the creation time.

        ``key_source`` makes an Ed25519 key and ``rsa_key_source`` an RSA-2048 key; the defaults
        draw from the operating system's CSPRNG through OpenSSL. Tests pass a fixed key to run a
        known-answer check. ``secret_observer``, when given, is called with the new private key
        right after it is made, so that an output masker can learn the value before anything could
        print it (the commands pass ``Masker.add``); the observer must not keep the ``Secret``.
        """
        self._vault = vault
        self._clock = clock
        self._key_source = key_source
        self._rsa_key_source = rsa_key_source
        self._secret_observer = secret_observer

    # -- creation ----------------------------------------------------------------------------

    def generate(self, label: str, algorithm: KeyAlgorithm = KeyAlgorithm.ED25519) -> GeneratedKey:
        """Create a key pair, keep the private half in the Vault and return the public half.

        ``algorithm`` is Ed25519 unless the caller asks for the RSA-2048 fallback (RD-Q-28).
        Never overwrites: an existing pair under the label is a ``KeyExistsError``. If any step
        after the first write fails, both entries are removed again.

        Raises:
            KeyExistsError: an entry for the label exists.
            VaultError: the Vault refused (``SecretTooLargeError`` for an RSA key on a vault
                without a DPAPI overflow directory); ``KeyMismatchError``: the read-back check
                failed, or the key source made a key of another algorithm.
        """
        private_name = private_entry(label)
        record_name = record_entry(label)
        # Record first: a complete pair is refused after reading the public record only (an
        # existence test reads the whole credential on Windows; see the module docstring).
        if self._vault.exists(record_name) or self._vault.exists(private_name):
            raise KeyExistsError(f"a key pair labelled {printable_name(label)} already exists")
        key = self._new_key(algorithm)
        spki = public_key_der(key.public_key())
        record = KeyRecord(
            schema_version=RECORD_SCHEMA_VERSION,
            label=label,
            algorithm=algorithm,
            public_key_spki_der_b64=base64.b64encode(spki).decode("ascii"),
            fingerprint_sha256=fingerprint_sha256(spki),
            created_utc_ns=self._clock.now_utc_ns(),
            api_key_id=None,
        )
        private = Secret(key.private_bytes(Encoding.DER, PrivateFormat.PKCS8, NoEncryption()))
        try:
            if self._secret_observer is not None:
                self._secret_observer(private)
            self._vault.store(private_name, private)
            self._store_record(record)
            self._check_pair(label, record)
        except BaseException:
            for name in (private_name, record_name):
                with suppress(VaultError):
                    self._vault.delete(name)
            raise
        finally:
            private.wipe()
        return GeneratedKey(record=record, public_key_pem=public_key_pem(spki, algorithm))

    # -- reading -----------------------------------------------------------------------------

    def record(self, label: str) -> KeyRecord:
        """The public record of ``label``, checked against its own fingerprint.

        Raises:
            KeyNotFoundError: there is no record for the label.
            KeyRecordCorruptError: the record is unreadable or its fingerprint does not match.
        """
        try:
            stored = self._vault.fetch(record_entry(label))
        except SecretNotFoundError:
            raise KeyNotFoundError(f"no key pair labelled {printable_name(label)}") from None
        with stored:
            raw = stored.reveal()
        try:
            record = KeyRecord.model_validate_json(raw)
            spki = record.public_key_der()
        except (ValidationError, ValueError):
            raise KeyRecordCorruptError("the stored key record is unreadable") from None
        if record.label != label or fingerprint_sha256(spki) != record.fingerprint_sha256:
            raise KeyRecordCorruptError("the stored key record does not match its fingerprint")
        return record

    def public_key_pem(self, label: str) -> str:
        """The PEM public key of ``label`` (reads the record only)."""
        record = self.record(label)
        return public_key_pem(record.public_key_der(), record.algorithm)

    def api_key_id(self, label: str) -> str | None:
        """The API key id stored with ``label``, or None if the user has not set it."""
        return self.record(label).api_key_id

    def list_keys(self) -> tuple[KeySummary, ...]:
        """One summary per label found in the Vault, sorted.

        Fetches the ``_meta`` entries only. The enumeration itself makes the Windows API return the
        stored blobs (module docstring); they are dropped undecoded.
        """
        names = self._vault.names(KEY_ENTRY_PREFIX)
        labels: set[str] = set()
        for name in names:
            for suffix in (PRIVATE_ENTRY_SUFFIX, RECORD_ENTRY_SUFFIX):
                if name.endswith(suffix):
                    candidate = name.removeprefix(KEY_ENTRY_PREFIX).removesuffix(suffix)
                    with suppress(InvalidNameError):
                        labels.add(validate_label(candidate))
        return tuple(self._summary(label, names) for label in sorted(labels))

    def _summary(self, label: str, names: tuple[str, ...]) -> KeySummary:
        has_private = private_entry(label) in names
        if record_entry(label) not in names:
            return KeySummary(label, KeyStatus.MISSING_RECORD, None, None, None, None)
        try:
            record = self.record(label)
        except KeyRecordCorruptError:
            return KeySummary(label, KeyStatus.CORRUPT_RECORD, None, None, None, None)
        status = KeyStatus.OK if has_private else KeyStatus.MISSING_PRIVATE
        return KeySummary(
            label=label,
            status=status,
            algorithm=record.algorithm,
            fingerprint_sha256=record.fingerprint_sha256,
            created_utc_ns=record.created_utc_ns,
            api_key_id_set=record.api_key_id is not None,
        )

    # -- changing ----------------------------------------------------------------------------

    def set_api_key_id(self, label: str, api_key_id: str) -> None:
        """Store the exchange's API key id with the key pair of ``label``.

        Reads and writes the public record only; the private entry is not touched, not even to
        test that it exists. A pair that has lost its private half is flagged by ``list_keys`` and
        refused by ``verify`` and ``signer``, which are the places that need the private half.

        Raises:
            InvalidApiKeyIdError: the id has the wrong shape.
            KeyNotFoundError: there is no key pair (no record) of that label.
        """
        validate_api_key_id(api_key_id)
        current = self.record(label)
        fields = current.model_dump()
        fields["api_key_id"] = api_key_id
        self._store_record(KeyRecord.model_validate(fields))

    def delete(self, label: str) -> bool:
        """Remove the private key and the record of ``label``. True if either existed."""
        removed_private = self._vault.delete(private_entry(label))
        removed_record = self._vault.delete(record_entry(label))
        return removed_private or removed_record

    # -- checking and using ------------------------------------------------------------------

    def verify(self, label: str) -> None:
        """Check that the stored private key belongs to the stored public key.

        Raises:
            KeyNotFoundError: a half of the pair is missing.
            KeyMismatchError: the private key does not match, or cannot be read.
        """
        self._check_pair(label, self.record(label))

    def signer(self, label: str) -> VaultSigner:
        """Load the private key of ``label`` into a signer, after checking it matches the record.

        The signer is an ``Ed25519Signer`` or an ``RsaSigner`` as the record says; both have
        ``sign(message) -> bytes`` and the same public facts.
        """
        record = self.record(label)
        private = self._fetch_private(label)
        try:
            key = _load_private(private, record.algorithm)
        finally:
            private.wipe()
        if public_key_der(key.public_key()) != record.public_key_der():
            raise KeyMismatchError("the stored private key does not belong to the stored record")
        pem = public_key_pem(record.public_key_der(), record.algorithm)
        if isinstance(key, Ed25519PrivateKey):
            return Ed25519Signer(
                label=label, key=key, public_key_pem=pem, fingerprint=record.fingerprint_sha256
            )
        return RsaSigner(
            label=label, key=key, public_key_pem=pem, fingerprint=record.fingerprint_sha256
        )

    # -- internals ---------------------------------------------------------------------------

    def _new_key(self, algorithm: KeyAlgorithm) -> PrivateKey:
        key: PrivateKey = (
            self._key_source() if algorithm is KeyAlgorithm.ED25519 else self._rsa_key_source()
        )
        if not _is_private_key_of(key, algorithm):
            raise KeyMismatchError(f"the key source did not make {_KEY_NAMES[algorithm]} key")
        return key

    def _fetch_private(self, label: str) -> Secret:
        try:
            return self._vault.fetch(private_entry(label))
        except SecretNotFoundError:
            raise KeyNotFoundError(
                f"no private key for the label {printable_name(label)}"
            ) from None

    def _check_pair(self, label: str, record: KeyRecord) -> None:
        private = self._fetch_private(label)
        try:
            key = _load_private(private, record.algorithm)
        finally:
            private.wipe()
        if public_key_der(key.public_key()) != record.public_key_der():
            raise KeyMismatchError("the stored private key does not belong to the stored record")

    def _store_record(self, record: KeyRecord) -> None:
        payload = Secret(record.model_dump_json().encode("utf-8"))
        try:
            self._vault.store(record_entry(record.label), payload)
        finally:
            payload.wipe()
