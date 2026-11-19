#!/usr/local/bin/python3 -I
"""L10 artifact transactions; activation and native broker composition remain HELD.

The deployed caller must be installed/bound by ROOT. Python ports below are
composition seams, not authentication proofs: synthetic unit observations never
establish a native UID, selfcheck, LIVE posture or runtime readiness. This module
accepts no key, provider, shell, source-path or arbitrary command argument.
"""

from __future__ import annotations

import ctypes
import errno
import fcntl
import io
import json
import os
import re
import secrets
import select
import socket
import stat
import struct
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, fields
from pathlib import Path
from types import MethodType
from typing import TYPE_CHECKING, BinaryIO, Final, Protocol

from deploy.router import release_manifest as rm

if TYPE_CHECKING:
    from collections.abc import Iterator

DEPLOY_UID: Final = 1003
CORE_UID: Final = 1001
RELEASE_GROUP: Final = 1004
RELEASES: Final = Path("/data/releases")
BOOTSTRAP: Final = "/etc/trader/bootstrap.toml"
PYTHON: Final = "/usr/local/bin/python3"
PROCESS_SECONDS: Final = 120
INPUT_SECONDS: Final = 120
MAX_COMMAND: Final = 20_000
PAIR: Final = 2
TRIPLE: Final = 3
MAX_EXIT: Final = 255
LOCK_MODE: Final = 0o600
MAX_RECORDS: Final = rm.MAX_MEMBERS
_RECEIPT: Final = "receipt.json"
_STAGE: Final = re.compile(r"stage-[0-9a-f]{32}")
_HASH: Final = re.compile(r"[0-9a-f]{64}")
_ENV: Final = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8"}
_PREFIX_PROBE: Final = (
    "import pathlib,sys; "
    "raise SystemExit(0 if pathlib.Path(sys.prefix).resolve()=="
    "pathlib.Path(sys.argv[1]).resolve() else 78)"
)


class ReleaseError(ValueError):
    """Closed error codes; never foreign output, argv, file content or paths."""


def _hash(value: object) -> str:
    if type(value) is not str or _HASH.fullmatch(value) is None:
        raise ReleaseError("DIGEST_REFUSED")
    return value


def _version(value: object) -> str:
    return rm.flat_name(rm.release_version(value))


def command(text: object) -> tuple[str, ...]:
    """Exact SSH original-command grammar, without shlex or a shell."""
    if type(text) is not str or len(text) > MAX_COMMAND:
        raise ReleaseError("COMMAND_REFUSED")
    words = tuple(text.split(" "))
    if any(not word for word in words) or any(c in text for c in "\r\n\t\x00\\'\";|&$`<>"):
        raise ReleaseError("COMMAND_REFUSED")
    if words in (
        ("status",),
        ("list",),
        ("install",),
        ("rollback",),
        ("logs",),
        ("backup",),
        ("pair",),
    ):
        return words
    if words[0] == "have" and 1 < len(words) <= rm.MAX_MEMBERS + 1:
        for word in words[1:]:
            _hash(word)
        return words
    if len(words) == PAIR and words[0] == "activate":
        _version(words[1])
        return words
    if (
        len(words) == TRIPLE
        and words[:2] == ("prune", "--keep")
        and re.fullmatch(r"[1-9][0-9]{0,2}", words[2])
        and int(words[2]) <= MAX_RECORDS
    ):
        return words
    raise ReleaseError("COMMAND_REFUSED")


def read_bundle(stream: BinaryIO) -> bytes:
    """Bound bytes and native descriptor waiting; BytesIO is the explicit unit input."""
    if type(stream) is io.BytesIO:
        data = stream.read(rm.MAX_BUNDLE + 1)
        if len(data) > rm.MAX_BUNDLE:
            raise ReleaseError("INPUT_LIMIT")
        return data
    descriptor = stream.fileno()
    expired = threading.Event()
    timer = threading.Timer(INPUT_SECONDS, expired.set)
    timer.daemon = True
    timer.start()
    parts: list[bytes] = []
    count = 0
    try:
        while not expired.is_set():
            if not select.select([descriptor], [], [], 1)[0]:
                continue
            chunk = os.read(descriptor, min(64 * 1024, rm.MAX_BUNDLE - count + 1))
            if not chunk:
                return b"".join(parts)
            count += len(chunk)
            if count > rm.MAX_BUNDLE:
                raise ReleaseError("INPUT_LIMIT")
            parts.append(chunk)
        raise ReleaseError("INPUT_TIMEOUT")
    finally:
        timer.cancel()


def _native_bool(value: object) -> bool:
    if type(value) is not bool:
        raise ReleaseError("FACT_TYPES_REFUSED")
    return value


def _schemas(value: object) -> tuple[tuple[str, int], ...]:
    if type(value) is not tuple or len(value) != len(rm.SCHEMAS):
        raise ReleaseError("SCHEMA_FACTS_REQUIRED")
    result: list[tuple[str, int]] = []
    for row in value:
        if type(row) is not tuple or len(row) != PAIR or type(row[0]) is not str:
            raise ReleaseError("SCHEMA_FACTS_REQUIRED")
        result.append((row[0], rm.integer(row[1], 0, rm.MAX_SCHEMA)))
    if {row[0] for row in result} != rm.SCHEMAS:
        raise ReleaseError("SCHEMA_FACTS_REQUIRED")
    return tuple(result)


@dataclass(frozen=True, slots=True)
class PlatformFacts:
    observer_uid: int
    bundle_sha256: str
    image: str
    target: rm.Target
    schemas: tuple[tuple[str, int], ...]
    live_authorized: bool
    python_sha256: str

    def __post_init__(self) -> None:
        if type(self.observer_uid) is not int or self.observer_uid != 0:
            raise ReleaseError("FACT_OWNER_REFUSED")
        _hash(self.bundle_sha256)
        _hash(self.python_sha256)
        rm.image_version(self.image)
        if type(self.target) is not rm.Target:
            raise ReleaseError("FACT_TARGET_REFUSED")
        rm.Target(self.target.python, self.target.platform)
        _native_bool(self.live_authorized)
        _schemas(self.schemas)


@dataclass(frozen=True, slots=True)
class CheckObservation:
    observer_uid: int
    uid: int
    bundle_sha256: str
    argv_sha256: str
    executable_sha256: str
    state: str
    exit_code: int

    def __post_init__(self) -> None:
        if type(self.observer_uid) is not int or self.observer_uid != 0:
            raise ReleaseError("CHECK_OWNER_REFUSED")
        if type(self.uid) is not int or self.uid != CORE_UID:
            raise ReleaseError("CHECK_UID_REFUSED")
        for value in (self.bundle_sha256, self.argv_sha256, self.executable_sha256):
            _hash(value)
        if type(self.state) is not str or self.state not in {"PASS", "REFUSED", "UNKNOWN"}:
            raise ReleaseError("CHECK_STATE_REFUSED")
        if type(self.exit_code) is not int or not 0 <= self.exit_code <= MAX_EXIT:
            raise ReleaseError("CHECK_EXIT_REFUSED")


@dataclass(frozen=True, slots=True)
class CommandResult:
    exit_code: int

    def __post_init__(self) -> None:
        if type(self.exit_code) is not int or not 0 <= self.exit_code <= MAX_EXIT:
            raise ReleaseError("COMMAND_RESULT_REFUSED")


class Commands(Protocol):
    def run(self, argv: tuple[str, ...], directory: Path) -> object: ...


class FactPort(Protocol):
    def observe(self, bundle_sha256: str) -> object: ...


class BrokerPort(Protocol):
    def selfcheck(self, argv: tuple[str, ...], bundle_sha256: str) -> object: ...


class NativeCommands:
    """Fixed receiver-created argv only; no captured foreign output or key FD."""

    @staticmethod
    def run(argv: tuple[str, ...], directory: Path) -> object:
        result = subprocess.run(  # noqa: S603 -- Only receiver-created fixed offline argv.
            argv,
            cwd=directory,
            env=_ENV.copy(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            timeout=PROCESS_SECONDS,
            check=False,
            umask=0o022,  # Child build: nonsecret code is readable, never writable by peers.
        )
        return CommandResult(result.returncode)


def argv_hash(argv: tuple[str, ...]) -> str:
    return rm.digest(json.dumps(argv, separators=(",", ":")).encode("utf-8"))


def _identity(info: os.stat_result) -> tuple[int, int]:
    return info.st_dev, info.st_ino


class Directory:
    """Owned no-follow directory descriptor; callers supply an approved root."""

    def __init__(
        self, path: Path, owner: int, group: int, *, descriptor: int | None = None
    ) -> None:
        self.path, self.owner, self.group = path, owner, group
        self.fd = (
            os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            if descriptor is None
            else descriptor
        )
        try:
            self.identity = _identity(os.fstat(self.fd))
            self.check()
        except BaseException:
            os.close(self.fd)
            raise

    def check(self) -> None:
        held = os.fstat(self.fd)
        current = self.path.lstat()
        if (
            _identity(held) != self.identity
            or _identity(current) != self.identity
            or not stat.S_ISDIR(current.st_mode)
            or held.st_uid != self.owner
            or held.st_gid != self.group
            or held.st_mode & 0o022
        ):
            raise ReleaseError("DIRECTORY_REFUSED")

    def close(self) -> None:
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1

    def child(self, name: str, *, group: int | None = None) -> Directory:
        rm.flat_name(name)
        self.check()
        descriptor = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=self.fd)
        return Directory(
            self.path / name,
            self.owner,
            self.group if group is None else group,
            descriptor=descriptor,
        )

    def create(self, name: str) -> Directory:
        rm.flat_name(name)
        self.check()
        os.mkdir(name, 0o750, dir_fd=self.fd)
        created = os.stat(name, dir_fd=self.fd, follow_symlinks=False)
        try:
            os.chown(name, self.owner, self.group, dir_fd=self.fd, follow_symlinks=False)
            return self.child(name)
        except BaseException:
            self.check()
            current = os.stat(name, dir_fd=self.fd, follow_symlinks=False)
            if not stat.S_ISDIR(current.st_mode) or _identity(current) != _identity(created):
                raise ReleaseError("CLEANUP_IDENTITY_REFUSED") from None
            # Only the directory just created here; rmdir refuses any added contents.
            os.rmdir(name, dir_fd=self.fd)
            os.fsync(self.fd)
            raise

    def write(self, name: str, data: bytes, *, mode: int = 0o640) -> None:
        rm.flat_name(name)
        self.check()
        descriptor = os.open(
            name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode, dir_fd=self.fd
        )
        try:
            os.fchown(descriptor, self.owner, self.group)
            with os.fdopen(descriptor, "wb", closefd=False) as stream:
                stream.write(data)
                stream.flush()
                os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def read(self, name: str, maximum: int) -> bytes:
        rm.flat_name(name)
        self.check()
        descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd)
        try:
            before = os.fstat(descriptor)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != self.owner
                or before.st_nlink != 1
                or before.st_mode & 0o022
                or before.st_size > maximum
            ):
                raise ReleaseError("FILE_REFUSED")
            with os.fdopen(descriptor, "rb", closefd=False) as stream:
                result = stream.read(maximum + 1)
            after = os.fstat(descriptor)

            def stamp(info: os.stat_result) -> tuple[int, ...]:
                return (
                    info.st_dev,
                    info.st_ino,
                    info.st_mode,
                    info.st_uid,
                    info.st_gid,
                    info.st_nlink,
                    info.st_size,
                    info.st_mtime_ns,
                    info.st_ctime_ns,
                )

            if len(result) > maximum or stamp(before) != stamp(after):
                raise ReleaseError("FILE_CHANGED")
            return result
        finally:
            os.close(descriptor)

    def names(self, maximum: int = MAX_RECORDS) -> list[str]:
        self.check()
        result: list[str] = []
        with os.scandir(self.fd) as entries:
            for entry in entries:
                if len(result) >= maximum:
                    raise ReleaseError("RECORD_LIMIT")
                result.append(entry.name)
        return sorted(result)

    @contextmanager
    def lock(self) -> Iterator[None]:
        self.check()
        descriptor = os.open(
            ".transaction",
            os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
            0o600,
            dir_fd=self.fd,
        )
        try:
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != self.owner or info.st_nlink != 1:
                raise ReleaseError("LOCK_REFUSED")
            if stat.S_IMODE(info.st_mode) != LOCK_MODE:
                raise ReleaseError("LOCK_REFUSED")
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ReleaseError("BUSY") from None
            yield
        finally:
            os.close(descriptor)


def _remove(directory: Directory, name: str, identity: tuple[int, int]) -> None:
    directory.check()
    info = os.stat(name, dir_fd=directory.fd, follow_symlinks=False)
    child = directory.child(name, group=info.st_gid)
    try:
        if child.identity != identity:
            raise ReleaseError("CLEANUP_IDENTITY_REFUSED")
        for entry in child.names(rm.MAX_WHEEL_FILES):
            info = os.stat(entry, dir_fd=child.fd, follow_symlinks=False)
            if info.st_uid != directory.owner:
                raise ReleaseError("CLEANUP_OWNER_REFUSED")
            if stat.S_ISDIR(info.st_mode):
                _remove(child, entry, _identity(info))
            else:
                os.unlink(entry, dir_fd=child.fd)
    finally:
        child.close()
    if _identity(os.stat(name, dir_fd=directory.fd, follow_symlinks=False)) != identity:
        raise ReleaseError("CLEANUP_IDENTITY_REFUSED")
    os.rmdir(name, dir_fd=directory.fd)
    os.fsync(directory.fd)


def _rename_new(directory: Directory, old: str, new: str) -> None:
    """Linux atomic no-replace, never a check-then-overwrite rename fallback."""
    directory.check()
    rm.flat_name(old)
    _version(new)
    try:
        rename = ctypes.CDLL(None, use_errno=True).renameat2
    except AttributeError:
        raise ReleaseError("ATOMIC_PUBLISH_UNAVAILABLE") from None
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    if rename(directory.fd, old.encode("ascii"), directory.fd, new.encode("ascii"), 1) != 0:
        code = "VERSION_COLLISION" if ctypes.get_errno() == errno.EEXIST else "PUBLISH_REFUSED"
        raise ReleaseError(code)
    os.fsync(directory.fd)


def _record(candidate: Directory) -> dict[str, object]:
    row = rm.json_object(candidate.read(_RECEIPT, rm.MAX_MANIFEST), rm.MAX_MANIFEST)
    if set(row) != {"v", "state", "version", "bundle_sha256", "manifest_sha256", "reason"}:
        raise ReleaseError("RECEIPT_REFUSED")
    if (
        type(row["v"]) is not int
        or row["v"] != 1
        or type(row["state"]) is not str
        or row["state"] not in {"STAGED", "INSTALLED"}
    ):
        raise ReleaseError("RECEIPT_REFUSED")
    _version(row["version"])
    _hash(row["bundle_sha256"])
    _hash(row["manifest_sha256"])
    if (
        type(row["reason"]) is not str
        or row["reason"]
        not in {"FACTS_UNKNOWN", "BROKER_UNKNOWN", "LIVE_HELD", "CHECK_REFUSED", "VERIFIED"}
        or (row["state"] == "INSTALLED") != (row["reason"] == "VERIFIED")
    ):
        raise ReleaseError("RECEIPT_REFUSED")
    if rm.digest(candidate.read(rm.MANIFEST_NAME, rm.MAX_MANIFEST)) != row["manifest_sha256"]:
        raise ReleaseError("RECEIPT_MANIFEST_CHANGED")
    manifest = rm.parse_manifest(candidate.read(rm.MANIFEST_NAME, rm.MAX_MANIFEST))
    if manifest.spec.version != row["version"]:
        raise ReleaseError("RECEIPT_VERSION_REFUSED")
    return row


def _receipt(candidate: Directory, row: dict[str, object], *, initial: bool = False) -> None:
    content = (json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
    if initial:
        candidate.write(_RECEIPT, content)
    else:
        candidate.read(_RECEIPT, rm.MAX_MANIFEST)
        candidate.write("receipt.pending", content)
        candidate.check()
        os.replace("receipt.pending", _RECEIPT, src_dir_fd=candidate.fd, dst_dir_fd=candidate.fd)
    os.fsync(candidate.fd)


def _records(
    root: Directory, *, incomplete: list[str] | None = None
) -> Iterator[tuple[str, dict[str, object]]]:
    for name in root.names():
        staging = _STAGE.fullmatch(name) is not None
        if not staging:
            try:
                _version(name)
            except rm.BundleError:
                continue
        group = root.group
        if staging:
            info = os.stat(name, dir_fd=root.fd, follow_symlinks=False)
            if info.st_gid in {root.group, os.getegid()}:
                group = info.st_gid
        candidate = root.child(name, group=group)
        try:
            if staging and not candidate.names():
                candidate.check()
                if incomplete is not None:
                    incomplete.append(name)
                continue
            if candidate.group != root.group:
                raise ReleaseError("DIRECTORY_REFUSED")
            yield name, _record(candidate)
        finally:
            candidate.close()


def _result(row: dict[str, object]) -> dict[str, object]:
    return {**row, "runtime": "UNKNOWN", "active": "UNKNOWN"}


def _binary_hash(candidate: Directory) -> str:
    """Anchor both generated venv directories; permit their real non-writable groups."""
    current = candidate
    opened: list[Directory] = []
    try:
        for part in ("venv", "bin"):
            info = os.stat(part, dir_fd=current.fd, follow_symlinks=False)
            child = current.child(part, group=info.st_gid)
            opened.append(child)
            current = child
        return rm.digest(current.read("python", rm.MAX_MEMBER))
    finally:
        for child in reversed(opened):
            child.close()


@dataclass(slots=True)
class Receiver:
    root: Directory
    commands: Commands
    facts: FactPort | None
    broker: BrokerPort | None

    def _run(self, argv: tuple[str, ...], candidate: Directory) -> None:
        try:
            result = self.commands.run(argv, candidate.path)
        except Exception:  # noqa: BLE001 -- Closed port refusal never exposes foreign data.
            raise ReleaseError("COMMAND_PORT_REFUSED") from None
        if type(result) is not CommandResult or CommandResult(result.exit_code).exit_code != 0:
            raise ReleaseError("COMMAND_FAILED")
        self.root.check()
        candidate.check()

    def _facts(self, bundle_hash: str) -> PlatformFacts | None:  # noqa: C901, PLR0912 -- Finite original source and owned resource lifecycle.
        if self.facts is None:
            return None
        fact_port = self.facts
        native = type(fact_port) is _NATIVE_TYPE_ORIGINALS[0][1]
        if native:
            if _NATIVE_INSTANCE[0].__code__ is not _NATIVE_INSTANCE[1]:
                raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
            _NATIVE_INSTANCE[0](fact_port, self.root)
        try:
            observed = fact_port.observe(bundle_hash)
        except Exception:  # noqa: BLE001 -- Closed port refusal never exposes foreign data.
            raise ReleaseError("FACT_PORT_REFUSED") from None
        if native:
            if self.facts is not fact_port:
                raise ReleaseError("NATIVE_PORT_BINDING_REFUSED")
            if _NATIVE_INSTANCE[0].__code__ is not _NATIVE_INSTANCE[1]:
                raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
            _NATIVE_INSTANCE[0](fact_port, self.root)
        if type(observed) is NativeFactsUnavailable:
            if _NATIVE_GUARD[0].__code__ is not _NATIVE_GUARD[1]:
                raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
            _NATIVE_GUARD[0]()
            if type(self.facts) is not NativeReleasePorts:
                raise ReleaseError("FACT_TYPES_REFUSED")
            checked = NativeFactsUnavailable(observed.bundle_sha256, observed.reason)
            if checked.bundle_sha256 != bundle_hash or checked.reason != self.facts.last_reason:
                raise ReleaseError("FACT_BINDING_REFUSED")
            return None
        if type(observed) is not PlatformFacts:
            raise ReleaseError("FACT_TYPES_REFUSED")
        actual = PlatformFacts(
            **{field.name: getattr(observed, field.name) for field in fields(observed)}
        )
        if actual.bundle_sha256 != bundle_hash:
            raise ReleaseError("FACT_BINDING_REFUSED")
        return actual

    def _find(
        self, manifest: rm.Manifest, bundle_hash: str
    ) -> tuple[str, dict[str, object]] | None:
        found = None
        for name, row in _records(self.root):
            if row["version"] == manifest.spec.version:
                if row["bundle_sha256"] != bundle_hash or found is not None:
                    raise ReleaseError("VERSION_COLLISION")
                found = name, row
        return found

    def _stage(
        self, data: bytes, manifest: rm.Manifest, bundle_hash: str
    ) -> tuple[str, dict[str, object]]:
        name = "stage-" + secrets.token_hex(16)
        candidate = self.root.create(name)
        try:
            # Reuse the accepted parser after validate_bundle; no second tar validator/extraction.
            files, _ = rm._tar_files(data)  # noqa: SLF001 -- Reuse shipped validated USTAR parser.
            candidate.write("bundle.tar", data)
            candidate.write(rm.MANIFEST_NAME, files[rm.MANIFEST_NAME])
            packages = candidate.create("packages")
            try:
                for filename, content in files.items():
                    packages.write(filename, content)
                os.fsync(packages.fd)
            finally:
                packages.close()
            row: dict[str, object] = {
                "v": 1,
                "state": "STAGED",
                "version": manifest.spec.version,
                "bundle_sha256": bundle_hash,
                "manifest_sha256": rm.digest(files[rm.MANIFEST_NAME]),
                "reason": "FACTS_UNKNOWN",
            }
            _receipt(candidate, row, initial=True)
            os.fsync(self.root.fd)
        except BaseException:
            identity = candidate.identity
            candidate.close()
            _remove(self.root, name, identity)
            raise
        else:
            return name, row
        finally:
            if candidate.fd >= 0:
                candidate.close()
                candidate.fd = -1

    @staticmethod
    def _verify(candidate: Directory, manifest: rm.Manifest, bundle_hash: str) -> None:
        if rm.digest(candidate.read("bundle.tar", rm.MAX_BUNDLE)) != bundle_hash:
            raise ReleaseError("STAGED_BUNDLE_CHANGED")
        packages = candidate.child("packages")
        try:
            artifacts = (manifest.lock, manifest.project, *manifest.wheels)
            expected = {rm.MANIFEST_NAME, *(item.name for item in artifacts)}
            if set(packages.names()) != expected:
                raise ReleaseError("STAGED_MEMBERS_CHANGED")
            if packages.read(rm.MANIFEST_NAME, rm.MAX_MANIFEST) != candidate.read(
                rm.MANIFEST_NAME, rm.MAX_MANIFEST
            ):
                raise ReleaseError("STAGED_MANIFEST_CHANGED")
            for artifact in artifacts:
                content = packages.read(artifact.name, artifact.size)
                if len(content) != artifact.size or rm.digest(content) != artifact.sha256:
                    raise ReleaseError("STAGED_ARTIFACT_CHANGED")
        finally:
            packages.close()

    def _build(self, candidate: Directory, manifest: rm.Manifest, facts: PlatformFacts) -> None:
        python = candidate.path / "venv/bin/python"
        if "venv" in candidate.names():
            info = os.stat("venv", dir_fd=candidate.fd, follow_symlinks=False)
            _remove(candidate, "venv", _identity(info))
        if "install.requirements" in candidate.names():
            candidate.read("install.requirements", rm.MAX_LOCK + 1024)
            os.unlink("install.requirements", dir_fd=candidate.fd)
        self._run((PYTHON, "-I", "-m", "venv", "--copies", str(candidate.path / "venv")), candidate)
        if _binary_hash(candidate) != facts.python_sha256:
            raise ReleaseError("CANDIDATE_INTERPRETER_REFUSED")
        packages = candidate.child("packages")
        try:
            lock = packages.read(rm.LOCK_NAME, rm.MAX_LOCK)
        finally:
            packages.close()
        line = (
            manifest.spec.project_name
            + "=="
            + manifest.spec.version
            + " --hash=sha256:"
            + manifest.project.sha256
            + "\n"
        ).encode("ascii")
        candidate.write(
            "install.requirements", lock + (b"" if lock.endswith(b"\n") else b"\n") + line
        )
        self._run(
            (
                str(python),
                "-I",
                "-m",
                "pip",
                "--isolated",
                "--disable-pip-version-check",
                "install",
                "--no-index",
                "--only-binary=:all:",
                "--require-hashes",
                "--no-deps",
                "--no-cache-dir",
                "--find-links",
                str(candidate.path / "packages"),
                "-r",
                str(candidate.path / "install.requirements"),
            ),
            candidate,
        )
        if _binary_hash(candidate) != facts.python_sha256:
            raise ReleaseError("CANDIDATE_INTERPRETER_CHANGED")
        self._run(
            (
                str(python),
                "-I",
                "-m",
                "compileall",
                "-q",
                str(candidate.path / "venv/lib/python3.14/site-packages"),
            ),
            candidate,
        )

    def _check(self, candidate: Directory, bundle_hash: str, facts: PlatformFacts) -> bool:
        if self.broker is None:
            return False
        argv = (
            str(candidate.path / "venv/bin/python"),
            "-I",
            "-B",
            "-m",
            "trader.sys.service.selfcheck",
            "--bootstrap",
            BOOTSTRAP,
        )
        try:
            observed = self.broker.selfcheck(argv, bundle_hash)
        except Exception:  # noqa: BLE001 -- Closed port refusal never exposes foreign data.
            raise ReleaseError("CHECK_PORT_REFUSED") from None
        if type(observed) is not CheckObservation:
            raise ReleaseError("CHECK_TYPES_REFUSED")
        check = CheckObservation(
            **{field.name: getattr(observed, field.name) for field in fields(observed)}
        )
        if (check.bundle_sha256, check.argv_sha256, check.executable_sha256) != (
            bundle_hash,
            argv_hash(argv),
            facts.python_sha256,
        ):
            raise ReleaseError("CHECK_BINDING_REFUSED")
        return check.state == "PASS" and check.exit_code == 0

    def _complete(
        self, name: str, row: dict[str, object], manifest: rm.Manifest, facts: PlatformFacts
    ) -> dict[str, object]:
        candidate = self.root.child(name)
        identity = candidate.identity
        published = False
        retain = False
        try:
            bundle_hash = _hash(row["bundle_sha256"])
            self._verify(candidate, manifest, bundle_hash)
            self._build(candidate, manifest, facts)
            if not self._check(candidate, bundle_hash, facts):
                row = {**row, "reason": "CHECK_REFUSED"}
                _receipt(candidate, row)
                retain = True
                return _result(row)
            self._verify(candidate, manifest, bundle_hash)
            if _binary_hash(candidate) != facts.python_sha256:
                raise ReleaseError("CANDIDATE_INTERPRETER_CHANGED")
            self.root.check()
            candidate.close()
            candidate.fd = -1
            _rename_new(self.root, name, manifest.spec.version)
            name = manifest.spec.version
            candidate = self.root.child(name)
            if candidate.identity != identity:
                raise ReleaseError("PUBLISH_IDENTITY_REFUSED")
            self._run(
                (
                    str(candidate.path / "venv/bin/python"),
                    "-I",
                    "-c",
                    _PREFIX_PROBE,
                    str(candidate.path / "venv"),
                ),
                candidate,
            )
            self._verify(candidate, manifest, bundle_hash)
            if _binary_hash(candidate) != facts.python_sha256:
                raise ReleaseError("CANDIDATE_INTERPRETER_CHANGED")
            row = {**row, "state": "INSTALLED", "reason": "VERIFIED"}
            _receipt(candidate, row)
            # Only the verified published version becomes traversable. Records remain
            # 0640 and packages remain 0750; peers cannot list the version directory.
            candidate.check()
            os.fchmod(candidate.fd, 0o751)
            os.fsync(candidate.fd)
            candidate.check()
            published = True
            return _result(row)
        finally:
            if candidate.fd >= 0:
                candidate.close()
            if not published and not retain:
                _remove(self.root, name, identity)

    def install(self, data: bytes) -> dict[str, object]:
        manifest = rm.validate_bundle(data)
        bundle_hash = rm.digest(data)
        with self.root.lock():
            found = self._find(manifest, bundle_hash)
            name, row = self._stage(data, manifest, bundle_hash) if found is None else found
            if row["state"] == "INSTALLED":
                return {**_result(row), "state": "HOLD", "reason": "ALREADY_INSTALLED"}
            facts = self._facts(bundle_hash)
            if facts is None:
                return _result(row)
            rm.check_compatibility(manifest, facts.image, facts.target, dict(facts.schemas))
            if facts.live_authorized or self.broker is None:
                row = {**row, "reason": "LIVE_HELD" if facts.live_authorized else "BROKER_UNKNOWN"}
                candidate = self.root.child(name)
                try:
                    _receipt(candidate, row)
                finally:
                    candidate.close()
                return _result(row)
            return self._complete(name, row, manifest, facts)

    def listing(self) -> dict[str, object]:
        with self.root.lock():
            incomplete: list[str] = []
            records = [_result(row) for _, row in _records(self.root, incomplete=incomplete)]
            return {
                "releases": records,
                "active": "UNKNOWN",
                "runtime": "UNKNOWN",
                "incomplete_staging": [
                    {"name": name, "state": "HOLD", "reason": "EMPTY_UNRECEIPTED"}
                    for name in incomplete
                ],
            }

    def have(self, hashes: tuple[str, ...]) -> dict[str, object]:
        wanted = {_hash(value): False for value in hashes}
        remaining = rm.MAX_BUNDLE
        with self.root.lock():
            for name, _ in _records(self.root):
                candidate = self.root.child(name)
                try:
                    manifest = rm.parse_manifest(candidate.read(rm.MANIFEST_NAME, rm.MAX_MANIFEST))
                    packages = candidate.child("packages")
                    try:
                        for item in (manifest.lock, manifest.project, *manifest.wheels):
                            if item.sha256 in wanted and wanted[item.sha256] is False:
                                if item.size > remaining:
                                    raise ReleaseError("QUERY_LIMIT")
                                content = packages.read(item.name, item.size)
                                remaining -= len(content)
                                wanted[item.sha256] = (
                                    len(content) == item.size and rm.digest(content) == item.sha256
                                )
                    finally:
                        packages.close()
                finally:
                    candidate.close()
        return {"have": wanted, "scope": "ARTIFACT_BYTES_ONLY"}


def native_root() -> Directory:
    if sys.platform != "linux" or os.geteuid() != DEPLOY_UID or RELEASE_GROUP not in os.getgroups():
        raise ReleaseError("NATIVE_DEPLOY_BINDING_REQUIRED")
    for path in (*reversed(RELEASES.parents), RELEASES):
        info = path.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid not in {0, DEPLOY_UID}
            or info.st_mode & 0o022
        ):
            raise ReleaseError("NATIVE_RELEASE_ROOT_REFUSED")
    return Directory(RELEASES, DEPLOY_UID, RELEASE_GROUP)


def main() -> int:
    root = None
    try:
        words = command(os.environ.get("SSH_ORIGINAL_COMMAND", ""))
        root = native_root()
        # The original Root channel supplies only observed metadata; absent schemas stay HOLD.
        if _NATIVE_GUARD[0].__code__ is not _NATIVE_GUARD[1]:
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
        _NATIVE_GUARD[0]()
        ports = None
        # Only the receiver verbs build the native ports; a HOLD verb consumes no port.
        if words == ("install",) or words[0] in {"status", "list", "have"}:
            ports = NativeReleasePorts(root)
            receiver = Receiver(root, NativeCommands(), ports, ports)
            if words == ("install",):
                result = receiver.install(read_bundle(sys.stdin.buffer))
            elif words[0] in {"status", "list"}:
                result = receiver.listing()
            else:
                result = receiver.have(words[1:])
        else:
            result = {"state": "HOLD", "reason": "NATIVE_RUNTIME_VERB_UNAVAILABLE"}
        if ports is not None and ports.last_reason is not None:
            result = {**result, "native_reason": ports.last_reason}
        output = json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n"
        if len(output.encode("utf-8")) > rm.MAX_MANIFEST:
            raise ReleaseError("RESULT_LIMIT")
        sys.stdout.write(output)
        return 78 if result.get("state") in {"STAGED", "HOLD"} else 0
    except (OSError, ValueError, subprocess.SubprocessError):
        sys.stdout.write('{"state":"REFUSED","reason":"RELEASE_COMMAND_REFUSED"}\n')
        return 78
    finally:
        if root is not None:
            root.close()


_NATIVE_SUPCTL_GID: Final = 1005
_NATIVE_SOCKET_MODE: Final = 0o660
_NATIVE_REQUEST_MAX: Final = 1024
_NATIVE_CONTROL: Final = Path("/run/trader-vps/control.sock")
_NATIVE_REPLY_MAX: Final = 65536
_NATIVE_RESPONSE_KEYS: Final = frozenset(
    {
        "format",
        "request_id",
        "operation",
        "candidate",
        "bundle_sha256",
        "state",
        "reason",
        "observation",
    }
)


def _native_object(payload: bytes) -> dict[str, object]:
    def pairs(items: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in items:
            if key in result:
                raise ReleaseError("NATIVE_DUPLICATE_REFUSED")
            result[key] = value
        return result

    value: object = json.loads(payload, object_pairs_hook=pairs)
    if type(value) is not dict:
        raise ReleaseError("NATIVE_REPLY_REFUSED")
    return value


def _native_reply(payload: bytes, key: tuple[str, str, str, str]) -> dict[str, object]:
    value = _native_object(payload)
    if (
        set(value) != _NATIVE_RESPONSE_KEYS
        or value["format"] != "trader.native-release.v1"
        or tuple(value[name] for name in ("request_id", "operation", "candidate", "bundle_sha256"))
        != key
        or type(value["state"]) is not str
        or value["state"] not in {"PENDING", "HOLD", "PASS", "REFUSED"}
        or type(value["reason"]) is not str
        or re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", value["reason"]) is None
    ):
        raise ReleaseError("NATIVE_REPLY_BINDING_REFUSED")
    return value


def _native_endpoint() -> os.stat_result:
    for parent in (*reversed(_NATIVE_CONTROL.parent.parents), _NATIVE_CONTROL.parent):
        info = parent.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != 0
            or info.st_mode & 0o022
            or parent.resolve(strict=True) != parent
        ):
            raise ReleaseError("NATIVE_ROOT_ENDPOINT_REFUSED")
    info = _NATIVE_CONTROL.lstat()
    if (
        not stat.S_ISSOCK(info.st_mode)
        or info.st_uid != 0
        or info.st_gid != _NATIVE_SUPCTL_GID
        or stat.S_IMODE(info.st_mode) != _NATIVE_SOCKET_MODE
    ):
        raise ReleaseError("NATIVE_ROOT_ENDPOINT_REFUSED")
    return info


@dataclass(frozen=True, slots=True)
class NativeFactsUnavailable:
    """Only unavailability, never a partial PlatformFacts or a Root/UID/PASS assertion."""

    bundle_sha256: str
    reason: str

    def __post_init__(self) -> None:
        _hash(self.bundle_sha256)
        if type(self.reason) is not str or self.reason not in {
            "SCHEMA_EXPORTS_UNAVAILABLE",
            "ROOT_OBSERVATION_UNAVAILABLE",
        }:
            raise ReleaseError("NATIVE_UNAVAILABLE_REASON_REFUSED")


class NativeReleasePorts:
    """Closed deploy1003 consumer; physical Root credentials precede every received frame."""

    __slots__ = ("_root", "last_reason")

    @property
    def root(self) -> Directory:
        return self._root

    def __init__(self, root: Directory) -> None:
        if _NATIVE_GUARD[0].__code__ is not _NATIVE_GUARD[1]:
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
        _NATIVE_GUARD[0]()
        if type(root) is not Directory or root.path != RELEASES:
            raise ReleaseError("NATIVE_ROOT_BINDING_REFUSED")
        bound = object.__getattribute__(root, "check")
        if (
            type(bound) is not MethodType
            or bound.__self__ is not root
            or bound.__func__ is not _NATIVE_DIRECTORY_CHECK[0]
        ):
            raise ReleaseError("NATIVE_ROOT_BINDING_REFUSED")
        _NATIVE_DIRECTORY_CHECK[0](root)
        if _NATIVE_GUARD[0].__code__ is not _NATIVE_GUARD[1]:
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
        _NATIVE_GUARD[0]()
        self._root = root
        self.last_reason: str | None = None

    def _candidate(self, bundle_sha256: str) -> str:
        if _NATIVE_INSTANCE[0].__code__ is not _NATIVE_INSTANCE[1]:
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
        _NATIVE_INSTANCE[0](self)
        _hash(bundle_sha256)
        found = [name for name, row in _records(self.root) if row["bundle_sha256"] == bundle_sha256]
        if len(found) != 1:
            raise ReleaseError("NATIVE_CANDIDATE_BINDING_REFUSED")
        return found[0]

    def _frame(self, fields: dict[str, object], timer: int) -> bytes:  # noqa: C901, PLR0912, PLR0915 -- One physical Root peer/EOF/cleanup exchange.
        if _NATIVE_GUARD[0].__code__ is not _NATIVE_GUARD[1]:
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
        _NATIVE_GUARD[0]()
        if _NATIVE_INSTANCE[0].__code__ is not _NATIVE_INSTANCE[1]:
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
        _NATIVE_INSTANCE[0](self)
        before = _native_endpoint()
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        descriptor = -1
        primary: BaseException | None = None
        answer = bytearray()

        def remaining() -> float:
            amount = os.timerfd_gettime_ns(timer)[0] / 1_000_000_000
            if amount <= 0:
                raise ReleaseError("NATIVE_DEADLINE_REFUSED")
            return min(1.0, amount)

        try:
            connection.settimeout(remaining())
            connection.connect(str(_NATIVE_CONTROL))
            pid, uid, _gid = struct.unpack(
                "3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
            )
            if pid <= 0 or uid != 0:
                raise ReleaseError("NATIVE_ROOT_PEER_REFUSED")  # noqa: TRY301 -- Retain this first failure through independent native cleanup.
            descriptor = os.pidfd_open(pid, 0)
            if _native_endpoint() != before or select.select([descriptor], [], [], 0)[0]:
                raise ReleaseError("NATIVE_ROOT_LIFETIME_REFUSED")  # noqa: TRY301 -- Retain this first failure through independent native cleanup.
            if _NATIVE_GUARD[0].__code__ is not _NATIVE_GUARD[1]:
                raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")  # noqa: TRY301 -- Authenticate original dispatch before a foreign body; retain first cause.
            _NATIVE_GUARD[0]()
            wire = json.dumps(fields, sort_keys=True, separators=(",", ":")).encode("ascii") + b"\n"
            if len(wire) > _NATIVE_REQUEST_MAX:
                raise ReleaseError("NATIVE_REQUEST_LIMIT")  # noqa: TRY301 -- Retain this first failure through independent native cleanup.
            connection.settimeout(remaining())
            connection.sendall(wire)
            connection.shutdown(socket.SHUT_WR)
            while len(answer) <= _NATIVE_REPLY_MAX:
                connection.settimeout(remaining())
                part = connection.recv(min(4096, _NATIVE_REPLY_MAX + 1 - len(answer)))
                if not part:
                    break
                answer.extend(part)
            if _NATIVE_GUARD[0].__code__ is not _NATIVE_GUARD[1]:
                raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")  # noqa: TRY301 -- Authenticate original dispatch before a foreign body; retain first cause.
            _NATIVE_GUARD[0]()
            if (
                len(answer) > _NATIVE_REPLY_MAX
                or not answer.endswith(b"\n")
                or answer.count(b"\n") != 1
                or _native_endpoint() != before
                or select.select([descriptor], [], [], 0)[0]
                or struct.unpack(
                    "3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
                )[:2]
                != (pid, 0)
            ):
                raise ReleaseError("NATIVE_ROOT_RESPONSE_REFUSED")  # noqa: TRY301 -- Retain this first failure through independent native cleanup.
        except BaseException as failure:  # noqa: BLE001 -- Preserve first failure through independent cleanup.
            primary = failure
        finally:
            try:
                connection.close()
            except BaseException as failure:  # noqa: BLE001 -- Preserve first failure through independent cleanup.
                if primary is None:
                    primary = failure
            if descriptor >= 0:
                try:
                    os.close(descriptor)
                except BaseException as failure:  # noqa: BLE001 -- Preserve first failure through independent cleanup.
                    if primary is None:
                        primary = failure
        if primary is not None:
            raise primary
        remaining()
        if _NATIVE_GUARD[0].__code__ is not _NATIVE_GUARD[1]:
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
        _NATIVE_GUARD[0]()
        if _NATIVE_INSTANCE[0].__code__ is not _NATIVE_INSTANCE[1]:
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
        _NATIVE_INSTANCE[0](self)
        return bytes(answer)

    def _exchange(self, operation: str, bundle_sha256: str) -> dict[str, object]:  # noqa: PLR0912, PLR0915, C901 -- Finite original source and owned resource lifecycle.
        if _NATIVE_GUARD[0].__code__ is not _NATIVE_GUARD[1]:
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
        _NATIVE_GUARD[0]()
        if _NATIVE_INSTANCE[0].__code__ is not _NATIVE_INSTANCE[1]:
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
        _NATIVE_INSTANCE[0](self)
        if operation not in {"observe", "selfcheck"}:
            raise ReleaseError("NATIVE_OPERATION_REFUSED")
        name = self._candidate(bundle_sha256)
        if _NATIVE_INSTANCE[0].__code__ is not _NATIVE_INSTANCE[1]:
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
        _NATIVE_INSTANCE[0](self)
        key = secrets.token_hex(16), operation, name, bundle_sha256
        fields: dict[str, object] = dict(
            zip(("request_id", "operation", "candidate", "bundle_sha256"), key, strict=True)
        )
        fields["verb"] = "release." + operation
        timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
        result: dict[str, object] | None = None
        primary: BaseException | None = None
        try:
            os.timerfd_settime_ns(timer, initial=PROCESS_SECONDS * 1_000_000_000)
            while True:
                payload = self._frame(fields, timer)
                if _NATIVE_INSTANCE[0].__code__ is not _NATIVE_INSTANCE[1]:
                    raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")  # noqa: TRY301 -- Preserve the primary through independent owned cleanup.
                _NATIVE_INSTANCE[0](self)
                if _NATIVE_GUARD[0].__code__ is not _NATIVE_GUARD[1]:
                    raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")  # noqa: TRY301 -- Authenticate original dispatch before a foreign body; retain first cause.
                _NATIVE_GUARD[0]()
                result = _native_reply(payload, key)
                if os.timerfd_gettime_ns(timer)[0] <= 0:
                    raise ReleaseError("NATIVE_DEADLINE_REFUSED")  # noqa: TRY301 -- Retain this first failure through independent native cleanup.
                self.root.check()
                if _NATIVE_INSTANCE[0].__code__ is not _NATIVE_INSTANCE[1]:
                    raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")  # noqa: TRY301 -- Authenticate after the actual root callback before slot writes.
                _NATIVE_INSTANCE[0](self)
                if result["state"] != "PENDING":
                    self.last_reason = str(result["reason"])
                    break
                fields["verb"] = "release.poll"
                # Kernel expiration interrupts the original ONE budget; no clock wrapper/renewal.
                select.select([timer], [], [], 0.25)
        except BaseException as failure:  # noqa: BLE001 -- Preserve first failure through timer cleanup.
            primary = failure
        finally:
            try:
                os.close(timer)
            except BaseException as failure:  # noqa: BLE001 -- Cleanup cannot replace the first failure.
                if primary is None:
                    primary = failure
        if primary is not None:
            raise primary
        if result is None:
            raise ReleaseError("NATIVE_REPLY_UNAVAILABLE")
        if _NATIVE_INSTANCE[0].__code__ is not _NATIVE_INSTANCE[1]:
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
        _NATIVE_INSTANCE[0](self)
        return result

    def observe(self, bundle_sha256: str) -> object:
        if _NATIVE_GUARD[0].__code__ is not _NATIVE_GUARD[1]:
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
        _NATIVE_GUARD[0]()
        if _NATIVE_INSTANCE[0].__code__ is not _NATIVE_INSTANCE[1]:
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
        _NATIVE_INSTANCE[0](self)
        try:
            result = self._exchange("observe", bundle_sha256)
        except (OSError, ValueError):
            if _NATIVE_INSTANCE[0].__code__ is not _NATIVE_INSTANCE[1]:
                raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED") from None
            _NATIVE_INSTANCE[0](self)
            self.last_reason = "ROOT_OBSERVATION_UNAVAILABLE"
            return NativeFactsUnavailable(bundle_sha256, self.last_reason)
        if _NATIVE_INSTANCE[0].__code__ is not _NATIVE_INSTANCE[1]:
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
        _NATIVE_INSTANCE[0](self)
        observed = result["observation"]
        if (
            result["state"] != "HOLD"
            or result["reason"] != "SCHEMA_EXPORTS_UNAVAILABLE"
            or type(observed) is not dict
            or set(observed)
            != {
                "bundle_sha256",
                "image",
                "target",
                "python_sha256",
                "live_authorized",
                "schemas",
                "reason",
            }
            or observed["bundle_sha256"] != bundle_sha256
            or observed["schemas"] is not None
            or observed["reason"] != "SCHEMA_EXPORTS_UNAVAILABLE"
            or (
                observed["live_authorized"] is not None
                and type(observed["live_authorized"]) is not bool
            )
        ):
            raise ReleaseError("NATIVE_PARTIAL_FACTS_REFUSED")
        rm.image_version(observed["image"])
        _hash(observed["python_sha256"])
        target = observed["target"]
        if type(target) is not dict or set(target) != {"python", "platform"}:
            raise ReleaseError("NATIVE_TARGET_REFUSED")
        rm.Target(target["python"], target["platform"])
        # Actual core export + authoritative market schema do not exist: never construct facts.
        return NativeFactsUnavailable(bundle_sha256, "SCHEMA_EXPORTS_UNAVAILABLE")

    def selfcheck(self, argv: tuple[str, ...], bundle_sha256: str) -> object:
        if _NATIVE_GUARD[0].__code__ is not _NATIVE_GUARD[1]:
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
        _NATIVE_GUARD[0]()
        if _NATIVE_INSTANCE[0].__code__ is not _NATIVE_INSTANCE[1]:
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
        _NATIVE_INSTANCE[0](self)
        name = self._candidate(bundle_sha256)
        expected = (
            str(RELEASES / name / "venv/bin/python"),
            "-I",
            "-B",
            "-m",
            "trader.sys.service.selfcheck",
            "--bootstrap",
            BOOTSTRAP,
        )
        if type(argv) is not tuple or argv != expected:
            raise ReleaseError("NATIVE_SELF_CHECK_ARGV_REFUSED")
        result = self._exchange("selfcheck", bundle_sha256)
        if _NATIVE_INSTANCE[0].__code__ is not _NATIVE_INSTANCE[1]:
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
        _NATIVE_INSTANCE[0](self)
        observed = result["observation"]
        if (
            result["state"] not in {"PASS", "REFUSED"}
            or type(observed) is not dict
            or set(observed) != {field.name for field in fields(CheckObservation)}
        ):
            raise ReleaseError("NATIVE_CHECK_UNAVAILABLE")
        check = CheckObservation(**observed)
        if (
            check.bundle_sha256 != bundle_sha256
            or check.argv_sha256 != argv_hash(expected)
            or check.state != result["state"]
        ):
            raise ReleaseError("NATIVE_CHECK_BINDING_REFUSED")
        return check


def _native_instance_check(port: object, root: Directory | None = None) -> None:
    if _NATIVE_GUARD[0].__code__ is not _NATIVE_GUARD[1]:
        raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
    _NATIVE_GUARD[0]()
    if type(port) is not NativeReleasePorts:
        raise ReleaseError("NATIVE_PORT_BINDING_REFUSED")
    for owner, name, function, _code in _NATIVE_PORT_ORIGINALS:
        if owner is NativeReleasePorts and name != "__init__":
            bound = object.__getattribute__(port, name)
            if (
                type(bound) is not MethodType
                or bound.__self__ is not port
                or bound.__func__ is not function
            ):
                raise ReleaseError("NATIVE_PORT_BINDING_REFUSED")
    directory = port.root
    if (
        type(directory) is not Directory
        or (root is not None and directory is not root)
        or type(directory.path) is not type(RELEASES)
        or directory.path != RELEASES
        or type(directory.owner) is not int
        or directory.owner != DEPLOY_UID
        or type(directory.group) is not int
        or directory.group != RELEASE_GROUP
    ):
        raise ReleaseError("NATIVE_ROOT_BINDING_REFUSED")
    bound = object.__getattribute__(directory, "check")
    if (
        type(bound) is not MethodType
        or bound.__self__ is not directory
        or bound.__func__ is not _NATIVE_DIRECTORY_CHECK[0]
    ):
        raise ReleaseError("NATIVE_ROOT_BINDING_REFUSED")
    _NATIVE_DIRECTORY_CHECK[0](directory)
    if _NATIVE_GUARD[0].__code__ is not _NATIVE_GUARD[1]:
        raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
    _NATIVE_GUARD[0]()
    if port.root is not directory:
        raise ReleaseError("NATIVE_ROOT_BINDING_REFUSED")


def _native_source_check() -> None:
    if globals().get("_native_source_check") is not _NATIVE_GUARD[0]:
        raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
    for name, owner in _NATIVE_TYPE_ORIGINALS:
        if globals().get(name) is not owner or any(
            hook in vars(owner) for hook in ("__new__", "__getattribute__", "__getattr__")
        ):
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
    root_property = vars(NativeReleasePorts).get("root")
    if (
        type(root_property) is not property
        or vars(NativeReleasePorts).get("__slots__") != ("_root", "last_reason")
        or "__dict__" in vars(NativeReleasePorts)
        or "__setattr__" in vars(NativeReleasePorts)
        or root_property is not _NATIVE_ROOT_PROPERTY[0]
        or root_property.fget is not _NATIVE_ROOT_PROPERTY[1]
        or _NATIVE_ROOT_PROPERTY[1].__code__ is not _NATIVE_ROOT_PROPERTY[2]
        or any(
            vars(NativeReleasePorts).get(name) is not descriptor
            for name, descriptor in _NATIVE_PORT_SLOTS
        )
    ):
        raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
    for owner, name, function, code in _NATIVE_PORT_ORIGINALS:
        if (
            name not in vars(owner)
            or vars(owner)[name] is not function
            or function.__code__ is not code
        ):
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")
    for name, function, code in _NATIVE_FUNCTION_ORIGINALS:
        if (
            name not in globals()
            or globals()[name] is not function
            or function.__code__ is not code
        ):
            raise ReleaseError("NATIVE_DECLARING_SOURCE_REFUSED")


_NATIVE_PORT_ORIGINALS = tuple(
    (owner, name, vars(owner)[name], vars(owner)[name].__code__)
    for owner, names in (
        (
            NativeReleasePorts,
            ("__init__", "_candidate", "_frame", "_exchange", "observe", "selfcheck"),
        ),
        (NativeFactsUnavailable, ("__init__", "__post_init__")),
        (CheckObservation, ("__init__", "__post_init__")),
        (Directory, ("check",)),
    )
    for name in names
)
_NATIVE_TYPE_ORIGINALS = (
    ("NativeReleasePorts", NativeReleasePorts),
    ("NativeFactsUnavailable", NativeFactsUnavailable),
    ("CheckObservation", CheckObservation),
    ("Directory", Directory),
)
_NATIVE_FUNCTION_ORIGINALS = tuple(
    (name, globals()[name], globals()[name].__code__)
    for name in ("_native_object", "_native_reply", "_native_endpoint", "_native_instance_check")
)


_NATIVE_ROOT_PROPERTY = (
    vars(NativeReleasePorts)["root"],
    vars(NativeReleasePorts)["root"].fget,
    vars(NativeReleasePorts)["root"].fget.__code__,
)
_NATIVE_PORT_SLOTS = tuple(
    (name, vars(NativeReleasePorts)[name]) for name in ("_root", "last_reason")
)
_NATIVE_DIRECTORY_CHECK = (Directory.check, Directory.check.__code__)
_NATIVE_INSTANCE = (_native_instance_check, _native_instance_check.__code__)
_NATIVE_GUARD = (_native_source_check, _native_source_check.__code__)

if __name__ == "__main__":
    raise SystemExit(main())
