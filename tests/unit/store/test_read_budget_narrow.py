"""Real Store read leases keep their original SQL policy while child checks narrow them."""

from __future__ import annotations

from asyncio import CancelledError
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.store import Store
from trader.store.errors import StatementRefusedError, StoreError
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from trader.store import DatabaseSettings

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
_PHYSICAL_READ = (
    "WITH RECURSIVE original_narrow_read(n) AS "
    "(VALUES(1) UNION ALL SELECT n+1 FROM original_narrow_read WHERE n<1000000) "
    "SELECT sum(n) FROM original_narrow_read"
)


def test_narrowing_requires_an_original_parent_lease(core_settings: DatabaseSettings) -> None:
    with Store(ManualClock(0)) as store:
        writer = store.open_writer(core_settings)
        with (
            pytest.raises(StoreError, match="WRITER_NARROW_READ_BUDGET_PARENT_REQUIRED"),
            writer.narrow_read_budget(lambda: None),
        ):
            pytest.fail("a child cannot create its own parent lease")
        assert writer._active_read_budget() is None
        assert writer.query("SELECT 1") == [(1,)]


@pytest.mark.parametrize("failure", ["deadline", "cancel"])
def test_child_deadline_interrupts_real_sql_and_restores_the_same_parent(
    core_settings: DatabaseSettings, failure: str
) -> None:
    clock = ManualClock(0)
    parent_deadline = clock.monotonic_ns() + _WAIT_NS
    child_deadline = clock.monotonic_ns() + _WAIT_NS // 2
    assert clock.monotonic_ns() < child_deadline < parent_deadline
    child_failure: BaseException = (
        CancelledError("original narrower SQL cancellation")
        if failure == "cancel"
        else TimeoutError("original narrower SQL deadline")
    )
    reading = False
    child_checks = 0
    parent_checks = 0
    completed = False

    def parent_check() -> None:
        nonlocal parent_checks
        parent_checks += 1
        if clock.monotonic_ns() >= parent_deadline:
            raise TimeoutError("original parent SQL deadline")

    def child_check() -> None:
        nonlocal child_checks
        if reading:
            child_checks += 1
            if child_checks == 2:
                clock.advance_ns(child_deadline - clock.monotonic_ns())
        if clock.monotonic_ns() >= child_deadline:
            raise child_failure

    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        with writer.read_budget(parent_check):
            token = writer._active_read_budget()
            assert token is not None
            before = parent_checks
            with (  # noqa: PT012 -- Actual SQL progress and child-scope restoration are the joint subject.
                pytest.raises(type(child_failure)) as caught,
                writer.narrow_read_budget(child_check),
            ):
                assert writer._active_read_budget() is token
                reading = True
                try:
                    writer.query(_PHYSICAL_READ)
                    completed = True
                finally:
                    reading = False
            assert caught.value is child_failure
            assert child_checks == 2  # Query entry, then the real SQLite VM progress handler.
            assert not completed
            assert parent_checks > before
            assert clock.monotonic_ns() == child_deadline
            assert clock.monotonic_ns() < parent_deadline
            assert writer._active_read_budget() is token
            assert writer._read_budget_check is parent_check
            assert writer._read_budget_error is None
            assert writer.query("SELECT 1") == [(1,)]
        assert writer._active_read_budget() is None
        assert writer.audit_observer_owned


def test_parent_failure_stays_sticky_after_the_child_scope(
    core_settings: DatabaseSettings,
) -> None:
    clock = ManualClock(0)
    deadline = clock.monotonic_ns() + _WAIT_NS
    original = TimeoutError("original parent lease expired")
    checks = 0

    def parent_check() -> None:
        nonlocal checks
        checks += 1
        if clock.monotonic_ns() >= deadline:
            raise original

    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        with pytest.raises(TimeoutError) as outer, writer.read_budget(parent_check):  # noqa: PT012 -- The original parent must re-raise its sticky failure on exit.
            token = writer._active_read_budget()
            with pytest.raises(TimeoutError) as child, writer.narrow_read_budget(lambda: None):  # noqa: PT012 -- Parent expiry occurs inside the actual child before native SQL.
                clock.advance_ns(deadline - clock.monotonic_ns())
                writer.query("SELECT 1")
            assert child.value is original
            assert writer._active_read_budget() is token
            assert writer._read_budget_check is parent_check
            after_failure = checks
            with pytest.raises(TimeoutError) as retained:
                writer.query("SELECT 1")
            assert retained.value is original
            assert checks == after_failure
            with (
                pytest.raises(TimeoutError) as no_renewal,
                writer.narrow_read_budget(lambda: None),
            ):
                pytest.fail("another child cannot renew an expired original parent")
            assert no_renewal.value is original
            assert checks == after_failure
        assert outer.value is original
        assert writer._active_read_budget() is None
        assert writer.query("SELECT 1") == [(1,)]


@pytest.mark.parametrize("operation", ["query", "execute", "executemany", "commit", "savepoint"])
def test_narrowing_cannot_grant_writes_or_end_the_original_transaction(
    core_settings: DatabaseSettings, operation: str
) -> None:
    with Store(ManualClock(0)) as store:
        writer = store.open_writer(core_settings)
        writer.execute("CREATE TABLE original_narrow_rows(value INTEGER NOT NULL)")
        statement = "INSERT INTO original_narrow_rows VALUES (?) RETURNING value"
        assert writer.query(statement, (1,)) == [(1,)]  # Prime the real writable statement cache.

        def denied_operation() -> None:
            if operation == "query":
                writer.query(statement, (2,))
            elif operation == "execute":
                writer.execute(statement, (2,))
            elif operation == "executemany":
                writer.executemany("INSERT INTO original_narrow_rows VALUES (?)", [(2,)])
            elif operation == "commit":
                writer.execute("COMMIT")
            else:
                writer.execute("SAVEPOINT original_child")

        with writer.transaction():
            with writer.read_budget(lambda: None):
                token = writer._active_read_budget()
                with writer.narrow_read_budget(lambda: None):
                    with pytest.raises(StatementRefusedError):
                        denied_operation()
                    assert writer._active_read_budget() is token
                    assert writer.transaction_active
                with pytest.raises(StatementRefusedError):
                    writer.execute("INSERT INTO original_narrow_rows VALUES (2)")
                assert writer._active_read_budget() is token
                assert writer.transaction_active
            assert writer.transaction_active
            writer.execute("INSERT INTO original_narrow_rows VALUES (2)")
        assert writer.query("SELECT value FROM original_narrow_rows ORDER BY value") == [(1,), (2,)]


@pytest.mark.parametrize("fault", ["entry-error", "entry-cancel", "body-error", "body-cancel"])
def test_error_and_cancellation_restore_the_original_parent_callback(
    core_settings: DatabaseSettings, fault: str
) -> None:
    original: BaseException = (
        CancelledError("original child cancellation")
        if fault.endswith("cancel")
        else ValueError("original child failure")
    )
    checks = 0

    def parent_check() -> None:
        nonlocal checks
        checks += 1

    def child_check() -> None:
        if fault.startswith("entry"):
            raise original

    with Store(ManualClock(0)) as store:
        writer = store.open_writer(core_settings)
        with writer.read_budget(parent_check):
            token = writer._active_read_budget()
            with pytest.raises(type(original)) as caught, writer.narrow_read_budget(child_check):  # noqa: PT012 -- Entry and body cancellation exercise the actual context cleanup.
                if fault.startswith("body"):
                    raise original
                pytest.fail("the original child check must refuse before entry")
            assert caught.value is original
            assert writer._active_read_budget() is token
            assert writer._read_budget_check is parent_check
            assert writer._read_budget_error is None
            before = checks
            assert writer.query("SELECT 1") == [(1,)]
            assert checks > before
        assert writer._active_read_budget() is None
        assert writer.audit_observer_owned
