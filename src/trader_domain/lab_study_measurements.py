"""Bounded study-task DATA; no trial, financial or source authority is granted."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import Field, StrictStr

from trader_domain.canonical_json import canonical_bytes
from trader_domain.cost_model import CostPolicy  # noqa: TC001 -- Pydantic resolves the original field type at runtime.
from trader_domain.lab_batch import RegisteredBatch  # noqa: TC001 -- Pydantic resolves the original field type at runtime.
from trader_domain.lab_ledger import MAX_GRID_POINTS, FailedTrial
from trader_domain.lab_result_document import (
    FailedOutcomeBinding,
    OutcomeBinding,
    SealedOutcomeBinding,
)
from trader_domain.lab_retune_source import restore_retune_source
from trader_domain.lab_spec import RegistrationSource, TimeWindow  # noqa: TC001 -- Native dataclass and Pydantic fields resolve these original types.
from trader_domain.lab_splits import CpcvDesign, CpcvSpec  # noqa: TC001 -- Pydantic runtime field types.
from trader_domain.lab_stats import MAX_DRAWS, MAX_SERIES, BootstrapEstimate, CandidateBlocks
from trader_domain.lab_vocab import INT64_MAX, MAX_REF_CHARS, CodeVersion, LabModel, Nanoseconds
from trader_domain.learn_records import ExactRatio, LearningRawDecimal  # noqa: TC001 -- Pydantic runtime field types.
from trader_domain.risk_records import Sha256Hex  # noqa: TC001 -- Pydantic runtime field type.

if TYPE_CHECKING:
    from collections.abc import Callable


class RetuneMeasurementError(ValueError):
    """Original inputs do not belong to the same registered numerical study."""


def _count(name: str, value: int, minimum: int, maximum: int) -> None:
    if type(value) is not int or not minimum <= value <= maximum:
        raise RetuneMeasurementError(f"{name} must be an integer in {minimum}..{maximum}")


def _reference(name: str, value: str) -> None:
    if type(value) is not str or not value or value != value.strip() or len(value) > MAX_REF_CHARS:
        raise RetuneMeasurementError(f"{name} is an explicit bounded original reference")


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneBootstrapPolicy:
    draws: int
    alpha: Decimal
    min_block_length: int
    max_block_length: int
    purpose: str
    max_observations: int

    def __post_init__(self) -> None:
        _count("draws", self.draws, 1, MAX_DRAWS)
        _count("min_block_length", self.min_block_length, 1, MAX_SERIES)
        _count("max_block_length", self.max_block_length, self.min_block_length, MAX_SERIES)
        _count("max_observations", self.max_observations, 1, MAX_SERIES)
        if (
            type(self.alpha) is not Decimal
            or not self.alpha.is_finite()
            or not Decimal(0) < self.alpha < Decimal(1)
        ):
            raise RetuneMeasurementError("bootstrap alpha lies in (0,1)")
        _reference("purpose", self.purpose)


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneReplayCoverage:
    window: TimeWindow
    through_ns: int
    source: RegistrationSource

    def __post_init__(self) -> None:
        _count("through_ns", self.through_ns, 0, INT64_MAX)


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneUnavailable:
    component: Literal["CPCV", "PAIRED", "BLOCKS"]
    reason: str


Positive = Annotated[Nanoseconds, Field(gt=0)]


class StudyMeasurementSpec(LabModel):
    format: Literal["P15_STUDY_MEASUREMENTS_SPEC_V1"] = "P15_STUDY_MEASUREMENTS_SPEC_V1"
    batch: RegisteredBatch
    measurement_code_version: CodeVersion


class StudyMeasurementAllocation(LabModel):
    max_bundle_bytes: Positive
    max_total_bundle_bytes: Positive
    max_records_per_bundle: Positive
    max_total_records: Positive
    max_finance_wire_bytes: Positive
    max_total_finance_wire_bytes: Positive
    max_total_finance_snapshots: Positive
    max_episode_references: Positive
    max_fold_cells: Positive
    max_cpcv_paths: Positive
    max_shortfall_source_bytes: Positive
    max_bootstrap_draws: Positive
    max_resampled_points: Positive
    max_projection_bytes: Positive


class StudyEpisodeRef(LabModel):
    job: Sha256Hex
    sequence: Nanoseconds


class StudySealedJobInput(LabModel):
    kind: Literal["SEALED_JOB_INPUT"] = "SEALED_JOB_INPUT"
    job: Sha256Hex
    seal_sha256: Sha256Hex
    bundle_wire: StrictStr
    finance_wire: StrictStr | None


class StudyFoldGroupInput(LabModel):
    fold_index: Nanoseconds
    group_index: Nanoseconds
    coverage: RetuneReplayCoverage
    episodes: tuple[StudyEpisodeRef, ...]


class StudyPairInput(LabModel):
    variant: StudyEpisodeRef
    status_quo: StudyEpisodeRef


class StudyPairedInput(LabModel):
    registration: RegistrationSource
    variant_role_ref: StrictStr
    status_quo_role_ref: StrictStr
    coverage: RetuneReplayCoverage
    pairs: tuple[StudyPairInput, ...]


class StudyCandidateInput(LabModel):
    job: Sha256Hex
    coverage: RetuneReplayCoverage | None
    episodes: tuple[StudyEpisodeRef, ...]
    fold_groups: tuple[StudyFoldGroupInput, ...]
    paired: StudyPairedInput | None


class StudyMeasurementInput(LabModel):
    format: Literal["P15_STUDY_MEASUREMENTS_INPUT_V1"] = "P15_STUDY_MEASUREMENTS_INPUT_V1"
    subject_sha256: Sha256Hex
    outcomes: Annotated[
        tuple[StudySealedJobInput | FailedTrial, ...], Field(max_length=MAX_GRID_POINTS)
    ]
    sources: Annotated[tuple[StudyCandidateInput, ...], Field(max_length=MAX_GRID_POINTS)]
    cpcv_policy: CpcvSpec
    cscv_windows: tuple[TimeWindow, ...]
    bootstrap_policy: RetuneBootstrapPolicy
    cost_policy: CostPolicy
    allocation: StudyMeasurementAllocation


class StudySourceUnavailable(LabModel):
    job: Sha256Hex
    sequence: Nanoseconds | None
    component: Literal["SHORTFALL", "CANDIDATE", "FOLD_GROUP", "PAIRED"]
    reason: StrictStr


class CompiledShortfallSource(LabModel):
    ref: StudyEpisodeRef
    source_wire: StrictStr


class StudyCandidateMeasurement(LabModel):
    binding: SealedOutcomeBinding
    path_means: tuple[LearningRawDecimal | None, ...]
    j: LearningRawDecimal | None
    paired_differences: tuple[ExactRatio, ...]
    paired: BootstrapEstimate | None
    blocks: CandidateBlocks | None
    unavailable: tuple[RetuneUnavailable, ...]


class StudyMeasurementsProjection(LabModel):
    design: CpcvDesign | None
    candidates: tuple[StudyCandidateMeasurement | FailedOutcomeBinding, ...]
    source_unavailable: tuple[StudySourceUnavailable, ...]
    compiled_sources: tuple[CompiledShortfallSource, ...]


class StudyMeasurementSeal(LabModel):
    format: Literal["P15_STUDY_MEASUREMENTS_SEAL_V1"] = "P15_STUDY_MEASUREMENTS_SEAL_V1"
    subject_sha256: Sha256Hex
    recipe_sha256: Sha256Hex
    payload_sha256: Sha256Hex
    sha256: Sha256Hex


class StudyMeasurementDelivery(LabModel):
    format: Literal["P15_STUDY_MEASUREMENTS_DELIVERY_V1"] = "P15_STUDY_MEASUREMENTS_DELIVERY_V1"
    batch_id: Sha256Hex
    subject_sha256: Sha256Hex
    recipe_sha256: Sha256Hex
    outcomes: tuple[OutcomeBinding, ...]
    measurement: StudyMeasurementsProjection
    seal: StudyMeasurementSeal


def _limit(value: int, bound: int, reason: str) -> None:
    if value > bound:
        raise RetuneMeasurementError(reason)


def _decode[T: LabModel](data: bytes, kind: type[T], maximum: int, digest: str | None) -> T:
    if (
        type(data) is not bytes
        or type(maximum) is not int
        or maximum <= 0
        or not data
        or len(data) > maximum
    ):
        raise RetuneMeasurementError("STUDY_EXTERNAL_BYTE_ALLOCATION_EXHAUSTED")
    if digest is not None and hashlib.sha256(data).hexdigest() != digest:
        raise RetuneMeasurementError("STUDY_EXTERNAL_HASH_MISMATCH")
    result = kind.from_bytes(data)
    if result.canonical_bytes() != data:
        raise RetuneMeasurementError("STUDY_CANONICAL_BYTES_REQUIRED")
    return result


def decode_study_measurement_spec(
    data: bytes, *, expected_sha256: str, max_bytes: int, max_jobs: int
) -> StudyMeasurementSpec:
    spec = _decode(data, StudyMeasurementSpec, max_bytes, expected_sha256)
    _count("max_jobs", max_jobs, 1, MAX_GRID_POINTS)
    _limit(len(spec.batch.jobs), max_jobs, "STUDY_JOB_ALLOCATION_EXHAUSTED")
    return spec


def study_outcome_bindings(packet: StudyMeasurementInput) -> tuple[OutcomeBinding, ...]:
    return tuple(
        FailedOutcomeBinding(job=row.job.digest(), outcome=row.outcome, reason=row.reason)
        if isinstance(row, FailedTrial)
        else SealedOutcomeBinding(job=row.job, seal=row.seal_sha256)
        for row in packet.outcomes
    )


def require_study_measurement_input(
    spec: StudyMeasurementSpec, packet: StudyMeasurementInput, *, checkpoint: Callable[[], None]
) -> None:
    checkpoint()
    if packet.subject_sha256 != spec.digest():
        raise RetuneMeasurementError("STUDY_SUBJECT_BINDING_MISMATCH")
    jobs = tuple(row.digest() for row in spec.batch.jobs)
    actual = tuple(
        row.job.digest() if isinstance(row, FailedTrial) else row.job for row in packet.outcomes
    )
    if actual != jobs:
        raise RetuneMeasurementError("STUDY_FULL_ORDERED_ROSTER_REQUIRED")
    source_jobs = tuple(row.job for row in packet.sources)
    if len(set(source_jobs)) != len(source_jobs) or set(source_jobs) - set(jobs):
        raise RetuneMeasurementError("STUDY_SOURCE_ROSTER_MISMATCH")
    allocation = packet.allocation
    bundle_bytes = finance_bytes = records = references = cells = pairs = 0
    for row in packet.outcomes:
        checkpoint()
        if isinstance(row, FailedTrial):
            continue
        size = len(row.bundle_wire.encode("utf-8"))
        _limit(size, allocation.max_bundle_bytes, "STUDY_BUNDLE_BYTE_ALLOCATION_EXHAUSTED")
        bundle_bytes += size
        count = max(0, row.bundle_wire.count("\n") - 3)
        _limit(count, allocation.max_records_per_bundle, "STUDY_RECORD_ALLOCATION_EXHAUSTED")
        records += count
        size = 0 if row.finance_wire is None else len(row.finance_wire.encode("utf-8"))
        _limit(size, allocation.max_finance_wire_bytes, "STUDY_FINANCE_BYTE_ALLOCATION_EXHAUSTED")
        finance_bytes += size
    for source in packet.sources:
        checkpoint()
        cells += len(source.fold_groups)
        refs = list(source.episodes)
        refs.extend(ref for cell in source.fold_groups for ref in cell.episodes)
        if source.paired is not None:
            pairs += len(source.paired.pairs)
            refs.extend(
                ref for pair in source.paired.pairs for ref in (pair.variant, pair.status_quo)
            )
        if any(ref.job not in jobs for ref in refs):
            raise RetuneMeasurementError("STUDY_EPISODE_JOB_REFERENCE_MISMATCH")
        references += len(refs)
    _limit(bundle_bytes, allocation.max_total_bundle_bytes, "STUDY_TOTAL_BUNDLE_BYTES_EXHAUSTED")
    _limit(
        finance_bytes,
        allocation.max_total_finance_wire_bytes,
        "STUDY_TOTAL_FINANCE_BYTES_EXHAUSTED",
    )
    _limit(records, allocation.max_total_records, "STUDY_TOTAL_RECORDS_EXHAUSTED")
    _limit(
        references,
        allocation.max_episode_references,
        "STUDY_EPISODE_REFERENCE_ALLOCATION_EXHAUSTED",
    )
    _limit(cells, allocation.max_fold_cells, "STUDY_FOLD_ALLOCATION_EXHAUSTED")
    _limit(
        packet.bootstrap_policy.draws,
        allocation.max_bootstrap_draws,
        "STUDY_DRAW_ALLOCATION_EXHAUSTED",
    )
    _limit(
        pairs * packet.bootstrap_policy.draws,
        allocation.max_resampled_points,
        "STUDY_RESAMPLE_ALLOCATION_EXHAUSTED",
    )


def decode_study_measurement_input(
    data: bytes,
    *,
    spec: StudyMeasurementSpec,
    expected_sha256: str,
    max_bytes: int,
    checkpoint: Callable[[], None],
) -> StudyMeasurementInput:
    packet = _decode(data, StudyMeasurementInput, max_bytes, expected_sha256)
    require_study_measurement_input(spec, packet, checkpoint=checkpoint)
    return packet


def _delivery_payload(
    spec: StudyMeasurementSpec, packet: StudyMeasurementInput, result: StudyMeasurementsProjection
) -> bytes:

    return canonical_bytes(
        {
            "batch_id": spec.batch.batch_id,
            "outcomes": tuple(
                row.model_dump(mode="python") for row in study_outcome_bindings(packet)
            ),
            "measurement": result.model_dump(mode="python"),
        }
    )


def build_study_measurement_delivery(
    spec: StudyMeasurementSpec,
    packet: StudyMeasurementInput,
    result: StudyMeasurementsProjection,
    *,
    max_bytes: int,
) -> StudyMeasurementDelivery:
    payload = _delivery_payload(spec, packet, result)
    subject, recipe = spec.canonical_bytes(), packet.canonical_bytes()
    seal = StudyMeasurementSeal(
        subject_sha256=spec.digest(),
        recipe_sha256=packet.digest(),
        payload_sha256=hashlib.sha256(payload).hexdigest(),
        sha256=hashlib.sha256(
            b"lab-study-measurements-v1\n" + subject + b"\n" + recipe + b"\n" + payload
        ).hexdigest(),
    )
    delivery = StudyMeasurementDelivery(
        batch_id=spec.batch.batch_id,
        subject_sha256=spec.digest(),
        recipe_sha256=packet.digest(),
        outcomes=study_outcome_bindings(packet),
        measurement=result,
        seal=seal,
    )
    _limit(
        len(result.canonical_bytes()),
        packet.allocation.max_projection_bytes,
        "STUDY_PROJECTION_BYTES_EXHAUSTED",
    )
    _limit(len(delivery.canonical_bytes()) + 1, max_bytes, "STUDY_DELIVERY_BYTES_EXHAUSTED")
    return delivery


def decode_study_measurement_delivery(
    data: bytes, *, spec: StudyMeasurementSpec, packet: StudyMeasurementInput, max_bytes: int
) -> StudyMeasurementDelivery:
    delivered = _decode(data, StudyMeasurementDelivery, max_bytes, None)
    _require_received_projection(spec, packet, delivered.measurement)
    expected = build_study_measurement_delivery(
        spec, packet, delivered.measurement, max_bytes=max_bytes
    )
    if delivered != expected:
        raise RetuneMeasurementError("STUDY_DELIVERY_SEAL_OR_BINDING_MISMATCH")
    return delivered


def _require_received_projection(
    spec: StudyMeasurementSpec, packet: StudyMeasurementInput, result: StudyMeasurementsProjection
) -> None:
    """Check external result bindings without recomputing statistical values."""
    bindings = {row.job: row for row in study_outcome_bindings(packet)}
    jobs = {job.trial_ref: job.digest() for job in spec.batch.jobs}
    order = (
        () if spec.batch.source is None else restore_retune_source(spec.batch).plan.candidate_ids
    )
    expected = tuple(bindings[jobs[ref]] for ref in order)
    actual = tuple(
        row if isinstance(row, FailedOutcomeBinding) else row.binding for row in result.candidates
    )
    if actual != expected[: len(actual)] or len(actual) > len(expected):
        raise RetuneMeasurementError("STUDY_MEASURED_PREFIX_BINDING_MISMATCH")
    if result.design is None:
        if result.candidates:
            raise RetuneMeasurementError("STUDY_UNSTARTED_DESIGN_HAS_NO_MEASURED_CANDIDATES")
    elif (
        result.design.window != spec.batch.registration.experiment.window
        or result.design.policy != packet.cpcv_policy
    ):
        raise RetuneMeasurementError("STUDY_MEASUREMENT_DESIGN_BINDING_MISMATCH")
    keys = tuple((row.ref.job, row.ref.sequence) for row in result.compiled_sources)
    if len(set(keys)) != len(keys) or any(
        not isinstance(bindings.get(job), SealedOutcomeBinding) for job, _ in keys
    ):
        raise RetuneMeasurementError("STUDY_COMPILED_SOURCE_BINDING_MISMATCH")
    for row in result.compiled_sources:
        _limit(
            len(row.source_wire.encode("utf-8")),
            packet.allocation.max_shortfall_source_bytes,
            "STUDY_COMPILED_SOURCE_BYTES_EXHAUSTED",
        )
    if any(row.job not in bindings for row in result.source_unavailable):
        raise RetuneMeasurementError("STUDY_MISSING_SOURCE_BINDING_MISMATCH")
