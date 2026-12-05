# Standalone IMAGE source, not an installed application package.
# ruff: noqa: INP001
"""Fixed IMAGE transport policy, separate from HUMAN/C9/provider authority.

These are finite engineering wait/count settings. A timeout never certifies
cleanup, and publishing this DATA cannot supply missing trusted runtime ports.
Only IMAGE root publishes the fixed protected path; callers cannot select paths,
models, accounts, identities, argv, environment or approval through this schema.
"""

from __future__ import annotations

import ctypes
import errno
import json
import os
import stat
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

if TYPE_CHECKING:
    from collections.abc import Iterator

PUBLIC_PATH: Final = Path("/run/brain/runtime-policy.json")
FORMAT: Final = "brain.runtime-policy.v1"
MAX_BYTES: Final = 4096
MAX_INT64: Final = 2**63 - 1
_HELPER_MAX_MS: Final = 300_000
_PARENT_MODE: Final = 0o711
_FILE_MODE: Final = 0o444
_TEMP_MODE: Final = 0o600
_TEMP_PREFIX: Final = ".runtime-policy-"
_RANDOM_BYTES: Final = 16
_RENAME_NOREPLACE: Final = 1
_BOUNDED_FIELDS: Final = frozenset(
    {
        "attestd_frame_timeout_ms",
        "helper_cleanup_timeout_ms",
        "version_timeout_ms",
        "version_frame_timeout_ms",
        "version_cleanup_timeout_ms",
    }
)


class RuntimePolicyError(ValueError):
    """Closed IMAGE diagnostic; never contains foreign bytes or native errors."""


@dataclass(frozen=True, slots=True)
class OllamaLocalLimits:
    """Explicit five-value DATA only; no source, readiness or execution authority."""

    num_thread: int
    num_ctx: int
    num_predict: int
    timeout_s: int
    max_response_bytes: int

    def __post_init__(self) -> None:
        for value, low, high in (
            (self.num_thread, 1, 16),
            (self.num_ctx, 1, 131_072),
            (self.num_predict, 1, 32_768),
            (self.timeout_s, 60, 900),
            (self.max_response_bytes, 1, 4_194_304),
        ):
            if type(value) is not int or not low <= value <= high:
                raise RuntimePolicyError("RUNTIME_POLICY_VALUE_REFUSED")

    @classmethod
    def from_fields(cls, value: object) -> OllamaLocalLimits:
        names = tuple(field.name for field in fields(cls))
        if type(value) is not dict or set(value) != set(names):
            raise RuntimePolicyError("RUNTIME_POLICY_SCHEMA_REFUSED")
        return cls(**{name: cast("int", value[name]) for name in names})

    def runner_arguments(self) -> tuple[str, ...]:
        return (
            "--local-num-thread",
            str(self.num_thread),
            "--local-num-ctx",
            str(self.num_ctx),
            "--local-num-predict",
            str(self.num_predict),
            "--local-timeout-s",
            str(self.timeout_s),
            "--local-max-response-bytes",
            str(self.max_response_bytes),
        )


@dataclass(frozen=True, slots=True)
class RuntimePolicy:
    core_frame_timeout_ms: int
    attest_exchange_timeout_ms: int
    cancel_timeout_ms: int
    control_queue_size: int
    observation_max_age_ms: int
    attestd_frame_timeout_ms: int
    helper_cleanup_timeout_ms: int
    version_timeout_ms: int
    version_frame_timeout_ms: int
    version_cleanup_timeout_ms: int
    ollama_local_limits: OllamaLocalLimits | None = None

    def __post_init__(self) -> None:
        if self.ollama_local_limits is not None:
            if type(self.ollama_local_limits) is not OllamaLocalLimits:
                raise RuntimePolicyError("RUNTIME_POLICY_VALUE_REFUSED")
            self.ollama_local_limits.__post_init__()
        values = asdict(self)
        del values["ollama_local_limits"]
        for name, value in values.items():
            ceiling = _HELPER_MAX_MS if name in _BOUNDED_FIELDS else MAX_INT64
            if type(value) is not int or not 1 <= value <= ceiling:
                raise RuntimePolicyError("RUNTIME_POLICY_VALUE_REFUSED")

    def encode(self) -> bytes:
        values = asdict(self)
        if self.ollama_local_limits is None:
            del values["ollama_local_limits"]
        return _canonical({"format": FORMAT, **values})

    def ollama_runner_arguments(self) -> tuple[str, ...]:
        """Missing explicit settings remain held; no operational values are supplied."""
        if self.ollama_local_limits is None:
            raise RuntimePolicyError("RUNTIME_POLICY_LOCAL_LIMITS_UNAVAILABLE")
        return self.ollama_local_limits.runner_arguments()

    def runner_arguments(self) -> tuple[str, ...]:
        """Only the runner's five existing required transport flags."""
        return (
            "--core-frame-timeout-ms",
            str(self.core_frame_timeout_ms),
            "--attest-exchange-timeout-ms",
            str(self.attest_exchange_timeout_ms),
            "--cancel-timeout-ms",
            str(self.cancel_timeout_ms),
            "--control-queue-size",
            str(self.control_queue_size),
            "--observation-max-age-ms",
            str(self.observation_max_age_ms),
        )

    def version_arguments(self) -> dict[str, int]:
        """Only observe()'s existing VERSION wait budgets, never a model choice."""
        return {
            "timeout_ms": self.version_timeout_ms,
            "frame_timeout_ms": self.version_frame_timeout_ms,
            "cleanup_timeout_ms": self.version_cleanup_timeout_ms,
        }


# ROOT implementation choices, not new user numeric decisions or role budgets.
_DEFAULTS: Final = RuntimePolicy(
    core_frame_timeout_ms=5_000,
    attest_exchange_timeout_ms=300_000,
    cancel_timeout_ms=30_000,
    control_queue_size=32,
    observation_max_age_ms=300_000,
    attestd_frame_timeout_ms=5_000,
    helper_cleanup_timeout_ms=120_000,
    version_timeout_ms=10_000,
    version_frame_timeout_ms=5_000,
    version_cleanup_timeout_ms=120_000,
)


def defaults() -> RuntimePolicy:
    return _DEFAULTS


def _canonical(value: dict[str, object]) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
        + b"\n"
    )


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in items:
        if name in result:
            raise RuntimePolicyError("RUNTIME_POLICY_SCHEMA_REFUSED")
        result[name] = value
    return result


def decode(data: bytes) -> RuntimePolicy:
    """Closed canonical DATA codec; the codec alone grants no file authority."""
    if type(data) is not bytes or not 0 < len(data) <= MAX_BYTES:
        raise RuntimePolicyError("RUNTIME_POLICY_SCHEMA_REFUSED")
    try:
        value: object = json.loads(data.decode("ascii"), object_pairs_hook=_pairs)
    except (ValueError, UnicodeError, RecursionError):
        raise RuntimePolicyError("RUNTIME_POLICY_SCHEMA_REFUSED") from None
    names = tuple(
        field.name for field in fields(RuntimePolicy) if field.name != "ollama_local_limits"
    )
    if (
        type(value) is not dict
        or set(value) not in ({"format", *names}, {"format", "ollama_local_limits", *names})
        or value["format"] != FORMAT
        or any(type(value[name]) is not int for name in names)
    ):
        raise RuntimePolicyError("RUNTIME_POLICY_SCHEMA_REFUSED")
    local = (
        OllamaLocalLimits.from_fields(value["ollama_local_limits"])
        if "ollama_local_limits" in value
        else None
    )
    result = RuntimePolicy(
        **{name: cast("int", value[name]) for name in names}, ollama_local_limits=local
    )
    if result.encode() != data:
        raise RuntimePolicyError("RUNTIME_POLICY_SCHEMA_REFUSED")
    return result


def _require_root() -> None:
    if os.getuid() != 0 or os.geteuid() != 0:
        raise RuntimePolicyError("RUNTIME_POLICY_ROOT_REQUIRED")


def _file_identity(info: os.stat_result) -> tuple[int, ...]:
    # Reads may advance atime. Every custody/content identity field still binds.
    return (
        info.st_dev,
        info.st_ino,
        info.st_uid,
        info.st_gid,
        info.st_mode,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _directory_identity(info: os.stat_result) -> tuple[int, ...]:
    # Our own publication changes parent times/nlink; never its custody or inode.
    return info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_mode


def _directory(info: os.stat_result, *, parent: bool) -> None:
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != 0
        or info.st_gid != 0
        or info.st_mode & 0o022
        or (parent and stat.S_IMODE(info.st_mode) != _PARENT_MODE)
    ):
        raise RuntimePolicyError("RUNTIME_POLICY_PARENT_REFUSED")


def _check_directories(descriptors: list[int], names: tuple[str, ...]) -> None:
    for index, descriptor in enumerate(descriptors):
        held = os.fstat(descriptor)
        _directory(held, parent=index == len(descriptors) - 1)
        current = (
            Path("/").lstat()
            if index == 0
            else os.stat(names[index - 1], dir_fd=descriptors[index - 1], follow_symlinks=False)
        )
        if _directory_identity(held) != _directory_identity(current):
            raise RuntimePolicyError("RUNTIME_POLICY_PARENT_CHANGED")


@contextmanager
def _parent() -> Iterator[int]:
    if not PUBLIC_PATH.is_absolute() or ".." in PUBLIC_PATH.parts:
        raise RuntimePolicyError("RUNTIME_POLICY_PATH_REFUSED")
    names = PUBLIC_PATH.parent.parts[1:]
    descriptors: list[int] = []
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        try:
            descriptors.append(os.open("/", flags))
            for name in names:
                _directory(os.fstat(descriptors[-1]), parent=False)
                descriptors.append(os.open(name, flags, dir_fd=descriptors[-1]))
            _check_directories(descriptors, names)
        except OSError:
            raise RuntimePolicyError("RUNTIME_POLICY_PATH_REFUSED") from None
        # Body errors belong to the reader/publisher, never the directory judge.
        yield descriptors[-1]
        try:
            _check_directories(descriptors, names)
        except OSError:
            raise RuntimePolicyError("RUNTIME_POLICY_PATH_REFUSED") from None
    finally:
        for descriptor in reversed(descriptors):
            os.close(descriptor)


def _file(info: os.stat_result) -> None:
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != 0
        or info.st_gid != 0
        or stat.S_IMODE(info.st_mode) != _FILE_MODE
        or info.st_nlink != 1
        or not 0 < info.st_size <= MAX_BYTES
    ):
        raise RuntimePolicyError("RUNTIME_POLICY_FILE_REFUSED")


def _read_existing(directory: int) -> bytes | None:
    try:
        descriptor = os.open(
            PUBLIC_PATH.name,
            os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=directory,
        )
    except FileNotFoundError:
        return None
    try:
        before = os.fstat(descriptor)
        _file(before)
        current = os.stat(PUBLIC_PATH.name, dir_fd=directory, follow_symlinks=False)
        if _file_identity(before) != _file_identity(current):
            raise RuntimePolicyError("RUNTIME_POLICY_FILE_CHANGED")
        chunks = bytearray()
        while len(chunks) <= MAX_BYTES:
            part = os.read(descriptor, MAX_BYTES + 1 - len(chunks))
            if not part:
                break
            chunks.extend(part)
        after = os.fstat(descriptor)
        current = os.stat(PUBLIC_PATH.name, dir_fd=directory, follow_symlinks=False)
        if _file_identity(before) != _file_identity(after) or _file_identity(
            after
        ) != _file_identity(current):
            raise RuntimePolicyError("RUNTIME_POLICY_FILE_CHANGED")
        data = bytes(chunks)
        decode(data)
        return data
    finally:
        os.close(descriptor)


def load() -> RuntimePolicy:
    """Root IMAGE reader of the fixed protected file, with no caller path input."""
    _require_root()
    try:
        with _parent() as directory:
            data = _read_existing(directory)
            if data is None:
                raise RuntimePolicyError("RUNTIME_POLICY_UNAVAILABLE")
            return decode(data)
    except OSError:
        raise RuntimePolicyError("RUNTIME_POLICY_FILE_REFUSED") from None


def _write_all(descriptor: int, data: bytes) -> None:
    remaining = memoryview(data)
    while remaining:
        count = os.write(descriptor, remaining)
        if count <= 0:
            raise RuntimePolicyError("RUNTIME_POLICY_WRITE_FAILED")
        remaining = remaining[count:]


def _remove_temporary(directory: int, name: str, descriptor: int) -> None:
    held = os.fstat(descriptor)
    current = os.stat(name, dir_fd=directory, follow_symlinks=False)
    if _file_identity(held) != _file_identity(current):
        raise RuntimePolicyError("RUNTIME_POLICY_TEMP_CHANGED")
    os.unlink(name, dir_fd=directory)


def _rename_new(directory: int, name: str) -> None:
    """Linux atomic no-replace; no public hard-link alias or overwrite fallback."""
    try:
        rename = ctypes.CDLL(None, use_errno=True).renameat2
    except AttributeError:
        raise RuntimePolicyError("RUNTIME_POLICY_ATOMIC_PUBLISH_UNAVAILABLE") from None
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    if (
        rename(
            directory,
            name.encode("ascii"),
            directory,
            PUBLIC_PATH.name.encode("ascii"),
            _RENAME_NOREPLACE,
        )
        != 0
    ):
        if ctypes.get_errno() == errno.EEXIST:
            raise FileExistsError(errno.EEXIST, "RUNTIME_POLICY_TARGET_EXISTS")
        raise RuntimePolicyError("RUNTIME_POLICY_ATOMIC_PUBLISH_REFUSED")


def _publish_absent(directory: int, data: bytes) -> None:
    name = _TEMP_PREFIX + os.urandom(_RANDOM_BYTES).hex()
    descriptor = os.open(
        name,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        _TEMP_MODE,
        dir_fd=directory,
    )
    try:
        os.fchown(descriptor, 0, 0)
        _write_all(descriptor, data)
        os.fchmod(descriptor, _FILE_MODE)
        os.fsync(descriptor)
        held = os.fstat(descriptor)
        _file(held)
        if _file_identity(held) != _file_identity(
            os.stat(name, dir_fd=directory, follow_symlinks=False)
        ):
            raise RuntimePolicyError("RUNTIME_POLICY_TEMP_CHANGED")
        # A concurrent IMAGE root winner is checked below, never replaced.
        with suppress(FileExistsError):
            _rename_new(directory, name)
            name = ""
    finally:
        try:
            if name:
                _remove_temporary(directory, name, descriptor)
        finally:
            os.close(descriptor)
    os.fsync(directory)
    if _read_existing(directory) != data:
        raise RuntimePolicyError("RUNTIME_POLICY_EXISTING_MISMATCH")


def publish(*, ollama_local_limits: OllamaLocalLimits | None = None) -> Path:
    """Publish fixed transport values and optional explicit local DATA; no authority."""
    _require_root()
    data = replace(defaults(), ollama_local_limits=ollama_local_limits).encode()
    try:
        with _parent() as directory:
            existing = _read_existing(directory)
            if existing is None:
                _publish_absent(directory, data)
            elif existing != data:
                raise RuntimePolicyError("RUNTIME_POLICY_EXISTING_MISMATCH")
    except OSError:
        raise RuntimePolicyError("RUNTIME_POLICY_PUBLISH_FAILED") from None
    else:
        return PUBLIC_PATH
