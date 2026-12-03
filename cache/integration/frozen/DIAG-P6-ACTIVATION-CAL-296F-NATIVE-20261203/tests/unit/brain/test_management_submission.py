"""Durable original-request reads over actual Core/journal owners, using unit DATA.

The owned STATUS/account fixtures and synthetic native replies do not establish
position custody, clock qualification, charter storage or provider execution.
"""

import asyncio
import os
import stat
from pathlib import Path

import pytest

from tests.unit.brain.management_builders import management_reply
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_management_horizon import horizon_for, with_horizon
from tests.unit.brain.test_management_runtime import (
    WAIT_S,
    ManagementRig,
    management_job,
    management_owner,
    management_runtime,
)
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Explicit native-file unit DATA fixture.
)
from trader.agent.brain import journal as journal_module
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob, CallReceipt, RuntimeRefusedError
from trader_domain.brain_outputs import Parsed
from trader_domain.brain_records import (
    AiCallRecordV2,
    JournalEntry,
    ManagementReviewRecord,
    ManagementReviewRecordV2,
    read_entry,
)
from trader_domain.brain_wire import ManagementCallRequest, request_sha256
from trader_domain.clock import ManualClock


def physical_journal(directory: Path) -> bytes:
    return b"".join(path.read_bytes() for path in sorted(directory.glob("brain-*.jsonl")))


def assert_lookup_read_only(
    rig: ManagementRig, request_id: str, expected: JournalEntry | None, absent_id: str
) -> None:
    tip = rig.journal.tip
    budget = rig.runtime.budget.view(P)
    assert rig.runtime.management_review_submission(request_id) == expected
    assert rig.runtime.management_review_submission(absent_id) is None
    assert rig.journal.tip == tip
    assert rig.runtime.budget.view(P) == budget
    assert rig.channel.sent.empty()


def submit_fsynced(
    rig: ManagementRig, job: BrainJob, directory: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[asyncio.Future[CallReceipt], list[JournalEntry]]:
    fsynced: list[JournalEntry] = []

    def observe_sync(fd: int) -> None:
        os.fsync(fd)
        if stat.S_ISREG(os.fstat(fd).st_mode):
            written = read_entry(physical_journal(directory).splitlines()[-1])
            if isinstance(written.record, ManagementReviewRecord):
                assert written.record.request_id == job.request.request_id
                fsynced.append(written)

    with monkeypatch.context() as patch:
        patch.setattr(journal_module, "_sync", observe_sync)
        future = rig.runtime.submit_management_review_job(job)
    return future, fsynced


async def assert_recovered_submission(
    directory: Path,
    clock: ManualClock,
    request_id: str,
    absent_id: str,
    original: JournalEntry,
) -> None:
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        restored = management_owner(journal, clock)
        try:
            tip = journal.tip
            budget = restored.budget.view(P)
            recovered = restored.management_review_submission(request_id)
            assert recovered == original
            assert recovered is not None
            assert recovered.line() == original.line()
            assert recovered.record == original.record
            assert restored.management_review_submission(absent_id) is None
            assert journal.tip == tip
            assert restored.budget.view(P) == budget
            assert physical_journal(directory).count(original.line() + b"\n") == 1
        finally:
            await restored.close()


@pytest.mark.parametrize("supplied_horizon", [False, True])
def test_original_submission_is_fsynced_before_dispatch_and_survives_expiry_restart(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    supplied_horizon: bool,
) -> None:
    async def run() -> None:
        directory = tmp_path / "journal"
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            horizon = horizon_for(job, rig.clock) if supplied_horizon else None
            if horizon is not None:
                job = with_horizon(job, horizon)
            request = job.request
            assert isinstance(request, ManagementCallRequest)
            other = management_job(
                rig.clock, rig.connected.account, request_ref="recover:17:review:other"
            )
            budget = rig.runtime.budget.view(P)
            assert_lookup_read_only(rig, request.request_id, None, other.request.request_id)

            future, fsynced = submit_fsynced(rig, job, directory, monkeypatch)
            original = rig.runtime.management_review_submission(request.request_id)
            assert original is not None
            assert fsynced == [original]
            assert isinstance(original.record, ManagementReviewRecord)
            if horizon is None:
                assert type(original.record) is ManagementReviewRecord
            else:
                assert type(original.record) is ManagementReviewRecordV2
                assert original.record.operation_horizon == horizon
            assert original.record.scope == request.scope
            assert original.record.pack_document == request.user_text
            assert original.record.request_sha256 == request_sha256(request)
            line = original.line() + b"\n"
            assert physical_journal(directory).endswith(line)
            assert_lookup_read_only(rig, request.request_id, original, other.request.request_id)
            assert rig.runtime.budget.view(P) == budget

            frame = await rig.frame()
            assert frame.context.scope_record_hash == original.record_hash
            assert frame.request == request
            receipt = rig.runtime.receive(
                rig.connected.session, rig.answer(job, management_reply(request.pack_ref))
            )
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None
            assert isinstance(receipt.parsed, Parsed)
            assert rig.runtime.budget.view(P).hour == 2
            assert rig.runtime.budget.view(P).in_flight == 0
            rig.clock.advance_ns(request.deadline_utc_ns - rig.clock.now_utc_ns())
            tip = rig.journal.tip
            assert rig.runtime.management_review_submission(request.request_id) == original
            assert rig.journal.tip == tip
            assert rig.runtime.budget.view(P).hour == 2
            assert rig.channel.sent.empty()
            clock = rig.clock

        await assert_recovered_submission(
            directory, clock, request.request_id, other.request.request_id, original
        )

    asyncio.run(run())


def test_duplicate_durable_originals_refuse_history_after_actual_result(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            request = job.request
            assert isinstance(request, ManagementCallRequest)
            future = rig.runtime.submit_management_review_job(job)
            await rig.frame()
            receipt = rig.runtime.receive(
                rig.connected.session, rig.answer(job, management_reply(request.pack_ref))
            )
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None
            original = rig.runtime.management_review_submission(request.request_id)
            assert original is not None
            duplicate = rig.journal.append(original.record)
            assert duplicate.record == original.record
            assert duplicate.record_hash != original.record_hash
            tip = rig.journal.tip
            with pytest.raises(RuntimeRefusedError, match=r"^MANAGEMENT_HISTORY_CONFLICT$"):
                rig.runtime.management_review_submission(request.request_id)
            assert rig.journal.tip == tip
            assert rig.runtime.budget.view(P).in_flight == 0
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_cancelled_waiter_keeps_original_and_actual_completed_call(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            request = job.request
            assert isinstance(request, ManagementCallRequest)
            future = rig.runtime.submit_management_review_job(job)
            frame = await rig.frame()
            original = rig.runtime.management_review_submission(request.request_id)
            assert original is not None
            assert frame.context.scope_record_hash == original.record_hash
            future.cancel()
            receipt = rig.runtime.receive(
                rig.connected.session, rig.answer(job, management_reply(request.pack_ref))
            )
            assert future.cancelled()
            assert receipt is not None
            assert isinstance(receipt.parsed, Parsed)
            (completed,) = [
                entry
                for entry in rig.journal.replay()
                if isinstance(entry.record, AiCallRecordV2)
                and entry.record.request_id == request.request_id
            ]
            assert completed.record_hash == receipt.journal_hash
            tip = rig.journal.tip
            assert rig.runtime.management_review_submission(request.request_id) == original
            assert rig.journal.tip == tip
            assert rig.runtime.budget.view(P).hour == 2
            assert rig.runtime.budget.view(P).in_flight == 0
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_failed_original_fsync_latches_reads_despite_unacknowledged_physical_line(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            request = job.request
            assert isinstance(request, ManagementCallRequest)
            directory = tmp_path / "journal"
            before = physical_journal(directory)

            def refuse_sync(_fd: int) -> None:
                raise OSError("synthetic original-request sync failure")

            with monkeypatch.context() as patch:
                patch.setattr(journal_module, "_sync", refuse_sync)
                with pytest.raises(JournalBrokenError, match=r"^JOURNAL_BROKEN$"):
                    rig.runtime.submit_management_review_job(job)
            assert rig.journal.broken
            assert not rig.runtime.available
            uncertain = physical_journal(directory)
            assert uncertain.startswith(before)
            unacknowledged = read_entry(uncertain[len(before) :].removesuffix(b"\n"))
            assert isinstance(unacknowledged.record, ManagementReviewRecord)
            assert unacknowledged.record.request_id == request.request_id
            assert unacknowledged.record.scope == request.scope
            assert unacknowledged.record.pack_document == request.user_text
            assert rig.channel.sent.empty()
            with pytest.raises(JournalBrokenError, match=r"^JOURNAL_BROKEN$"):
                rig.runtime.management_review_submission(request.request_id)
            assert physical_journal(directory) == uncertain
            await rig.runtime.close()
            assert physical_journal(directory) == uncertain

    asyncio.run(run())


def test_closed_journal_refuses_original_lookup_instead_of_returning_absent(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            request = job.request
            assert isinstance(request, ManagementCallRequest)
            future = rig.runtime.submit_management_review_job(job)
            await rig.frame()
            receipt = rig.runtime.receive(
                rig.connected.session, rig.answer(job, management_reply(request.pack_ref))
            )
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None
            original = rig.runtime.management_review_submission(request.request_id)
            assert original is not None
            await rig.runtime.close()
            rig.journal.close()
            raw = physical_journal(tmp_path / "journal")
            with pytest.raises(JournalBrokenError, match=r"^JOURNAL_BROKEN$"):
                rig.runtime.management_review_submission(request.request_id)
            with pytest.raises(JournalBrokenError, match=r"^JOURNAL_BROKEN$"):
                rig.runtime.management_review_submission("absent-original")
            assert physical_journal(tmp_path / "journal") == raw

    asyncio.run(run())
