"""Read original OBSERVE/SHADOW DATA without evaluating its gate or statistics again.

The original repository verifies the SourceDocument. The caller supplies actual
immutable registry/current-policy bindings and the specific original audit UTC.
No timestamp, independent count, source receipt or missing supplier fact is made
up here. A missing projection never discards the decoded report or its exclusions.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

from trader.learn.promote.desk_sources import (
    ComparisonBasis,
    ForwardStageEvidence,
    MissingOwner,
    OwnerReceipt,
    RegisteredStrategy,
)
from trader.learn.promote.models import PromotionInput, SourceDocument, SourceKind, SourceReference
from trader_domain.first_live_evidence import FirstLiveEvidenceArtifact, FirstLiveMode

if TYPE_CHECKING:
    from trader_domain.paper_readiness import ReadinessStatus
    from trader_domain.promo_criteria import GateEvaluation


class FirstLiveSourceError(ValueError):
    """An original source and its actual requested identity/cut disagree."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class FirstLiveSourceContext:
    registry: RegisteredStrategy
    policy_sha256: str
    champion_ref: str | None
    source_recorded_utc_ns: int | None


@dataclass(frozen=True, slots=True)
class FirstLiveSourceView:
    reference: SourceReference
    artifact: FirstLiveEvidenceArtifact
    projection: ForwardStageEvidence | MissingOwner
    missing_projection_fields: tuple[str, ...]

    @property
    def status(self) -> ReadinessStatus:
        return self.artifact.status

    @property
    def evaluation(self) -> GateEvaluation | None:
        return self.artifact.evaluation


def _associate(actual: object, expected: object, code: str) -> None:
    if actual is not None and actual != expected:
        raise FirstLiveSourceError(code)


def _bindings(
    artifact: FirstLiveEvidenceArtifact, request: PromotionInput, context: FirstLiveSourceContext
) -> None:
    registry = context.registry
    if registry.version_id != request.version_id or registry.niche_id != request.niche_id:
        raise FirstLiveSourceError("FIRST_LIVE_REGISTRY_REQUEST_MISMATCH")
    if artifact.version_id != registry.version_id or artifact.niche_id != registry.niche_id:
        raise FirstLiveSourceError("FIRST_LIVE_VERSION_NICHE_MISMATCH")
    if artifact.requested_window.as_of_ns > request.recorded_ns:
        raise FirstLiveSourceError("FIRST_LIVE_SOURCE_NOT_AVAILABLE_AS_OF")
    if artifact.batch is None:
        return
    bindings = artifact.batch.bindings
    _associate(bindings.version_id, registry.version_id, "FIRST_LIVE_VERSION_MISMATCH")
    _associate(bindings.niche_ref, registry.niche_id, "FIRST_LIVE_NICHE_MISMATCH")
    _associate(bindings.spec_sha256, registry.spec_sha256, "FIRST_LIVE_SPEC_MISMATCH")
    _associate(bindings.policy_ref, request.policy_ref, "FIRST_LIVE_POLICY_MISMATCH")
    _associate(bindings.policy_sha256, context.policy_sha256, "FIRST_LIVE_POLICY_HASH_MISMATCH")
    if bindings.champion_state is not None:
        expected = "ABSENT" if context.champion_ref is None else "PRESENT"
        _associate(bindings.champion_state, expected, "FIRST_LIVE_CHAMPION_STATE_MISMATCH")
    _associate(bindings.champion_ref, context.champion_ref, "FIRST_LIVE_CHAMPION_MISMATCH")
    for row in artifact.batch.sources:
        if row.disposition == "INCLUDED" and row.paper is not None:
            _associate(row.paper.lineage_id, registry.lineage_ref, "FIRST_LIVE_LINEAGE_MISMATCH")


def _projection_missing(
    artifact: FirstLiveEvidenceArtifact, context: FirstLiveSourceContext
) -> tuple[str, ...]:
    missing: list[str] = []
    if context.source_recorded_utc_ns is None:
        missing.append("original_audit_recorded_utc_ns")
    interval, batch = artifact.stage_assignment, artifact.batch
    if interval is None or interval.stage != artifact.mode.value:
        missing.append("original_mode_assignment")
    if batch is None:
        return (*missing, "original_mode_batch")
    missing.extend(
        name
        for name in (
            "policy_ref",
            "policy_sha256",
            "spec_sha256",
            "fill_model_version",
            "calibration_version",
            "sampling_convention",
            "calendar_convention",
            "unit_convention",
            "champion_state",
        )
        if getattr(batch.bindings, name) is None
    )
    if batch.bindings.champion_state == "PRESENT" and batch.bindings.champion_ref is None:
        missing.append("champion_ref")
    if batch.window.from_utc_ns is None or batch.window.through_utc_ns is None:
        missing.append("original_window")
    included = tuple(row for row in batch.sources if row.disposition == "INCLUDED")
    if not included:
        missing.append("included_recorded_sources")
    measurements = batch.measurements
    if measurements is None or (
        measurements.fresh_n_eff is None and measurements.independently_thinned_count is None
    ):
        missing.append("original_independent_count")
    if artifact.mode is FirstLiveMode.SHADOW and any(
        row.kind != "PARALLEL_PAPER_TWIN" or row.missing for row in included
    ):
        missing.append("original_parallel_paper_join")
    return tuple(missing)


def _required[T](value: T | None) -> T:
    if value is None:
        raise FirstLiveSourceError("FIRST_LIVE_PROJECTION_BINDING_UNAVAILABLE")
    return value


def _project(
    reference: SourceReference, artifact: FirstLiveEvidenceArtifact, context: FirstLiveSourceContext
) -> tuple[ForwardStageEvidence | MissingOwner, tuple[str, ...]]:
    missing = _projection_missing(artifact, context)
    if missing:
        return MissingOwner("FIRST_LIVE_ORIGINAL_PROJECTION_UNAVAILABLE"), missing
    interval, batch, recorded = (
        _required(artifact.stage_assignment),
        _required(artifact.batch),
        _required(context.source_recorded_utc_ns),
    )
    # These are availability checks, never defaults for absent native fields.
    bindings, window, measurements = batch.bindings, batch.window, batch.measurements
    measurements = _required(measurements)
    count = measurements.fresh_n_eff
    if count is None:
        count = Decimal(_required(measurements.independently_thinned_count))
    basis = ComparisonBasis(
        _required(window.from_utc_ns),
        _required(window.through_utc_ns),
        bindings.cost_model_version,
        _required(bindings.fill_model_version),
        _required(bindings.calibration_version),
        _required(bindings.sampling_convention),
        _required(bindings.calendar_convention),
        _required(bindings.unit_convention),
        bindings.champion_ref,
    )
    included_recorded = tuple(
        row.recorded_ns for row in batch.sources if row.disposition == "INCLUDED"
    )
    return ForwardStageEvidence(
        receipt=OwnerReceipt(reference, recorded),
        version_id=artifact.version_id,
        lineage_ref=context.registry.lineage_ref,
        niche_id=artifact.niche_id,
        policy_ref=_required(bindings.policy_ref),
        policy_sha256=_required(bindings.policy_sha256),
        status=artifact.status,
        basis=basis,
        first_recorded_utc_ns=min(included_recorded),
        stage_assignment_ref=interval.prm_record_id,
        stage_entered_utc_ns=interval.stage_entered_ns,
        parallel_paper_basis=basis if artifact.mode is FirstLiveMode.SHADOW else None,
        fresh_n_eff=count,
    ), ()


def load_first_live_source(
    source: SourceDocument, request: PromotionInput, context: FirstLiveSourceContext
) -> FirstLiveSourceView:
    """Bind one verified historical artifact and preserve its original native result.

    Historical mode assignments remain historical even when the candidate now holds
    another stage. Native codecs bind ordered sources, INCLUDED recording cuts and
    original twin joins; no gate, threshold, e-value or raw-trade count is recomputed.
    """
    if source.reference.kind not in (SourceKind.OBSERVE, SourceKind.SHADOW):
        raise FirstLiveSourceError("FIRST_LIVE_SOURCE_KIND_REFUSED")
    if source.reference not in request.sources:
        raise FirstLiveSourceError("FIRST_LIVE_SOURCE_NOT_REQUESTED")
    artifact = FirstLiveEvidenceArtifact.from_bytes(source.payload_json.encode("ascii"))
    expected_kind = (
        SourceKind.OBSERVE if artifact.mode is FirstLiveMode.OBSERVE else SourceKind.SHADOW
    )
    if source.reference.kind is not expected_kind or source.action != artifact.kind:
        raise FirstLiveSourceError("FIRST_LIVE_SOURCE_ACTION_MODE_MISMATCH")
    if source.reference.artifact_id != artifact.artifact_id:
        raise FirstLiveSourceError("FIRST_LIVE_ARTIFACT_MISMATCH")
    recorded = context.source_recorded_utc_ns
    if recorded is not None and (type(recorded) is not int or recorded < 0):
        raise FirstLiveSourceError("FIRST_LIVE_ORIGINAL_AUDIT_TIME_REFUSED")
    if recorded is not None and recorded > request.recorded_ns:
        raise FirstLiveSourceError("FIRST_LIVE_SOURCE_NOT_AVAILABLE_AS_OF")
    _bindings(artifact, request, context)
    projected, missing = _project(source.reference, artifact, context)
    return FirstLiveSourceView(source.reference, artifact, projected, missing)
