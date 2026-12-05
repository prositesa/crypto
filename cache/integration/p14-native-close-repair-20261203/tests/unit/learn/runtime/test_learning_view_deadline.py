"""Original GATE reads expire in SQLite, settle cleanup and keep the same lease.

The existing Gate fixture writes controlled DATA through the actual Core FULL
before any read budget. These controls grant no native input or HUMAN authority.
"""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.runtime.test_gate_runtime import owner
from tests.unit.learn.runtime.test_learning_view import _page, _register
from trader.learn import view as view_module
from trader.learn.memory.autopsy_ai import AutopsyDeadlineError
from trader.learn.view import LearningCenter
from trader.store.connection import WriterConnection
from trader.store.errors import StatementRefusedError, StoreError
from trader.store.repos.learn_view import LearnViewRepository
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader.learn.view import LearningRunView, LearningViewPage
    from trader.store.connection import Params, Row
    from trader.store.repos.learn_view import StoredLearningRun
    from trader.store.writer_thread import WriterThread

__all__ = ["owner"]

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
_TARGET = "SELECT s.run_id,s.revision,s.audit_seq"
_PHYSICAL_READ = (
    "WITH RECURSIVE original_learning_view_read(n) AS "
    "(VALUES(1) UNION ALL SELECT n+1 FROM original_learning_view_read WHERE n<1000000) "
    "SELECT sum(n) FROM original_learning_view_read"
)
_SNAPSHOT_SQL = (
    "SELECT * FROM learn_gate_state ORDER BY run_id,revision",
    "SELECT * FROM learn_gate_epoch ORDER BY epoch_key,revision",
    "SELECT * FROM learn_gate_operation ORDER BY operation_id",
    "SELECT * FROM learn_gate_input ORDER BY input_id",
    "SELECT * FROM audit_log ORDER BY seq",
    "SELECT * FROM event_outbox ORDER BY seq",
)


def _clock(current: WriterThread) -> ManualClock:
    original = current.clock
    assert isinstance(original, ManualClock)
    return original


def _deadline(current: WriterThread) -> int:
    return current.clock.monotonic_ns() + _WAIT_NS


def _snapshot(current: WriterThread) -> tuple[tuple[Row, ...], ...]:
    return current.call(
        lambda writer: tuple(tuple(writer.query(sql)) for sql in _SNAPSHOT_SQL),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def _prepare(current: WriterThread, *, runs: int = 1) -> LearningViewPage:
    for ordinal in range(runs):
        _register(current, ordinal + 71)
    page = _page(current)
    assert len(page.runs) == runs
    assert page.gate_audit_highwater > 0
    return page


def _restored(current: WriterThread) -> None:
    def inspect(writer: WriterConnection) -> None:
        assert not writer.transaction_active
        assert writer._active_read_budget() is None
        assert writer.audit_observer_owned
        assert writer.query("SELECT 1") == [(1,)]
        # The real transaction permission returns after the original lease ends.
        # An empty FULL changes no GATE/audit/outbox rows.
        with writer.transaction():
            assert writer.query("SELECT 1") == [(1,)]
        assert not writer.transaction_active

    current.call(inspect, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


@dataclass(slots=True)
class _Prelude:
    active: bool = False
    entered: int = 0
    checks: int = 0
    completed: bool = False
    failure: BaseException | None = None


def _query_prelude(patch: pytest.MonkeyPatch, clock: ManualClock, expires_at: int) -> _Prelude:
    probe = _Prelude()
    original_query = WriterConnection.query
    original_mono = clock.monotonic_ns

    def query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        if sql.startswith(_TARGET):
            probe.entered += 1
            probe.active = True
            try:
                original_query(writer, _PHYSICAL_READ)
                probe.completed = True
                # A reader without an effective VM budget would finish native
                # SQL before Python notices H. The new control must not reach it.
                if original_mono() < expires_at:
                    clock.advance_ns(expires_at - original_mono())
            except BaseException as error:
                probe.failure = error
                raise
            finally:
                probe.active = False
        return original_query(writer, sql, params)

    patch.setattr(WriterConnection, "query", query)
    return probe


def test_normal_learning_center_interrupts_native_sql_at_its_original_deadline(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    expected = _prepare(owner)
    before = _snapshot(owner)
    clock = _clock(owner)
    deadline = _deadline(owner)
    original_mono = clock.monotonic_ns
    with monkeypatch.context() as patch:
        probe = _query_prelude(patch, clock, deadline)

        def at_progress() -> int:
            if probe.active:
                probe.checks += 1
                if probe.checks == 2:
                    clock.advance_ns(deadline - original_mono())
            return original_mono()

        patch.setattr(clock, "monotonic_ns", at_progress)

        async def scenario() -> None:
            with pytest.raises(TimeoutError, match="LEARN_VIEW_ORIGINAL_DEADLINE_ENDED") as caught:
                await LearningCenter(LearnViewRepository(owner)).page(
                    deadline_ns=deadline, gate_audit_highwater=expected.gate_audit_highwater
                )
            assert caught.value is probe.failure

        asyncio.run(scenario())
    assert probe.entered == 1
    assert probe.checks == 2  # Query entry, then actual SQLite VM progress.
    assert not probe.completed
    assert clock.monotonic_ns() == deadline
    _restored(owner)
    assert _snapshot(owner) == before
    recovered = _page(owner, gate_audit_highwater=expected.gate_audit_highwater)
    assert recovered.runs == expected.runs
    assert recovered.gate_audit_highwater == expected.gate_audit_highwater


def test_supported_sync_page_keeps_the_original_parent_token_and_sql_permissions(
    owner: WriterThread,
) -> None:
    expected = _prepare(owner)
    before = _snapshot(owner)
    repository = LearnViewRepository(owner)
    horizon = _deadline(owner)
    checks = 0

    def parent_check() -> None:
        nonlocal checks
        checks += 1
        if owner.clock.monotonic_ns() >= horizon:
            raise TimeoutError("original learning-view parent ended")

    def read(writer: WriterConnection) -> None:
        assert not writer.transaction_active
        with writer.read_budget(parent_check):
            token = writer._active_read_budget()
            assert token is not None
            prior = checks
            actual = repository.page(
                deadline_ns=horizon, gate_audit_highwater=expected.gate_audit_highwater
            )
            assert checks > prior
            assert writer._active_read_budget() is token
            assert not writer.transaction_active
            assert tuple(row.run_id for row in actual.rows) == tuple(
                row.run_id for row in expected.runs
            )
            assert actual.gate_audit_highwater == expected.gate_audit_highwater
            assert writer.query("SELECT 1") == [(1,)]
            with pytest.raises(StatementRefusedError):
                writer.execute("DELETE FROM learn_gate_state WHERE 0")
            with (
                pytest.raises(StoreError, match="READ_BUDGET_TRANSACTION_REFUSED"),
                writer.transaction(),
            ):
                pytest.fail("a page cannot grant a transaction inside its caller's read lease")
        assert writer._active_read_budget() is None

    owner.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    _restored(owner)
    assert _snapshot(owner) == before


@pytest.mark.parametrize("ordering", ["child-earlier", "parent-earlier", "tie"])
def test_sync_parent_and_child_deadlines_interrupt_sql_without_replacing_the_parent(  # noqa: PLR0915 -- One same-Writer scope proves VM interruption, sticky parent identity and actual cleanup.
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, ordering: str
) -> None:
    expected = _prepare(owner)
    before = _snapshot(owner)
    clock = _clock(owner)
    start = clock.monotonic_ns()
    earlier, later = start + _WAIT_NS // 2, start + _WAIT_NS
    parent_h = later if ordering == "child-earlier" else earlier
    child_h = later if ordering == "parent-earlier" else earlier
    expires_at = min(parent_h, child_h)
    original_mono = clock.monotonic_ns
    parent_error = TimeoutError("original learning-view parent SQL deadline")
    repository = LearnViewRepository(owner)
    parent_calls = 0
    with monkeypatch.context() as patch:
        probe = _query_prelude(patch, clock, expires_at)

        def parent_check() -> None:
            nonlocal parent_calls
            parent_calls += 1
            if probe.active:
                probe.checks += 1
                if probe.checks == 2:
                    clock.advance_ns(expires_at - original_mono())
            if original_mono() >= parent_h:
                raise parent_error

        def read(writer: WriterConnection) -> None:
            outer_error = None
            try:
                with writer.read_budget(parent_check):
                    token = writer._active_read_budget()
                    assert token is not None
                    before_page = parent_calls
                    with pytest.raises(TimeoutError) as caught:
                        repository.page(
                            deadline_ns=child_h,
                            gate_audit_highwater=expected.gate_audit_highwater,
                        )
                    assert caught.value is probe.failure
                    assert parent_calls > before_page
                    assert writer._active_read_budget() is token
                    assert not writer.transaction_active
                    if ordering == "child-earlier":
                        assert str(caught.value) == "LEARN_VIEW_ORIGINAL_DEADLINE_ENDED"
                        assert clock.monotonic_ns() < parent_h
                        prior = parent_calls
                        writer.check_read_budget()
                        assert parent_calls > prior
                        assert writer.query("SELECT 1") == [(1,)]
                        with pytest.raises(StatementRefusedError):
                            writer.execute("DELETE FROM learn_gate_state WHERE 0")
                    else:
                        assert caught.value is parent_error
                        prior = parent_calls
                        with pytest.raises(TimeoutError) as retained:
                            writer.query("SELECT 1")
                        assert retained.value is parent_error
                        assert parent_calls == prior  # Sticky original error, no renewed callback.
            except TimeoutError as error:
                outer_error = error
            assert outer_error is (None if ordering == "child-earlier" else parent_error)
            assert writer._active_read_budget() is None
            assert writer.query("SELECT 1") == [(1,)]

        owner.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert probe.entered == 1
    assert probe.checks == 2
    assert not probe.completed
    assert clock.monotonic_ns() == expires_at
    _restored(owner)
    assert _snapshot(owner) == before
    recovered = _page(owner, gate_audit_highwater=expected.gate_audit_highwater)
    assert recovered.runs == expected.runs
    assert recovered.gate_audit_highwater == expected.gate_audit_highwater


def test_sync_page_checks_original_horizon_after_actual_commit_cleanup(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    expected = _prepare(owner)
    before = _snapshot(owner)
    clock = _clock(owner)
    deadline = _deadline(owner)
    original_transaction = WriterConnection.transaction
    original_writer = owner.call(id, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    committed: list[tuple[bool, bool]] = []

    @contextmanager
    def commit_then_expire(writer: WriterConnection) -> Iterator[None]:
        with original_transaction(writer):
            yield
        if id(writer) == original_writer:
            # The original transaction context has completed native COMMIT and
            # its cleanup before H moves. No budget surrounds COMMIT.
            committed.append((not writer.transaction_active, writer._active_read_budget() is None))
            clock.advance_ns(deadline - clock.monotonic_ns())

    with monkeypatch.context() as patch:
        patch.setattr(WriterConnection, "transaction", commit_then_expire)
        with pytest.raises(TimeoutError, match="LEARN_VIEW_ORIGINAL_DEADLINE_ENDED"):
            LearnViewRepository(owner).page(
                deadline_ns=deadline, gate_audit_highwater=expected.gate_audit_highwater
            )
    assert committed == [(True, True)]
    assert clock.monotonic_ns() == deadline
    _restored(owner)
    assert _snapshot(owner) == before
    recovered = _page(owner, gate_audit_highwater=expected.gate_audit_highwater)
    assert recovered.runs == expected.runs
    assert recovered.gate_audit_highwater == expected.gate_audit_highwater


def test_learning_center_stops_after_first_original_projection_crosses_horizon(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    expected = _prepare(owner, runs=2)
    before = _snapshot(owner)
    clock = _clock(owner)
    deadline = _deadline(owner)
    original_project = view_module._project
    projected: list[str] = []

    def project_then_expire(row: StoredLearningRun) -> LearningRunView:
        result = original_project(row)
        projected.append(row.run_id)
        if len(projected) == 1:
            clock.advance_ns(deadline - clock.monotonic_ns())
        return result

    with monkeypatch.context() as patch:
        patch.setattr(view_module, "_project", project_then_expire)

        async def scenario() -> None:
            with pytest.raises(AutopsyDeadlineError, match="AUTOPSY_ORIGINAL_DEADLINE_ENDED"):
                await LearningCenter(LearnViewRepository(owner)).page(
                    deadline_ns=deadline, gate_audit_highwater=expected.gate_audit_highwater
                )

        asyncio.run(scenario())
    assert projected == [expected.runs[0].run_id]
    assert expected.runs[1].run_id not in projected
    assert clock.monotonic_ns() == deadline
    _restored(owner)
    assert _snapshot(owner) == before
