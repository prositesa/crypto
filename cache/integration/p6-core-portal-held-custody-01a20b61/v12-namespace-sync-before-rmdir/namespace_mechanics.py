"""Metadata-only installed-role namespace removal; caller retains the marker."""

from __future__ import annotations

# ruff: noqa: INP001 -- Standalone CACHE disposition mechanism, not a product API.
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


def remove_entries(  # noqa: PLR0912, PLR0915 -- Keep the original guarded sequence together; sync each directory just before its removal.
    directory: int,
    expected: dict[str, Identity],
    *,
    uid: int,
    gid: int,
    active: Callable[[], None],
    marker: str = "uncertainty.json",
    progress: NamespaceProgress | None = None,
) -> int:
    """Whole preflight first; every unlink/rmdir rechecks its held/named identity."""
    require(
        capture(directory, uid=uid, gid=gid, active=active) == expected,
        "NAMESPACE_PREFLIGHT_CHANGED",
    )
    require(marker in expected, "NAMESPACE_MARKER_REQUIRED")
    observed = progress if progress is not None else NamespaceProgress()
    root_identity = identity(os.fstat(directory))[:5]
    # A prior partial attempt may leave empty but unsynced directories.
    # Every still-present directory, including the root, carries that debt.
    observed.dirty_parents.update(
        {"", *(name for name, meta in expected.items() if stat.S_ISDIR(meta[2]))}
    )
    remaining: dict[str, int] = {}
    for relative in expected:
        if relative != marker:
            parent_name = relative.rpartition("/")[0]
            remaining[parent_name] = remaining.get(parent_name, 0) + 1
    removed = 0
    for relative in sorted(expected, key=lambda name: (-name.count("/"), name)):
        if relative == marker:
            continue
        active()
        parts = relative.split("/")
        parent = directory
        opened: list[int] = []
        edges: list[tuple[int, str, int, Identity]] = []
        try:
            for part in parts[:-1]:
                child = os.open(part, DIRECTORY, dir_fd=parent)
                opened.append(child)
                prefix = "/".join(parts[: len(opened)])
                require(
                    identity(os.fstat(child))[:5] == expected[prefix][:5],
                    "NAMESPACE_PARENT_CHANGED",
                )
                edges.append((parent, part, child, expected[prefix]))
                parent = child
            for outer, name, held, old_parent in edges:
                require(
                    identity(os.fstat(held))[:5]
                    == old_parent[:5]
                    == identity(os.stat(name, dir_fd=outer, follow_symlinks=False))[:5],
                    "NAMESPACE_PARENT_NAMED_CHANGED",
                )
            active()
            for outer, name, held, old_parent in edges:
                require(
                    identity(os.fstat(held))[:5]
                    == old_parent[:5]
                    == identity(os.stat(name, dir_fd=outer, follow_symlinks=False))[:5],
                    "NAMESPACE_PARENT_NAMED_CHANGED",
                )
            old = expected[relative]
            now = identity(os.stat(parts[-1], dir_fd=parent, follow_symlinks=False))
            if stat.S_ISDIR(old[2]):
                require(now[:5] == old[:5], "NAMESPACE_DIRECTORY_CHANGED")
                child = os.open(parts[-1], DIRECTORY, dir_fd=parent)
                opened.append(child)
                require(identity(os.fstat(child))[:5] == now[:5], "NAMESPACE_FD_CHANGED")
                parent_name = relative
                observed.in_flight = "DIRECTORY_FSYNC"
                os.fsync(child)
                observed.confirmed_directory_syncs += 1
                observed.dirty_parents.discard(relative)
                observed.in_flight = "NONE"
                # A blocking sync cannot turn stale pre-sync checks into authority.
                active()
                for outer, name, held, old_parent in edges:
                    require(
                        identity(os.fstat(held))[:5]
                        == old_parent[:5]
                        == identity(os.stat(name, dir_fd=outer, follow_symlinks=False))[:5],
                        "NAMESPACE_PARENT_NAMED_CHANGED",
                    )
                require(
                    identity(os.fstat(child))[:5]
                    == old[:5]
                    == identity(os.stat(parts[-1], dir_fd=parent, follow_symlinks=False))[:5],
                    "NAMESPACE_DIRECTORY_CHANGED",
                )
                observed.in_flight = "RMDIR"
                os.rmdir(parts[-1], dir_fd=parent)
            else:
                require(now == old, "NAMESPACE_LEAF_CHANGED")
                observed.in_flight = "UNLINK"
                os.unlink(parts[-1], dir_fd=parent)
            observed.confirmed_mutations += 1
            parent_name = relative.rpartition("/")[0]
            observed.dirty_parents.add(parent_name)
            observed.in_flight = "NONE"
            remaining[parent_name] -= 1
            if remaining[parent_name] == 0:
                active()
                for outer, name, held, old_parent in edges:
                    require(
                        identity(os.fstat(held))[:5]
                        == old_parent[:5]
                        == identity(os.stat(name, dir_fd=outer, follow_symlinks=False))[:5],
                        "NAMESPACE_PARENT_NAMED_CHANGED",
                    )
                # Keep the original last-child active/edge checks. The parent
                # is synced at its own guarded rmdir boundary (or root return).
            removed += 1
        finally:
            close_all(tuple(reversed(opened)), sys.exception())
    active()
    require(identity(os.fstat(directory))[:5] == root_identity, "NAMESPACE_ROOT_CHANGED")
    parent_name = ""
    observed.in_flight = "DIRECTORY_FSYNC"
    os.fsync(directory)
    observed.confirmed_directory_syncs += 1
    observed.dirty_parents.discard("")
    observed.in_flight = "NONE"
    active()
    require(identity(os.fstat(directory))[:5] == root_identity, "NAMESPACE_ROOT_CHANGED")
    require(os.listdir(directory) == [marker], "NAMESPACE_UNEXPECTED_FINAL_ENTRIES")
    require(not observed.dirty_parents, "NAMESPACE_DURABILITY_PENDING")
    observed.complete = True
    return removed
