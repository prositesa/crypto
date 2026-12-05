"""Origin-only physical lease controls adopted from P12 ef57d46f4d.

The current native batch/ingest and pending reader fixtures replace only the
publication fixture unavailable in this consumer. No LAB/runtime acceptance.
"""

from __future__ import annotations

from asyncio import CancelledError
from contextlib import nullcontext
from dataclasses import dataclass
from typing import TYPE_CHECKING, NoReturn, Protocol

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store import test_lab as lab_fixtures
from tests.unit.store.test_lab_origin_pending import _pending
from trader.store.connection import WriterConnection
from trader.store.repos.lab import LabRepository
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import Params, Row
    from trader.store.repos.lab import RegisteredBatch
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import ManualClock

lab_owner = lab_fixtures.lab_owner
lab_migration = lab_fixtures.lab_migration
_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
_PHYSICAL_READ = (
    "WITH RECURSIVE original_lab_read(n) AS "
    "(VALUES(1) UNION ALL SELECT n+1 FROM original_lab_read WHERE n<1000000) "
    "SELECT sum(n) FROM original_lab_read"
)


class _Budget:
    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock
        self.parent_deadline = clock.monotonic_ns() + _WAIT_NS
        self.child_deadline = clock.monotonic_ns() + _WAIT_NS // 2

    def parent(self) -> None:
        if self.clock.monotonic_ns() >= self.parent_deadline:
            raise TimeoutError("original parent LAB lease expired")


def _originals(owner: WriterThread) -> RegisteredBatch:
    repository, batch = LabRepository(owner), lab_fixtures.batch()
    repository.register(batch)
    repository.ingest(batch.batch_id, lab_fixtures.outcomes())
    return batch


@dataclass(frozen=True, slots=True)
class _Reading:
    repository: LabRepository
    batch: RegisteredBatch
    deadline: int


def _in_original_lease(
    owner: WriterThread,
    reading: _Reading,
    parent: Callable[[], None] | None,
    inspect: Callable[[WriterConnection, Callable[[], object]], NoReturn],
) -> None:
    """Admit the origin read once under the original FULL and optional parent."""

    def actual(writer: WriterConnection) -> None:
        with writer.transaction(), nullcontext() if parent is None else writer.read_budget(parent):
            inspect(
                writer,
                lambda: _pending(
                    reading.repository,
                    writer,
                    reading.batch.batch_id,
                    reading.batch.jobs[0].trial_ref,
                    reading.deadline,
                ),
            )

    owner.call(actual, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


class _QueryActivity(Protocol):
    def __call__(self, *, value: bool) -> None: ...


def _ignore_activity(*, value: bool) -> None:
    """Run the original SQL without an additional activity-state observer."""
    _ = value


def _physical_probe(
    monkeypatch: pytest.MonkeyPatch, sql_work: str, enter: _QueryActivity
) -> list[bool]:
    original = WriterConnection.query
    completed: list[bool] = []
    started = False

    def query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        nonlocal started
        if not started and "FROM lab_batch WHERE batch_id=?" in sql:
            started = True
            enter(value=True)
            try:
                original(writer, sql_work)
                completed.append(True)
            finally:
                enter(value=False)
        return original(writer, sql, params)

    monkeypatch.setattr(WriterConnection, "query", query)
    return completed


@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize("indirect", [False, True])
def test_public_writer_budget_alias_checks_original_h_inside_real_sql(
    lab_owner: WriterThread,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
    nested: bool,
    indirect: bool,
) -> None:
    batch = _originals(lab_owner)
    budget = _Budget(clock)
    ticks: list[int] = []

    def tick() -> int:
        ticks.append(1)
        if len(ticks) == 1:
            clock.advance_ns(budget.child_deadline - clock.monotonic_ns())
        return 0

    def install(writer: WriterConnection) -> Callable[[], None]:
        writer._connection().create_function("original_lab_child_tick", 0, tick)
        return writer.check_read_budget

    public_alias = lab_owner.call(install, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)

    def indirect_alias() -> None:
        public_alias()

    repository = LabRepository(lab_owner, check_budget=indirect_alias if indirect else public_alias)
    reading = _Reading(repository, batch, budget.child_deadline)
    workload = _PHYSICAL_READ.replace("sum(n)", "sum(n+original_lab_child_tick())")
    completed = _physical_probe(monkeypatch, workload, _ignore_activity)

    def inspect(writer: WriterConnection, read: Callable[[], object]) -> NoReturn:
        token = writer._active_read_budget()
        assert (token is not None) is nested
        with pytest.raises(TimeoutError, match="LAB_ORIGIN_ORIGINAL_DEADLINE_ENDED") as caught:
            read()
        assert ticks  # Actual SQLite executed, not a Python preflight timeout.
        assert not completed
        assert clock.monotonic_ns() == budget.child_deadline < budget.parent_deadline
        assert writer._active_read_budget() is token
        assert writer._read_budget_error is None
        assert writer.transaction_active
        assert writer.query("SELECT 1") == [(1,)]
        raise caught.value

    with pytest.raises(TimeoutError, match="LAB_ORIGIN_ORIGINAL_DEADLINE_ENDED"):
        _in_original_lease(lab_owner, reading, budget.parent if nested else None, inspect)
    assert lab_owner.call(
        lambda writer: writer.query("SELECT 1"), wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) == [(1,)]


@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize("cancel", [False, True])
def test_arbitrary_repository_budget_still_aborts_inside_sql_before_original_h(
    lab_owner: WriterThread,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
    nested: bool,
    cancel: bool,
) -> None:
    batch = _originals(lab_owner)
    budget = _Budget(clock)
    source_failure: BaseException = (
        CancelledError("original repository source budget cancelled")
        if cancel
        else RuntimeError("original repository source budget stopped")
    )
    active = False
    physical_checks = 0

    def enter(*, value: bool) -> None:
        nonlocal active
        active = value

    def original_source_budget() -> None:
        nonlocal physical_checks
        if active:
            physical_checks += 1
            if physical_checks == 2:
                raise source_failure

    repository = LabRepository(lab_owner, check_budget=original_source_budget)
    reading = _Reading(repository, batch, budget.child_deadline)
    completed = _physical_probe(monkeypatch, _PHYSICAL_READ, enter)

    def inspect(writer: WriterConnection, read: Callable[[], object]) -> NoReturn:
        token = writer._active_read_budget()
        with pytest.raises(type(source_failure)) as caught:
            read()
        assert caught.value is source_failure
        assert physical_checks == 2  # Query entry and actual SQLite VM progress.
        assert not completed
        assert clock.monotonic_ns() < budget.child_deadline < budget.parent_deadline
        assert writer._active_read_budget() is token
        assert writer._read_budget_error is None
        assert writer.transaction_active
        assert writer.query("SELECT 1") == [(1,)]
        raise caught.value

    with pytest.raises(type(source_failure)) as caught:
        _in_original_lease(lab_owner, reading, budget.parent if nested else None, inspect)
    assert caught.value is source_failure
    assert lab_owner.call(
        lambda writer: writer.query("SELECT 1"), wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) == [(1,)]
