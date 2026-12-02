"""Original per-version OBSERVE/SHADOW evidence DATA, separate from financial books.

SHADOW is the original parallel PAPER account under an actual mode assignment.
Counterfactual/SIMULATION results do not become its evidence. The native P16
gate supplies its own result; this module computes no metric or policy gate.
"""

from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import Field, StrictBool, StrictInt, field_serializer, model_validator

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_ids import DispatchKey
from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.learn_observations import PaperObservation
from trader_domain.paper_readiness import ReadinessStatus
from trader_domain.paper_report import (
    MAX_PAPER_REPORT_BYTES,
    PaperReportBindings,
    PaperReportWindow,
)
from trader_domain.paper_results import PaperResultQuality
from trader_domain.paper_twin import paper_twin_key
from trader_domain.promo_criteria import Gate, GateEvaluation, GateEvidence, GateStatus, GateTiming
from trader_domain.promo_gate import RowOutcome
from trader_domain.risk_intent import RiskBook, StrategyVersionId, TradeIntent, trade_intent_id
from trader_domain.risk_records import Sha256Hex
from trader_domain.venue_models import VenueScope

Count = Annotated[StrictInt, Field(ge=0)]
Number = Annotated[Decimal, Field(allow_inf_nan=False)]


class FirstLiveMode(StrEnum):
    OBSERVE = "OBSERVE"
    SHADOW = "SHADOW"


class OriginalAuditReference(LabModel):
    """Coordinates returned by an ORIGINAL owner; these DATA fields issue no authority."""

    artifact_id: Ref
    action: Ref
    audit_sequence: Annotated[StrictInt, Field(ge=1)]
    payload_sha256: Sha256Hex


class FirstLiveModeInterval(LabModel):
    """L0 projection of the ACTUAL receipt returned by P16 stage_assignment."""

    version_id: StrategyVersionId
    niche_id: Ref
    stage: Ref
    stage_entered_ns: Nanoseconds
    revision: Count
    current_niche_revision: Count
    original_audit_sequence: Annotated[StrictInt, Field(ge=1)]
    payload_sha256: Sha256Hex
    prm_record_id: Ref
    observed_utc_ns: Nanoseconds


class FirstLiveSource(LabModel):
    source: OriginalAuditReference
    kind: Literal["OBSERVE_INTENT", "OBSERVE_COUNTERFACTUAL", "PARALLEL_PAPER_TWIN"]
    version_id: StrategyVersionId
    disposition: Literal["INCLUDED", "EXCLUDED"]
    reason: Ref | None
    recorded_ns: Nanoseconds
    observed_utc_ns: Nanoseconds
    available_utc_ns: Nanoseconds
    original_intent: TradeIntent | None
    paper_dispatch: DispatchKey | None
    paper_scope: VenueScope | None
    paper: PaperObservation | None

    @model_validator(mode="after")
    def _paper_twin(self) -> Self:
        if self.kind != "PARALLEL_PAPER_TWIN":
            if (
                self.paper is not None
                or self.paper_scope is not None
                or self.paper_dispatch is not None
            ):
                raise ValueError(
                    "OBSERVE intent/CF evidence is distinct from a parallel PAPER trade"
                )
            return self
        if self.paper_scope is not None and self.paper_scope.book is not RiskBook.PAPER:
            raise ValueError("parallel shadow uses the original PAPER account")
        if (
            self.paper is None
            or self.original_intent is None
            or self.paper_scope is None
            or self.paper_dispatch is None
        ):
            return self  # Original historical join unavailable; never a passed gate input.
        original = self.original_intent
        if original.book is RiskBook.LIVE:
            paper_key = paper_twin_key(original.intent_key)
        elif original.book is RiskBook.PAPER:
            paper_key = original.intent_key
        else:
            raise ValueError("SIMULATION/HYPOTHETICAL is not an eligible parallel PAPER twin")
        if (
            original.strategy_version_id != self.version_id
            or self.paper_dispatch.intent_id != trade_intent_id(paper_key)
            or self.paper_scope.book is not RiskBook.PAPER
            or self.paper_scope.venue_id is not self.paper.venue
            or self.paper_scope.segment is not self.paper.key.segment
            or original.venue is not self.paper.key.segment
            or original.symbol != self.paper.key.symbol
            or self.observed_utc_ns != self.paper.closed_utc_ns
            or self.recorded_ns != self.paper.recorded_ns
        ):
            raise ValueError("parallel PAPER trade belongs to another version/book/intent/cut")
        intent_id = getattr(self.paper, "trade_intent_id", None)
        decision_id = getattr(self.paper, "decision_id", None)
        if intent_id is not None and intent_id != self.paper_dispatch.intent_id:
            raise ValueError("original PAPER observation belongs to another actual trade intent")
        if decision_id is not None and decision_id != original.decision_id:
            raise ValueError("original PAPER observation belongs to another actual decision")
        return self

    @property
    def missing(self) -> tuple[str, ...]:
        if self.kind != "PARALLEL_PAPER_TWIN":
            return ()
        missing = [
            name
            for name in ("paper", "original_intent", "paper_scope", "paper_dispatch")
            if getattr(self, name) is None
        ]
        if self.paper is not None and getattr(self.paper, "trade_intent_id", None) is None:
            missing.append("original_trade_intent_context")
        if (
            self.original_intent is not None
            and self.original_intent.decision_id is not None
            and (self.paper is None or getattr(self.paper, "decision_id", None) is None)
        ):
            missing.append("original_decision_context")
        return tuple(missing)


class FirstLiveGateMeasurements(LabModel):
    """Original P16 input DATA, measured by its owner on these exact forward rows.

    The field names are the original GateEvidence/Timing inputs. They are not
    recomputed from a PAPER verdict. None is genuinely unavailable information.
    """

    source: OriginalAuditReference
    assignment: FirstLiveModeInterval
    window: PaperReportWindow
    bindings: PaperReportBindings
    source_refs: tuple[OriginalAuditReference, ...]
    policy_values: tuple[tuple[Ref, Number | Literal["NOT_REQUIRED"]], ...]
    min_n_floor: Annotated[StrictInt, Field(ge=1)] | None
    persistence_count: Count | None
    counted: StrictBool | None
    timing: GateTiming | None
    evidence: GateEvidence | None
    fresh_n_eff: Annotated[Number, Field(ge=0)] | None
    independently_thinned_count: Count | None

    @field_serializer("evidence")
    def _evidence_json(self, value: GateEvidence | None) -> dict[str, object] | None:
        if value is None:
            return None
        # Native GateEvidence owns its read-only lab Mapping. Preserve that
        # original record's values, without another metric or gate schema.
        result: dict[str, object] = {
            "trades": value.trades,
            "span_ns": value.span_ns,
            "distinct_regimes": value.distinct_regimes,
            "unresolved_incidents": value.unresolved_incidents,
            "lab": {key: str(number) for key, number in value.lab.items()},
        }
        for name in ("expectancy_lcb_r", "drawdown_fraction", "slippage_model_error", "e_value"):
            number = getattr(value, name)
            result[name] = None if number is None else str(number)
        return result

    @property
    def complete_native_counts(self) -> bool:
        return all(
            value is not None
            for value in (
                self.min_n_floor,
                self.persistence_count,
                self.counted,
                self.timing,
                self.evidence,
            )
        ) and bool(self.policy_values)

    @property
    def independent_floor_met(self) -> bool | None:
        if self.min_n_floor is None:
            return None
        if self.fresh_n_eff is not None:
            return self.fresh_n_eff >= self.min_n_floor
        if self.independently_thinned_count is not None:
            return self.independently_thinned_count >= self.min_n_floor
        return None


class FirstLiveEvidenceBatch(LabModel):
    """Read by the ORIGINAL mode/observation owner, with its actual current-quality recheck."""

    mode_interval: FirstLiveModeInterval
    window: PaperReportWindow
    bindings: PaperReportBindings
    sources: tuple[FirstLiveSource, ...]
    measurements: FirstLiveGateMeasurements | None

    @model_validator(mode="after")
    def _source_scope(self) -> Self:
        interval = self.mode_interval
        if interval.version_id != self.bindings.version_id or (
            self.bindings.niche_ref is not None and interval.niche_id != self.bindings.niche_ref
        ):
            raise ValueError("original mode assignment differs from the version/niche being judged")
        if self.measurements is not None and (
            self.measurements.assignment != interval
            or self.measurements.window != self.window
            or self.measurements.bindings != self.bindings
            or self.measurements.source_refs != tuple(row.source for row in self.sources)
        ):
            raise ValueError(
                "original gate measurements belong to another mode/window/ordered sample"
            )
        if (
            self.measurements is not None
            and self.measurements.timing is not None
            and (
                self.measurements.timing.stage_entered_ns != interval.stage_entered_ns
                or self.measurements.timing.now_ns < self.window.as_of_ns
            )
        ):
            raise ValueError("original gate timing belongs to another mode/evidence cut")
        for row in self.sources:
            if row.version_id != interval.version_id:
                raise ValueError("forward source belongs to another strategy version")
            if row.disposition == "EXCLUDED":
                continue
            if interval.stage == FirstLiveMode.SHADOW.value and row.kind != "PARALLEL_PAPER_TWIN":
                raise ValueError("OBSERVE/CF/HYPOTHETICAL is not SHADOW gate evidence")
            if interval.stage == FirstLiveMode.OBSERVE.value and row.kind == "PARALLEL_PAPER_TWIN":
                raise ValueError("parallel PAPER trades are not OBSERVE operational evidence")
            if row.recorded_ns <= interval.stage_entered_ns:
                raise ValueError(
                    "included forward source was recorded before/at its actual stage cut"
                )
            if (
                self.window.from_utc_ns is not None and row.recorded_ns < self.window.from_utc_ns
            ) or (
                self.window.through_utc_ns is not None
                and row.recorded_ns > self.window.through_utc_ns
            ):
                raise ValueError("forward source is outside its original evidence window")
            if (
                row.paper is not None
                and row.paper.cost_model_version != self.bindings.cost_model_version
            ):
                raise ValueError("forward PAPER source uses another original cost model")
        return self

    @property
    def missing(self) -> tuple[str, ...]:
        missing: list[str] = []
        if self.mode_interval.stage not in (
            FirstLiveMode.OBSERVE.value,
            FirstLiveMode.SHADOW.value,
        ):
            missing.append("actual_observe_or_shadow_stage")
        missing.extend(
            name for name in ("policy_ref", "policy_sha256") if getattr(self.bindings, name) is None
        )
        if not any(row.disposition == "INCLUDED" for row in self.sources):
            missing.append("forward_sources")
        if self.measurements is None or not self.measurements.complete_native_counts:
            missing.append("original_gate_measurements")
        if self.measurements is not None and self.measurements.independent_floor_met is not True:
            missing.append("independent_observation_floor")
        for name in ("from_utc_ns", "through_utc_ns", "available_ns", "matured_ns"):
            value = getattr(self.window, name)
            if value is None or (
                name in {"available_ns", "matured_ns"} and value > self.window.as_of_ns
            ):
                missing.append(name)
        for row in self.sources:
            if row.disposition == "EXCLUDED":
                continue
            missing.extend(row.missing)
            if (
                row.available_utc_ns > self.window.as_of_ns
                or row.recorded_ns > self.window.as_of_ns
            ):
                missing.append("source_not_available_as_of")
            if row.paper is not None and (
                row.paper.quality is not PaperResultQuality.COMPLETE
                or row.paper.quality_flags
                or row.paper.exclusions
            ):
                missing.append("current_paper_quality")
        return tuple(missing)


class FirstLiveEvidenceArtifact(LabModel):
    artifact_id: Ref
    kind: Literal["OBSERVE_GATE_EVALUATED_V1", "SHADOW_GATE_EVALUATED_V1"]
    version_id: StrategyVersionId
    niche_id: Ref
    mode: FirstLiveMode
    requested_window: PaperReportWindow
    stage_assignment: FirstLiveModeInterval | None
    batch: FirstLiveEvidenceBatch | None
    evaluation: GateEvaluation | None

    @model_validator(mode="after")
    def _scope(self) -> Self:
        action = (
            "OBSERVE_GATE_EVALUATED_V1"
            if self.mode is FirstLiveMode.OBSERVE
            else "SHADOW_GATE_EVALUATED_V1"
        )
        gate = (
            Gate.OBSERVE_TO_PAPER
            if self.mode is FirstLiveMode.OBSERVE
            else Gate.SHADOW_TO_CONTROLLED_LIVE
        )
        if self.kind != action or (
            self.evaluation is not None and self.evaluation.gate is not gate
        ):
            raise ValueError("native first-LIVE gate result belongs to another mode")
        if self.stage_assignment is not None and (
            self.stage_assignment.version_id != self.version_id
            or self.stage_assignment.niche_id != self.niche_id
        ):
            raise ValueError("actual stage assignment belongs to another version/niche")
        if self.batch is not None and (
            self.batch.mode_interval.version_id != self.version_id
            or self.batch.mode_interval.niche_id != self.niche_id
            or self.batch.mode_interval.stage != self.mode.value
            or self.batch.window.window_ref != self.requested_window.window_ref
            or self.batch.window.as_of_ns != self.requested_window.as_of_ns
            or self.batch.window.from_utc_ns != self.requested_window.from_utc_ns
            or self.batch.window.through_utc_ns != self.requested_window.through_utc_ns
        ):
            raise ValueError("actual first-LIVE source belongs to another mode/version/window")
        if self.batch is not None and self.batch.mode_interval != self.stage_assignment:
            raise ValueError("forward source is not bound to the actual captured stage assignment")
        return self

    @property
    def status(self) -> ReadinessStatus:
        if (
            self.stage_assignment is None
            or self.batch is None
            or self.batch.missing
            or self.evaluation is None
        ):
            return ReadinessStatus.UNKNOWN
        if self.evaluation.status is GateStatus.PASSED:
            return ReadinessStatus.PASS
        if any(
            row.outcome is RowOutcome.FAILED and row.observed is not None
            for row in self.evaluation.rows
        ):
            return ReadinessStatus.FAIL
        return ReadinessStatus.UNKNOWN

    def payload(self) -> dict[str, object]:
        value: dict[str, object] = self.model_dump(mode="json")
        value["status"] = self.status.value
        return value

    def canonical_bytes(self) -> bytes:
        raw = canonical_bytes(self.payload())
        if len(raw) > MAX_PAPER_REPORT_BYTES:
            raise ValueError("first-LIVE artifact exceeds the original SourceDocument bound")
        return raw

    @classmethod
    def from_bytes(cls, raw: bytes) -> Self:
        if type(raw) is not bytes or not 0 < len(raw) <= MAX_PAPER_REPORT_BYTES:
            raise ValueError("bounded first-LIVE artifact bytes required")
        value = loads_strict(raw)
        if not isinstance(value, dict) or canonical_bytes(value) != raw:
            raise ValueError("canonical first-LIVE artifact required")
        value.pop("status", None)
        result = cls.model_validate_json(canonical_bytes(value), strict=True)
        if result.canonical_bytes() != raw:
            raise ValueError("first-LIVE artifact codec did not retain its canonical DATA")
        return result
