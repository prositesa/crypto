# IMAGE is a protected standalone script namespace, never a product import path.
# ruff: noqa: INP001
"""IMAGE-only SF1 step-8 reader/installer; no lower-trust product imports.

Only root may install from the fixed read-only /run/trader-sbrel mount. Every
shared byte is copied through no-follow FDs before use. The existing approval
key's real Ed25519 signature authenticates the original archive; the archive's
MANIFEST authenticates ALL its files. First valid use pins SHA256(SPKI DER).

root.trust.json is a LOCAL output AFTER verification, not remote approval.
The separate SafeBox venv is built OFFLINE from signed safebox.lock and IMAGE's
protected wheel mirror. Missing mirror, confirmed export or runtime closure is
a refusal, never a fallback to the bot's program release or Python environment.
"""

from __future__ import annotations

import base64
import binascii
import fcntl
import hashlib
import io
import json
import os
import re
import secrets
import stat
import subprocess
import sys
import tarfile
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Protocol

SHARED_ROOT: Final = Path("/run/trader-sbrel")
INSTALL_ROOT: Final = Path("/opt/brain-sb")
TRUST_ROOT: Final = Path("/data/brain/trust")
WHEEL_ROOT: Final = Path("/opt/wheels/safebox")
IMAGE_PYTHON: Final = Path("/usr/local/bin/python3.14")
OPENSSL: Final = Path("/usr/bin/openssl")
MAX_ARCHIVE_BYTES: Final = 64 * 1024 * 1024
MAX_FILE_BYTES: Final = 8 * 1024 * 1024
MAX_MANIFEST_BYTES: Final = 1024 * 1024
MAX_MEMBERS: Final = 4096
MAX_SEQUENCE: Final = 2**63 - 1
MANIFEST_PATH: Final = "src/trader_safebox/data/MANIFEST.toml"
TABLE_PATH: Final = "src/trader_safebox/attestd/data/deciders.toml"
LOCK_PATH: Final = "deps/locks/safebox.lock"
_META_CAP: Final = 4096
_TABLE_CAP: Final = 64 * 1024
_CHUNK: Final = 64 * 1024
_SIGNATURE_BYTES: Final = 64
_PUBLIC_BYTES: Final = 32
_TAR_BLOCK: Final = 512
_PATH_CHARS: Final = 512
_SPKI_PREFIX: Final = bytes.fromhex("302a300506032b6570032100")
_PEM_HEADER: Final = b"-----BEGIN PUBLIC KEY-----\n"
_PEM_FOOTER: Final = b"-----END PUBLIC KEY-----\n"
_DIGEST: Final = re.compile(r"[0-9a-f]{64}")
_VERSION: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_COMPONENT: Final = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")
_LOCK_ROW: Final = re.compile(r"([a-z][a-z0-9-]*)==([0-9][A-Za-z0-9.+-]*) \\")
_EXPECTED_DEPENDENCIES: Final = frozenset({"cffi", "cryptography", "pycparser", "websockets"})
_ROOT_MODE: Final = 0o755
_FILE_MODE: Final = 0o444
_PIN_MODE: Final = 0o400
_LOCK_MODE: Final = 0o600
_EXEC_MODE: Final = 0o555
_VERIFY_TIMEOUT: Final = 10
_BUILD_TIMEOUT: Final = 120
_ENV: Final = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8"}
_REFUSED: Final = "BRAIN_RELEASE_REFUSED"
_HELD: Final = "BRAIN_SAFEBOX_RUNTIME_UNAVAILABLE"
_PRIVATE_MODE: Final = 0o700
_MAX_STAGE_ENTRIES: Final = MAX_MEMBERS * 8
_MAX_STAGE_BYTES: Final = MAX_ARCHIVE_BYTES * 8


class ReleaseError(ValueError):
    """Fixed, data-free refusal; no source bytes or failed stages are deleted."""


class ReleaseHeldError(ReleaseError):
    """An actual trusted producer or offline runtime prerequisite is missing."""


@dataclass(frozen=True, slots=True)
class ExportSnapshot:
    """Untrusted immutable copies; construction conveys no verification authority."""

    archive: bytes
    manifest: bytes
    statement: bytes
    signature: bytes
    public_key_pem: bytes
    fingerprint: bytes


@dataclass(frozen=True, slots=True)
class VerifiedRelease:
    """IMAGE result issued only after code, signature, pins and runtime checks."""

    path: Path
    sv: str
    sequence: int
    bundle_sha256: str
    table_sha256: str


@dataclass(frozen=True, slots=True)
class _Verified:
    sv: str
    sequence: int
    bundle_sha256: str
    table_sha256: str
    fingerprint: str
    contents: tuple[tuple[str, bytes], ...]


def _canonical(data: dict[str, object]) -> bytes:
    return (
        json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    ).encode("ascii")


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ReleaseError(_REFUSED)
    return result


def _constant(value: str) -> object:
    del value
    raise ReleaseError(_REFUSED)


def _json(raw: bytes) -> dict[str, object]:
    if type(raw) is not bytes or not 0 < len(raw) <= _META_CAP:
        raise ReleaseError(_REFUSED)
    try:
        data = json.loads(raw.decode("ascii"), object_pairs_hook=_pairs, parse_constant=_constant)
    except (ValueError, UnicodeError):
        raise ReleaseError(_REFUSED) from None
    if type(data) is not dict or _canonical(data) != raw:
        raise ReleaseError(_REFUSED)
    return data


def _statement(raw: bytes) -> tuple[str, str, int]:
    data = _json(raw)
    sv, digest, sequence = data.get("sv"), data.get("bundle_sha256"), data.get("seq")
    if (
        set(data) != {"sv", "bundle_sha256", "seq"}
        or type(sv) is not str
        or _VERSION.fullmatch(sv) is None
        or type(digest) is not str
        or _DIGEST.fullmatch(digest) is None
        or type(sequence) is not int
        or not 1 <= sequence <= MAX_SEQUENCE
    ):
        raise ReleaseError(_REFUSED)
    return sv, digest, sequence


def _public_der(pem: bytes) -> bytes:
    if type(pem) is not bytes or not pem.startswith(_PEM_HEADER) or not pem.endswith(_PEM_FOOTER):
        raise ReleaseError(_REFUSED)
    try:
        der = base64.b64decode(
            pem[len(_PEM_HEADER) : -len(_PEM_FOOTER)].removesuffix(b"\n"), validate=True
        )
    except (ValueError, binascii.Error):
        raise ReleaseError(_REFUSED) from None
    if (
        len(der) != len(_SPKI_PREFIX) + _PUBLIC_BYTES
        or not der.startswith(_SPKI_PREFIX)
        or pem != _PEM_HEADER + base64.b64encode(der) + b"\n" + _PEM_FOOTER
    ):
        raise ReleaseError(_REFUSED)
    return der


def _root() -> None:
    if sys.platform != "linux" or os.geteuid() != 0:
        raise ReleaseError("IMAGE root required")


def _root_directory(path: Path) -> None:
    if not path.is_absolute() or path != Path(os.path.normpath(str(path))):
        raise ReleaseError(_REFUSED)
    for directory in (*reversed(path.parents), path):
        details = directory.lstat()
        if (
            not stat.S_ISDIR(details.st_mode)
            or details.st_uid != 0
            or stat.S_IMODE(details.st_mode) not in {0o711, _ROOT_MODE}
        ):
            raise ReleaseError(_REFUSED)


def _private_directory(path: Path) -> None:
    """IMAGE deliberately provisions /data/brain and trust root0700 (IR05)."""
    if not path.is_absolute() or path != Path(os.path.normpath(str(path))):
        raise ReleaseError(_REFUSED)
    for directory in (*reversed(path.parents), path):
        details = directory.lstat()
        if (
            not stat.S_ISDIR(details.st_mode)
            or details.st_uid != 0
            or stat.S_IMODE(details.st_mode) not in {_PRIVATE_MODE, 0o711, _ROOT_MODE}
        ):
            raise ReleaseError(_REFUSED)


def _root_file(path: Path, *, executable: bool = False) -> None:
    _root_directory(path.parent)
    details = path.lstat()
    if (
        not stat.S_ISREG(details.st_mode)
        or details.st_uid != 0
        or details.st_nlink != 1
        or details.st_mode & 0o022
        or (executable and not details.st_mode & stat.S_IXUSR)
    ):
        raise ReleaseError(_REFUSED)


def _sealed(data: bytes) -> int:
    descriptor = os.memfd_create("brain-release-public", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        _write_all(descriptor, data)
        os.lseek(descriptor, 0, os.SEEK_SET)
        fcntl.fcntl(
            descriptor,
            fcntl.F_ADD_SEALS,
            fcntl.F_SEAL_SEAL | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_GROW | fcntl.F_SEAL_WRITE,
        )
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor


def _signature(der: bytes, statement: bytes, signature: bytes) -> None:
    if (
        sys.platform != "linux"
        or type(signature) is not bytes
        or len(signature) != _SIGNATURE_BYTES
    ):
        raise ReleaseError(_REFUSED)
    try:
        _root_file(OPENSSL, executable=True)
    except OSError:
        raise ReleaseHeldError(_HELD) from None
    owned: list[int] = []
    try:
        for content in (der, statement, signature):
            owned.append(_sealed(content))  # noqa: PERF401 - retain ownership if a later memfd fails.
        public_fd, statement_fd, signature_fd = owned
        result = subprocess.run(  # noqa: S603 - fixed IMAGE executable, public data in sealed FDs.
            [
                str(OPENSSL),
                "pkeyutl",
                "-verify",
                "-pubin",
                "-keyform",
                "DER",
                "-rawin",
                "-inkey",
                f"/proc/self/fd/{public_fd}",
                "-in",
                f"/proc/self/fd/{statement_fd}",
                "-sigfile",
                f"/proc/self/fd/{signature_fd}",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            pass_fds=tuple(owned),
            check=False,
            timeout=_VERIFY_TIMEOUT,
            env=_ENV,
            cwd="/",
        )
        if result.returncode != 0:
            raise ReleaseError(_REFUSED)
    except (OSError, subprocess.SubprocessError):
        raise ReleaseError(_REFUSED) from None
    finally:
        for descriptor in owned:
            os.close(descriptor)


def _relative(name: object) -> str:
    if (
        type(name) is not str
        or len(name) > _PATH_CHARS
        or any(
            _COMPONENT.fullmatch(part) is None or part in {".", ".."} for part in name.split("/")
        )
    ):
        raise ReleaseError(_REFUSED)
    return name


def _manifest(raw: bytes) -> dict[str, str]:
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_MANIFEST_BYTES:
        raise ReleaseError(_REFUSED)
    try:
        data = tomllib.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise ReleaseError(_REFUSED) from None
    if set(data) != {"format", "file", "lock"} and set(data) != {"format", "file"}:
        raise ReleaseError(_REFUSED)
    rows = data.get("file")
    if type(data.get("format")) is not int or data["format"] != 1 or type(rows) is not list:
        raise ReleaseError(_REFUSED)
    result: dict[str, str] = {}
    for row in rows:
        if type(row) is not dict or not {"path", "kind", "sha256"} <= row.keys():
            raise ReleaseError(_REFUSED)
        name, digest = _relative(row["path"]), row["sha256"]
        if (
            name in result
            or name == MANIFEST_PATH
            or type(row["kind"]) is not str
            or row["kind"] not in {"FILE", "INVARIANT", "PIN"}
            or type(digest) is not str
            or _DIGEST.fullmatch(digest) is None
        ):
            raise ReleaseError(_REFUSED)
        result[name] = digest
    if not result or len(result) >= MAX_MEMBERS or TABLE_PATH not in result:
        raise ReleaseError(_REFUSED)
    for row in rows:
        fields = (
            {"path", "kind", "sha256", "bound"}
            if row["kind"] == "PIN"
            else {"path", "kind", "sha256"}
        )
        if set(row) != fields or (row["kind"] == "PIN" and _relative(row["bound"]) not in result):
            raise ReleaseError(_REFUSED)
    return result


def _check_lock_rows(contents: dict[str, bytes], manifest: bytes) -> None:
    rows = tomllib.loads(manifest.decode("utf-8")).get("lock")
    lock = contents.get(LOCK_PATH)
    if lock is None:
        if rows is not None:
            raise ReleaseError(_REFUSED)
        return
    if _parsed_lock_rows(lock) != _manifest_lock_rows(rows):
        raise ReleaseError(_REFUSED)


def _manifest_lock_rows(rows: object) -> dict[str, tuple[str, frozenset[str]]]:
    if type(rows) is not list or not rows:
        raise ReleaseError(_REFUSED)
    expected: dict[str, tuple[str, frozenset[str]]] = {}
    for row in rows:
        if type(row) is not dict or set(row) != {"name", "version", "sha256"}:
            raise ReleaseError(_REFUSED)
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
            raise ReleaseError(_REFUSED)
        expected[name] = version, frozenset(hashes)
    return expected


def _parsed_lock_rows(lock: bytes) -> dict[str, tuple[str, frozenset[str]]]:
    try:
        lines = lock.decode("ascii").splitlines()
    except UnicodeError:
        raise ReleaseError(_REFUSED) from None
    actual: dict[str, tuple[str, set[str]]] = {}
    current: str | None = None
    for line in lines:
        if not line or line.startswith("#") or line in {"--only-binary=:all:", "--require-hashes"}:
            continue
        matched = re.fullmatch(r"([a-z][a-z0-9-]*)==([0-9][A-Za-z0-9.+-]*) \\", line)
        if matched is not None:
            name, version = matched.groups()
            if name in actual:
                raise ReleaseError(_REFUSED)
            current = name
            actual[name] = version, set()
        else:
            digest = line.strip().removesuffix(" \\")
            if (
                current is None
                or not digest.startswith("--hash=sha256:")
                or _DIGEST.fullmatch(digest[14:]) is None
            ):
                raise ReleaseError(_REFUSED)
            actual[current][1].add(digest[14:])
    return {name: (version, frozenset(hashes)) for name, (version, hashes) in actual.items()}


def _tar_headers(archive: bytes) -> None:
    """Forbid hidden PAX/GNU/sparse headers and concatenated/trailing payloads."""
    if len(archive) % _TAR_BLOCK:
        raise ReleaseError(_REFUSED)
    offset = 0
    count = 0
    while offset + _TAR_BLOCK <= len(archive):
        header = archive[offset : offset + _TAR_BLOCK]
        if not any(header):
            if len(archive) - offset < 2 * _TAR_BLOCK or any(archive[offset:]):
                raise ReleaseError(_REFUSED)
            return
        count += 1
        if count > MAX_MEMBERS or header[156:157] not in {b"0", b"\x00", b"5"}:
            raise ReleaseError(_REFUSED)
        size_bytes = header[124:136].rstrip(b"\x00 ").lstrip(b" ")
        if not size_bytes or any(char not in b"01234567" for char in size_bytes):
            raise ReleaseError(_REFUSED)
        size = int(size_bytes, 8)
        if size > MAX_FILE_BYTES:
            raise ReleaseError(_REFUSED)
        offset += _TAR_BLOCK + ((size + _TAR_BLOCK - 1) // _TAR_BLOCK) * _TAR_BLOCK
    raise ReleaseError(_REFUSED)


def _archive(archive: bytes, manifest: bytes) -> tuple[tuple[str, bytes], ...]:
    if type(archive) is not bytes or not 0 < len(archive) <= MAX_ARCHIVE_BYTES:
        raise ReleaseError(_REFUSED)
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
                    raise ReleaseError(_REFUSED)
                seen.add(name)
                if member.isdir():
                    if name not in parents or member.size != 0:
                        raise ReleaseError(_REFUSED)
                    continue
                if (
                    not member.isreg()
                    or member.sparse is not None
                    or member.linkname
                    or name not in expected
                    or not 0 <= member.size <= MAX_FILE_BYTES
                ):
                    raise ReleaseError(_REFUSED)
                total += member.size
                if total > MAX_ARCHIVE_BYTES:
                    raise ReleaseError(_REFUSED)
                stream = opened.extractfile(member)
                if stream is None:
                    raise ReleaseError(_REFUSED)
                with stream:
                    content = stream.read(MAX_FILE_BYTES + 1)
                if (
                    len(content) != member.size
                    or hashlib.sha256(content).hexdigest() != expected[name]
                ):
                    raise ReleaseError(_REFUSED)
                contents[name] = content
    except (tarfile.TarError, OSError, EOFError, ValueError):
        raise ReleaseError(_REFUSED) from None
    if contents.keys() != expected.keys() or contents[MANIFEST_PATH] != manifest:
        raise ReleaseError(_REFUSED)
    _check_lock_rows(contents, manifest)
    return tuple(sorted(contents.items()))


def verify_snapshot(snapshot: ExportSnapshot) -> _Verified:
    """Actual cryptographic/content check only; does not pin or install anything."""
    if type(snapshot) is not ExportSnapshot:
        raise ReleaseError(_REFUSED)
    sv, bundle_sha256, sequence = _statement(snapshot.statement)
    der = _public_der(snapshot.public_key_pem)
    fingerprint = hashlib.sha256(der).hexdigest()
    if snapshot.fingerprint != (fingerprint + "\n").encode("ascii"):
        raise ReleaseError(_REFUSED)
    _signature(der, snapshot.statement, snapshot.signature)
    if hashlib.sha256(snapshot.archive).hexdigest() != bundle_sha256:
        raise ReleaseError(_REFUSED)
    contents = _archive(snapshot.archive, snapshot.manifest)
    table = dict(contents)[TABLE_PATH]
    if not 0 < len(table) <= _TABLE_CAP:
        raise ReleaseError(_REFUSED)
    return _Verified(
        sv, sequence, bundle_sha256, hashlib.sha256(table).hexdigest(), fingerprint, contents
    )


def _directory_fd(folder: Path) -> int:
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    current = os.open("/", flags)
    try:
        for component in folder.parts[1:]:
            following = os.open(component, flags, dir_fd=current)
            os.close(current)
            current = following
    except BaseException:
        os.close(current)
        raise
    return current


def _copy_at(directory: int, name: str, maximum: int, *, private_mode: int | None = None) -> bytes:
    descriptor = os.open(
        name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=directory
    )
    try:
        before = os.fstat(descriptor)
        _regular_copy(before, maximum, private_mode)
        chunks: list[bytes] = []
        size = 0
        while True:
            chunk = os.read(descriptor, min(_CHUNK, maximum + 1 - size))
            size += len(chunk)
            if size > maximum:
                raise ReleaseError(_REFUSED)
            if not chunk:
                break
            chunks.append(chunk)
        after = os.fstat(descriptor)
        _regular_copy(after, maximum, private_mode)
        if (
            before.st_dev,
            before.st_ino,
            before.st_size,
            before.st_mtime_ns,
            before.st_ctime_ns,
        ) != (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
            after.st_ctime_ns,
        ) or size != after.st_size:
            raise ReleaseError(_REFUSED)
        return b"".join(chunks)
    finally:
        os.close(descriptor)


def _regular_copy(details: os.stat_result, maximum: int, private_mode: int | None) -> None:
    if (
        not stat.S_ISREG(details.st_mode)
        or details.st_nlink != 1
        or not 0 <= details.st_size <= maximum
    ):
        raise ReleaseError(_REFUSED)
    if private_mode is not None and (
        details.st_uid != 0 or stat.S_IMODE(details.st_mode) != private_mode
    ):
        raise ReleaseError(_REFUSED)


def read_export() -> ExportSnapshot:
    """SF1 copy from the fixed RO mount only; statvfs checks its actual open FD."""
    _root()
    try:
        descriptor = _directory_fd(SHARED_ROOT)
    except OSError:
        raise ReleaseHeldError(_HELD) from None
    try:
        if not os.fstatvfs(descriptor).f_flag & os.ST_RDONLY:
            raise ReleaseError("SAFEBOX export mount must be read-only")
        return ExportSnapshot(
            _copy_at(descriptor, "release.tar", MAX_ARCHIVE_BYTES),
            _copy_at(descriptor, "MANIFEST.toml", MAX_MANIFEST_BYTES),
            _copy_at(descriptor, "statement.json", _META_CAP),
            _copy_at(descriptor, "statement.sig", _SIGNATURE_BYTES),
            _copy_at(descriptor, "approval_pub.pem", _META_CAP),
            _copy_at(descriptor, "approval.sha256", _META_CAP),
        )
    except OSError:
        raise ReleaseError(_REFUSED) from None
    finally:
        os.close(descriptor)


def _write_all(descriptor: int, data: bytes) -> None:
    remaining = memoryview(data)
    while remaining:
        try:
            written = os.write(descriptor, remaining)
        except InterruptedError:
            continue
        if written <= 0:
            raise ReleaseError(_REFUSED)
        remaining = remaining[written:]


def _new_file(path: Path, data: bytes, mode: int = _FILE_MODE) -> None:
    descriptor = os.open(
        path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600
    )
    try:
        _write_all(descriptor, data)
        os.fchmod(descriptor, mode)
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _sync_directory(path: Path) -> None:
    descriptor = _directory_fd(path)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _atomic_private(name: str, data: bytes) -> None:
    directory = _protected_fd(TRUST_ROOT, private=True)
    try:
        previous = _owned_at(directory, name, frozenset({_PIN_MODE}))
        _private_transition(name, data, None if previous is None else previous[0])
        _publish_owned(directory, name, data, _PIN_MODE, previous)
    finally:
        os.close(directory)


def _protected_fd(path: Path, *, private: bool = False) -> int:
    (_private_directory if private else _root_directory)(path)
    directory = _directory_fd(path)
    try:
        details = os.fstat(directory)
        modes = {_PRIVATE_MODE, 0o711, _ROOT_MODE} if private else {0o711, _ROOT_MODE}
        if (
            details.st_uid != 0
            or stat.S_IMODE(details.st_mode) not in modes
            or not _same_inode(details, path.lstat())
        ):
            raise ReleaseError(_REFUSED)  # noqa: TRY301 - close the held directory on refusal.
    except BaseException:
        os.close(directory)
        raise
    return directory


def _same_inode(left: os.stat_result, right: os.stat_result) -> bool:
    return (left.st_dev, left.st_ino) == (right.st_dev, right.st_ino)


def _same_entry(directory: int, name: str, expected: os.stat_result | None) -> None:
    try:
        actual = os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        if expected is None:
            return
        raise ReleaseError(_REFUSED) from None
    if (
        expected is None
        or not _same_inode(actual, expected)
        or (
            actual.st_mode,
            actual.st_uid,
            actual.st_gid,
            actual.st_nlink,
            actual.st_size,
            actual.st_mtime_ns,
            actual.st_ctime_ns,
        )
        != (
            expected.st_mode,
            expected.st_uid,
            expected.st_gid,
            expected.st_nlink,
            expected.st_size,
            expected.st_mtime_ns,
            expected.st_ctime_ns,
        )
    ):
        raise ReleaseError(_REFUSED)


def _owned_at(
    directory: int, name: str, modes: frozenset[int]
) -> tuple[bytes, os.stat_result] | None:
    try:
        details = os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return None
    _regular_copy(details, _META_CAP, None)
    if details.st_uid != 0 or stat.S_IMODE(details.st_mode) not in modes:
        raise ReleaseHeldError("interrupted release file custody refused")
    data = _copy_at(directory, name, _META_CAP)
    _same_entry(directory, name, details)
    return data, details


def _private_transition(name: str, data: bytes, previous: bytes | None) -> None:
    if name == "approval.pin":
        if previous is not None and previous != data:
            raise ReleaseError("SAFEBOX approval key changed")
        return
    if name != "release.highwater":
        raise ReleaseError(_REFUSED)
    sv, digest, sequence = _statement(data)
    if previous is not None:
        old_sv, old_digest, old_sequence = _statement(previous)
        if sequence < old_sequence or (
            sequence == old_sequence and (sv, digest) != (old_sv, old_digest)
        ):
            raise ReleaseError("SAFEBOX release sequence refused")


def _publish_owned(
    directory: int, name: str, data: bytes, mode: int, previous: tuple[bytes, os.stat_result] | None
) -> None:
    """Finish exact legacy pending bytes; new writes use unique retained temps.

    Root-only ancestors plus the installer's flock exclude untrusted writers.
    Held dirfds and identity fences refuse namespace changes before replacing
    only the validated final entry. A malformed legacy temporary stays HELD.
    """
    legacy = f".{name}.pending"
    pending = _owned_at(directory, legacy, frozenset({mode, _LOCK_MODE}))
    if pending is not None and pending[0] != data:
        raise ReleaseHeldError("interrupted release bytes differ")
    if pending is None and previous is not None and previous[0] == data:
        _same_entry(directory, name, previous[1])
        descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
        try:
            if not _same_inode(os.fstat(descriptor), previous[1]):
                raise ReleaseError(_REFUSED)
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        os.fsync(directory)
        return
    temporary = legacy if pending is not None else f".{name}.{secrets.token_hex(16)}.pending"
    if pending is None:
        descriptor = os.open(
            temporary,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            _LOCK_MODE,
            dir_fd=directory,
        )
    else:
        descriptor = os.open(
            temporary, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
        )
    try:
        if pending is None:
            _write_all(descriptor, data)
        elif not _same_inode(os.fstat(descriptor), pending[1]):
            raise ReleaseError(_REFUSED)
        if pending is not None:
            _same_entry(directory, temporary, pending[1])
        os.fchmod(descriptor, mode)
        os.fsync(descriptor)
        source = os.fstat(descriptor)
        _same_entry(directory, temporary, source)
        _same_entry(directory, name, None if previous is None else previous[1])
        os.replace(temporary, name, src_dir_fd=directory, dst_dir_fd=directory)
        if not _same_inode(source, os.stat(name, dir_fd=directory, follow_symlinks=False)):
            raise ReleaseError(_REFUSED)
        os.fsync(directory)
    finally:
        os.close(descriptor)


def _private_copy(name: str) -> bytes | None:
    directory = _directory_fd(TRUST_ROOT)
    try:
        try:
            return _copy_at(directory, name, _META_CAP, private_mode=_PIN_MODE)
        except FileNotFoundError:
            return None
    finally:
        os.close(directory)


def _pin_and_sequence(verified: _Verified) -> None:
    pin = _private_copy("approval.pin")
    highwater = _private_copy("release.highwater")
    expected = (verified.fingerprint + "\n").encode("ascii")
    if pin is not None and pin != expected:
        raise ReleaseError("SAFEBOX approval key changed")
    if highwater is not None:
        if pin is None:
            raise ReleaseHeldError("high-water exists without approval pin")
        _check_sequence(verified, highwater)
    directory = _protected_fd(TRUST_ROOT, private=True)
    try:
        pending = _owned_at(
            directory, ".release.highwater.pending", frozenset({_PIN_MODE, _LOCK_MODE})
        )
        if pending is not None and pending[0] != _canonical(
            {"sv": verified.sv, "seq": verified.sequence, "bundle_sha256": verified.bundle_sha256}
        ):
            raise ReleaseHeldError("interrupted high-water differs")
    finally:
        os.close(directory)
    # Only after BOTH existing trust facts were validated, finish the first pin.
    _atomic_private("approval.pin", expected)


def _check_sequence(verified: _Verified, highwater: bytes) -> None:
    sv, digest, sequence = _statement(highwater)
    if verified.sequence < sequence or (
        verified.sequence == sequence and (verified.bundle_sha256 != digest or verified.sv != sv)
    ):
        raise ReleaseError("SAFEBOX release sequence refused")


def _receipt(verified: _Verified) -> bytes:
    return _canonical(
        {
            "format": 1,
            "sv": verified.sv,
            "seq": verified.sequence,
            "bundle_sha256": verified.bundle_sha256,
            "table_sha256": verified.table_sha256,
        }
    )


def _dependencies(lock: bytes) -> dict[str, str]:
    try:
        lines = lock.decode("ascii").splitlines()
    except UnicodeError:
        raise ReleaseError(_REFUSED) from None
    result: dict[str, str] = {}
    current: str | None = None
    hashes = 0
    for line in lines:
        if not line or line.startswith("#") or line in {"--only-binary=:all:", "--require-hashes"}:
            continue
        matched = _LOCK_ROW.fullmatch(line)
        if matched is not None:
            if current is not None and not hashes:
                raise ReleaseError(_REFUSED)
            name, version = matched.groups()
            if name in result:
                raise ReleaseError(_REFUSED)
            result[name] = version
            current, hashes = name, 0
            continue
        hash_text = line.strip().removesuffix(" \\")
        if (
            current is None
            or not hash_text.startswith("--hash=sha256:")
            or _DIGEST.fullmatch(hash_text[14:]) is None
        ):
            raise ReleaseError(_REFUSED)
        hashes += 1
    if current is None or not hashes or result.keys() != _EXPECTED_DEPENDENCIES:
        raise ReleaseError(_REFUSED)
    return result


def _run(argv: list[str], *, timeout: int) -> None:
    try:
        result = subprocess.run(  # noqa: S603 - trusted IMAGE paths and validated installed paths only.
            argv,
            check=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            cwd="/",
            env=_ENV,
            umask=0o022,
        )
    except (OSError, subprocess.SubprocessError):
        raise ReleaseHeldError(_HELD) from None
    if result.returncode != 0:
        raise ReleaseHeldError(_HELD)


def _make_directory(path: Path) -> None:
    path.mkdir(mode=_ROOT_MODE)
    path.chmod(_ROOT_MODE)


def _parents(path: Path, stop: Path) -> None:
    pending: list[Path] = []
    parent = path.parent
    while parent != stop:
        if parent.exists():
            break
        pending.append(parent)
        parent = parent.parent
    for directory in reversed(pending):
        _make_directory(directory)


def _write_contents(stage: Path, verified: _Verified, snapshot: ExportSnapshot) -> None:
    for name, data in verified.contents:
        target = stage / name
        _parents(target, stage)
        _new_file(target, data)
    package = stage / "trader_safebox"
    _make_directory(package)
    prefix = "src/trader_safebox/"
    for name, data in verified.contents:
        if name.startswith(prefix):
            target = package / name[len(prefix) :]
            _parents(target, package)
            _new_file(target, data)
    for name, data in (
        ("release.tar", snapshot.archive),
        ("MANIFEST.toml", snapshot.manifest),
        ("statement.json", snapshot.statement),
        ("statement.sig", snapshot.signature),
        ("approval_pub.pem", snapshot.public_key_pem),
        ("approval.sha256", snapshot.fingerprint),
    ):
        _new_file(stage / name, data)


class RuntimeContents(Protocol):
    @property
    def contents(self) -> tuple[tuple[str, bytes], ...]: ...


def _runtime_check(release: Path, verified: RuntimeContents) -> None:
    contents = dict(verified.contents)
    if LOCK_PATH not in contents or "src/trader_safebox/__init__.py" not in contents:
        raise ReleaseHeldError(_HELD)
    dependencies = _dependencies(contents[LOCK_PATH])
    python = release / "venv/bin/python"
    _interpreter(python)
    expected_files = {
        name.removeprefix("src/"): hashlib.sha256(data).hexdigest()
        for name, data in verified.contents
        if name.startswith("src/trader_safebox/")
    }
    # This script is frozen IMAGE text. It imports the accepted SafeBox closure
    # only in its dedicated venv process, after hashes/ownership passed. It also
    # rejects unexpected distributions and verifies installed wheel RECORDs.
    script = f"""import base64
import hashlib
import importlib.metadata as metadata
import json
import pathlib
import sys
assert sys.version_info[:2] == (3, 14)
assert sys.prefix != sys.base_prefix
expected = json.loads({json.dumps(json.dumps(dependencies))})
distributions = list(metadata.distributions())
actual = {{d.metadata['Name'].lower().replace('_', '-'): d.version for d in distributions}}
assert actual == expected
assert len(distributions) == len(expected)
root = pathlib.Path(sys.prefix) / 'lib/python3.14/site-packages'
files = json.loads({json.dumps(json.dumps(expected_files))})
actual_files = {{p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in (root / 'trader_safebox').rglob('*') if p.is_file()}}
assert actual_files == files
for distribution in metadata.distributions():
    for entry in distribution.files or ():
        if entry.hash is not None:
            path = pathlib.Path(distribution.locate_file(entry))
            assert path.is_file() and not path.is_symlink()
            assert path.resolve().is_relative_to(pathlib.Path(sys.prefix))
            digest = hashlib.new(entry.hash.mode, path.read_bytes()).digest()
            assert base64.urlsafe_b64encode(digest).rstrip(b'=').decode('ascii') == entry.hash.value
import trader_safebox.attestd.server
import trader_safebox.attestd.spawn_profile
assert pathlib.Path(trader_safebox.attestd.server.__file__).is_relative_to(root)
"""
    _run([str(python), "-I", "-B", "-c", script], timeout=_VERIFY_TIMEOUT)


def _build_runtime(stage: Path, verified: RuntimeContents) -> None:
    contents = dict(verified.contents)
    if LOCK_PATH not in contents:
        raise ReleaseHeldError(_HELD)
    _dependencies(contents[LOCK_PATH])
    try:
        _root_file(IMAGE_PYTHON, executable=True)
        _root_directory(WHEEL_ROOT)
        if not any(WHEEL_ROOT.iterdir()):
            raise ReleaseHeldError(_HELD)
        for wheel in WHEEL_ROOT.iterdir():
            if wheel.suffix != ".whl":
                raise ReleaseHeldError(_HELD)
            _root_file(wheel)
    except OSError:
        raise ReleaseHeldError(_HELD) from None
    # Use IMAGE pip to target a venv WITHOUT its own pip, and never resolve or
    # download dependencies. pip itself cannot become a runtime dependency.
    venv = stage / "venv"
    _run(
        [str(IMAGE_PYTHON), "-I", "-m", "venv", "--copies", "--without-pip", str(venv)],
        timeout=_BUILD_TIMEOUT,
    )
    python = venv / "bin/python"
    _interpreter(python)
    _run(
        [
            str(IMAGE_PYTHON),
            "-I",
            "-m",
            "pip",
            "--isolated",
            "--python",
            str(python),
            "install",
            "--no-index",
            "--no-deps",
            "--no-cache-dir",
            "--no-compile",
            "--only-binary=:all:",
            "--require-hashes",
            "--find-links",
            str(WHEEL_ROOT),
            "-r",
            str(stage / LOCK_PATH),
        ],
        timeout=_BUILD_TIMEOUT,
    )
    site = venv / "lib/python3.14/site-packages/trader_safebox"
    _make_directory(site)
    for name, data in verified.contents:
        if name.startswith("src/trader_safebox/"):
            target = site / name.removeprefix("src/trader_safebox/")
            _parents(target, site)
            _new_file(target, data)
    _runtime_check(stage, verified)


def _interpreter(python: Path) -> None:
    copies: list[bytes] = []
    for executable in (IMAGE_PYTHON, python):
        _root_file(executable, executable=True)
        directory = _directory_fd(executable.parent)
        try:
            copies.append(_copy_at(directory, executable.name, MAX_ARCHIVE_BYTES))
        finally:
            os.close(directory)
    if copies[0] != copies[1]:
        raise ReleaseHeldError(_HELD)


def _freeze_tree(stage: Path) -> None:
    # Generated venv lib64 is a root-created convenience symlink, unused on the
    # fixed CPython lib/python3.14 path. Remove only that exact known alias.
    lib64 = stage / "venv/lib64"
    if lib64.is_symlink() and lib64.readlink() == Path("lib"):
        lib64.unlink()
    for directory, dirs, files in os.walk(stage, topdown=False, followlinks=False):
        folder = Path(directory)
        for name in dirs:
            details = (folder / name).lstat()
            if not stat.S_ISDIR(details.st_mode) or details.st_uid != 0:
                raise ReleaseError(_REFUSED)
        for name in files:
            path = folder / name
            details = path.lstat()
            if not stat.S_ISREG(details.st_mode) or details.st_uid != 0 or details.st_nlink != 1:
                raise ReleaseError(_REFUSED)
            path.chmod(_EXEC_MODE if details.st_mode & stat.S_IXUSR else _FILE_MODE)
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        folder.chmod(_ROOT_MODE)
        _sync_directory(folder)


def _installed(release: Path, verified: _Verified, *, refresh: bool = False) -> None:
    _root_directory(release)
    _installed_proof(release, verified)
    expected = dict(verified.contents)
    for name, data in expected.items():
        path = release / name
        _root_file(path)
        directory_fd = _directory_fd(path.parent)
        try:
            if _copy_at(directory_fd, path.name, MAX_FILE_BYTES, private_mode=_FILE_MODE) != data:
                raise ReleaseError(_REFUSED)
        finally:
            os.close(directory_fd)
    _installed_package(release, verified)
    receipt = _installed_receipt(release, verified, refresh=refresh)
    _immutable_runtime(release)
    _runtime_check(release, verified)
    if refresh:
        directory = _protected_fd(release)
        try:
            previous = _owned_at(directory, "root.trust.json", frozenset({_FILE_MODE}))
            if previous is None or previous[0] != receipt:
                raise ReleaseError(_REFUSED)
            _publish_owned(directory, "root.trust.json", _receipt(verified), _FILE_MODE, previous)
        finally:
            os.close(directory)


def _installed_proof(release: Path, verified: _Verified) -> None:
    directory = _directory_fd(release)
    try:
        snapshot = ExportSnapshot(
            *(
                _copy_at(directory, name, cap, private_mode=_FILE_MODE)
                for name, cap in (
                    ("release.tar", MAX_ARCHIVE_BYTES),
                    ("MANIFEST.toml", MAX_MANIFEST_BYTES),
                    ("statement.json", _META_CAP),
                    ("statement.sig", _SIGNATURE_BYTES),
                    ("approval_pub.pem", _META_CAP),
                    ("approval.sha256", _META_CAP),
                )
            )
        )
    finally:
        os.close(directory)
    stored = verify_snapshot(snapshot)
    if (
        stored.sv != verified.sv
        or stored.bundle_sha256 != verified.bundle_sha256
        or stored.table_sha256 != verified.table_sha256
        or stored.fingerprint != verified.fingerprint
        or stored.sequence > verified.sequence
        or stored.contents != verified.contents
    ):
        raise ReleaseError(_REFUSED)


def _installed_package(release: Path, verified: _Verified) -> None:
    package = release / "trader_safebox"
    actual: dict[str, str] = {}
    for directory, dirs, files in os.walk(package, followlinks=False):
        folder = Path(directory)
        _root_directory(folder)
        for name in dirs:
            _root_directory(folder / name)
        for name in files:
            path = folder / name
            _root_file(path)
            descriptor = _directory_fd(folder)
            try:
                data = _copy_at(descriptor, name, MAX_FILE_BYTES, private_mode=_FILE_MODE)
            finally:
                os.close(descriptor)
            actual[path.relative_to(release).as_posix()] = hashlib.sha256(data).hexdigest()
    required = {
        name.removeprefix("src/"): hashlib.sha256(data).hexdigest()
        for name, data in verified.contents
        if name.startswith("src/trader_safebox/")
    }
    if actual != required:
        raise ReleaseError(_REFUSED)


def _installed_receipt(release: Path, verified: _Verified, *, refresh: bool) -> bytes:
    receipt_fd = _directory_fd(release)
    try:
        receipt = _copy_at(receipt_fd, "root.trust.json", _META_CAP, private_mode=_FILE_MODE)
        old = _json(receipt)
        sequence = old.get("seq")
        if (
            set(old) != {"format", "sv", "seq", "bundle_sha256", "table_sha256"}
            or type(old.get("format")) is not int
            or old["format"] != 1
            or old["sv"] != verified.sv
            or old["bundle_sha256"] != verified.bundle_sha256
            or old["table_sha256"] != verified.table_sha256
            or type(sequence) is not int
            or not 1 <= sequence <= verified.sequence
            or (not refresh and receipt != _receipt(verified))
        ):
            raise ReleaseError(_REFUSED)
    finally:
        os.close(receipt_fd)
    return receipt


def _immutable_runtime(release: Path) -> None:
    for directory, dirs, files in os.walk(release / "venv", followlinks=False):
        folder = Path(directory)
        _root_directory(folder)
        for name in dirs:
            _root_directory(folder / name)
        for name in files:
            path = folder / name
            _root_file(path)
            if path.lstat().st_mode & 0o222:
                raise ReleaseError(_REFUSED)


def _activate(verified: _Verified) -> None:
    # Persist sequence BEFORE current. A power cut cannot permit a downgrade;
    # restart may finish this SAME signed generation. The old current never
    # authorizes a lower sequence once the high-water write became durable.
    directory = _protected_fd(INSTALL_ROOT)
    try:
        _validate_current_proof(INSTALL_ROOT / verified.sv, verified.sv, verified)
        current = _current_link(directory, "current", verified, pending=False)
        interrupted = _current_link(directory, ".current.pending", verified, pending=True)
        _atomic_private(
            "release.highwater",
            _canonical(
                {
                    "sv": verified.sv,
                    "seq": verified.sequence,
                    "bundle_sha256": verified.bundle_sha256,
                }
            ),
        )
        if (
            current is not None
            and os.readlink("current", dir_fd=directory) == verified.sv
            and interrupted is None
        ):
            os.fsync(directory)
            return
        temporary = (
            ".current.pending"
            if interrupted is not None
            else f".current.{secrets.token_hex(16)}.pending"
        )
        if interrupted is None:
            os.symlink(verified.sv, temporary, dir_fd=directory)
            interrupted = os.stat(temporary, dir_fd=directory, follow_symlinks=False)
        _same_entry(directory, temporary, interrupted)
        _same_entry(directory, "current", current)
        os.replace(temporary, "current", src_dir_fd=directory, dst_dir_fd=directory)
        if not _same_inode(
            interrupted, os.stat("current", dir_fd=directory, follow_symlinks=False)
        ):
            raise ReleaseError(_REFUSED)
        os.fsync(directory)
    finally:
        os.close(directory)


def _current_link(
    directory: int, name: str, verified: _Verified, *, pending: bool
) -> os.stat_result | None:
    try:
        details = os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if not stat.S_ISLNK(details.st_mode) or details.st_uid != 0 or details.st_nlink != 1:
        raise ReleaseHeldError("interrupted current custody refused")
    target = os.readlink(name, dir_fd=directory)
    if _VERSION.fullmatch(target) is None or (pending and target != verified.sv):
        raise ReleaseHeldError("interrupted current target differs")
    slot = INSTALL_ROOT / target
    try:
        _root_directory(slot)
        _validate_current_proof(slot, target, verified)
    except OSError:
        raise ReleaseHeldError("current release target unavailable") from None
    _same_entry(directory, name, details)
    return details


def _validate_current_proof(slot: Path, target: str, verified: _Verified) -> None:
    directory = _protected_fd(slot)
    try:
        copied = ExportSnapshot(
            *(
                _copy_at(directory, name, cap, private_mode=_FILE_MODE)
                for name, cap in (
                    ("release.tar", MAX_ARCHIVE_BYTES),
                    ("MANIFEST.toml", MAX_MANIFEST_BYTES),
                    ("statement.json", _META_CAP),
                    ("statement.sig", _SIGNATURE_BYTES),
                    ("approval_pub.pem", _META_CAP),
                    ("approval.sha256", _META_CAP),
                )
            )
        )
        receipt = _json(_copy_at(directory, "root.trust.json", _META_CAP, private_mode=_FILE_MODE))
    finally:
        os.close(directory)
    stored = verify_snapshot(copied)
    sequence = receipt.get("seq")
    if (
        stored.sv != target
        or stored.fingerprint != verified.fingerprint
        or set(receipt) != {"format", "sv", "seq", "bundle_sha256", "table_sha256"}
        or type(receipt.get("format")) is not int
        or receipt["format"] != 1
        or receipt["sv"] != stored.sv
        or receipt["bundle_sha256"] != stored.bundle_sha256
        or receipt["table_sha256"] != stored.table_sha256
        or type(sequence) is not int
        or not stored.sequence <= sequence <= verified.sequence
    ):
        raise ReleaseHeldError("current release proof refused")
    _check_sequence(verified, copied.statement)
    for name, data in stored.contents:
        path = slot / name
        _root_file(path)
        payload_directory = _directory_fd(path.parent)
        try:
            if (
                _copy_at(payload_directory, path.name, MAX_FILE_BYTES, private_mode=_FILE_MODE)
                != data
            ):
                raise ReleaseHeldError("current release payload differs")
        finally:
            os.close(payload_directory)
    _installed_package(slot, stored)


def _stage_expected(verified: _Verified, snapshot: ExportSnapshot) -> dict[str, bytes]:
    expected = dict(verified.contents)
    expected.update(
        {
            name.removeprefix("src/"): data
            for name, data in verified.contents
            if name.startswith("src/trader_safebox/")
        }
    )
    expected.update(
        {
            "release.tar": snapshot.archive,
            "MANIFEST.toml": snapshot.manifest,
            "statement.json": snapshot.statement,
            "statement.sig": snapshot.signature,
            "approval_pub.pem": snapshot.public_key_pem,
            "approval.sha256": snapshot.fingerprint,
            "root.trust.json": _receipt(verified),
        }
    )
    return expected


def _stage_rows(
    directory: int,
    prefix: str,
    expected: dict[str, bytes],
    rows: list[list[object]],
    budget: list[int],
) -> None:
    with os.scandir(directory) as entries:
        names = sorted(entry.name for entry in entries)
    parents = {
        name[:offset] for name in expected for offset, char in enumerate(name) if char == "/"
    }
    for name in names:
        relative = f"{prefix}/{name}" if prefix else name
        if (
            name in {".", ".."}
            or any(char in name for char in ("/", "\\", "\x00"))
            or len(relative) > _PATH_CHARS
        ):
            raise ReleaseHeldError("interrupted staging name refused")
        details = os.stat(name, dir_fd=directory, follow_symlinks=False)
        budget[0] += 1
        if budget[0] > _MAX_STAGE_ENTRIES or details.st_uid != 0:
            raise ReleaseHeldError("interrupted staging custody refused")
        if stat.S_ISDIR(details.st_mode):
            if stat.S_IMODE(details.st_mode) not in {0o711, _ROOT_MODE} or (
                relative not in parents and relative != "venv" and not relative.startswith("venv/")
            ):
                raise ReleaseHeldError("interrupted staging directory refused")
            child = os.open(
                name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
            )
            try:
                if not _same_inode(details, os.fstat(child)):
                    raise ReleaseError(_REFUSED)
                _stage_rows(child, relative, expected, rows, budget)
                os.fsync(child)
            finally:
                os.close(child)
            rows.append(
                [relative, "dir", details.st_dev, details.st_ino, stat.S_IMODE(details.st_mode)]
            )
        elif (
            stat.S_ISLNK(details.st_mode)
            and relative == "venv/lib64"
            and details.st_nlink == 1
            and os.readlink(name, dir_fd=directory) == "lib"
        ):
            rows.append([relative, "link", details.st_dev, details.st_ino, "lib"])
        else:
            _stage_file(directory, name, relative, details, expected, rows, budget)
        _same_entry(directory, name, details)


def _stage_file(
    directory: int,
    name: str,
    relative: str,
    details: os.stat_result,
    expected: dict[str, bytes],
    rows: list[list[object]],
    budget: list[int],
) -> None:
    _regular_copy(details, MAX_ARCHIVE_BYTES, None)
    if (
        details.st_mode & 0o7022
        or not details.st_mode & stat.S_IRUSR
        or (relative not in expected and not relative.startswith("venv/"))
    ):
        raise ReleaseHeldError("interrupted staging file refused")
    data = _copy_at(directory, name, MAX_ARCHIVE_BYTES)
    budget[1] += len(data)
    if budget[1] > _MAX_STAGE_BYTES or (relative in expected and data != expected[relative]):
        raise ReleaseHeldError("interrupted staging bytes differ")
    descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
    try:
        if not _same_inode(details, os.fstat(descriptor)):
            raise ReleaseError(_REFUSED)
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    rows.append(
        [
            relative,
            "file",
            details.st_dev,
            details.st_ino,
            stat.S_IMODE(details.st_mode),
            len(data),
            hashlib.sha256(data).hexdigest(),
        ]
    )


def _prepare_stage(stage: Path, verified: _Verified, snapshot: ExportSnapshot) -> None:
    """Preserve a safe legacy partial tree, never execute/import its partial venv."""
    parent = _protected_fd(INSTALL_ROOT)
    try:
        try:
            details = os.stat(stage.name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            details = None
        if details is not None:
            _quarantine_stage(parent, stage, details, verified, snapshot)
        _same_entry(parent, stage.name, None)
        os.mkdir(stage.name, mode=_ROOT_MODE, dir_fd=parent)
        created = os.open(
            stage.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent
        )
        try:
            os.fchmod(created, _ROOT_MODE)
            os.fsync(created)
        finally:
            os.close(created)
        os.fsync(parent)
    finally:
        os.close(parent)


def _quarantine_stage(
    parent: int, stage: Path, details: os.stat_result, verified: _Verified, snapshot: ExportSnapshot
) -> None:
    _root_directory(stage)
    directory = _protected_fd(stage)
    rows: list[list[object]] = []
    try:
        _stage_rows(directory, "", _stage_expected(verified, snapshot), rows, [0, 0])
        _same_entry(parent, stage.name, details)
        identity = _canonical(
            {
                "format": 1,
                "source": stage.name,
                "sv": verified.sv,
                "seq": verified.sequence,
                "bundle_sha256": verified.bundle_sha256,
                "approval_sha256": verified.fingerprint,
                "source_device": details.st_dev,
                "source_inode": details.st_ino,
                "entries": rows,
                "runtime": "UNQUALIFIED_NOT_REUSED",
            }
        )
        quarantine = f".recovery-{verified.sv}-{secrets.token_hex(16)}"
        os.mkdir(quarantine, mode=_PRIVATE_MODE, dir_fd=parent)
        retained = os.open(
            quarantine, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent
        )
        try:
            os.fchmod(retained, _PRIVATE_MODE)
            record = os.open(
                "identity.json",
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                _LOCK_MODE,
                dir_fd=retained,
            )
            try:
                _write_all(record, identity)
                os.fchmod(record, _PIN_MODE)
                os.fsync(record)
            finally:
                os.close(record)
            os.fsync(retained)
            _same_entry(parent, stage.name, details)
            _same_entry(retained, "stage", None)
            os.rename(stage.name, "stage", src_dir_fd=parent, dst_dir_fd=retained)
            if not _same_inode(details, os.stat("stage", dir_fd=retained, follow_symlinks=False)):
                raise ReleaseError(_REFUSED)
            os.fsync(retained)
            os.fsync(parent)
        finally:
            os.close(retained)
    finally:
        os.close(directory)


def load_verified_release() -> VerifiedRelease:
    """Load/install ONLY a real signed SafeBox export and actual offline runtime.

    No parameters expose alternate roots, supplied verifier, trusted booleans or
    program-release fallbacks. Production IMAGE must provision the root-owned
    roots and its offline wheel mirror. The actual post-confirmed-start export
    publisher/monotonic sbox.db reservation is a separate required producer.
    """
    _root()
    try:
        _private_directory(TRUST_ROOT)
        _root_directory(INSTALL_ROOT)
        lock = os.open(
            TRUST_ROOT / "release.lock",
            os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC,
            _LOCK_MODE,
        )
    except OSError:
        raise ReleaseHeldError(_HELD) from None
    try:
        details = os.fstat(lock)
        if (
            not stat.S_ISREG(details.st_mode)
            or details.st_uid != 0
            or details.st_nlink != 1
            or stat.S_IMODE(details.st_mode) != _LOCK_MODE
        ):
            raise ReleaseError(_REFUSED)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ReleaseError("SAFEBOX release installer busy") from None
        snapshot = read_export()
        verified = verify_snapshot(snapshot)
        _pin_and_sequence(verified)
        target = INSTALL_ROOT / verified.sv
        try:
            target.lstat()
        except FileNotFoundError:
            stage = INSTALL_ROOT / f".staging-{verified.sv}"
            _prepare_stage(stage, verified, snapshot)
            _write_contents(stage, verified, snapshot)
            _build_runtime(stage, verified)
            _new_file(stage / "root.trust.json", _receipt(verified))
            _freeze_tree(stage)
            parent = _protected_fd(INSTALL_ROOT)
            try:
                _same_entry(parent, target.name, None)
                os.rename(stage.name, target.name, src_dir_fd=parent, dst_dir_fd=parent)
            finally:
                os.close(parent)
            _sync_directory(INSTALL_ROOT)
        _installed(target, verified, refresh=True)
        _activate(verified)
        return VerifiedRelease(
            target, verified.sv, verified.sequence, verified.bundle_sha256, verified.table_sha256
        )
    except OSError:
        raise ReleaseError(_REFUSED) from None
    finally:
        os.close(lock)
