"""The fixed FN27 snapshot cycle on the original SQLite and directory owners.

This synchronous leaf runs on the original owner's worker. Its constructor performs no I/O;
the caller retains it before admission. It creates only snapshot/ and the existing policy's
fixed kind directories below the supplied, already-owned backup parent. There is no pool,
timer, financial writer, permission change, policy copy or operation-budget default here.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from threading import Lock
from typing import TYPE_CHECKING

from trader.store.snapshot_census import SnapshotDirectory
from trader.store.snapshots import (
    Directory,
    DurableIO,
    OriginalSnapshotFailureOwner,
    SnapshotCompletion,
    SnapshotError,
    _require_source,
    create_snapshot,
)
from trader_domain.backup_model import (
    DEFAULT_CAP_BYTES,
    KIND_DIRECTORIES,
    SNAPSHOT_ROOT,
    SnapshotKind,
    snapshot_due,
)

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.store.database_file import DatabaseFile
    from trader.store.migrate import SchemaFact
    from trader.store.settings import DatabaseSettings
    from trader.store.snapshot_census import PruneDebt, PruneResult
    from trader.store.snapshot_owner import SQLiteSnapshotOwner
    from trader.store.snapshots import SnapshotBudget, SnapshotResult
    from trader_domain.backup_model import PreActivationRequest, SnapshotCensus


class SnapshotCycle:
    """One serialized producer, retaining actual results, storage failures and close debt.

    Completed results and request/result associations are historical observations. An original
    activation or migration caller must consume its own completed operation, not infer a new
    completion from a timestamp, an older result or these telemetry properties.
    """

    def __init__(
        self,
        *,
        source: DatabaseFile,
        settings: DatabaseSettings,
        expected_schema: SchemaFact,
        directory: Path,
        owner_uid: int,
        sqlite_owner: SQLiteSnapshotOwner,
        failure_owner: OriginalSnapshotFailureOwner | None = None,
    ) -> None:
        self._source, self._settings, self._schema = source, settings, expected_schema
        self._parent, self._owner_uid, self._sqlite = directory, owner_uid, sqlite_owner
        self._state = Lock()
        self._active: str | None = None
        self._closed = False
        self._close_error: BaseException | None = None
        self._failure_owner = failure_owner
        self._io = DurableIO(failure_owner=failure_owner)
        self._snapshots: SnapshotDirectory | None = None
        self._root_error: BaseException | None = None
        self._handles: list[Directory] = []
        self._handle_debt: list[Directory] = []
        self._handle_errors: list[BaseException] = []
        self._created: list[Path] = []
        self._errors: list[BaseException] = []
        self._completed: list[SnapshotResult] = []
        self._before_change: list[tuple[PreActivationRequest, SnapshotResult]] = []
        self._last_census: SnapshotCensus | None = None
        self._last_prune: PruneResult | None = None

    @property
    def durability_failed(self) -> bool:
        return self._io.failed or (
            self._snapshots is not None and self._snapshots.durability_failed
        )

    @property
    def errors(self) -> tuple[BaseException, ...]:
        return tuple(self._errors)

    @property
    def completed(self) -> tuple[SnapshotResult, ...]:
        return tuple(self._completed)

    @property
    def before_change_results(self) -> tuple[tuple[PreActivationRequest, SnapshotResult], ...]:
        return tuple(self._before_change)

    @property
    def created_directories(self) -> tuple[Path, ...]:
        return tuple(self._created)

    @property
    def unretired_paths(self) -> tuple[Path, ...]:
        return tuple(owner.path for owner in self._handle_debt)

    @property
    def prune_debt(self) -> PruneDebt | None:
        return None if self._snapshots is None else self._snapshots.prune_debt

    @property
    def last_census(self) -> SnapshotCensus | None:
        return self._last_census

    @property
    def last_prune(self) -> PruneResult | None:
        return self._last_prune

    def _record_error(self, error: BaseException) -> None:
        self._io.record_failure(error)
        self._errors.append(error)

    def _mutation(self) -> None:
        self._io.mutation()
        if self._root_error is not None:
            raise SnapshotError("snapshot root custody remains unresolved") from self._root_error
        if self._handle_debt:
            raise SnapshotError("snapshot cycle retains unresolved directory retirement debt")
        if self._snapshots is not None and (
            self._snapshots.durability_failed or self._snapshots.prune_debt is not None
        ):
            raise SnapshotError("snapshot cycle retains storage failure or removal debt")

    @contextmanager
    def _admit(self, operation: str) -> Iterator[None]:
        with self._state:
            if self._closed:
                raise SnapshotError("snapshot cycle is closed")
            if self._active is not None:
                raise SnapshotError("a snapshot cycle operation is already active")
            self._active = operation
        try:
            self._mutation()
            yield
        except BaseException as error:
            self._record_error(error)
            raise
        finally:
            with self._state:
                self._active = None

    @contextmanager
    def _directory(self, path: Path) -> Iterator[Directory]:
        owner = Directory(path, self._owner_uid, durability=self._io)
        self._handles.append(owner)
        primary: BaseException | None = None
        try:
            yield owner
        except BaseException as error:
            self._io.record_failure(error)
            primary = error
            raise
        finally:
            try:
                owner.close()
            except BaseException as cleanup:
                self._handle_debt.append(owner)
                self._handle_errors.append(cleanup)
                if primary is not None:
                    raise BaseExceptionGroup(
                        "snapshot directory operation and retirement failed", [primary, cleanup]
                    ) from None
                raise
            else:
                self._handles.remove(owner)

    @contextmanager
    def _child(self, parent: Directory, name: str, budget: SnapshotBudget) -> Iterator[Directory]:
        self._mutation()
        budget.check()
        parent.check()
        try:
            observed = os.stat(name, dir_fd=parent.fd, follow_symlinks=False)
        except FileNotFoundError:
            os.mkdir(name, 0o700, dir_fd=parent.fd)
            self._created.append(parent.path / name)
            observed = os.stat(name, dir_fd=parent.fd, follow_symlinks=False)
        with self._directory(parent.path / name) as child:
            if child.key != (observed.st_dev, observed.st_ino):
                raise SnapshotError("snapshot child changed before directory custody")
            parent.check()
            budget.check()
            # This also completes an ordinary cancelled provision whose mkdir happened before
            # its parent sync. A previous failed sync poisons the producer and never reaches here.
            self._io.sync(parent.fd)
            yield child

    def _prepare(self, budget: SnapshotBudget) -> SnapshotDirectory:
        self._mutation()
        budget.check()
        _require_source(self._source, self._settings, self._schema)
        if self._snapshots is not None:
            return self._snapshots
        root_key: tuple[int, int]
        with self._directory(self._parent) as parent:
            if parent.key[0] != self._source.device:
                raise SnapshotError("snapshots require the original source filesystem")
            with self._child(parent, SNAPSHOT_ROOT, budget) as root:
                root_key = root.key
                for name in KIND_DIRECTORIES.values():
                    with self._child(root, name, budget):
                        pass
        budget.check()
        self._snapshots = SnapshotDirectory(
            self._parent / SNAPSHOT_ROOT,
            owner_uid=self._owner_uid,
            failure_owner=self._failure_owner,
        )
        observed = (self._parent / SNAPSHOT_ROOT).lstat()
        if (observed.st_dev, observed.st_ino) != root_key:
            self._root_error = SnapshotError("snapshot root changed before census custody")
            raise self._root_error
        return self._snapshots

    def _create(
        self,
        kind: SnapshotKind,
        created_utc_ms: int,
        budget: SnapshotBudget,
        *,
        request: PreActivationRequest | None = None,
    ) -> SnapshotResult:
        self._mutation()
        completion = SnapshotCompletion()
        try:
            return create_snapshot(
                source=self._source,
                settings=self._settings,
                directory=self._parent / SNAPSHOT_ROOT / KIND_DIRECTORIES[kind],
                owner_uid=self._owner_uid,
                kind=kind,
                created_utc_ms=created_utc_ms,
                expected_schema=self._schema,
                budget=budget,
                sqlite_owner=self._sqlite,
                completion=completion,
                failure_owner=self._failure_owner,
            )
        finally:
            # The original publisher can complete before its physical directory close fails.
            # Retain that exact output while the original call still raises its close error.
            completed = completion.result
            if completed is not None:
                self._completed.append(completed)
                if request is not None:
                    self._before_change.append((request, completed))

    def run_due(
        self,
        *,
        now_utc_ms: int,
        interval_h: int,
        budget: SnapshotBudget,
        cap_bytes: int = DEFAULT_CAP_BYTES,
    ) -> tuple[SnapshotResult, ...]:
        """Fresh census, original ordinary schedule, real copies and fresh original pruning."""
        with self._admit("due"):
            directory = self._prepare(budget)
            self._last_census = directory.census(budget)
            due = snapshot_due(
                self._last_census.complete, now_utc_ms=now_utc_ms, interval_h=interval_h
            )
            results = tuple(self._create(kind, now_utc_ms, budget) for kind in due)
            self._mutation()
            self._last_prune = directory.prune(budget, cap_bytes=cap_bytes)
            return results

    def before_change(
        self,
        *,
        request: PreActivationRequest,
        created_utc_ms: int,
        budget: SnapshotBudget,
    ) -> SnapshotResult:
        """One actual activation/migration request's copy, never old timestamp-only credit.

        Ordinary retention is maintained by run_due, including calls where no copy is due.
        Late cancellation does not erase a completed copy. Physical retirement failures still
        raise, with this request's completed output retained alongside the error.
        """
        with self._admit("before-change"):
            directory = self._prepare(budget)
            self._last_census = directory.census(budget)
            return self._create(
                SnapshotKind.PRE_ACTIVATION, created_utc_ms, budget, request=request
            )

    def close(self) -> None:
        """Close only after the original worker's physical completion; never retry close debt."""
        with self._state:
            if self._active is not None:
                raise SnapshotError("a snapshot cycle operation is already active")
            if self._closed:
                if self._close_error is not None:
                    raise self._close_error
                return
            self._closed, self._active = True, "close"
        errors = list(self._handle_errors)
        try:
            if self._snapshots is not None:
                try:
                    self._snapshots.close()
                except BaseException as error:  # noqa: BLE001 - retain cancellation/physical-close debt; re-raised below
                    errors.append(error)
            if errors:
                self._close_error = (
                    errors[0]
                    if len(errors) == 1
                    else BaseExceptionGroup("snapshot cycle retirement failed", errors)
                )
                self._record_error(self._close_error)
                raise self._close_error
        finally:
            with self._state:
                self._active = None
