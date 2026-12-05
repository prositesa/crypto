"""Read IMAGE's fixed protected transport DATA without supplying runtime ports.

Only ``load()`` performs the production custody check. ``decode()`` is a pure
DATA codec: its result certifies neither a file owner nor approval/readiness.
No defaults, environment, caller path or RPC setting substitutes for the file.
These finite waits do not change HUMAN/C9/account budgets or prove cleanup.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
from contextlib import contextmanager
from dataclasses import asdict, dataclass, fields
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
    """Closed diagnostic, without foreign bytes, paths or native error text."""


@dataclass(frozen=True, slots=True)
class RuntimePolicyData:
    """Strict decoded DATA only; constructing this object grants no custody."""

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

    def __post_init__(self) -> None:
        for name, value in asdict(self).items():
            maximum = _HELPER_MAX_MS if name in _BOUNDED_FIELDS else MAX_INT64
            if type(value) is not int or not 1 <= value <= maximum:
                raise RuntimePolicyError("RUNTIME_POLICY_VALUE_REFUSED")


@dataclass(frozen=True, slots=True)
class AttestdBudgets:
    """Measured transport inputs; never a producer port or readiness receipt."""

    frame_timeout_ms: int
    helper_cleanup_timeout_ms: int
    policy_sha256: str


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


def _validate_ollama_limits(value: object) -> None:
    bounds = {
        "num_thread": (1, 16),
        "num_ctx": (1, 131072),
        "num_predict": (1, 32768),
        "timeout_s": (60, 900),
        "max_response_bytes": (1, 4194304),
    }
    if type(value) is not dict or set(value) != set(bounds):
        raise RuntimePolicyError("RUNTIME_POLICY_SCHEMA_REFUSED")
    for name, (low, high) in bounds.items():
        if type(value[name]) is not int or not low <= value[name] <= high:
            raise RuntimePolicyError("RUNTIME_POLICY_VALUE_REFUSED")


def decode(data: bytes) -> RuntimePolicyData:
    """Validate canonical DATA only, without any file-custody assertion."""
    if type(data) is not bytes or not 0 < len(data) <= MAX_BYTES:
        raise RuntimePolicyError("RUNTIME_POLICY_SCHEMA_REFUSED")
    try:
        value: object = json.loads(data.decode("ascii"), object_pairs_hook=_pairs)
    except (ValueError, UnicodeError, RecursionError):
        raise RuntimePolicyError("RUNTIME_POLICY_SCHEMA_REFUSED") from None
    names = tuple(field.name for field in fields(RuntimePolicyData))
    if (
        type(value) is not dict
        or set(value) not in ({"format", *names}, {"format", "ollama_local_limits", *names})
        or type(value["format"]) is not str
        or value["format"] != FORMAT
        or any(type(value[name]) is not int for name in names)
    ):
        raise RuntimePolicyError("RUNTIME_POLICY_SCHEMA_REFUSED")
    result = RuntimePolicyData(**{name: cast("int", value[name]) for name in names})
    if "ollama_local_limits" in value:
        _validate_ollama_limits(value["ollama_local_limits"])
    if _canonical(value) != data:
        raise RuntimePolicyError("RUNTIME_POLICY_SCHEMA_REFUSED")
    return result


def _file_identity(info: os.stat_result) -> tuple[int, ...]:
    # A read can advance atime. All custody/content fields remain bound.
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
    # Another root-owned sibling may change parent times/size/nlink legitimately.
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


def _check_directories(
    descriptors: list[int], names: tuple[str, ...], identities: list[tuple[int, ...]]
) -> None:
    for index, descriptor in enumerate(descriptors):
        held = os.fstat(descriptor)
        _directory(held, parent=index == len(descriptors) - 1)
        current = (
            Path("/").lstat()
            if index == 0
            else os.stat(names[index - 1], dir_fd=descriptors[index - 1], follow_symlinks=False)
        )
        if (
            _directory_identity(held) != identities[index]
            or _directory_identity(current) != identities[index]
        ):
            raise RuntimePolicyError("RUNTIME_POLICY_PARENT_CHANGED")


@contextmanager
def _parent() -> Iterator[int]:
    names = PUBLIC_PATH.parent.parts[1:]
    descriptors: list[int] = []
    identities: list[tuple[int, ...]] = []
    # O_PATH is essential: UID1120 has search, not directory-read, on root0711.
    flags = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        descriptors.append(os.open("/", flags))
        identities.append(_directory_identity(os.fstat(descriptors[-1])))
        for name in names:
            _directory(os.fstat(descriptors[-1]), parent=False)
            descriptors.append(os.open(name, flags, dir_fd=descriptors[-1]))
            identities.append(_directory_identity(os.fstat(descriptors[-1])))
        _check_directories(descriptors, names, identities)
        yield descriptors[-1]
        _check_directories(descriptors, names, identities)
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


def _read(directory: int) -> bytes:
    path_before = os.stat(PUBLIC_PATH.name, dir_fd=directory, follow_symlinks=False)
    _file(path_before)
    descriptor = os.open(
        PUBLIC_PATH.name,
        os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
        dir_fd=directory,
    )
    try:
        before = os.fstat(descriptor)
        _file(before)
        current = os.stat(PUBLIC_PATH.name, dir_fd=directory, follow_symlinks=False)
        if _file_identity(path_before) != _file_identity(before) or _file_identity(
            before
        ) != _file_identity(current):
            raise RuntimePolicyError("RUNTIME_POLICY_FILE_CHANGED")
        data = bytearray()
        while len(data) <= MAX_BYTES:
            part = os.read(descriptor, MAX_BYTES + 1 - len(data))
            if not part:
                break
            data.extend(part)
        after = os.fstat(descriptor)
        current = os.stat(PUBLIC_PATH.name, dir_fd=directory, follow_symlinks=False)
        if (
            _file_identity(before) != _file_identity(after)
            or _file_identity(after) != _file_identity(current)
            or len(data) != before.st_size
        ):
            raise RuntimePolicyError("RUNTIME_POLICY_FILE_CHANGED")
        return bytes(data)
    finally:
        os.close(descriptor)


def load() -> AttestdBudgets:
    """Read the fixed protected IMAGE file; missing/unsafe DATA always refuses."""
    if sys.platform != "linux":
        raise RuntimePolicyError("RUNTIME_POLICY_LINUX_REQUIRED")
    try:
        with _parent() as directory:
            data = _read(directory)
            policy = decode(data)
            return AttestdBudgets(
                frame_timeout_ms=policy.attestd_frame_timeout_ms,
                helper_cleanup_timeout_ms=policy.helper_cleanup_timeout_ms,
                policy_sha256=hashlib.sha256(data).hexdigest(),
            )
    except OSError:
        raise RuntimePolicyError("RUNTIME_POLICY_FILE_REFUSED") from None
