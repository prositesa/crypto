"""Actual FillCalibrator -> Core FULL custody; controlled DATA grants no LE1/L8 proof."""

from __future__ import annotations

import asyncio
import sqlite3
from contextlib import contextmanager
from dataclasses import replace
from decimal import Decimal
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.adapters.paper.calibration import FillCalibrator
from trader.learn.adapt.calibration import OriginalCalibrationSink
from trader.store import core_database_settings
from trader.store.connection import WriterConnection
from trader.store.repos.learn_realism import LearnRealismRepository
from trader.store.writer_thread import WriterThread
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractFamily
from trader_domain.fill_calibration import (
    CalibBucket,
    CalibHaircutThresholds,
    CalibrationLabel,
    OrderKind,
    SizeShare,
    Tercile,
)
from trader_domain.learn_realism import (
    CalibrationBatch,
    CalibrationObservation,
    CalibrationReason,
    CalibrationSeries,
    CalibrationUpdate,
    MeanResidualBound,
    ReferenceKind,
    decode_calibration_batch,
)
from trader_domain.paper_results import PaperResultQuality
from trader_domain.risk_intent import IntentOrigin, RiskBook

if TYPE_CHECKING:
    from collections.abc import Awaitable, Iterator
    from pathlib import Path

    from trader.store.connection import Params, WriteResult
    from trader.store.repos.learn_realism import StoredRealismStep

WAIT_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
STEP_BYTES = 65_536
BUCKET = CalibBucket(
    ContractFamily.CRYPTO_PERPETUAL,
    Tercile.HIGH,
    OrderKind.MAKER,
    SizeShare.UNDER_1_PCT,
    Tercile.LOW,
)


@pytest.fixture
def owner(tmp_path: Path) -> Iterator[WriterThread]:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    current = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
        ManualClock(1_800_000_000_000_000_000, 1_000_000),
    )
    try:
        yield current
    finally:
        current.close()


class _UnavailableLE1:
    """Explicit absent statistical producer, never a measured/fabricated bound."""

    def __init__(self) -> None:
        self.calls: list[tuple[CalibrationSeries, int]] = []

    async def ucb95(
        self, series: CalibrationSeries, *, deadline_ns: int
    ) -> MeanResidualBound | None:
        self.calls.append((series, deadline_ns))
        return None


async def _bounded[T](operation: Awaitable[T]) -> T:
    async with asyncio.timeout(WAIT_SECONDS):
        return await operation


def _horizon(current: WriterThread) -> int:
    return current.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def _observation(source_ref: str) -> CalibrationObservation:
    return CalibrationObservation(
        source_ref,
        ReferenceKind.PRELIVE_BOOK_WALK,
        BUCKET,
        "controlled-cost/model@v1#original",
        1_800_000_000_000,
        Decimal("1E+30"),
        Decimal("1E-30"),
        IntentOrigin.AI,
        RiskBook.PAPER,
        PaperResultQuality.COMPLETE,
        hypothetical=False,
    )


def _batch(batch_ref: str) -> CalibrationBatch:
    original = _observation("controlled-book-walk:one")
    series = CalibrationSeries(
        original.reference_kind,
        original.bucket,
        original.cost_model_version,
        (original,),
        (original.residual_bps,),
    )
    update = CalibrationUpdate(
        series, None, None, CalibrationLabel.UNCALIBRATED, CalibrationReason.BOUND_UNAVAILABLE
    )
    return CalibrationBatch(batch_ref, (original,), (update,), ())


def _receipt(sink: OriginalCalibrationSink) -> StoredRealismStep | None:
    return sink.receipt


def _batches(runtime: FillCalibrator) -> tuple[CalibrationBatch, ...]:
    return runtime.batches


def _hold_original_commit(monkeypatch: pytest.MonkeyPatch, batch_ref: str) -> tuple[Event, Event]:
    entered, release = Event(), Event()
    native_transaction = WriterConnection.transaction

    @contextmanager
    def hold_before_original_commit(writer: WriterConnection) -> Iterator[None]:
        with native_transaction(writer):
            yield
            # The repository body (including its final deadline check) has
            # returned. The SAME native transaction still owns the real COMMIT.
            if not entered.is_set() and writer.query(
                "SELECT batch_ref FROM exec_step WHERE batch_ref=?", (batch_ref,)
            ) == [(batch_ref,)]:
                entered.set()
                assert release.wait(WAIT_SECONDS)

    monkeypatch.setattr(WriterConnection, "transaction", hold_before_original_commit)
    return entered, release


def _counts(current: WriterThread) -> tuple[int, ...]:
    def read(writer: WriterConnection) -> tuple[int, ...]:
        result: list[int] = []
        for statement in (
            "SELECT COUNT(*) FROM exec_step",
            "SELECT COUNT(*) FROM learn_obs",
            "SELECT COUNT(*) FROM learn_realism",
            "SELECT COUNT(*) FROM audit_log",
            "SELECT COUNT(*) FROM event_outbox",
            "SELECT COUNT(*) FROM config",
            "SELECT COUNT(*) FROM learn_adapt_set",
            "SELECT COUNT(*) FROM learn_adapt_event",
        ):
            value = writer.query(statement)[0][0]
            assert type(value) is int
            result.append(value)
        return tuple(result)

    return current.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_original_calibrator_receipt_exact_residual_and_unknown_survive_core_reopen(
    owner: WriterThread,
) -> None:
    repository = LearnRealismRepository(owner, max_step_bytes=STEP_BYTES)
    sink, bounds = OriginalCalibrationSink(repository), _UnavailableLE1()
    runtime = FillCalibrator(
        CalibHaircutThresholds(1), bounds, sink, owner.clock, max_observations=4
    )
    original = _observation("controlled-book-walk:one")
    before, deadline_ns = _counts(owner), _horizon(owner)
    batch = asyncio.run(
        _bounded(runtime.consume("native-calibration:one", (original,), deadline_ns=deadline_ns))
    )
    receipt = _receipt(sink)
    assert receipt is not None
    assert receipt.batch_ref == batch.batch_ref
    assert runtime.batches == (batch,)
    assert runtime.observations == (original,)
    assert bounds.calls == [(batch.updates[0].series, deadline_ns)]
    assert sink.pending == 0
    assert sink.error is None
    assert _counts(owner)[:3] == (1, 1, 1)
    assert _counts(owner)[5:] == before[5:]

    def original_full(writer: WriterConnection) -> None:
        assert writer.query("PRAGMA synchronous") == [(2,)]
        assert writer.query("SELECT audit_seq FROM exec_step") == [(receipt.audit_sequence,)]
        assert writer.query("SELECT audit_seq FROM learn_obs") == [(receipt.audit_sequence,)]
        assert writer.query("SELECT audit_seq FROM learn_realism") == [(receipt.audit_sequence,)]
        assert writer.query("SELECT kind,audit_seq FROM event_outbox") == [
            ("LEARN_REALISM_STEP", receipt.audit_sequence)
        ]
        assert writer.query(
            "SELECT row_hash,ts_utc_ns FROM audit_log WHERE seq=?", (receipt.audit_sequence,)
        ) == [(receipt.audit_record_hash, receipt.recorded_ns)]

    owner.call(original_full, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    settings, clock = owner.settings, owner.clock
    owner.close()
    reopened = WriterThread(settings, clock)
    try:
        restored = asyncio.run(
            _bounded(
                LearnRealismRepository(reopened, max_step_bytes=STEP_BYTES).step(
                    batch.batch_ref, deadline_ns=_horizon(reopened)
                )
            )
        )
        assert restored == receipt
        assert restored is not None
        decoded = decode_calibration_batch(restored.batch_json, max_bytes=STEP_BYTES)
        assert decoded == batch
        update = decoded.updates[0]
        assert update.series.residuals_bps == (
            Decimal("999999999999999999999999999999.999999999999999999999999999999"),
        )
        assert update.series.observations[0].reference_cost_bps.as_tuple() == (
            Decimal("1E+30").as_tuple()
        )
        assert update.series.observations[0].model_cost_bps.as_tuple() == (
            Decimal("1E-30").as_tuple()
        )
        assert update.bound is None
        assert update.haircut_bps is None
        assert update.label is CalibrationLabel.UNCALIBRATED
        assert update.reason is CalibrationReason.BOUND_UNAVAILABLE
        assert _counts(reopened)[5:] == before[5:]
    finally:
        reopened.close()


def test_original_completed_replay_keeps_receipt_after_its_deadline(owner: WriterThread) -> None:
    sink = OriginalCalibrationSink(LearnRealismRepository(owner, max_step_bytes=STEP_BYTES))
    batch, deadline_ns = _batch("native-replay"), _horizon(owner)
    asyncio.run(_bounded(sink.exec_step(batch, deadline_ns=deadline_ns)))
    receipt, before = _receipt(sink), _counts(owner)
    assert receipt is not None
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    clock.advance_ns(deadline_ns - clock.monotonic_ns())
    asyncio.run(_bounded(sink.exec_step(batch, deadline_ns=deadline_ns)))
    assert _receipt(sink) == receipt
    assert _counts(owner) == before
    with pytest.raises(TimeoutError, match="REALISM_ORIGINAL_DEADLINE_EXPIRED"):
        asyncio.run(
            _bounded(sink.exec_step(_batch("uncommitted-new-step"), deadline_ns=deadline_ns))
        )
    assert _receipt(sink) == receipt
    assert isinstance(sink.error, TimeoutError)
    assert sink.pending == 0
    assert _counts(owner) == before


def test_full_commit_crossing_caller_deadline_installs_before_timeout_and_exact_replay(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = LearnRealismRepository(owner, max_step_bytes=STEP_BYTES)
    sink, bounds = OriginalCalibrationSink(repository), _UnavailableLE1()
    runtime = FillCalibrator(
        CalibHaircutThresholds(1), bounds, sink, owner.clock, max_observations=4
    )
    original = _observation("commit-crosses-deadline")
    batch_ref, deadline_ns = "native-late-commit", _horizon(owner)
    entered, release = _hold_original_commit(monkeypatch, batch_ref)
    native_timeout = asyncio.timeout
    timeouts: list[asyncio.Timeout] = []

    def capture_original_timeout(delay: float | None) -> asyncio.Timeout:
        actual = native_timeout(delay)
        timeouts.append(actual)
        return actual

    monkeypatch.setattr(asyncio, "timeout", capture_original_timeout)

    async def scenario() -> None:
        task = asyncio.create_task(runtime.consume(batch_ref, (original,), deadline_ns=deadline_ns))
        try:
            assert await asyncio.to_thread(entered.wait, WAIT_SECONDS)
            assert runtime.batches == ()
            assert _receipt(sink) is None
            clock = owner.clock
            assert isinstance(clock, ManualClock)
            clock.advance_ns(deadline_ns - clock.monotonic_ns())
            # Advance the already-owned caller timeout to the same original
            # test-clock boundary; no guessed elapsed interval or new budget.
            caller_timeout = timeouts[-1]
            loop = asyncio.get_running_loop()
            caller_timeout.reschedule(0)
            expired_checkpoint = asyncio.Event()
            loop.call_soon(loop.call_soon, expired_checkpoint.set)
            await expired_checkpoint.wait()
            assert caller_timeout.expired()
        finally:
            release.set()
            with pytest.raises(TimeoutError):
                await task
        receipt = _receipt(sink)
        assert receipt is not None
        assert runtime.observations == (original,)
        (completed,) = _batches(runtime)
        assert completed.batch_ref == batch_ref
        assert bounds.calls == [(completed.updates[0].series, deadline_ns)]
        before_replay = _counts(owner)
        assert await runtime.consume(batch_ref, (original,), deadline_ns=deadline_ns) is completed
        changed = replace(original, reference_cost_bps=Decimal("1.0E+30"))
        with pytest.raises(ValueError, match="changed duplicate calibration batch"):
            await runtime.consume(batch_ref, (changed,), deadline_ns=deadline_ns)
        assert bounds.calls == [(completed.updates[0].series, deadline_ns)]
        assert _counts(owner) == before_replay
        assert sink.pending == 0
        assert sink.error is None

    asyncio.run(_bounded(scenario()))


def test_original_store_failure_does_not_install_calibrator_candidate(owner: WriterThread) -> None:
    owner.call(
        lambda writer: writer.execute(
            "CREATE TRIGGER controlled_calibration_abort BEFORE INSERT ON learn_realism BEGIN "
            "SELECT RAISE(ABORT,'controlled native calibration failure'); END;"
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    sink, bounds = (
        OriginalCalibrationSink(LearnRealismRepository(owner, max_step_bytes=STEP_BYTES)),
        _UnavailableLE1(),
    )
    runtime = FillCalibrator(
        CalibHaircutThresholds(1), bounds, sink, owner.clock, max_observations=4
    )
    before = _counts(owner)
    with pytest.raises(
        sqlite3.IntegrityError, match="controlled native calibration failure"
    ) as caught:
        asyncio.run(
            _bounded(
                runtime.consume(
                    "failed-native-step",
                    (_observation("failed-source"),),
                    deadline_ns=_horizon(owner),
                )
            )
        )
    assert sink.error is caught.value
    assert _receipt(sink) is None
    assert sink.pending == 0
    assert runtime.observations == ()
    assert runtime.batches == ()
    assert _counts(owner) == before


@pytest.mark.parametrize("sql_failure", [False, True])
def test_cancelled_sink_settles_original_full_receipt_or_visible_failure(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, sql_failure: bool
) -> None:
    sink = OriginalCalibrationSink(LearnRealismRepository(owner, max_step_bytes=STEP_BYTES))
    original_execute = WriterConnection.execute
    entered, release = Event(), Event()
    if sql_failure:
        owner.call(
            lambda writer: writer.execute(
                "CREATE TRIGGER controlled_cancel_abort BEFORE INSERT ON learn_realism BEGIN "
                "SELECT RAISE(ABORT,'cancelled native calibration failure'); END;"
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )

    def hold_original_update(
        writer: WriterConnection, sql: str, params: Params = ()
    ) -> WriteResult:
        if sql.startswith("INSERT INTO learn_realism("):
            entered.set()
            assert release.wait(WAIT_SECONDS)
        return original_execute(writer, sql, params)

    monkeypatch.setattr(WriterConnection, "execute", hold_original_update)
    before, batch, deadline_ns = _counts(owner), _batch("cancelled-native-step"), _horizon(owner)

    async def scenario() -> None:
        task = asyncio.create_task(sink.exec_step(batch, deadline_ns=deadline_ns))
        try:
            assert await asyncio.to_thread(entered.wait, WAIT_SECONDS)
            assert sink.pending == 1
            assert _receipt(sink) is None
        finally:
            task.cancel()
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

    asyncio.run(_bounded(scenario()))
    assert sink.pending == 0
    if sql_failure:
        assert _counts(owner) == before
        assert _receipt(sink) is None
        assert isinstance(sink.error, sqlite3.IntegrityError)
    else:
        receipt = _receipt(sink)
        assert receipt is not None
        assert _counts(owner)[:3] == (1, 1, 1)
        assert sink.error is None
        stored = asyncio.run(
            _bounded(
                LearnRealismRepository(owner, max_step_bytes=STEP_BYTES).step(
                    batch.batch_ref, deadline_ns=deadline_ns
                )
            )
        )
        assert stored == receipt
    assert _counts(owner)[5:] == before[5:]


def _runtime_for_restore(
    repository: LearnRealismRepository, bounds: _UnavailableLE1, *, limit: int = 4
) -> tuple[OriginalCalibrationSink, FillCalibrator]:
    sink = OriginalCalibrationSink(repository)
    return sink, FillCalibrator(
        CalibHaircutThresholds(1), bounds, sink, repository.clock, max_observations=limit
    )


def test_reopened_calibrator_restores_original_batches_without_le1_or_new_write(
    owner: WriterThread,
) -> None:
    repo = LearnRealismRepository(owner, max_step_bytes=STEP_BYTES)
    original_bounds = _UnavailableLE1()
    _, original = _runtime_for_restore(repo, original_bounds)
    first_observation = _observation("restored-source:first")
    second_observation = replace(
        _observation("restored-source:second"), quality=PaperResultQuality.UNKNOWN
    )
    deadline = _horizon(owner)

    async def save() -> tuple[CalibrationBatch, CalibrationBatch]:
        first = await original.consume("restore:first", (first_observation,), deadline_ns=deadline)
        second = await original.consume(
            "restore:second", (second_observation, first_observation), deadline_ns=deadline
        )
        return first, second

    expected = asyncio.run(_bounded(save()))
    settings, clock = owner.settings, owner.clock
    owner.close()
    reopened = WriterThread(settings, clock)
    try:
        restored_bounds = _UnavailableLE1()
        sink, target = _runtime_for_restore(
            LearnRealismRepository(reopened, max_step_bytes=STEP_BYTES), restored_bounds
        )
        before = _counts(reopened)
        cut = asyncio.run(
            _bounded(
                sink.restore(
                    target,
                    max_batches=4,
                    page_limit=1,
                    max_total_bytes=STEP_BYTES * 4,
                    deadline_ns=_horizon(reopened),
                )
            )
        )
        assert cut == 2
        assert target.batches == expected
        assert target.observations == (first_observation, second_observation)
        assert restored_bounds.calls == []
        assert _counts(reopened) == before
        assert isinstance(clock, ManualClock)
        expired = clock.monotonic_ns()
        assert (
            asyncio.run(target.consume("restore:first", (first_observation,), deadline_ns=expired))
            is target.batches[0]
        )
        assert restored_bounds.calls == []
        assert _counts(reopened) == before
        with pytest.raises(ValueError, match="changed duplicate calibration batch"):
            asyncio.run(target.consume("restore:first", (second_observation,), deadline_ns=expired))
        assert target.batches == expected
    finally:
        reopened.close()


@pytest.mark.parametrize("bound", ["bytes", "batches", "observations", "expired"])
def test_restore_bound_or_expiry_never_installs_a_partial_window(
    owner: WriterThread,
    bound: str,
) -> None:
    repo = LearnRealismRepository(owner, max_step_bytes=STEP_BYTES)
    _, original = _runtime_for_restore(repo, _UnavailableLE1())
    deadline = _horizon(owner)

    async def save() -> None:
        await original.consume(
            "bound:first", (_observation("bound-source:first"),), deadline_ns=deadline
        )
        await original.consume(
            "bound:second", (_observation("bound-source:second"),), deadline_ns=deadline
        )

    asyncio.run(_bounded(save()))
    sink, target = _runtime_for_restore(
        repo, _UnavailableLE1(), limit=1 if bound == "observations" else 4
    )
    before = _counts(owner)
    expected_error = TimeoutError if bound == "expired" else ValueError
    with pytest.raises(expected_error):
        asyncio.run(
            _bounded(
                sink.restore(
                    target,
                    max_batches=1 if bound == "batches" else 4,
                    page_limit=1,
                    max_total_bytes=1 if bound == "bytes" else STEP_BYTES * 4,
                    deadline_ns=owner.clock.monotonic_ns() if bound == "expired" else deadline,
                )
            )
        )
    assert target.batches == ()
    assert target.observations == ()
    assert _counts(owner) == before


def test_empty_physical_calibration_cut_restores_empty_without_le1(owner: WriterThread) -> None:
    bounds = _UnavailableLE1()
    sink, target = _runtime_for_restore(
        LearnRealismRepository(owner, max_step_bytes=STEP_BYTES), bounds
    )
    before = _counts(owner)
    assert (
        asyncio.run(
            _bounded(
                sink.restore(
                    target,
                    max_batches=4,
                    page_limit=1,
                    max_total_bytes=STEP_BYTES,
                    deadline_ns=_horizon(owner),
                )
            )
        )
        == 0
    )
    assert target.batches == ()
    assert target.observations == ()
    assert bounds.calls == []
    assert _counts(owner) == before


@pytest.mark.parametrize("expire_at", ["observation", "install"])
def test_original_deadline_expiring_during_restore_keeps_target_empty(
    owner: WriterThread,
    expire_at: str,
) -> None:
    repo = LearnRealismRepository(owner, max_step_bytes=STEP_BYTES)
    _, original = _runtime_for_restore(repo, _UnavailableLE1())
    deadline = _horizon(owner)
    posted = asyncio.run(
        _bounded(
            original.consume(
                "restore-deadline", (_observation("restore-deadline-source"),), deadline_ns=deadline
            )
        )
    )
    _, target = _runtime_for_restore(repo, _UnavailableLE1())
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    checkpoints = 0

    def original_check() -> None:
        nonlocal checkpoints
        checkpoints += 1
        # Expire inside observation validation or at the final installation
        # checkpoint; these are synchronous operations, not a delayed FULL ACK.
        if checkpoints == (3 if expire_at == "observation" else 4):
            clock.advance_ns(deadline - clock.monotonic_ns())
        if clock.monotonic_ns() >= deadline:
            raise TimeoutError("original restore horizon")

    before = _counts(owner)
    with pytest.raises(TimeoutError, match="original restore horizon"):
        target.restore_completed((posted,), deadline_check=original_check)
    assert target.batches == ()
    assert target.observations == ()
    assert _counts(owner) == before
