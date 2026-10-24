"""The program's Linux vault v1 format and key-derived byte operations.

Owner: Linux vault design sections 5/7/11 and Q-SI3-1/A3 (until SI9).
Filled in: L6 interim program vault. SAFE_BOX owns a separate implementation;
the copies share public known-answer data and never import one another.

This is the sole program vault AEAD/HKDF importer. The six reviewed pure parts
are consolidated here without changing their format, bounds, capture-before-
callback order or closed errors. No filesystem, clock, signing or runtime
authority is supplied. Structural metadata alone is never authentication.
Mutable private snapshots are wiped where possible; immutable/library copies
and arbitrary same-process introspection are outside that guarantee.
"""

from dataclasses import dataclass
from struct import Struct
from trader.admin.vault.errors import VaultFileCorruptError, VaultFormatError
from typing import NoReturn
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from trader.admin.vault.errors import VaultUnavailableError
from trader.admin.vault.vaultkey import KEY_BYTES, VaultKey, VaultKeyWipedError
from collections.abc import Callable
from typing import NoReturn, TypeGuard
from cryptography.exceptions import InvalidTag
from trader.admin.vault.errors import (
    VaultFileCorruptError,
    VaultFormatError,
    VaultKeyMissingError,
    VaultKeyWrongError,
    VaultUnavailableError,
)
from trader.admin.vault.errors import (
    InvalidNameError,
    SecretTooLargeError,
    SecretWipedError,
    VaultFileCorruptError,
    VaultUnavailableError,
)
from trader.admin.vault.secret import Secret
from trader.admin.vault.vault import validate_entry_name, validate_namespace
import base64
import binascii
import json
from trader.admin.vault.errors import (
    InvalidNameError,
    VaultFileCorruptError,
    VaultUnavailableError,
)
from trader.admin.vault.errors import (
    InvalidNameError,
    SecretTooLargeError,
    SecretWipedError,
    VaultFileCorruptError,
    VaultFormatError,
    VaultKeyMissingError,
    VaultKeyWrongError,
    VaultUnavailableError,
)
from trader.admin.vault.vaultkey import IntakeProblem, KeyIntake


# Reviewed fileformat part.
MAGIC = b"TRDVAULT"


FORMAT_VERSION = 1


AEAD_AES_256_GCM = 1


KDF_HKDF_SHA256 = 1


HEADER_BYTES = 64


MAX_FILE_BYTES = 1024 * 1024


_HEADER = Struct(">8sHHHH16sQQ12sI")


@dataclass(frozen=True, slots=True)
class VaultHeader:
    """Fixed-width structural metadata; this object is not authentication evidence."""

    magic: bytes
    format_version: int
    aead_id: int
    kdf_id: int
    flags: int
    key_id: bytes
    generation: int
    written_utc_ns: int
    nonce: bytes
    body_len: int


def read_header(data: bytes) -> VaultHeader:
    """Return only a known, exactly sized native-bytes header/body framing.

    Unsupported fixed identifiers raise VaultFormatError. Wrong native input,
    truncated/extra bytes or a file over1MiB raise VaultFileCorruptError. Both
    carry fixed messages and drop parser-owned untrusted objects before raising.
    """
    if type(data) is not bytes:
        del data
        raise VaultFileCorruptError
    size = len(data)
    if size < HEADER_BYTES or size > MAX_FILE_BYTES:
        del data
        raise VaultFileCorruptError
    header = VaultHeader(*_HEADER.unpack_from(data))
    del data
    if size != HEADER_BYTES + header.body_len:
        del header
        raise VaultFileCorruptError
    if (
        header.magic != MAGIC
        or header.format_version != FORMAT_VERSION
        or header.aead_id != AEAD_AES_256_GCM
        or header.kdf_id != KDF_HKDF_SHA256
        or header.flags != 0
    ):
        del header
        raise VaultFormatError
    return header


# Reviewed subkeys part.
_INDEX_INFO = b"trader-vault/1/index"


_ENTRY_INFO = b"trader-vault/1/entry"


_KEY_ID_INFO = b"trader-vault/1/key-id"


_SUBKEY_ID_BYTES = 16


_REDACTED = "***"


_NOT_COPYABLE = "Subkeys cannot be pickled or copied"


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class Subkeys:
    """A public identifier and two independent opaque AEAD owners, never raw keys."""

    key_id: bytes
    index: AESGCM
    entry: AESGCM

    def __post_init__(self) -> None:
        if (
            type(self.key_id) is not bytes
            or len(self.key_id) != _SUBKEY_ID_BYTES
            or type(self.index) is not AESGCM
            or type(self.entry) is not AESGCM
            or self.index is self.entry
        ):
            raise TypeError("invalid Subkeys shape")

    def __repr__(self) -> str:
        return _REDACTED

    def __str__(self) -> str:
        return _REDACTED

    def __format__(self, format_spec: str) -> str:
        del format_spec
        return _REDACTED

    def __reduce__(self) -> NoReturn:
        raise TypeError(_NOT_COPYABLE)

    def __reduce_ex__(self, protocol: object) -> NoReturn:
        del protocol
        raise TypeError(_NOT_COPYABLE)

    def __copy__(self) -> NoReturn:
        raise TypeError(_NOT_COPYABLE)

    def __deepcopy__(self, memo: dict[int, object]) -> NoReturn:
        del memo
        raise TypeError(_NOT_COPYABLE)


def derive(key: VaultKey) -> Subkeys:
    """Derive exact HKDF-SHA256 salt=None domains into independently owned AEADs.

    Cryptography50.0.2's derive_into avoids a Python immutable raw-subkey return.
    Refusals carry fixed text and occur after buffers and foreign exceptions are
    cleared. The caller may wipe its master after success; this never wipes it.
    """
    if type(key) is not VaultKey:
        del key
        raise TypeError("derive requires a VaultKey")
    if key.is_wiped:
        del key
        raise VaultKeyWipedError("the vault key was wiped")
    index_material = bytearray(KEY_BYTES)
    entry_material = bytearray(KEY_BYTES)
    id_material = bytearray(_SUBKEY_ID_BYTES)
    value: memoryview | None = None
    result = None
    try:
        with key.view() as value:
            if value.nbytes == KEY_BYTES:
                HKDF(hashes.SHA256(), KEY_BYTES, salt=None, info=_INDEX_INFO).derive_into(
                    value, index_material
                )
                HKDF(hashes.SHA256(), KEY_BYTES, salt=None, info=_ENTRY_INFO).derive_into(
                    value, entry_material
                )
                HKDF(hashes.SHA256(), _SUBKEY_ID_BYTES, salt=None, info=_KEY_ID_INFO).derive_into(
                    value, id_material
                )
                result = Subkeys(bytes(id_material), AESGCM(index_material), AESGCM(entry_material))
    except Exception:  # noqa: BLE001 -- Foreign cryptography text must never escape.
        # Raise outside the foreign handler: no arbitrary exception context/text.
        result = None
    finally:
        del key
        value = None
        for material in (index_material, entry_material, id_material):
            for offset in range(len(material)):
                material[offset] = 0
        del material
    if result is None:
        raise VaultUnavailableError("vault key derivation refused")
    return result


# Reviewed envelope part.
_PAYLOAD_NONCE_BYTES = 12


_PAYLOAD_TAG_BYTES = 16  # AESGCM's fixed authentication tag, not a new parser minimum.


_PAYLOAD_KEY_ID_BYTES = 16


_PAYLOAD_UINT64_MAX = 2**64 - 1


def _valid_subkeys(value: object) -> TypeGuard[Subkeys]:
    return (
        type(value) is Subkeys
        and type(value.key_id) is bytes
        and len(value.key_id) == _PAYLOAD_KEY_ID_BYTES
        and type(value.index) is AESGCM
        and type(value.entry) is AESGCM
        and value.index is not value.entry
    )


def _payload_uint64(value: object) -> TypeGuard[int]:
    return type(value) is int and 0 <= value <= _PAYLOAD_UINT64_MAX


def _callable(value: object) -> bool:
    return callable(value)


def _refuse_open(problem: str) -> NoReturn:
    error = {
        "KEY_MISSING": VaultKeyMissingError,
        "KEY_WRONG": VaultKeyWrongError,
        "FORMAT_UNSUPPORTED": VaultFormatError,
        "FILE_CORRUPT": VaultFileCorruptError,
    }.get(problem)
    if error is None:
        raise VaultUnavailableError("vault payload open refused")
    raise error


def seal_payload(
    subkeys: Subkeys,
    payload: bytes,
    generation: int,
    now_ns: int,
    nonce_source: Callable[[int], bytes],
) -> bytes:
    """Seal opaque native bytes with the exact64-byte header as AAD.

    The existing1MiB physical cap includes header64 and algorithm tag16 before
    nonce/encryption. The explicit source is called once for12 bytes. No nonce
    reuse, generation minimum, clock or persistence policy is introduced.
    """
    result = None
    nonce = header = ciphertext = None
    chosen_id = chosen_index = None
    try:
        if (
            _valid_subkeys(subkeys)
            and type(payload) is bytes
            and _payload_uint64(generation)
            and _payload_uint64(now_ns)
            and _callable(nonce_source)
            and len(payload) <= MAX_FILE_BYTES - HEADER_BYTES - _PAYLOAD_TAG_BYTES
        ):
            # The callback is external code. Keep the validated immutable id and
            # opaque native AEAD owner; never reread a donated field after it.
            chosen_id, chosen_index = subkeys.key_id, subkeys.index
            nonce = nonce_source(_PAYLOAD_NONCE_BYTES)
            if type(nonce) is bytes and len(nonce) == _PAYLOAD_NONCE_BYTES:
                body_len = len(payload) + _PAYLOAD_TAG_BYTES
                header = _HEADER.pack(
                    MAGIC,
                    FORMAT_VERSION,
                    AEAD_AES_256_GCM,
                    KDF_HKDF_SHA256,
                    0,
                    chosen_id,
                    generation,
                    now_ns,
                    nonce,
                    body_len,
                )
                ciphertext = chosen_index.encrypt(nonce, payload, header)
                if type(ciphertext) is bytes and len(ciphertext) == body_len:
                    result = header + ciphertext
    except Exception:  # noqa: BLE001 -- Refuse foreign callback/crypto text without context.
        result = None
    finally:
        del subkeys, payload, generation, now_ns, nonce_source
        nonce = header = ciphertext = None
        chosen_id = chosen_index = None
    if result is None:
        raise VaultUnavailableError("vault payload seal refused")
    return result


def open_payload(
    data: bytes, candidates: tuple[Subkeys, ...]
) -> tuple[VaultHeader, bytes, Subkeys]:
    """Authenticate only after the original parser and exact native tuple checks.

    Empty candidates yield KEY_MISSING; no identifier match yields KEY_WRONG.
    Matching candidates must authenticate the entire header/body or FILE_CORRUPT
    is returned. A key-id refusal itself authenticates no metadata or cause.
    """
    result = None
    problem = "OPEN_REFUSED"
    header = None
    candidate = None
    plaintext = body = aad = None
    try:
        header = read_header(data)
        if type(candidates) is tuple and all(_valid_subkeys(item) for item in candidates):
            if not candidates:
                problem = "KEY_MISSING"
            else:
                problem = "KEY_WRONG"
                for candidate in candidates:
                    if candidate.key_id == header.key_id:
                        problem = "FILE_CORRUPT"
                        aad, body = data[:HEADER_BYTES], data[HEADER_BYTES:]
                        try:
                            plaintext = candidate.index.decrypt(header.nonce, body, aad)
                        except InvalidTag:
                            continue
                        result = (header, plaintext, candidate)
                        break
    except VaultFormatError:
        problem = "FORMAT_UNSUPPORTED"
    except VaultFileCorruptError:
        problem = "FILE_CORRUPT"
    except Exception:  # noqa: BLE001 -- Foreign crypto/input errors must carry no raw text.
        problem = "OPEN_REFUSED"
    finally:
        del data, candidates
        header = candidate = None
        plaintext = body = aad = None
    if result is not None:
        return result
    _refuse_open(problem)


# Reviewed entry_payload part.
_AAD_PREFIX = b"trader-vault/1/entry\0"


_VALUE_NONCE_BYTES = 12


_VALUE_TAG_BYTES = 16


_MAX_VALUE_BYTES = 65536


_VALUE_MAX_SEALED_BYTES = _MAX_VALUE_BYTES + _VALUE_TAG_BYTES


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


def _value_callable(value: object) -> bool:
    return callable(value)


def _value_refuse(problem: str) -> NoReturn:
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
        if _valid_subkeys(subkeys) and type(value) is Secret and _value_callable(nonce_source):
            stage = "NAMES"
            namespace_bytes, name_bytes = _names(namespace, name)
            key_id, entry_aead = subkeys.key_id, subkeys.entry
            aad = _AAD_PREFIX + key_id + namespace_bytes + b"\0" + name_bytes
            stage = "VALUE"
            snapshot = _snapshot(value)
            size = len(snapshot)
            stage = "CALLBACK"
            nonce = nonce_source(_VALUE_NONCE_BYTES)
            if type(nonce) is bytes and len(nonce) == _VALUE_NONCE_BYTES:
                ciphertext = entry_aead.encrypt(nonce, snapshot, aad)
                if type(ciphertext) is bytes and len(ciphertext) == size + _VALUE_TAG_BYTES:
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
        _value_refuse(problem)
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
                    and len(nonce) == _VALUE_NONCE_BYTES
                    and type(ciphertext) is bytes
                    and len(ciphertext) <= _VALUE_MAX_SEALED_BYTES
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
        _value_refuse(problem)
    return result


# Reviewed index_codec part.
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
    if type(plain) is not dict or set(plain) != _TOP_FIELDS:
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


# Reviewed composition part.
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
                payload = encode_index(held_index)
                stage = "FILE_SEAL"
                result = seal_payload(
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
        header, payload, selected = open_payload(data, candidates)
        stage = "INDEX_OPEN"
        index = decode_index(payload, expected_namespace=expected_namespace)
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
                sealed = seal_value(held_keys, namespace, name, value, nonce_source)
                stage = "RECORD_FACTORY"
                result = make_record(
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
                sealed = SealedValue(fields[3], fields[4])
                stage = "VALUE_OPEN"
                result = open_value(held_keys, namespace, fields[0], sealed)
    except Exception as error:  # noqa: BLE001 -- Stored record text is never an error message.
        reason = _failure(stage, error)
    finally:
        del subkeys, namespace, record
        held_keys = fields = sealed = None
    if result is None:
        _refuse(reason)
    return result


# Public aliases retain the exact native record identities used by the codec.
EntryRecord = _EntryRecord
VaultIndex = _VaultIndex


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class FileKeys:
    """Derived roles and closed intake diagnostics; never retained master keys.

    The record is not a capability. Consumers capture and validate its native
    opaque holders before use. Current precedes next, including equal key IDs.
    """

    current: Subkeys | None
    next: Subkeys | None
    problems: tuple[IntakeProblem, ...]

    def __post_init__(self) -> None:
        valid = (
            (self.current is None or _valid_subkeys(self.current))
            and (self.next is None or _valid_subkeys(self.next))
            and type(self.problems) is tuple
            and all(type(problem) is IntakeProblem for problem in self.problems)
            and (
                (not self.problems and (self.current is not None or self.next is not None))
                or (bool(self.problems) and self.current is None and self.next is None)
            )
        )
        del self
        if not valid:
            raise VaultUnavailableError("vault key intake derivation refused")

    def __repr__(self) -> str:
        return "***"

    def __str__(self) -> str:
        return "***"

    def __format__(self, format_spec: str) -> str:
        del format_spec
        return "***"


def derive_intake(intake: KeyIntake) -> FileKeys:
    """Capture native parser roles, derive once, and leave masters caller-owned.

    Parser problems retain their exact distinction. Invalid constructed shape
    and foreign derivation failures produce a fixed unavailable error, never a
    fabricated missing/wrong-key state or arbitrary exception text.
    """
    result = current = next_key = problems = current_derived = next_derived = None
    try:
        if type(intake) is KeyIntake:
            current, next_key, problems = intake.current, intake.next, intake.problems
            if (
                (current is None or type(current) is VaultKey)
                and (next_key is None or type(next_key) is VaultKey)
                and type(problems) is tuple
                and all(type(problem) is IntakeProblem for problem in problems)
                and (
                    (not problems and (current is not None or next_key is not None))
                    or (bool(problems) and current is None and next_key is None)
                )
            ):
                current_derived = None if current is None else derive(current)
                next_derived = None if next_key is None else derive(next_key)
                result = FileKeys(current_derived, next_derived, problems)
    except Exception:  # noqa: BLE001 -- No master or foreign exception context escapes.
        result = None
    finally:
        del intake
        current = next_key = problems = current_derived = next_derived = None
    if result is None:
        raise VaultUnavailableError("vault key intake derivation refused")
    return result
