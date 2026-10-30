"""Core's native protected reader for IMAGE's observed installed-provider DATA.

Only installed_specs() supplies production pins. decode_specs() validates DATA
without establishing file/producer authority. Core never imports IMAGE, harness
or SafeBox code and never turns a desired pin into an observed measurement.
The separate shared mount must be read-only here; actual RouterOS mount/P0
qualification remains a deployment prerequisite, not a caller-supplied flag.
"""

from __future__ import annotations

import os
import re
import stat
import sys
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Final, cast

from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_specs import SPECS, ProviderSpec
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from trader_domain.clock import Clock

PUBLIC_PATH: Final = Path("/run/trader-brain-installed/providers.json")
BOOT_ID: Final = Path("/proc/sys/kernel/random/boot_id")
TIME_NAMESPACE: Final = Path("/proc/self/ns/time")
MOUNTINFO: Final = Path("/proc/self/mountinfo")
FORMAT: Final = "brain.installation.v1"
MAX_BYTES: Final = 64 * 1024
_OBSERVATION_CAP: Final = 4096
_DIR_MODE: Final = 0o755
_FILE_MODE: Final = 0o444
_MOUNT_FIELDS: Final = 10
_DIGEST: Final = re.compile(r"[0-9a-f]{64}")
_TIME_NAMESPACE: Final = re.compile(r"time:\[[1-9][0-9]{0,19}\]")
_BOOT: Final = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_VERSION: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_FIELDS: Final = frozenset(
    {
        "format",
        "boot_id",
        "time_namespace",
        "published_mono_ns",
        "observation_max_age_ms",
        "release",
        "observations",
    }
)
_RELEASE_FIELDS: Final = frozenset(
    {
        "sv",
        "seq",
        "bundle_sha256",
        "table_sha256",
        "receipt_sha256",
    }
)
_OBS_FIELDS: Final = frozenset(
    {
        "format",
        "provider_id",
        "runner_uid",
        "cli_uid",
        "sv",
        "seq",
        "bundle_sha256",
        "table_sha256",
        "receipt_sha256",
        "tree_pin_sha256",
        "tree_sha256",
        "cli_version",
        "stdout_sha256",
        "stderr_sha256",
        "measured_mono_ns",
    }
)


class InstallationUnavailableError(RuntimeError):
    """Closed Core refusal; no foreign DATA, file paths or native error text."""


def _positive(value: object) -> int:
    if type(value) is not int or not 0 < value <= MAX_INT64:
        raise InstallationUnavailableError("BRAIN_INSTALLATION_SCHEMA_REFUSED")
    return value


def _digest(value: object) -> None:
    if type(value) is not str or _DIGEST.fullmatch(value) is None:
        raise InstallationUnavailableError("BRAIN_INSTALLATION_SCHEMA_REFUSED")


def _mapping(value: object, fields: frozenset[str]) -> dict[str, object]:
    if type(value) is not dict or set(value) != fields:
        raise InstallationUnavailableError("BRAIN_INSTALLATION_SCHEMA_REFUSED")
    return cast("dict[str, object]", value)


def _release(value: object) -> dict[str, object]:
    result = _mapping(value, _RELEASE_FIELDS)
    if type(result["sv"]) is not str or _VERSION.fullmatch(result["sv"]) is None:
        raise InstallationUnavailableError("BRAIN_INSTALLATION_SCHEMA_REFUSED")
    _positive(result["seq"])
    for name in _RELEASE_FIELDS - {"sv", "seq"}:
        _digest(result[name])
    return result


def _observation(
    value: object,
    release: dict[str, object],
    published: int,
    age_ns: int,
) -> tuple[ProviderId, ProviderSpec]:
    row = _mapping(value, _OBS_FIELDS)
    if (
        len(canonical_bytes(row)) > _OBSERVATION_CAP
        or row["format"] != "brain.startup.v1"
        or type(row["provider_id"]) is not str
        or any(
            type(row[name]) is not type(expected) or row[name] != expected
            for name, expected in release.items()
        )
    ):
        raise InstallationUnavailableError("BRAIN_INSTALLATION_OBSERVATION_REFUSED")
    try:
        provider = ProviderId(row["provider_id"])
    except ValueError:
        raise InstallationUnavailableError("BRAIN_INSTALLATION_PROVIDER_UNAVAILABLE") from None
    spec = SPECS.get(provider)
    if spec is None:
        raise InstallationUnavailableError("BRAIN_INSTALLATION_PROVIDER_UNAVAILABLE")
    if (
        type(row["cli_uid"]) is not int
        or row["cli_uid"] != UID_OF[provider]
        or type(row["runner_uid"]) is not int
        or row["runner_uid"] != UID_OF[provider] + 30
        or type(row["cli_version"]) is not str
        or row["cli_version"] != spec.version_pin
    ):
        raise InstallationUnavailableError("BRAIN_INSTALLATION_OBSERVATION_REFUSED")
    for name in ("tree_pin_sha256", "tree_sha256", "stdout_sha256", "stderr_sha256"):
        _digest(row[name])
    tree = cast("str", row["tree_sha256"])
    measured = row["measured_mono_ns"]
    if (
        tree != row["tree_pin_sha256"]
        or (spec.tree_sha256 is not None and tree != spec.tree_sha256)
        or type(measured) is not int
        or not 0 <= measured <= published
        or published - measured > age_ns
    ):
        raise InstallationUnavailableError("BRAIN_INSTALLATION_OBSERVATION_REFUSED")
    return provider, replace(spec, tree_sha256=tree)


def decode_specs(
    data: bytes,
    *,
    now_mono_ns: int,
    boot_id: str,
    time_namespace: str,
    max_age_ms: int,
) -> Mapping[ProviderId, ProviderSpec]:
    """Strict pure DATA parser, not a substitute for the production protected reader."""
    try:
        if type(data) is not bytes or not 0 < len(data) <= MAX_BYTES:
            raise InstallationUnavailableError("BRAIN_INSTALLATION_SCHEMA_REFUSED")
        value = _mapping(loads_strict(data), _FIELDS)
        if canonical_bytes(value) + b"\n" != data or value["format"] != FORMAT:
            raise InstallationUnavailableError("BRAIN_INSTALLATION_SCHEMA_REFUSED")
        if (
            type(boot_id) is not str
            or _BOOT.fullmatch(boot_id) is None
            or type(value["boot_id"]) is not str
            or value["boot_id"] != boot_id
        ):
            raise InstallationUnavailableError("BRAIN_INSTALLATION_KERNEL_BOOT_DIFFERS")
        if (
            type(time_namespace) is not str
            or _TIME_NAMESPACE.fullmatch(time_namespace) is None
            or type(value["time_namespace"]) is not str
            or value["time_namespace"] != time_namespace
        ):
            raise InstallationUnavailableError("BRAIN_INSTALLATION_TIME_NAMESPACE_DIFFERS")
        age = min(_positive(value["observation_max_age_ms"]), _positive(max_age_ms)) * NS_PER_MS
        published = value["published_mono_ns"]
        if (
            type(now_mono_ns) is not int
            or type(published) is not int
            or not 0 <= published <= now_mono_ns <= MAX_INT64
            or now_mono_ns - published > age
        ):
            raise InstallationUnavailableError("BRAIN_INSTALLATION_STALE_OR_FUTURE")
        release = _release(value["release"])
        rows = value["observations"]
        if type(rows) is not list or not 0 < len(rows) <= len(SPECS):
            raise InstallationUnavailableError("BRAIN_INSTALLATION_SCHEMA_REFUSED")
        result: dict[ProviderId, ProviderSpec] = {}
        for row in rows:
            provider, spec = _observation(row, release, published, age)
            measured = cast("dict[str, object]", row)["measured_mono_ns"]
            if now_mono_ns - cast("int", measured) > age:
                raise InstallationUnavailableError("BRAIN_INSTALLATION_STALE_OR_FUTURE")
            if provider in result:
                raise InstallationUnavailableError("BRAIN_INSTALLATION_DUPLICATE_PROVIDER")
            result[provider] = spec
        if list(result) != sorted(result):
            raise InstallationUnavailableError("BRAIN_INSTALLATION_SCHEMA_REFUSED")
        return MappingProxyType(result)
    except (ValueError, TypeError, KeyError, RecursionError):
        raise InstallationUnavailableError("BRAIN_INSTALLATION_SCHEMA_REFUSED") from None


def _file_identity(info: os.stat_result) -> tuple[int, ...]:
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


def _dir_identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_mode


def _directory(info: os.stat_result, *, parent: bool) -> None:
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != 0
        or info.st_gid != 0
        or info.st_mode & 0o022
        or (parent and stat.S_IMODE(info.st_mode) != _DIR_MODE)
    ):
        raise InstallationUnavailableError("BRAIN_INSTALLATION_CUSTODY_REFUSED")


def _check_parents(
    fds: list[int], names: tuple[str, ...], identities: list[tuple[int, ...]]
) -> None:
    for index, descriptor in enumerate(fds):
        held = os.fstat(descriptor)
        current = (
            Path("/").lstat()
            if index == 0
            else os.stat(names[index - 1], dir_fd=fds[index - 1], follow_symlinks=False)
        )
        _directory(held, parent=index == len(fds) - 1)
        if _dir_identity(held) != identities[index] or _dir_identity(current) != identities[index]:
            raise InstallationUnavailableError("BRAIN_INSTALLATION_PARENT_CHANGED")


@contextmanager
def _parent() -> Iterator[int]:
    names = PUBLIC_PATH.parent.parts[1:]
    fds: list[int] = []
    identities: list[tuple[int, ...]] = []
    flags = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        fds.append(os.open("/", flags))
        identities.append(_dir_identity(os.fstat(fds[-1])))
        for name in names:
            _directory(os.fstat(fds[-1]), parent=False)
            fds.append(os.open(name, flags, dir_fd=fds[-1]))
            identities.append(_dir_identity(os.fstat(fds[-1])))
        _check_parents(fds, names, identities)
        yield fds[-1]
        _check_parents(fds, names, identities)
    finally:
        for descriptor in reversed(fds):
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
        raise InstallationUnavailableError("BRAIN_INSTALLATION_CUSTODY_REFUSED")


def _protected_projection() -> bytes:
    with _parent() as directory:
        prior = os.stat(PUBLIC_PATH.name, dir_fd=directory, follow_symlinks=False)
        _file(prior)
        descriptor = os.open(
            PUBLIC_PATH.name,
            os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=directory,
        )
        try:
            before = os.fstat(descriptor)
            _file(before)
            if _file_identity(prior) != _file_identity(before):
                raise InstallationUnavailableError("BRAIN_INSTALLATION_FILE_CHANGED")
            data = bytearray()
            while len(data) <= MAX_BYTES:
                part = os.read(descriptor, MAX_BYTES + 1 - len(data))
                if not part:
                    break
                data.extend(part)
            current = os.stat(PUBLIC_PATH.name, dir_fd=directory, follow_symlinks=False)
            if (
                _file_identity(before) != _file_identity(os.fstat(descriptor))
                or _file_identity(before) != _file_identity(current)
                or len(data) != before.st_size
            ):
                raise InstallationUnavailableError("BRAIN_INSTALLATION_FILE_CHANGED")
            return bytes(data)
        finally:
            os.close(descriptor)


def readonly_mount(mountinfo: str) -> bool:
    """Pure mount DATA parser; no supplied boolean can bypass production kernel IO."""
    matches = []
    for line in mountinfo.splitlines():
        fields = line.split()
        if (
            len(fields) >= _MOUNT_FIELDS
            and fields[4] == str(PUBLIC_PATH.parent)
            and "-" in fields[6:]
        ):
            flags = set(fields[5].split(","))
            matches.append("ro" in flags and "rw" not in flags)
    return matches == [True]


def _time_namespace() -> str:
    value = str(TIME_NAMESPACE.readlink())
    if _TIME_NAMESPACE.fullmatch(value) is None:
        raise InstallationUnavailableError("BRAIN_INSTALLATION_TIME_NAMESPACE_DIFFERS")
    return value


def _boot_id() -> str:
    value = BOOT_ID.read_text(encoding="utf-8")
    if not value.endswith("\n") or _BOOT.fullmatch(value[:-1]) is None:
        raise InstallationUnavailableError("BRAIN_INSTALLATION_KERNEL_BOOT_DIFFERS")
    return value[:-1]


def installed_specs(clock: Clock, *, max_age_ms: int) -> Mapping[ProviderId, ProviderSpec]:
    """Actual fixed RO mount/root-custody/kernel-boot reader; no fallback pins."""
    if sys.platform != "linux":
        raise InstallationUnavailableError("BRAIN_INSTALLATION_LINUX_REQUIRED")
    try:
        if not readonly_mount(MOUNTINFO.read_text(encoding="utf-8")):
            raise InstallationUnavailableError("BRAIN_INSTALLATION_SHARED_RO_MOUNT_REQUIRED")
        boot = _boot_id()
        time_namespace = _time_namespace()
        data = _protected_projection()
        result = decode_specs(
            data,
            now_mono_ns=clock.monotonic_ns(),
            boot_id=boot,
            time_namespace=time_namespace,
            max_age_ms=max_age_ms,
        )
        if (
            _boot_id() != boot
            or _time_namespace() != time_namespace
            or not readonly_mount(MOUNTINFO.read_text(encoding="utf-8"))
        ):
            raise InstallationUnavailableError("BRAIN_INSTALLATION_SHARED_RO_MOUNT_REQUIRED")
    except (OSError, ValueError, UnicodeError):
        raise InstallationUnavailableError("BRAIN_INSTALLATION_UNAVAILABLE") from None
    else:
        return result
