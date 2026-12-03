"""Mode-bound first-LIVE evidence from original owners to the existing FULL writer.

P16 supplies its ORIGINAL evaluate_gate result through OriginalFirstLiveGate;
P14/P16 supply their actual mode/audit/PAPER joins through the source port. No
PAPER verdict or hypothetical study is repurposed as a SHADOW pass. Unavailable
producers remain explicit UNKNOWN DATA, which is still durably reportable.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Protocol

from trader_domain.first_live_evidence import (
    FirstLiveEvidenceArtifact,
    FirstLiveEvidenceBatch,
    FirstLiveMode,
    FirstLiveModeInterval,
)
from trader_domain.promo_criteria import Gate, GateEvaluation, evaluate_gate

if TYPE_CHECKING:
    from trader_domain.paper_publication import FirstLivePublicationWriter
    from trader_domain.paper_report import PaperGateReceipt, PaperReportWindow
    from trader_domain.risk_intent import StrategyVersionId


class OriginalStageAssignment(Protocol):
    """Structural view of the actual P16 CoreWriter/CAS/audit receipt."""

    @property
    def version_id(self) -> str: ...
    @property
    def niche_id(self) -> str: ...
    @property
    def stage(self) -> str: ...
    @property
    def stage_entered_ns(self) -> int: ...
    @property
    def revision(self) -> int: ...
    @property
    def current_niche_revision(self) -> int: ...
    @property
    def original_audit_sequence(self) -> int: ...
    @property
    def payload_sha256(self) -> str: ...
    @property
    def prm_record_id(self) -> str: ...
    @property
    def observed_utc_ns(self) -> int: ...


class OriginalStageAssignmentSource(Protocol):
    async def stage_assignment(
        self, version_id: str, niche_id: str, *, deadline_ns: int
    ) -> OriginalStageAssignment | None: ...


class OriginalModeEvidenceSource(Protocol):
    """The original mode/observation owner, including its current PAPER quality check.

    It resolves the ACTUAL per-version mode assignment/audit interval and joins
    original intents/dispatches/trades; fields supplied by a caller do not issue
    that custody. No private account call belongs to this forward source.
    """

    async def first_live_evidence_as_of(
        self,
        *,
        assignment: FirstLiveModeInterval,
        window: PaperReportWindow,
        deadline_ns: int,
    ) -> FirstLiveEvidenceBatch | None: ...


class OriginalFirstLiveGate(Protocol):
    """Adapter to original P16 promo_criteria.evaluate_gate, called exactly once.

    It constructs the native GateEvidence/Timing from the original supplied
    measurements, pinned policy, floor/persistence and counted facts. The gate
    is OBSERVE_TO_PAPER or SHADOW_TO_CONTROLLED_LIVE according to mode. This
    boundary owns no alternate grading/statistics implementation.
    """

    def evaluate(self, batch: FirstLiveEvidenceBatch) -> GateEvaluation: ...


class OriginalP16Gate:
    """The released original P16 kernel, with no alternate criteria or defaults."""

    def evaluate(self, batch: FirstLiveEvidenceBatch) -> GateEvaluation:
        facts = batch.measurements
        if (
            facts is None
            or facts.evidence is None
            or facts.timing is None
            or facts.min_n_floor is None
            or facts.persistence_count is None
            or facts.counted is None
        ):
            raise ValueError("complete original P16 gate measurements required")
        if batch.mode_interval.stage not in (
            FirstLiveMode.OBSERVE.value,
            FirstLiveMode.SHADOW.value,
        ):
            raise ValueError("actual stage is not an OBSERVE/SHADOW first-LIVE gate")
        gate = (
            Gate.OBSERVE_TO_PAPER
            if batch.mode_interval.stage == FirstLiveMode.OBSERVE.value
            else Gate.SHADOW_TO_CONTROLLED_LIVE
        )
        return evaluate_gate(
            gate,
            dict(facts.policy_values),
            facts.evidence,
            facts.timing,
            min_n_floor=facts.min_n_floor,
            persistence_count=facts.persistence_count,
            counted=facts.counted,
        )


@dataclass(frozen=True, slots=True)
class FirstLivePublication:
    artifact_id: str
    version_id: StrategyVersionId
    niche_id: str
    mode: FirstLiveMode
    window: PaperReportWindow


class FirstLiveEvidencePublisher:
    def __init__(
        self,
        writer: FirstLivePublicationWriter,
        source: OriginalModeEvidenceSource | None,
        kernel: OriginalFirstLiveGate | None,
        *,
        stage_source: OriginalStageAssignmentSource | None,
    ) -> None:
        self._writer, self._source, self._kernel = writer, source, kernel
        self._stage_source = stage_source
        self._publishing = False

    @property
    def receipt(self) -> PaperGateReceipt | None:
        return self._writer.receipt

    @property
    def pending(self) -> bool:
        return self._publishing

    @property
    def error(self) -> BaseException | None:
        return self._writer.error

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or self._writer.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("original first-LIVE evidence deadline expired")

    async def build(
        self, request: FirstLivePublication, *, deadline_ns: int
    ) -> FirstLiveEvidenceArtifact:
        self._deadline(deadline_ns)
        original_assignment = (
            None
            if self._stage_source is None
            else await self._stage_source.stage_assignment(
                request.version_id, request.niche_id, deadline_ns=deadline_ns
            )
        )
        self._deadline(deadline_ns)
        assignment = (
            None
            if original_assignment is None
            else FirstLiveModeInterval(
                version_id=original_assignment.version_id,
                niche_id=original_assignment.niche_id,
                stage=original_assignment.stage,
                stage_entered_ns=original_assignment.stage_entered_ns,
                revision=original_assignment.revision,
                current_niche_revision=original_assignment.current_niche_revision,
                original_audit_sequence=original_assignment.original_audit_sequence,
                payload_sha256=original_assignment.payload_sha256,
                prm_record_id=original_assignment.prm_record_id,
                observed_utc_ns=original_assignment.observed_utc_ns,
            )
        )
        if assignment is not None and (
            assignment.version_id != request.version_id or assignment.niche_id != request.niche_id
        ):
            raise ValueError("actual stage assignment belongs to another version/niche")
        batch = (
            None
            if self._source is None or assignment is None or assignment.stage != request.mode.value
            else await self._source.first_live_evidence_as_of(
                assignment=assignment,
                window=request.window,
                deadline_ns=deadline_ns,
            )
        )
        self._deadline(deadline_ns)
        action: Literal["OBSERVE_GATE_EVALUATED_V1", "SHADOW_GATE_EVALUATED_V1"] = (
            "OBSERVE_GATE_EVALUATED_V1"
            if request.mode is FirstLiveMode.OBSERVE
            else "SHADOW_GATE_EVALUATED_V1"
        )
        # Bind before calling the original gate, so another version/window or a
        # CF observation can never be attributed to this SHADOW evaluation.
        artifact = FirstLiveEvidenceArtifact(
            artifact_id=request.artifact_id,
            kind=action,
            version_id=request.version_id,
            niche_id=request.niche_id,
            mode=request.mode,
            requested_window=request.window,
            stage_assignment=assignment,
            batch=batch,
            evaluation=None,
        )
        if batch is not None and not batch.missing and self._kernel is not None:
            evaluated = self._kernel.evaluate(batch)
            artifact = FirstLiveEvidenceArtifact.model_validate(
                {**dict(artifact), "evaluation": evaluated},
                strict=True,
            )
        self._deadline(deadline_ns)
        artifact.canonical_bytes()
        return artifact

    async def publish(self, request: FirstLivePublication, *, deadline_ns: int) -> PaperGateReceipt:
        self._deadline(deadline_ns)
        if self.pending:
            raise RuntimeError("one original first-LIVE append is already in flight")
        self._publishing = True
        try:
            return await self._publish(request, deadline_ns=deadline_ns)
        finally:
            self._publishing = False

    async def _publish(
        self, request: FirstLivePublication, *, deadline_ns: int
    ) -> PaperGateReceipt:
        artifact = await self.build(request, deadline_ns=deadline_ns)
        return await self._writer.append_first_live(artifact, deadline_ns=deadline_ns)
