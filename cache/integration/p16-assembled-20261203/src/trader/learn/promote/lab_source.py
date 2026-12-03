"""Associate original per-trial LAB gate DATA with a promotion request.

The Core repository already loaded the original FULL audit source. The P12 codec owns
its document and numerical result; this adapter evaluates no gate or statistic and adds
no publisher authentication. A LAB research batch is not the forward e-BH challenger
family. HYPOTHETICAL research stays research, never PAPER, SHADOW or LIVE evidence.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.learn.promote.models import (
    MAX_DOCUMENT_BYTES,
    PromotionInput,
    SourceDocument,
    SourceKind,
    SourceReference,
)
from trader_domain.lab_gate_report import (
    LabGateOrigin,
    LabGateReportV1,
    LabGateStatus,
    decode_report,
)

if TYPE_CHECKING:
    from trader_domain.lab_gate import LabGateResult
    from trader_domain.lab_records import ReportRecord
    from trader_domain.lab_vocab import ResultContext


class LabSourceError(ValueError):
    """A known original source/request association differs."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class LabSourceContext:
    """Actual caller bindings, not values inferred from the artifact under inspection.

    origin comes from the original LabRepository trial/ingest/job source and retains the
    exact S8 context, seal and research batch. It does not describe an e-BH forward roster.
    """

    candidate_spec_sha256: str
    policy_sha256: str
    origin: LabGateOrigin


@dataclass(frozen=True, slots=True)
class LabGateSource:
    """Original document and audit coordinates, with no stage or application authority."""

    reference: SourceReference
    artifact: LabGateReportV1

    @property
    def status(self) -> LabGateStatus:
        return self.artifact.status

    @property
    def gate_result(self) -> LabGateResult | None:
        return self.artifact.gate_result

    @property
    def report(self) -> ReportRecord | None:
        return self.artifact.snapshot.core_report

    @property
    def origin(self) -> LabGateOrigin:
        return self.artifact.snapshot.origin

    @property
    def registered_batch_json(self) -> str:
        return self.artifact.snapshot.registered_batch_json

    @property
    def scope(self) -> ResultContext:
        return self.origin.job.context


def _associate(actual: object, expected: object, code: str) -> None:
    # Missing producer bindings retain the original UNKNOWN; no request default fills them.
    if actual is not None and actual != expected:
        raise LabSourceError(code)


def load_lab_gate(
    source: SourceDocument, request: PromotionInput, context: LabSourceContext
) -> LabGateSource:
    """Decode once and bind original LAB inputs; preserve every original evidence status.

    The research batch, attempted jobs and S8 context are retained whole. None is compared
    to request.family_id/candidate_ids or filtered to a winning strategy. No backtest event
    window is reinterpreted as fresh post-demotion forward observations.
    """
    if source.reference.kind is not SourceKind.LAB_GATE:
        raise LabSourceError("LAB_GATE_SOURCE_KIND_REFUSED")
    if source.reference not in request.sources:
        raise LabSourceError("LAB_GATE_SOURCE_NOT_REQUESTED")
    if source.action != "LAB_GATE_EVALUATED_V1":
        raise LabSourceError("LAB_GATE_SOURCE_ACTION_REFUSED")
    artifact = decode_report(source.payload_json.encode("ascii"), max_bytes=MAX_DOCUMENT_BYTES)
    snapshot = artifact.snapshot
    bindings = snapshot.bindings
    _associate(artifact.artifact_id, source.reference.artifact_id, "LAB_GATE_ARTIFACT_MISMATCH")
    _associate(bindings.candidate_version, request.version_id, "LAB_GATE_VERSION_MISMATCH")
    _associate(
        bindings.candidate_spec_sha256,
        context.candidate_spec_sha256,
        "LAB_GATE_CANDIDATE_SPEC_MISMATCH",
    )
    _associate(bindings.niche_ref, request.niche_id, "LAB_GATE_NICHE_MISMATCH")
    _associate(snapshot.policy.policy_ref, request.policy_ref, "LAB_GATE_POLICY_MISMATCH")
    _associate(
        snapshot.policy.policy_sha256, context.policy_sha256, "LAB_GATE_POLICY_HASH_MISMATCH"
    )
    if snapshot.origin != context.origin:
        raise LabSourceError("LAB_GATE_ORIGIN_MISMATCH")
    if bindings.as_of_ns is not None and bindings.as_of_ns > request.recorded_ns:
        raise LabSourceError("LAB_GATE_SOURCE_NOT_AVAILABLE_AS_OF")
    if snapshot.origin.ingested_utc_ns > request.recorded_ns:
        raise LabSourceError("LAB_GATE_ORIGIN_NOT_AVAILABLE_AS_OF")
    return LabGateSource(source.reference, artifact)
