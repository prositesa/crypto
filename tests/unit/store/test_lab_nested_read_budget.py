"""Real nested LAB SQL leases; no LAB/gate/runtime acceptance claim.

Only the physical VM workload below is inserted at an original source-query
boundary. Original registration, ingest, publication queries and decoders remain
native. Parent and child deadlines use the existing functional rig horizon.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal, NoReturn

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store import test_lab as lab_fixtures
from tests.unit.store.test_lab_publication_read import BYTE_ALLOCATION, _ingest, _simulation_batch
from tests.unit.store.test_lab_result_document import audit_head
from trader.store.audit_db import AuditLog
from trader.store.connection import WriterConnection
from trader.store.errors import StatementRefusedError
from trader.store.repos.lab import LabRepository
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.lab_ledger import MAX_GRID_POINTS

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.audit_db import AuditHead
    from trader.store.connection import Params, Row
    from trader.store.repos.lab import RegisteredBatch
    from trader.store.writer_thread import WriterThread

lab_owner = lab_fixtures.lab_owner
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
        self.reading, self.completed = False, False
        self.physical_checks, self.parent_checks = 0, 0
        self.depth, self.max_depth = 0, 0

    def parent(self) -> None:
        self.parent_checks += 1
        if self.clock.monotonic_ns() >= self.parent_deadline:
            raise TimeoutError("original parent LAB lease expired")

    def source(self) -> None:
        # This source checker intentionally does not call writer.check_read_budget.
        # The existing outer LAB checks still do; physical narrowing must not recurse.
        self.depth += 1
        self.max_depth = max(self.max_depth, self.depth)
        try:
            if self.reading:
                self.physical_checks += 1
                if self.physical_checks == 2:
                    self.clock.advance_ns(self.child_deadline - self.clock.monotonic_ns())
        finally:
            self.depth -= 1


def _originals(owner: WriterThread, clock: ManualClock) -> tuple[RegisteredBatch, AuditHead]:
    repository = LabRepository(owner)
    batch = _simulation_batch(source_known=True)
    _ingest(repository, batch)
    return batch, audit_head(owner, clock)


def _read(
    repository: LabRepository,
    writer: WriterConnection,
    batch: RegisteredBatch,
    cut: AuditHead,
    deadline: int,
    branch: Literal["origin", "publication"],
) -> object:
    if branch == "origin":
        return repository.origin_for_pending(
            writer,
            batch.batch_id,
            batch.jobs[0].trial_ref,
            max_records=MAX_GRID_POINTS,
            max_bytes=BYTE_ALLOCATION,
            deadline_ns=deadline,
        )
    return repository.read_publication(
        batch.batch_id,
        batch.jobs[0].trial_ref,
        through_audit=cut,
        max_source_bytes=BYTE_ALLOCATION,
        max_records=MAX_GRID_POINTS,
        deadline_ns=deadline,
    )


def _parent_call(
    owner: WriterThread,
    budget: _Budget,
    assertion: Callable[[WriterConnection, Callable[[], object]], NoReturn],
    operation: Callable[[WriterConnection], object],
) -> None:
    """Admit exactly one original job; install its parent before its source read."""

    def admitted(writer: WriterConnection) -> None:
        with writer.transaction(), writer.read_budget(budget.parent):
            assertion(writer, lambda: operation(writer))

    owner.call(admitted, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


@pytest.mark.parametrize("branch", ["origin", "publication"])
def test_child_lab_deadline_interrupts_physical_sql_and_parent_continues(
    lab_owner: WriterThread,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
    branch: Literal["origin", "publication"],
) -> None:
    batch, cut = _originals(lab_owner, clock)
    budget = _Budget(clock)
    assert clock.monotonic_ns() < budget.child_deadline < budget.parent_deadline
    repository = LabRepository(lab_owner, check_budget=budget.source)
    original_query, original_call, injected = WriterConnection.query, lab_owner.call, False

    def query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        nonlocal injected
        marker = "FROM lab_batch WHERE batch_id=?" if branch == "origin" else "FROM lab_ingest ing "
        if not injected and marker in sql:
            injected = True
            budget.reading = True
            try:
                original_query(writer, _PHYSICAL_READ)
                budget.completed = True
            finally:
                budget.reading = False
        return original_query(writer, sql, params)

    monkeypatch.setattr(WriterConnection, "query", query)

    def assertion(writer: WriterConnection, read: Callable[[], object]) -> NoReturn:
        token, before = writer._active_read_budget(), AuditLog(writer, clock).head()
        parent_before = budget.parent_checks
        with pytest.raises(TimeoutError, match=r"LAB_.*_ORIGINAL_DEADLINE_ENDED") as caught:
            read()
        assert injected
        assert not budget.completed
        assert budget.physical_checks == 2
        assert budget.max_depth == 1
        assert clock.monotonic_ns() == budget.child_deadline
        assert clock.monotonic_ns() < budget.parent_deadline
        assert budget.parent_checks > parent_before
        assert writer._active_read_budget() is token
        assert writer._read_budget_check == budget.parent
        assert writer._read_budget_error is None
        assert writer.transaction_active
        assert writer.query("SELECT 1") == [(1,)]
        with pytest.raises(StatementRefusedError):
            writer.execute("COMMIT")
        assert writer.transaction_active
        assert AuditLog(writer, clock).head() == before
        raise caught.value

    if branch == "origin":
        with pytest.raises(TimeoutError, match="LAB_ORIGIN_ORIGINAL_DEADLINE_ENDED"):
            _parent_call(
                lab_owner,
                budget,
                assertion,
                lambda writer: _read(
                    repository, writer, batch, cut, budget.child_deadline, "origin"
                ),
            )
    else:
        # read_publication owns one bounded call from the external caller. Wrap
        # that admission, retaining its actual wait bound; do not bypass the
        # native BOUNDED_WRITER_CANNOT_WAIT_ON_ITSELF protection.
        def with_parent[T](
            operation: Callable[[WriterConnection], T],
            *,
            wait_timeout_ms: int | None = None,
        ) -> T:
            def admitted(writer: WriterConnection) -> T:
                with writer.transaction(), writer.read_budget(budget.parent):
                    return assertion(writer, lambda: operation(writer))

            return original_call(admitted, wait_timeout_ms=wait_timeout_ms)

        monkeypatch.setattr(lab_owner, "call", with_parent)
        with pytest.raises(TimeoutError, match="LAB_PUBLICATION_ORIGINAL_DEADLINE_ENDED"):
            repository.read_publication(
                batch.batch_id,
                batch.jobs[0].trial_ref,
                through_audit=cut,
                max_source_bytes=BYTE_ALLOCATION,
                max_records=MAX_GRID_POINTS,
                deadline_ns=budget.child_deadline,
            )


@pytest.mark.parametrize("branch", ["origin", "publication"])
def test_nested_success_keeps_exact_original_source_parent_and_full(
    lab_owner: WriterThread,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
    branch: Literal["origin", "publication"],
) -> None:
    batch, cut = _originals(lab_owner, clock)
    repository = LabRepository(lab_owner)
    deadline = clock.monotonic_ns() + _WAIT_NS
    original = (
        repository.origin_for(
            batch.batch_id,
            batch.jobs[0].trial_ref,
            max_records=MAX_GRID_POINTS,
            max_bytes=BYTE_ALLOCATION,
        )
        if branch == "origin"
        else repository.read_publication(
            batch.batch_id,
            batch.jobs[0].trial_ref,
            through_audit=cut,
            max_source_bytes=BYTE_ALLOCATION,
            max_records=MAX_GRID_POINTS,
            deadline_ns=deadline,
        )
    )
    assert original is not None
    original_call = lab_owner.call

    def admitted[T](
        operation: Callable[[WriterConnection], T], *, wait_timeout_ms: int | None = None
    ) -> T:
        def parent(writer: WriterConnection) -> T:
            with writer.transaction(), writer.read_budget(lambda: None):
                token = writer._active_read_budget()
                before = AuditLog(writer, clock).head()

                def nested_job(*_args: object, **_kwargs: object) -> NoReturn:
                    pytest.fail("original LAB source submitted another writer job")

                with monkeypatch.context() as patch:
                    patch.setattr(lab_owner, "_submit_work", nested_job)
                    result = operation(writer)
                assert writer._active_read_budget() is token
                assert writer.transaction_active
                assert writer.query("SELECT 1") == [(1,)]
                assert AuditLog(writer, clock).head() == before
                return result

        return original_call(parent, wait_timeout_ms=wait_timeout_ms)

    if branch == "origin":
        result = admitted(
            lambda writer: _read(repository, writer, batch, cut, deadline, "origin"),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
    else:
        monkeypatch.setattr(lab_owner, "call", admitted)
        result = repository.read_publication(
            batch.batch_id,
            batch.jobs[0].trial_ref,
            through_audit=cut,
            max_source_bytes=BYTE_ALLOCATION,
            max_records=MAX_GRID_POINTS,
            deadline_ns=deadline,
        )
    assert result == original
