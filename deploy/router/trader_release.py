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
import hashlib
import io
import json
import os
import re
import secrets
import select
import stat
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, fields
from pathlib import Path
from typing import BinaryIO, Final, Protocol, cast

from deploy.router import release_manifest as rm

DEPLOY_UID: Final = 1003
CORE_UID: Final = 1001
RELEASE_GROUP: Final = 1004
RELEASES: Final = Path("/data/releases")
BOOTSTRAP: Final = "/etc/trader/bootstrap.toml"
PYTHON: Final = "/usr/local/bin/python3"
PROCESS_SECONDS: Final = 120
INPUT_SECONDS: Final = 120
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


class Refused(ValueError):
    """Closed error codes; never foreign output, argv, file content or paths."""


def _hash(value: object) -> str:
    if type(value) is not str or _HASH.fullmatch(value) is None:
        raise Refused("DIGEST_REFUSED")
    return value


def _version(value: object) -> str:
    return rm.flat_name(rm.release_version(value))


def command(text: object) -> tuple[str, ...]:
    """Exact SSH original-command grammar, without shlex or a shell."""
    if type(text) is not str or len(text) > 20_000:
        raise Refused("COMMAND_REFUSED")
    words = tuple(text.split(" "))
    if any(not word for word in words) or any(c in text for c in "\r\n\t\x00\\'\";|&$`<>"):
        raise Refused("COMMAND_REFUSED")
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
    if len(words) == 2 and words[0] == "activate":
        _version(words[1])
        return words
    if len(words) == 3 and words[:2] == ("prune", "--keep"):
        if re.fullmatch(r"[1-9][0-9]{0,2}", words[2]) and int(words[2]) <= MAX_RECORDS:
            return words
    raise Refused("COMMAND_REFUSED")


def read_bundle(stream: BinaryIO) -> bytes:
    """Bound bytes and native descriptor waiting; BytesIO is the explicit unit input."""
    if type(stream) is io.BytesIO:
        data = stream.read(rm.MAX_BUNDLE + 1)
        if len(data) > rm.MAX_BUNDLE:
            raise Refused("INPUT_LIMIT")
        return data
    descriptor = stream.fileno()
    deadline = time.monotonic() + INPUT_SECONDS
    parts: list[bytes] = []
    count = 0
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([descriptor], [], [], remaining)[0]:
            raise Refused("INPUT_TIMEOUT")
        chunk = os.read(descriptor, min(64 * 1024, rm.MAX_BUNDLE - count + 1))
        if not chunk:
            return b"".join(parts)
        count += len(chunk)
        if count > rm.MAX_BUNDLE:
            raise Refused("INPUT_LIMIT")
        parts.append(chunk)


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
            raise Refused("FACT_OWNER_REFUSED")
        _hash(self.bundle_sha256)
        _hash(self.python_sha256)
        rm.image_version(self.image)
        if type(self.target) is not rm.Target:
            raise Refused("FACT_TARGET_REFUSED")
        rm.Target(self.target.python, self.target.platform)
        if type(self.live_authorized) is not bool or type(self.schemas) is not tuple:
            raise Refused("FACT_TYPES_REFUSED")
        if len(self.schemas) != len(rm.SCHEMAS):
            raise Refused("SCHEMA_FACTS_REQUIRED")
        for row in self.schemas:
            if type(row) is not tuple or len(row) != 2 or type(row[0]) is not str:
                raise Refused("SCHEMA_FACTS_REQUIRED")
            rm.integer(row[1], 0, rm.MAX_SCHEMA)
        if {row[0] for row in self.schemas} != rm.SCHEMAS:
            raise Refused("SCHEMA_FACTS_REQUIRED")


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
            raise Refused("CHECK_OWNER_REFUSED")
        if type(self.uid) is not int or self.uid != CORE_UID:
            raise Refused("CHECK_UID_REFUSED")
        for value in (self.bundle_sha256, self.argv_sha256, self.executable_sha256):
            _hash(value)
        if type(self.state) is not str or self.state not in {"PASS", "REFUSED", "UNKNOWN"}:
            raise Refused("CHECK_STATE_REFUSED")
        if type(self.exit_code) is not int or not 0 <= self.exit_code <= 255:
            raise Refused("CHECK_EXIT_REFUSED")


@dataclass(frozen=True, slots=True)
class CommandResult:
    exit_code: int

    def __post_init__(self) -> None:
        if type(self.exit_code) is not int or not 0 <= self.exit_code <= 255:
            raise Refused("COMMAND_RESULT_REFUSED")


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
        result = subprocess.run(
            argv,
            cwd=directory,
            env=_ENV.copy(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            timeout=PROCESS_SECONDS,
            check=False,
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
            raise Refused("DIRECTORY_REFUSED")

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
        os.chown(name, self.owner, self.group, dir_fd=self.fd, follow_symlinks=False)
        return self.child(name)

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
                raise Refused("FILE_REFUSED")
            with os.fdopen(descriptor, "rb", closefd=False) as stream:
                result = stream.read(maximum + 1)
            after = os.fstat(descriptor)
            stamp = lambda info: (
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
                raise Refused("FILE_CHANGED")
            return result
        finally:
            os.close(descriptor)

    def names(self, maximum: int = MAX_RECORDS) -> list[str]:
        self.check()
        result = []
        with os.scandir(self.fd) as entries:
            for entry in entries:
                if len(result) >= maximum:
                    raise Refused("RECORD_LIMIT")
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
                raise Refused("LOCK_REFUSED")
            if stat.S_IMODE(info.st_mode) != 0o600:
                raise Refused("LOCK_REFUSED")
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise Refused("BUSY") from None
            yield
        finally:
            os.close(descriptor)


def _remove(directory: Directory, name: str, identity: tuple[int, int]) -> None:
    directory.check()
    info = os.stat(name, dir_fd=directory.fd, follow_symlinks=False)
    child = directory.child(name, group=info.st_gid)
    try:
        if child.identity != identity:
            raise Refused("CLEANUP_IDENTITY_REFUSED")
        for entry in child.names(rm.MAX_WHEEL_FILES):
            info = os.stat(entry, dir_fd=child.fd, follow_symlinks=False)
            if info.st_uid != directory.owner:
                raise Refused("CLEANUP_OWNER_REFUSED")
            if stat.S_ISDIR(info.st_mode):
                _remove(child, entry, _identity(info))
            else:
                os.unlink(entry, dir_fd=child.fd)
    finally:
        child.close()
    if _identity(os.stat(name, dir_fd=directory.fd, follow_symlinks=False)) != identity:
        raise Refused("CLEANUP_IDENTITY_REFUSED")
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
        raise Refused("ATOMIC_PUBLISH_UNAVAILABLE") from None
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    if rename(directory.fd, old.encode("ascii"), directory.fd, new.encode("ascii"), 1) != 0:
        code = "VERSION_COLLISION" if ctypes.get_errno() == errno.EEXIST else "PUBLISH_REFUSED"
        raise Refused(code)
    os.fsync(directory.fd)


def _record(candidate: Directory) -> dict[str, object]:
    row = rm.json_object(candidate.read(_RECEIPT, rm.MAX_MANIFEST), rm.MAX_MANIFEST)
    if set(row) != {"v", "state", "version", "bundle_sha256", "manifest_sha256", "reason"}:
        raise Refused("RECEIPT_REFUSED")
    if (
        type(row["v"]) is not int
        or row["v"] != 1
        or type(row["state"]) is not str
        or row["state"] not in {"STAGED", "INSTALLED"}
    ):
        raise Refused("RECEIPT_REFUSED")
    _version(row["version"])
    _hash(row["bundle_sha256"])
    _hash(row["manifest_sha256"])
    if (
        type(row["reason"]) is not str
        or row["reason"]
        not in {"FACTS_UNKNOWN", "BROKER_UNKNOWN", "LIVE_HELD", "CHECK_REFUSED", "VERIFIED"}
        or (row["state"] == "INSTALLED") != (row["reason"] == "VERIFIED")
    ):
        raise Refused("RECEIPT_REFUSED")
    if rm.digest(candidate.read(rm.MANIFEST_NAME, rm.MAX_MANIFEST)) != row["manifest_sha256"]:
        raise Refused("RECEIPT_MANIFEST_CHANGED")
    manifest = rm.parse_manifest(candidate.read(rm.MANIFEST_NAME, rm.MAX_MANIFEST))
    if manifest.spec.version != row["version"]:
        raise Refused("RECEIPT_VERSION_REFUSED")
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


def _records(root: Directory) -> Iterator[tuple[str, dict[str, object]]]:
    for name in root.names():
        if _STAGE.fullmatch(name) is None:
            try:
                _version(name)
            except rm.BundleError:
                continue
        candidate = root.child(name)
        try:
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
        except Exception:
            raise Refused("COMMAND_PORT_REFUSED") from None
        if type(result) is not CommandResult or CommandResult(result.exit_code).exit_code != 0:
            raise Refused("COMMAND_FAILED")
        self.root.check()
        candidate.check()

    def _facts(self, bundle_hash: str) -> PlatformFacts | None:
        if self.facts is None:
            return None
        try:
            observed = self.facts.observe(bundle_hash)
            if type(observed) is not PlatformFacts:
                raise Refused("FACT_TYPES_REFUSED")
            actual = PlatformFacts(
                **{field.name: getattr(observed, field.name) for field in fields(observed)}
            )
        except Exception:
            raise Refused("FACT_PORT_REFUSED") from None
        if actual.bundle_sha256 != bundle_hash:
            raise Refused("FACT_BINDING_REFUSED")
        return actual

    def _find(
        self, manifest: rm.Manifest, bundle_hash: str
    ) -> tuple[str, dict[str, object]] | None:
        found = None
        for name, row in _records(self.root):
            if row["version"] == manifest.spec.version:
                if row["bundle_sha256"] != bundle_hash or found is not None:
                    raise Refused("VERSION_COLLISION")
                found = name, row
        return found

    def _stage(
        self, data: bytes, manifest: rm.Manifest, bundle_hash: str
    ) -> tuple[str, dict[str, object]]:
        name = "stage-" + secrets.token_hex(16)
        candidate = self.root.create(name)
        try:
            # Reuse the accepted parser after validate_bundle; no second tar validator/extraction.
            files, _ = rm._tar_files(data)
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
            return name, row
        except BaseException:
            identity = candidate.identity
            candidate.close()
            _remove(self.root, name, identity)
            raise
        finally:
            if candidate.fd >= 0:
                candidate.close()
                candidate.fd = -1

    @staticmethod
    def _verify(candidate: Directory, manifest: rm.Manifest, bundle_hash: str) -> None:
        if rm.digest(candidate.read("bundle.tar", rm.MAX_BUNDLE)) != bundle_hash:
            raise Refused("STAGED_BUNDLE_CHANGED")
        packages = candidate.child("packages")
        try:
            artifacts = (manifest.lock, manifest.project, *manifest.wheels)
            expected = {rm.MANIFEST_NAME, *(item.name for item in artifacts)}
            if set(packages.names()) != expected:
                raise Refused("STAGED_MEMBERS_CHANGED")
            if packages.read(rm.MANIFEST_NAME, rm.MAX_MANIFEST) != candidate.read(
                rm.MANIFEST_NAME, rm.MAX_MANIFEST
            ):
                raise Refused("STAGED_MANIFEST_CHANGED")
            for artifact in artifacts:
                content = packages.read(artifact.name, artifact.size)
                if len(content) != artifact.size or rm.digest(content) != artifact.sha256:
                    raise Refused("STAGED_ARTIFACT_CHANGED")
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
            raise Refused("CANDIDATE_INTERPRETER_REFUSED")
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
            raise Refused("CANDIDATE_INTERPRETER_CHANGED")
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
            if type(observed) is not CheckObservation:
                raise Refused("CHECK_TYPES_REFUSED")
            check = CheckObservation(
                **{field.name: getattr(observed, field.name) for field in fields(observed)}
            )
        except Exception:
            raise Refused("CHECK_PORT_REFUSED") from None
        if (check.bundle_sha256, check.argv_sha256, check.executable_sha256) != (
            bundle_hash,
            argv_hash(argv),
            facts.python_sha256,
        ):
            raise Refused("CHECK_BINDING_REFUSED")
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
                raise Refused("CANDIDATE_INTERPRETER_CHANGED")
            self.root.check()
            candidate.close()
            candidate.fd = -1
            _rename_new(self.root, name, manifest.spec.version)
            name = manifest.spec.version
            candidate = self.root.child(name)
            if candidate.identity != identity:
                raise Refused("PUBLISH_IDENTITY_REFUSED")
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
                raise Refused("CANDIDATE_INTERPRETER_CHANGED")
            row = {**row, "state": "INSTALLED", "reason": "VERIFIED"}
            _receipt(candidate, row)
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
            return {
                "releases": [_result(row) for _, row in _records(self.root)],
                "active": "UNKNOWN",
                "runtime": "UNKNOWN",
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
                                    raise Refused("QUERY_LIMIT")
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
        raise Refused("NATIVE_DEPLOY_BINDING_REQUIRED")
    for path in (*reversed(RELEASES.parents), RELEASES):
        info = path.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid not in {0, DEPLOY_UID}
            or info.st_mode & 0o022
        ):
            raise Refused("NATIVE_RELEASE_ROOT_REFUSED")
    return Directory(RELEASES, DEPLOY_UID, RELEASE_GROUP)


def main() -> int:
    root = None
    try:
        words = command(os.environ.get("SSH_ORIGINAL_COMMAND", ""))
        root = native_root()
        # ROOT must supply actual fact/broker composition before native installation exists.
        receiver = Receiver(root, NativeCommands(), None, None)
        if words == ("install",):
            result = receiver.install(read_bundle(sys.stdin.buffer))
        elif words[0] in {"status", "list"}:
            result = receiver.listing()
        elif words[0] == "have":
            result = receiver.have(words[1:])
        else:
            result = {"state": "HOLD", "reason": "NATIVE_RUNTIME_VERB_UNAVAILABLE"}
        output = json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n"
        if len(output.encode("utf-8")) > rm.MAX_MANIFEST:
            raise Refused("RESULT_LIMIT")
        sys.stdout.write(output)
        return 78 if result.get("state") in {"STAGED", "HOLD"} else 0
    except (OSError, ValueError, subprocess.SubprocessError):
        sys.stdout.write('{"state":"REFUSED","reason":"RELEASE_COMMAND_REFUSED"}\n')
        return 78
    finally:
        if root is not None:
            root.close()


if __name__ == "__main__":
    raise SystemExit(main())
