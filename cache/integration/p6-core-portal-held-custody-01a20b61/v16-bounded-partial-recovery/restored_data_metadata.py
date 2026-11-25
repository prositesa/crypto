# ruff: noqa: INP001 -- Standalone CACHE metadata-only workflow module.

"""Metadata-only retirement of the five recorded P6 case prefixes.

This module does not acquire authority: the coordinator owns the existing lock,
source/boot/namespace/dead-owner checks and actual Root capability checks. It
supplies already-verified parent descriptors and the original public records.
No private file payload, symlink target, xattr value or existing DATA subtree is
read here. Only the exact five born prefixes may be traversed or removed.

The traversal is the metadata-only contract of the original
linux_trade_portal_data.retire_fresh_prefix, without descendant chown/chmod.
_OwnedPrefix._walk is deliberately not reused: it reads file payload hashes.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping


DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


MAX_TOP_ENTRIES = 256  # Original DataWindow/_inventory bound.


MAX_PREFIX_ENTRIES = 20_000  # Original ROLE_FILE_COUNT_LIMIT.


MAX_DEPTH = 64  # Preflight-only finite filesystem recursion bound.


STAT_FIELDS = 9


DIGEST_WIDTH = 64


BIRTH_FIELDS = 2


RETIRE_ORDER = (
    "/data/sb",
    "/data/portal",
    "/run/trader-portal",
    "/run/trader-core",
    "/run/trader-trade-portal-control",
)


PREFIX_OWNERS = {
    "/run/trader-trade-portal-control": (0, 0, 0o755, 0),
    "/run/trader-core": (1001, 1004, 0o750, 1001),
    "/run/trader-portal": (1002, 1004, 0o750, 1002),
    "/data/portal": (1002, 1002, 0o700, 1002),
    # Original cleanup already changed this born prefix to Root0700.
    "/data/sb": (0, 0, 0o700, 1010),
}


Identity = tuple[int, int, int, int, int, int, int, int, int]


ShortIdentity = tuple[int, int, int, int, int]


class RetirementRefusedError(RuntimeError):
    """Fixed public reason; never include private path contents or backend text."""


def require(value: object, code: str) -> None:
    if not value:
        raise RetirementRefusedError(code)


def canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def identity(info: os.stat_result) -> Identity:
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


def _record(info: os.stat_result) -> dict[str, int]:
    # The exact original DataWindow public stat fields (not a payload digest).
    return {
        "dev": info.st_dev,
        "ino": info.st_ino,
        "uid": info.st_uid,
        "gid": info.st_gid,
        "mode": info.st_mode,
        "ctime_ns": info.st_ctime_ns,
    }


@dataclass(frozen=True)
class DataBefore:
    dev: int
    ino: int
    uid: int
    gid: int
    mode: int
    entry_count: int
    entry_metadata_sha256: str
    xattr_names: tuple[str, ...]


def _no_active() -> None:
    """Ordinary mechanics default; the native FixedResources always supplies active."""


def legacy_inventory(
    fd: int,
    excluded_births: Mapping[str, tuple[int, int]],
    *,
    active: Callable[[], None] = _no_active,
) -> dict[str, object]:
    """Original _inventory six-field rows and JSON bytes; only own born names excluded."""
    active()
    before = _record(os.fstat(fd))
    names = sorted(os.listdir(fd))
    require(len(names) <= MAX_TOP_ENTRIES + len(excluded_births), "DATA_ENTRY_BOUND")
    rows: list[list[object]] = []
    for name in names:
        active()
        require(name not in {"", ".", ".."} and "/" not in name, "DATA_ENTRY_NAME")
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
        if name in excluded_births:
            require((info.st_dev, info.st_ino) == excluded_births[name], "DATA_OWN_PREFIX_REPLACED")
            continue
        rows.append([name, info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid])
    active()
    attrs = sorted(os.listxattr(fd))
    require(_record(os.fstat(fd)) == before, "DATA_CHANGED_DURING_READ")
    return {"stat": before, "xattr_names": attrs, "entries": rows}


def recheck_legacy(
    fd: int,
    basis: DataBefore,
    excluded: Mapping[str, tuple[int, int]],
    *,
    active: Callable[[], None] = _no_active,
) -> dict[str, object]:
    require(
        (os.fstat(fd).st_dev, os.fstat(fd).st_ino) == (basis.dev, basis.ino), "DATA_INODE_CHANGED"
    )
    snapshot = legacy_inventory(fd, excluded, active=active)
    entries = cast("list[list[object]]", snapshot["entries"])
    digest = hashlib.sha256(canonical(entries)).hexdigest()
    require(
        len(entries) == basis.entry_count and digest == basis.entry_metadata_sha256,
        "DATA_LEGACY_ENTRIES_CHANGED",
    )
    require(snapshot["xattr_names"] == list(basis.xattr_names), "DATA_XATTR_NAMES_CHANGED")
    return {
        "entry_count": len(entries),
        "entry_metadata_sha256": digest,
        "xattr_names": snapshot["xattr_names"],
    }
