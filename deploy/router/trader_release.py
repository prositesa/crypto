#!/usr/local/bin/python3 -I
"""L10 artifact transactions: install, activate and rollback of Core/Portal releases.

The deployed caller must be installed/bound by ROOT. Python ports below are
composition seams, not authentication proofs: synthetic unit observations never
establish a native UID, selfcheck, LIVE posture or runtime readiness. This module
accepts no key, provider, shell, source-path or arbitrary command argument.
The one named exception is the B10 CLI intake: a provider word from the closed
CLI_PROVIDERS table, whose bundle is stored as DATA for the root installer and is
never unpacked, installed or executed here.

Activation (P6R-08) atomically points ``/data/releases/current`` at one
INSTALLED/VERIFIED release after the install-time hash checks run again and Root's
observed facts admit it (no LIVE authorization, compatible image/target/schemas,
the same interpreter). Rollback flips ``current`` back to ``previous`` under the same
checks, so a release whose schema range excludes the observed schema is refused.
Both stay HELD while any measured P6S-21 timing value of the IMAGE is still None;
they are never guessed. The supervisor selects ``current`` at its next start; no
restart, health wait or automatic rollback is performed here.
"""

from __future__ import annotations

import ast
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
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field, fields
from pathlib import Path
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
# B10 deploy-side CLI bundle intake (brain PLAN B10 "CLI bundles"). Deploy only receives and
# records bytes; the root installer verifies, unpacks and owns the installed truth.
# The intake child of RELEASES is neither a stage nor a release version, so _records skips it.
CLI_INTAKE: Final = "cli-intake"
# Closed provider table; Phase 8 extends exactly this set in the same hunk.
CLI_PROVIDERS: Final = frozenset({"claude_cli"})
# The builder's fixed gzip envelope; the root verifier's copy is
# deploy/router/brain_cli_install.py GZIP_HEADER (bound by its intake-constants test).
CLI_GZIP_HEADER: Final = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"
CLI_PENDING: Final = "ROOT_INSTALL_PENDING"
CLI_BUNDLE: Final = "bundle.tar.gz"
CLI_RECORD: Final = "record.json"
_CLI_FIELDS: Final = frozenset(
    {"v", "provider", "version", "bundle_sha256", "bundle_bytes", "state"}
)


CURRENT: Final = "current"
PREVIOUS: Final = "previous"
# P6S-21: the five measured IMAGE timing values (SafeBox activation and sbweb TLS). Read as
# literal DATA from the root-owned IMAGE files, never executed or guessed.
IMAGE_LIB: Final = Path("/usr/local/lib/trader-vps")
ACTIVATION_TIMING_SOURCES: Final = (
    ("sbox_release.py", ("START_CHECK_MS", "BUILD_JOB_MS", "EXPORT_JOB_MS", "RETIRE_JOB_MS")),
    ("sbox_tls_control.py", ("TLS_INIT_MS",)),
)
_TIMING_SOURCE_LIMIT: Final = 4 * 1024 * 1024


class ReleaseError(ValueError):
    """Closed error codes; never foreign output, argv, file content or paths."""


def timing_values(source: bytes, names: tuple[str, ...]) -> tuple[int | None, ...]:
    """Each named module-level constant exactly once, as a literal positive int or None."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        raise ReleaseError("TIMING_SOURCE_REFUSED") from None
    found: dict[str, int | None] = {}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target, value = node.target.id, node.value
        elif (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
        ):
            target, value = node.targets[0].id, node.value
        else:
            continue
        if target not in names:
            continue
        if target in found or not isinstance(value, ast.Constant):
            raise ReleaseError("TIMING_SOURCE_REFUSED")
        literal = value.value
        if literal is None:
            found[target] = None
        elif type(literal) is int and literal > 0:
            found[target] = literal
        else:
            raise ReleaseError("TIMING_SOURCE_REFUSED")
    if set(found) != set(names):
        raise ReleaseError("TIMING_SOURCE_REFUSED")
    return tuple(found[name] for name in names)


def _timing_source(path: Path) -> bytes:
    """One root-owned IMAGE file under root-owned, non-writable ancestors."""
    for directory in (*reversed(path.parent.parents), path.parent):
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ReleaseError("TIMING_SOURCE_REFUSED")
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_mode & 0o022
            or info.st_size > _TIMING_SOURCE_LIMIT
        ):
            raise ReleaseError("TIMING_SOURCE_REFUSED")
        parts: list[bytes] = []
        count = 0
        while count <= _TIMING_SOURCE_LIMIT:
            part = os.read(descriptor, _TIMING_SOURCE_LIMIT + 1 - count)
            if not part:
                break
            parts.append(part)
            count += len(part)
        if count > _TIMING_SOURCE_LIMIT:
            raise ReleaseError("TIMING_SOURCE_REFUSED")
        return b"".join(parts)
    finally:
        os.close(descriptor)


def activation_timing() -> tuple[int, ...] | None:
    """The five P6S-21 values, or None while any one is still unmeasured (activation HOLD)."""
    values: list[int | None] = []
    for name, keys in ACTIVATION_TIMING_SOURCES:
        values.extend(timing_values(_timing_source(IMAGE_LIB / name), keys))
    measured = tuple(value for value in values if value is not None)
    return measured if len(measured) == len(values) else None


def _hash(value: object) -> str:
    if type(value) is not str or _HASH.fullmatch(value) is None:
        raise ReleaseError("DIGEST_REFUSED")
    return value


def _version(value: object) -> str:
    return rm.flat_name(rm.release_version(value))


def _cli_provider(value: object) -> str:
    if type(value) is not str or value not in CLI_PROVIDERS:
        raise ReleaseError("CLI_PROVIDER_REFUSED")
    return value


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
        ("cli-list",),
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
    if len(words) == TRIPLE and words[0] == "cli-install":
        _cli_provider(words[1])
        _version(words[2])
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


def _link(root: Directory, name: str) -> str | None:
    """The release a deploy-owned ``current``/``previous`` symlink names; None when absent."""
    root.check()
    try:
        info = os.stat(name, dir_fd=root.fd, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if not stat.S_ISLNK(info.st_mode) or info.st_uid != root.owner:
        raise ReleaseError("ACTIVE_LINK_REFUSED")
    try:
        return _version(os.readlink(name, dir_fd=root.fd))
    except rm.BundleError:
        raise ReleaseError("ACTIVE_LINK_REFUSED") from None


def _set_link(root: Directory, name: str, version: str) -> None:
    """Atomic same-directory replacement: a reader sees the old or the new link, never none."""
    _version(version)
    root.check()
    temporary = "." + name + "-" + secrets.token_hex(16)
    os.symlink(version, temporary, dir_fd=root.fd)
    try:
        os.replace(temporary, name, src_dir_fd=root.fd, dst_dir_fd=root.fd)
    except BaseException:
        with suppress(FileNotFoundError):
            os.unlink(temporary, dir_fd=root.fd)
        raise
    os.fsync(root.fd)


def _activation_result(
    state: str, reason: str, version: str, previous: str | None = None
) -> dict[str, object]:
    # The supervisor selects ``current`` at its next start; this tool asserts no runtime.
    return {
        "state": state,
        "reason": reason,
        "version": version,
        "previous": previous,
        "runtime": "UNKNOWN",
        "selection": "NEXT_SUPERVISOR_START",
    }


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


def _cli_child(parent: _CliDirectory, name: str) -> _CliDirectory | None:
    """Open an existing fixed intake child; a link, file or foreign owner is refused."""
    return parent.child(name) if name in parent.names() else None


def _cli_make(parent: _CliDirectory, name: str) -> _CliDirectory:
    found = _cli_child(parent, name)
    if found is not None:
        return found
    created = parent.create(name)
    try:
        os.fsync(parent.fd)
    except BaseException as error:
        parent.resources.remember(error)
        created.close()
        raise
    return created


def _cli_record(candidate: Directory, provider: str, version: str) -> dict[str, object]:
    """One published intake directory: the closed record and its bundle's owned size."""
    if candidate.names() != sorted((CLI_BUNDLE, CLI_RECORD)):
        raise ReleaseError("CLI_INTAKE_CHANGED")
    row = rm.json_object(candidate.read(CLI_RECORD, rm.MAX_MANIFEST), rm.MAX_MANIFEST)
    if (
        set(row) != _CLI_FIELDS
        or type(row["v"]) is not int
        or row["v"] != 1
        or row["provider"] != provider
        or row["version"] != version
        or row["state"] != CLI_PENDING
    ):
        raise ReleaseError("CLI_RECORD_REFUSED")
    _hash(row["bundle_sha256"])
    size = rm.integer(row["bundle_bytes"], len(CLI_GZIP_HEADER) + 1, rm.MAX_BUNDLE)
    info = os.stat(CLI_BUNDLE, dir_fd=candidate.fd, follow_symlinks=False)
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != candidate.owner
        or info.st_nlink != 1
        or info.st_mode & 0o022
        or info.st_size != size
    ):
        raise ReleaseError("CLI_INTAKE_CHANGED")
    return row


def _cli_existing(
    versions: _CliDirectory, provider: str, version: str, bundle_hash: str
) -> dict[str, object]:
    """The same bytes are idempotent; other bytes for this provider and version are refused."""
    candidate = versions.child(version)
    try:
        row = _cli_record(candidate, provider, version)
        if row["bundle_sha256"] != bundle_hash:
            raise ReleaseError("CLI_VERSION_COLLISION")  # noqa: TRY301 - guard participates in original-error custody.
        if rm.digest(candidate.read(CLI_BUNDLE, rm.MAX_BUNDLE)) != bundle_hash:
            raise ReleaseError("CLI_INTAKE_CHANGED")  # noqa: TRY301 - same boundary.
    except BaseException as error:
        versions.resources.remember(error)
        raise
    else:
        return row
    finally:
        candidate.close()


@dataclass(slots=True)
class _CliResources:
    """Retire real CLI descriptors once, preserving the first operation failure."""

    held: dict[int, tuple[str, Directory | None]] = field(default_factory=dict)
    primary: BaseException | None = None
    later: list[BaseException] = field(default_factory=list)

    def remember(self, error: BaseException) -> None:
        if self.primary is None:
            self.primary = error
        elif error is not self.primary and all(error is not item for item in self.later):
            self.later.append(error)

    def hold(self, fd: int, label: str, directory: Directory | None = None) -> None:
        if fd in self.held:
            raise ReleaseError("CLI_DESCRIPTOR_ALREADY_HELD")
        self.held[fd] = label, directory

    def close(self, fd: int) -> None:
        _, directory = self.held.pop(fd)
        if directory is not None:
            directory.fd = -1
        try:
            os.close(fd)
        except BaseException as error:
            prior = self.primary
            self.remember(error)
            if prior is None:
                raise

    def finish(self) -> None:
        for fd in reversed(tuple(self.held)):
            with suppress(BaseException):  # close records every failure before re-raising.
                self.close(fd)
        if self.primary is not None:
            if self.later:
                causes = [self.primary.__cause__] if self.primary.__cause__ is not None else []
                raise self.primary from BaseExceptionGroup(
                    "CLI_INTAKE_CLEANUP_FAILED", [*causes, *self.later]
                )
            raise self.primary


class _CliDirectory(Directory):
    """CLI-only counterpart to Directory with one retained-resource error boundary."""

    def __init__(
        self,
        parent: Directory,
        name: str,
        descriptor: int,
        resources: _CliResources,
        *,
        borrowed: bool = False,
        group: int | None = None,
    ) -> None:
        self.path = parent.path if borrowed else parent.path / name
        self.owner = parent.owner
        self.group = parent.group if group is None else group
        self.fd = descriptor
        self.resources = resources
        if not borrowed:
            resources.hold(descriptor, "directory:" + name, self)
        self.identity = _identity(os.fstat(descriptor))
        self.check()

    def close(self) -> None:
        if self.fd >= 0 and self.fd in self.resources.held:
            self.resources.close(self.fd)

    def child(self, name: str, *, group: int | None = None) -> _CliDirectory:
        try:
            rm.flat_name(name)
            self.check()
            fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=self.fd)
            child = _CliDirectory(self, name, fd, self.resources, group=group)
        except BaseException as error:
            self.resources.remember(error)
            raise
        else:
            return child

    def create(self, name: str) -> _CliDirectory:
        try:
            rm.flat_name(name)
            self.check()
            os.mkdir(name, 0o750, dir_fd=self.fd)
            os.chown(name, self.owner, self.group, dir_fd=self.fd, follow_symlinks=False)
            child = self.child(name)
        except BaseException as error:
            self.resources.remember(error)
            raise
        else:
            return child

    def write(self, name: str, data: bytes, *, mode: int = 0o640) -> None:
        fd = None
        try:
            rm.flat_name(name)
            self.check()
            fd = os.open(
                name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode, dir_fd=self.fd
            )
            self.resources.hold(fd, "file:" + name)
            os.fchown(fd, self.owner, self.group)
            view = memoryview(data)
            offset = 0
            while offset < len(view):
                written = os.write(fd, view[offset:])
                if written <= 0:
                    raise ReleaseError("CLI_WRITE_REFUSED")  # noqa: TRY301 - guard inside first-error capture.
                offset += written
            os.fsync(fd)
        except BaseException as error:
            self.resources.remember(error)
            raise
        finally:
            if fd is not None and fd in self.resources.held:
                self.resources.close(fd)

    def read(self, name: str, maximum: int) -> bytes:
        fd = None
        try:
            rm.flat_name(name)
            self.check()
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd)
            self.resources.hold(fd, "file:" + name)
            before = os.fstat(fd)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != self.owner
                or before.st_nlink != 1
                or before.st_mode & 0o022
                or before.st_size > maximum
            ):
                raise ReleaseError("FILE_REFUSED")  # noqa: TRY301 - guard inside first-error capture.
            parts: list[bytes] = []
            count = 0
            while count <= maximum:
                chunk = os.read(fd, min(64 * 1024, maximum + 1 - count))
                if not chunk:
                    break
                parts.append(chunk)
                count += len(chunk)
            after = os.fstat(fd)
            keys = (
                "st_dev",
                "st_ino",
                "st_mode",
                "st_uid",
                "st_gid",
                "st_nlink",
                "st_size",
                "st_mtime_ns",
                "st_ctime_ns",
            )
            if count > maximum or any(getattr(before, key) != getattr(after, key) for key in keys):
                raise ReleaseError("FILE_CHANGED")  # noqa: TRY301 - guard inside first-error capture.
            return b"".join(parts)
        except BaseException as error:
            self.resources.remember(error)
            raise
        finally:
            if fd is not None and fd in self.resources.held:
                self.resources.close(fd)

    @contextmanager
    def lock(self) -> Iterator[None]:
        fd = None
        try:
            self.check()
            fd = os.open(
                ".transaction",
                os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
                0o600,
                dir_fd=self.fd,
            )
            self.resources.hold(fd, "transaction")
            info = os.fstat(fd)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != self.owner
                or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != LOCK_MODE
            ):
                raise ReleaseError("LOCK_REFUSED")  # noqa: TRY301 - guard inside first-error capture.
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ReleaseError("BUSY") from None
            yield
        except BaseException as error:
            self.resources.remember(error)
            raise
        finally:
            if fd is not None and fd in self.resources.held:
                self.resources.close(fd)


@contextmanager
def _cli_session(root: Directory) -> Iterator[_CliDirectory]:
    resources = _CliResources()
    try:
        yield _CliDirectory(root, "", root.fd, resources, borrowed=True)
    except BaseException as error:  # noqa: BLE001 - preserve cancellation through cleanup.
        resources.remember(error)
    finally:
        resources.finish()


def _cli_remove_stage(versions: _CliDirectory, name: str) -> None:
    """Remove only this job's exclusive temporary name and its fixed regular files."""
    versions.check()
    try:
        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=versions.fd)
    except FileNotFoundError:
        return  # Atomic publication already consumed this job's temporary name.
    versions.resources.hold(fd, "cleanup:" + name)
    try:
        details = os.fstat(fd)
        if details.st_uid != versions.owner or details.st_mode & 0o022:
            raise ReleaseError("CLI_STAGE_OWNER_REFUSED")  # noqa: TRY301 - first-error custody.
        entries: list[str] = []
        with os.scandir(fd) as scan:
            for entry in scan:
                if entry.name not in {CLI_BUNDLE, CLI_RECORD}:
                    raise ReleaseError("CLI_STAGE_MEMBERS_REFUSED")  # noqa: TRY301 - first-error custody.
                entries.append(entry.name)
        for member in entries:
            info = os.stat(member, dir_fd=fd, follow_symlinks=False)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != versions.owner
                or info.st_nlink != 1
            ):
                raise ReleaseError("CLI_STAGE_MEMBER_REFUSED")  # noqa: TRY301 - first-error custody.
            os.unlink(member, dir_fd=fd)
    except BaseException as error:
        versions.resources.remember(error)
        raise
    finally:
        versions.resources.close(fd)
    os.rmdir(name, dir_fd=versions.fd)
    os.fsync(versions.fd)


def _cli_write(
    versions: _CliDirectory, provider: str, version: str, data: bytes
) -> dict[str, object]:
    """Publish an exclusive temporary intake; always clean this job's temporary name."""
    row: dict[str, object] = {
        "v": 1,
        "provider": provider,
        "version": version,
        "bundle_sha256": rm.digest(data),
        "bundle_bytes": len(data),
        "state": CLI_PENDING,
    }
    name = "stage-" + secrets.token_hex(16)
    created = False
    stage = None
    try:
        versions.check()
        os.mkdir(name, 0o750, dir_fd=versions.fd)
        created = True
        os.chown(name, versions.owner, versions.group, dir_fd=versions.fd, follow_symlinks=False)
        stage = versions.child(name)
        stage.write(CLI_BUNDLE, data)
        content = (json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
        stage.write(CLI_RECORD, content)
        os.fsync(stage.fd)
        stage.close()
        _rename_new(versions, name, version)
    except BaseException as error:
        versions.resources.remember(error)
        raise
    finally:
        if stage is not None:
            try:
                stage.close()
            except BaseException as error:  # noqa: BLE001 - finish reports retirement failures.
                versions.resources.remember(error)
        if created:
            try:
                _cli_remove_stage(versions, name)
            except BaseException as error:  # noqa: BLE001 - finish preserves any earlier failure.
                versions.resources.remember(error)
    return row


def _cli_rows(
    intake: _CliDirectory,
    provider: str,
    bundles: list[dict[str, object]],
    incomplete: list[dict[str, object]],
) -> None:
    versions = intake.child(provider)
    try:
        for name in versions.names():
            if _STAGE.fullmatch(name) is not None:
                incomplete.append(
                    {
                        "provider": provider,
                        "name": name,
                        "reason": "UNPUBLISHED_INTAKE",
                    }
                )
                continue
            candidate = versions.child(_version(name))
            try:
                bundles.append({**_cli_record(candidate, provider, name), "installed": "UNKNOWN"})
            except BaseException as error:
                intake.resources.remember(error)
                raise
            finally:
                candidate.close()
    except BaseException as error:
        intake.resources.remember(error)
        raise
    finally:
        versions.close()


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

    def _facts(self, bundle_hash: str) -> PlatformFacts | None:
        if self.facts is None:
            return None
        fact_port = self.facts
        native = type(fact_port) is NativeReleasePorts
        if native:
            _native_instance_check(fact_port, self.root)
        try:
            observed = fact_port.observe(bundle_hash)
        except Exception:  # noqa: BLE001 -- Closed port refusal never exposes foreign data.
            raise ReleaseError("FACT_PORT_REFUSED") from None
        if native:
            if self.facts is not fact_port:
                raise ReleaseError("NATIVE_PORT_BINDING_REFUSED")
            _native_instance_check(fact_port, self.root)
        if type(observed) is NativeFactsUnavailable:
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

    def cli_install(self, provider: str, version: str, data: bytes) -> dict[str, object]:
        """Record one CLI bundle for the root installer; never unpack, install or run it."""
        provider, version = _cli_provider(provider), _version(version)
        if type(data) is not bytes or len(data) > rm.MAX_BUNDLE:
            raise ReleaseError("INPUT_LIMIT")
        if len(data) <= len(CLI_GZIP_HEADER) or not data.startswith(CLI_GZIP_HEADER):
            raise ReleaseError("CLI_BUNDLE_REFUSED")
        bundle_hash = rm.digest(data)
        with _cli_session(self.root) as owned, owned.lock():
            intake = _cli_make(owned, CLI_INTAKE)
            try:
                versions = _cli_make(intake, provider)
                try:
                    if version in versions.names():
                        row = _cli_existing(versions, provider, version, bundle_hash)
                        return {**row, "installed": "UNKNOWN", "intake": "ALREADY_RECEIVED"}
                    row = _cli_write(versions, provider, version, data)
                except BaseException as error:
                    owned.resources.remember(error)
                    raise
                else:
                    return {**row, "installed": "UNKNOWN", "intake": "RECEIVED"}
                finally:
                    versions.close()
            except BaseException as error:
                owned.resources.remember(error)
                raise
            finally:
                intake.close()

    def cli_listing(self) -> dict[str, object]:
        """Intake records only; the root side owns installed truth, so it stays UNKNOWN."""
        bundles: list[dict[str, object]] = []
        incomplete: list[dict[str, object]] = []
        with _cli_session(self.root) as owned, owned.lock():
            intake = _cli_child(owned, CLI_INTAKE)
            if intake is not None:
                try:
                    for provider in intake.names():
                        _cli_rows(intake, _cli_provider(provider), bundles, incomplete)
                except BaseException as error:
                    owned.resources.remember(error)
                    raise
                finally:
                    intake.close()
        return {"cli_bundles": bundles, "installed": "UNKNOWN", "incomplete_intake": incomplete}

    def _installed(self, version: str) -> dict[str, object] | None:
        for name, row in _records(self.root):
            if name == version:
                return row if row["state"] == "INSTALLED" and row["version"] == version else None
        return None

    def _admitted(self, version: str, row: dict[str, object]) -> dict[str, object] | None:
        """Root's observed facts and the install-time hash checks, re-run on the release."""
        bundle_hash = _hash(row["bundle_sha256"])
        facts = self._facts(bundle_hash)
        if facts is None:
            return _activation_result("HOLD", "FACTS_UNKNOWN", version)
        if facts.live_authorized:
            return _activation_result("HOLD", "LIVE_HELD", version)
        candidate = self.root.child(version)
        try:
            manifest = rm.parse_manifest(candidate.read(rm.MANIFEST_NAME, rm.MAX_MANIFEST))
            if manifest.spec.version != version:
                raise ReleaseError("RECEIPT_VERSION_REFUSED")
            try:
                rm.check_compatibility(manifest, facts.image, facts.target, dict(facts.schemas))
            except rm.BundleError:
                return _activation_result("REFUSED", "COMPATIBILITY_REFUSED", version)
            self._verify(candidate, manifest, bundle_hash)
            if _binary_hash(candidate) != facts.python_sha256:
                raise ReleaseError("CANDIDATE_INTERPRETER_CHANGED")
            candidate.check()
        finally:
            candidate.close()
        return None

    def activate(self, word: str) -> dict[str, object]:
        """Point ``current`` at one verified INSTALLED release; ``previous`` keeps the old one."""
        version = _version(word)
        if activation_timing() is None:
            return _activation_result("HOLD", "ACTIVATION_TIMING_UNQUALIFIED", version)
        with self.root.lock():
            row = self._installed(version)
            if row is None:
                return _activation_result("REFUSED", "NOT_INSTALLED", version)
            current = _link(self.root, CURRENT)
            if current == version:
                return _activation_result("ACTIVE", "ALREADY_ACTIVE", version)
            held = self._admitted(version, row)
            if held is not None:
                return held
            if current is not None:
                _set_link(self.root, PREVIOUS, current)
            _set_link(self.root, CURRENT, version)
            return _activation_result("ACTIVATED", "VERIFIED", version, current)

    def rollback(self) -> dict[str, object]:
        """Point ``current`` back at ``previous`` under the same checks (schema range included)."""
        if activation_timing() is None:
            return {"state": "HOLD", "reason": "ACTIVATION_TIMING_UNQUALIFIED"}
        with self.root.lock():
            target = _link(self.root, PREVIOUS)
            if target is None:
                return {"state": "REFUSED", "reason": "NO_PREVIOUS"}
            row = self._installed(target)
            if row is None:
                return _activation_result("REFUSED", "NOT_INSTALLED", target)
            current = _link(self.root, CURRENT)
            held = self._admitted(target, row)
            if held is not None:
                return held
            if current is not None and current != target:
                _set_link(self.root, PREVIOUS, current)
            _set_link(self.root, CURRENT, target)
            return _activation_result("ACTIVATED", "ROLLED_BACK", target, current)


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


def _cli_native_result(root: Directory, words: tuple[str, ...]) -> dict[str, object]:
    """Retire actual CLI descriptors before main emits its result."""
    resources = _CliResources()
    resources.hold(root.fd, "root", root)
    result: dict[str, object] = {}
    try:
        receiver = Receiver(root, NativeCommands(), None, None)
        if words[0] == "cli-install":
            result = receiver.cli_install(words[1], words[2], read_bundle(sys.stdin.buffer))
            try:
                native = NativeReleasePorts(root).cli_install(words[1], words[2])
            except (OSError, ValueError):
                result = {**result, "native_reason": "NATIVE_CLI_INSTALL_UNCONFIRMED"}
            else:
                observed = native["observation"]
                if native["state"] == "PASS":
                    measured = _native_cli_installation(observed, words[1], words[2])
                    result = {**result, "state": measured["status"], "installed": measured}
                elif type(observed) is dict and observed.get("status") == "CLI_INSTALL_REFUSED":
                    result = {
                        **result,
                        "state": "CLI_INSTALL_REFUSED",
                        "native_reason": native["reason"],
                        "cleanup_debt": observed["cleanup_debt"],
                    }
                else:
                    result = {**result, "native_reason": "NATIVE_CLI_INSTALL_UNCONFIRMED"}
        else:
            result = receiver.cli_listing()
    except BaseException as error:  # noqa: BLE001 - preserve first failure through root close.
        resources.remember(error)
    finally:
        resources.finish()
    return result


def _command_failure() -> str:
    return '{"state":"REFUSED","reason":"RELEASE_COMMAND_REFUSED"}\n'


def _receiver_result(
    root: Directory, words: tuple[str, ...]
) -> tuple[dict[str, object], NativeReleasePorts | None]:
    """Only the receiver verbs build the native ports; a HOLD verb consumes no port."""
    if words[0] in {"cli-install", "cli-list"}:
        return _cli_native_result(root, words), None
    if words[0] == "activate" or words == ("rollback",):
        if activation_timing() is None:
            # Cheap HOLD before any port: the measured P6S-21 values are still absent.
            return {"state": "HOLD", "reason": "ACTIVATION_TIMING_UNQUALIFIED"}, None
    elif words != ("install",) and words[0] not in {"status", "list", "have"}:
        return {"state": "HOLD", "reason": "NATIVE_RUNTIME_VERB_UNAVAILABLE"}, None
    # The original Root channel supplies only observed metadata; absent schemas stay HOLD.
    ports = NativeReleasePorts(root)
    return _receiver_verb(Receiver(root, NativeCommands(), ports, ports), words), ports


def _receiver_verb(receiver: Receiver, words: tuple[str, ...]) -> dict[str, object]:
    if words == ("install",):
        return receiver.install(read_bundle(sys.stdin.buffer))
    if words[0] in {"status", "list"}:
        return receiver.listing()
    if words[0] == "have":
        return receiver.have(words[1:])
    return receiver.activate(words[1]) if len(words) == PAIR else receiver.rollback()


def _exit_code(state: object) -> int:
    if state == CLI_PENDING or state in {"STAGED", "HOLD"}:
        return 78
    return 1 if state in {"CLI_INSTALL_REFUSED", "REFUSED"} else 0


def main() -> int:
    root = None
    try:
        words = command(os.environ.get("SSH_ORIGINAL_COMMAND", ""))
        root = native_root()
        result, ports = _receiver_result(root, words)
        if ports is not None and ports.last_reason is not None:
            result = {**result, "native_reason": ports.last_reason}
        output = json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n"
        if len(output.encode("utf-8")) > rm.MAX_MANIFEST:
            raise ReleaseError("RESULT_LIMIT")
        sys.stdout.write(output)
    except (OSError, ValueError, subprocess.SubprocessError):
        sys.stdout.write(_command_failure())
        return 78
    else:
        return _exit_code(result.get("state"))
    finally:
        if root is not None and root.fd >= 0:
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


def _native_identity_names(operation: str) -> tuple[str, str, str, str]:
    return (
        ("request_id", "operation", "provider", "version")
        if operation == "cli-install"
        else ("request_id", "operation", "candidate", "bundle_sha256")
    )


def _native_reply(payload: bytes, key: tuple[str, str, str, str]) -> dict[str, object]:
    value = _native_object(payload)
    names = _native_identity_names(key[1])
    expected = (
        _NATIVE_RESPONSE_KEYS
        if key[1] != "cli-install"
        else (_NATIVE_RESPONSE_KEYS - {"candidate", "bundle_sha256"} | {"provider", "version"})
    )
    if (
        set(value) != expected
        or value["format"] != "trader.native-release.v1"
        or tuple(value[name] for name in names) != key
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
        if type(root) is not Directory or root.path != RELEASES:
            raise ReleaseError("NATIVE_ROOT_BINDING_REFUSED")
        root.check()
        self._root = root
        self.last_reason: str | None = None

    def _candidate(self, bundle_sha256: str) -> str:
        _native_instance_check(self)
        _hash(bundle_sha256)
        found = [name for name, row in _records(self.root) if row["bundle_sha256"] == bundle_sha256]
        if len(found) != 1:
            raise ReleaseError("NATIVE_CANDIDATE_BINDING_REFUSED")
        return found[0]

    def _frame(self, fields: dict[str, object], timer: int) -> bytes:  # noqa: C901, PLR0912, PLR0915 -- One physical Root peer/EOF/cleanup exchange.
        _native_instance_check(self)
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
        _native_instance_check(self)
        return bytes(answer)

    def _exchange(self, operation: str, bundle_sha256: str) -> dict[str, object]:
        _native_instance_check(self)
        if operation not in {"observe", "selfcheck"}:
            raise ReleaseError("NATIVE_OPERATION_REFUSED")
        name = self._candidate(bundle_sha256)
        _native_instance_check(self)
        return self._exchange_key((secrets.token_hex(16), operation, name, bundle_sha256))

    def _exchange_key(self, key: tuple[str, str, str, str]) -> dict[str, object]:
        _native_instance_check(self)
        fields: dict[str, object] = dict(zip(_native_identity_names(key[1]), key, strict=True))
        fields["verb"] = "release." + key[1]
        timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
        result: dict[str, object] | None = None
        primary: BaseException | None = None
        try:
            os.timerfd_settime_ns(timer, initial=PROCESS_SECONDS * 1_000_000_000)
            while True:
                payload = self._frame(fields, timer)
                _native_instance_check(self)
                result = _native_reply(payload, key)
                if os.timerfd_gettime_ns(timer)[0] <= 0:
                    raise ReleaseError("NATIVE_DEADLINE_REFUSED")  # noqa: TRY301 -- Retain this first failure through independent native cleanup.
                self.root.check()
                _native_instance_check(self)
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
        _native_instance_check(self)
        return result

    def cli_install(self, provider: str, version: str) -> dict[str, object]:
        _native_instance_check(self)
        provider, version = _cli_provider(provider), _version(version)
        result = self._exchange_key((secrets.token_hex(16), "cli-install", provider, version))
        _native_instance_check(self)
        if result["state"] == "PASS":
            measured = _native_cli_installation(result["observation"], provider, version)
            if result["reason"] != measured["status"]:
                raise ReleaseError("NATIVE_CLI_INSTALL_UNCONFIRMED")
        elif result["state"] == "REFUSED":
            observed = result["observation"]
            if observed is not None and (
                type(observed) is not dict
                or set(observed) != {"provider", "version", "status", "reason", "cleanup_debt"}
                or observed["provider"] != provider
                or observed["version"] != version
                or observed["status"] != "CLI_INSTALL_REFUSED"
                or observed["reason"] != result["reason"]
                or type(observed["cleanup_debt"]) is not bool
            ):
                raise ReleaseError("NATIVE_CLI_INSTALL_UNCONFIRMED")
        else:
            raise ReleaseError("NATIVE_CLI_INSTALL_UNCONFIRMED")
        return result

    def observe(self, bundle_sha256: str) -> object:
        _native_instance_check(self)
        try:
            result = self._exchange("observe", bundle_sha256)
        except (OSError, ValueError):
            _native_instance_check(self)
            self.last_reason = "ROOT_OBSERVATION_UNAVAILABLE"
            return NativeFactsUnavailable(bundle_sha256, self.last_reason)
        _native_instance_check(self)
        return _native_observed_facts(result, bundle_sha256)

    def selfcheck(self, argv: tuple[str, ...], bundle_sha256: str) -> object:
        _native_instance_check(self)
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
        _native_instance_check(self)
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


def _native_cli_installation(observed: object, provider: str, version: str) -> dict[str, object]:
    """Closed measured-install DATA only after the original authenticated Root exchange."""
    if (
        type(observed) is not dict
        or set(observed)
        != {
            "status",
            "provider",
            "version",
            "target_root",
            "tar_sha256",
            "installed_tree_format",
            "installed_tree_sha256",
            "installed_tree_measured",
            "activated",
            "executed",
        }
        or observed["provider"] != provider
        or observed["version"] != version
        or type(observed["status"]) is not str
        or observed["status"] not in {"CLI_TREE_INSTALLED", "CLI_TREE_ALREADY_INSTALLED"}
        or observed["target_root"] != "/data/bin/" + provider + "/" + version
        or observed["installed_tree_format"] != "brain.cli.tree.v1"
        or observed["installed_tree_measured"] is not True
        or observed["activated"] is not False
        or observed["executed"] is not False
        or any(
            type(observed[name]) is not str or re.fullmatch(r"[0-9a-f]{64}", observed[name]) is None
            for name in ("tar_sha256", "installed_tree_sha256")
        )
    ):
        raise ReleaseError("NATIVE_CLI_INSTALL_UNCONFIRMED")
    return observed


def _native_observed_facts(
    result: dict[str, object], bundle_sha256: str
) -> PlatformFacts | NativeFactsUnavailable:
    """Strict metadata projection after the actual Root exchange has authenticated its peer."""
    observed = result["observation"]
    if type(result["reason"]) is not str:
        raise ReleaseError("NATIVE_PARTIAL_FACTS_REFUSED")
    if (
        type(observed) is not dict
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
    ):
        raise ReleaseError("NATIVE_PARTIAL_FACTS_REFUSED")
    rm.image_version(observed["image"])
    _hash(observed["python_sha256"])
    target = observed["target"]
    if type(target) is not dict or set(target) != {"python", "platform"}:
        raise ReleaseError("NATIVE_TARGET_REFUSED")
    parsed_target = rm.Target(target["python"], target["platform"])
    schemas = observed["schemas"]
    if schemas is None:
        if (
            result["state"] != "HOLD"
            or result["reason"]
            not in {
                "SCHEMA_EXPORTS_UNAVAILABLE",
                "ROOT_OBSERVATION_UNAVAILABLE",
            }
            or observed["reason"] != result["reason"]
            or (
                observed["live_authorized"] is not None
                and type(observed["live_authorized"]) is not bool
            )
        ):
            raise ReleaseError("NATIVE_PARTIAL_FACTS_REFUSED")
        return NativeFactsUnavailable(bundle_sha256, result["reason"])
    # P6R-08 first activation: Root proved no Core runs and Core's store is empty, so the exact
    # facts are both schemas 0 (no database yet) and no LIVE authorization (no lva_ can exist).
    bootstrap = result["reason"] == "BOOTSTRAP_EMPTY_STORE"
    reason = "BOOTSTRAP_EMPTY_STORE" if bootstrap else "NATIVE_FACTS_OBSERVED"
    if (
        result["state"] != "PASS"
        or result["reason"] != reason
        or observed["reason"] != reason
        or type(schemas) is not dict
        or set(schemas) != rm.SCHEMAS
        or any(
            type(version) is not int
            or not (version == 0 if bootstrap else 1 <= version <= rm.MAX_SCHEMA)
            for version in schemas.values()
        )
        or type(observed["live_authorized"]) is not bool
        or (bootstrap and observed["live_authorized"] is not False)
    ):
        raise ReleaseError("NATIVE_PARTIAL_FACTS_REFUSED")
    return PlatformFacts(
        observer_uid=0,
        bundle_sha256=bundle_sha256,
        image=observed["image"],
        target=parsed_target,
        schemas=tuple((name, schemas[name]) for name in sorted(rm.SCHEMAS)),
        live_authorized=observed["live_authorized"],
        python_sha256=observed["python_sha256"],
    )


def _native_instance_check(port: object, root: Directory | None = None) -> None:
    if type(port) is not NativeReleasePorts:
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
    directory.check()
    if port.root is not directory:
        raise ReleaseError("NATIVE_ROOT_BINDING_REFUSED")


if __name__ == "__main__":
    raise SystemExit(main())
