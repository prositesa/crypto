"""Pure FN32 `.tbk1` encrypted backup container framing (Phase 20); no I/O, clock or cipher.

Recipient (P17 AMENDMENT 3 FN32, .cache/p17-design/PLAN.md :1942; si-design C18 :231 and the sbox
verb ``backup.public_key``, peer core, si-design :511): a `.tbk1` file is encrypted to sbox's
X25519 backup PUBLIC key. Core holds only that public key; the private key never leaves sbox. The
sealing side makes a fresh ephemeral X25519 key pair per file and writes its PUBLIC key into the
prefix, so every chunk AAD binds it.

PROPOSED key derivation, pending the FN32/SI owner (C18, ``backup.public_key``); no product code
implements it yet and nothing in this module depends on it. Per file a fresh salt; the X25519
shared secret of the ephemeral private key and sbox's public key; the file key
HKDF-SHA256(ikm = that shared secret, salt = the header salt, info = b"trader-backup-v1"). One
option for the owner is to bind both public keys in the KDF context, as ECIES and HPKE do:
info = b"trader-backup-v1" || ephemeral_public_key || recipient_public_key. Whatever the owner
chooses, the sealing side hands this module the header facts, the ephemeral public key and an
AEAD owner bound to the file key (AES-256-GCM in version 1); to open, the holder of the private
key reads the prefix (``read_prefix``), derives the same file key and passes an AEAD owner bound
to it to ``open_container``. Where the sealing side runs is owner question Q1 below.

The FN32 text "HKDF-SHA256(tvk1, salt, ...)" (:1553) is superseded for `.tbk1` by AMENDMENT 3.
This module never sees a private key, a shared secret or a file key: X25519, HKDF, the archive
tar, compression and every file, clock or randomness access stay with the caller, because
AR-B-01-NOCRED and AR-SB-03 forbid ``cryptography`` in ``trader_domain``.

Restore routing, the NARROW reading of P17 AMENDMENT 3 FN32 (:1942), pending owner question Q2
below; this module settles neither reading. ``trader-safebox restore`` (si-design :370) restores
sbox's OWN sealed export (the vault, sbox.db, the journal heads, STATE, the pins), encrypted with
HKDF(tvk1); that export does not use this module. Under the narrow reading the `.tbk1` restore
wrapper stays ``trader-vault backup restore <file>`` (P17 :556, :1551), and the ``trader-vault``
root wrappers run in trader-sbox (si-design :376), where the private key is.

RECORDED PLACEMENT DEPARTURE. P17 :549 and :1551 put `.tbk1` in src/trader/admin/vault/fileformat.py
(the only AEAD/HKDF importer, L6). That file is under vault custody until SI9 (Q-SI3-1/A3) and
outside the Phase 20 lane, so this pure framing lives in ``trader_domain``, without a cipher.

OPEN QUESTION for the FN32/SI owner: (a)-(c) and Q1-Q2 below. This module fixes the bytes; it
settles none of them. (a) The key derivation above. (b) Where the opener lives: AR-SB-01 forbids
``trader_safebox`` from importing ``trader_domain``, so an opener inside sbox needs its own mirror
of this framing pinned by a parity test (the pattern of ``trader_domain.guard_wire`` and
tests/safebox/test_wire_parity.py). (c) Another option: sbox unwraps only the per-file key and
core opens the file through this module, with no mirror (see Q1). FN32 is not delivered until
both the sealing caller and the opening caller are wired.

(Q1) Where does `.tbk1` SEALING run (X25519 key generation and exchange, HKDF, AES-GCM)?
trader_domain and trader.sys (P17 :1551's exporter, src/trader/sys/recovery/export.py) are in
SB03_SOURCES (tests/architecture/rules/contracts.py:94-102), and AR-SB-03 (:441-455) forbids
``cryptography`` there. AR-B-01-VAULT-PRIMITIVES (:456-468) confines cipher and KDF primitives
to trader.admin, and the legacy-holder exception ends at LX L6 (:693-703). Option (c), where core
opens the file with an sbox-unwrapped key, would need an AEAD and a per-file symmetric key in
core, against these contracts and against C18 (si-design :231). The key derivation stays
PROPOSED.

(Q2) Does P17 AMENDMENT 3 FN32 (:1942), "a restore runs only through `trader-safebox restore`
and his act on the safe-box page", cover only sbox's own sealed export, or every restore? If
only that export, a `.tbk1` stays on the root wrapper ``trader-vault backup restore`` (P17 :556,
:1551). If every restore, the `.tbk1` restore, restore_plan's typed confirmation and
release_status's STUCK_SAFE "restore the pre-update snapshot" typed portal action (P17 :1542)
also need his act on the safe-box page. Compare P17 AMENDMENT 3 FN4 (:1933), which moved GO
LIVE, resumes and START there, and C19 (si-design :233), which keeps the one-confirmation parent
rollback on the portal too. web.sock (si-design :519-527) lists no restore verb today; its
nearest act is release.rollback_parent (:522), and adding a verb is LOCKED (:517).

DEBT: the API is whole-buffer; ``seal_container`` and ``open_container`` hold the payload and the
container in memory. A streaming seal/open with the same refusal rules is deferred until the
exporter is wired. Opening already authenticates record i before it slices record i + 1, so a
hostile ``chunk_bytes`` from the unauthenticated header costs one record before the first refusal.

Byte layout (integers big-endian, no padding):

    header, exactly 64 bytes, struct ">8sHH16sQHHHI16sH"
      offset  size  field
           0     8  magic           b"TRDTBK1\\x00"
           8     2  version         1 (X25519 + HKDF-SHA256 + AES-256-GCM)
          10     2  flags           0 (reserved, must be zero)
          12    16  key_id          public id of sbox's X25519 backup key the file is sealed to
          28     8  created_utc_ms  creation time, milliseconds since the Unix epoch (UTC)
          36     2  release_major
          38     2  release_minor
          40     2  release_patch
          42     4  chunk_bytes     plaintext bytes per chunk, 1 .. 4 MiB (default 4 MiB)
          46    16  salt            per-file HKDF salt
          62     2  reserved        0 (must be zero)

    ephemeral key, exactly 32 bytes, right after the header
          64    32  ephemeral_public_key  the sealing side's per-file X25519 public key

    prefix = header || ephemeral key, exactly 96 bytes; every chunk AAD starts with it

    body: one sealed record per chunk, in index order; nothing follows the last record
      record_i = AEAD.encrypt(nonce_i, chunk_i, aad_i): the ciphertext, then its 16-byte tag
      nonce_i  = i as a 12-byte big-endian counter, 0 <= i < 2**32
      aad_i    = the 96 prefix bytes || i as 8 bytes big-endian || the last flag (1 byte: 1, 0)
      Every chunk but the last holds exactly chunk_bytes of plaintext; the last holds
      0 .. chunk_bytes. There is always at least one record: an empty payload is one empty last
      chunk.

The counter nonce is unique only because every file has its own key (a fresh ephemeral key pair
and a fresh salt per file): an AEAD owner is never reused for a second file. The prefix inside
every AAD refuses a changed header or ephemeral key, the index in nonce and AAD refuses reordered
records, and the last flag refuses a file cut at a record boundary or missing its last record. A
refusal carries one closed code and nothing else: never payload, header or key bytes and never a
foreign exception as its context; an AEAD refusal leaves no partly opened plaintext in its frame.
"""

from dataclasses import dataclass
from enum import StrEnum
from struct import Struct
from typing import Final, Protocol

MAGIC: Final = b"TRDTBK1\x00"
FORMAT_VERSION: Final = 1
HEADER_BYTES: Final = 64
EPHEMERAL_KEY_BYTES: Final = 32
PREFIX_BYTES: Final = HEADER_BYTES + EPHEMERAL_KEY_BYTES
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
_REFUSED: Final = object()  # what a refused decrypt leaves; never an AEAD result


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


def encode_prefix(header: BackupHeader, ephemeral_public_key: bytes) -> bytes:
    """Return the exact 96 prefix bytes: the 64 header bytes, then the 32-byte ephemeral key."""
    header_bytes = encode_header(header)
    if not _native(ephemeral_public_key, EPHEMERAL_KEY_BYTES):
        raise BackupContainerError(ContainerCode.HEADER_FIELDS)
    return header_bytes + ephemeral_public_key


def read_prefix(data: bytes) -> tuple[BackupHeader, bytes]:
    """Parse the 96-byte prefix of a container: its header and the 32-byte ephemeral key.

    The holder of the private key reads it before opening, to derive the file key. Nothing
    returned here is authenticated until ``open_container`` accepts every chunk.
    """
    if type(data) is not bytes:
        raise BackupContainerError(ContainerCode.INPUT_TYPE)
    if len(data) < PREFIX_BYTES:
        raise BackupContainerError(ContainerCode.TRUNCATED)
    return decode_header(data[:HEADER_BYTES]), data[HEADER_BYTES:PREFIX_BYTES]


def chunk_nonce(index: int) -> bytes:
    """The counter nonce of chunk ``index``: 12 bytes big-endian."""
    return _index(index).to_bytes(NONCE_BYTES, "big")


def chunk_aad(prefix_bytes: bytes, index: int, *, last: bool) -> bytes:
    """The AAD of one chunk: the 96 prefix bytes || the 8-byte big-endian index || last flag."""
    if not _native(prefix_bytes, PREFIX_BYTES):
        raise BackupContainerError(ContainerCode.HEADER_GRAMMAR)
    if not _flag(last):
        raise BackupContainerError(ContainerCode.INPUT_TYPE)
    return prefix_bytes + _INDEX.pack(_index(index)) + (_LAST if last else _NOT_LAST)


def split_chunks(payload: bytes, chunk_bytes: int) -> tuple[bytes, ...]:
    """Split a payload into full chunks and one final, possibly short or empty, chunk."""
    if type(payload) is not bytes:
        raise BackupContainerError(ContainerCode.INPUT_TYPE)
    if not _chunk_size(chunk_bytes):
        raise BackupContainerError(ContainerCode.HEADER_FIELDS)
    count = max(1, -(-len(payload) // chunk_bytes))
    return tuple(payload[i * chunk_bytes : (i + 1) * chunk_bytes] for i in range(count))


def seal_container(
    payload: bytes, header: BackupHeader, aead: Aead, *, ephemeral_public_key: bytes
) -> bytes:
    """Return the whole `.tbk1` container: the prefix, then every sealed chunk record.

    ``ephemeral_public_key`` is the per-file X25519 public key whose shared secret with sbox's
    backup public key derived ``aead``'s file key.
    """
    prefix_bytes = encode_prefix(header, ephemeral_public_key)
    chunks = split_chunks(payload, header.chunk_bytes)
    last_index = len(chunks) - 1
    parts = [prefix_bytes]
    for index, chunk in enumerate(chunks):
        aad = chunk_aad(prefix_bytes, index, last=index == last_index)
        record = aead.encrypt(chunk_nonce(index), chunk, aad)
        if type(record) is not bytes or len(record) != len(chunk) + TAG_BYTES:
            raise BackupContainerError(ContainerCode.AEAD_CONTRACT)
        parts.append(record)
    return b"".join(parts)


def _record_count(body_bytes: int, stride: int) -> int:
    """How many sealed records a body of ``body_bytes`` holds; arithmetic only, nothing sliced.

    Every record but the last is exactly ``stride`` bytes; the last is shorter or equal and still
    holds its whole tag. A body shorter than one tag, or ending in a piece shorter than a tag, is
    TRUNCATED before any record is sliced or authenticated.
    """
    if body_bytes < TAG_BYTES:
        raise BackupContainerError(ContainerCode.TRUNCATED)
    count = -(-body_bytes // stride)
    if body_bytes - (count - 1) * stride < TAG_BYTES:
        raise BackupContainerError(ContainerCode.TRUNCATED)
    return count


def open_container(data: bytes, aead: Aead, *, key_id: bytes) -> tuple[BackupHeader, bytes]:
    """Authenticate every chunk and return the header and the whole payload, or refuse.

    ``key_id`` is the public id of sbox's X25519 backup key whose private half, with the file's
    ephemeral public key, derived ``aead``'s file key. Truncation, reordering, a missing last
    chunk, trailing bytes, a wrong key and a changed header or ephemeral key all refuse; no
    payload byte is returned unless every chunk authenticated.

    The records are walked by offset: record i is authenticated before record i + 1 is sliced,
    because ``chunk_bytes`` comes from the header, which nothing has authenticated yet. An AEAD
    refusal (AUTH_FAILED, AEAD_CONTRACT) is raised outside the foreign handler, after the partly
    opened chunks and the refused result are dropped.
    """
    if not _native(key_id, KEY_ID_BYTES):
        raise BackupContainerError(ContainerCode.INPUT_TYPE)
    header, _ephemeral_public_key = read_prefix(data)
    if header.key_id != key_id:
        raise BackupContainerError(ContainerCode.KEY_ID_MISMATCH)
    prefix_bytes = data[:PREFIX_BYTES]
    stride = header.chunk_bytes + TAG_BYTES
    last_index = _record_count(len(data) - PREFIX_BYTES, stride) - 1
    chunks: list[bytes] = []
    chunk: object
    for index in range(last_index + 1):
        start = PREFIX_BYTES + index * stride
        record = data[start : start + stride]
        nonce = chunk_nonce(index)
        aad = chunk_aad(prefix_bytes, index, last=index == last_index)
        try:
            chunk = aead.decrypt(nonce, record, aad)
        except Exception:  # noqa: BLE001 - every AEAD refusal is one closed code, never its text
            # Raise outside this foreign handler (src/trader/admin/vault/fileformat.py pattern):
            # the refusal then carries no foreign exception context, text or traceback.
            chunk = _REFUSED
        if chunk is _REFUSED:
            chunks.clear()
            raise BackupContainerError(ContainerCode.AUTH_FAILED)
        if type(chunk) is not bytes or len(chunk) != len(record) - TAG_BYTES:
            chunks.clear()
            chunk = _REFUSED
            raise BackupContainerError(ContainerCode.AEAD_CONTRACT)
        chunks.append(chunk)
    return header, b"".join(chunks)
