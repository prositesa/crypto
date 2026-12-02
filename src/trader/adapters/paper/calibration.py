"""BT19 residual/haircut composition over genuine, explicit reference observations.

LE1 supplies the bound. The original learn_realism/LE6 writer supplies the durable
ACK and owns exec_step/L8, version changes and any model installation. These
records are observations and proposals, never financial or lowering authority.
No CoreFillAudit-to-reference conversion is possible without the original costs
and bucket. The caller supplies a bounded original observation window and the
same immutable monotonic deadline to every port.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Protocol

from trader_domain.clock import NS_PER_S
from trader_domain.fill_calibration import (
    CalibBucket,
    CalibHaircutThresholds,
    CalibrationLabel,
    haircut_bps,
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
)
from trader_domain.learn_realism import (
    calibration_exclusion as _exclusion,
)
from trader_domain.learn_realism import (
    calibration_reference as _ref,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.clock import Clock


__all__ = [
    "CalibrationBatch",
    "CalibrationExclusion",
    "CalibrationObservation",
    "CalibrationReason",
    "CalibrationSeries",
    "CalibrationSink",
    "CalibrationUpdate",
    "FillCalibrator",
    "LE1BoundProducer",
    "MeanResidualBound",
    "ReferenceKind",
]


class LE1BoundProducer(Protocol):
    async def ucb95(
        self, series: CalibrationSeries, *, deadline_ns: int
    ) -> MeanResidualBound | None: ...


class CalibrationSink(Protocol):
    """Original learn_realism writer + LE6 exec_step/L8, not a parallel writer.

    Atomically/idempotently commit the original batch by batch_ref. Return only
    after its durable ACK; retain the genuine observations/exclusions and bound
    identity. Any cost change belongs to the real LE6/L8 path. Finish or expose
    the actual error by deadline_ns, including cancellation reconciliation.
    """

    async def exec_step(self, batch: CalibrationBatch, *, deadline_ns: int) -> None: ...


def _same(left: CalibrationObservation, right: CalibrationObservation) -> bool:
    """Source retries preserve Decimal representation as well as numeric value."""
    return (
        left == right
        and left.reference_cost_bps.as_tuple() == right.reference_cost_bps.as_tuple()
        and left.model_cost_bps.as_tuple() == right.model_cost_bps.as_tuple()
    )


type _SeriesKey = tuple[ReferenceKind, CalibBucket, str]


def _key(observation: CalibrationObservation) -> _SeriesKey:
    return observation.reference_kind, observation.bucket, observation.cost_model_version


class FillCalibrator:
    """One owner, candidate -> original durable ACK -> local observed state.

    max_observations is the caller's explicit bounded window, not a new setting.
    A new session consumes the original Store's genuine reference window; that
    Store owns cross-restart idempotence. No mutex is held across either port's
    I/O. Retained batch identities share the explicit window's memory bound.
    """

    def __init__(
        self,
        thresholds: CalibHaircutThresholds,
        bounds: LE1BoundProducer,
        sink: CalibrationSink,
        clock: Clock,
        *,
        max_observations: int,
    ) -> None:
        if type(thresholds) is not CalibHaircutThresholds:
            raise ValueError("the one-field haircut threshold is required")
        if type(max_observations) is not int or max_observations <= 0:
            raise ValueError("an explicit positive original observation window is required")
        self._thresholds, self._bounds, self._sink, self._clock = thresholds, bounds, sink, clock
        self._limit = max_observations
        self._observed: dict[str, CalibrationObservation] = {}
        self._batches: dict[str, CalibrationBatch] = {}
        self._busy = False

    @property
    def observations(self) -> tuple[CalibrationObservation, ...]:
        return tuple(self._observed.values())

    @property
    def batches(self) -> tuple[CalibrationBatch, ...]:
        return tuple(self._batches.values())

    def restore_completed(
        self, batches: tuple[CalibrationBatch, ...], *, deadline_check: Callable[[], None]
    ) -> None:
        """Restore posted original batches before accepting this session's work.

        The original Store supplies the completed sequence. Keep its observations,
        bounds, labels and exclusions without calling LE1 or writing another step.
        A failed resource/duplicate check leaves this new runtime empty.
        """
        deadline_check()
        if self._busy or self._observed or self._batches:
            raise RuntimeError("calibration restoration requires an empty unowned session")
        if type(batches) is not tuple or len(batches) > self._limit:
            raise ValueError("original calibration batch window exceeded")
        observed: dict[str, CalibrationObservation] = {}
        completed: dict[str, CalibrationBatch] = {}
        for batch in batches:
            deadline_check()
            if type(batch) is not CalibrationBatch:
                raise ValueError("original completed calibration batch required")
            _ref(batch.batch_ref)
            if batch.batch_ref in completed:
                raise ValueError("duplicate completed calibration batch identity")
            if type(batch.observations) is not tuple or len(batch.observations) > self._limit:
                raise ValueError("original observation window exceeded")
            for observation in batch.observations:
                deadline_check()
                if type(observation) is not CalibrationObservation:
                    raise ValueError("original calibration observation required")
                previous = observed.get(observation.source_ref)
                if previous is not None and not _same(previous, observation):
                    raise ValueError("changed duplicate calibration source identity")
                observed.setdefault(observation.source_ref, observation)
                if len(observed) > self._limit:
                    raise ValueError("original observation window exceeded")
            completed[batch.batch_ref] = batch
        deadline_check()
        self._observed, self._batches = observed, completed

    def _remaining(self, deadline_ns: int) -> float:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("original absolute monotonic deadline required")
        remaining = deadline_ns - self._clock.monotonic_ns()
        if remaining <= 0:
            raise TimeoutError("calibration deadline expired")
        return remaining / NS_PER_S

    def _candidate(
        self, observations: tuple[CalibrationObservation, ...]
    ) -> tuple[dict[str, CalibrationObservation], tuple[_SeriesKey, ...]]:
        if type(observations) is not tuple or len(observations) > self._limit:
            raise ValueError("bounded original observation tuple required")
        if len(self._batches) >= self._limit:
            raise ValueError("original calibration batch window exceeded")
        candidate = dict(self._observed)
        affected: dict[_SeriesKey, None] = {}
        for observation in observations:
            if type(observation) is not CalibrationObservation:
                raise ValueError("original calibration observation required")
            previous = candidate.get(observation.source_ref)
            if previous is not None:
                if not _same(previous, observation):
                    raise ValueError("changed duplicate calibration source identity")
                continue
            candidate[observation.source_ref] = observation
            if _exclusion(observation) is None:
                affected[_key(observation)] = None
        if len(candidate) > self._limit:
            raise ValueError("original observation window exceeded")
        return candidate, tuple(affected)

    async def _updates(
        self,
        candidate: dict[str, CalibrationObservation],
        affected: tuple[_SeriesKey, ...],
        deadline_ns: int,
    ) -> tuple[CalibrationUpdate, ...]:
        updates: list[CalibrationUpdate] = []
        for kind, bucket, version in affected:
            originals = tuple(
                observation
                for observation in candidate.values()
                if _key(observation) == (kind, bucket, version) and _exclusion(observation) is None
            )
            series = CalibrationSeries(
                kind, bucket, version, originals, tuple(row.residual_bps for row in originals)
            )
            bound = None
            reason = CalibrationReason.TOO_FEW_FILLS
            if len(originals) >= self._thresholds.min_fills:
                bound = await self._bounds.ucb95(series, deadline_ns=deadline_ns)
                if bound is not None and type(bound) is not MeanResidualBound:
                    raise ValueError("original LE1 bound record or explicit unknown required")
                reason = (
                    CalibrationReason.BOUND_UNAVAILABLE
                    if bound is None
                    else CalibrationReason.CALIBRATED
                )
            haircut = (
                None
                if reason is CalibrationReason.BOUND_UNAVAILABLE
                else haircut_bps(
                    len(originals), None if bound is None else bound.upper_bps, self._thresholds
                )
            )
            label = CalibrationLabel.UNCALIBRATED
            if haircut is not None:
                label = (
                    CalibrationLabel.CALIBRATED_PRELIVE
                    if kind is ReferenceKind.PRELIVE_BOOK_WALK
                    else CalibrationLabel.CALIBRATED_LIVE
                )
            updates.append(CalibrationUpdate(series, bound, haircut, label, reason))
        return tuple(updates)

    async def _install_after_ack(
        self,
        batch: CalibrationBatch,
        candidate: dict[str, CalibrationObservation],
        deadline_ns: int,
    ) -> None:
        await self._sink.exec_step(batch, deadline_ns=deadline_ns)
        # No await or late clock refusal between durable ACK and installation.
        self._observed = candidate
        self._batches[batch.batch_ref] = batch

    async def _commit(
        self,
        batch: CalibrationBatch,
        candidate: dict[str, CalibrationObservation],
        deadline_ns: int,
    ) -> None:
        async with asyncio.timeout(self._remaining(deadline_ns)):
            # Timeout/cancellation settles this same original write and its
            # local installation before propagating the caller's interruption.
            await self._settle(
                asyncio.create_task(self._install_after_ack(batch, candidate, deadline_ns))
            )

    @staticmethod
    async def _settle(task: asyncio.Task[None]) -> None:
        cancelled: asyncio.CancelledError | None = None
        while True:
            try:
                await asyncio.shield(task)
                break
            except asyncio.CancelledError as error:
                if task.cancelled():
                    raise
                cancelled = error if cancelled is None else cancelled
            except BaseException as error:
                if cancelled is not None:
                    raise BaseExceptionGroup(
                        "calibration cancellation and original writer failure", [cancelled, error]
                    ) from None
                raise
        if cancelled is not None:
            raise cancelled

    async def consume(
        self,
        batch_ref: str,
        observations: tuple[CalibrationObservation, ...],
        *,
        deadline_ns: int,
    ) -> CalibrationBatch:
        _ref(batch_ref)
        if type(observations) is not tuple or any(
            type(row) is not CalibrationObservation for row in observations
        ):
            raise ValueError("original calibration observation tuple required")
        existing = self._batches.get(batch_ref)
        if existing is not None:
            if len(existing.observations) != len(observations) or any(
                not _same(left, right)
                for left, right in zip(existing.observations, observations, strict=True)
            ):
                raise ValueError("changed duplicate calibration batch identity")
            # A completed original request replays before any deadline/LE1 work.
            return existing
        if self._busy:
            raise RuntimeError("calibration batch already owned by another operation")
        candidate, affected = self._candidate(observations)
        self._busy = True
        try:
            async with asyncio.timeout(self._remaining(deadline_ns)):
                updates = await self._updates(candidate, affected, deadline_ns)
            exclusions = tuple(
                CalibrationExclusion(row.source_ref, reason)
                for row in observations
                if (reason := _exclusion(row)) is not None
            )
            batch = CalibrationBatch(batch_ref, observations, updates, exclusions)
            await self._settle(asyncio.create_task(self._commit(batch, candidate, deadline_ns)))
            return batch
        finally:
            self._busy = False
