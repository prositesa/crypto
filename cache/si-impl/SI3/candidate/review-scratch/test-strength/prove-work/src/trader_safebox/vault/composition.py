"""Compose reviewed byte/model primitives, without I/O, clock or runtime authority.

Owner: Linuxdesign sections5/7/11; composition-root-scope-01a16039 cache grant.
This layer authenticates an indexfile and its configured namespace, or one
explicitly named entry value. It is not FileVault, a storage commit or signing
permission. Explicit record timestamps are authenticated inside the wholefile,
not independently by entryAAD. No currenttime or ordering rule is introduced.

Detached native holders prevent caller-field donation after nonce selection.
No new rawkey/plaintext copy is made. Immutable/library/caller copies cannot be
erased reliably, and arbitrary same-process Python introspection is not isolated.
"""

from collections.abc import Callable
from typing import NoReturn

from trader_safebox.vault import entry_payload as _entry
from trader_safebox.vault import envelope as _envelope
from trader_safebox.vault import index_codec as _codec
from trader_safebox.vault.envelope import _callable, _valid_subkeys
from trader_safebox.vault.errors import (
    InvalidNameError,
    SecretTooLargeError,
    SecretWipedError,
    VaultFileCorruptError,
    VaultFormatError,
    VaultKeyMissingError,
    VaultKeyWrongError,
    VaultUnavailableError,
)
from trader_safebox.vault.fileformat import VaultHeader
from trader_safebox.vault.index_codec import (
    _capture_index,
    _capture_record,
    _entry_name,
    _EntryRecord,
    _namespace,
    _uint64,
    _VaultIndex,
)
from trader_safebox.vault.secret import Secret
from trader_safebox.vault.subkeys import Subkeys

_REASONS: dict[str, dict[type[Exception], str]] = {
    "NAMES": {InvalidNameError: "NAME"},
    "FILE_OPEN": {
        VaultFileCorruptError: "CORRUPT",
        VaultFormatError: "FORMAT",
        VaultKeyMissingError: "MISSING",
        VaultKeyWrongError: "WRONG",
    },
    "INDEX_OPEN": {InvalidNameError: "NAME", VaultFileCorruptError: "CORRUPT"},
    "VALUE_SEAL": {SecretTooLargeError: "SIZE", SecretWipedError: "WIPED"},
    "VALUE_OPEN": {VaultFileCorruptError: "CORRUPT"},
}


def _failure(stage: str, error: Exception) -> str:
    return _REASONS.get(stage, {}).get(type(error), "UNAVAILABLE")


def _refuse(reason: str) -> NoReturn:
    closed = {
        "CORRUPT": VaultFileCorruptError,
        "FORMAT": VaultFormatError,
        "MISSING": VaultKeyMissingError,
        "WRONG": VaultKeyWrongError,
    }.get(reason)
    if closed is not None:
        raise closed
    if reason == "NAME":
        raise InvalidNameError("vault name or namespace refused")
    if reason == "SIZE":
        raise SecretTooLargeError("vault value exceeds its byte limit")
    if reason == "WIPED":
        raise SecretWipedError("the secret was wiped")
    raise VaultUnavailableError("vault composition operation refused")


def _name_refusal() -> NoReturn:
    raise InvalidNameError("vault name or namespace refused")


def _held_keys(value: object) -> Subkeys | None:
    if not _valid_subkeys(value):
        return None
    return Subkeys(value.key_id, value.index, value.entry)


def _held_index(value: object) -> _VaultIndex | None:
    fields = _capture_index(value)
    if fields is None:
        return None
    return _VaultIndex(fields[0], tuple(_EntryRecord(*record) for record in fields[1]))


def seal_index_file(
    subkeys: Subkeys,
    index: _VaultIndex,
    generation: int,
    written_utc_ns: int,
    nonce_source: Callable[[int], bytes],
    *,
    expected_namespace: str,
) -> bytes:
    """Validate/snapshot/encode once before the envelope invokes nonce_source."""
    result = held_keys = held_index = payload = None
    reason, stage = "UNAVAILABLE", "SHAPE"
    try:
        held_keys = _held_keys(subkeys)
        if (
            held_keys is not None
            and _uint64(generation)
            and _uint64(written_utc_ns)
            and _callable(nonce_source)
        ):
            stage = "NAMES"
            if not _namespace(expected_namespace):
                _name_refusal()
            stage = "INDEX"
            held_index = _held_index(index)
            if held_index is not None and held_index.namespace == expected_namespace:
                stage = "ENCODE"
                payload = _codec.encode_index(held_index)
                stage = "FILE_SEAL"
                result = _envelope.seal_payload(
                    held_keys, payload, generation, written_utc_ns, nonce_source
                )
    except Exception as error:  # noqa: BLE001 -- Rebuild only a stage-closed safe error.
        reason = _failure(stage, error)
    finally:
        del subkeys, index, generation, written_utc_ns, nonce_source, expected_namespace
        held_keys = held_index = payload = None
    if result is None:
        _refuse(reason)
    return result


def open_index_file(
    data: bytes, candidates: tuple[Subkeys, ...], *, expected_namespace: str
) -> tuple[VaultHeader, _VaultIndex, Subkeys]:
    """Preserve parser/key/auth precedence, then validate the configured index."""
    result = header = payload = selected = index = None
    reason, stage = "UNAVAILABLE", "FILE_OPEN"
    try:
        header, payload, selected = _envelope.open_payload(data, candidates)
        stage = "INDEX_OPEN"
        index = _codec.decode_index(payload, expected_namespace=expected_namespace)
        result = header, index, selected
    except Exception as error:  # noqa: BLE001 -- No opaque data or foreign context escapes.
        reason = _failure(stage, error)
    finally:
        del data, candidates, expected_namespace
        header = payload = selected = index = None
    if result is None:
        _refuse(reason)
    return result


def seal_entry_record(
    subkeys: Subkeys,
    namespace: str,
    name: str,
    value: Secret,
    nonce_source: Callable[[int], bytes],
    *,
    created_utc_ns: int,
    updated_utc_ns: int,
) -> _EntryRecord:
    """Require explicit metadata before delegating the sole plaintext snapshot."""
    result = held_keys = sealed = None
    reason, stage = "UNAVAILABLE", "SHAPE"
    try:
        held_keys = _held_keys(subkeys)
        if held_keys is not None and type(value) is Secret and _callable(nonce_source):
            stage = "NAMES"
            if not _namespace(namespace) or not _entry_name(name):
                _name_refusal()
            stage = "METADATA"
            if _uint64(created_utc_ns) and _uint64(updated_utc_ns):
                stage = "VALUE_SEAL"
                sealed = _entry.seal_value(held_keys, namespace, name, value, nonce_source)
                stage = "RECORD_FACTORY"
                result = _codec.make_record(
                    name,
                    sealed.nonce,
                    sealed.sealed,
                    created_utc_ns=created_utc_ns,
                    updated_utc_ns=updated_utc_ns,
                )
    except Exception as error:  # noqa: BLE001 -- Preserve expected errors at their stage only.
        reason = _failure(stage, error)
    finally:
        del subkeys, namespace, name, value, nonce_source, created_utc_ns, updated_utc_ns
        held_keys = sealed = None
    if result is None:
        _refuse(reason)
    return result


def open_entry_record(subkeys: Subkeys, namespace: str, record: _EntryRecord) -> Secret:
    """Open only this captured stored name; return a new caller-owned Secret."""
    result = held_keys = fields = sealed = None
    reason, stage = "UNAVAILABLE", "SHAPE"
    try:
        held_keys = _held_keys(subkeys)
        if held_keys is not None:
            stage = "NAMES"
            if not _namespace(namespace):
                _name_refusal()
            stage = "RECORD"
            fields = _capture_record(record)
            if fields is None:
                reason = "CORRUPT"
            else:
                sealed = _entry.SealedValue(fields[3], fields[4])
                stage = "VALUE_OPEN"
                result = _entry.open_value(held_keys, namespace, fields[0], sealed)
    except Exception as error:  # noqa: BLE001 -- Stored record text is never an error message.
        reason = _failure(stage, error)
    finally:
        del subkeys, namespace, record
        held_keys = fields = sealed = None
    if result is None:
        _refuse(reason)
    return result
