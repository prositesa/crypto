# ruff: noqa: INP001 -- Standalone CACHE disposition mechanism, not a product API.

"""Metadata-only installed-role namespace removal; caller retains the marker."""

from __future__ import annotations

import os
import stat
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable


DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


ENTRY_LIMIT = 20_000


Identity = tuple[int, ...]


class NamespaceRefusedError(ValueError):
    """Unknown, changed or foreign entries remain untouched."""


class NamespaceProgress:
    """Closed public lower bounds; an uncertain syscall never becomes a census."""

    def __init__(self) -> None:
        self.confirmed_mutations = 0
        self.confirmed_directory_syncs = 0
        self.in_flight = "NONE"
        self.dirty_parents: set[str] = set()
        self.complete = False

    def public(self) -> dict[str, int | str | bool]:
        return {
            "confirmed_mutation_return_lower_bound": self.confirmed_mutations,
            "confirmed_directory_syncs": self.confirmed_directory_syncs,
            "in_flight": self.in_flight,
            "pending_durability": bool(self.dirty_parents) or self.in_flight != "NONE",
            "all_required_directory_syncs_confirmed": self.complete,
        }


def require(ok: object, word: str) -> None:
    if not ok:
        raise NamespaceRefusedError(word)


def identity(meta: os.stat_result) -> Identity:
    return (
        meta.st_dev,
        meta.st_ino,
        meta.st_mode,
        meta.st_uid,
        meta.st_gid,
        meta.st_nlink,
        meta.st_size,
        meta.st_mtime_ns,
        meta.st_ctime_ns,
    )


def close_all(fds: tuple[int, ...], primary: BaseException | None) -> None:
    errors: list[BaseException] = []
    for descriptor in fds:
        try:
            os.close(descriptor)
        except OSError as error:
            errors.append(error)
    if errors:
        if primary is not None:
            prior = primary.__cause__
            causes = ([prior] if prior is not None else []) + errors
            raise primary from BaseExceptionGroup("namespace FD retirement", causes)
        raise BaseExceptionGroup("namespace FD retirement", errors)


def capture(
    directory: int, *, uid: int, gid: int, active: Callable[[], None]
) -> dict[str, Identity]:
    """Original CLEAN kinds/ownership/device/nlink guards, without any content read."""
    root = os.fstat(directory)
    result: dict[str, Identity] = {}

    def walk(parent: int, prefix: str) -> None:
        for name in sorted(os.listdir(parent)):
            active()
            relative = prefix + name
            before = os.stat(name, dir_fd=parent, follow_symlinks=False)
            require(
                before.st_dev == root.st_dev and (before.st_uid, before.st_gid) == (uid, gid),
                "NAMESPACE_FOREIGN_OWNERSHIP_OR_DEVICE",
            )
            require(len(result) < ENTRY_LIMIT, "NAMESPACE_ENTRY_LIMIT")
            result[relative] = identity(before)
            if stat.S_ISDIR(before.st_mode):
                child = os.open(name, DIRECTORY, dir_fd=parent)
                try:
                    require(identity(os.fstat(child)) == identity(before), "NAMESPACE_FD_CHANGED")
                    walk(child, relative + "/")
                finally:
                    close_all((child,), sys.exception())
            else:
                require(
                    (stat.S_ISREG(before.st_mode) or stat.S_ISLNK(before.st_mode))
                    and before.st_nlink == 1,
                    "NAMESPACE_ENTRY_KIND_OR_LINKS",
                )
            require(
                identity(os.stat(name, dir_fd=parent, follow_symlinks=False)) == identity(before),
                "NAMESPACE_NAMED_CHANGED",
            )

    walk(directory, "")
    active()
    require(identity(os.fstat(directory))[:5] == identity(root)[:5], "NAMESPACE_ROOT_CHANGED")
    return result
