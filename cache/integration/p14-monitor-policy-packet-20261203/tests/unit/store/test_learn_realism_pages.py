"""Actual Core pages retain original calibration DATA; no LE1 or activation claim."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.store.test_learn_realism import (
    PAGE_BYTES,
    STEP_BYTES,
    batch,
    commit,
    counts,
    horizon,
    observation,
    owner,
    repository,
    update,
)
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.base import RepositoryError
from trader.store.repos.events import MAX_EVENT_BATCH
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.fill_calibration import CalibrationLabel
from trader_domain.learn_realism import (
    CalibrationBatch,
    CalibrationReason,
    MeanResidualBound,
    decode_calibration_batch,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Any

    from trader.store.connection import Params, Row
    from trader.store.repos.learn_realism import LearnRealismRepository, RealismStepPage

__all__ = ["owner"]

D = Decimal
PHYSICAL_READ = (
    "WITH RECURSIVE original_step_read(n) AS "
    "(VALUES(1) UNION ALL SELECT n+1 FROM original_step_read WHERE n<1000000) "
    "SELECT sum(n) FROM original_step_read"
)
METADATA_PREFIX = "SELECT sequence,length(CAST(batch_json AS BLOB)) FROM exec_step "


def page(
    repo: LearnRealismRepository,
    *,
    cut: int | None = None,
    after: int = 0,
    limit: int = 10,
    max_bytes: int = PAGE_BYTES,
) -> RealismStepPage:
    return asyncio.run(
        repo.steps_page(
            through_sequence=cut,
            after_sequence=after,
            limit=limit,
            max_total_bytes=max_bytes,
            deadline_ns=horizon(repo.owner),
        )
    )


def test_fixed_exec_step_cut_survives_unrelated_audits_raw_utc_backstep_and_new_steps(
    owner: WriterThread,
) -> None:
    repo = repository(owner)
    first = commit(repo, batch("z-first-batch", observation("z-first-source")))
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    clock.step_utc_ns(-1)
    second = commit(repo, batch("a-second-batch", observation("a-second-source")))
    assert second.recorded_ns < first.recorded_ns
    initial = page(repo, limit=1)
    assert initial.cut_sequence == second.sequence
    assert initial.rows == (first,)
    assert initial.next_sequence == first.sequence
    assert initial.has_more
    assert initial.limitation is None
    assert initial.byte_count == len(first.batch_json)
    owner.call(
        lambda writer: AuditLog(writer, clock).append(
            "CONTROLLED_UNRELATED_REALISM_AUDIT",
            {"component": "unit-page"},
            AuditContext("SYSTEM", "unit.realism-page"),
        )
    )
    third = commit(repo, batch("0-later-batch", observation("0-later-source")))
    before = counts(owner)
    resumed = page(repo, cut=initial.cut_sequence, after=initial.next_sequence, limit=1)
    assert resumed.cut_sequence == initial.cut_sequence
    assert resumed.rows == (second,)
    assert resumed.next_sequence == second.sequence
    assert not resumed.has_more
    assert resumed.byte_count == len(second.batch_json)
    assert page(repo).rows == (first, second, third)
    assert counts(owner) == before
    assert initial.cut_sequence < owner.call(lambda writer: AuditLog(writer, clock).head().sequence)


def test_original_bound_update_sources_and_empty_step_bytes_keep_specific_audit_on_reopen(
    owner: WriterThread,
) -> None:
    repo = repository(owner)
    source = observation("original-exact-bound-source")
    original_bound = MeanResidualBound(
        "controlled-original-bound-data",
        D("1.123456789012345678901234567890123456789012345678901234567890"),
    )
    original_update = replace(
        update(source),
        bound=original_bound,
        haircut_bps=original_bound.upper_bps,
        label=CalibrationLabel.CALIBRATED_PRELIVE,
        reason=CalibrationReason.CALIBRATED,
    )
    supplied = CalibrationBatch("original-exact-step", (source,), (original_update,), ())
    first = commit(repo, supplied)
    empty = commit(repo, batch("original-no-observation-step"))
    captured = page(repo, limit=2)
    assert captured.rows == (first, empty)
    assert captured.cut_sequence == empty.sequence
    assert not captured.has_more
    assert captured.byte_count == len(first.batch_json) + len(empty.batch_json)
    assert decode_calibration_batch(first.batch_json, max_bytes=STEP_BYTES) == supplied
    decoded = decode_calibration_batch(captured.rows[0].batch_json, max_bytes=STEP_BYTES)
    assert decoded.updates[0].bound is not None
    assert decoded.updates[0].bound.upper_bps.as_tuple() == original_bound.upper_bps.as_tuple()
    assert decoded.observations == (source,)
    assert decode_calibration_batch(empty.batch_json, max_bytes=STEP_BYTES).observations == ()

    def specific_receipts(writer: WriterConnection) -> None:
        for stored in captured.rows:
            assert writer.query(
                "SELECT row_hash,ts_utc_ns FROM audit_log WHERE seq=?", (stored.audit_sequence,)
            ) == [(stored.audit_record_hash, stored.recorded_ns)]

    owner.call(specific_receipts)
    settings, clock = owner.settings, owner.clock
    owner.close()
    reopened = WriterThread(settings, clock)
    try:
        assert page(repository(reopened), cut=captured.cut_sequence, limit=2) == captured
    finally:
        reopened.close()


def test_oversized_first_row_keeps_cursor_and_reads_no_reference_or_original_batch(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = repository(owner)
    stored = commit(
        repo, batch("original-large-reference-" + "x" * 10_000, observation("original"))
    )
    byte_limit = len(stored.batch_json) - 1
    original_query = WriterConnection.query
    references: list[str] = []

    def inspect(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        if "FROM exec_step" in sql and "batch_ref" in sql:
            references.append(sql)
        return original_query(writer, sql, params)

    before = counts(owner)
    with monkeypatch.context() as patch:
        patch.setattr(WriterConnection, "query", inspect)
        limited = page(repo, limit=1, max_bytes=byte_limit)
    assert limited.cut_sequence == stored.sequence
    assert limited.rows == ()
    assert limited.next_sequence == 0
    assert limited.has_more
    assert limited.byte_count == 0
    assert limited.limitation == "MAX_TOTAL_BYTES"
    assert references == []
    exact = page(
        repo,
        cut=limited.cut_sequence,
        after=limited.next_sequence,
        limit=1,
        max_bytes=len(stored.batch_json),
    )
    assert exact.rows == (stored,)
    assert exact.next_sequence == stored.sequence
    assert exact.byte_count == len(stored.batch_json)
    assert exact.limitation is None
    assert not exact.has_more
    assert counts(owner) == before


def test_total_byte_stop_preserves_first_unread_step_for_continuation_including_empty_step(
    owner: WriterThread,
) -> None:
    repo = repository(owner)
    first = commit(repo, batch("first-step", observation("first-source")))
    second = commit(repo, batch("second-step-" + "x" * 2000, observation("second-source")))
    empty = commit(repo, batch("third-step-no-observations"))
    assert len(second.batch_json) > len(first.batch_json)
    limited = page(repo, limit=3, max_bytes=len(first.batch_json))
    assert limited.cut_sequence == empty.sequence
    assert limited.rows == (first,)
    assert limited.next_sequence == first.sequence
    assert limited.has_more
    assert limited.limitation == "MAX_TOTAL_BYTES"
    assert limited.byte_count == len(first.batch_json)
    continued = page(
        repo,
        cut=limited.cut_sequence,
        after=limited.next_sequence,
        limit=2,
        max_bytes=len(second.batch_json) + len(empty.batch_json),
    )
    assert continued.rows == (second, empty)
    assert continued.next_sequence == empty.sequence
    assert not continued.has_more
    assert continued.limitation is None
    assert continued.byte_count == len(second.batch_json) + len(empty.batch_json)
    assert (*limited.rows, *continued.rows) == (first, second, empty)


@pytest.mark.parametrize(
    "invalid",
    [
        {"limit": 0},
        {"limit": True},
        {"limit": MAX_EVENT_BATCH + 1},
        {"max_total_bytes": 0},
        {"max_total_bytes": True},
        {"after_sequence": -1},
        {"after_sequence": True},
        {"through_sequence": -1},
        {"through_sequence": True},
    ],
)
def test_explicit_page_bounds_refuse_before_any_store_query(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, invalid: dict[str, Any]
) -> None:
    repo = repository(owner)
    before = counts(owner)
    arguments: dict[str, Any] = {
        "limit": 1,
        "max_total_bytes": PAGE_BYTES,
        "deadline_ns": horizon(owner),
    }
    arguments.update(invalid)
    original_query = WriterConnection.query
    queries: list[str] = []

    def inspect(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        queries.append(sql)
        return original_query(writer, sql, params)

    with monkeypatch.context() as patch:
        patch.setattr(WriterConnection, "query", inspect)
        with pytest.raises(RepositoryError, match="REALISM_ORIGINAL_PAGE_BOUNDS_REQUIRED"):
            asyncio.run(repo.steps_page(**arguments))
        assert queries == []
    assert counts(owner) == before


def test_empty_physical_prefix_and_unobserved_cut_do_not_invent_source_history(
    owner: WriterThread,
) -> None:
    repo = repository(owner)
    empty = page(repo, limit=1)
    assert empty.cut_sequence == 0
    assert empty.rows == ()
    assert empty.next_sequence == 0
    assert not empty.has_more
    assert empty.byte_count == 0
    assert empty.limitation is None
    assert page(repo, cut=0, limit=1) == empty
    stored = commit(repo, batch("first-observed-step"))
    for cut, after in ((stored.sequence + 1, 0), (stored.sequence, stored.sequence + 1)):
        with pytest.raises(RepositoryError, match="REALISM_UNOBSERVED_PHYSICAL_CUT"):
            page(repo, cut=cut, after=after)
    finished = page(repo, cut=stored.sequence, after=stored.sequence)
    assert finished.rows == ()
    assert finished.next_sequence == stored.sequence
    assert not finished.has_more


@dataclass(slots=True)
class PhysicalRead:
    active: bool = False
    checks: int = 0
    completed: bool = False


def test_original_deadline_interrupts_actual_sqlite_vm_and_restores_the_native_lease(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = repository(owner)
    commit(repo, batch("deadline-original-step", observation("deadline-original-source")))
    before = counts(owner)
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    deadline_ns = horizon(owner)
    actual_clock, original_query = clock.monotonic_ns, WriterConnection.query
    measured = PhysicalRead()

    def clock_at_progress() -> int:
        if measured.active:
            measured.checks += 1
            if measured.checks == 2:
                clock.advance_ns(deadline_ns - actual_clock())
        return actual_clock()

    def physical_query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        if sql.startswith(METADATA_PREFIX):
            measured.active = True
            try:
                original_query(writer, PHYSICAL_READ)
                measured.completed = True
            finally:
                measured.active = False
        return original_query(writer, sql, params)

    with monkeypatch.context() as patch:
        patch.setattr(clock, "monotonic_ns", clock_at_progress)
        patch.setattr(WriterConnection, "query", physical_query)
        with pytest.raises(TimeoutError, match="REALISM_ORIGINAL_DEADLINE_EXPIRED"):
            asyncio.run(
                repo.steps_page(limit=1, max_total_bytes=PAGE_BYTES, deadline_ns=deadline_ns)
            )
    assert measured.checks == 2
    assert not measured.completed
    assert clock.monotonic_ns() == deadline_ns
    assert owner.call(lambda writer: writer.query("SELECT 1")) == [(1,)]
    assert counts(owner) == before


def test_same_writer_parent_lease_and_callback_are_preserved_during_async_page_read(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = repository(owner)
    stored = commit(repo, batch("parent-original-step", observation("parent-original-source")))
    deadline_ns = horizon(owner)
    original_run = owner.run
    observed_checks: list[int] = []
    original_leases: list[bool] = []

    def parent_check() -> None:
        observed_checks.append(owner.clock.monotonic_ns())
        if owner.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("original realism parent deadline ended")

    async def parent_run[T](operation: Callable[[WriterConnection], T]) -> T:
        def read_with_parent(writer: WriterConnection) -> T:
            with writer.transaction(), writer.read_budget(parent_check):
                lease = writer._active_read_budget()
                try:
                    return operation(writer)
                finally:
                    original_leases.append(writer._active_read_budget() is lease)

        return await original_run(read_with_parent)

    with monkeypatch.context() as patch:
        patch.setattr(owner, "run", parent_run)
        result = asyncio.run(
            repo.steps_page(limit=1, max_total_bytes=PAGE_BYTES, deadline_ns=deadline_ns)
        )
    assert result.rows == (stored,)
    assert observed_checks
    assert original_leases == [True]
    assert owner.call(lambda writer: writer.query("SELECT 1")) == [(1,)]
