"""Assemble original sealed episode sources and run the existing study kernels once."""

from __future__ import annotations

from asyncio import CancelledError
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader_domain.canonical_json import loads_strict
from trader_domain.lab_bundle import JobBundle, decode_bundle
from trader_domain.lab_ledger import FailedTrial
from trader_domain.lab_records import FinancialEpisodeRecord
from trader_domain.lab_result_document import FailedOutcomeBinding, SealedOutcomeBinding
from trader_domain.lab_retune_source import RetuneRuntimeError, restore_retune_source
from trader_domain.lab_splits import cpcv_design
from trader_domain.lab_study_measurements import (
    CompiledShortfallSource,
    RetuneMeasurementError,
    StudyCandidateInput,
    StudyCandidateMeasurement,
    StudyEpisodeRef,
    StudyMeasurementInput,
    StudyMeasurementSpec,
    StudyMeasurementsProjection,
    StudySourceUnavailable,
    require_study_measurement_input,
)
from trader_domain.native_wire import decode_native_wire
from trader_lab.finance import ReferenceFinanceSnapshot
from trader_lab.retune_measurements import (
    RetuneCandidateMeasurements,
    RetuneCandidateSources,
    RetuneEpisodeSources,
    RetuneFoldGroup,
    RetuneMeasurementCancelledError,
    RetuneMeasurements,
    RetuneMeasurementStoppedError,
    RetunePair,
    RetunePairedSources,
    SourceOutcome,
    measure_retune_study,
)
from trader_lab.shortfall_capture import compile_report_shortfall

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.lab_splits import CpcvDesign
    from trader_domain.lab_study_measurements import StudyMeasurementAllocation, StudySealedJobInput
    from trader_lab.report_source import ReportShortfallSource


class StudyMeasurementCancelledError(CancelledError):
    def __init__(
        self,
        result: StudyMeasurementsProjection,
        *,
        admitted_result: StudyMeasurementsProjection | None = None,
        pending_result: StudyMeasurementsProjection | None = None,
    ) -> None:
        super().__init__("study measurement cancelled")
        self.result = result
        self.admitted_result, self.pending_result = admitted_result, pending_result


class StudyMeasurementStoppedError(RuntimeError):
    """Actual retained DATA and bounded publication eligibility remain distinct."""

    def __init__(
        self,
        result: StudyMeasurementsProjection,
        *,
        admitted_result: StudyMeasurementsProjection | None = None,
        pending_result: StudyMeasurementsProjection | None = None,
    ) -> None:
        super().__init__("study measurement stopped")
        self.result = result
        self.admitted_result, self.pending_result = admitted_result, pending_result


@dataclass(slots=True)
class _ProjectionAdmission:
    maximum: int
    result: StudyMeasurementsProjection | None = None
    admitted_result: StudyMeasurementsProjection | None = None
    pending_result: StudyMeasurementsProjection | None = None

    def retain(self, result: StudyMeasurementsProjection) -> bool:
        """Retain actual DATA before deciding whether these exact bytes may be published."""
        self.result = result
        if len(result.canonical_bytes()) <= self.maximum:
            self.admitted_result, self.pending_result = result, None
            return True
        self.pending_result = result
        return False

    def admit(self, result: StudyMeasurementsProjection) -> None:
        if not self.retain(result):
            raise StudyMeasurementStoppedError(
                result, admitted_result=self.admitted_result, pending_result=self.pending_result
            )


def _retained_error(
    kind: type[StudyMeasurementCancelledError | StudyMeasurementStoppedError],
    admission: _ProjectionAdmission,
    result: StudyMeasurementsProjection,
) -> StudyMeasurementCancelledError | StudyMeasurementStoppedError:
    admission.retain(result)
    return kind(
        result, admitted_result=admission.admitted_result, pending_result=admission.pending_result
    )


def _key(ref: StudyEpisodeRef) -> tuple[str, int]:
    return ref.job, ref.sequence


def _decode_bundle(row: StudySealedJobInput, allocation: StudyMeasurementAllocation) -> JobBundle:
    try:
        return decode_bundle(
            row.bundle_wire.encode("utf-8"),
            max_bytes=allocation.max_bundle_bytes,
            max_records=allocation.max_records_per_bundle,
        )
    except (TypeError, ValueError) as error:
        raise RetuneMeasurementError("STUDY_ORIGINAL_BUNDLE_DECODE_REFUSED") from error


def _decode_finance(wire: str | None, maximum: int) -> tuple[ReferenceFinanceSnapshot, ...]:
    if wire is None:
        return ()
    try:
        shape = loads_strict(wire.encode("utf-8"))
    except (TypeError, ValueError) as error:
        raise RetuneMeasurementError("STUDY_ORIGINAL_FINANCE_WIRE_REFUSED") from error
    if type(shape) is not list:
        raise RetuneMeasurementError("STUDY_ORIGINAL_FINANCE_WIRE_REFUSED")
    if len(shape) > maximum:
        raise RetuneMeasurementError("STUDY_FINANCE_SNAPSHOT_ALLOCATION_EXHAUSTED")
    try:
        return decode_native_wire(TypeAdapter(tuple[ReferenceFinanceSnapshot, ...]), wire)
    except (TypeError, ValueError) as error:
        raise RetuneMeasurementError("STUDY_ORIGINAL_FINANCE_WIRE_REFUSED") from error


@dataclass(slots=True)
class _Assembly:
    spec: StudyMeasurementSpec
    packet: StudyMeasurementInput
    checkpoint: Callable[[], None]
    admission: _ProjectionAdmission
    records: dict[tuple[str, int], FinancialEpisodeRecord] = field(default_factory=dict)
    snapshots: dict[str, tuple[ReferenceFinanceSnapshot, ...]] = field(default_factory=dict)
    compiled: dict[tuple[str, int], ReportShortfallSource | None] = field(default_factory=dict)
    cache: list[CompiledShortfallSource] = field(default_factory=list)
    missing: list[StudySourceUnavailable] = field(default_factory=list)

    def unavailable(self, ref: StudyEpisodeRef, reason: str) -> None:
        self.missing_rows(
            (
                StudySourceUnavailable(
                    job=ref.job, sequence=ref.sequence, component="SHORTFALL", reason=reason
                ),
            )
        )

    def missing_rows(self, rows: tuple[StudySourceUnavailable, ...]) -> None:
        """Already-completed missing facts are all retained, including overflow debt."""
        overflow = False
        for row in rows:
            self.missing.append(row)
            if not self.admission.retain(self.projection(None)):
                overflow = True
        if overflow:
            raise _retained_error(
                StudyMeasurementStoppedError, self.admission, self.projection(None)
            )

    def load(self) -> tuple[SourceOutcome, ...]:
        allocation = self.packet.allocation
        outcomes: list[SourceOutcome] = []
        total_snapshots = 0
        for job, row in zip(self.spec.batch.jobs, self.packet.outcomes, strict=True):
            self.checkpoint()
            if isinstance(row, FailedTrial):
                if row.job != job:
                    raise RetuneMeasurementError("STUDY_FAILED_JOB_MISMATCH")
                outcomes.append(row)
                continue
            bundle = _decode_bundle(row, allocation)
            if bundle.job != job or bundle.seal.sha256 != row.seal_sha256:
                raise RetuneMeasurementError("STUDY_ORIGINAL_BUNDLE_BINDING_MISMATCH")
            outcomes.append(bundle)
            snapshots = _decode_finance(
                row.finance_wire, allocation.max_total_finance_snapshots - total_snapshots
            )
            total_snapshots += len(snapshots)
            if total_snapshots > allocation.max_total_finance_snapshots:
                raise RetuneMeasurementError("STUDY_FINANCE_SNAPSHOT_ALLOCATION_EXHAUSTED")
            if len({snapshot.profile for snapshot in snapshots}) != len(snapshots):
                raise RetuneMeasurementError("STUDY_DUPLICATE_FINANCE_PROFILE")
            self.snapshots[row.job] = snapshots
            for record in bundle.records:
                if isinstance(record, FinancialEpisodeRecord):
                    key = row.job, record.sequence
                    if key in self.records or record.document.batch_id != self.spec.batch.batch_id:
                        raise RetuneMeasurementError("STUDY_ORIGINAL_EPISODE_BINDING_MISMATCH")
                    self.records[key] = record
        return tuple(outcomes)

    def refs(self, refs: tuple[StudyEpisodeRef, ...]) -> tuple[RetuneEpisodeSources, ...] | None:
        if len({_key(ref) for ref in refs}) != len(refs):
            raise RetuneMeasurementError("STUDY_DUPLICATE_EPISODE_REFERENCE")
        if any(_key(ref) not in self.records for ref in refs):
            raise RetuneMeasurementError("STUDY_EPISODE_RECORD_REFERENCE_MISMATCH")
        if any(self.compiled.get(_key(ref)) is None for ref in refs):
            return None
        result = []
        for ref in refs:
            source = self.compiled[_key(ref)]
            if source is None:
                raise RetuneMeasurementError("STUDY_UNAVAILABLE_SOURCE_WAS_NOT_RETAINED")
            result.append(RetuneEpisodeSources(record=self.records[_key(ref)], shortfall=source))
        return tuple(result)

    def validate_refs(self) -> None:
        for source in self.packet.sources:
            groups = (source.episodes, *(cell.episodes for cell in source.fold_groups))
            for refs in groups:
                if len({_key(ref) for ref in refs}) != len(refs) or any(
                    ref.job != source.job or _key(ref) not in self.records for ref in refs
                ):
                    raise RetuneMeasurementError("STUDY_CANDIDATE_RECORD_REFERENCE_MISMATCH")
            cells = tuple((cell.fold_index, cell.group_index) for cell in source.fold_groups)
            if len(set(cells)) != len(cells):
                raise RetuneMeasurementError("STUDY_DUPLICATE_FOLD_CELL")
            if source.paired is not None:
                pairs = tuple(
                    (_key(pair.variant), _key(pair.status_quo)) for pair in source.paired.pairs
                )
                if len(set(pairs)) != len(pairs) or any(
                    key not in self.records for pair in pairs for key in pair
                ):
                    raise RetuneMeasurementError("STUDY_PAIR_RECORD_REFERENCE_MISMATCH")

    def compile(self) -> None:
        for key, record in self.records.items():
            self.checkpoint()
            ref = StudyEpisodeRef(job=key[0], sequence=key[1])
            snapshots = tuple(
                row for row in self.snapshots[key[0]] if row.profile is record.document.profile
            )
            if not snapshots:
                self.compiled[key] = None
                self.unavailable(ref, "ORIGINAL_FINANCE_SNAPSHOT_UNAVAILABLE")
                continue
            snapshot = snapshots[0]
            entries = tuple(
                row
                for row in snapshot.episode_entries
                if row.native_order_id == record.document.original_risk.order_id
            )
            if len(entries) > 1:
                raise RetuneMeasurementError("STUDY_DUPLICATE_ACCEPTED_EPISODE_SOURCE")
            completed = compile_report_shortfall(
                record.document,
                snapshot,
                decision=entries[0] if entries else None,
                max_source_bytes=self.packet.allocation.max_shortfall_source_bytes,
                checkpoint=self.checkpoint,
            )
            self.compiled[key] = completed.source
            if completed.source is not None:
                self.cache.append(
                    CompiledShortfallSource(
                        ref=ref,
                        source_wire=completed.source.canonical_bytes().decode("ascii"),
                    )
                )
                self.admission.admit(self.projection(None))
            else:
                self.missing_rows(
                    tuple(
                        StudySourceUnavailable(
                            job=ref.job, sequence=ref.sequence, component="SHORTFALL", reason=reason
                        )
                        for reason in completed.missing
                    )
                )

    def candidate(self, source: StudyCandidateInput) -> RetuneCandidateSources | None:
        episodes = self.refs(source.episodes)
        if episodes is None:
            return None
        job = next(job for job in self.spec.batch.jobs if job.digest() == source.job)
        folds = []
        for cell in source.fold_groups:
            rows = self.refs(cell.episodes)
            if rows is not None:
                folds.append(
                    RetuneFoldGroup(
                        fold_index=cell.fold_index,
                        group_index=cell.group_index,
                        coverage=cell.coverage,
                        episodes=rows,
                    )
                )
        paired = None
        if source.paired is not None:
            pair_rows: list[RetunePair] = []
            for pair in source.paired.pairs:
                values = self.refs((pair.variant, pair.status_quo))
                if values is None:
                    break
                pair_rows.append(RetunePair(variant=values[0], status_quo=values[1]))
            else:
                paired = RetunePairedSources(
                    registration=source.paired.registration,
                    variant_role_ref=source.paired.variant_role_ref,
                    status_quo_role_ref=source.paired.status_quo_role_ref,
                    coverage=source.paired.coverage,
                    pairs=tuple(pair_rows),
                )
        return RetuneCandidateSources(
            job=job,
            coverage=source.coverage,
            episodes=episodes,
            fold_groups=tuple(folds),
            paired=paired,
        )

    def projection(self, measured: RetuneMeasurements | None) -> StudyMeasurementsProjection:
        candidates: list[StudyCandidateMeasurement | FailedOutcomeBinding] = []
        if measured is not None:
            for candidate in measured.candidates:
                if isinstance(candidate, FailedTrial):
                    candidates.append(
                        FailedOutcomeBinding(
                            job=candidate.job.digest(),
                            outcome=candidate.outcome,
                            reason=candidate.reason,
                        )
                    )
                else:
                    candidates.append(_candidate_projection(candidate))
        return StudyMeasurementsProjection(
            design=None if measured is None else measured.design,
            candidates=tuple(candidates),
            source_unavailable=tuple(self.missing),
            compiled_sources=tuple(self.cache),
        )


def _candidate_projection(row: RetuneCandidateMeasurements) -> StudyCandidateMeasurement:
    return StudyCandidateMeasurement(
        binding=SealedOutcomeBinding(job=row.bundle.job.digest(), seal=row.bundle.seal.sha256),
        path_means=row.path_means,
        j=row.j,
        paired_differences=row.paired_differences,
        paired=row.paired,
        blocks=row.blocks,
        unavailable=row.unavailable,
    )


def _require_work(packet: StudyMeasurementInput, design: CpcvDesign, successful: int) -> None:
    if (
        successful * sum(map(len, design.test_combinations)) > packet.allocation.max_fold_cells
        or successful * len(design.paths) > packet.allocation.max_cpcv_paths
    ):
        raise RetuneMeasurementError("STUDY_CPCV_WORK_ALLOCATION_EXHAUSTED")
    visits = sum(len(row.episodes) * len(design.test_combinations) for row in packet.sources)
    if visits > packet.allocation.max_episode_references:
        raise RetuneMeasurementError("STUDY_SPLIT_REFERENCE_ALLOCATION_EXHAUSTED")


def execute_study_measurements(
    spec: StudyMeasurementSpec,
    packet: StudyMeasurementInput,
    *,
    checkpoint: Callable[[], None],
) -> StudyMeasurementsProjection:
    """Retain completed DATA and admit publication before another observer or work step."""
    admission = _ProjectionAdmission(packet.allocation.max_projection_bytes)
    admission.admit(
        StudyMeasurementsProjection(
            design=None, candidates=(), source_unavailable=(), compiled_sources=()
        )
    )
    assembly = _Assembly(spec, packet, checkpoint, admission)
    measured = None
    try:
        require_study_measurement_input(spec, packet, checkpoint=checkpoint)
        outcomes = assembly.load()
        assembly.validate_refs()
        if spec.batch.source is None:
            for job in spec.batch.jobs:
                assembly.missing_rows(
                    (
                        StudySourceUnavailable(
                            job=job.digest(),
                            sequence=None,
                            component="CANDIDATE",
                            reason="RETUNE_REGISTRATION_SOURCE_REQUIRED",
                        ),
                    )
                )
        else:
            restored = restore_retune_source(spec.batch)
            design = cpcv_design(spec.batch.registration.experiment.window, packet.cpcv_policy)
            successful = sum(isinstance(row, JobBundle) for row in outcomes)
            _require_work(packet, design, successful)
            assembly.compile()
            sources = tuple(
                value for row in packet.sources if (value := assembly.candidate(row)) is not None
            )
            measured = measure_retune_study(
                restored.plan,
                restored.grid,
                spec.batch.registration,
                outcomes=outcomes,
                sources=sources,
                cpcv_policy=packet.cpcv_policy,
                cscv_windows=packet.cscv_windows,
                bootstrap_policy=packet.bootstrap_policy,
                cost_policy=packet.cost_policy,
                checkpoint=checkpoint,
            )
    except (StudyMeasurementCancelledError, StudyMeasurementStoppedError):
        raise
    except RetuneMeasurementCancelledError as error:
        raise _retained_error(
            StudyMeasurementCancelledError, admission, assembly.projection(error.result)
        ) from error
    except RetuneMeasurementStoppedError as error:
        raise _retained_error(
            StudyMeasurementStoppedError, admission, assembly.projection(error.result)
        ) from error
    except CancelledError as error:
        raise _retained_error(
            StudyMeasurementCancelledError, admission, assembly.projection(measured)
        ) from error
    except (RetuneMeasurementError, RetuneRuntimeError) as error:
        if assembly.cache or assembly.missing:
            raise _retained_error(
                StudyMeasurementStoppedError, admission, assembly.projection(measured)
            ) from error
        raise
    except Exception as error:
        raise _retained_error(
            StudyMeasurementStoppedError, admission, assembly.projection(measured)
        ) from error
    result = assembly.projection(measured)
    admission.admit(result)
    return result
