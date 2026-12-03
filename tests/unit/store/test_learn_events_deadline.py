"""Original event deadlines interrupt real SQLite and retire their physical lease.

The existing GENESIS component fixture supplies synthetic adaptation DATA through
the real Core writer. No public activation, THROTTLE feed or phase claim is made.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.runtime.test_adapt_runtime import deadline, genesis_event, seed_component
from tests.unit.store.test_learn_events import capture, original_event, owner
from trader.store import WriterConnection
from trader.store.repos.learn_events import LearnEventsRepository
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from trader.store.connection import Params, Row
    from trader.store.writer_thread import WriterThread

__all__ = ["owner"]

_PHYSICAL_SQL = (
    "WITH RECURSIVE original_event_read(n) AS "
    "(VALUES(1) UNION ALL SELECT n+1 FROM original_event_read WHERE n<1000000) "
    "SELECT sum(n) FROM original_event_read"
)


@dataclass(slots=True)
class PhysicalRead:
    active: bool = False
    checks: int = 0
    entered: bool = False
    finished: bool = False


def restored_writer(writer: WriterConnection) -> None:
    assert writer._active_read_budget() is None  # Check the actual retired physical lease.
    assert writer.audit_observer_owned
    assert not writer.transaction_active
    assert writer.query("SELECT 1") == [(1,)]
    with writer.transaction():
        assert writer.query("SELECT 1") == [(1,)]
    assert not writer.transaction_active
    assert writer._active_read_budget() is None  # A later original FULL leaves no lease.


@pytest.mark.parametrize("operation", ["capture", "read"])
# Keep actual SQL interruption, its original exception and owner recovery in one control.
def test_original_event_deadline_interrupts_physical_sql_and_restores_writer(  # noqa: PLR0915
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    manifest = seed_component(owner)
    reader = LearnEventsRepository(owner)
    cut = capture(reader)
    original = original_event(owner, str(genesis_event(manifest)["event_id"]))
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    fixed_deadline = deadline(owner)
    original_mono, original_query = clock.monotonic_ns, WriterConnection.query
    original_deadline = reader._deadline  # Retain and observe the actual deadline check.
    observed = PhysicalRead()
    checked_deadlines: list[int] = []
    original_errors: list[TimeoutError] = []
    prefix = (
        "SELECT sequence FROM learn_adapt_event"
        if operation == "capture"
        else "SELECT ev.sequence,ev.audit_seq"
    )

    def measured_clock() -> int:
        if observed.active:
            observed.checks += 1
            # query() checks once before entering SQLite; the second check is
            # its actual VM progress callback, not an after-query deadline.
            if observed.checks == 2:
                clock.advance_ns(fixed_deadline - original_mono())
        return original_mono()

    def retained_deadline(value: int) -> None:
        checked_deadlines.append(value)
        try:
            original_deadline(value)
        except TimeoutError as error:
            original_errors.append(error)
            raise

    def physical_query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        if sql.startswith(prefix):
            observed.entered = True
            assert writer._active_read_budget() is not None  # The repository installed this lease.
            observed.active = True
            try:
                original_query(writer, _PHYSICAL_SQL)
                observed.finished = True
            finally:
                observed.active = False
        return original_query(writer, sql, params)

    async def execute_original() -> None:
        if operation == "capture":
            await reader.capture(deadline_ns=fixed_deadline)
        else:
            await reader.read(
                cut=cut,
                after_sequence=0,
                limit=1,
                max_event_bytes=original.allocated_bytes,
                max_total_bytes=original.allocated_bytes,
                deadline_ns=fixed_deadline,
            )

    with monkeypatch.context() as patch:
        patch.setattr(clock, "monotonic_ns", measured_clock)
        patch.setattr(reader, "_deadline", retained_deadline)
        patch.setattr(WriterConnection, "query", physical_query)
        with pytest.raises(TimeoutError, match="LEARN_EVENT_DEADLINE_EXPIRED") as expired:
            asyncio.run(execute_original())

    assert observed.entered
    assert observed.checks == 2
    assert not observed.finished
    assert clock.monotonic_ns() == fixed_deadline
    assert checked_deadlines
    assert set(checked_deadlines) == {fixed_deadline}
    assert original_errors
    assert expired.value is original_errors[0]
    owner.call(restored_writer, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    recovered = capture(reader)
    assert recovered.audit == cut.audit
    assert recovered.through_sequence == cut.through_sequence
    page = asyncio.run(
        reader.read(
            cut=cut,
            after_sequence=0,
            limit=1,
            max_event_bytes=original.allocated_bytes,
            max_total_bytes=original.allocated_bytes,
            deadline_ns=deadline(owner),
        )
    )
    assert page.cut == cut
    assert len(page.events) == 1
    assert page.events[0].event_json == original.data
