"""Real Core/PAPER Store custody plus original actor metadata/lifetime controls.

The outbox and Core FULLs are physical. Declared DTOs and the original-method
actor boundary do not establish an admitted native order or financial grant.
Resource values here are explicit unit allocations, never production defaults.
"""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.risk.support import CREATED_UTC_NS, make_intent, make_verdict
from tests.unit.service.test_paper_entry_used import ControlledReceiver, retained_owner
from tests.unit.store.test_paper_entry_used import append_source, outbox_repository
from trader.store import core_database_settings
from trader.store.repos.paper_entry_used import EntryUsedSourceEntry
from trader.store.writer_thread import WriterThread
from trader.sys.service.paper_entry_recovery import EntryUsedAllocation, NativePaperEntryUsed
from trader.sys.service.paper_entry_used import (
    EntryUsedEmptyRecoveryCut,
    EntryUsedNonemptyRecoveryCut,
    EntryUsedUnavailableError,
)
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.risk_records import GENESIS_HASH, RiskCheckRecord
from trader_domain.risk_verdict import check_record

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.store.repos.paper import PaperRepository
    from trader.store.repos.paper_entry_used import EntryUsedSourcePage
    from trader.sys.service.paper_entry_recovery import (
        EntryUsedRecoveryObservation,
        NativePaperEntryRecovery,
    )
    from trader.sys.service.paper_execution import NativePaperExecution

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
H = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
ALLOCATION = EntryUsedAllocation(
    max_source_bytes=1_000_000,
    max_audit_rows=1000,
    max_audit_bytes=4_000_000,
    max_page_rows=8,
    max_page_bytes=2_000_000,
)


def entry_check() -> RiskCheckRecord:
    # Original E2 approval's declared MANUAL provenance, with the SAME intent
    # identity/verdict as the existing external plan models. No resealing or
    # model_copy bypass and no financial admission occurs.
    intent = make_intent(
        origin="MANUAL",
        reference_symbol="BTC",
        authority_ref=None,
        authority_kind=None,
        authority_valid_until_utc_ns=None,
        authority_scope=None,
    )
    return check_record(intent, make_verdict(), prev_hash=GENESIS_HASH, at_utc_ns=CREATED_UTC_NS)


@contextmanager
def graph(
    directory: Path, *, seed: bool = True
) -> Iterator[tuple[WriterThread, PaperRepository, ManualClock]]:
    directory.mkdir(exist_ok=True)
    clock = ManualClock(CREATED_UTC_NS)
    core = WriterThread(core_database_settings(directory), clock)
    try:
        with outbox_repository(directory, clock, seed=False) as paper:
            if seed:
                paper.owner.call(
                    lambda writer: append_source(writer, paper.owner, recorded_check=entry_check()),
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
            yield core, paper, clock
    finally:
        core.close()


def bound(
    owner: NativePaperEntryUsed, paper: PaperRepository, monkeypatch: pytest.MonkeyPatch
) -> tuple[NativePaperExecution, NativePaperEntryRecovery]:
    # Reuse the original actor's metadata methods, with actual physical source
    # namespace and Clock. This cannot start/admit/execute native PAPER.
    native, _financial = retained_owner(ControlledReceiver(), monkeypatch)
    frontier = native.entry_used_replay_needed
    assert frontier is not None
    monkeypatch.setattr(native, "_clock", paper.owner.clock)
    monkeypatch.setattr(
        native,
        "_entry_used_replay_needed",
        replace(
            frontier,
            generation=replace(
                frontier.generation, source_path=paper.owner.settings.path.as_posix()
            ),
        ),
    )
    return native, owner.bind(native, paper)


async def core_count(core: WriterThread) -> int:
    rows = await core.run(lambda writer: writer.query("SELECT COUNT(*) FROM audit_log"))
    assert type(rows[0][0]) is int
    return rows[0][0]


def test_actual_source_core_full_ack_and_native_cut_reopen_without_duplicate_core_full(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def once(
        core: WriterThread,
        paper: PaperRepository,
    ) -> tuple[EntryUsedRecoveryObservation, int]:
        pipeline = NativePaperEntryUsed(core, allocation=ALLOCATION)
        native, _ = bound(pipeline, paper, monkeypatch)
        try:
            result = await pipeline.recover(deadline_ns=H)
            assert result.error is None
            assert isinstance(result.cut, EntryUsedNonemptyRecoveryCut)
            assert result.paper_ack == (3, 1)
            assert result.through is not None
            assert result.through.sequence == 3
            assert native.entry_used_replay_needed is not None
            assert not native.entry_used_replay_needed.full_replay_needed
            return result, await core_count(core)
        finally:
            await pipeline.quiesce()

    directory = tmp_path / "data"
    with graph(directory) as (core, paper, _clock):
        first, count = asyncio.run(once(core, paper))
    # Both actual Writers/file locks have closed. Reopen the SAME physical Core
    # and PAPER files, with the persisted source/cursor/Core progress intact.
    with graph(directory, seed=False) as (core, paper, _clock):
        second, reopened_count = asyncio.run(once(core, paper))
    assert second.cut == first.cut
    assert reopened_count == count


def test_higher_paper_cursor_never_skips_actual_missing_core_prefix(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario(core: WriterThread, paper: PaperRepository) -> None:
        assert await paper.entry_used_acknowledge(
            through=3, expected_revision=None, deadline_ns=H
        ) == (3, 1)
        assert await core_count(core) == 0
        pipeline = NativePaperEntryUsed(core, allocation=ALLOCATION)
        _native, _ = bound(pipeline, paper, monkeypatch)
        result = await pipeline.recover(deadline_ns=H)
        assert result.error is None
        assert isinstance(result.cut, EntryUsedNonemptyRecoveryCut)
        progress = await pipeline.recovery.capture(
            source_path=paper.owner.settings.path, deadline_ns=H
        )
        assert progress is not None
        assert progress.after is None
        assert len(progress.entries) == 1
        assert progress.entries[0].entry.risk_record_hash == entry_check().record_hash
        await pipeline.quiesce()

    with graph(tmp_path / "data") as (core, paper, _clock):
        asyncio.run(scenario(core, paper))


def test_real_legacy_hole_keeps_safe_prefix_and_cannot_ack_later_tail(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario(core: WriterThread, paper: PaperRepository) -> None:
        pipeline = NativePaperEntryUsed(core, allocation=ALLOCATION)
        native, _ = bound(pipeline, paper, monkeypatch)
        result = await pipeline.recover(deadline_ns=H)
        assert result.error is not None
        assert result.cut is None
        assert result.held is not None
        assert result.held.event.sequence == 2
        assert result.paper_ack == (1, 1)
        assert native.entry_used_replay_needed is not None
        assert native.entry_used_replay_needed.full_replay_needed
        before = await core_count(core)
        await pipeline.quiesce()
        again = NativePaperEntryUsed(core, allocation=ALLOCATION)
        bound(again, paper, monkeypatch)
        replay = await again.recover(deadline_ns=H)
        assert replay.held == result.held
        assert replay.paper_ack == (1, 1)
        assert await core_count(core) == before
        await again.quiesce()

    with graph(tmp_path / "data", seed=False) as (core, paper, _clock):
        paper.owner.call(
            lambda writer: append_source(
                writer, paper.owner, missing=True, recorded_check=entry_check()
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        asyncio.run(scenario(core, paper))


def test_measured_empty_source_requires_real_core_full_and_never_acknowledges_zero(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario(core: WriterThread, paper: PaperRepository) -> None:
        pipeline = NativePaperEntryUsed(core, allocation=ALLOCATION)
        native, _ = bound(pipeline, paper, monkeypatch)
        assert native.entry_used_replay_needed is not None
        assert native.entry_used_replay_needed.full_replay_needed
        result = await pipeline.recover(deadline_ns=H)
        assert result.error is None
        assert isinstance(result.cut, EntryUsedEmptyRecoveryCut)
        assert result.core_audit is not None
        assert result.core_audit.database_name == "core.db"
        assert result.through is None
        assert result.captured_head is None
        assert result.paper_ack is None
        assert await paper.entry_used_cursor(deadline_ns=H) is None
        assert await core_count(core) == 1
        await pipeline.quiesce()

    with graph(tmp_path / "data", seed=False) as (core, paper, _clock):
        asyncio.run(scenario(core, paper))


def test_core_completed_before_ack_is_reused_with_actual_source_cut(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario(core: WriterThread, paper: PaperRepository) -> None:
        pipeline = NativePaperEntryUsed(core, allocation=ALLOCATION)
        page = await paper.entry_used_page(after_sequence=0, limit=8, deadline_ns=H)
        completed = await pipeline.recovery.retain_page(page, expected=None, deadline_ns=H)
        assert completed.progress.exhausted
        assert await paper.entry_used_cursor(deadline_ns=H) is None
        count = await core_count(core)
        bound(pipeline, paper, monkeypatch)
        result = await pipeline.recover(deadline_ns=H)
        assert result.error is None
        assert result.core_audit == completed.progress.audit
        assert result.paper_ack == (3, 1)
        assert await core_count(core) == count
        await pipeline.quiesce()

    with graph(tmp_path / "data") as (core, paper, _clock):
        asyncio.run(scenario(core, paper))


def test_actual_live_core_receipt_does_not_wait_for_held_metadata_recovery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario(core: WriterThread, paper: PaperRepository) -> None:
        pipeline = NativePaperEntryUsed(core, allocation=ALLOCATION)
        bound(pipeline, paper, monkeypatch)
        original = paper.entry_used_page
        entered, release = asyncio.Event(), asyncio.Event()

        async def held(*, after_sequence: int, limit: int, deadline_ns: int) -> EntryUsedSourcePage:
            entered.set()
            await release.wait()
            return await original(
                after_sequence=after_sequence, limit=limit, deadline_ns=deadline_ns
            )

        page = await original(after_sequence=0, limit=8, deadline_ns=H)
        row = next(row for row in page.rows if isinstance(row, EntryUsedSourceEntry))
        monkeypatch.setattr(paper, "entry_used_page", held)
        try:
            saved = await asyncio.wait_for(
                pipeline.receiver.retain(
                    intent=row.intent,
                    verdict=row.verdict,
                    approval=row.approval,
                    risk_record=row.risk_record,
                    dispatch=row.dispatch,
                    origin_json=row.origin_json,
                    deadline_ns=H,
                ),
                WAIT_S,
            )
            assert saved.risk_record_hash == row.risk_record.record_hash
            await asyncio.wait_for(entered.wait(), WAIT_S)
            coordinator = pipeline._coordinator
            assert coordinator is not None
            assert coordinator._task is not None
            physical = coordinator._task
            assert not physical.done()
            pipeline.request(deadline_ns=H)
            assert coordinator._task is physical
        finally:
            release.set()
            await asyncio.wait_for(pipeline.quiesce(), WAIT_S)

    with graph(tmp_path / "data") as (core, paper, _clock):
        asyncio.run(scenario(core, paper))


def test_observer_cancellation_cannot_release_same_metadata_task_or_borrowed_store(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario(core: WriterThread, paper: PaperRepository) -> None:
        pipeline = NativePaperEntryUsed(core, allocation=ALLOCATION)
        _native, coordinator = bound(pipeline, paper, monkeypatch)
        original = paper.entry_used_page
        entered, release = asyncio.Event(), asyncio.Event()

        async def held(*, after_sequence: int, limit: int, deadline_ns: int) -> EntryUsedSourcePage:
            entered.set()
            await release.wait()
            return await original(
                after_sequence=after_sequence, limit=limit, deadline_ns=deadline_ns
            )

        monkeypatch.setattr(paper, "entry_used_page", held)
        observer = asyncio.create_task(pipeline.recover(deadline_ns=H))
        await asyncio.wait_for(entered.wait(), WAIT_S)
        physical = coordinator._task
        assert physical is not None
        observer.cancel()
        with pytest.raises(asyncio.CancelledError):
            await observer
        retiring = asyncio.create_task(pipeline.quiesce())
        # Its first suspension is awaited through an actual barrier in the
        # retained task, not a sleep/spin or guessed scheduling delay.
        await core.run(lambda _writer: None)
        assert not physical.done()
        assert not retiring.done()
        assert not core.closed
        assert not paper.owner.closed
        retiring.cancel()
        with pytest.raises(asyncio.CancelledError):
            await retiring
        assert coordinator._task is physical
        assert not physical.done()
        # Re-observe the SAME owned job; observer cancellation did not create
        # another recovery or release its borrowed Writers.
        second = asyncio.create_task(pipeline.quiesce())
        release.set()
        await asyncio.wait_for(asyncio.shield(second), WAIT_S)
        assert physical.done()
        assert physical.result().cut is None

    with graph(tmp_path / "data") as (core, paper, _clock):
        asyncio.run(scenario(core, paper))


def test_source_failure_remains_visible_debt_and_cannot_renew_own_horizon(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario(core: WriterThread, paper: PaperRepository, clock: ManualClock) -> None:
        pipeline = NativePaperEntryUsed(core, allocation=ALLOCATION)
        native, coordinator = bound(pipeline, paper, monkeypatch)
        failure = RuntimeError("UNIT_ACTUAL_SOURCE_READ_FAILURE")
        calls = 0

        async def failed(**_kwargs: int) -> EntryUsedSourcePage:
            nonlocal calls
            calls += 1
            raise failure

        monkeypatch.setattr(paper, "entry_used_page", failed)
        result = await pipeline.recover(deadline_ns=H)
        assert result.error is failure
        assert calls == 1
        assert native.entry_used_replay_needed is not None
        assert native.entry_used_replay_needed.last_error is failure
        clock.advance_ns(H)
        assert await pipeline.recover(deadline_ns=H) is result
        assert calls == 1
        assert coordinator._task is not None
        assert coordinator._task.done()
        with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_EXPIRED"):
            pipeline.request(deadline_ns=H)
        await pipeline.quiesce()

    with graph(tmp_path / "data") as (core, paper, clock):
        asyncio.run(scenario(core, paper, clock))


def test_required_allocation_has_no_healthy_missing_or_oversize_source_fallback(
    tmp_path: Path,
) -> None:
    tmp_path.joinpath("data").mkdir()
    core = WriterThread(core_database_settings(tmp_path / "data"), ManualClock(CREATED_UTC_NS))
    try:
        with pytest.raises(EntryUsedUnavailableError, match="RESOURCE_ALLOCATION_UNAVAILABLE"):
            NativePaperEntryUsed(core, allocation=None)
        with pytest.raises(EntryUsedUnavailableError, match="SOURCE_ROW_ALLOCATION_REFUSED"):
            NativePaperEntryUsed(core, allocation=replace(ALLOCATION, max_page_rows=1001))
    finally:
        core.close()


def test_small_explicit_pages_keep_every_core_full_before_each_original_ack(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario(core: WriterThread, paper: PaperRepository) -> None:
        pipeline = NativePaperEntryUsed(core, allocation=replace(ALLOCATION, max_page_rows=1))
        native, _ = bound(pipeline, paper, monkeypatch)
        result = await pipeline.recover(deadline_ns=H)
        assert result.error is None
        assert isinstance(result.cut, EntryUsedNonemptyRecoveryCut)
        assert result.paper_ack == (3, 3)
        assert await core_count(core) == 4  # Three actual progress FULLs, one retained ENTRY.
        assert native.entry_used_replay_needed is not None
        assert not native.entry_used_replay_needed.full_replay_needed
        await pipeline.quiesce()

    with graph(tmp_path / "data") as (core, paper, _clock):
        asyncio.run(scenario(core, paper))


def test_expired_observer_does_not_cancel_pending_metadata_and_new_expired_job_never_starts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario(core: WriterThread, paper: PaperRepository, clock: ManualClock) -> None:
        pipeline = NativePaperEntryUsed(core, allocation=ALLOCATION)
        native, coordinator = bound(pipeline, paper, monkeypatch)
        original = paper.entry_used_page
        entered, release = asyncio.Event(), asyncio.Event()

        async def held(*, after_sequence: int, limit: int, deadline_ns: int) -> EntryUsedSourcePage:
            entered.set()
            await release.wait()
            return await original(
                after_sequence=after_sequence, limit=limit, deadline_ns=deadline_ns
            )

        monkeypatch.setattr(paper, "entry_used_page", held)
        pipeline.request(deadline_ns=H)
        await asyncio.wait_for(entered.wait(), WAIT_S)
        physical = coordinator._task
        assert physical is not None
        clock.advance_ns(H)
        try:
            with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_EXPIRED"):
                await pipeline.recover(deadline_ns=H)
            assert coordinator._task is physical
            assert not physical.done()
        finally:
            release.set()
            await asyncio.wait_for(pipeline.quiesce(), WAIT_S)
        assert physical.done()
        assert physical.result().error is not None
        assert native.entry_used_replay_needed is not None
        assert native.entry_used_replay_needed.full_replay_needed
        fresh = NativePaperEntryUsed(core, allocation=ALLOCATION)
        _native, fresh_coordinator = bound(fresh, paper, monkeypatch)
        with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_EXPIRED"):
            await fresh.recover(deadline_ns=H)
        assert fresh_coordinator._task is None
        assert await core_count(core) == 0
        await fresh.quiesce()

    with graph(tmp_path / "data") as (core, paper, clock):
        asyncio.run(scenario(core, paper, clock))
