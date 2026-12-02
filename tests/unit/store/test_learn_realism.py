"""Actual Core calibration custody; controlled observations are no LE1 or activation proof."""

from __future__ import annotations

import asyncio
import sqlite3
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.runtime.test_calibration_custody import owner
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos import learn_realism as realism_store
from trader.store.repos.base import RepositoryConflictError, RepositoryError, outbox_pending
from trader.store.repos.learn_realism import LearnRealismRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractFamily
from trader_domain.fill_calibration import (
    CalibBucket,
    CalibrationLabel,
    OrderKind,
    SizeShare,
    Tercile,
)
from trader_domain.learn_realism import (
    CalibrationBatch,
    CalibrationExclusion,
    CalibrationObservation,
    CalibrationReason,
    CalibrationSeries,
    CalibrationUpdate,
    MeanResidualBound,
    ReferenceKind,
    decode_calibration_batch,
    encode_calibration_batch,
)
from trader_domain.paper_results import PaperResultQuality
from trader_domain.risk_intent import IntentOrigin, RiskBook

if TYPE_CHECKING:
    from trader.store.connection import Params, Row, WriteResult
    from trader.store.repos.learn_realism import StoredRealismStep
    from trader_domain.clock import Clock

__all__ = ["owner"]
STEP_BYTES = 1024 * 1024
PAGE_BYTES = 1024 * 1024
BUCKET = CalibBucket(
    ContractFamily.CRYPTO_PERPETUAL,
    Tercile.HIGH,
    OrderKind.MAKER,
    SizeShare.UNDER_1_PCT,
    Tercile.LOW,
)


def horizon(current: WriterThread) -> int:
    return current.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def observation(source_ref: str) -> CalibrationObservation:
    return CalibrationObservation(
        source_ref,
        ReferenceKind.PRELIVE_BOOK_WALK,
        BUCKET,
        "original-cost-model-001",
        1_800_000_000_000,
        Decimal("9.00"),
        Decimal("5.0"),
        IntentOrigin.AI,
        RiskBook.PAPER,
        PaperResultQuality.COMPLETE,
        hypothetical=False,
    )


def update(*sources: CalibrationObservation) -> CalibrationUpdate:
    first = sources[0]
    series = CalibrationSeries(
        first.reference_kind,
        first.bucket,
        first.cost_model_version,
        sources,
        tuple(row.residual_bps for row in sources),
    )
    return CalibrationUpdate(
        series, None, None, CalibrationLabel.UNCALIBRATED, CalibrationReason.BOUND_UNAVAILABLE
    )


def batch(batch_ref: str, *sources: CalibrationObservation) -> CalibrationBatch:
    return CalibrationBatch(batch_ref, sources, (update(*sources),) if sources else (), ())


def repository(current: WriterThread) -> LearnRealismRepository:
    return LearnRealismRepository(current, max_step_bytes=STEP_BYTES)


def commit(
    repo: LearnRealismRepository, original: CalibrationBatch, *, deadline_ns: int | None = None
) -> StoredRealismStep:
    return asyncio.run(
        repo.exec_step(
            original, deadline_ns=horizon(repo.owner) if deadline_ns is None else deadline_ns
        )
    )


def counts(current: WriterThread) -> tuple[int, ...]:
    def read(writer: WriterConnection) -> tuple[int, ...]:
        result = []
        for statement in (
            "SELECT COUNT(*) FROM exec_step",
            "SELECT COUNT(*) FROM learn_obs",
            "SELECT COUNT(*) FROM learn_realism",
            "SELECT COUNT(*) FROM audit_log",
            "SELECT COUNT(*) FROM event_outbox",
            "SELECT COUNT(*) FROM config",
            "SELECT COUNT(*) FROM learn_adapt_event",
        ):
            value = writer.query(statement)[0][0]
            assert type(value) is int
            result.append(value)
        return tuple(result)

    return current.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_step_sources_updates_exclusions_and_specific_receipt_share_actual_full(
    owner: WriterThread,
) -> None:
    repo = repository(owner)
    good, manual = (
        observation("first-original"),
        replace(observation("manual-original"), origin=IntentOrigin.MANUAL),
    )
    supplied = CalibrationBatch(
        "batch-original",
        (good, manual),
        (update(good),),
        (CalibrationExclusion(manual.source_ref, CalibrationReason.MANUAL),),
    )
    stored = commit(repo, supplied)
    raw = encode_calibration_batch(supplied, max_bytes=STEP_BYTES)
    assert stored.batch_ref == supplied.batch_ref
    assert stored.batch_json == raw
    assert stored.batch_sha256 == sha256(raw).hexdigest()
    assert decode_calibration_batch(stored.batch_json, max_bytes=STEP_BYTES) == supplied
    assert counts(owner)[:3] == (1, 2, 1)
    assert counts(owner)[-2:] == (0, 0)
    assert asyncio.run(repo.step(supplied.batch_ref, deadline_ns=horizon(owner))) == stored

    def original(writer: WriterConnection) -> None:
        assert writer.query("PRAGMA synchronous") == [(2,)]
        assert writer.query("SELECT audit_seq FROM exec_step") == [(stored.audit_sequence,)]
        assert writer.query("SELECT audit_seq FROM learn_obs ORDER BY ordinal") == [
            (stored.audit_sequence,),
            (stored.audit_sequence,),
        ]
        assert writer.query("SELECT audit_seq FROM learn_realism") == [(stored.audit_sequence,)]
        assert writer.query("SELECT kind,audit_seq FROM event_outbox") == [
            ("LEARN_REALISM_STEP", stored.audit_sequence)
        ]
        assert writer.query(
            "SELECT row_hash,ts_utc_ns FROM audit_log WHERE seq=?", (stored.audit_sequence,)
        ) == [(stored.audit_record_hash, stored.recorded_ns)]
        payload = AuditLog(writer, owner.clock).payload(stored.audit_sequence)
        assert canonical_bytes(payload["batch"]) == raw
        assert payload["retained_observation_ordinals"] == [0, 1]
        document = loads_strict(raw)
        assert isinstance(document, dict)
        assert writer.query("SELECT update_json FROM learn_realism") == [
            (canonical_bytes(document["updates"][0]).decode("ascii"),)
        ]

    owner.call(original, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_exact_bound_decimal_none_reference_kind_version_and_residual_order_survive_reopen(
    owner: WriterThread,
) -> None:
    repo = repository(owner)
    prelive = replace(
        observation("prelive-original"),
        reference_cost_bps=Decimal("1E+30"),
        model_cost_bps=Decimal("1E-30"),
    )
    live = replace(
        observation("live-original"),
        reference_kind=ReferenceKind.LIVE_TWIN,
        book=RiskBook.LIVE,
        cost_model_version="different-original-cost-version",
    )
    original_bound = MeanResidualBound(
        "original-le1-bound-reference",
        Decimal("1.123456789012345678901234567890123456789012345678901234567890"),
    )
    first_update = replace(
        update(prelive),
        bound=original_bound,
        haircut_bps=original_bound.upper_bps,
        label=CalibrationLabel.CALIBRATED_PRELIVE,
        reason=CalibrationReason.CALIBRATED,
    )
    supplied = CalibrationBatch(
        "original-two-reference-groups", (prelive, live), (first_update, update(live)), ()
    )
    stored = commit(repo, supplied)
    settings, clock = owner.settings, owner.clock
    owner.close()
    reopened = WriterThread(settings, clock)
    try:
        restored = asyncio.run(
            repository(reopened).step(supplied.batch_ref, deadline_ns=horizon(reopened))
        )
        assert restored == stored
        assert restored is not None
        decoded = decode_calibration_batch(restored.batch_json, max_bytes=STEP_BYTES)
        assert decoded.updates[0].bound is not None
        assert decoded.updates[0].bound.ref == original_bound.ref
        assert decoded.updates[0].bound.upper_bps.as_tuple() == original_bound.upper_bps.as_tuple()
        assert decoded.updates[1].bound is None
        assert decoded.updates[1].haircut_bps is None
        assert tuple(item.series.reference_kind for item in decoded.updates) == (
            ReferenceKind.PRELIVE_BOOK_WALK,
            ReferenceKind.LIVE_TWIN,
        )
        assert tuple(item.series.cost_model_version for item in decoded.updates) == (
            prelive.cost_model_version,
            live.cost_model_version,
        )
        assert tuple(value.as_tuple() for value in decoded.updates[0].series.residuals_bps) == (
            prelive.residual_bps.as_tuple(),
        )
        assert decoded.observations[0].reference_cost_bps.as_tuple() == (
            prelive.reference_cost_bps.as_tuple()
        )
    finally:
        reopened.close()


def test_empty_batch_reference_is_refused_before_any_store_effect(owner: WriterThread) -> None:
    repo = repository(owner)
    before = counts(owner)
    with pytest.raises(RepositoryError, match="REALISM_ORIGINAL_REFERENCE_REQUIRED"):
        commit(repo, batch("", observation("original")))
    assert counts(owner) == before


def test_exact_duplicates_in_the_original_input_are_retained_once_without_changing_batch(
    owner: WriterThread,
) -> None:
    repo, original = repository(owner), observation("original")
    supplied = CalibrationBatch("raw-duplicates", (original, original), (update(original),), ())
    stored = commit(repo, supplied)
    assert decode_calibration_batch(stored.batch_json, max_bytes=STEP_BYTES) == supplied
    assert counts(owner)[:3] == (1, 1, 1)
    assert owner.call(lambda writer: writer.query("SELECT source_ref,ordinal FROM learn_obs")) == [
        (original.source_ref, 0)
    ]


def test_a_series_cannot_count_the_same_original_source_twice(owner: WriterThread) -> None:
    repo, original = repository(owner), observation("original")
    supplied = CalibrationBatch("duplicate-series", (original,), (update(original, original),), ())
    before = counts(owner)
    with pytest.raises(RepositoryError, match="REALISM_SERIES_ORIGINAL_SOURCE_REPEATED"):
        commit(repo, supplied)
    assert counts(owner) == before


def test_update_series_borrows_same_original_observation_across_steps(owner: WriterThread) -> None:
    repo = repository(owner)
    first, second = observation("first-original"), observation("second-original")
    initial = commit(repo, batch("step-1", first))
    following = CalibrationBatch("step-2", (second, first), (update(first, second),), ())
    retained = commit(repo, following)
    assert counts(owner)[:3] == (2, 2, 2)
    assert owner.call(
        lambda writer: writer.query(
            "SELECT source_ref,step_sequence,ordinal FROM learn_obs ORDER BY step_sequence,ordinal"
        )
    ) == [(first.source_ref, initial.sequence, 0), (second.source_ref, retained.sequence, 0)]
    assert decode_calibration_batch(retained.batch_json, max_bytes=STEP_BYTES) == following


@pytest.mark.parametrize("changed", ["value", "scale", "kind", "version", "quality"])
def test_cross_step_source_identity_preserves_original_decimal_representation_and_facts(
    owner: WriterThread, changed: str
) -> None:
    repo, original = repository(owner), observation("same-original")
    stored = commit(repo, batch("first-step", original))
    if changed == "value":
        other = replace(original, reference_cost_bps=Decimal("9.01"))
    elif changed == "scale":
        other = replace(original, reference_cost_bps=Decimal("9.000"))
    elif changed == "kind":
        other = replace(original, reference_kind=ReferenceKind.LIVE_TWIN)
    elif changed == "version":
        other = replace(original, cost_model_version="different-version")
    else:
        other = replace(original, quality=PaperResultQuality.UNKNOWN)
    before = counts(owner)
    with pytest.raises(RepositoryConflictError, match="ORIGINAL_SOURCE_CHANGED"):
        commit(repo, CalibrationBatch("second-step", (other,), (), ()))
    assert counts(owner) == before
    assert asyncio.run(repo.step("first-step", deadline_ns=horizon(owner))) == stored


def test_exact_batch_replay_after_unrelated_commit_and_expiry_returns_original_receipt(
    owner: WriterThread,
) -> None:
    repo, supplied = repository(owner), batch("first-step", observation("original"))
    original_deadline = horizon(owner)
    stored = commit(repo, supplied, deadline_ns=original_deadline)
    unrelated = owner.call(
        lambda writer: AuditLog(writer, owner.clock).append(
            "UNRELATED_REALISM_TEST", {}, AuditContext("SYSTEM", "unit.unrelated")
        )
    )
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    clock.advance_ns(original_deadline - clock.monotonic_ns())
    before = counts(owner)
    assert commit(repo, supplied, deadline_ns=original_deadline) == stored
    assert counts(owner) == before
    assert stored.audit_sequence < unrelated.sequence
    with pytest.raises(TimeoutError, match="REALISM_ORIGINAL_DEADLINE_EXPIRED"):
        commit(repo, batch("new-step", observation("new-original")), deadline_ns=original_deadline)
    assert counts(owner) == before


def test_same_batch_reference_cannot_replace_its_original_update_or_bound(
    owner: WriterThread,
) -> None:
    repo, supplied = repository(owner), batch("same-step", observation("original"))
    stored = commit(repo, supplied)
    changed = replace(
        supplied,
        updates=(
            replace(
                supplied.updates[0],
                bound=MeanResidualBound("actual-other-bound-ref", Decimal("1.000")),
            ),
        ),
    )
    before = counts(owner)
    with pytest.raises(RepositoryConflictError, match="REALISM_BATCH_CONTENT_CONFLICT"):
        commit(repo, changed)
    assert counts(owner) == before
    assert commit(repo, supplied) == stored


@pytest.mark.parametrize("missing", ["series", "exclusion"])
def test_no_observation_is_created_from_an_update_or_exclusion_reference(
    owner: WriterThread, missing: str
) -> None:
    repo, absent = repository(owner), observation("not-an-original-observation")
    supplied = CalibrationBatch(
        "missing-original",
        (),
        (update(absent),) if missing == "series" else (),
        (CalibrationExclusion(absent.source_ref, CalibrationReason.UNKNOWN),)
        if missing == "exclusion"
        else (),
    )
    before = counts(owner)
    with pytest.raises(RepositoryError, match="ORIGINAL_SOURCE_MISSING"):
        commit(repo, supplied)
    assert counts(owner) == before


def test_series_cannot_relabel_or_change_the_persisted_original_observation(
    owner: WriterThread,
) -> None:
    repo, original = repository(owner), observation("original")
    commit(repo, batch("first-step", original))
    before = counts(owner)
    changed = replace(original, reference_cost_bps=Decimal("10.00"))
    with pytest.raises(RepositoryConflictError, match="SERIES_ORIGINAL_SOURCE_CHANGED"):
        commit(repo, CalibrationBatch("changed-series", (), (update(changed),), ()))
    assert counts(owner) == before


@pytest.mark.parametrize(
    "excluded", ["manual", "hypothetical", "unknown", "incomplete", "wrong-book", "wrong-live"]
)
def test_excluded_originals_remain_raw_but_cannot_enter_new_or_rehydrated_series(
    owner: WriterThread, excluded: str
) -> None:
    repo, original = repository(owner), observation("excluded-original")
    if excluded == "manual":
        original = replace(original, origin=IntentOrigin.MANUAL)
        reason = CalibrationReason.MANUAL
    elif excluded == "hypothetical":
        original = replace(original, hypothetical=True)
        reason = CalibrationReason.HYPOTHETICAL
    elif excluded == "unknown":
        original = replace(original, quality=PaperResultQuality.UNKNOWN)
        reason = CalibrationReason.UNKNOWN
    elif excluded == "incomplete":
        original = replace(original, quality=PaperResultQuality.INCOMPLETE)
        reason = CalibrationReason.INCOMPLETE
    elif excluded == "wrong-book":
        original = replace(original, book=RiskBook.SIMULATION)
        reason = CalibrationReason.WRONG_BOOK
    else:
        original = replace(original, reference_kind=ReferenceKind.LIVE_TWIN)
        reason = CalibrationReason.WRONG_BOOK
    before = counts(owner)
    with pytest.raises(RepositoryError, match="REALISM_SERIES_INELIGIBLE_SOURCE"):
        commit(repo, batch("invalid-new-series", original))
    assert counts(owner) == before

    raw = CalibrationBatch(
        "raw-excluded-original",
        (original,),
        (),
        (CalibrationExclusion(original.source_ref, reason),),
    )
    stored = commit(repo, raw)
    assert decode_calibration_batch(stored.batch_json, max_bytes=STEP_BYTES) == raw
    assert counts(owner)[:3] == (1, 1, 0)
    page = asyncio.run(
        repo.observations_page(limit=1, max_total_bytes=PAGE_BYTES, deadline_ns=horizon(owner))
    )
    assert tuple(row.observation for row in page.rows) == (original,)
    before = counts(owner)
    with pytest.raises(RepositoryError, match="REALISM_SERIES_INELIGIBLE_SOURCE"):
        commit(repo, CalibrationBatch("invalid-retained-series", (), (update(original),), ()))
    assert counts(owner) == before
    assert commit(repo, raw) == stored


def test_sqlite_update_failure_leaves_no_half_step_sources_audit_or_outbox(
    owner: WriterThread,
) -> None:
    repo, supplied = repository(owner), batch("failed-step", observation("original"))
    owner.call(
        lambda writer: writer.execute(
            "CREATE TRIGGER unit_realism_abort BEFORE INSERT ON learn_realism BEGIN "
            "SELECT RAISE(ABORT,'original realism update failure'); END;"
        )
    )
    before = counts(owner)
    with pytest.raises(sqlite3.IntegrityError, match="original realism update failure"):
        commit(repo, supplied)
    assert counts(owner) == before
    assert asyncio.run(repo.step(supplied.batch_ref, deadline_ns=horizon(owner))) is None
    owner.call(lambda writer: writer.execute("DROP TRIGGER unit_realism_abort"))
    assert commit(repo, supplied).sequence == 1


@pytest.mark.parametrize("sql_failure", [False, True])
def test_cancellation_settles_same_full_and_preserves_original_error_or_receipt(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, sql_failure: bool
) -> None:
    repo, supplied = repository(owner), batch("cancelled-step", observation("original"))
    entered, release = Event(), Event()
    original_execute = WriterConnection.execute
    if sql_failure:
        owner.call(
            lambda writer: writer.execute(
                "CREATE TRIGGER unit_realism_cancel_abort BEFORE INSERT ON learn_realism BEGIN "
                "SELECT RAISE(ABORT,'cancelled original realism failure'); END;"
            )
        )

    def hold_original_update(
        writer: WriterConnection, sql: str, params: Params = ()
    ) -> WriteResult:
        if sql.startswith("INSERT INTO learn_realism("):
            entered.set()
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        return original_execute(writer, sql, params)

    monkeypatch.setattr(WriterConnection, "execute", hold_original_update)
    before = counts(owner)
    original_deadline = horizon(owner)

    async def run() -> None:
        task = asyncio.create_task(repo.exec_step(supplied, deadline_ns=original_deadline))
        try:
            assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            task.cancel()
        finally:
            release.set()
        if sql_failure:
            with pytest.raises(BaseExceptionGroup) as caught:
                await task
            assert any(
                isinstance(error, asyncio.CancelledError) for error in caught.value.exceptions
            )
            assert any(
                isinstance(error, sqlite3.IntegrityError) for error in caught.value.exceptions
            )
        else:
            with pytest.raises(asyncio.CancelledError):
                await task

    asyncio.run(run())
    if sql_failure:
        assert counts(owner) == before
        owner.call(lambda writer: writer.execute("DROP TRIGGER unit_realism_cancel_abort"))
    else:
        assert counts(owner)[:3] == (1, 1, 1)
    receipt = commit(repo, supplied, deadline_ns=original_deadline)
    assert receipt.sequence == 1
    assert counts(owner)[:3] == (1, 1, 1)


def test_original_deadline_expires_inside_the_physical_source_read_without_new_horizon(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, original = repository(owner), observation("first-original")
    first = commit(repo, batch("first-step", original))
    following = observation("second-original")
    supplied = CalibrationBatch("second-step", (following,), (update(original, following),), ())
    clock, original_query = owner.clock, WriterConnection.query
    assert isinstance(clock, ManualClock)
    original_deadline, entered = horizon(owner), []

    def reaches_original_horizon(
        writer: WriterConnection, sql: str, params: Params = ()
    ) -> list[Row]:
        if sql.startswith("SELECT step_sequence,ordinal,length") and params == (
            original.source_ref,
        ):
            entered.append(sql)
            clock.advance_ns(original_deadline - clock.monotonic_ns())
        return original_query(writer, sql, params)

    before = counts(owner)
    monkeypatch.setattr(WriterConnection, "query", reaches_original_horizon)
    with pytest.raises(TimeoutError, match="REALISM_ORIGINAL_DEADLINE_EXPIRED"):
        commit(repo, supplied, deadline_ns=original_deadline)
    assert entered
    assert clock.monotonic_ns() == original_deadline
    assert counts(owner) == before
    assert commit(repo, batch("first-step", original), deadline_ns=original_deadline) == first


def test_successful_pending_sql_cannot_commit_after_the_original_deadline(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, supplied = repository(owner), batch("late-after-sql", observation("original"))
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    original_deadline = horizon(owner)
    append = outbox_pending
    entered = []

    def expires_after_sql(
        writer: WriterConnection,
        actual_clock: Clock,
        context: AuditContext,
        kind: str,
        payload: object,
        audit_sequence: int,
    ) -> str:
        result = append(writer, actual_clock, context, kind, payload, audit_sequence)
        assert writer.query("SELECT COUNT(*) FROM exec_step") == [(1,)]
        assert writer.query("SELECT COUNT(*) FROM learn_obs") == [(1,)]
        assert writer.query("SELECT COUNT(*) FROM learn_realism") == [(1,)]
        entered.append(result)
        clock.advance_ns(original_deadline - clock.monotonic_ns())
        return result

    before = counts(owner)
    monkeypatch.setattr(realism_store, "outbox_pending", expires_after_sql)
    with pytest.raises(TimeoutError, match="REALISM_ORIGINAL_DEADLINE_EXPIRED"):
        commit(repo, supplied, deadline_ns=original_deadline)
    assert entered
    assert counts(owner) == before
    assert clock.monotonic_ns() == original_deadline


def test_physical_cursor_and_fixed_cut_survive_raw_clock_backstep_new_steps_and_reopen(
    owner: WriterThread,
) -> None:
    repo = repository(owner)
    first = observation("z-first")
    second = replace(observation("a-second"), exchange_ms=first.exchange_ms - 100)
    first_receipt = commit(repo, batch("z-batch", first))
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    clock.step_utc_ns(-1)
    second_receipt = commit(repo, batch("a-batch", second))
    assert second_receipt.recorded_ns == first_receipt.recorded_ns - 1
    initial = asyncio.run(
        repo.observations_page(limit=1, max_total_bytes=PAGE_BYTES, deadline_ns=horizon(owner))
    )
    assert initial.cut_sequence == second_receipt.sequence
    assert tuple(row.observation for row in initial.rows) == (first,)
    assert initial.has_more
    commit(repo, batch("newer-batch", observation("0-newer")))
    resumed = asyncio.run(
        repo.observations_page(
            through_sequence=initial.cut_sequence,
            after_sequence=initial.next_sequence,
            after_ordinal=initial.next_ordinal,
            limit=10,
            max_total_bytes=PAGE_BYTES,
            deadline_ns=horizon(owner),
        )
    )
    assert tuple(row.observation for row in resumed.rows) == (second,)
    assert not resumed.has_more
    settings = owner.settings
    owner.close()
    reopened = WriterThread(settings, clock)
    try:
        restored = repository(reopened)
        assert asyncio.run(restored.step("z-batch", deadline_ns=horizon(reopened))) == first_receipt
        page = asyncio.run(
            restored.observations_page(
                through_sequence=initial.cut_sequence,
                limit=10,
                max_total_bytes=PAGE_BYTES,
                deadline_ns=horizon(reopened),
            )
        )
        assert tuple(row.observation for row in page.rows) == (first, second)
        assert tuple(row.audit_record_hash for row in page.rows) == (
            first_receipt.audit_record_hash,
            second_receipt.audit_record_hash,
        )
    finally:
        reopened.close()


def test_page_byte_limit_is_explicit_and_never_truncates_or_skips_the_original_row(
    owner: WriterThread,
) -> None:
    repo, supplied = repository(owner), batch("original-step", observation("original"))
    commit(repo, supplied)
    (size,) = owner.call(
        lambda writer: writer.query("SELECT length(CAST(observation_json AS BLOB)) FROM learn_obs")
    )
    assert type(size[0]) is int
    limited = asyncio.run(
        repo.observations_page(limit=1, max_total_bytes=size[0] - 1, deadline_ns=horizon(owner))
    )
    assert limited.rows == ()
    assert (limited.next_sequence, limited.next_ordinal) == (0, -1)
    assert limited.has_more
    assert limited.limitation == "MAX_TOTAL_BYTES"
    exact = asyncio.run(
        repo.observations_page(
            through_sequence=limited.cut_sequence,
            limit=1,
            max_total_bytes=size[0],
            deadline_ns=horizon(owner),
        )
    )
    assert exact.byte_count == size[0]
    assert tuple(row.observation for row in exact.rows) == supplied.observations
    assert exact.limitation is None
    assert not exact.has_more


def test_empty_store_is_an_empty_captured_prefix_not_upstream_completeness(
    owner: WriterThread,
) -> None:
    repo = repository(owner)
    assert asyncio.run(repo.step("not-stored", deadline_ns=horizon(owner))) is None
    page = asyncio.run(
        repo.observations_page(limit=1, max_total_bytes=PAGE_BYTES, deadline_ns=horizon(owner))
    )
    assert page.cut_sequence == 0
    assert page.rows == ()
    assert not page.has_more
    assert page.limitation is None
