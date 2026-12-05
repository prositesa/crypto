"""BT19 composition: genuine sources, external bounds and durable ACK ownership."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from decimal import Decimal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.adapters.paper.calibration import (
    CalibrationBatch,
    CalibrationObservation,
    CalibrationReason,
    CalibrationSeries,
    FillCalibrator,
    MeanResidualBound,
    ReferenceKind,
)
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractFamily
from trader_domain.fill_calibration import (
    CalibBucket,
    CalibHaircutThresholds,
    CalibrationLabel,
    CalibThresholds,
    OrderKind,
    SizeShare,
    Tercile,
    haircut_bps,
)
from trader_domain.paper_results import PaperResultQuality
from trader_domain.risk_intent import IntentOrigin, RiskBook

DEADLINE_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
WAIT_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
DEFAULT_BOUND = MeanResidualBound("le1:ucb", Decimal(3))
BUCKET = CalibBucket(
    ContractFamily.CRYPTO_PERPETUAL,
    Tercile.HIGH,
    OrderKind.MAKER,
    SizeShare.UNDER_1_PCT,
    Tercile.LOW,
)


def _observation(source_ref: str) -> CalibrationObservation:
    return CalibrationObservation(
        source_ref=source_ref,
        reference_kind=ReferenceKind.PRELIVE_BOOK_WALK,
        bucket=BUCKET,
        cost_model_version="cost-model:001",
        exchange_ms=1_800_000_000_000,
        reference_cost_bps=Decimal(9),
        model_cost_bps=Decimal(5),
        origin=IntentOrigin.AI,
        book=RiskBook.PAPER,
        quality=PaperResultQuality.COMPLETE,
        hypothetical=False,
    )


async def _entered(event: asyncio.Event) -> None:
    async with asyncio.timeout(WAIT_SECONDS):
        await event.wait()


def _observed(runtime: FillCalibrator) -> tuple[CalibrationObservation, ...]:
    """Read a fresh public snapshot after the asynchronous ACK boundary."""
    return runtime.observations


class _Bounds:
    def __init__(self, bound: MeanResidualBound | None) -> None:
        self.bound = bound
        self.calls: list[tuple[CalibrationSeries, int]] = []
        self.entered = asyncio.Event()
        self.release: asyncio.Event | None = None
        self.advance_clock: ManualClock | None = None

    async def ucb95(
        self, series: CalibrationSeries, *, deadline_ns: int
    ) -> MeanResidualBound | None:
        self.calls.append((series, deadline_ns))
        self.entered.set()
        if self.release is not None:
            await self.release.wait()
        if self.advance_clock is not None:
            self.advance_clock.advance_ns(deadline_ns)
        return self.bound


class _Sink:
    def __init__(self) -> None:
        self.calls: list[tuple[CalibrationBatch, int]] = []
        self.acknowledged: list[CalibrationBatch] = []
        self.entered = asyncio.Event()
        self.release: asyncio.Event | None = None
        self.failure: RuntimeError | None = None

    async def exec_step(self, batch: CalibrationBatch, *, deadline_ns: int) -> None:
        self.calls.append((batch, deadline_ns))
        self.entered.set()
        if self.release is not None:
            await self.release.wait()
        if self.failure is not None:
            raise self.failure
        self.acknowledged.append(batch)


def _runtime(
    *, min_fills: int = 30, bound: MeanResidualBound | None = DEFAULT_BOUND
) -> tuple[FillCalibrator, _Bounds, _Sink]:
    bounds, sink = _Bounds(bound), _Sink()
    runtime = FillCalibrator(
        CalibHaircutThresholds(min_fills), bounds, sink, ManualClock(0), max_observations=1_000
    )
    return runtime, bounds, sink


def test_original_haircut_accepts_one_field_and_legacy_thresholds() -> None:
    native = CalibHaircutThresholds(30)
    legacy = CalibThresholds(30, 200, Decimal("0.10"), 7)
    assert haircut_bps(29, None, native) is None
    assert haircut_bps(30, Decimal(3), native) == Decimal(3)
    assert haircut_bps(30, Decimal(-2), native) == Decimal(0)
    assert haircut_bps(30, Decimal(3), legacy) == Decimal(3)
    with pytest.raises(ValueError, match="whole number"):
        CalibHaircutThresholds(0)


def test_thirty_genuine_references_use_signed_residual_and_original_bound() -> None:
    async def scenario() -> None:
        runtime, bounds, sink = _runtime()
        before = tuple(_observation(f"book:{index}") for index in range(29))
        first = await runtime.consume("batch:29", before, deadline_ns=DEADLINE_NS)
        assert first.updates[0].haircut_bps is None
        assert first.updates[0].reason is CalibrationReason.TOO_FEW_FILLS
        assert bounds.calls == []
        final = _observation("book:29")
        result = await runtime.consume("batch:30", (final,), deadline_ns=DEADLINE_NS)
        update = result.updates[0]
        assert len(update.series.observations) == 30
        assert update.series.residuals_bps == (Decimal(4),) * 30
        assert update.series.cost_model_version == "cost-model:001"
        assert update.bound == MeanResidualBound("le1:ucb", Decimal(3))
        assert update.haircut_bps == Decimal(3)
        assert update.label is CalibrationLabel.CALIBRATED_PRELIVE
        assert update.reason is CalibrationReason.CALIBRATED
        assert bounds.calls == [(update.series, DEADLINE_NS)]
        assert sink.calls[-1] == (result, DEADLINE_NS)
        assert runtime.observations == (*before, final)
        assert runtime.batches == (first, result)

    asyncio.run(scenario())


def test_negative_signed_residual_and_bound_never_become_absolute_costs() -> None:
    async def scenario() -> None:
        runtime, bounds, _ = _runtime(
            min_fills=1, bound=MeanResidualBound("le1:negative", Decimal(-2))
        )
        observation = replace(
            _observation("negative"), reference_cost_bps=Decimal(1), model_cost_bps=Decimal(5)
        )
        result = await runtime.consume("negative", (observation,), deadline_ns=DEADLINE_NS)
        assert bounds.calls[0][0].residuals_bps == (Decimal(-4),)
        assert result.updates[0].haircut_bps == Decimal(0)

    asyncio.run(scenario())


def test_missing_le1_bound_is_unknown_even_after_thirty_references() -> None:
    async def scenario() -> None:
        runtime, bounds, sink = _runtime(bound=None)
        originals = tuple(_observation(f"missing:{index}") for index in range(30))
        result = await runtime.consume("unknown-bound", originals, deadline_ns=DEADLINE_NS)
        assert len(bounds.calls) == 1
        assert result.updates[0].bound is None
        assert result.updates[0].haircut_bps is None
        assert result.updates[0].label is CalibrationLabel.UNCALIBRATED
        assert result.updates[0].reason is CalibrationReason.BOUND_UNAVAILABLE
        assert sink.acknowledged == [result]
        assert runtime.observations == originals

    asyncio.run(scenario())


def test_original_manual_quality_hypothetical_and_book_facts_are_excluded() -> None:
    async def scenario() -> None:
        runtime, bounds, _ = _runtime(min_fills=1)
        good = _observation("good")
        excluded = (
            replace(good, source_ref="manual", origin=IntentOrigin.MANUAL),
            replace(good, source_ref="unknown", quality=PaperResultQuality.UNKNOWN),
            replace(good, source_ref="gap", quality=PaperResultQuality.INCOMPLETE),
            replace(good, source_ref="shadow", hypothetical=True),
            replace(good, source_ref="sim", book=RiskBook.SIMULATION),
            replace(good, source_ref="wrong-live", reference_kind=ReferenceKind.LIVE_TWIN),
        )
        result = await runtime.consume("quality", (*excluded, good), deadline_ns=DEADLINE_NS)
        assert bounds.calls[0][0].observations == (good,)
        assert [(row.source_ref, row.reason) for row in result.exclusions] == [
            ("manual", CalibrationReason.MANUAL),
            ("unknown", CalibrationReason.UNKNOWN),
            ("gap", CalibrationReason.INCOMPLETE),
            ("shadow", CalibrationReason.HYPOTHETICAL),
            ("sim", CalibrationReason.WRONG_BOOK),
            ("wrong-live", CalibrationReason.WRONG_BOOK),
        ]
        assert result.observations == (*excluded, good)

    asyncio.run(scenario())


def test_textual_versions_buckets_and_reference_kinds_are_never_pooled() -> None:
    async def scenario() -> None:
        runtime, bounds, _ = _runtime(min_fills=1)
        original = _observation("first")
        version = replace(original, source_ref="version", cost_model_version="cost-model:1")
        bucket = replace(
            original, source_ref="bucket", bucket=replace(BUCKET, liquidity=Tercile.LOW)
        )
        live = replace(
            original,
            source_ref="live",
            reference_kind=ReferenceKind.LIVE_TWIN,
            book=RiskBook.LIVE,
            exchange_ms=1_799_999_999_999,
        )
        result = await runtime.consume(
            "groups", (original, version, bucket, live), deadline_ns=DEADLINE_NS
        )
        assert len(bounds.calls) == 4
        assert all(len(series.observations) == 1 for series, _ in bounds.calls)
        assert [row.series.cost_model_version for row in result.updates] == [
            "cost-model:001",
            "cost-model:1",
            "cost-model:001",
            "cost-model:001",
        ]
        assert result.updates[-1].label is CalibrationLabel.CALIBRATED_LIVE
        assert result.updates[-1].series.observations == (live,)

    asyncio.run(scenario())


def test_exact_retries_are_idempotent_and_changed_duplicates_refuse_before_io() -> None:
    async def scenario() -> None:
        runtime, bounds, sink = _runtime(min_fills=1)
        original = _observation("identity")
        committed = await runtime.consume("original", (original,), deadline_ns=DEADLINE_NS)
        assert await runtime.consume("original", (original,), deadline_ns=DEADLINE_NS) is committed
        changed = replace(original, reference_cost_bps=Decimal("9.0"))
        with pytest.raises(ValueError, match="changed duplicate calibration source"):
            await runtime.consume("changed", (changed,), deadline_ns=DEADLINE_NS)
        with pytest.raises(ValueError, match="changed duplicate calibration batch"):
            await runtime.consume("original", (changed,), deadline_ns=DEADLINE_NS)
        with pytest.raises(ValueError, match="changed duplicate calibration source"):
            await runtime.consume("same-batch", (original, changed), deadline_ns=DEADLINE_NS)
        assert len(bounds.calls) == 1
        assert sink.acknowledged == [committed]
        assert runtime.observations == (original,)

    asyncio.run(scenario())


def test_candidate_waits_for_original_ack_and_rejects_overlap() -> None:
    async def scenario() -> None:
        runtime, _, sink = _runtime(min_fills=1)
        sink.release = asyncio.Event()
        original = _observation("pending")
        task = asyncio.create_task(runtime.consume("pending", (original,), deadline_ns=DEADLINE_NS))
        await _entered(sink.entered)
        assert runtime.observations == ()
        assert runtime.batches == ()
        with pytest.raises(RuntimeError, match="already owned"):
            await runtime.consume("overlap", (_observation("other"),), deadline_ns=DEADLINE_NS)
        sink.release.set()
        result = await task
        assert sink.acknowledged == [result]
        assert _observed(runtime) == (original,)

    asyncio.run(scenario())


def test_failed_original_writer_leaves_candidate_uninstalled_and_retryable() -> None:
    async def scenario() -> None:
        runtime, _, sink = _runtime(min_fills=1)
        sink.failure = RuntimeError("original writer failed")
        original = _observation("failed")
        with pytest.raises(RuntimeError, match="original writer failed"):
            await runtime.consume("retry", (original,), deadline_ns=DEADLINE_NS)
        assert runtime.observations == ()
        assert runtime.batches == ()
        sink.failure = None
        result = await runtime.consume("retry", (original,), deadline_ns=DEADLINE_NS)
        assert sink.acknowledged == [result]
        assert _observed(runtime) == (original,)

    asyncio.run(scenario())


def test_cancelled_commit_retains_ack_and_retires_owned_task() -> None:
    async def scenario() -> None:
        runtime, _, sink = _runtime(min_fills=1)
        sink.release = asyncio.Event()
        original = _observation("cancelled")
        task = asyncio.create_task(
            runtime.consume("cancelled", (original,), deadline_ns=DEADLINE_NS)
        )
        await _entered(sink.entered)
        task.cancel()
        asyncio.get_running_loop().call_soon(task.cancel)
        sink.release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert runtime.observations == (original,)
        assert runtime.batches == tuple(sink.acknowledged)
        assert len(runtime.batches) == 1
        assert (
            await runtime.consume("cancelled", (original,), deadline_ns=DEADLINE_NS)
            is runtime.batches[0]
        )
        assert len(sink.calls) == 1
        assert {job for job in asyncio.all_tasks() if not job.done()} == {asyncio.current_task()}

    asyncio.run(scenario())


def test_cancelled_commit_keeps_original_writer_error_visible() -> None:
    async def scenario() -> None:
        runtime, _, sink = _runtime(min_fills=1)
        sink.release = asyncio.Event()
        sink.failure = RuntimeError("durable write failed during cancellation")
        task = asyncio.create_task(
            runtime.consume(
                "failed-cancel", (_observation("failed-cancel"),), deadline_ns=DEADLINE_NS
            )
        )
        await _entered(sink.entered)
        task.cancel()
        sink.release.set()
        with pytest.raises(BaseExceptionGroup) as caught:
            await task
        assert any(isinstance(error, asyncio.CancelledError) for error in caught.value.exceptions)
        assert any(isinstance(error, RuntimeError) for error in caught.value.exceptions)
        assert runtime.observations == ()
        assert runtime.batches == ()
        assert {job for job in asyncio.all_tasks() if not job.done()} == {asyncio.current_task()}

    asyncio.run(scenario())


def test_cancelled_stats_producer_never_starts_durable_commit() -> None:
    async def scenario() -> None:
        runtime, bounds, sink = _runtime(min_fills=1)
        bounds.release = asyncio.Event()
        task = asyncio.create_task(
            runtime.consume(
                "cancel-stats", (_observation("cancel-stats"),), deadline_ns=DEADLINE_NS
            )
        )
        await _entered(bounds.entered)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert sink.calls == []
        assert runtime.observations == ()
        assert {job for job in asyncio.all_tasks() if not job.done()} == {asyncio.current_task()}

    asyncio.run(scenario())


def test_original_deadline_expiring_during_stats_prevents_late_write() -> None:
    async def scenario() -> None:
        bounds, sink, clock = (
            _Bounds(MeanResidualBound("le1:timed", Decimal(3))),
            _Sink(),
            ManualClock(0),
        )
        bounds.advance_clock = clock
        runtime = FillCalibrator(
            CalibHaircutThresholds(1), bounds, sink, clock, max_observations=100
        )
        with pytest.raises(TimeoutError, match="deadline expired"):
            await runtime.consume("late", (_observation("late"),), deadline_ns=DEADLINE_NS)
        assert bounds.calls[0][1] == DEADLINE_NS
        assert sink.calls == []
        assert runtime.observations == ()

    asyncio.run(scenario())


def test_explicit_window_bound_refuses_before_stats_or_writer() -> None:
    async def scenario() -> None:
        bounds, sink = _Bounds(None), _Sink()
        runtime = FillCalibrator(
            CalibHaircutThresholds(30), bounds, sink, ManualClock(0), max_observations=1
        )
        await runtime.consume("first", (_observation("one"),), deadline_ns=DEADLINE_NS)
        with pytest.raises(ValueError, match="window exceeded"):
            await runtime.consume("second", (_observation("two"),), deadline_ns=DEADLINE_NS)
        assert bounds.calls == []
        assert len(sink.calls) == 1
        assert runtime.observations == (_observation("one"),)

    asyncio.run(scenario())
