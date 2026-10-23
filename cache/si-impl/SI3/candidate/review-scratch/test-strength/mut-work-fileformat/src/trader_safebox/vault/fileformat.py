"""Pure structural reading of the documented64-byte Linux vault header.

Owner document: Linux vault design result.json research[1], sections5 and11; SI3/L6.
Filled in: SI3 cache foundation. No cryptography, key derivation or storage is present.

The header is untrusted metadata until the future open_file authenticates its AAD.
This parser neither authenticates the body nor detects arbitrary body/key-id changes.
Zero-length bodies and all unsigned generation/time values are structural inputs;
AES-GCM tag validity, monotonic generations and clock policy belong to later layers.
"""

from dataclasses import dataclass
from struct import Struct

from trader_safebox.vault.errors import VaultFileCorruptError, VaultFormatError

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
