"""The existing FN27 census/retention policy on retained snapshot-directory custody.

This synchronous adapter runs off the Core loop under its original service owner. It does not
create directories, copy databases, change retention policy or remove incomplete/refused files.
Unknown names and foreign filesystem objects are metadata only. A fresh census supplies every
prune selection; both selected artifacts are checked again before the marker-first deletion.
The original Directory kernel leases exclude cooperating snapshot publishers during I/O.
"""

from __future__ import annotations

import errno
import hashlib
import os
import stat
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, replace
from threading import Lock
from typing import TYPE_CHECKING, Final, Self

from trader.store.snapshots import (
    Directory,
    DurableIO,
    FileIdentity,
    OriginalSnapshotFailureOwner,
    SnapshotError,
)
from trader_domain.backup_model import (
    DEFAULT_CAP_BYTES,
    KIND_DIRECTORIES,
    MARKER_MAX_BYTES,
    SNAPSHOT_ROOT,
    DirectoryListing,
    ListedFile,
    Snapshot,
    SnapshotCensus,
    SnapshotEntryKind,
    SnapshotKind,
    classify_snapshot_entry,
    decode_marker,
    marker_name,
    prune_paths,
    retention_plan,
    snapshot_census,
)

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path
    from types import TracebackType
    from typing import Literal

    from trader.store.snapshots import SnapshotBudget

_READ_FLAGS: Final = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
_READ_BYTES: Final = 64 * 1024  # bounded I/O buffer, not a time or throughput claim


@dataclass(frozen=True, slots=True)
class PruneDebt:
    """Observed effects of one unfinished removal; these flags grant no permission."""

    marker_path: str
    snapshot_path: str
    marker_removed: bool = False
    marker_synced: bool = False
    snapshot_removed: bool = False
    snapshot_synced: bool = False


@dataclass(frozen=True, slots=True)
class PruneResult:
    """The fresh policy input and removals completed by this operation only."""

    census: SnapshotCensus
    kept: tuple[Snapshot, ...]
    removed_paths: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _Stamp:
    identity: FileIdentity
    changed_ns: int

    @classmethod
    def of(cls, observed: os.stat_result) -> _Stamp:
        return cls(FileIdentity.from_stat(observed), observed.st_ctime_ns)


_PRIVATE_FILE_MODE = 0o600


def _owned_file(observed: os.stat_result, owner_uid: int) -> bool:
    return (
        stat.S_ISREG(observed.st_mode)
        and observed.st_uid == owner_uid
        and stat.S_IMODE(observed.st_mode) == _PRIVATE_FILE_MODE
        and observed.st_nlink == 1
    )


def _storage_fault(error: BaseException) -> bool:
    if isinstance(error, BaseExceptionGroup):
        return any(_storage_fault(child) for child in error.exceptions)
    return isinstance(error, OSError) and error.errno in {errno.EIO, errno.ENOSPC, errno.EDQUOT}


def _check_file(directory: Directory, name: str, fd: int, expected: _Stamp) -> None:
    directory.check()
    held = os.fstat(fd)
    named = os.stat(name, dir_fd=directory.fd, follow_symlinks=False)
    if (
        not _owned_file(held, directory.owner_uid)
        or not _owned_file(named, directory.owner_uid)
        or _Stamp.of(held) != expected
        or _Stamp.of(named) != expected
    ):
        raise SnapshotError("snapshot artifact identity or ownership changed")


@contextmanager
def _opened(directory: Directory, name: str, expected: _Stamp) -> Iterator[int]:
    try:
        fd = os.open(name, _READ_FLAGS, dir_fd=directory.fd)
    except BaseException as error:
        directory.record_failure(error)
        raise
    try:
        _check_file(directory, name, fd, expected)
        yield fd
    except BaseException as primary:
        directory.record_failure(primary)
        try:
            os.close(fd)
        except BaseException as cleanup:  # noqa: BLE001 -- Preserve independent FD-close debt alongside the original read failure.
            directory.record_failure(cleanup)
            raise BaseExceptionGroup("snapshot read and close failed", [primary, cleanup]) from None
        raise
    else:
        try:
            os.close(fd)
        except BaseException as error:
            directory.record_failure(error)
            raise


def _digest(fd: int, budget: SnapshotBudget) -> tuple[int, str]:
    offset, digest = 0, hashlib.sha256()
    while True:
        budget.check()
        data = os.pread(fd, _READ_BYTES, offset)
        if not data:
            return offset, digest.hexdigest()
        digest.update(data)
        offset += len(data)


def _file_facts(
    directory: Directory, name: str, expected: _Stamp, budget: SnapshotBudget
) -> ListedFile:
    with _opened(directory, name, expected) as fd:
        size, digest = _digest(fd, budget)
        _check_file(directory, name, fd, expected)
        if size != expected.identity.size_bytes:
            raise SnapshotError("snapshot artifact size changed during its read")
        return ListedFile(size, digest)


def _marker_bytes(
    directory: Directory, name: str, expected: _Stamp, budget: SnapshotBudget
) -> bytes:
    with _opened(directory, name, expected) as fd:
        budget.check()
        data = os.pread(fd, MARKER_MAX_BYTES + 1, 0)
        _check_file(directory, name, fd, expected)
        return data


def _listing(
    directory: Directory, kind: SnapshotKind, budget: SnapshotBudget
) -> tuple[DirectoryListing, dict[str, _Stamp]]:
    files: dict[str, ListedFile] = {}
    markers: dict[str, bytes] = {}
    foreign: list[str] = []
    stamps: dict[str, _Stamp] = {}
    directory.check()
    for name in sorted(os.listdir(directory.fd)):  # noqa: PTH208 -- Enumerate the original pinned directory FD.
        budget.check()
        entry = classify_snapshot_entry(name, kind=kind)
        observed = os.stat(name, dir_fd=directory.fd, follow_symlinks=False)
        if entry is SnapshotEntryKind.FOREIGN or not _owned_file(observed, directory.owner_uid):
            foreign.append(name)
            continue
        expected = _Stamp.of(observed)
        if entry is SnapshotEntryKind.SNAPSHOT:
            files[name] = _file_facts(directory, name, expected, budget)
        else:
            markers[name] = _marker_bytes(directory, name, expected, budget)
        stamps[name] = expected
    directory.check()
    return DirectoryListing(files, markers, tuple(foreign)), stamps


@dataclass(frozen=True, slots=True)
class _Census:
    value: SnapshotCensus
    directories: dict[SnapshotKind, Directory]
    stamps: dict[SnapshotKind, dict[str, _Stamp]]


class SnapshotDirectory:
    """One original snapshot root lease; no create, retry, deletion list or trading authority.

    Retain this object through an unfinished prune. A storage failure permanently stops its
    mutations. An interrupted marker-first removal retains its actual debt and errors; a new
    call does not silently finish, discard or replace them.
    """

    def __init__(
        self,
        directory: Path,
        *,
        owner_uid: int,
        failure_owner: OriginalSnapshotFailureOwner | None = None,
    ) -> None:
        if directory.name != SNAPSHOT_ROOT:
            raise SnapshotError("the original snapshot root directory is required")
        self._io = DurableIO(failure_owner=failure_owner)
        self._root = Directory(directory, owner_uid, durability=self._io)
        self._state = Lock()
        self._active: Literal["census", "prune", "close"] | None = None
        self._closed = False
        self._close_error: BaseException | None = None
        self._last_error: BaseException | None = None
        self._debt: PruneDebt | None = None
        self._removed: list[str] = []

    @property
    def durability_failed(self) -> bool:
        return self._io.failed

    @property
    def prune_debt(self) -> PruneDebt | None:
        return self._debt

    @property
    def removed_paths(self) -> tuple[str, ...]:
        return tuple(self._removed)

    @property
    def last_error(self) -> BaseException | None:
        return self._last_error

    def _check(self, budget: SnapshotBudget) -> None:
        if self._closed:
            raise SnapshotError("snapshot directory owner is closed")
        budget.check()
        self._root.check()

    @contextmanager
    def _admit(self, operation: Literal["census", "prune"]) -> Iterator[None]:
        # Reserve actual FD custody under metadata exclusion; every I/O happens off-lock.
        with self._state:
            if self._active is not None:
                raise SnapshotError("a snapshot directory operation is already active")
            if self._closed:
                raise SnapshotError("snapshot directory owner is closed")
            self._active = operation
        try:
            yield
        finally:
            with self._state:
                self._active = None

    def _census(self, stack: ExitStack, budget: SnapshotBudget) -> _Census:
        self._check(budget)
        listing: dict[str, DirectoryListing | None] = {}
        directories: dict[SnapshotKind, Directory] = {}
        stamps: dict[SnapshotKind, dict[str, _Stamp]] = {}
        foreign: list[str] = []
        kinds = {name: kind for kind, name in KIND_DIRECTORIES.items()}
        for name in sorted(os.listdir(self._root.fd)):  # noqa: PTH208 -- Enumerate the original pinned directory FD.
            self._check(budget)
            observed = os.stat(name, dir_fd=self._root.fd, follow_symlinks=False)
            kind = kinds.get(name)
            if (
                not stat.S_ISDIR(observed.st_mode)
                or observed.st_uid != self._root.owner_uid
                or observed.st_mode & 0o022
            ):
                foreign.append(name)
            elif kind is None:
                listing[name] = None  # unknown directory: no traversal or content read
            else:
                directory = stack.enter_context(
                    Directory(self._root.path / name, self._root.owner_uid, durability=self._io)
                )
                if directory.key != (observed.st_dev, observed.st_ino):
                    raise SnapshotError("snapshot kind directory changed before custody")
                directories[kind] = directory
                listing[name], stamps[kind] = _listing(directory, kind, budget)
        self._check(budget)
        return _Census(snapshot_census(listing, foreign_root=tuple(foreign)), directories, stamps)

    def census(self, budget: SnapshotBudget) -> SnapshotCensus:
        """Observe current owned artifacts; foreign and pending names remain untouched."""
        with self._admit("census"):
            try:
                with ExitStack() as stack:
                    return self._census(stack, budget).value
            except BaseException as error:
                self._record_failure(error)
                raise

    def _record_failure(self, error: BaseException) -> None:
        self._io.record_failure(error)
        if _storage_fault(error):
            self._io.poison()
        self._last_error = error

    def _prune_one(self, row: Snapshot, captured: _Census, budget: SnapshotBudget) -> None:
        directory, stamps = captured.directories[row.kind], captured.stamps[row.kind]
        name, marker = row.snapshot_id, marker_name(row.snapshot_id)
        with (
            _opened(directory, name, stamps[name]) as source,
            _opened(directory, marker, stamps[marker]) as complete,
        ):
            budget.check()
            payload = os.pread(complete, MARKER_MAX_BYTES + 1, 0)
            recorded = decode_marker(payload)
            size, digest = _digest(source, budget)
            if (recorded.name, recorded.kind, recorded.size_bytes, recorded.sha256) != (
                name,
                row.kind,
                size,
                digest,
            ) or size != row.size_bytes:
                raise SnapshotError("selected snapshot no longer matches its COMPLETE marker")
            _check_file(directory, name, source, stamps[name])
            _check_file(directory, marker, complete, stamps[marker])
            self._check(budget)
            self._io.mutation()
            marker_path, snapshot_path = prune_paths(row)
            self._debt = PruneDebt(marker_path, snapshot_path)
            os.unlink(marker, dir_fd=directory.fd)
            self._removed.append(marker_path)
            self._debt = replace(self._debt, marker_removed=True)
            self._io.sync(directory.fd)
            self._debt = replace(self._debt, marker_synced=True)
            # Cancellation after marker publication leaves an honest incomplete file.
            self._check(budget)
            _check_file(directory, name, source, stamps[name])
            self._io.mutation()
            os.unlink(name, dir_fd=directory.fd)
            self._removed.append(snapshot_path)
            self._debt = replace(self._debt, snapshot_removed=True)
            self._io.sync(directory.fd)
            self._debt = replace(self._debt, snapshot_synced=True)
            self._debt = None

    def prune(self, budget: SnapshotBudget, *, cap_bytes: int = DEFAULT_CAP_BYTES) -> PruneResult:
        """Apply the existing policy only to fresh, verified COMPLETE snapshots.

        No incomplete, refused, foreign or pending artifact is deleted. A marker deletion is
        fsynced before its database deletion; both actual effects and failures remain retained.
        """
        with self._admit("prune"):
            return self._prune(budget, cap_bytes=cap_bytes)

    def _prune(self, budget: SnapshotBudget, *, cap_bytes: int) -> PruneResult:
        self._io.mutation()
        if self._debt is not None:
            raise SnapshotError("an earlier snapshot prune has unresolved removal debt")
        self._removed = []
        try:
            with ExitStack() as stack:
                captured = self._census(stack, budget)
                policy = retention_plan(captured.value.complete, cap_bytes=cap_bytes)
                for row in policy.prune:
                    self._prune_one(row, captured, budget)
                return PruneResult(captured.value, policy.keep, tuple(self._removed))
        except BaseException as error:
            self._record_failure(error)
            raise

    def close(self) -> None:
        with self._state:
            if self._active is not None:
                raise SnapshotError("a snapshot directory operation is already active")
            if self._closed:
                if self._close_error is not None:
                    raise self._close_error
                return
            self._active = "close"
            self._closed = True
        try:
            self._root.close()
        except BaseException as error:
            self._close_error = error
            raise
        finally:
            with self._state:
                self._active = None

    def __enter__(self) -> Self:
        if self._closed:
            raise SnapshotError("snapshot directory owner is closed")
        return self

    def __exit__(
        self,
        _: type[BaseException] | None,
        error: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        try:
            self.close()
        except BaseException as cleanup:
            if error is None or cleanup is error:
                raise
            raise BaseExceptionGroup(
                "snapshot operation and close failed", [error, cleanup]
            ) from None
