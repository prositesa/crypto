# IMAGE is a standalone, stdlib-only script namespace.
# ruff: noqa: INP001
"""Core operation context and root-owned per-account HOME custody (Brain171/AMD6).

The native root composition supplies its actual kernel measurement owner. A Core
context is public, protected routing DATA, never a credential, approval or login
result. Only the leased helper may provision/claim it. Claims are durable and
one-shot, including after a worker crash: uncertainty never becomes a retry.
"""

from __future__ import annotations

import ctypes
import errno
import fcntl
import hashlib
import json
import os
import re
import secrets
import stat
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Final, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Mapping

    from deploy.router import brain_account_operations as operations
    from deploy.router.brain_root_policy import RootPolicy

CONTEXT_ROOT: Final = Path("/run/trader-brain-context")
CATALOG_ROOT: Final = Path("/data/brain/account-homes")
HOME_ROOT: Final = Path("/home/ai")
LEASE_ROOT: Final = Path("/run/brain/calls")
CONTEXT_CAP: Final = 8192
STAGING_CEILING_NS: Final = 300000 * 1_000_000
_CORE: Final = 1001
_ATTESTD: Final = 1120
_MAX_INTEGER: Final = 2**63 - 1
_MOUNT_CAP: Final = 1024 * 1024
_DIGEST: Final = re.compile(r"[0-9a-f]{64}")
_ACCOUNT: Final = re.compile(r"acc_[0-9A-HJKMNP-TV-Z]{26}")
_CALL: Final = re.compile(r"cal_[0-9A-HJKMNP-TV-Z]{26}")
_SESSION: Final = re.compile(r"sgn_[0-9A-HJKMNP-TV-Z]{26}")
_EPISODE: Final = re.compile(r"epi_[0-9A-HJKMNP-TV-Z]{26}")
_BOOT: Final = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_TIME: Final = re.compile(r"(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)")
_NONCE: Final = re.compile(r"[0-9a-f]{32}")
_MODEL: Final = re.compile(r"[\x21-\x7e]{1,128}")
_UIDS: Final = {
    "claude_cli": 1101,
    "agy_cli": 1102,
    "codex_cli": 1103,
    "grok_cli": 1104,
    "copilot_cli": 1105,
    "kimi_cli": 1106,
    "vibe_cli": 1107,
    "ollama": 1109,
}
_KINDS: Final = frozenset(
    {
        "FINAL",
        "RISK",
        "BULL",
        "BEAR",
        "ARMING",
        "DRILL_CONSENT",
        "CODE_REVIEW",
        "FORECASTER",
        "ADVISOR",
        "PROBE",
    }
)
_CALL_FIELDS: Final = frozenset(
    {
        "format",
        "call_id",
        "call_payload_sha256",
        "provider_id",
        "runner_uid",
        "account_id",
        "kind",
        "model",
        "episode_id",
        "boot_id",
        "time_namespace",
        "issued_mono_ns",
        "expires_mono_ns",
        "start_nonce",
        "request_sha256",
        "dispatch_record_hash",
        "invocation_record_hash",
    }
)
_LOGIN_FIELDS: Final = frozenset(
    {
        "format",
        "provider_id",
        "runner_uid",
        "account_id",
        "core_signin_session_id",
        "account_add_record_hash",
        "signin_admin_record_hash",
        "boot_id",
        "time_namespace",
        "issued_mono_ns",
        "expires_mono_ns",
        "start_nonce",
    }
)
_STATUS_FIELDS: Final = frozenset(
    {
        "format",
        "purpose",
        "operation_id",
        "provider_id",
        "runner_uid",
        "account_id",
        "core_signin_session_id",
        "account_add_record_hash",
        "signin_admin_record_hash",
        "boot_id",
        "time_namespace",
        "issued_mono_ns",
        "expires_mono_ns",
        "start_nonce",
    }
)
_CURRENT_STATUS_FIELDS: Final = frozenset(
    {
        "format",
        "purpose",
        "provider_id",
        "runner_uid",
        "account_id",
        "account_add_record_hash",
        "activation_record_hash",
        "context_generation",
        "start_nonce",
        "boot_id",
        "time_namespace",
        "issued_mono_ns",
        "expires_mono_ns",
        "stable_installation_sha256",
        "observed_installation_sha256",
        "operation_id",
    }
)
_CATALOG_FIELDS: Final = frozenset({"format", "provider_id", "account_id", "cli_uid", "chain"})
_IDENTITY_PARTS: Final = 2
_CHAIN_LENGTH: Final = 4
_IMMUTABLE_MODE: Final = 0o444
_LOCK_MODE: Final = 0o600
_MIN_MOUNT_COLUMNS: Final = 6


class AccountError(ValueError):
    """Closed metadata/context refusal; never includes caller or credential bytes."""


class AccountHeldError(AccountError):
    """A genuine operation, kernel measurement or registered HOME is unavailable."""


def require_root() -> None:
    if (
        sys.platform != "linux"
        or os.getresuid() != (0, 0, 0)
        or os.getresgid() != (0, 0, 0)
        or threading.current_thread() is not threading.main_thread()
        or threading.active_count() != 1
    ):
        raise AccountHeldError("ACCOUNT_ROOT_IDENTITY_REQUIRED")


@dataclass(frozen=True, slots=True)
class KernelStamp:
    boot_id: str
    time_namespace: str
    monotonic_ns: int

    def __post_init__(self) -> None:
        if (
            type(self.boot_id) is not str
            or _BOOT.fullmatch(self.boot_id) is None
            or type(self.time_namespace) is not str
            or _TIME.fullmatch(self.time_namespace) is None
            or type(self.monotonic_ns) is not int
            or not 0 <= self.monotonic_ns <= _MAX_INTEGER
        ):
            raise AccountHeldError("ACCOUNT_KERNEL_MEASUREMENT_REFUSED")


class MeasurementOwner(Protocol):
    """Fixed trusted IMAGE adapter; measures its own native kernel, never a request."""

    def measure(self) -> KernelStamp: ...


class PeerMeasurementOwner(MeasurementOwner, Protocol):
    """The ROOT adapter additionally supplies genuine native peer observation."""

    def observe_peer(self, pid: int, uid: int, gid: int) -> PeerKernelStamp: ...


class PeerMeasurementOperation(Protocol):
    closed: bool

    @property
    def descriptors(self) -> tuple[int, ...]: ...
    def abort(self) -> None: ...
    def poll(self) -> PeerKernelStamp | None: ...


@dataclass(frozen=True, slots=True)
class PeerKernelStamp:
    """Actual native IMAGE peer observation, never an IPC-selected namespace."""

    boot_id: str
    time_namespace: str
    monotonic_ns: int
    peer_pid: int
    peer_uid: int
    peer_start_ticks: int
    peer_proc_dev: int
    peer_proc_ino: int
    peer_ns_dev: int
    peer_ns_ino: int

    def __post_init__(self) -> None:
        KernelStamp(self.boot_id, self.time_namespace, self.monotonic_ns)
        positive = (self.peer_pid, self.peer_start_ticks, self.peer_proc_ino, self.peer_ns_ino)
        devices = (self.peer_proc_dev, self.peer_ns_dev)
        if (
            type(self.peer_uid) is not int
            or self.peer_uid != _ATTESTD
            or any(type(value) is not int or not 0 < value <= _MAX_INTEGER for value in positive)
            or any(type(value) is not int or not 0 <= value <= _MAX_INTEGER for value in devices)
        ):
            raise AccountHeldError("ACCOUNT_PEER_KERNEL_MEASUREMENT_REFUSED")


@dataclass(frozen=True, slots=True)
class AccountContext:
    provider: str
    account_id: str
    mode: str
    kind: str
    model: str
    reference: str
    sha256: str
    raw: bytes
    values: Mapping[str, object]

    @property
    def operation_id(self) -> str:
        if self.mode == "CALL" and self.kind == "STATUS":
            return cast("str", self.values["operation_id"])
        name = "core_signin_session_id" if self.mode == "LOGIN" else "call_id"
        return cast("str", self.values[name])


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in items:
        if key in result:
            raise AccountError("ACCOUNT_DUPLICATE_FIELD")
        result[key] = value
    return result


def _no_float(_value: str) -> object:
    raise AccountError("ACCOUNT_NUMBER_REFUSED")


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    ).encode("ascii")


def _object(raw: bytes) -> dict[str, object]:
    if type(raw) is not bytes or not 0 < len(raw) <= CONTEXT_CAP or not raw.isascii():
        raise AccountError("ACCOUNT_CONTEXT_SIZE_REFUSED")
    try:
        value: object = json.loads(
            raw, object_pairs_hook=_pairs, parse_float=_no_float, parse_constant=_no_float
        )
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise AccountError("ACCOUNT_CONTEXT_JSON_REFUSED") from None
    if type(value) is not dict or _canonical(value) != raw:
        raise AccountError("ACCOUNT_CONTEXT_CANONICAL_REQUIRED")
    return cast("dict[str, object]", value)


def _text(value: object, pattern: re.Pattern[str]) -> str:
    if type(value) is not str or pattern.fullmatch(value) is None:
        raise AccountError("ACCOUNT_CONTEXT_FIELD_REFUSED")
    return value


def _operation_reference(
    row: dict[str, object], provider: str, mode: str, kind: str, model: str
) -> str:
    if mode == "LOGIN":
        _text(row["core_signin_session_id"], _SESSION)
        for name in ("account_add_record_hash", "signin_admin_record_hash"):
            _text(row[name], _DIGEST)
        if kind or model:
            raise AccountError("ACCOUNT_LOGIN_FIELDS_REFUSED")
        return "login/" + provider + ".json"
    if mode == "CALL" and kind == "STATUS":
        if model or row["purpose"] != "POST_SIGNIN_STATUS":
            raise AccountError("ACCOUNT_STATUS_FIELDS_REFUSED")
        operation = _text(row["operation_id"], _DIGEST)
        _text(row["core_signin_session_id"], _SESSION)
        for name in ("account_add_record_hash", "signin_admin_record_hash"):
            _text(row[name], _DIGEST)
        identity = {
            "format": "brain.post-signin-status-id.v1",
            **{
                name: row[name]
                for name in (
                    "provider_id",
                    "account_id",
                    "core_signin_session_id",
                    "signin_admin_record_hash",
                    "start_nonce",
                )
            },
        }
        if hashlib.sha256(_canonical(identity)[:-1]).hexdigest() != operation:
            raise AccountError("ACCOUNT_STATUS_OPERATION_REFUSED")
        return "status/" + provider + ".json"
    call_id = _text(row["call_id"], _CALL)
    payload = _text(row["call_payload_sha256"], _DIGEST)
    _text(row["model"], _MODEL)
    if row["kind"] != kind or row["model"] != model:
        raise AccountError("ACCOUNT_CALL_FIELDS_REFUSED")
    if row["episode_id"] is not None:
        _text(row["episode_id"], _EPISODE)
    for name in ("request_sha256", "dispatch_record_hash", "invocation_record_hash"):
        _text(row[name], _DIGEST)
    return "calls/" + call_id + "." + payload + ".json"


def _current_status_reference(row: dict[str, object], provider: str, model: str) -> str:
    """Independent DATA grammar; existing AccountHomes supplies all native custody."""
    if model or row["purpose"] not in ("STARTUP", "VERIFIED_VERSION"):
        raise AccountError("ACCOUNT_CURRENT_STATUS_FIELDS_REFUSED")
    generation = row["context_generation"]
    if type(generation) is not int or not 1 <= generation <= _MAX_INTEGER:
        raise AccountError("ACCOUNT_CURRENT_STATUS_GENERATION_REFUSED")
    operation = _text(row["operation_id"], _DIGEST)
    for name in (
        "account_add_record_hash",
        "activation_record_hash",
        "stable_installation_sha256",
        "observed_installation_sha256",
    ):
        _text(row[name], _DIGEST)
    identity = {
        "format": "brain.current-account-status/v1",
        "provider": provider,
        **{
            name: row[name]
            for name in (
                "purpose",
                "account_id",
                "account_add_record_hash",
                "activation_record_hash",
                "context_generation",
                "start_nonce",
                "boot_id",
                "time_namespace",
                "stable_installation_sha256",
            )
        },
    }
    if hashlib.sha256(_canonical(identity)[:-1]).hexdigest() != operation:
        raise AccountError("ACCOUNT_CURRENT_STATUS_OPERATION_REFUSED")
    return "status/" + provider + ".json"


def decode_context(  # noqa: PLR0913 -- Closed independent codec inputs; none is authority.
    raw: bytes,
    *,
    provider: str,
    account_id: str,
    mode: str,
    kind: str,
    model: str,
    reference: str,
    sha256: str,
    stamp: KernelStamp,
) -> AccountContext:
    """Strict DATA codec. Only AccountHomes.resolve supplies protected bytes in production."""
    if type(provider) is not str or provider not in _UIDS:
        raise AccountError("ACCOUNT_PROVIDER_REFUSED")
    _text(account_id, _ACCOUNT)
    _text(sha256, _DIGEST)
    if type(stamp) is not KernelStamp:
        raise AccountHeldError("ACCOUNT_KERNEL_MEASUREMENT_REQUIRED")
    stamp.__post_init__()
    status = mode == "CALL" and kind == "STATUS"
    if mode not in {"CALL", "LOGIN"} or (mode == "CALL" and kind not in _KINDS and not status):
        raise AccountHeldError("ACCOUNT_OPERATION_CONTEXT_UNAVAILABLE")
    row = _object(raw)
    current_status = status and row.get("format") == "brain.account-current-status-context.v1"
    expected = (
        _CURRENT_STATUS_FIELDS
        if current_status
        else (_STATUS_FIELDS if status else (_LOGIN_FIELDS if mode == "LOGIN" else _CALL_FIELDS))
    )
    if set(row) != expected or hashlib.sha256(raw).hexdigest() != sha256:
        raise AccountError("ACCOUNT_CONTEXT_BINDING_REFUSED")
    if (
        row["format"]
        != "brain.account-"
        + (
            "current-status"
            if current_status
            else ("status" if status else ("login" if mode == "LOGIN" else "call"))
        )
        + "-context.v1"
        or row["provider_id"] != provider
        or row["account_id"] != account_id
        or type(row["runner_uid"]) is not int
        or row["runner_uid"] != _UIDS[provider] + 30
        or row["boot_id"] != stamp.boot_id
        or row["time_namespace"] != stamp.time_namespace
    ):
        raise AccountError("ACCOUNT_CONTEXT_SCOPE_REFUSED")
    issued, expires = row["issued_mono_ns"], row["expires_mono_ns"]
    if (
        type(issued) is not int
        or type(expires) is not int
        or not 0 <= issued <= stamp.monotonic_ns < expires <= _MAX_INTEGER
        or expires - issued > STAGING_CEILING_NS
    ):
        raise AccountHeldError("ACCOUNT_CONTEXT_EXPIRED")
    _text(row["start_nonce"], _NONCE)
    wanted = (
        _current_status_reference(row, provider, model)
        if current_status
        else _operation_reference(row, provider, mode, kind, model)
    )
    if type(reference) is not str or reference != wanted:
        raise AccountError("ACCOUNT_CONTEXT_REFERENCE_REFUSED")
    return AccountContext(
        provider, account_id, mode, kind, model, reference, sha256, raw, MappingProxyType(row)
    )


def _file_identity(details: os.stat_result) -> tuple[int, ...]:
    return (
        details.st_dev,
        details.st_ino,
        details.st_uid,
        details.st_gid,
        details.st_mode,
        details.st_nlink,
        details.st_size,
        details.st_mtime_ns,
        details.st_ctime_ns,
    )


def _directory_identity(details: os.stat_result) -> tuple[int, ...]:
    # CLI writes legitimately change a HOME's contents, timestamps and link count.
    # Its directory inode, ownership and full type/mode remain fixed.
    return details.st_dev, details.st_ino, details.st_uid, details.st_gid, details.st_mode


def _directory(descriptor: int, uid: int, mode: int) -> os.stat_result:
    details = os.fstat(descriptor)
    if (
        not stat.S_ISDIR(details.st_mode)
        or details.st_uid != uid
        or details.st_gid != uid
        or stat.S_IMODE(details.st_mode) != mode
    ):
        raise AccountError("ACCOUNT_DIRECTORY_CUSTODY_REFUSED")
    return details


def _open_child(parent: int, name: str, uid: int, mode: int) -> int:
    descriptor = os.open(
        name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent
    )
    try:
        details = _directory(descriptor, uid, mode)
        if _directory_identity(os.stat(name, dir_fd=parent, follow_symlinks=False)) != (
            _directory_identity(details)
        ):
            raise AccountError("ACCOUNT_DIRECTORY_CHANGED")  # noqa: TRY301 -- Close owned fd.
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor


def _open_root(path: Path, mode: int | None = None) -> int:
    if not path.is_absolute() or path != Path(os.path.normpath(str(path))):
        raise AccountError("ACCOUNT_FIXED_PATH_REQUIRED")
    descriptor = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        for name in path.parts[1:]:
            child = os.open(
                name,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=descriptor,
            )
            try:
                details = os.fstat(child)
                if (
                    not stat.S_ISDIR(details.st_mode)
                    or details.st_uid != 0
                    or details.st_gid != 0
                    or details.st_mode & 0o022
                    or _directory_identity(os.stat(name, dir_fd=descriptor, follow_symlinks=False))
                    != _directory_identity(details)
                ):
                    raise AccountError("ACCOUNT_ROOT_ANCESTOR_REFUSED")  # noqa: TRY301 -- Close child.
            except BaseException:
                os.close(child)
                raise
            os.close(descriptor)
            descriptor = child
        if mode is not None:
            _directory(descriptor, 0, mode)
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor


def _read(parent: int, name: str, uid: int) -> bytes:
    descriptor = os.open(
        name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=parent
    )
    try:
        before = os.fstat(descriptor)
        identity = _file_identity(before)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != uid
            or before.st_gid != uid
            or stat.S_IMODE(before.st_mode) != _IMMUTABLE_MODE
            or before.st_nlink != 1
            or not 0 < before.st_size <= CONTEXT_CAP
            or _file_identity(os.stat(name, dir_fd=parent, follow_symlinks=False)) != identity
        ):
            raise AccountError("ACCOUNT_FILE_CUSTODY_REFUSED")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            raw = stream.read(CONTEXT_CAP + 1)
        if (
            len(raw) != before.st_size
            or len(raw) > CONTEXT_CAP
            or _file_identity(os.fstat(descriptor)) != identity
            or _file_identity(os.stat(name, dir_fd=parent, follow_symlinks=False)) != identity
        ):
            raise AccountError("ACCOUNT_FILE_CHANGED")
        return raw
    finally:
        os.close(descriptor)


def _mount_identity(descriptor: int, path: Path, *, read_only: bool) -> tuple[str, ...]:
    if bool(os.fstatvfs(descriptor).f_flag & os.ST_RDONLY) is not read_only:
        raise AccountHeldError("ACCOUNT_MOUNT_ACCESS_REFUSED")
    with Path("/proc/self/mountinfo").open("rb") as stream:
        raw = stream.read(_MOUNT_CAP + 1)
    if len(raw) > _MOUNT_CAP:
        raise AccountHeldError("ACCOUNT_MOUNT_TABLE_REFUSED")
    try:
        rows = [line.split() for line in raw.decode("utf-8").splitlines()]
    except UnicodeError:
        raise AccountHeldError("ACCOUNT_MOUNT_TABLE_REFUSED") from None
    matches = [row for row in rows if len(row) > _MIN_MOUNT_COLUMNS and row[4] == str(path)]
    if len(matches) != 1 or "-" not in matches[0]:
        raise AccountHeldError("ACCOUNT_DISTINCT_MOUNT_REQUIRED")
    row = matches[0]
    if ("ro" in row[5].split(",")) is not read_only:
        raise AccountHeldError("ACCOUNT_MOUNT_ACCESS_REFUSED")
    return tuple(row)


def _read_context(reference: str) -> bytes:
    root = _open_root(CONTEXT_ROOT, 0o755)
    parent: int | None = None
    try:
        mount = _mount_identity(root, CONTEXT_ROOT, read_only=True)
        folder, name = reference.split("/")
        parent = _open_child(root, folder, _CORE, 0o755)
        identity = _directory_identity(os.fstat(parent))
        raw = _read(parent, name, _CORE)
        if (
            _directory_identity(os.stat(folder, dir_fd=root, follow_symlinks=False)) != identity
            or _directory_identity(os.fstat(parent)) != identity
            or _mount_identity(root, CONTEXT_ROOT, read_only=True) != mount
            or _directory_identity(CONTEXT_ROOT.lstat()) != _directory_identity(os.fstat(root))
        ):
            raise AccountError("ACCOUNT_CONTEXT_DIRECTORY_CHANGED")
        return raw
    finally:
        if parent is not None:
            os.close(parent)
        os.close(root)


def _rename_new(parent: int, source: str, target: str) -> None:
    library = ctypes.CDLL(None, use_errno=True)
    rename = getattr(library, "renameat2", None)
    if rename is None:
        raise AccountHeldError("ACCOUNT_ATOMIC_PUBLICATION_UNAVAILABLE")
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(parent, os.fsencode(source), parent, os.fsencode(target), 1) != 0:
        failure = ctypes.get_errno()
        if failure == errno.EEXIST:
            raise AccountHeldError("ACCOUNT_RECORD_ALREADY_EXISTS")
        raise OSError(failure, "account atomic publication refused")


def _publish_new(parent: int, name: str, value: object) -> bytes:
    raw = _canonical(value)
    if len(raw) > CONTEXT_CAP:
        raise AccountError("ACCOUNT_RECORD_SIZE_REFUSED")
    temporary = ".account-" + secrets.token_hex(16)
    descriptor = os.open(
        temporary,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        0o600,
        dir_fd=parent,
    )
    pending: str | None = temporary
    try:
        os.fchown(descriptor, 0, 0)
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
        os.fchmod(descriptor, 0o444)
        os.fsync(descriptor)
        _rename_new(parent, temporary, name)
        pending = None
        os.fsync(parent)
        if _read(parent, name, 0) != raw:
            raise AccountError("ACCOUNT_RECORD_PUBLICATION_CHANGED")
        return raw
    finally:
        try:
            if pending is not None:
                named = os.stat(pending, dir_fd=parent, follow_symlinks=False)
                current = os.fstat(descriptor)
                if (named.st_dev, named.st_ino) != (current.st_dev, current.st_ino):
                    raise AccountError("ACCOUNT_TEMPORARY_CHANGED")
                os.unlink(pending, dir_fd=parent)
        finally:
            os.close(descriptor)


def _mkdir_root(parent: int, name: str) -> int:
    try:
        os.mkdir(name, 0o700, dir_fd=parent)
        os.fsync(parent)
    except FileExistsError:
        pass
    return _open_child(parent, name, 0, 0o700)


def _store() -> tuple[int, int, int]:
    parent = _open_root(CATALOG_ROOT.parent)
    try:
        root = _mkdir_root(parent, CATALOG_ROOT.name)
    finally:
        os.close(parent)
    homes: int | None = None
    try:
        homes = _mkdir_root(root, "homes")
        claims = _mkdir_root(root, "claims")
    except BaseException:
        if homes is not None:
            os.close(homes)
        os.close(root)
        raise
    return root, homes, claims


def _catalog_name(provider: str, account_id: str) -> str:
    return provider + "." + account_id + ".json"


def _lease(descriptor: int, provider: str) -> None:
    if type(descriptor) is not int or descriptor < 0:
        raise AccountHeldError("ACCOUNT_ROOT_LEASE_REQUIRED")
    root = _open_root(LEASE_ROOT, 0o711)
    try:
        details = os.fstat(descriptor)
        if (
            not stat.S_ISREG(details.st_mode)
            or details.st_uid != 0
            or details.st_gid != 0
            or stat.S_IMODE(details.st_mode) != _LOCK_MODE
            or details.st_nlink != 1
            or _file_identity(os.stat(provider + ".lock", dir_fd=root, follow_symlinks=False))
            != _file_identity(details)
        ):
            raise AccountHeldError("ACCOUNT_ROOT_LEASE_REFUSED")
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    finally:
        os.close(root)


@dataclass(frozen=True, slots=True)
class _DirectoryBinding:
    path: Path
    descriptor: int
    uid: int
    mode: int
    identity: tuple[int, int]

    def check(self) -> None:
        details = _directory(self.descriptor, self.uid, self.mode)
        if (details.st_dev, details.st_ino) != self.identity or _directory_identity(
            self.path.lstat()
        ) != _directory_identity(details):
            raise AccountError("ACCOUNT_HOME_DIRECTORY_CHANGED")


class HomeIdentity:
    """Root's measured held-directory/catalog proof; not an authentication result."""

    def __init__(
        self,
        context: AccountContext,
        bindings: tuple[_DirectoryBinding, ...],
        catalog: bytes,
        homes_descriptor: int,
    ) -> None:
        self.context, self.bindings, self.catalog = context, bindings, catalog
        self.homes_descriptor = homes_descriptor
        self.home = bindings[-1].path
        self.cli_uid = _UIDS[context.provider]
        self.closed = False

    def check(self) -> None:
        require_root()
        if self.closed:
            raise AccountError("ACCOUNT_HOME_PROOF_CLOSED")
        for binding in self.bindings:
            binding.check()
        if (
            _read(
                self.homes_descriptor,
                _catalog_name(self.context.provider, self.context.account_id),
                0,
            )
            != self.catalog
        ):
            raise AccountError("ACCOUNT_HOME_CATALOG_CHANGED")

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            try:
                for binding in reversed(self.bindings):
                    os.close(binding.descriptor)
            finally:
                os.close(self.homes_descriptor)


class StatusHomeIdentity(HomeIdentity):
    """Held registered HOME plus the exact durable STATUS claim; read-only fencing."""

    def __init__(
        self,
        context: AccountContext,
        bindings: tuple[_DirectoryBinding, ...],
        catalog: bytes,
        homes_descriptor: int,
        claims: int,
        name: str,
        raw: bytes,
    ) -> None:
        claims_descriptor: int | None = None
        claim_descriptor: int | None = None
        try:
            claims_descriptor = os.dup(claims)
            claim_descriptor = os.open(
                name,
                os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                dir_fd=claims_descriptor,
            )
            claim_identity = _file_identity(os.fstat(claim_descriptor))
            super().__init__(context, bindings, catalog, homes_descriptor)
        except BaseException:
            if claim_descriptor is not None:
                os.close(claim_descriptor)
            if claims_descriptor is not None:
                os.close(claims_descriptor)
            os.close(homes_descriptor)
            raise
        self.claims_descriptor, self.claim_descriptor = claims_descriptor, claim_descriptor
        self.claim_name, self.claim_raw = name, raw
        self.claim_identity = claim_identity

    def check(self) -> None:
        super().check()
        root = _open_root(CATALOG_ROOT, 0o700)
        try:
            current = _directory(self.claims_descriptor, 0, 0o700)
            if (
                _directory_identity(os.stat("claims", dir_fd=root, follow_symlinks=False))
                != _directory_identity(current)
                or _file_identity(os.fstat(self.claim_descriptor)) != self.claim_identity
                or _read(self.claims_descriptor, self.claim_name, 0) != self.claim_raw
                or _file_identity(
                    os.stat(self.claim_name, dir_fd=self.claims_descriptor, follow_symlinks=False)
                )
                != self.claim_identity
                or _file_identity(os.fstat(self.claim_descriptor)) != self.claim_identity
            ):
                raise AccountError("ACCOUNT_STATUS_CLAIM_CHANGED")
        finally:
            os.close(root)

    def close(self) -> None:
        if not self.closed:
            try:
                super().close()
            finally:
                os.close(self.claim_descriptor)
                os.close(self.claims_descriptor)


def _catalog(raw: bytes, context: AccountContext) -> tuple[tuple[int, int], ...]:
    row = _object(raw)
    if (
        set(row) != _CATALOG_FIELDS
        or row["format"] != "brain.account-home.v1"
        or row["provider_id"] != context.provider
        or row["account_id"] != context.account_id
        or type(row["cli_uid"]) is not int
        or row["cli_uid"] != _UIDS[context.provider]
        or type(row["chain"]) is not list
        or len(row["chain"]) != _CHAIN_LENGTH
    ):
        raise AccountError("ACCOUNT_HOME_CATALOG_REFUSED")
    result: list[tuple[int, int]] = []
    for value in row["chain"]:
        if (
            type(value) is not list
            or len(value) != _IDENTITY_PARTS
            or any(type(item) is not int or item < 0 for item in value)
        ):
            raise AccountError("ACCOUNT_HOME_CATALOG_IDENTITY_REFUSED")
        result.append((value[0], value[1]))
    return tuple(result)


def _chain(context: AccountContext, *, create: bool) -> tuple[_DirectoryBinding, ...]:
    owned: list[_DirectoryBinding] = []
    uid = _UIDS[context.provider]
    root = _open_root(HOME_ROOT)
    base = _directory_identity(os.fstat(root))
    owned.append(_DirectoryBinding(HOME_ROOT, root, 0, stat.S_IMODE(base[-1]), (base[0], base[1])))
    parent, path = root, HOME_ROOT
    try:
        names = (context.provider.removesuffix("_cli"), "accounts", context.account_id, "home")
        for index, name in enumerate(names):
            path /= name
            if create and index:
                try:
                    os.mkdir(name, 0o700, dir_fd=parent)
                except FileExistsError:
                    if index != 1:
                        raise AccountError("ACCOUNT_UNREGISTERED_HOME_REFUSED") from None
                else:
                    child = os.open(
                        name,
                        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                        dir_fd=parent,
                    )
                    try:
                        os.fchown(child, uid, uid)
                        os.fchmod(child, 0o700)
                        os.fsync(child)
                    finally:
                        os.close(child)
                    os.fsync(parent)
            child = _open_child(parent, name, uid, 0o700)
            details = os.fstat(child)
            owned.append(
                _DirectoryBinding(path, child, uid, 0o700, (details.st_dev, details.st_ino))
            )
            parent = child
        return tuple(owned)
    except BaseException:
        for binding in reversed(owned):
            os.close(binding.descriptor)
        raise


def _owned_operation_policy(value: object, owner: AccountHomes) -> RootPolicy:
    modules = (
        sys.modules.get("brain_root_policy"),
        sys.modules.get("deploy.router.brain_root_policy"),
    )
    if (
        type(owner) is not AccountHomes
        or not any(
            module is not None and type(value) is getattr(module, "RootPolicy", None)
            for module in modules
        )
        or getattr(value, "account_homes", None) is not owner
    ):
        raise AccountHeldError("ACCOUNT_OPERATION_ROOT_POLICY_OWNER_REQUIRED")
    return cast("RootPolicy", value)


class AccountHomes:
    """Native root owner, instantiated by fixed IMAGE composition, never IPC fields."""

    def __init__(self, measurements: MeasurementOwner) -> None:
        require_root()
        if not callable(getattr(measurements, "measure", None)):
            raise AccountHeldError("ACCOUNT_MEASUREMENT_OWNER_REQUIRED")
        self.measurements = measurements

    def _stamp(self) -> KernelStamp:
        require_root()
        stamp = self.measurements.measure()
        require_root()
        if type(stamp) is not KernelStamp:
            raise AccountHeldError("ACCOUNT_KERNEL_MEASUREMENT_REQUIRED")
        stamp.__post_init__()
        return stamp

    def measure_peer(self, pid: int, uid: int, gid: int) -> PeerKernelStamp:
        """The dispatcher supplies only its actual same-socket native credentials."""
        require_root()
        if (
            type(pid) is not int
            or pid <= 0
            or type(uid) is not int
            or uid != _ATTESTD
            or type(gid) is not int
            or gid < 0
        ):
            raise AccountHeldError("ACCOUNT_NATIVE_PEER_REQUIRED")
        observe = getattr(self.measurements, "observe_peer", None)
        if not callable(observe):
            raise AccountHeldError("ACCOUNT_PEER_MEASUREMENT_OWNER_REQUIRED")
        stamp = observe(pid, uid, gid)
        require_root()
        if type(stamp) is not PeerKernelStamp or (stamp.peer_pid, stamp.peer_uid) != (pid, uid):
            raise AccountHeldError("ACCOUNT_PEER_KERNEL_MEASUREMENT_REFUSED")
        stamp.__post_init__()
        return stamp

    def begin_measure_peer(
        self, pid: int, uid: int, gid: int, *, deadline_ns: int, cleanup_deadline_ns: int
    ) -> PeerMeasurementOperation:
        """Private daemon-owned operation; no record or HOME authorization changes."""
        require_root()
        if (
            type(pid) is not int
            or pid <= 0
            or type(uid) is not int
            or uid != _ATTESTD
            or type(gid) is not int
            or gid != _ATTESTD
        ):
            raise AccountHeldError("ACCOUNT_NATIVE_PEER_REQUIRED")
        begin = getattr(self.measurements, "begin_peer", None)
        if not callable(begin):
            raise AccountHeldError("ACCOUNT_PEER_MEASUREMENT_OWNER_REQUIRED")
        operation = begin(
            pid, uid, gid, deadline_ns=deadline_ns, cleanup_deadline_ns=cleanup_deadline_ns
        )
        require_root()
        return cast("PeerMeasurementOperation", operation)

    def resolve(
        self,
        provider: str,
        account_id: str,
        mode: str,
        kind: str,
        model: str,
        context_ref: str,
        context_sha256: str,
    ) -> AccountContext:
        before = self._stamp()
        # Validate reference syntax before it is used in any filesystem operation.
        _text(account_id, _ACCOUNT)
        _text(context_sha256, _DIGEST)
        if type(provider) is not str or provider not in _UIDS or type(context_ref) is not str:
            raise AccountError("ACCOUNT_PROVIDER_REFUSED")
        if mode == "LOGIN":
            valid = context_ref == "login/" + provider + ".json"
        elif mode == "CALL" and kind == "STATUS":
            valid = context_ref == "status/" + provider + ".json"
        else:
            valid = bool(
                re.fullmatch(r"calls/cal_[0-9A-HJKMNP-TV-Z]{26}\.[0-9a-f]{64}\.json", context_ref)
            )
        if not valid:
            raise AccountError("ACCOUNT_CONTEXT_REFERENCE_REFUSED")
        raw = _read_context(context_ref)
        after = self._stamp()
        if (before.boot_id, before.time_namespace) != (
            after.boot_id,
            after.time_namespace,
        ) or after.monotonic_ns < before.monotonic_ns:
            raise AccountHeldError("ACCOUNT_KERNEL_CONTEXT_CHANGED")
        return decode_context(
            raw,
            provider=provider,
            account_id=account_id,
            mode=mode,
            kind=kind,
            model=model,
            reference=context_ref,
            sha256=context_sha256,
            stamp=after,
        )

    def check_context(self, context: AccountContext) -> None:
        if (
            type(context) is not AccountContext
            or self.resolve(
                context.provider,
                context.account_id,
                context.mode,
                context.kind,
                context.model,
                context.reference,
                context.sha256,
            )
            != context
        ):
            raise AccountError("ACCOUNT_CONTEXT_CHANGED")

    def call_deadline_ns(self, context: AccountContext, ceiling_ns: int) -> int:
        """Narrow an existing bound CALL to the same protected absolute expiry."""
        self.check_context(context)
        if context.mode != "CALL" or context.kind == "STATUS":
            raise AccountHeldError("ACCOUNT_CALL_CONTEXT_REQUIRED")
        stamp = self._stamp()
        current = decode_context(
            context.raw,
            provider=context.provider,
            account_id=context.account_id,
            mode=context.mode,
            kind=context.kind,
            model=context.model,
            reference=context.reference,
            sha256=context.sha256,
            stamp=stamp,
        )
        if current != context:
            raise AccountError("ACCOUNT_CALL_CONTEXT_CHANGED")
        if type(ceiling_ns) is not int or not stamp.monotonic_ns < ceiling_ns <= _MAX_INTEGER:
            raise AccountHeldError("ACCOUNT_CALL_DEADLINE_EXPIRED")
        return min(ceiling_ns, cast("int", context.values["expires_mono_ns"]))

    def status_remaining_ms(self, context: AccountContext) -> int:
        if type(context) is not AccountContext or (context.mode, context.kind, context.model) != (
            "CALL",
            "STATUS",
            "",
        ):
            raise AccountHeldError("ACCOUNT_STATUS_CONTEXT_REQUIRED")
        self.check_context(context)
        stamp = self._stamp()
        current = decode_context(
            context.raw,
            provider=context.provider,
            account_id=context.account_id,
            mode=context.mode,
            kind=context.kind,
            model=context.model,
            reference=context.reference,
            sha256=context.sha256,
            stamp=stamp,
        )
        if current != context:
            raise AccountError("ACCOUNT_STATUS_CONTEXT_CHANGED")
        remaining = (
            cast("int", context.values["expires_mono_ns"]) - stamp.monotonic_ns
        ) // 1_000_000
        if remaining <= 0:
            raise AccountHeldError("ACCOUNT_CONTEXT_EXPIRED")
        return remaining

    def check_status(self, context: AccountContext, custody: HomeIdentity) -> None:
        self.status_remaining_ms(context)
        if type(custody) is not StatusHomeIdentity or custody.context != context:
            raise AccountHeldError("ACCOUNT_STATUS_CLAIM_REQUIRED")
        custody.check()

    def prepare_login(self, context: AccountContext, lease_fd: int) -> HomeIdentity:
        if type(context) is not AccountContext or context.mode != "LOGIN":
            raise AccountError("ACCOUNT_LOGIN_CONTEXT_REQUIRED")
        return self._prepare(context, lease_fd)

    def open_existing(self, context: AccountContext, lease_fd: int) -> HomeIdentity:
        if type(context) is not AccountContext or context.mode != "CALL":
            raise AccountError("ACCOUNT_CALL_CONTEXT_REQUIRED")
        return self._prepare(context, lease_fd)

    def _prepare(self, context: AccountContext, lease_fd: int) -> HomeIdentity:
        require_root()
        _lease(lease_fd, context.provider)
        self.check_context(context)
        root, homes, claims = _store()
        bindings: tuple[_DirectoryBinding, ...] = ()
        identity: HomeIdentity | None = None
        try:
            operation = (
                ("STATUS" if context.mode == "CALL" and context.kind == "STATUS" else context.mode)
                + ":"
                + context.provider
                + ":"
                + context.operation_id
            )
            claim = hashlib.sha256(operation.encode("ascii")).hexdigest() + ".json"
            # Reserve before any new HOME side effect. A crash keeps uncertainty
            # durable; no later caller may reinterpret it as an unattempted login.
            claim_raw = _publish_new(
                claims,
                claim,
                {
                    "format": "brain.account-operation-claim.v1",
                    "operation": operation,
                    "context_ref": context.reference,
                    "context_sha256": context.sha256,
                    "account_id": context.account_id,
                },
            )
            name = _catalog_name(context.provider, context.account_id)
            try:
                raw = _read(homes, name, 0)
            except FileNotFoundError:
                if context.mode != "LOGIN":
                    raise AccountHeldError("ACCOUNT_HOME_NOT_REGISTERED") from None
                bindings = _chain(context, create=True)
                raw = _publish_new(
                    homes,
                    name,
                    {
                        "format": "brain.account-home.v1",
                        "provider_id": context.provider,
                        "account_id": context.account_id,
                        "cli_uid": _UIDS[context.provider],
                        "chain": [list(binding.identity) for binding in bindings[1:]],
                    },
                )
            else:
                bindings = _chain(context, create=False)
            if _catalog(raw, context) != tuple(binding.identity for binding in bindings[1:]):
                raise AccountError("ACCOUNT_HOME_CATALOG_CHANGED")  # noqa: TRY301 -- Close owned chain.
            if context.mode == "CALL" and context.kind == "STATUS":
                identity = StatusHomeIdentity(
                    context, bindings, raw, os.dup(homes), claims, claim, claim_raw
                )
            else:
                identity = HomeIdentity(context, bindings, raw, os.dup(homes))
            bindings = ()
            identity.check()
            self.check_context(context)
        except BaseException:
            if identity is not None:
                identity.close()
            for binding in reversed(bindings):
                os.close(binding.descriptor)
            raise
        finally:
            os.close(claims)
            os.close(homes)
            os.close(root)
        return identity

    def resolve_account_operation(
        self,
        request: operations.OwnedAccountOperationLaunch,
        actualnativepeer: tuple[int, int, int],
        currentcontext: object,
    ) -> operations.AccountOperationLease:
        """Resolve only the exact RootPolicy-owned operation against native files."""
        if currentcontext is not None:
            raise AccountHeldError("ACCOUNT_OPERATION_CALLER_CONTEXT_REFUSED")
        policy = _owned_operation_policy(getattr(request, "policy", None), self)
        module = policy.operation_module
        if (
            type(request) is not module.OwnedAccountOperationLaunch
            or policy.account_homes is not self
        ):
            raise AccountHeldError("ACCOUNT_OPERATION_ROOT_FACTORY_REQUIRED")
        return cast(
            "operations.AccountOperationLease",
            module.resolve_lease(self, request, actualnativepeer),
        )

    def require_operation_current(
        self, lease: operations.AccountOperationLease, phase: str
    ) -> None:
        if type(phase) is not str or not phase:
            raise AccountHeldError("ACCOUNT_OPERATION_PHASE_REQUIRED")
        policy = _owned_operation_policy(lease.launch.policy, self)
        module = policy.operation_module
        if type(lease) is not module.AccountOperationLease or lease.owner is not self:
            raise AccountHeldError("ACCOUNT_OPERATION_OWNED_LEASE_REQUIRED")
        context, _witness = module.read_current(self, lease.launch)
        stamp = self._stamp()
        if context != lease.context or stamp.monotonic_ns < lease.last:
            raise AccountHeldError("ACCOUNT_OPERATION_CLOCK_OR_CONTEXT_CHANGED")
        lease.last = stamp.monotonic_ns

    def claim_account_operation(
        self, lease: operations.AccountOperationLease
    ) -> operations.RootAccountClaim:
        policy = _owned_operation_policy(lease.launch.policy, self)
        module = policy.operation_module
        if type(lease) is not module.AccountOperationLease or lease.owner is not self:
            raise AccountHeldError("ACCOUNT_OPERATION_OWNED_LEASE_REQUIRED")
        return cast("operations.RootAccountClaim", module.claim_lease(lease))
