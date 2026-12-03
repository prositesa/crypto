"""FN21 real Store daily/full verification, cancellation and failure observations."""

import asyncio
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from threading import Event

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.admin.audit.audit import Audit, AuditContext, AuditHead, AuditIntegrityError
from trader.admin.audit.verification import (
    DAILY_OFFSET_NS,
    DAY_NS,
    AuditVerification,
    VerificationBusyError,
    VerificationReceipt,
)
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.writer_thread import WriterThread
from trader_domain.clock import NS_PER_MS, ManualClock

WAIT_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


@pytest.fixture
def clock() -> ManualClock:
    return ManualClock(DAY_NS + DAILY_OFFSET_NS - 1)


@pytest.fixture
def owner(tmp_path: Path, clock: ManualClock) -> Iterator[WriterThread]:
    directory = tmp_path / "data"
    directory.mkdir()
    writer = WriterThread(
        core_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        yield writer
    finally:
        writer.close()


def append(owner: WriterThread, action: str) -> AuditHead:
    return owner.call(
        lambda writer: Audit(writer, owner.clock).append(
            action, {"observed": action}, AuditContext("SYSTEM", "test.audit_verification")
        )
    )


def test_daily_due_verifies_real_head_once_without_sql_writes(
    owner: WriterThread, clock: ManualClock
) -> None:
    async def scenario() -> None:
        expected = append(owner, "ONE")
        verifier = AuditVerification(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        before = owner.call(lambda writer: writer.query("SELECT total_changes()"))
        assert await verifier.run_due() is None
        clock.advance_ns(1)
        receipt = await verifier.run_due()
        assert receipt is not None
        assert receipt.head == expected
        assert not receipt.full
        assert receipt.verified_utc_ns == DAY_NS + DAILY_OFFSET_NS
        assert receipt.anchor_line() == (
            f"CHAIN_ANCHOR database=core.db sequence=1 row_hash={expected.row_hash} "
            f"verified_utc_ns={DAY_NS + DAILY_OFFSET_NS}"
        )
        assert await verifier.run_due() is None
        assert verifier.last_completed is receipt
        assert owner.call(lambda writer: writer.query("SELECT total_changes()")) == before

    asyncio.run(scenario())


def test_daily_uses_original_native_prefix_and_full_request_rechecks_all_rows(
    owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        for number in range(12):
            append(owner, str(number))
        checked: list[int] = []
        original = AuditLog._checked_row

        def witness(audit: AuditLog, expected: AuditHead, values: tuple[object, ...]) -> AuditHead:
            checked.append(expected.sequence)
            return original(audit, expected, values)

        monkeypatch.setattr(AuditLog, "_checked_row", witness)
        clock.advance_ns(1)
        verifier = AuditVerification(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        incremental = await verifier.run_due()
        assert incremental is not None
        assert incremental.head.sequence == 12
        assert checked == [11]
        checked.clear()
        full = await verifier.verify(full=True)
        assert full.head == incremental.head
        assert full.full
        assert checked == list(range(12))

    asyncio.run(scenario())


def test_clock_correction_does_not_duplicate_a_completed_daily_run(
    owner: WriterThread, clock: ManualClock
) -> None:
    async def scenario() -> None:
        first = append(owner, "ONE")
        clock.advance_ns(1)
        verifier = AuditVerification(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        initial = await verifier.run_due()
        assert initial is not None
        assert initial.head == first
        second = append(owner, "TWO")
        clock.step_utc_ns(-DAY_NS)
        assert await verifier.run_due() is None
        clock.step_utc_ns(DAY_NS)
        assert await verifier.run_due() is None
        clock.advance_ns(DAY_NS)
        next_day = await verifier.run_due()
        assert next_day is not None
        assert next_day.head == second

    asyncio.run(scenario())


def test_external_tamper_is_not_a_successful_checkpoint(
    owner: WriterThread, clock: ManualClock
) -> None:
    async def scenario() -> None:
        append(owner, "ONE")
        clock.advance_ns(1)
        verifier = AuditVerification(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        previous = await verifier.run_due()
        assert previous is not None
        with closing(sqlite3.connect(owner.settings.path)) as raw, raw:
            raw.execute("DROP TRIGGER audit_log_no_update")
            raw.execute("UPDATE audit_log SET action='changed'")
        clock.advance_ns(DAY_NS)
        with pytest.raises(AuditIntegrityError):
            await verifier.run_due()
        assert verifier.last_completed is previous
        with pytest.raises(AuditIntegrityError):
            await verifier.run_due()

    asyncio.run(scenario())


def test_cancellation_joins_original_read_retains_its_result_and_excludes_overlap(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        expected = append(owner, "ONE")
        entered, release = Event(), Event()
        original = AuditLog._checked_row

        def blocked(audit: AuditLog, head: AuditHead, values: tuple[object, ...]) -> AuditHead:
            entered.set()
            if not release.wait(WAIT_SECONDS):
                raise TimeoutError("test audit release absent")
            return original(audit, head, values)

        monkeypatch.setattr(AuditLog, "_checked_row", blocked)
        verifier = AuditVerification(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        task = asyncio.create_task(verifier.verify(full=True))
        try:
            assert await asyncio.to_thread(entered.wait, WAIT_SECONDS)
            task.cancel()
            with pytest.raises(VerificationBusyError):
                await verifier.verify()
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await task
        finally:
            release.set()
            if not task.done():
                await task
        completed = verifier.last_completed
        assert completed is not None
        assert completed.head == expected
        assert verifier.retained_failure is None
        assert (await verifier.verify()).head == expected

    asyncio.run(scenario())


def test_cancelled_read_failure_remains_visible_and_does_not_publish_a_result(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        append(owner, "ONE")
        entered, release = Event(), Event()
        failure = AuditIntegrityError("synthetic read failure")

        def blocked(audit: AuditLog, head: AuditHead, values: tuple[object, ...]) -> AuditHead:
            del audit, head, values
            entered.set()
            if not release.wait(WAIT_SECONDS):
                raise TimeoutError("test audit release absent")
            raise failure

        monkeypatch.setattr(AuditLog, "_checked_row", blocked)
        verifier = AuditVerification(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        task = asyncio.create_task(verifier.verify(full=True))
        try:
            assert await asyncio.to_thread(entered.wait, WAIT_SECONDS)
            task.cancel()
            release.set()
            with pytest.raises(BaseExceptionGroup) as observed:
                await task
        finally:
            release.set()
            if not task.done():
                await task
        assert any(isinstance(error, asyncio.CancelledError) for error in observed.value.exceptions)
        assert failure in observed.value.exceptions
        assert verifier.retained_failure is observed.value
        assert verifier.last_completed is None
        # Repeated requests cannot create another read or grow the retained exception tree.
        for _ in range(3):
            with pytest.raises(
                VerificationBusyError, match="AUDIT_VERIFICATION_RETIREMENT_REQUIRED"
            ):
                await verifier.verify(full=True)
            clock = owner.clock
            assert type(clock) is ManualClock
            clock.advance_ns(DAY_NS)
            with pytest.raises(
                VerificationBusyError, match="AUDIT_VERIFICATION_RETIREMENT_REQUIRED"
            ):
                await verifier.run_due()
            assert verifier.retained_failure is observed.value
            assert observed.value.exceptions == (observed.value.exceptions[0], failure)

    asyncio.run(scenario())


def test_expired_native_reader_budget_stays_visible_and_releases_verifier(
    owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        append(owner, "ONE")
        original = AuditLog._checked_row

        def expired(audit: AuditLog, head: AuditHead, values: tuple[object, ...]) -> AuditHead:
            clock.advance_ns(NS_PER_MS)
            return original(audit, head, values)

        verifier = AuditVerification(owner, timeout_ms=1)
        with monkeypatch.context() as scoped:
            scoped.setattr(AuditLog, "_checked_row", expired)
            with pytest.raises(TimeoutError, match="ADMIN_READER_EXPIRED"):
                await verifier.verify(full=True)
        assert verifier.last_completed is None
        assert (await verifier.verify(full=True)).head.sequence == 1

    asyncio.run(scenario())


@pytest.mark.parametrize("timeout_ms", [0, -1, True])
def test_invalid_native_budget_is_refused(owner: WriterThread, timeout_ms: int) -> None:
    with pytest.raises(ValueError, match="AUDIT_VERIFICATION_BUDGET_REFUSED"):
        AuditVerification(owner, timeout_ms=timeout_ms)


@pytest.mark.parametrize("database", ["other.db", "core.db\ncanary"])
def test_anchor_text_never_accepts_an_arbitrary_database_label(database: str) -> None:
    with pytest.raises(ValueError, match="AUDIT_VERIFICATION_RECEIPT_REFUSED"):
        VerificationReceipt(AuditHead(database, 1, "a" * 64), 0, 0, full=False)
