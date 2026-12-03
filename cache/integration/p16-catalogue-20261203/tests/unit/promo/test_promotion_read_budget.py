"""Linux-only DATA controls for forwarding the original caller's SQL lease.

The long SELECT is controlled reader work, not financial or HUMAN evidence.
These tests exercise the seven original reader admission scopes rather than
substituting a narrow_read_budget implementation or a passed admission flag.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.learn.promote.approval_owner import ApprovalOwnerSource
from trader.learn.promote.approval_proposal import ApprovalProposalSource
from trader.store import StatementRefusedError, core_database_settings
from trader.store.repos.promotion import PromotionRepository
from trader.store.repos.promotion_approval import PromotionApprovalRepository
from trader.store.repos.promotion_family import ForwardCohortRepository
from trader.store.repos.promotion_policy import PromotionPolicyRepository
from trader.store.repos.strategy import StrategyRepository
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from trader.store.connection import WriterConnection
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original Core Writer SQL leases")

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
_READERS = ("promotion", "strategy", "policy", "family", "approval", "proposal", "approval-owner")
_PHYSICAL_READ = (
    "WITH RECURSIVE original_promotion_reader(n) AS "
    "(VALUES(1) UNION ALL SELECT n+1 FROM original_promotion_reader WHERE n<1000000) "
    "SELECT sum(n) FROM original_promotion_reader"
)


@pytest.fixture
def owner(tmp_path: Path) -> Iterator[WriterThread]:
    writer = WriterThread(
        core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
        ManualClock(100),
    )
    try:
        yield writer
    finally:
        writer.close()


def _policies(owner: WriterThread) -> PromotionPolicyRepository:
    return PromotionPolicyRepository(owner, max_definition_bytes=262_144, max_audit_rows=1)


def _read_under_child(
    reader: str,
    owner: WriterThread,
    writer: WriterConnection,
    deadline_ns: int,
    body: Callable[[], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Inject only bounded SQL work; keep each original admission/lease intact."""
    if reader == "promotion":
        with PromotionRepository(owner)._read_budget(writer, deadline_ns):
            body()
    elif reader == "strategy":
        with StrategyRepository(owner, max_definition_bytes=262_144)._read_budget(
            writer, deadline_ns
        ):
            body()
    elif reader == "policy":
        with _policies(owner)._budget(writer, deadline_ns):
            body()
    elif reader == "family":
        with ForwardCohortRepository(
            owner,
            max_definition_bytes=262_144,
            max_payload_bytes=262_144,
            max_audit_rows=1,
        )._budget(writer, deadline_ns):
            body()
    elif reader == "approval":
        proposals = ApprovalProposalSource(PromotionRepository(owner), _policies(owner))
        repository = PromotionApprovalRepository(owner, proposals)

        def controlled_sql(
            actual_writer: WriterConnection, sequence: int, actual_deadline: int
        ) -> None:
            assert actual_writer is writer
            assert sequence == 1
            assert actual_deadline == deadline_ns
            body()

        # Public read_pending has its own budget branch. Replace its leaf work,
        # not the admission scope, with a real bounded physical SQLite read.
        with monkeypatch.context() as patch:
            patch.setattr(repository, "_read", controlled_sql)
            assert repository.read_pending(writer, 1, deadline_ns=deadline_ns) is None
    elif reader == "proposal":
        with ApprovalProposalSource(PromotionRepository(owner), _policies(owner))._budget(
            writer, deadline_ns
        ):
            body()
    elif reader == "approval-owner":
        proposals = ApprovalProposalSource(PromotionRepository(owner), _policies(owner))
        with ApprovalOwnerSource(PromotionApprovalRepository(owner, proposals), proposals)._budget(
            writer, deadline_ns
        ):
            body()
    else:
        raise AssertionError("unknown controlled Store reader")


@pytest.mark.parametrize("reader", _READERS)
def test_reader_child_deadline_interrupts_sql_and_parent_remains_usable(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, reader: str
) -> None:
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    child_deadline = clock.monotonic_ns() + _WAIT_NS // 2
    parent_deadline = clock.monotonic_ns() + _WAIT_NS
    reading = False
    physical_checks = 0
    completed = False

    def parent_check() -> None:
        nonlocal physical_checks
        if reading:
            physical_checks += 1
            if physical_checks == 2:
                clock.advance_ns(child_deadline - clock.monotonic_ns())
        if clock.monotonic_ns() >= parent_deadline:
            raise TimeoutError("original caller read deadline")

    def operation(writer: WriterConnection) -> None:
        def physical_read() -> None:
            nonlocal reading, completed
            reading = True
            try:
                writer.query(_PHYSICAL_READ)
                completed = True
            finally:
                reading = False

        with writer.transaction():
            with writer.read_budget(parent_check):
                token = writer._active_read_budget()
                assert token is not None
                with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
                    _read_under_child(
                        reader, owner, writer, child_deadline, physical_read, monkeypatch
                    )
                # Entry is check one; check two is the real SQLite VM progress
                # callback. No decoder or post-query poll completes the SELECT.
                assert physical_checks == 2
                assert not completed
                assert clock.monotonic_ns() == child_deadline
                assert clock.monotonic_ns() < parent_deadline
                assert writer._active_read_budget() is token
                assert writer.query("SELECT 1") == [(1,)]
            assert writer.transaction_active
        assert writer._active_read_budget() is None
        assert writer.audit_observer_owned

    owner.call(operation, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


@pytest.mark.parametrize("reader", _READERS)
def test_reader_preserves_sticky_original_parent_failure(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, reader: str
) -> None:
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    parent_deadline = clock.monotonic_ns() + _WAIT_NS
    original = TimeoutError("original promotion caller lease expired")
    reading = False
    physical_checks = 0
    parent_checks = 0
    completed = False

    def parent_check() -> None:
        nonlocal parent_checks, physical_checks
        parent_checks += 1
        if reading:
            physical_checks += 1
            if physical_checks == 2:
                clock.advance_ns(parent_deadline - clock.monotonic_ns())
        if clock.monotonic_ns() >= parent_deadline:
            raise original

    def operation(writer: WriterConnection) -> None:
        def physical_read() -> None:
            nonlocal reading, completed
            reading = True
            try:
                writer.query(_PHYSICAL_READ)
                completed = True
            finally:
                reading = False

        with writer.transaction():
            with pytest.raises(TimeoutError) as outer, writer.read_budget(parent_check):  # noqa: PT012 -- The parent must retain its original failure after the actual child exits.
                token = writer._active_read_budget()
                with pytest.raises(TimeoutError) as child:
                    _read_under_child(
                        reader,
                        owner,
                        writer,
                        parent_deadline + _WAIT_NS,
                        physical_read,
                        monkeypatch,
                    )
                assert child.value is original
                assert physical_checks == 2
                assert not completed
                assert writer._active_read_budget() is token
                checks_after_failure = parent_checks
                with pytest.raises(TimeoutError) as retained:
                    writer.query("SELECT 1")
                assert retained.value is original
                assert parent_checks == checks_after_failure
            assert outer.value is original
            assert writer.transaction_active
            assert writer.query("SELECT 1") == [(1,)]
        assert writer._active_read_budget() is None

    owner.call(operation, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


@pytest.mark.parametrize("reader", _READERS)
@pytest.mark.parametrize("denied", ["cached-write", "commit", "savepoint"])
def test_reader_child_cannot_widen_permissions_or_end_the_caller_full(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, reader: str, denied: str
) -> None:
    deadline = owner.clock.monotonic_ns() + _WAIT_NS

    def operation(writer: WriterConnection) -> None:
        writer.execute("CREATE TABLE original_reader_rows(value INTEGER NOT NULL)")
        cached = "INSERT INTO original_reader_rows VALUES (?) RETURNING value"
        assert writer.query(cached, (1,)) == [(1,)]

        def denied_operation() -> None:
            def attempt() -> None:
                if denied == "cached-write":
                    writer.query(cached, (2,))
                elif denied == "commit":
                    writer.execute("COMMIT")
                else:
                    writer.execute("SAVEPOINT original_reader_child")

            with pytest.raises(StatementRefusedError):
                attempt()
            assert writer.transaction_active

        with writer.transaction():
            with writer.read_budget(lambda: None):
                token = writer._active_read_budget()
                _read_under_child(reader, owner, writer, deadline, denied_operation, monkeypatch)
                assert writer._active_read_budget() is token
                with pytest.raises(StatementRefusedError):
                    writer.execute("INSERT INTO original_reader_rows VALUES (2)")
                assert writer.transaction_active
            assert writer.transaction_active
            writer.execute("INSERT INTO original_reader_rows VALUES (2)")
        assert writer.query("SELECT value FROM original_reader_rows ORDER BY value") == [(1,), (2,)]

    owner.call(operation, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
