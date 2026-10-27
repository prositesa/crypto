"""The documented HKDF subkeys only, independent of file parsing and storage.

Owner: linux-design/result.json research[1], sections5 and11; SI3/L6.
This cache extraction lives in subkeys.py so the accepted pure header parser is
byte-identical. The original fileformat-only import/grant plan needs an explicit
future placement decision before actual adoption; no grant changes occur here.

The master remains caller-owned and is never consumed or rendered. Only this
module's mutable derivation buffers are overwritten. The library's opaque AEAD
objects, immutable key-id and any interpreter/library copies cannot be promised
to be wiped. There is no file/entry sealing, persistence or activation here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, NoReturn

from trader_safebox.vault.errors import VaultUnavailableError
from trader_safebox.vault.vaultkey import KEY_BYTES, VaultKey, VaultKeyWipedError

if TYPE_CHECKING:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

_INDEX_INFO = b"trader-vault/1/index"
_ENTRY_INFO = b"trader-vault/1/entry"
_KEY_ID_INFO = b"trader-vault/1/key-id"
_KEY_ID_BYTES = 16
_REDACTED = "***"
_NOT_COPYABLE = "Subkeys cannot be pickled or copied"


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class Subkeys:
    """A public identifier and two independent opaque AEAD owners, never raw keys."""

    key_id: bytes
    index: AESGCM
    entry: AESGCM

    def __post_init__(self) -> None:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: PLC0415 -- SI3 loads crypto only at an operation boundary.

        if (
            type(self.key_id) is not bytes
            or len(self.key_id) != _KEY_ID_BYTES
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


def _new_hkdf(
    algorithm: hashes.HashAlgorithm, length: int, *, salt: bytes | None, info: bytes
) -> HKDF:
    """Load the locked native backend only at an actual derivation boundary."""
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF  # noqa: PLC0415 -- SI3 loads crypto only at an operation boundary.

    return HKDF(algorithm, length, salt=salt, info=info)


def _new_aead(value: bytearray) -> AESGCM:
    """Construct the original native AEAD without import-time backend loading."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: PLC0415 -- SI3 loads crypto only at an operation boundary.

    return AESGCM(value)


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
    id_material = bytearray(_KEY_ID_BYTES)
    value: memoryview | None = None
    result = None
    try:
        from cryptography.hazmat.primitives import hashes  # noqa: PLC0415 -- SI3 loads crypto only at an operation boundary.

        with key.view() as value:
            if value.nbytes == KEY_BYTES:
                _new_hkdf(hashes.SHA256(), KEY_BYTES, salt=None, info=_INDEX_INFO).derive_into(
                    value, index_material
                )
                _new_hkdf(hashes.SHA256(), KEY_BYTES, salt=None, info=_ENTRY_INFO).derive_into(
                    value, entry_material
                )
                _new_hkdf(hashes.SHA256(), _KEY_ID_BYTES, salt=None, info=_KEY_ID_INFO).derive_into(
                    value, id_material
                )
                result = Subkeys(
                    bytes(id_material), _new_aead(index_material), _new_aead(entry_material)
                )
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
