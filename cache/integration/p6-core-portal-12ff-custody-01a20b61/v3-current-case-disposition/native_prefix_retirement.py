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
import stat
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


def _retirement_identity(info: os.stat_result) -> tuple[int, ...]:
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


def _retirement_require(value: object, word: str) -> None:
    if not value:
        raise RuntimeError("TRADE_PORTAL_PREFIX_" + word)


def _close_retirement_fds(descriptors: list[int], primary: BaseException | None) -> None:
    failures: list[BaseException] = []
    while descriptors:
        descriptor = descriptors.pop()
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except OSError as error:
                failures.append(error)
    if failures:
        if primary is not None:
            prior = primary.__cause__
            raise primary from BaseExceptionGroup(
                "fresh prefix descriptors", ([prior] if prior else []) + failures
            )
        raise BaseExceptionGroup("fresh prefix descriptors", failures)


class _ClosedPrefixLinks:
    """Real names in ONE born prefix; retain O_PATH, never file payloads."""

    def __init__(self, active: Callable[[], None]) -> None:
        self.active = active
        self.rows: dict[tuple[int, int], tuple[int, ...]] = {}
        self.paths: dict[tuple[str, ...], tuple[int, int]] = {}
        self.remaining: dict[tuple[int, int], int] = {}
        self.fds: dict[tuple[int, int], int] = {}
        self.sealed = False

    def add(self, directory: int, name: str, parts: tuple[str, ...], row: tuple[int, ...]) -> None:
        self.active()
        regular = stat.S_ISREG(row[2])
        _retirement_require(regular or (stat.S_ISSOCK(row[2]) and row[5] == 1), "KIND_OR_LINKS")
        key = row[0], row[1]
        _retirement_require(not self.sealed and parts not in self.paths, "PLAN_CHANGED")
        _retirement_require(key not in self.rows or self.rows[key] == row, "ALIAS_METADATA_CHANGED")
        if regular and row[5] > 1 and key not in self.fds:
            descriptor = os.open(name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
            self.fds[key] = descriptor
            _retirement_require(
                _retirement_identity(os.fstat(descriptor)) == row, "ALIAS_HELD_CHANGED"
            )
        self.paths[parts] = key
        self.rows[key] = row
        self.remaining[key] = self.remaining.get(key, 0) + 1

    def seal(self) -> None:
        self.active()
        for key, row in self.rows.items():
            self.active()
            _retirement_require(self.remaining[key] == row[5], "LINKS_NOT_CLOSED_INSIDE_PREFIX")
            if key in self.fds:
                _retirement_require(
                    _retirement_identity(os.fstat(self.fds[key])) == row, "ALIAS_HELD_CHANGED"
                )
        self.sealed = True

    def unlink(
        self, parts: tuple[str, ...], directory: int, name: str, *, check: Callable[[], None]
    ) -> None:
        self.active()
        _retirement_require(self.sealed and parts in self.paths, "LEAF_NOT_PLANNED")
        key = self.paths[parts]
        before = self.rows[key]
        if key not in self.fds:
            self.fds[key] = os.open(
                name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
            )
        descriptor = self.fds[key]
        check()
        named = _retirement_identity(os.stat(name, dir_fd=directory, follow_symlinks=False))
        _retirement_require(
            named == before == _retirement_identity(os.fstat(descriptor)), "LEAF_CHANGED"
        )
        self.active()
        check()
        _retirement_require(
            _retirement_identity(os.stat(name, dir_fd=directory, follow_symlinks=False))
            == before
            == _retirement_identity(os.fstat(descriptor)),
            "LEAF_CHANGED",
        )
        os.unlink(name, dir_fd=directory)
        # Only this confirmed unlink can spend one link; the held inode supplies its new ctime.
        self.remaining[key] -= 1
        del self.paths[parts]
        after = _retirement_identity(os.fstat(descriptor))
        _retirement_require(
            after[:5] == before[:5]
            and after[5] == before[5] - 1
            and after[6:8] == before[6:8]
            and after[5] == self.remaining[key],
            "UNLINK_PROGRESS_UNRESOLVED",
        )
        self.rows[key] = after
        os.fsync(directory)
        if not self.remaining[key]:
            closing = self.fds.pop(key)
            os.close(
                closing
            )  # Consume ownership before an ambiguous close; never retry the number.

    def close(self, primary: BaseException | None = None) -> None:
        descriptors, self.fds = list(self.fds.values()), {}
        _close_retirement_fds(descriptors, primary)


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


def short_identity(info: os.stat_result) -> ShortIdentity:
    return identity(info)[:5]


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


def _map(value: object) -> Mapping[str, object]:
    require(type(value) is dict and all(type(key) is str for key in value), "PUBLIC_RECORD_SHAPE")
    return cast("Mapping[str, object]", value)


def _integer(value: object) -> int:
    require(type(value) is int and value >= 0, "PUBLIC_INTEGER")
    return cast("int", value)


def _stat(value: object) -> Identity:
    require(type(value) is list and len(value) == STAT_FIELDS, "PUBLIC_STAT_SHAPE")
    rows = cast("list[object]", value)
    return cast("Identity", tuple(_integer(item) for item in rows))


def close_owned(descriptors: list[int], primary: BaseException | None = None) -> None:
    """Consume only owned FDs once; retain the initiating exception/prior cause."""
    errors: list[BaseException] = []
    while descriptors:
        descriptor = descriptors.pop()
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except BaseException as error:  # noqa: BLE001 -- Attempt every owned close, including cancellation.
                errors.append(error)
    if errors:
        debt = BaseExceptionGroup("prefix descriptor retirement", errors)
        if primary is not None:
            primary.add_note("PREFIX_DESCRIPTOR_RETIREMENT_UNCONFIRMED")
            prior = vars(primary).get("prefix_descriptor_errors", ())
            prior_errors = prior if type(prior) is tuple else (prior,)
            vars(primary)["prefix_descriptor_errors"] = prior_errors + tuple(errors)
            if primary.__cause__ is None:
                primary.__cause__ = debt
            raise primary
        raise debt


@dataclass(frozen=True)
class Entry:
    parts: tuple[str, ...]
    stat: Identity


@dataclass(frozen=True)
class Edge:
    parent_fd: int
    name: str
    child_fd: int
    expected: ShortIdentity


@dataclass
class ParentLease:
    """Keep every ancestor FD until the entry effect, then recheck every named edge."""

    owner: Prefix
    descriptors: list[int]
    edges: tuple[Edge, ...]

    @property
    def fd(self) -> int:
        require(bool(self.descriptors), "PREFIX_PARENT_LEASE_CLOSED")
        return self.descriptors[-1]

    def check(self) -> None:
        self.owner.check()
        require(bool(self.descriptors), "PREFIX_PARENT_LEASE_CLOSED")
        require(
            short_identity(os.fstat(self.descriptors[0])) == self.owner.expected[:5],
            "PREFIX_PARENT_ROOT_FD_CHANGED",
        )
        for edge in self.edges:
            self.owner.active()
            held = os.fstat(edge.child_fd)
            named = os.stat(edge.name, dir_fd=edge.parent_fd, follow_symlinks=False)
            require(
                short_identity(held) == short_identity(named) == edge.expected,
                "PREFIX_ANCESTOR_EDGE_CHANGED",
            )

    def close(self, primary: BaseException | None = None) -> None:
        close_owned(self.descriptors, primary)


class Prefix:
    """Mechanics over real caller-owned FDs; no native UID assertion is made."""

    def __init__(
        self,
        parent_fd: int,
        name: str,
        expected: Identity,
        allowed_uids: frozenset[int],
        *,
        active: Callable[[], None],
    ) -> None:
        require(name not in {"", ".", ".."} and "/" not in name and "\\" not in name, "PREFIX_NAME")
        self.parent_fd = self.fd = -1
        self.name, self.expected, self.allowed_uids = name, expected, allowed_uids
        self.active = active
        self.entries: tuple[Entry, ...] | None = None
        self.links: _ClosedPrefixLinks | None = None
        self.removed = False
        owned: list[int] = []
        try:
            self.active()
            self.parent_fd = os.dup(parent_fd)
            owned.append(self.parent_fd)
            current = os.stat(name, dir_fd=self.parent_fd, follow_symlinks=False)
            require(
                identity(current) == expected and stat.S_ISDIR(current.st_mode),
                "PREFIX_BIRTH_CHANGED",
            )
            self.fd = os.open(name, DIR_FLAGS, dir_fd=self.parent_fd)
            owned.append(self.fd)
            require(identity(os.fstat(self.fd)) == expected, "PREFIX_HELD_CHANGED")
        except BaseException as error:
            self.parent_fd = self.fd = -1
            close_owned(owned, error)
            raise

    def check(self) -> None:
        self.active()
        require(self.fd >= 0 and self.parent_fd >= 0 and not self.removed, "PREFIX_CUSTODY_CLOSED")
        held = os.fstat(self.fd)
        named = os.stat(self.name, dir_fd=self.parent_fd, follow_symlinks=False)
        require(
            short_identity(held) == short_identity(named) == self.expected[:5],
            "PREFIX_ROOT_CHANGED",
        )

    def preflight(self) -> dict[str, object]:
        """Refuse a foreign entry anywhere before the first removal of this tree."""
        self.check()
        planned: list[Entry] = []
        links = _ClosedPrefixLinks(self.active)

        def walk(fd: int, parts: tuple[str, ...]) -> None:
            self.active()
            require(len(parts) <= MAX_DEPTH, "PREFIX_DEPTH_BOUND")
            before_dir = identity(os.fstat(fd))
            for name in sorted(os.listdir(fd)):
                self.active()
                require(name not in {"", ".", ".."} and "/" not in name, "PREFIX_ENTRY_NAME")
                row = identity(os.stat(name, dir_fd=fd, follow_symlinks=False))
                require(
                    row[0] == self.expected[0] and row[3] in self.allowed_uids,
                    "PREFIX_DEVICE_OR_UID",
                )
                if stat.S_ISDIR(row[2]):
                    self.active()
                    child = os.open(name, DIR_FLAGS, dir_fd=fd)
                    try:
                        require(identity(os.fstat(child)) == row, "PREFIX_CHILD_CHANGED")
                        walk(child, (*parts, name))
                    except BaseException as error:
                        close_owned([child], error)
                        raise
                    else:
                        close_owned([child])
                else:
                    links.add(fd, name, (*parts, name), row)
                require(
                    identity(os.stat(name, dir_fd=fd, follow_symlinks=False)) == row,
                    "PREFIX_ENTRY_CHANGED",
                )
                planned.append(Entry((*parts, name), row))
                require(len(planned) <= MAX_PREFIX_ENTRIES, "PREFIX_COUNT_BOUND")
            self.active()
            require(identity(os.fstat(fd)) == before_dir, "PREFIX_DIRECTORY_CHANGED")

        try:
            walk(self.fd, ())
            links.seal()
            self.check()
            current_plan = tuple(planned)
            if self.entries is not None:
                require(current_plan == self.entries, "PREFIX_PLAN_CHANGED")
            else:
                self.entries = current_plan
        except BaseException as primary:  # Incomplete plans cannot leak held inode custody.
            links.close(primary)
            raise
        previous, self.links = self.links, links
        if previous is not None:
            previous.close()
        return {
            "dev": self.expected[0],
            "ino": self.expected[1],
            "entries": len(planned),
            "private_content_read": False,
        }

    def _parent(
        self, parts: tuple[str, ...], index: Mapping[tuple[str, ...], Identity]
    ) -> ParentLease:
        self.check()
        fd = os.dup(self.fd)
        descriptors = [fd]
        edges: list[Edge] = []
        try:
            walked: tuple[str, ...] = ()
            for name in parts:
                self.active()
                walked = (*walked, name)
                expected = index[walked]
                named = os.stat(name, dir_fd=fd, follow_symlinks=False)
                require(
                    short_identity(named) == expected[:5] and stat.S_ISDIR(named.st_mode),
                    "PREFIX_ANCESTOR_CHANGED",
                )
                child = os.open(name, DIR_FLAGS, dir_fd=fd)
                descriptors.append(child)
                require(
                    short_identity(os.fstat(child)) == expected[:5],
                    "PREFIX_ANCESTOR_FD_CHANGED",
                )
                edges.append(Edge(fd, name, child, expected[:5]))
                fd = child
        except BaseException as error:
            close_owned(descriptors, error)
            raise
        else:
            return ParentLease(self, descriptors, tuple(edges))

    def retire(self) -> dict[str, object]:
        self.check()
        require(self.entries is not None, "PREFIX_PREFLIGHT_REQUIRED")
        entries = cast("tuple[Entry, ...]", self.entries)
        index = {entry.parts: entry.stat for entry in entries}
        # Re-preflight the complete local tree before any destructive boundary.
        previous = self.entries
        self.preflight()
        require(self.entries == previous, "PREFIX_PLAN_CHANGED")
        for entry in sorted(entries, key=lambda item: (-len(item.parts), item.parts)):
            self.active()
            parent = self._parent(entry.parts[:-1], index)
            try:
                # Includes a fresh cheap timer/held-FD check after all opens.
                # A renamed ancestor must not redirect removal into its old FD.
                parent.check()
                current = identity(
                    os.stat(entry.parts[-1], dir_fd=parent.fd, follow_symlinks=False)
                )
                if stat.S_ISDIR(entry.stat[2]):
                    # Our child removals legitimately change directory times/link counts.
                    require(current[:5] == entry.stat[:5], "PREFIX_DIRECTORY_REPLACED")
                    os.rmdir(entry.parts[-1], dir_fd=parent.fd)
                    os.fsync(parent.fd)
                else:
                    links = cast(
                        "_ClosedPrefixLinks", self.links
                    )  # Set by the completed preflight above.
                    links.unlink(entry.parts, parent.fd, entry.parts[-1], check=parent.check)
            except BaseException as error:
                parent.close(error)
                raise
            else:
                parent.close()
        self.check()
        os.rmdir(self.name, dir_fd=self.parent_fd)
        os.fsync(self.parent_fd)
        self.removed = True
        return {
            "dev": self.expected[0],
            "ino": self.expected[1],
            "removed": True,
            "entries": len(entries),
        }

    def close(self, primary: BaseException | None = None) -> None:
        fds, self.parent_fd, self.fd = [self.parent_fd, self.fd], -1, -1
        if self.links is not None:
            owned_links, self.links = self.links, None
            fds.extend(owned_links.fds.values())
            owned_links.fds = {}
        close_owned(fds, primary)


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


def restore_data_fd(
    fd: int,
    basis: DataBefore,
    *,
    check_named: Callable[[], None],
    active: Callable[[], None] = _no_active,
) -> dict[str, int]:
    """Restore only the held original DATA inode after its caller proves five gone."""
    active()
    check_named()
    recheck_legacy(fd, basis, {}, active=active)
    active()
    os.fchmod(fd, stat.S_IMODE(basis.mode))
    active()
    check_named()
    os.fchown(fd, basis.uid, basis.gid)
    active()
    check_named()
    os.fsync(fd)
    after = _record(os.fstat(fd))
    require(
        (after["dev"], after["ino"], after["uid"], after["gid"], after["mode"])
        == (basis.dev, basis.ino, basis.uid, basis.gid, basis.mode),
        "DATA_RESTORE_UNCONFIRMED",
    )
    recheck_legacy(fd, basis, {}, active=active)
    return after


class FixedResources:
    """Closed five-prefix adapter over caller-held verified '/', '/run', '/data' FDs."""

    def __init__(
        self,
        held_parents: Mapping[str, int],
        initial_public_facts: Mapping[str, object],
        *,
        guard: Callable[[], None],
        active: Callable[[], None],
    ) -> None:
        require(set(held_parents) == {"/", "/run", "/data"}, "HELD_PARENTS_SHAPE")
        self.parents: dict[str, int] = {}
        self.prefixes: dict[str, Prefix] = {}
        self.removed: list[dict[str, object]] = []
        self.guard, self.active, self.preflighted, self.restored = guard, active, False, False
        self.closed = False
        public = _map(initial_public_facts["public_records"])
        original = _map(_map(public["data_before"])["public"])
        before = _map(original["stat"])
        require(
            original["disposition"] == "LEGACY"
            and original["reader_witness"] is None
            and original["xattr_names"] == [],
            "DATA_ORIGINAL_CONTRACT",
        )
        digest = original["entry_metadata_sha256"]
        require(
            type(digest) is str
            and len(digest) == DIGEST_WIDTH
            and all(c in "0123456789abcdef" for c in digest),
            "DATA_DIGEST_SHAPE",
        )
        self.basis = DataBefore(
            _integer(before["dev"]),
            _integer(before["ino"]),
            _integer(before["uid"]),
            _integer(before["gid"]),
            _integer(before["mode"]),
            _integer(original["entry_count"]),
            cast("str", digest),
            (),
        )
        require(
            (self.basis.uid, self.basis.gid, self.basis.mode) == (1000, 1000, stat.S_IFDIR | 0o750),
            "DATA_ORIGINAL_METADATA",
        )
        data_now = _map(initial_public_facts["data_parent_metadata_only"])
        require(
            data_now["state"] == "PRESENT" and data_now["symlink"] is False, "DATA_PRESENT_REQUIRED"
        )
        self.data_initial = _stat(data_now["stat"])
        require(
            self.data_initial[:2] == (self.basis.dev, self.basis.ino)
            and self.data_initial[2:5] == (stat.S_IFDIR | 0o755, 0, 0),
            "DATA_MEASURED_METADATA",
        )
        raw_prefixes = _map(initial_public_facts["fixed_prefix_metadata_only"])
        births: dict[str, tuple[int, int]] = {}
        for value in public.values():
            record = _map(value)
            if "public" not in record:
                continue
            row = _map(record["public"])
            path = row.get("path")
            if type(path) is str and path in PREFIX_OWNERS:
                require(path not in births, "PREFIX_DUPLICATE_BIRTH")
                raw_id = row.get("identity")
                require(type(raw_id) is list and len(raw_id) == BIRTH_FIELDS, "PREFIX_BIRTH_SHAPE")
                ids = cast("list[object]", raw_id)
                births[path] = (_integer(ids[0]), _integer(ids[1]))
        require(set(births) == set(PREFIX_OWNERS), "PREFIX_BIRTHS_REQUIRED")
        self.expected: dict[str, Identity] = {}
        for path, (uid, gid, mode, _retirement_uid) in PREFIX_OWNERS.items():
            record = _map(raw_prefixes[path])
            require(
                record["state"] == "PRESENT" and record["symlink"] is False,
                "PREFIX_PRESENT_REQUIRED",
            )
            stat_row = _stat(record["stat"])
            require(
                stat_row[:2] == births[path] and stat_row[2:5] == (stat.S_IFDIR | mode, uid, gid),
                "PREFIX_MEASURED_METADATA",
            )
            self.expected[path] = stat_row
        self.excluded = {"portal": births["/data/portal"], "sb": births["/data/sb"]}
        try:
            for name, fd in held_parents.items():
                self.parents[name] = os.dup(fd)
                require(
                    stat.S_ISDIR(os.fstat(self.parents[name]).st_mode), "HELD_PARENT_NOT_DIRECTORY"
                )
            self._check_data()
            require(
                identity(os.fstat(self.parents["/data"])) == self.data_initial,
                "DATA_INITIAL_CHANGED",
            )
        except BaseException as error:
            self.close(error)
            raise

    def _check_data(self) -> None:
        self.active()
        require(not self.closed, "RESOURCE_CUSTODY_CLOSED")
        held = os.fstat(self.parents["/data"])
        named = os.stat("data", dir_fd=self.parents["/"], follow_symlinks=False)
        require(short_identity(held) == short_identity(named), "DATA_NAMED_HELD_CHANGED")
        require(
            (held.st_dev, held.st_ino) == (self.basis.dev, self.basis.ino),
            "DATA_ORIGINAL_INODE_CHANGED",
        )
        allowed = {
            (0, 0, stat.S_IFDIR | 0o755),
            (0, 0, stat.S_IFDIR | 0o750),
            (self.basis.uid, self.basis.gid, self.basis.mode),
        }
        require((held.st_uid, held.st_gid, held.st_mode) in allowed, "DATA_METADATA_STATE_CHANGED")

    def recheck_legacy_entries(self) -> dict[str, object]:
        self._check_data()
        return recheck_legacy(self.parents["/data"], self.basis, self.excluded, active=self.active)

    def preflight(self) -> dict[str, object]:
        require(not self.preflighted, "PREFLIGHT_ALREADY_DONE")
        self.guard()
        self._check_data()
        legacy = self.recheck_legacy_entries()
        trees: dict[str, object] = {}
        for path in RETIRE_ORDER:
            parent_name, name = path.rsplit("/", 1)
            prefix = Prefix(
                self.parents[parent_name],
                name,
                self.expected[path],
                frozenset({0, PREFIX_OWNERS[path][3]}),
                active=self.active,
            )
            self.prefixes[path] = prefix
            trees[path] = prefix.preflight()
        self.preflighted = True
        return {"prefixes": trees, "legacy": legacy, "private_content_read": False}

    def retire_prefix(self, path: str) -> dict[str, object]:
        require(
            self.preflighted and path in PREFIX_OWNERS and not self.restored, "RETIRE_PREFIX_STATE"
        )
        require(len(self.removed) < len(RETIRE_ORDER), "ALL_PREFIXES_ALREADY_REMOVED")
        require(path == RETIRE_ORDER[len(self.removed)], "RETIRE_PREFIX_ORDER")
        self.guard()  # Original lock/boot/dead-owner/caps, once per prefix boundary.
        self.recheck_legacy_entries()
        prefix = self.prefixes[path]
        report = {"path": path, **prefix.retire()}
        self.removed.append(report)
        return report

    def _five_absent(self) -> None:
        require(len(self.removed) == len(RETIRE_ORDER), "FIVE_PREFIXES_NOT_RETIRED")
        for path in RETIRE_ORDER:
            self.active()
            parent, name = path.rsplit("/", 1)
            try:
                os.stat(name, dir_fd=self.parents[parent], follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise RetirementRefusedError("PREFIX_STILL_PRESENT")

    def restore_data(self) -> dict[str, object]:
        require(self.preflighted and not self.restored, "RESTORE_DATA_STATE")
        self.guard()
        self._five_absent()
        self.recheck_legacy_entries()
        after = restore_data_fd(
            self.parents["/data"], self.basis, check_named=self._check_data, active=self.active
        )
        self.restored = True
        return {
            "restored": True,
            "after": after,
            "legacy": self.recheck_legacy_entries(),
            "ctime_massaged": False,
        }

    def verify_final(self) -> dict[str, object]:
        require(self.restored, "RESTORE_NOT_COMPLETE")
        self.guard()
        self._five_absent()
        self._check_data()
        actual = os.fstat(self.parents["/data"])
        require(
            (actual.st_uid, actual.st_gid, actual.st_mode)
            == (self.basis.uid, self.basis.gid, self.basis.mode),
            "DATA_FINAL_METADATA",
        )
        return {
            "prefixes": self.removed,
            "data_restored": True,
            "legacy": recheck_legacy(self.parents["/data"], self.basis, {}, active=self.active),
            "namespace_or_uncertainty_changed": False,
        }

    def close(self, primary: BaseException | None = None) -> None:
        if self.closed:
            return
        self.closed = True
        descriptors: list[int] = []
        for prefix in self.prefixes.values():
            descriptors.extend([prefix.parent_fd, prefix.fd])
            prefix.parent_fd = prefix.fd = -1
        descriptors.extend(self.parents.values())
        self.parents.clear()
        close_owned(descriptors, primary)
