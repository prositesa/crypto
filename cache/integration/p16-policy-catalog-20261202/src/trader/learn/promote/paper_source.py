"""Consume the original P13 PAPER artifact as evidence DATA, without evaluating it again.

The original PromotionRepository loads and verifies the Core audit source. This adapter
decodes that owner's document once and associates it with the current request. It neither
rehashes an already loaded source nor claims to authenticate a publisher. PAPER PASS alone
supplies no OBSERVE, SHADOW, GO LIVE, allocation or financial authority.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.learn.promote.models import PromotionInput, SourceDocument, SourceKind, SourceReference
from trader_domain.paper_readiness import ReadinessStatus
from trader_domain.paper_report import PaperGateArtifact

if TYPE_CHECKING:
    from trader_domain.paper_gate import PaperGateVerdict
    from trader_domain.paper_report import PaperRegisteredFamily


class PaperSourceError(ValueError):
    """A known source/request association is inconsistent or unavailable for PASS."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class PaperSourceContext:
    """Bindings read by the caller from the original policy and fresh niche/version state.

    champion_ref is the original lineage/artifact reference, not a guessed conversion of
    a strategy version id. The original FAMILY source separately owns the e-BH population.
    """

    lineage_ref: str
    policy_sha256: str
    champion_ref: str | None
    last_demotion_ns: int | None = None


@dataclass(frozen=True, slots=True)
class PaperGateSource:
    """The same decoded artifact and audit coordinates; these fields grant no authority."""

    reference: SourceReference
    artifact: PaperGateArtifact

    @property
    def status(self) -> ReadinessStatus:
        return self.artifact.status

    @property
    def verdict(self) -> PaperGateVerdict | None:
        return self.artifact.verdict

    @property
    def family(self) -> PaperRegisteredFamily | None:
        return self.artifact.bindings.family


def _associate(actual: object, expected: object, code: str) -> None:
    # Optional absent facts remain the original artifact's explicit UNKNOWN, not defaults.
    if actual is not None and actual != expected:
        raise PaperSourceError(code)


def _family(artifact: PaperGateArtifact, request: PromotionInput) -> None:
    family = artifact.bindings.family
    if family is None:
        return  # ABSOLUTE evidence need not contain an e-BH registration document.
    _associate(family.family_ref, request.family_id, "PAPER_GATE_FAMILY_MISMATCH")
    if family.complete is not True or family.members is None:
        return  # Missing registration cannot be upgraded here; its original status stays.
    roster = tuple(sorted(member.version_id for member in family.members))
    if roster != request.candidate_ids:
        raise PaperSourceError("PAPER_GATE_CANDIDATE_ROSTER_MISMATCH")
    if not any(
        member.version_id == request.version_id and member.lineage_ref == artifact.lineage_ref
        for member in family.members
    ):
        raise PaperSourceError("PAPER_GATE_CANDIDATE_LINEAGE_MISMATCH")


def _recorded_rows(artifact: PaperGateArtifact, context: PaperSourceContext) -> None:
    if artifact.status is not ReadinessStatus.PASS:
        return  # Preserve the original FAIL/UNKNOWN report, including its missing facts.
    included = tuple(
        item.observation
        for item in artifact.sources
        if item.disposition == "INCLUDED"
        and item.observation.lineage_id == artifact.lineage_ref
        and item.observation.origin is artifact.bindings.source_origin
        and item.observation.cost_model_version == artifact.bindings.cost_model_version
    )
    if not included:
        raise PaperSourceError("PAPER_GATE_INCLUDED_RECORDING_BINDING_REQUIRED")
    for observation in included:
        if observation.recorded_ns > artifact.window.as_of_ns:
            raise PaperSourceError("PAPER_GATE_OUTCOME_NOT_AVAILABLE_AS_OF")
        if (
            context.last_demotion_ns is not None
            and observation.recorded_ns <= context.last_demotion_ns
        ):
            raise PaperSourceError("PAPER_GATE_EVIDENCE_PRE_DEMOTION")


def load_paper_gate(
    source: SourceDocument, request: PromotionInput, context: PaperSourceContext
) -> PaperGateSource:
    """Decode and bind the loaded original artifact; retain its status/verdict and full roster.

    A publication cut may precede the evaluation, but cannot come from its future. Known
    mismatches refuse. Missing optional producer facts stay in the original UNKNOWN report.
    Re-promotion checks INCLUDED candidate observations' actual Core recording times, never
    window start or exchange trigger time; old EXCLUDED rows remain in the report unchanged.
    """
    demotion = context.last_demotion_ns
    if demotion is not None and (type(demotion) is not int or demotion < 0):
        raise PaperSourceError("PAPER_GATE_DEMOTION_TIME_REFUSED")
    if source.reference.kind is not SourceKind.PAPER_GATE:
        raise PaperSourceError("PAPER_GATE_SOURCE_KIND_REFUSED")
    if source.reference not in request.sources:
        raise PaperSourceError("PAPER_GATE_SOURCE_NOT_REQUESTED")
    if source.action != "PAPER_GATE_EVALUATED_V1":
        raise PaperSourceError("PAPER_GATE_SOURCE_ACTION_REFUSED")
    artifact = PaperGateArtifact.from_bytes(source.payload_json.encode("ascii"))
    bindings = artifact.bindings
    _associate(artifact.artifact_id, source.reference.artifact_id, "PAPER_GATE_ARTIFACT_MISMATCH")
    _associate(artifact.lineage_ref, context.lineage_ref, "PAPER_GATE_LINEAGE_MISMATCH")
    _associate(bindings.version_id, request.version_id, "PAPER_GATE_VERSION_MISMATCH")
    _associate(bindings.niche_ref, request.niche_id, "PAPER_GATE_NICHE_MISMATCH")
    _associate(bindings.policy_ref, request.policy_ref, "PAPER_GATE_POLICY_MISMATCH")
    _associate(bindings.policy_sha256, context.policy_sha256, "PAPER_GATE_POLICY_HASH_MISMATCH")
    if bindings.champion_state is not None:
        state = "ABSENT" if context.champion_ref is None else "PRESENT"
        _associate(bindings.champion_state, state, "PAPER_GATE_CHAMPION_STATE_MISMATCH")
    _associate(bindings.champion_ref, context.champion_ref, "PAPER_GATE_CHAMPION_MISMATCH")
    if artifact.window.as_of_ns > request.recorded_ns:
        raise PaperSourceError("PAPER_GATE_SOURCE_NOT_AVAILABLE_AS_OF")
    _family(artifact, request)
    _recorded_rows(artifact, context)
    return PaperGateSource(source.reference, artifact)
