"""Pure FN32 `.tbk1` encrypted backup container framing (Phase 20); no I/O, clock or cipher.

The caller supplies the header facts (key id, creation time, release and a fresh per-file salt)
and an AEAD owner already bound to the per-file key. Deriving that key (HKDF-SHA256 over the
vault key and the salt, info "trader-backup-v1"), building and compressing the archive tar, and
every file, clock or randomness access stay outside this module: AR-B-01-NOCRED and AR-SB-03
forbid ``cryptography`` in ``trader_domain``, and the key stays in vault custody until SI9.

Byte layout (integers big-endian, no padding):

    header, exactly 64 bytes, struct ">8sHH16sQHHHI16sH"
      offset  size  field
           0     8  magic           b"TRDTBK1\\x00"
           8     2  version         1
          10     2  flags           0 (reserved, must be zero)
          12    16  key_id          public id of the vault key the file key was derived from
          28     8  created_utc_ms  creation time, milliseconds since the Unix epoch (UTC)
          36     2  release_major
          38     2  release_minor
          40     2  release_patch
          42     4  chunk_bytes     plaintext bytes per chunk, 1 .. 4 MiB (default 4 MiB)
          46    16  salt            per-file HKDF salt
          62     2  reserved        0 (must be zero)

    body: one sealed record per chunk, in index order; nothing follows the last record
      record_i = AEAD.encrypt(nonce_i, chunk_i, aad_i): the ciphertext, then its 16-byte tag
      nonce_i  = i as a 12-byte big-endian counter, 0 <= i < 2**32
      aad_i    = the 64 header bytes || i as 8 bytes big-endian || the last flag (1 byte: 1, 0)
      Every chunk but the last holds exactly chunk_bytes of plaintext; the last holds
      0 .. chunk_bytes. There is always at least one record: an empty payload is one empty last
      chunk.

The counter nonce is unique only because every file has its own key (a fresh salt per file): an
AEAD owner is never reused for a second file. The header inside every AAD refuses a changed
header, the index in nonce and AAD refuses reordered records, and the last flag refuses a file
cut at a record boundary or missing its last record. A refusal carries one closed code and
nothing else: never payload, header or key bytes.
"""

from dataclasses import dataclass
from enum import StrEnum
from struct import Struct
from typing import Final, Protocol

MAGIC: Final = b"TRDTBK1\x00"
FORMAT_VERSION: Final = 1
HEADER_BYTES: Final = 64
KEY_ID_BYTES: Final = 16
SALT_BYTES: Final = 16
NONCE_BYTES: Final = 12
TAG_BYTES: Final = 16
DEFAULT_CHUNK_BYTES: Final = 4 * 1024 * 1024
MAX_CHUNK_BYTES: Final = DEFAULT_CHUNK_BYTES
MAX_CHUNKS: Final = 2**32
_U16_LIMIT: Final = 2**16
_U64_LIMIT: Final = 2**64
_RELEASE_PARTS: Final = 3
_HEADER: Final = Struct(">8sHH16sQHHHI16sH")
_INDEX: Final = Struct(">Q")
_LAST: Final = b"\x01"
_NOT_LAST: Final = b"\x00"


class ContainerCode(StrEnum):
    """Closed refusal codes; the only text a container error ever carries."""

    INPUT_TYPE = "INPUT_TYPE"
    HEADER_FIELDS = "HEADER_FIELDS"
    HEADER_GRAMMAR = "HEADER_GRAMMAR"
    INDEX_RANGE = "INDEX_RANGE"
    TRUNCATED = "TRUNCATED"
    KEY_ID_MISMATCH = "KEY_ID_MISMATCH"
    AUTH_FAILED = "AUTH_FAILED"
    AEAD_CONTRACT = "AEAD_CONTRACT"


class BackupContainerError(ValueError):
    """A refusal that carries exactly one closed code and nothing else."""

    def __init__(self, code: ContainerCode) -> None:
        self.code = code
        super().__init__(code.value)


class Aead(Protocol):
    """An AEAD owner bound to one per-file key; cryptography's AESGCM satisfies it.

    ``encrypt`` returns the ciphertext followed by its 16-byte tag; ``decrypt`` returns the
    plaintext, or raises when the record does not authenticate.
    """

    def encrypt(self, nonce: bytes, data: bytes, associated_data: bytes, /) -> bytes: ...

    def decrypt(self, nonce: bytes, data: bytes, associated_data: bytes, /) -> bytes: ...


def _native(value: object, size: int) -> bool:
    return type(value) is bytes and len(value) == size


def _u16(value: object) -> bool:
    return type(value) is int and 0 <= value < _U16_LIMIT


def _release(value: object) -> bool:
    return (
        type(value) is tuple and len(value) == _RELEASE_PARTS and all(_u16(part) for part in value)
    )


def _chunk_size(value: object) -> bool:
    return type(value) is int and 1 <= value <= MAX_CHUNK_BYTES


def _flag(value: object) -> bool:
    return type(value) is bool


def _index(index: object) -> int:
    if type(index) is not int:
        raise BackupContainerError(ContainerCode.INPUT_TYPE)
    if not 0 <= index < MAX_CHUNKS:
        raise BackupContainerError(ContainerCode.INDEX_RANGE)
    return index


@dataclass(frozen=True, slots=True)
class BackupHeader:
    """The fixed header facts; structural metadata, never authentication evidence."""

    key_id: bytes
    created_utc_ms: int
    release: tuple[int, int, int]
    salt: bytes
    chunk_bytes: int = DEFAULT_CHUNK_BYTES

    def __post_init__(self) -> None:
        if not _native(self.key_id, KEY_ID_BYTES):
            raise BackupContainerError(ContainerCode.HEADER_FIELDS)
        if type(self.created_utc_ms) is not int or not 0 <= self.created_utc_ms < _U64_LIMIT:
            raise BackupContainerError(ContainerCode.HEADER_FIELDS)
        if not _release(self.release):
            raise BackupContainerError(ContainerCode.HEADER_FIELDS)
        if not _native(self.salt, SALT_BYTES):
            raise BackupContainerError(ContainerCode.HEADER_FIELDS)
        if not _chunk_size(self.chunk_bytes):
            raise BackupContainerError(ContainerCode.HEADER_FIELDS)


def encode_header(header: BackupHeader) -> bytes:
    """Return the exact 64 header bytes of a validated header."""
    if type(header) is not BackupHeader:
        raise BackupContainerError(ContainerCode.INPUT_TYPE)
    major, minor, patch = header.release
    return _HEADER.pack(
        MAGIC,
        FORMAT_VERSION,
        0,
        header.key_id,
        header.created_utc_ms,
        major,
        minor,
        patch,
        header.chunk_bytes,
        header.salt,
        0,
    )


def decode_header(data: bytes) -> BackupHeader:
    """Parse exactly 64 header bytes; any other length or field value is HEADER_GRAMMAR."""
    if type(data) is not bytes:
        raise BackupContainerError(ContainerCode.INPUT_TYPE)
    if len(data) != HEADER_BYTES:
        raise BackupContainerError(ContainerCode.HEADER_GRAMMAR)
    (
        magic,
        version,
        flags,
        key_id,
        created_utc_ms,
        major,
        minor,
        patch,
        chunk_bytes,
        salt,
        reserved,
    ) = _HEADER.unpack(data)
    if (
        magic != MAGIC
        or version != FORMAT_VERSION
        or flags != 0
        or reserved != 0
        or not _chunk_size(chunk_bytes)
    ):
        raise BackupContainerError(ContainerCode.HEADER_GRAMMAR)
    return BackupHeader(
        key_id=key_id,
        created_utc_ms=created_utc_ms,
        release=(major, minor, patch),
        salt=salt,
        chunk_bytes=chunk_bytes,
    )


def chunk_nonce(index: int) -> bytes:
    """The counter nonce of chunk ``index``: 12 bytes big-endian."""
    return _index(index).to_bytes(NONCE_BYTES, "big")


def chunk_aad(header_bytes: bytes, index: int, *, last: bool) -> bytes:
    """The AAD of one chunk: the 64 header bytes || the 8-byte big-endian index || last flag."""
    if not _native(header_bytes, HEADER_BYTES):
        raise BackupContainerError(ContainerCode.HEADER_GRAMMAR)
    if not _flag(last):
        raise BackupContainerError(ContainerCode.INPUT_TYPE)
    return header_bytes + _INDEX.pack(_index(index)) + (_LAST if last else _NOT_LAST)


def split_chunks(payload: bytes, chunk_bytes: int) -> tuple[bytes, ...]:
    """Split a payload into full chunks and one final, possibly short or empty, chunk."""
    if type(payload) is not bytes:
        raise BackupContainerError(ContainerCode.INPUT_TYPE)
    if not _chunk_size(chunk_bytes):
        raise BackupContainerError(ContainerCode.HEADER_FIELDS)
    count = max(1, -(-len(payload) // chunk_bytes))
    return tuple(payload[i * chunk_bytes : (i + 1) * chunk_bytes] for i in range(count))


def seal_container(payload: bytes, header: BackupHeader, aead: Aead) -> bytes:
    """Return the whole `.tbk1` container: the header, then every sealed chunk record."""
    header_bytes = encode_header(header)
    chunks = split_chunks(payload, header.chunk_bytes)
    last_index = len(chunks) - 1
    parts = [header_bytes]
    for index, chunk in enumerate(chunks):
        aad = chunk_aad(header_bytes, index, last=index == last_index)
        record = aead.encrypt(chunk_nonce(index), chunk, aad)
        if type(record) is not bytes or len(record) != len(chunk) + TAG_BYTES:
            raise BackupContainerError(ContainerCode.AEAD_CONTRACT)
        parts.append(record)
    return b"".join(parts)


def _records(body: bytes, chunk_bytes: int) -> tuple[bytes, ...]:
    if len(body) < TAG_BYTES:
        raise BackupContainerError(ContainerCode.TRUNCATED)
    stride = chunk_bytes + TAG_BYTES
    records = tuple(body[start : start + stride] for start in range(0, len(body), stride))
    if len(records[-1]) < TAG_BYTES:
        raise BackupContainerError(ContainerCode.TRUNCATED)
    return records


def open_container(data: bytes, aead: Aead, *, key_id: bytes) -> tuple[BackupHeader, bytes]:
    """Authenticate every chunk and return the header and the whole payload, or refuse.

    ``key_id`` is the public id of the vault key that ``aead``'s file key was derived from.
    Truncation, reordering, a missing last chunk, trailing bytes, a wrong key and a changed
    header all refuse; no payload byte is returned unless every chunk authenticated.
    """
    if type(data) is not bytes or not _native(key_id, KEY_ID_BYTES):
        raise BackupContainerError(ContainerCode.INPUT_TYPE)
    if len(data) < HEADER_BYTES:
        raise BackupContainerError(ContainerCode.TRUNCATED)
    header_bytes = data[:HEADER_BYTES]
    header = decode_header(header_bytes)
    if header.key_id != key_id:
        raise BackupContainerError(ContainerCode.KEY_ID_MISMATCH)
    records = _records(data[HEADER_BYTES:], header.chunk_bytes)
    last_index = len(records) - 1
    chunks: list[bytes] = []
    for index, record in enumerate(records):
        nonce = chunk_nonce(index)
        aad = chunk_aad(header_bytes, index, last=index == last_index)
        try:
            chunk = aead.decrypt(nonce, record, aad)
        except Exception:  # noqa: BLE001 - every AEAD refusal is one closed code, never its text
            raise BackupContainerError(ContainerCode.AUTH_FAILED) from None
        if type(chunk) is not bytes or len(chunk) != len(record) - TAG_BYTES:
            raise BackupContainerError(ContainerCode.AEAD_CONTRACT)
        chunks.append(chunk)
    return header, b"".join(chunks)
