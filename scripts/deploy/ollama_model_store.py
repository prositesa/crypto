"""Closed B14 model-store consumer for a future protected Root deployment caller.

No command-line entry or operational approval is provided. The trusted caller owns
server quiescence and fixed-root provisioning. An optional verifier tee writes only
private quarantine; whole-bundle verification precedes every live publication.
"""

from __future__ import annotations

import errno
import fcntl
import hashlib
import json
import os
import re
import secrets
import stat
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

from scripts.deploy import build_ollama_model_bundle as builder
from scripts.deploy import verify_ollama_model_bundle as verifier

if TYPE_CHECKING:
    from collections.abc import Mapping
    from threading import Event

    from trader_domain.clock import Clock

_STORE_ROOT: Final = Path("/data/ollama/models")
_STAGE_ROOT: Final = Path("/data/brain/model-staging")
_OWNER: Final = 1109
_GROUP: Final = 1109
_LEASE_NAME: Final = "store.lease"
_LEASE_RECORD: Final = "operation.json"
_DIRECTORY_MODE: Final = 0o700
_FILE_MODE: Final = 0o600
_CHUNK: Final = 1024 * 1024
_MAX_MEMBERS: Final = 19
_MAX_BUNDLE: Final = 3 * 1024 * 1024 * 1024
_MAX_TAR: Final = 3 * 1024 * 1024 * 1024
_SHA: Final = re.compile(r"[0-9a-f]{64}")
_DIRECTORY_FLAGS: Final = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_FILE_FLAGS: Final = os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK


@dataclass(frozen=True, slots=True)
class ModelBundlePin:
    """External measured identities; constructing a row never grants approval."""

    model: str
    bundle_bytes: int
    bundle_sha256: str
    tar_bytes: int
    tar_sha256: str
    vendor_bytes: int
    vendor_sha256: str


# Root adds a reviewed exact row only after native artifact qualification.
_APPROVED_MODEL_BUNDLES: Final[Mapping[str, ModelBundlePin]] = MappingProxyType({})


@dataclass(frozen=True, slots=True)
class StoredModelFile:
    path: str
    size: int
    sha256: str
    uid: int
    gid: int
    mode: int


@dataclass(frozen=True, slots=True)
class ModelStoreReceipt:
    model: str
    bundle_sha256: str
    tar_sha256: str
    files: tuple[StoredModelFile, ...]
    new_blobs: tuple[str, ...]
    existing_blobs: tuple[str, ...]
    manifest_state: str
    installed_layout_measured: bool = True
    loaded: bool = False
    executed: bool = False


class ModelStoreError(ValueError):
    """Closed refusal plus bounded owned-residue facts; no foreign exception text."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code
        self.residue: tuple[str, ...] = ()
        self.publication_state = "NOT_PUBLISHED"


@dataclass(slots=True)
class _StageFile:
    name: str
    member: str
    size: int
    digest: str
    identity: tuple[int, int]


@dataclass(slots=True)
class _Run:
    descriptors: list[int] = field(default_factory=list)
    files: list[_StageFile] = field(default_factory=list)
    stage_name: str | None = None
    stage_identity: tuple[int, int] | None = None
    stage_parent: int | None = None
    stage_fd: int | None = None
    attempted: list[str] = field(default_factory=list)
    directories: list[tuple[int, str, tuple[int, int]]] = field(default_factory=list)
    publication_state: str = "NOT_PUBLISHED"
    unobserved: list[str] = field(default_factory=list)
    lease_parent: int | None = None
    lease_fd: int | None = None
    lease_identity: tuple[int, int] | None = None
    lease_record_identity: tuple[int, int] | None = None

    def hold(self, descriptor: int) -> int:
        self.descriptors.append(descriptor)
        return descriptor


def _inode(details: os.stat_result) -> tuple[int, int]:
    return details.st_dev, details.st_ino


def _identity(details: os.stat_result) -> tuple[int, ...]:
    return (
        details.st_dev,
        details.st_ino,
        details.st_mode,
        details.st_uid,
        details.st_gid,
        details.st_nlink,
        details.st_size,
        details.st_mtime_ns,
        details.st_ctime_ns,
    )


def _approved(model: object, expected: object) -> ModelBundlePin:
    if type(model) is not str or model not in builder.MODELS:
        raise ModelStoreError("MODEL_NOT_APPROVED")
    if (
        type(expected) is not ModelBundlePin
        or type(expected.model) is not str
        or expected.model != model
    ):
        raise ModelStoreError("MODEL_PIN")
    bundle_limit, tar_limit = _MAX_BUNDLE, _MAX_TAR
    if model == builder.GEMMA_MODEL:
        # Only a trusted measured approval supplies Gemma's exact streaming limits.
        # The operational table stays empty until the actual whole bundle is qualified.
        measured = _APPROVED_MODEL_BUNDLES.get(model)
        if measured is None or measured != expected:
            raise ModelStoreError("MODEL_NOT_APPROVED")
        if (
            type(expected.bundle_bytes) is not int
            or type(expected.tar_bytes) is not int
            or not 0 < expected.bundle_bytes <= builder.MAX_JSON_INTEGER
            or not 0 < expected.tar_bytes <= builder.MAX_JSON_INTEGER
            or expected.tar_bytes % verifier.RECORD
        ):
            raise ModelStoreError("MODEL_PIN")
        bundle_limit, tar_limit = measured.bundle_bytes, measured.tar_bytes
    for size, digest, maximum in (
        (expected.bundle_bytes, expected.bundle_sha256, bundle_limit),
        (expected.tar_bytes, expected.tar_sha256, tar_limit),
        (expected.vendor_bytes, expected.vendor_sha256, 65536),
    ):
        if (
            type(size) is not int
            or not 0 < size <= maximum
            or type(digest) is not str
            or _SHA.fullmatch(digest) is None
        ):
            raise ModelStoreError("MODEL_PIN")
    if _APPROVED_MODEL_BUNDLES.get(model) != expected:
        raise ModelStoreError("MODEL_NOT_APPROVED")
    row = builder._row(model)  # noqa: SLF001 - shared closed parser pin, not caller metadata.
    if (row.manifest_bytes, row.manifest_sha256) != (expected.vendor_bytes, expected.vendor_sha256):
        raise ModelStoreError("MODEL_PIN")
    return expected


class _Deadline:
    def __init__(self, clock: Clock, deadline: int, cancelled: Event | None) -> None:
        if type(deadline) is not int or deadline < 0:
            raise ModelStoreError("DEADLINE")
        self.clock, self.deadline, self.cancelled = clock, deadline, cancelled
        self.previous: int | None = None
        self.check()

    def check(self) -> None:
        if self.cancelled is not None and self.cancelled.is_set():
            raise ModelStoreError("CANCELLED")
        now = self.clock.monotonic_ns()
        if type(now) is not int or (self.previous is not None and now < self.previous):
            raise ModelStoreError("CLOCK")
        self.previous = now
        if now >= self.deadline:
            raise ModelStoreError("DEADLINE")


def _directory(descriptor: int, uid: int, gid: int, mode: int) -> None:
    info = os.fstat(descriptor)
    if not stat.S_ISDIR(info.st_mode) or (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) != (
        uid,
        gid,
        mode,
    ):
        raise ModelStoreError("DIRECTORY")


def _fixed_root(path: Path, uid: int, gid: int, run: _Run) -> int:
    descriptor = run.hold(os.open("/", _DIRECTORY_FLAGS))
    for index, part in enumerate(path.parts[1:]):
        info = os.fstat(descriptor)
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ModelStoreError("ANCESTOR")
        following = run.hold(os.open(part, _DIRECTORY_FLAGS, dir_fd=descriptor))
        if index == len(path.parts) - 2:
            _directory(following, uid, gid, _DIRECTORY_MODE)
        descriptor = following
    return descriptor


def _source(source_fd: int, pin: ModelBundlePin, run: _Run) -> tuple[int, tuple[int, ...]]:
    if type(source_fd) is not int or source_fd < 0:
        raise ModelStoreError("SOURCE")
    descriptor = run.hold(os.dup(source_fd))
    os.set_inheritable(descriptor, False)  # noqa: FBT003 - positional-only stdlib API.
    info = os.fstat(descriptor)
    if (
        fcntl.fcntl(descriptor, fcntl.F_GETFL) & os.O_ACCMODE != os.O_RDONLY
        or not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or info.st_size != pin.bundle_bytes
    ):
        raise ModelStoreError("SOURCE")
    return descriptor, _identity(info)


def _write(descriptor: int, data: memoryview, deadline: _Deadline) -> None:
    while data:
        deadline.check()
        count = os.write(descriptor, data[:_CHUNK])
        if count <= 0:
            raise ModelStoreError("WRITE")
        data = data[count:]


def _claim_lease(parent: int, pin: ModelBundlePin, deadline: _Deadline, run: _Run) -> None:
    """Claim one durable operation directory; an interrupted lease is never stolen.

    Atomic mkdir excludes other installers without holding a mutex during I/O.
    The caller still quiesces every ai-local writer for the whole transaction.
    """
    deadline.check()
    run.unobserved.append("STORE_LEASE_CLAIM_UNKNOWN")
    try:
        os.mkdir(_LEASE_NAME, _DIRECTORY_MODE, dir_fd=parent)
    except FileExistsError:
        run.unobserved.pop()
        raise ModelStoreError("STORE_BUSY") from None
    run.lease_parent = parent
    run.lease_identity = _inode(os.stat(_LEASE_NAME, dir_fd=parent, follow_symlinks=False))
    run.unobserved.pop()
    lease = run.hold(os.open(_LEASE_NAME, _DIRECTORY_FLAGS, dir_fd=parent))
    run.lease_fd = lease
    if _inode(os.fstat(lease)) != run.lease_identity:
        raise ModelStoreError("LEASE_IDENTITY")
    _directory(lease, 0, 0, _DIRECTORY_MODE)
    run.unobserved.append("STORE_LEASE_RECORD_CLAIM_UNKNOWN")
    marker = run.hold(
        os.open(
            _LEASE_RECORD,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | _FILE_FLAGS,
            _FILE_MODE,
            dir_fd=lease,
        )
    )
    info = os.fstat(marker)
    run.lease_record_identity = _inode(info)
    run.unobserved.pop()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ModelStoreError("LEASE_IDENTITY")
    raw = (
        json.dumps(
            {
                "format": "trader.ollama-model-store-lease.v1",
                "state": "IN_PROGRESS",
                "model": pin.model,
                "bundle_sha256": pin.bundle_sha256,
                "tar_sha256": pin.tar_sha256,
                "token": secrets.token_hex(16),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("ascii")
    _write(marker, memoryview(raw), deadline)
    os.fsync(marker)
    os.fsync(lease)
    os.fsync(parent)


def _release_lease(run: _Run) -> list[str]:
    if run.lease_parent is None:
        return []
    try:
        if (
            run.lease_fd is None
            or _inode(os.stat(_LEASE_NAME, dir_fd=run.lease_parent, follow_symlinks=False))
            != run.lease_identity
            or _inode(os.fstat(run.lease_fd)) != run.lease_identity
        ):
            return ["STORE_LEASE_CHANGED"]
        if run.lease_record_identity is not None:
            if (
                _inode(os.stat(_LEASE_RECORD, dir_fd=run.lease_fd, follow_symlinks=False))
                != run.lease_record_identity
            ):
                return ["STORE_LEASE_RECORD_CHANGED"]
            os.unlink(_LEASE_RECORD, dir_fd=run.lease_fd)
        os.rmdir(_LEASE_NAME, dir_fd=run.lease_parent)
        os.fsync(run.lease_parent)
    except BaseException:  # noqa: BLE001 - preserve primary and durable admission debt.
        return ["STORE_LEASE_REMAINS"]
    return []


class _QuarantineSink:
    def __init__(self, run: _Run, deadline: _Deadline) -> None:
        self.run, self.deadline = run, deadline
        self.current: int | None = None
        self.expected = 0
        self.written = 0
        self.member = ""
        self.name = ""
        self.digest = hashlib.sha256()

    def begin(self, name: str, size: int) -> None:
        self.deadline.check()
        if (
            self.current is not None
            or self.run.stage_fd is None
            or len(self.run.files) >= _MAX_MEMBERS
        ):
            raise ModelStoreError("STAGE_STATE")
        self.name = "m" + str(len(self.run.files)).zfill(2)
        self.member, self.expected, self.written = name, size, 0
        self.digest = hashlib.sha256()
        self.run.unobserved.append("STAGE_FILE:" + self.name)
        self.current = self.run.hold(
            os.open(
                self.name,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | _FILE_FLAGS,
                _FILE_MODE,
                dir_fd=self.run.stage_fd,
            )
        )
        info = os.fstat(self.current)
        self.run.files.append(_StageFile(self.name, name, size, "", _inode(info)))
        self.run.unobserved.pop()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ModelStoreError("STAGE_STATE")
        os.fchmod(self.current, _FILE_MODE)

    def write(self, data: memoryview) -> None:
        if self.current is None or self.written + len(data) > self.expected:
            raise ModelStoreError("STAGE_STATE")
        _write(self.current, data, self.deadline)
        self.digest.update(data)
        self.written += len(data)

    def end(self, record: verifier._Record) -> None:
        if (
            self.current is None
            or self.member != record.name
            or self.written != record.size
            or self.digest.hexdigest() != record.sha256
        ):
            raise ModelStoreError("STAGE_STATE")
        self.deadline.check()
        os.fsync(self.current)
        self.run.files[-1].digest = record.sha256
        # Keep the descriptor owned until transaction cleanup, including close failure.
        self.current = None


def _hash_file(
    parent: int, name: str, size: int, digest: str, uid: int, gid: int, deadline: _Deadline
) -> tuple[int, int]:
    descriptor = os.open(name, os.O_RDONLY | _FILE_FLAGS, dir_fd=parent)
    primary: BaseException | None = None
    try:
        return _hash_open_file(descriptor, parent, name, size, digest, (uid, gid), deadline)
    except BaseException as exc:
        primary = exc
        raise
    finally:
        try:
            os.close(descriptor)
        except BaseException:  # noqa: BLE001 - preserve original failure/cancellation on close.
            if primary is not None:
                primary.add_note("MODEL_STORE_FILE_CLOSE_UNKNOWN")
            else:
                raise ModelStoreError("CLOSE") from None


def _hash_open_file(
    descriptor: int,
    parent: int,
    name: str,
    size: int,
    digest: str,
    owner: tuple[int, int],
    deadline: _Deadline,
) -> tuple[int, int]:
    before = os.fstat(descriptor)
    if (
        not stat.S_ISREG(before.st_mode)
        or before.st_nlink != 1
        or (before.st_uid, before.st_gid, stat.S_IMODE(before.st_mode), before.st_size)
        != (*owner, _FILE_MODE, size)
    ):
        raise ModelStoreError("FILE_IDENTITY")
    actual, count = hashlib.sha256(), 0
    while count < size:
        deadline.check()
        chunk = os.read(descriptor, min(_CHUNK, size - count))
        if not chunk:
            raise ModelStoreError("FILE_IDENTITY")
        actual.update(chunk)
        count += len(chunk)
    if (
        os.read(descriptor, 1)
        or actual.hexdigest() != digest
        or _identity(os.fstat(descriptor)) != _identity(before)
        or _identity(os.stat(name, dir_fd=parent, follow_symlinks=False)) != _identity(before)
    ):
        raise ModelStoreError("FILE_IDENTITY")
    os.fsync(descriptor)
    return _inode(before)


def _child(parent: int, name: str, run: _Run) -> int:
    run.unobserved.append("STORE_DIRECTORY:" + name)
    try:
        os.mkdir(name, _DIRECTORY_MODE, dir_fd=parent)
    except FileExistsError:
        run.unobserved.pop()
    else:
        # The owning role can write these directories only after publication.
        child = run.hold(os.open(name, _DIRECTORY_FLAGS, dir_fd=parent))
        run.directories.append((parent, name, _inode(os.fstat(child))))
        run.unobserved.pop()
        os.fchown(child, _OWNER, _GROUP)
        os.fchmod(child, _DIRECTORY_MODE)
        os.fsync(child)
        os.fsync(parent)
        _directory(child, _OWNER, _GROUP, _DIRECTORY_MODE)
        return child
    child = run.hold(os.open(name, _DIRECTORY_FLAGS, dir_fd=parent))
    _directory(child, _OWNER, _GROUP, _DIRECTORY_MODE)
    return child


def _publish(
    stage: int, entry: _StageFile, parent: int, name: str, path: str, run: _Run, deadline: _Deadline
) -> bool:
    deadline.check()
    try:
        os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        pass
    else:
        _hash_file(parent, name, entry.size, entry.digest, _OWNER, _GROUP, deadline)
        os.fsync(parent)
        if path.startswith("manifests/"):
            run.publication_state = "MANIFEST_DURABLE"
        return False
    run.attempted.append(path)
    if path.startswith("manifests/"):
        run.publication_state = "MANIFEST_PUBLICATION_ATTEMPTED"
    # link is atomic no-replace. EXDEV is a hard refusal, never a copy/rename fallback.
    os.link(entry.name, name, src_dir_fd=stage, dst_dir_fd=parent, follow_symlinks=False)
    if path.startswith("manifests/"):
        run.publication_state = "MANIFEST_VISIBLE_DURABILITY_UNKNOWN"
    linked = os.stat(name, dir_fd=parent, follow_symlinks=False)
    if _inode(linked) != entry.identity:
        raise ModelStoreError("PUBLISH_IDENTITY")
    os.unlink(entry.name, dir_fd=stage)
    os.fsync(parent)
    if path.startswith("manifests/"):
        run.publication_state = "MANIFEST_DURABLE"
    return True


def _remove_stage(run: _Run) -> list[str]:
    failures: list[str] = []
    if run.stage_fd is not None:
        for entry in run.files:
            try:
                info = os.stat(entry.name, dir_fd=run.stage_fd, follow_symlinks=False)
                if _inode(info) != entry.identity or not stat.S_ISREG(info.st_mode):
                    failures.append("STAGE_FILE_CHANGED")
                else:
                    os.unlink(entry.name, dir_fd=run.stage_fd)
            except FileNotFoundError:
                pass
            except BaseException:  # noqa: BLE001 - attempt every owned cleanup before raising primary.
                failures.append("STAGE_FILE_REMAINS")
    if run.stage_name is not None and run.stage_parent is not None:
        try:
            info = os.stat(run.stage_name, dir_fd=run.stage_parent, follow_symlinks=False)
            if _inode(info) != run.stage_identity:
                failures.append("STAGE_DIRECTORY_CHANGED")
            else:
                os.rmdir(run.stage_name, dir_fd=run.stage_parent)
                os.fsync(run.stage_parent)
        except BaseException:  # noqa: BLE001 - retain primary and expose incomplete retirement.
            failures.append("STAGE_DIRECTORY_REMAINS")
    return failures


def _remove_empty_live_directories(run: _Run) -> list[str]:
    failures: list[str] = []
    for parent, name, identity in reversed(run.directories):
        try:
            if _inode(os.stat(name, dir_fd=parent, follow_symlinks=False)) != identity:
                failures.append("STORE_DIRECTORY_CHANGED")
            else:
                os.rmdir(name, dir_fd=parent)
                os.fsync(parent)
        except OSError as exc:
            if exc.errno != errno.ENOTEMPTY:
                failures.append("STORE_DIRECTORY_REMAINS")
        except BaseException:  # noqa: BLE001 - attempt all known directories and preserve primary.
            failures.append("STORE_DIRECTORY_REMAINS")
    return failures


def _retire(run: _Run, primary: BaseException | None) -> None:
    failures = list(run.unobserved)
    failures.extend(_remove_stage(run))
    if primary is not None:
        failures.extend(_remove_empty_live_directories(run))
    uncertain = run.publication_state in {
        "MANIFEST_PUBLICATION_ATTEMPTED",
        "MANIFEST_VISIBLE_DURABILITY_UNKNOWN",
    }
    if failures or uncertain:
        if run.lease_parent is not None:
            failures.append("STORE_LEASE_RETAINED")
    else:
        failures.extend(_release_lease(run))
    for descriptor in reversed(run.descriptors):
        try:
            os.close(descriptor)
        except BaseException:  # noqa: BLE001 - never let first close failure abandon other FDs.
            failures.append("FD_CLOSE_UNKNOWN")
    if failures:
        if isinstance(primary, ModelStoreError):
            primary.residue = tuple(failures + run.attempted)
        if primary is not None:
            primary.add_note("MODEL_STORE_CLEANUP_UNCONFIRMED:" + ",".join(failures))
        else:
            error = ModelStoreError("CLEANUP")
            error.residue = tuple(failures + run.attempted)
            error.publication_state = run.publication_state
            raise error


def _prepare_files(
    stage: int, run: _Run, verified: verifier._Verified, deadline: _Deadline
) -> tuple[dict[str, _StageFile], list[str]]:
    entries = {entry.member: entry for entry in run.files}
    wanted = [verifier._blob_member(blob) for blob in verified.blobs]  # noqa: SLF001
    wanted.append(verified.vendor_member)
    for member in wanted:
        deadline.check()
        entry = entries[member]
        fd = run.hold(os.open(entry.name, os.O_RDONLY | _FILE_FLAGS, dir_fd=stage))
        info = os.fstat(fd)
        if (
            _inode(info) != entry.identity
            or not stat.S_ISREG(info.st_mode)
            or (info.st_uid, info.st_gid, info.st_nlink, info.st_size) != (0, 0, 1, entry.size)
        ):
            raise ModelStoreError("STAGE_IDENTITY")
        os.fchown(fd, _OWNER, _GROUP)
        os.fchmod(fd, _FILE_MODE)
        os.fsync(fd)
    return entries, wanted


def _install(
    source_fd: int, pin: ModelBundlePin, deadline: _Deadline, run: _Run
) -> ModelStoreReceipt:
    if os.geteuid() != 0:
        raise ModelStoreError("NOT_ROOT")
    descriptor, source_identity = _source(source_fd, pin, run)
    store = _fixed_root(_STORE_ROOT, _OWNER, _GROUP, run)
    parent = _fixed_root(_STAGE_ROOT, 0, 0, run)
    _claim_lease(parent, pin, deadline, run)
    name = "stage-" + secrets.token_hex(16)
    run.stage_name, run.stage_parent = name, parent
    run.unobserved.append("STAGE_DIRECTORY:" + name)
    os.mkdir(name, _DIRECTORY_MODE, dir_fd=parent)
    run.stage_identity = _inode(os.stat(name, dir_fd=parent, follow_symlinks=False))
    run.unobserved.pop()
    stage = run.hold(os.open(name, _DIRECTORY_FLAGS, dir_fd=parent))
    run.stage_fd = stage
    _directory(stage, 0, 0, _DIRECTORY_MODE)
    if _inode(os.fstat(stage)) != run.stage_identity:
        raise ModelStoreError("STAGE_IDENTITY")
    sink = _QuarantineSink(run, deadline)
    streamed, verified = verifier._verify_held_bundle(  # noqa: SLF001 - private closed consumer.
        descriptor,
        verifier._StreamBounds(pin.bundle_bytes, pin.tar_bytes),  # noqa: SLF001 - private tee bound.
        sink,
        deadline.check,
    )
    if _identity(os.fstat(descriptor)) != source_identity:
        raise ModelStoreError("SOURCE_CHANGED")
    if (streamed.bundle_sha256, streamed.tar_sha256, verified.row.model) != (
        pin.bundle_sha256,
        pin.tar_sha256,
        pin.model,
    ):
        raise ModelStoreError("BUNDLE_IDENTITY")
    entries, wanted = _prepare_files(stage, run, verified, deadline)
    blobs = _child(store, "blobs", run)
    manifest_path = verified.vendor_member.removeprefix(builder.ARTIFACT_DIRECTORY + "/")
    # The shared verifier already validated this closed model's original namespace.
    manifest_parts = manifest_path.split("/")
    model_dir = store
    for part in manifest_parts[:-1]:
        model_dir = _child(model_dir, part, run)
    tag = manifest_parts[-1]
    new: list[str] = []
    existing: list[str] = []
    measured: list[StoredModelFile] = []
    for member in wanted:
        entry = entries[member]
        is_manifest = member == verified.vendor_member
        leaf = tag if is_manifest else member.rsplit("/", 1)[1]
        destination = model_dir if is_manifest else blobs
        path = manifest_path if is_manifest else "blobs/" + leaf
        created = _publish(stage, entry, destination, leaf, path, run, deadline)
        if not is_manifest:
            (new if created else existing).append(path)
        measured.append(StoredModelFile(path, entry.size, entry.digest, _OWNER, _GROUP, _FILE_MODE))
    return ModelStoreReceipt(
        pin.model,
        pin.bundle_sha256,
        pin.tar_sha256,
        tuple(measured),
        tuple(new),
        tuple(existing),
        "VERIFIED",
    )


def install_model_bundle(
    source_fd: int,
    *,
    model: str,
    expected: ModelBundlePin,
    clock: Clock,
    deadline_monotonic_ns: int,
    cancelled: Event | None = None,
) -> ModelStoreReceipt:
    """Consume only a Root-approved bundle into fixed roots; no caller path or sink.

    The trusted caller must keep the Ollama server and every other store writer
    quiescent until this synchronous call has finished and retirement is confirmed.
    The receipt is a point-in-time storage measurement, never runtime acceptance.
    """
    pin = _approved(model, expected)
    deadline = _Deadline(clock, deadline_monotonic_ns, cancelled)
    run = _Run()
    primary: BaseException | None = None
    try:
        return _install(source_fd, pin, deadline, run)
    except (builder.QualificationError, verifier.StreamAdmissionError) as exc:
        error = ModelStoreError("BUNDLE_REFUSED")
        error.residue = tuple(run.attempted)
        error.publication_state = run.publication_state
        primary = error
        raise error from exc
    except OSError as exc:
        error = ModelStoreError("IO")
        error.residue = tuple(run.attempted)
        error.publication_state = run.publication_state
        primary = error
        raise error from exc
    except BaseException as exc:
        primary = exc
        exc.add_note("MODEL_STORE_PUBLICATION_STATE:" + run.publication_state)
        for attempted in run.attempted:
            exc.add_note("MODEL_STORE_PUBLISHED_OR_ATTEMPTED:" + attempted)
        if isinstance(exc, ModelStoreError):
            exc.residue = tuple(run.attempted)
            exc.publication_state = run.publication_state
        raise
    finally:
        _retire(run, primary)
