"""Authenticate the documented header and opaque bytes; no JSON or storage API.

Owner: linux-design/result.json research[1] sections5/7/11; SI3/L6 cache slice.
The existing pure parser and Subkeys remain byte-identical. Crypto placement and
the old fileformat-only import/grant wording need review before actual adoption.
TW2 remains closed; Pydantic/index encoding decisions are explicitly deferred.

Successful open authenticates header plus opaque payload under a supplied AEAD.
It proves no index schema, entry namespace, signing authority or runtime state.
Unmatched untrusted key-id means KEY_WRONG, not evidence of a particular cause.
The library returns immutable plaintext and owns opaque keys; no secure-memory
or wiping guarantee is made for those or caller-owned bytes.
"""

from collections.abc import Callable
from typing import NoReturn, TypeGuard

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from trader_safebox.vault.errors import (
    VaultFileCorruptError,
    VaultFormatError,
    VaultKeyMissingError,
    VaultKeyWrongError,
    VaultUnavailableError,
)
from trader_safebox.vault.fileformat import (
    _HEADER,
    AEAD_AES_256_GCM,
    FORMAT_VERSION,
    HEADER_BYTES,
    KDF_HKDF_SHA256,
    MAGIC,
    MAX_FILE_BYTES,
    VaultHeader,
    read_header,
)
from trader_safebox.vault.subkeys import Subkeys

_NONCE_BYTES = 12
_TAG_BYTES = 16  # AESGCM's fixed authentication tag, not a new parser minimum.
_KEY_ID_BYTES = 16
_UINT64_MAX = 2**64 - 1


def _valid_subkeys(value: object) -> TypeGuard[Subkeys]:
    return (
        type(value) is Subkeys
        and type(value.key_id) is bytes
        and len(value.key_id) == _KEY_ID_BYTES
        and type(value.index) is AESGCM
        and type(value.entry) is AESGCM
        and value.index is not value.entry
    )


def _uint64(value: object) -> TypeGuard[int]:
    return type(value) is int and 0 <= value <= _UINT64_MAX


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
            and _uint64(generation)
            and _uint64(now_ns)
            and _callable(nonce_source)
            and len(payload) <= MAX_FILE_BYTES - HEADER_BYTES - _TAG_BYTES
        ):
            # The callback is external code. Keep the validated immutable id and
            # opaque native AEAD owner; never reread a donated field after it.
            chosen_id, chosen_index = subkeys.key_id, subkeys.index
            nonce = nonce_source(_NONCE_BYTES)
            if type(nonce) is bytes and len(nonce) == _NONCE_BYTES:
                body_len = len(payload) + _TAG_BYTES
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
