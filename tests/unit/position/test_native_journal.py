"""Normal P11 codec and async-owner controls; no service/native acceptance claim.

The states come from the existing manager's SYNTHETIC known-entry fixture. The
Core owner below is an explicit test composition of the real Writer/AuditLog;
it is not the production P6 retained-owner adapter, which remains to be wired.
"""

import asyncio
import json
import threading
from collections.abc import Callable
from copy import deepcopy
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.position.test_manager_recover import (
    REDUCE,
    _decided,
    _opened,
    _reduction_trade,
    _TransportError,
)
from tests.unit.risk.support import TRADE_ID
from trader.positions.manager import ManagementRecord
from trader.positions.native_journal import (
    MANAGEMENT_STATE_ACTION,
    ManagementJournalConflictError,
    ManagementJournalWireError,
    NativeManagementJournal,
    management_record_bytes,
    management_record_from_bytes,
)
from trader.store import WriterConnection, core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.migrate import require_full
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, NS_PER_S, SystemClock

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


async def _history() -> tuple[tuple[ManagementRecord, ...], ManagementRecord]:
    manager, _, venue, journal = await _opened(_reduction_trade())
    venue.lose = REDUCE
    with pytest.raises(_TransportError):
        await manager.handle(_decided(0, "102.5", 0))
    pending = manager.snapshot(TRADE_ID)
    assert pending.pending
    assert pending.completed_ids
    await manager.recover(TRADE_ID)
    assert not manager.snapshot(TRADE_ID).pending
    return tuple(deepcopy(journal.writes)), pending


def _saved(writer: WriterConnection, clock: SystemClock, trade_ref: str) -> bytes | None:
    """Test-only replay of actual Core rows; no materialized state or extra table."""
    audit = AuditLog(writer, clock)
    audit.verify()
    previous: ManagementRecord | None = None
    document: bytes | None = None
    for action, payload in audit.rows_with_prefix("execution.position-management."):
        assert action == MANAGEMENT_STATE_ACTION
        candidate = canonical_bytes(payload)
        record = management_record_from_bytes(candidate)
        if record.trade.trade_ref != trade_ref:
            continue
        assert record.revision == (0 if previous is None else previous.revision + 1)
        assert previous is None or record.trade == previous.trade
        previous, document = record, candidate
    return document


class _CoreOwner:
    """Fixture only: one retained job on the SAME actual Core WriterThread."""

    def __init__(self, writer: WriterThread, clock: SystemClock) -> None:
        self.writer, self.clock = writer, clock
        self.entered, self.release = threading.Event(), threading.Event()
        self.pause_before_full = self.pause_after_full = False
        self.deadlines: list[int] = []
        self._job: asyncio.Task[bytes | None] | None = None
        self._key: tuple[object, ...] | None = None

    def _current(self, deadline_ns: int) -> None:
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("original journal operation expired")

    async def _run(
        self,
        key: tuple[object, ...],
        operation: Callable[[WriterConnection], bytes | None],
        deadline_ns: int,
    ) -> bytes | None:
        self.deadlines.append(deadline_ns)
        if self._job is None:
            self._current(deadline_ns)
            self._key = key
            self._job = asyncio.create_task(self.writer.run(operation))
        elif self._key != key:
            raise RuntimeError("fixture original completion remains uncollected")
        job, captured_key = self._job, self._key
        # An already completed FULL result remains collectable after its horizon.
        remaining = (deadline_ns - self.clock.monotonic_ns()) / NS_PER_S
        if not job.done() and remaining <= 0:
            raise TimeoutError("original journal observation expired")
        try:
            if job.done():
                result = job.result()
            else:
                async with asyncio.timeout(remaining):
                    result = await asyncio.shield(job)
        except (asyncio.CancelledError, TimeoutError):
            raise  # Retain the physical job, original key and result.
        except Exception:
            if self._job is job and self._key == captured_key:
                self._job = self._key = None
            raise
        if self._job is job and self._key == captured_key:
            self._job = self._key = None
        return result

    async def read_state(self, trade_ref: str, *, deadline_ns: int) -> bytes | None:
        def read(writer: WriterConnection) -> bytes | None:
            self._current(deadline_ns)
            return _saved(writer, self.clock, trade_ref)

        return await self._run(("read", trade_ref, deadline_ns), read, deadline_ns)

    def _pause(self) -> None:
        self.entered.set()
        if not self.release.wait(WAIT_S):
            raise TimeoutError("fixture writer pause expired")

    async def write_state(
        self, expected_revision: int | None, document: bytes, *, deadline_ns: int
    ) -> None:
        supplied = management_record_from_bytes(document)

        def write(writer: WriterConnection) -> None:
            require_full(writer)
            self._current(deadline_ns)
            with writer.transaction():
                saved = _saved(writer, self.clock, supplied.trade.trade_ref)
                previous = None if saved is None else management_record_from_bytes(saved)
                actual = None if previous is None else previous.revision
                if actual != expected_revision:
                    raise ManagementJournalConflictError("actual Core journal revision changed")
                if previous is not None and previous.trade != supplied.trade:
                    raise ValueError("frozen normal-entry trade changed")
                if self.pause_before_full:
                    self._pause()
                self._current(deadline_ns)
                AuditLog(writer, self.clock).append_pending(
                    MANAGEMENT_STATE_ACTION,
                    loads_strict(document),
                    AuditContext("SYSTEM", "test.position-management", supplied.trade.entry.book),
                )
            if self.pause_after_full:
                self._pause()

        await self._run(("write", expected_revision, document, deadline_ns), write, deadline_ns)

    async def close(self) -> None:
        self.release.set()
        try:
            if self._job is not None:
                await asyncio.shield(self._job)
        finally:
            await asyncio.to_thread(self.writer.close)


async def _core(directory: Path) -> tuple[NativeManagementJournal, _CoreOwner]:
    clock = SystemClock()
    writer = await asyncio.to_thread(
        WriterThread,
        core_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
        clock,
    )
    owner = _CoreOwner(writer, clock)
    return NativeManagementJournal(owner), owner


def _deadline(owner: _CoreOwner) -> int:
    return owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def test_normal_codec_retains_supplied_profile_pending_and_completed_results() -> None:
    assert MANAGEMENT_STATE_ACTION == "execution.position-management.state.v1"
    history, pending = asyncio.run(_history())
    for record in (history[0], pending, history[-1]):
        document = management_record_bytes(record)
        restored = management_record_from_bytes(document)
        assert restored == record
        assert restored is not record
        assert restored.trade == _reduction_trade()
        assert management_record_bytes(restored) == document
        assert b'"v":1' in document


@pytest.mark.parametrize(
    "fault", ["duplicate", "version_bool", "revision_text", "money_number", "extra"]
)
def test_external_journal_wire_refuses_ambiguous_or_coerced_fields(fault: str) -> None:
    history, _ = asyncio.run(_history())
    document = management_record_bytes(history[0])
    wire = json.loads(document)
    if fault == "duplicate":
        document = b'{"v":1,' + document[1:]
    else:
        if fault == "version_bool":
            wire["v"] = True
        elif fault == "revision_text":
            wire["record"]["revision"] = "0"
        elif fault == "money_number":
            wire["record"]["trade"]["profile"]["entry_price"] = 100
        else:
            wire["record"]["trade"]["profile"]["unknown_field"] = "refuse"
        document = canonical_bytes(wire)
    with pytest.raises(ManagementJournalWireError):
        management_record_from_bytes(document)


def test_same_core_full_cas_and_reopen_restore_exact_supplied_normal_states(tmp_path: Path) -> None:
    async def scenario() -> None:
        history, _ = await _history()
        journal, owner = await _core(tmp_path)
        try:
            for record in history:
                await journal.commit_async(
                    None if record.revision == 0 else record.revision - 1,
                    record,
                    deadline_ns=_deadline(owner),
                )
            before = await owner.writer.run(lambda writer: AuditLog(writer, owner.clock).head())
            with pytest.raises(ManagementJournalConflictError):
                await journal.commit_async(0, history[1], deadline_ns=_deadline(owner))
            after = await owner.writer.run(lambda writer: AuditLog(writer, owner.clock).verify())
            assert after == before
        finally:
            await owner.close()
        reopened, current = await _core(tmp_path)
        try:
            restored = await reopened.load_async(TRADE_ID, deadline_ns=_deadline(current))
            assert restored == history[-1]
            assert restored is not None
            assert not restored.pending
            assert restored.completed_ids == history[-1].completed_ids
        finally:
            await current.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("after_full", [False, True])
def test_paused_real_writer_keeps_core_responsive_and_cancelled_commit_owned(
    tmp_path: Path, after_full: bool
) -> None:
    async def scenario() -> None:
        history, _ = await _history()
        journal, owner = await _core(tmp_path)
        owner.pause_before_full, owner.pause_after_full = not after_full, after_full
        deadline = _deadline(owner)
        commit = asyncio.create_task(journal.commit_async(None, history[0], deadline_ns=deadline))
        try:
            assert await asyncio.to_thread(owner.entered.wait, WAIT_S)
            # This is reached while the actual Writer job remains paused.
            assert not commit.done(), "Core blocked until the actual Writer returned"
            commit.cancel()
            with pytest.raises(asyncio.CancelledError):
                await commit
            assert owner._job is not None
            assert not owner._job.done()
            owner.release.set()
            await journal.commit_async(None, history[0], deadline_ns=deadline)
            assert owner.deadlines == [deadline, deadline]
            restored = await journal.load_async(TRADE_ID, deadline_ns=deadline)
            assert restored == history[0]
            count = await owner.writer.run(
                lambda writer: len(
                    [
                        payload
                        for action, payload in AuditLog(writer, owner.clock).rows_with_prefix(
                            "execution.position-management."
                        )
                        if action == MANAGEMENT_STATE_ACTION
                    ]
                )
            )
            assert count == 1
        finally:
            owner.release.set()
            await asyncio.gather(commit, return_exceptions=True)
            await owner.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("old_fails", [False, True])
def test_late_second_observer_cannot_release_a_new_paused_writer_job(  # noqa: PLR0915 -- Keep the complete two-observer/next-physical-job chronology together.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, old_fails: bool
) -> None:
    """A/B collect one real job; A admits C before B observes the old result.

    The first registered observer continues directly into C before the second
    observer resumes. The independent read must refuse while C's real Writer is
    paused, proving its physical ownership survived B's success/error cleanup.
    """

    async def scenario() -> None:  # noqa: PLR0915 -- One causally ordered Writer completion, two observers and its successor.
        history, _ = await _history()
        journal, owner = await _core(tmp_path)
        owner.pause_before_full = True
        pause = owner._pause
        fail_next = old_fails

        def paused_writer() -> None:
            nonlocal fail_next
            pause()
            if fail_next:
                fail_next = False
                raise OSError("fixture old Writer outcome")

        monkeypatch.setattr(owner, "_pause", paused_writer)
        deadline = _deadline(owner)
        order: list[str] = []
        second_started, read_started = asyncio.Event(), asyncio.Event()
        successor = history[0] if old_fails else history[1]

        async def collect_old() -> None:
            if old_fails:
                with pytest.raises(OSError, match="fixture old Writer outcome"):
                    await journal.commit_async(None, history[0], deadline_ns=deadline)
            else:
                await journal.commit_async(None, history[0], deadline_ns=deadline)

        async def first_observer() -> None:
            await collect_old()
            order.append("A collected old")
            owner.entered.clear()
            owner.release.clear()
            order.append("A started C")
            await journal.commit_async(None if old_fails else 0, successor, deadline_ns=deadline)

        async def second_observer() -> None:
            second_started.set()
            await collect_old()
            order.append("B collected old")

        async def different_read() -> ManagementRecord | None:
            read_started.set()
            return await journal.load_async(TRADE_ID, deadline_ns=deadline)

        observers: list[asyncio.Task[object]] = []
        first = asyncio.create_task(first_observer())
        observers.append(first)
        try:
            assert await asyncio.to_thread(owner.entered.wait, WAIT_S)
            second = asyncio.create_task(second_observer())
            observers.append(second)
            await second_started.wait()
            # Both observers now await the same paused physical job, in A/B order.
            owner.release.set()
            await second
            assert order == ["A collected old", "A started C", "B collected old"]
            assert await asyncio.to_thread(owner.entered.wait, WAIT_S)
            assert not first.done()
            independent = asyncio.create_task(different_read())
            observers.append(independent)
            await read_started.wait()
            assert independent.done(), "late old observer released the still-paused C job"
            with pytest.raises(RuntimeError, match="original completion remains uncollected"):
                await independent
            owner.release.set()
            await first
            restored = await journal.load_async(TRADE_ID, deadline_ns=deadline)
            assert restored == successor
            count = await owner.writer.run(
                lambda writer: len(
                    [
                        payload
                        for action, payload in AuditLog(writer, owner.clock).rows_with_prefix(
                            "execution.position-management."
                        )
                        if action == MANAGEMENT_STATE_ACTION
                    ]
                )
            )
            assert count == (1 if old_fails else 2)
        finally:
            owner.release.set()
            await asyncio.gather(*observers, return_exceptions=True)
            await owner.close()

    asyncio.run(scenario())
