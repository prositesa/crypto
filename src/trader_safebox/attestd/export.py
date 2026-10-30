"""SI 4.13 step-8 signing/publication primitives, using the EXISTING approval key.

This is not an approval or confirmed-start producer. The root SafeBox slot owner
must supply the actual confirmed archive/manifest bytes and reserve the monotonic
sequence in sbox.db, including after a return to the parent. That production
owner does not yet exist here. Nothing in this module creates a key, confirms a
slot, allocates a sequence or signs a candidate as though it were confirmed.

Wire format shared with IMAGE brain_release: statement.json is sorted, compact
ASCII JSON followed by one LF, with EXACTLY {sv,bundle_sha256,seq}; statement.sig
is its raw 64-byte Ed25519 signature. approval.sha256 hashes the SPKI DER, not
the PEM text. release.tar is the original UNCOMPRESSED installed archive. The
separate MANIFEST.toml must equal its embedded SafeBox MANIFEST byte for byte.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import io
import json
import re
import tarfile
import tomllib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from trader_safebox.approve.keys import ApprovalKeyProducer
from trader_safebox.fsio import WriteOutcome, WritePolicy, write_atomic
from trader_safebox.vault.keys import KeyAlgorithm

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

MAX_ARCHIVE_BYTES: Final = 64 * 1024 * 1024
MAX_FILE_BYTES: Final = 8 * 1024 * 1024
MAX_MANIFEST_BYTES: Final = 1024 * 1024
MAX_MEMBERS: Final = 4096
MAX_SEQUENCE: Final = 2**63 - 1
MANIFEST_PATH: Final = "src/trader_safebox/data/MANIFEST.toml"
TABLE_PATH: Final = "src/trader_safebox/attestd/data/deciders.toml"
LOCK_PATH: Final = "deps/locks/safebox.lock"
_DIGEST: Final = re.compile(r"[0-9a-f]{64}")
_VERSION: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_COMPONENT: Final = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")
_SPKI_PREFIX: Final = bytes.fromhex("302a300506032b6570032100")
_PUBLIC_BYTES: Final = 32
_SIGNATURE_BYTES: Final = 64
_PATH_CHARS: Final = 512
_TAR_BLOCK: Final = 512
_PEM_HEADER: Final = b"-----BEGIN PUBLIC KEY-----\n"
_PEM_FOOTER: Final = b"-----END PUBLIC KEY-----\n"
_REFUSED: Final = "SAFEBOX_EXPORT_REFUSED"


class ExportError(ValueError):
    """Fixed, data-free failure; original source bytes are never changed."""


def canonical_statement(sv: str, bundle_sha256: str, sequence: int) -> bytes:
    """The sole step-8 statement encoding; no approval/verified flag exists."""
    if (
        type(sv) is not str
        or _VERSION.fullmatch(sv) is None
        or type(bundle_sha256) is not str
        or _DIGEST.fullmatch(bundle_sha256) is None
        or type(sequence) is not int
        or not 1 <= sequence <= MAX_SEQUENCE
    ):
        raise ExportError(_REFUSED)
    return (
        json.dumps(
            {"sv": sv, "bundle_sha256": bundle_sha256, "seq": sequence},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        )
        + "\n"
    ).encode("ascii")


def _public_der(pem: bytes) -> bytes:
    if type(pem) is not bytes or not pem.startswith(_PEM_HEADER) or not pem.endswith(_PEM_FOOTER):
        raise ExportError(_REFUSED)
    body = pem[len(_PEM_HEADER) : -len(_PEM_FOOTER)]
    try:
        der = base64.b64decode(body.removesuffix(b"\n"), validate=True)
    except (ValueError, binascii.Error):
        raise ExportError(_REFUSED) from None
    if (
        len(der) != len(_SPKI_PREFIX) + _PUBLIC_BYTES
        or not der.startswith(_SPKI_PREFIX)
        or pem != _PEM_HEADER + base64.b64encode(der) + b"\n" + _PEM_FOOTER
    ):
        raise ExportError(_REFUSED)
    return der


def _relative(name: object) -> str:
    if (
        type(name) is not str
        or len(name) > _PATH_CHARS
        or any(
            _COMPONENT.fullmatch(part) is None or part in {".", ".."} for part in name.split("/")
        )
    ):
        raise ExportError(_REFUSED)
    return name


def _manifest(raw: bytes) -> dict[str, str]:
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_MANIFEST_BYTES:
        raise ExportError(_REFUSED)
    try:
        data = tomllib.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise ExportError(_REFUSED) from None
    if set(data) != {"format", "file", "lock"} and set(data) != {"format", "file"}:
        raise ExportError(_REFUSED)
    rows = data.get("file")
    if type(data.get("format")) is not int or data["format"] != 1 or type(rows) is not list:
        raise ExportError(_REFUSED)
    result: dict[str, str] = {}
    for row in rows:
        if type(row) is not dict or not {"path", "kind", "sha256"} <= row.keys():
            raise ExportError(_REFUSED)
        name, digest = _relative(row["path"]), row["sha256"]
        if (
            name in result
            or name == MANIFEST_PATH
            or type(row["kind"]) is not str
            or row["kind"] not in {"FILE", "INVARIANT", "PIN"}
            or type(digest) is not str
            or _DIGEST.fullmatch(digest) is None
        ):
            raise ExportError(_REFUSED)
        result[name] = digest
    if not result or len(result) >= MAX_MEMBERS or TABLE_PATH not in result:
        raise ExportError(_REFUSED)
    for row in rows:
        fields = (
            {"path", "kind", "sha256", "bound"}
            if row["kind"] == "PIN"
            else {"path", "kind", "sha256"}
        )
        if set(row) != fields or (row["kind"] == "PIN" and _relative(row["bound"]) not in result):
            raise ExportError(_REFUSED)
    return result


def _check_lock_rows(contents: dict[str, bytes], manifest: bytes) -> None:
    rows = tomllib.loads(manifest.decode("utf-8")).get("lock")
    lock = contents.get(LOCK_PATH)
    if lock is None:
        if rows is not None:
            raise ExportError(_REFUSED)
        return
    if _parsed_lock_rows(lock) != _manifest_lock_rows(rows):
        raise ExportError(_REFUSED)


def _manifest_lock_rows(rows: object) -> dict[str, tuple[str, frozenset[str]]]:
    if type(rows) is not list or not rows:
        raise ExportError(_REFUSED)
    expected: dict[str, tuple[str, frozenset[str]]] = {}
    for row in rows:
        if type(row) is not dict or set(row) != {"name", "version", "sha256"}:
            raise ExportError(_REFUSED)
        name, version, hashes = row["name"], row["version"], row["sha256"]
        if (
            type(name) is not str
            or name in expected
            or re.fullmatch(r"[a-z][a-z0-9-]*", name) is None
            or type(version) is not str
            or re.fullmatch(r"[0-9][A-Za-z0-9.+-]*", version) is None
            or type(hashes) is not list
            or not hashes
            or any(
                type(digest) is not str or _DIGEST.fullmatch(digest) is None for digest in hashes
            )
            or len(hashes) != len(set(hashes))
        ):
            raise ExportError(_REFUSED)
        expected[name] = version, frozenset(hashes)
    return expected


def _parsed_lock_rows(lock: bytes) -> dict[str, tuple[str, frozenset[str]]]:
    try:
        lines = lock.decode("ascii").splitlines()
    except UnicodeError:
        raise ExportError(_REFUSED) from None
    actual: dict[str, tuple[str, set[str]]] = {}
    current: str | None = None
    for line in lines:
        if not line or line.startswith("#") or line in {"--only-binary=:all:", "--require-hashes"}:
            continue
        matched = re.fullmatch(r"([a-z][a-z0-9-]*)==([0-9][A-Za-z0-9.+-]*) \\", line)
        if matched is not None:
            name, version = matched.groups()
            if name in actual:
                raise ExportError(_REFUSED)
            current = name
            actual[name] = version, set()
        else:
            digest = line.strip().removesuffix(" \\")
            if (
                current is None
                or not digest.startswith("--hash=sha256:")
                or _DIGEST.fullmatch(digest[14:]) is None
            ):
                raise ExportError(_REFUSED)
            actual[current][1].add(digest[14:])
    return {name: (version, frozenset(hashes)) for name, (version, hashes) in actual.items()}


def _tar_headers(archive: bytes) -> None:
    if len(archive) % _TAR_BLOCK:
        raise ExportError(_REFUSED)
    offset = 0
    count = 0
    while offset + _TAR_BLOCK <= len(archive):
        header = archive[offset : offset + _TAR_BLOCK]
        if not any(header):
            if len(archive) - offset < 2 * _TAR_BLOCK or any(archive[offset:]):
                raise ExportError(_REFUSED)
            return
        count += 1
        if count > MAX_MEMBERS or header[156:157] not in {b"0", b"\x00", b"5"}:
            raise ExportError(_REFUSED)
        size_bytes = header[124:136].rstrip(b"\x00 ").lstrip(b" ")
        if not size_bytes or any(char not in b"01234567" for char in size_bytes):
            raise ExportError(_REFUSED)
        size = int(size_bytes, 8)
        if size > MAX_FILE_BYTES:
            raise ExportError(_REFUSED)
        offset += _TAR_BLOCK + ((size + _TAR_BLOCK - 1) // _TAR_BLOCK) * _TAR_BLOCK
    raise ExportError(_REFUSED)


def validate_archive(archive: bytes, manifest: bytes) -> tuple[tuple[str, bytes], ...]:
    """Validate every manifest row and refuse ALL unlisted archive files.

    No extraction or import occurs. Directories may only be ancestors of listed
    files. PAX/GNU metadata, sparse files, links and duplicate names are refused.
    The returned immutable copies are precisely the bytes whose hashes passed.
    """
    if type(archive) is not bytes or not 0 < len(archive) <= MAX_ARCHIVE_BYTES:
        raise ExportError(_REFUSED)
    _tar_headers(archive)
    expected = _manifest(manifest)
    expected[MANIFEST_PATH] = hashlib.sha256(manifest).hexdigest()
    parents = {
        name[:offset] for name in expected for offset, char in enumerate(name) if char == "/"
    }
    contents: dict[str, bytes] = {}
    seen: set[str] = set()
    total = 0
    try:
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as opened:
            for member in opened:
                name = _relative(member.name)
                if name in seen or len(seen) >= MAX_MEMBERS or member.pax_headers:
                    raise ExportError(_REFUSED)
                seen.add(name)
                if member.isdir():
                    if name not in parents or member.size != 0:
                        raise ExportError(_REFUSED)
                    continue
                if (
                    not member.isreg()
                    or member.sparse is not None
                    or member.linkname
                    or name not in expected
                    or not 0 <= member.size <= MAX_FILE_BYTES
                ):
                    raise ExportError(_REFUSED)
                total += member.size
                if total > MAX_ARCHIVE_BYTES:
                    raise ExportError(_REFUSED)
                stream = opened.extractfile(member)
                if stream is None:
                    raise ExportError(_REFUSED)
                with stream:
                    content = stream.read(MAX_FILE_BYTES + 1)
                if (
                    len(content) != member.size
                    or hashlib.sha256(content).hexdigest() != expected[name]
                ):
                    raise ExportError(_REFUSED)
                contents[name] = content
    except (tarfile.TarError, OSError, EOFError, ValueError):
        raise ExportError(_REFUSED) from None
    if contents.keys() != expected.keys() or contents[MANIFEST_PATH] != manifest:
        raise ExportError(_REFUSED)
    _check_lock_rows(contents, manifest)
    return tuple(sorted(contents.items()))


@dataclass(frozen=True, slots=True)
class SignedExport:
    """Public bytes only. This object proves neither confirmation nor publication."""

    archive: bytes
    manifest: bytes
    statement: bytes
    signature: bytes
    public_key_pem: bytes
    fingerprint: bytes

    def files(self) -> tuple[tuple[str, bytes], ...]:
        # The signed statement is the final publication marker. A racing reader
        # can refuse a mixed generation, but can never accept unauthenticated data.
        return (
            ("release.tar", self.archive),
            ("MANIFEST.toml", self.manifest),
            ("approval_pub.pem", self.public_key_pem),
            ("approval.sha256", self.fingerprint),
            ("statement.sig", self.signature),
            ("statement.json", self.statement),
        )


def create_signed_export(
    archive: bytes,
    manifest: bytes,
    *,
    sv: str,
    sequence: int,
    producer: ApprovalKeyProducer,
) -> SignedExport:
    """Sign validated bytes with a real vault key; caller owns step-8 eligibility.

    The missing production seam is the root slot owner's post-confirmation hook:
    read confirmed STATE and its exact installed archive/MANIFEST, atomically
    reserve the next sbox.db export seq, then invoke this primitive. No caller
    boolean or locally synthesized release can substitute for that hook.
    """
    if type(producer) is not ApprovalKeyProducer:
        raise ExportError(_REFUSED)
    validate_archive(archive, manifest)
    statement = canonical_statement(sv, hashlib.sha256(archive).hexdigest(), sequence)
    public = producer.public_key()
    pem = public.public_key_pem.encode("ascii")
    der = _public_der(pem)
    fingerprint = hashlib.sha256(der).hexdigest()
    if public.algorithm is not KeyAlgorithm.ED25519 or fingerprint != public.fingerprint_sha256:
        raise ExportError(_REFUSED)
    signature = producer.sign(statement)
    if type(signature) is not bytes or len(signature) != _SIGNATURE_BYTES:
        raise ExportError(_REFUSED)
    # Refuse a changing signer, not merely a claimed public identity. This uses
    # the same accepted cryptography dependency as the existing vault signer.
    from cryptography.exceptions import InvalidSignature  # noqa: PLC0415 - vault crypto loads on use.
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (  # noqa: PLC0415
        Ed25519PublicKey,
    )

    try:
        Ed25519PublicKey.from_public_bytes(der[len(_SPKI_PREFIX) :]).verify(signature, statement)
    except (InvalidSignature, ValueError):
        raise ExportError(_REFUSED) from None
    return SignedExport(
        archive, manifest, statement, signature, pem, (fingerprint + "\n").encode("ascii")
    )


def publish_export(
    folder: Path,
    export: SignedExport,
    *,
    nonce: str,
    security_event: Callable[[str], None],
) -> tuple[WriteOutcome, ...]:
    """Publish bounded files via retained SF1 WRITE; never erase failed temporaries.

    The real supervisor must serialize its exports. Partial publication remains
    a refusal for readers, and FsioWriteError retains exact durability truth.
    The caller owns the sbox-only writable mount and its post-confirmation policy.
    """
    if type(export) is not SignedExport or re.fullmatch(r"[0-9a-f]{32}", nonce) is None:
        raise ExportError(_REFUSED)
    outcomes: list[WriteOutcome] = []
    for name, content in export.files():
        policy = WritePolicy(
            re.compile(re.escape(name)),
            re.compile(r"\.export-[0-9a-f]{32}-[A-Za-z_.]+"),
            MAX_ARCHIVE_BYTES if name == "release.tar" else MAX_MANIFEST_BYTES,
            0o644,
        )
        outcome = write_atomic(
            folder,
            name,
            content,
            policy=policy,
            temp_name=f".export-{nonce}-{name}",
            security_event=security_event,
        )
        if outcome is None or outcome.published is not True or not outcome.directory_synced:
            raise ExportError(_REFUSED)
        outcomes.append(outcome)
    return tuple(outcomes)
