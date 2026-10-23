"""The private schema1 index codec, without authentication or storage.

Owner: Linuxdesign sections5/7/11; index-codec-root-scope-01a16039 cache grant.
Root's explicit implementation defaults resolve the eight former codec gaps;
they do not amend userpolicy, TW2, frozenwire or actual SI3 placement/grants.

Only authenticated-envelope composition may use a decoded index for a vault.
Canonical bytes alone confer no authentication, signing or entrytag guarantee.
The codec accepts metadata/ciphertext, never Secret, crypto or nonce callbacks.
Records redact accidental rendering; immutable/interpreter copies cannot be
erased reliably and arbitrary same-process introspection is outside this bound.
"""

import base64
import binascii
import json
from dataclasses import dataclass
from typing import NoReturn, TypeGuard

from trader_safebox.vault.errors import (
    InvalidNameError,
    VaultFileCorruptError,
    VaultUnavailableError,
)
from trader_safebox.vault.fileformat import HEADER_BYTES, MAX_FILE_BYTES
from trader_safebox.vault.vault import validate_entry_name, validate_namespace

_SCHEMA = 1
_MAX_ENTRIES = 512
_NONCE_BYTES = 12
_TAG_BYTES = 16
_MAX_SEALED_BYTES = 65536 + _TAG_BYTES
_MAX_JSON_BYTES = MAX_FILE_BYTES - HEADER_BYTES - _TAG_BYTES
_MAX_DEPTH = 3  # Rootobject -> entriesarray -> entryobject; fields are scalars.
_UINT64_MAX = 2**64 - 1
_UINT64_TEXT = str(_UINT64_MAX)
_B64_ALPHABET = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
_TOP_FIELDS = frozenset({"schema", "namespace", "entries"})
_ENTRY_FIELDS = frozenset({"name", "created_utc_ns", "updated_utc_ns", "nonce", "sealed"})
_INDEX_FRAME = b'{"entries":[],"namespace":"","schema":1}'
_RECORD_FRAME = b'{"created_utc_ns":,"name":"","nonce":"","sealed":"","updated_utc_ns":}'
type _RecordFields = tuple[str, int, int, bytes, bytes]
type _IndexFields = tuple[str, tuple[_RecordFields, ...]]


class _CodecRefusalError(ValueError):
    """Private closed parser hook refusal; never expose a foreign parser error."""


def _operation_refusal() -> NoReturn:
    raise VaultUnavailableError("vault index operation refused")


def _corrupt() -> NoReturn:
    raise VaultFileCorruptError


def _bad_namespace() -> NoReturn:
    raise InvalidNameError("vault namespace refused")


class _Redacted:
    __slots__ = ()

    def __repr__(self) -> str:
        return "***"

    def __str__(self) -> str:
        return "***"

    def __format__(self, format_spec: str) -> str:
        del format_spec
        return "***"

    def __reduce_ex__(self, protocol: object) -> NoReturn:
        del self, protocol
        raise TypeError("vault index records cannot be pickled or copied")


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class _EntryRecord(_Redacted):
    name: str
    created_utc_ns: int
    updated_utc_ns: int
    nonce: bytes
    sealed: bytes

    def __post_init__(self) -> None:
        valid = _capture_record(self) is not None
        del self
        if not valid:
            _operation_refusal()


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class _VaultIndex(_Redacted):
    namespace: str
    entries: tuple[_EntryRecord, ...]

    def __post_init__(self) -> None:
        valid = _capture_index(self) is not None
        del self
        if not valid:
            _operation_refusal()


def _entry_name(value: object) -> TypeGuard[str]:
    if type(value) is not str:
        return False
    try:
        validate_entry_name(value)
    except InvalidNameError:
        return False
    return True


def _namespace(value: object) -> TypeGuard[str]:
    if type(value) is not str:
        return False
    try:
        validate_namespace(value)
    except InvalidNameError:
        return False
    return True


def _uint64(value: object) -> TypeGuard[int]:
    return type(value) is int and 0 <= value <= _UINT64_MAX


def _record_fields(
    name: object, created: object, updated: object, nonce: object, sealed: object
) -> _RecordFields | None:
    if (
        _entry_name(name)
        and _uint64(created)
        and _uint64(updated)
        and type(nonce) is bytes
        and len(nonce) == _NONCE_BYTES
        and type(sealed) is bytes
        and len(sealed) <= _MAX_SEALED_BYTES
    ):
        return name, created, updated, nonce, sealed
    return None


def _capture_record(value: object) -> _RecordFields | None:
    if type(value) is not _EntryRecord:
        return None
    return _record_fields(
        value.name, value.created_utc_ns, value.updated_utc_ns, value.nonce, value.sealed
    )


def _records(value: object, *, sort: bool) -> tuple[_RecordFields, ...] | None:
    if type(value) is not tuple or len(value) > _MAX_ENTRIES:
        return None
    captured = []
    for record in value:
        fields = _capture_record(record)
        if fields is None:
            return None
        captured.append(fields)
    if sort:
        captured.sort(key=lambda fields: fields[0])
    previous = ""
    for fields in captured:
        if fields[0] <= previous:
            return None
        previous = fields[0]
    return tuple(captured)


def _capture_index(value: object) -> _IndexFields | None:
    if type(value) is not _VaultIndex:
        return None
    namespace, entries = value.namespace, value.entries
    if not _namespace(namespace):
        return None
    records = _records(entries, sort=False)
    if records is None:
        return None
    return namespace, records


def make_record(
    name: str,
    nonce: bytes,
    sealed: bytes,
    *,
    created_utc_ns: int,
    updated_utc_ns: int,
) -> _EntryRecord:
    """Accept explicit metadata; no clock read, coercion or timestamp ordering."""
    result = fields = None
    try:
        fields = _record_fields(name, created_utc_ns, updated_utc_ns, nonce, sealed)
        if fields is not None:
            result = _EntryRecord(*fields)
    except Exception:  # noqa: BLE001 -- No foreign input or validator error escapes.
        result = None
    finally:
        del name, nonce, sealed, created_utc_ns, updated_utc_ns
        fields = None
    if result is None:
        _operation_refusal()
    return result


def make_index(namespace: str, entries: tuple[_EntryRecord, ...]) -> _VaultIndex:
    """Snapshot exact records and return one name-sorted immutable tuple."""
    result = captured = records = None
    try:
        if _namespace(namespace):
            captured = _records(entries, sort=True)
            if captured is not None:
                records = tuple(_EntryRecord(*fields) for fields in captured)
                result = _VaultIndex(namespace, records)
    except Exception:  # noqa: BLE001 -- Fixed refusals never retain offered record data.
        result = None
    finally:
        del namespace, entries
        captured = records = None
    if result is None:
        _operation_refusal()
    return result


def _b64_size(length: int) -> int:
    return (length * 4 + 2) // 3


def _canonical_size(fields: _IndexFields) -> int:
    # All names were already proven native ASCII without JSON-escape characters.
    # Only small native decimal timestamp texts are constructed here; NO binary
    # encoding or JSON output is allocated before this exact physical budget.
    namespace, records = fields
    size = len(_INDEX_FRAME) + len(namespace) + max(len(records) - 1, 0)
    for name, created, updated, _nonce, sealed in records:
        size += (
            len(_RECORD_FRAME)
            + len(name)
            + len(str(created))
            + len(str(updated))
            + _b64_size(_NONCE_BYTES)
            + _b64_size(len(sealed))
        )
    return size


def _b64_encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _plain_index(fields: _IndexFields) -> dict[str, object]:
    namespace, records = fields
    entries = [
        {
            "name": name,
            "created_utc_ns": created,
            "updated_utc_ns": updated,
            "nonce": _b64_encode(nonce),
            "sealed": _b64_encode(sealed),
        }
        for name, created, updated, nonce, sealed in records
    ]
    return {"schema": _SCHEMA, "namespace": namespace, "entries": entries}


def encode_index(index: _VaultIndex) -> bytes:
    """Preflight exact size before allocating any binary/JSON representation."""
    result = captured = plain = text = candidate = None
    try:
        captured = _capture_index(index)
        if captured is not None:
            expected = _canonical_size(captured)
            if expected <= _MAX_JSON_BYTES:
                plain = _plain_index(captured)
                text = json.dumps(
                    plain, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
                )
                candidate = text.encode("ascii")
                if len(candidate) == expected:
                    result = candidate
                candidate = None
    except Exception:  # noqa: BLE001 -- A serialization refusal must never echo the index.
        result = None
    finally:
        del index
        captured = plain = text = candidate = None
    if result is None:
        _operation_refusal()
    return result


def _depth_ok(text: str) -> bool:
    depth = 0
    quoted = escaped = False
    for character in text:
        if quoted:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                quoted = False
        elif character == '"':
            quoted = True
        elif character in "[{":
            depth += 1
            if depth > _MAX_DEPTH:
                return False
        elif character in "]}":
            depth -= 1
            if depth < 0:
                return False
    return not quoted and depth == 0


def _json_integer(token: str) -> int:
    valid = (
        type(token) is str
        and token.isascii()
        and token.isdecimal()
        and len(token) <= len(_UINT64_TEXT)
        and (len(token) < len(_UINT64_TEXT) or token <= _UINT64_TEXT)
    )
    if not valid:
        del token
        raise _CodecRefusalError
    return int(token)


def _no_number(token: str) -> NoReturn:
    del token
    raise _CodecRefusalError


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        del pairs, result
        raise _CodecRefusalError
    return result


def _binary(value: object, *, exact: int | None, maximum: int) -> bytes | None:
    result = padded = decoded = None
    try:
        if (
            type(value) is str
            and len(value) <= _b64_size(maximum)
            and len(value) % 4 != 1
            and value.isascii()
            and all(character in _B64_ALPHABET for character in value)
        ):
            padded = value + "=" * (-len(value) % 4)
            decoded = base64.b64decode(padded, altchars=b"-_", validate=True)
            if (
                type(decoded) is bytes
                and len(decoded) <= maximum
                and (exact is None or len(decoded) == exact)
                and _b64_encode(decoded) == value
            ):
                result = decoded
    except (ValueError, binascii.Error):
        result = None
    finally:
        del value
        padded = decoded = None
    return result


def _entry_from_plain(plain: object) -> _EntryRecord | None:
    if type(plain) is not dict or set(plain) != _ENTRY_FIELDS:
        return None
    nonce = _binary(plain["nonce"], exact=_NONCE_BYTES, maximum=_NONCE_BYTES)
    sealed = _binary(plain["sealed"], exact=None, maximum=_MAX_SEALED_BYTES)
    fields = _record_fields(
        plain["name"], plain["created_utc_ns"], plain["updated_utc_ns"], nonce, sealed
    )
    return None if fields is None else _EntryRecord(*fields)


def _from_plain(plain: object) -> _VaultIndex | None:
    if type(plain) is not dict and set(plain) != _TOP_FIELDS:
        return None
    schema, namespace, entries = plain["schema"], plain["namespace"], plain["entries"]
    if (
        type(schema) is not int
        or schema != _SCHEMA
        or not _namespace(namespace)
        or type(entries) is not list
        or len(entries) > _MAX_ENTRIES
    ):
        return None
    records = []
    for entry in entries:
        record = _entry_from_plain(entry)
        if record is None:
            return None
        records.append(record)
    return _VaultIndex(namespace, tuple(records))


def decode_index(data: bytes, *, expected_namespace: str) -> _VaultIndex:
    """Check plaintext structure/context only; this function does not authenticate."""
    result = text = plain = model = canonical = None
    namespace_valid = False
    try:
        namespace_valid = _namespace(expected_namespace)
        if namespace_valid and type(data) is bytes and len(data) <= _MAX_JSON_BYTES:
            text = data.decode("ascii")
            if _depth_ok(text):
                plain = json.loads(
                    text,
                    parse_int=_json_integer,
                    parse_float=_no_number,
                    parse_constant=_no_number,
                    object_pairs_hook=_unique_pairs,
                )
                model = _from_plain(plain)
                if model is not None and model.namespace == expected_namespace:
                    canonical = encode_index(model)
                    if canonical == data:
                        result = model
    except Exception:  # noqa: BLE001 -- Drop foreign parse/base64/validation context first.
        result = None
    finally:
        del data, expected_namespace
        text = plain = model = canonical = None
    if result is None:
        if not namespace_valid:
            _bad_namespace()
        _corrupt()
    return result
