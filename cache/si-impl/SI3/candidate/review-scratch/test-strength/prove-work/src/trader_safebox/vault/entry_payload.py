"""A Secret bound to exact entry AAD; no index, EntryRecord, JSON or storage.

Owner: linux-design/result.json research[1] sections5/11, SI3/L6; cache-only
entry-payload-root-scope-01a16039. Placement/grants remain a later root decision.

Caller-owned Secret is never consumed. A private mutable plaintext snapshot is
wiped after sealing, including failures. Read-only views alone are mutable-owner
aliases, so the borrow is released before invoking any external nonce callback.
AEAD/library immutable copies cannot be guaranteed wiped. Open returns only a
new caller-owned Secret, never private plaintext bytes through the public API.
Captured references prevent callback field donation, not same-process Python
frame introspection or arbitrary code with access to this interpreter.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import NoReturn

from cryptography.exceptions import InvalidTag

from trader_safebox.vault.envelope import _valid_subkeys
from trader_safebox.vault.errors import (
    InvalidNameError,
    SecretTooLargeError,
    SecretWipedError,
    VaultFileCorruptError,
    VaultUnavailableError,
)
from trader_safebox.vault.secret import Secret
from trader_safebox.vault.subkeys import Subkeys
from trader_safebox.vault.vault import validate_entry_name, validate_namespace

_AAD_PREFIX = b"trader-vault/1/entry\0"
_NONCE_BYTES = 12
_TAG_BYTES = 16
_MAX_VALUE_BYTES = 65536
_MAX_SEALED_BYTES = _MAX_VALUE_BYTES + _TAG_BYTES


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class SealedValue:
    """Opaque ciphertext fields only; shape is checked before opening untrusted data."""

    nonce: bytes
    sealed: bytes

    def __repr__(self) -> str:
        return "***"

    def __str__(self) -> str:
        return "***"

    def __format__(self, format_spec: str) -> str:
        del format_spec
        return "***"


def _names(namespace: object, name: object) -> tuple[bytes, bytes]:
    if type(namespace) is not str or type(name) is not str:
        del namespace, name
        raise InvalidNameError("vault entry name or namespace refused")
    return (
        validate_namespace(namespace).encode("ascii"),
        validate_entry_name(name).encode("ascii"),
    )


def _snapshot(value: Secret) -> bytearray:
    with value.view() as window:
        if window.nbytes > _MAX_VALUE_BYTES:
            raise SecretTooLargeError("vault value exceeds its byte limit")
        if window.nbytes == 0:
            raise VaultUnavailableError("vault entry operation refused")
        return bytearray(window)


def _callable(value: object) -> bool:
    return callable(value)


def _refuse(problem: str) -> NoReturn:
    if problem == "NAME":
        raise InvalidNameError("vault entry name or namespace refused")
    if problem == "SIZE":
        raise SecretTooLargeError("vault value exceeds its byte limit")
    if problem == "WIPED":
        raise SecretWipedError("the secret was wiped")
    if problem == "CORRUPT":
        raise VaultFileCorruptError
    raise VaultUnavailableError("vault entry operation refused")


def seal_value(
    subkeys: Subkeys,
    namespace: str,
    name: str,
    value: Secret,
    nonce_source: Callable[[int], bytes],
) -> SealedValue:
    """Copy1..65536 real bytes and hold entry AEAD/context before nonce callback."""
    result = None
    problem, stage = "UNAVAILABLE", "SHAPE"
    snapshot = None
    key_id = entry_aead = aad = namespace_bytes = name_bytes = None
    nonce = ciphertext = None
    try:
        if _valid_subkeys(subkeys) and type(value) is Secret and _callable(nonce_source):
            stage = "NAMES"
            namespace_bytes, name_bytes = _names(namespace, name)
            key_id, entry_aead = subkeys.key_id, subkeys.entry
            aad = _AAD_PREFIX + key_id + namespace_bytes + b"\0" + name_bytes
            stage = "VALUE"
            snapshot = _snapshot(value)
            size = len(snapshot)
            stage = "CALLBACK"
            nonce = nonce_source(_NONCE_BYTES)
            if type(nonce) is bytes and len(nonce) == _NONCE_BYTES:
                ciphertext = entry_aead.encrypt(nonce, snapshot, aad)
                if type(ciphertext) is bytes and len(ciphertext) == size + _TAG_BYTES:
                    result = SealedValue(nonce, ciphertext)
    except Exception as error:  # noqa: BLE001 -- Never retain foreign callback/crypto text.
        if stage == "NAMES" and isinstance(error, InvalidNameError):
            problem = "NAME"
        elif stage == "VALUE" and isinstance(error, SecretTooLargeError):
            problem = "SIZE"
        elif stage == "VALUE" and isinstance(error, SecretWipedError):
            problem = "WIPED"
    finally:
        if snapshot is not None:
            for offset in range(len(snapshot)):
                snapshot[offset] = 0
        snapshot = None
        del subkeys, namespace, name, value, nonce_source
        key_id = entry_aead = aad = namespace_bytes = name_bytes = None
        nonce = ciphertext = None
    if result is None:
        _refuse(problem)
    return result


def open_value(subkeys: Subkeys, namespace: str, name: str, sealed: SealedValue) -> Secret:
    """Refuse oversized ciphertext before decrypt; return authenticated nonempty Secret."""
    result = None
    problem, stage = "UNAVAILABLE", "SHAPE"
    key_id = entry_aead = aad = namespace_bytes = name_bytes = None
    nonce = ciphertext = plaintext = None
    try:
        if _valid_subkeys(subkeys):
            stage = "NAMES"
            namespace_bytes, name_bytes = _names(namespace, name)
            key_id, entry_aead = subkeys.key_id, subkeys.entry
            aad = _AAD_PREFIX + key_id + namespace_bytes + b"\0" + name_bytes
            stage = "CIPHERTEXT"
            problem = "CORRUPT"
            if type(sealed) is SealedValue:
                nonce, ciphertext = sealed.nonce, sealed.sealed
                if (
                    type(nonce) is bytes
                    and len(nonce) == _NONCE_BYTES
                    and type(ciphertext) is bytes
                    and len(ciphertext) <= _MAX_SEALED_BYTES
                ):
                    try:
                        plaintext = entry_aead.decrypt(nonce, ciphertext, aad)
                    except InvalidTag:
                        problem = "CORRUPT"
                    else:
                        if type(plaintext) is bytes and 1 <= len(plaintext) <= _MAX_VALUE_BYTES:
                            result = Secret(plaintext)
    except Exception as error:  # noqa: BLE001 -- No untrusted blob or foreign context escapes.
        problem = "UNAVAILABLE"
        if stage == "NAMES" and isinstance(error, InvalidNameError):
            problem = "NAME"
    finally:
        del subkeys, namespace, name, sealed
        key_id = entry_aead = aad = namespace_bytes = name_bytes = None
        nonce = ciphertext = plaintext = None
    if result is None:
        _refuse(problem)
    return result
