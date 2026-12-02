"""Original fill-calibration DATA shared by P13 and the original LE6 writer.

The declarations retain their original constructors and financial facts. This
module computes no new statistic, CUSUM step, activation or lowering decision.
The codec retains Decimal representation, source order and unknown values.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal
from enum import StrEnum

from pydantic import TypeAdapter

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.fill_calibration import (
    CalibBucket,
    CalibrationLabel,
    calibration_bound_bps,
    signed_residual_bps,
)
from trader_domain.paper_readiness import MAX_EXCHANGE_MS
from trader_domain.paper_results import PaperResultQuality
from trader_domain.risk_intent import IntentOrigin, RiskBook


class ReferenceKind(StrEnum):
    PRELIVE_BOOK_WALK = "PRELIVE_BOOK_WALK"
    LIVE_TWIN = "LIVE_TWIN"


class CalibrationReason(StrEnum):
    CALIBRATED = "CALIBRATED"
    TOO_FEW_FILLS = "TOO_FEW_FILLS"
    BOUND_UNAVAILABLE = "BOUND_UNAVAILABLE"
    MANUAL = "MANUAL"
    UNKNOWN = "UNKNOWN"
    INCOMPLETE = "INCOMPLETE"
    HYPOTHETICAL = "HYPOTHETICAL"
    WRONG_BOOK = "WRONG_BOOK"


def calibration_reference(value: str) -> None:
    if type(value) is not str or not value:
        raise ValueError("original nonempty exact string reference required")


@dataclass(frozen=True, slots=True)
class CalibrationObservation:
    """Original reference identity and source facts; no inferred/default quality."""

    source_ref: str
    reference_kind: ReferenceKind
    bucket: CalibBucket
    cost_model_version: str
    exchange_ms: int
    reference_cost_bps: Decimal
    model_cost_bps: Decimal
    origin: IntentOrigin
    book: RiskBook
    quality: PaperResultQuality
    hypothetical: bool

    def __post_init__(self) -> None:
        calibration_reference(self.source_ref)
        calibration_reference(self.cost_model_version)
        if type(self.reference_kind) is not ReferenceKind or type(self.bucket) is not CalibBucket:
            raise ValueError("original reference kind and calibration bucket required")
        if type(self.exchange_ms) is not int or not 0 <= self.exchange_ms <= MAX_EXCHANGE_MS:
            raise ValueError("original exchange milliseconds required")
        if type(self.origin) is not IntentOrigin or type(self.book) is not RiskBook:
            raise ValueError("original intent origin and book required")
        if type(self.quality) is not PaperResultQuality or type(self.hypothetical) is not bool:
            raise ValueError("original quality and hypothetical fact required")
        signed_residual_bps(self.reference_cost_bps, self.model_cost_bps)

    @property
    def residual_bps(self) -> Decimal:
        return signed_residual_bps(self.reference_cost_bps, self.model_cost_bps)


@dataclass(frozen=True, slots=True)
class CalibrationSeries:
    reference_kind: ReferenceKind
    bucket: CalibBucket
    cost_model_version: str
    observations: tuple[CalibrationObservation, ...]
    residuals_bps: tuple[Decimal, ...]


@dataclass(frozen=True, slots=True)
class MeanResidualBound:
    """LE1's original bound reference and upper 95% bound; no formula here."""

    ref: str
    upper_bps: Decimal

    def __post_init__(self) -> None:
        calibration_reference(self.ref)
        calibration_bound_bps(self.upper_bps)


@dataclass(frozen=True, slots=True)
class CalibrationUpdate:
    series: CalibrationSeries
    bound: MeanResidualBound | None
    haircut_bps: Decimal | None
    label: CalibrationLabel
    reason: CalibrationReason


@dataclass(frozen=True, slots=True)
class CalibrationExclusion:
    source_ref: str
    reason: CalibrationReason


@dataclass(frozen=True, slots=True)
class CalibrationBatch:
    batch_ref: str
    observations: tuple[CalibrationObservation, ...]
    updates: tuple[CalibrationUpdate, ...]
    exclusions: tuple[CalibrationExclusion, ...]


def calibration_exclusion(observation: CalibrationObservation) -> CalibrationReason | None:
    if observation.origin is IntentOrigin.MANUAL:
        return CalibrationReason.MANUAL
    if observation.hypothetical:
        return CalibrationReason.HYPOTHETICAL
    if observation.quality is PaperResultQuality.UNKNOWN:
        return CalibrationReason.UNKNOWN
    if observation.quality is PaperResultQuality.INCOMPLETE:
        return CalibrationReason.INCOMPLETE
    expected = (
        RiskBook.PAPER
        if observation.reference_kind is ReferenceKind.PRELIVE_BOOK_WALK
        else RiskBook.LIVE
    )
    return None if observation.book is expected else CalibrationReason.WRONG_BOOK


_WIRE: TypeAdapter[CalibrationBatch] = TypeAdapter(CalibrationBatch)


def _byte_bound(max_bytes: int) -> None:
    if type(max_bytes) is not int or max_bytes <= 0:
        raise ValueError("an explicit positive original calibration wire bound is required")


def _finite_decimals(value: object) -> None:
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("finite calibration Decimal data required")
    elif isinstance(value, dict):
        for item in value.values():
            _finite_decimals(item)
    elif isinstance(value, list | tuple):
        for item in value:
            _finite_decimals(item)


def encode_calibration_batch(batch: CalibrationBatch, *, max_bytes: int) -> bytes:
    """Encode the original records; no numeric transformation or missing-value fill."""
    _byte_bound(max_bytes)
    if type(batch) is not CalibrationBatch:
        raise TypeError("the original calibration batch is required")
    # Original constructors validate market inputs. Their exact derived residual
    # can exceed exchange input precision; retain it as finite Decimal DATA.
    _finite_decimals(asdict(batch))
    raw = canonical_bytes(_WIRE.dump_python(batch, mode="json", warnings="error"))
    if len(raw) > max_bytes:
        raise ValueError("original calibration batch exceeds the supplied wire bound")
    return raw


def decode_calibration_batch(raw: bytes, *, max_bytes: int) -> CalibrationBatch:
    """Validate a bounded external native record without rerunning calibration."""
    _byte_bound(max_bytes)
    if type(raw) is not bytes or not 0 < len(raw) <= max_bytes:
        raise ValueError("bounded original calibration bytes required")
    if canonical_bytes(loads_strict(raw)) != raw:
        raise ValueError("canonical original calibration bytes required")
    batch = _WIRE.validate_json(raw, strict=True)
    if encode_calibration_batch(batch, max_bytes=max_bytes) != raw:
        raise ValueError("original calibration wire fields and numeric text must be retained")
    return batch
