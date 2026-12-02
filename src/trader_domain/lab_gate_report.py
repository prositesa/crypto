"""Immutable per-trial LAB gate evidence and canonical audit payload (pure L0).

The caller supplies the original Core-authored report, persisted ingest origin and exact
policy. This codec never evaluates a gate or computes a metric. An evaluation identity
binds that original numerical input and policy; an artifact identity also binds the supplied
availability, maturity and provenance facts. A later binding snapshot can therefore retain
the original numerical judgement without changing an older UNKNOWN artifact.

The whole registration document is retained as canonical JSON, including all family members.
Its owner validates its existing schema; this module neither imports Core nor introduces a
second registration grammar. Content hashes describe integrity, not source authentication.
"""

import hashlib
from enum import StrEnum
from typing import Annotated, Final, Literal, Self

from pydantic import Field, StrictInt, StrictStr, model_validator

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.lab_gate import LabGateLimits, LabGateResult, LabPromoValues
from trader_domain.lab_records import ReportRecord, RunSeal
from trader_domain.lab_spec import JobSpec, TimeWindow
from trader_domain.lab_vocab import INT64_MAX, LabModel, Nanoseconds, RawDecimal, Ref
from trader_domain.latency_model import Profile
from trader_domain.risk_records import Sha256Hex, plain_object

LAB_GATE_EVALUATED_V1: Final = "LAB_GATE_EVALUATED_V1"
_INPUT_REF_PREFIX: Final = "lab-gate-v1:"
_AuditSequence = Annotated[StrictInt, Field(ge=1, le=INT64_MAX)]


class LabGateQuality(StrEnum):
    """Original LAB data-quality fact; absence is not inferred from a gate verdict."""

    COMPLETE = "COMPLETE"
    INCOMPLETE = "INCOMPLETE"
    UNKNOWN = "UNKNOWN"


class LabGateStatus(StrEnum):
    """Outer evidence status, retaining the separate original numerical gate result."""

    PASS = "PASS"  # noqa: S105  a verdict word, not a credential
    FAIL = "FAIL"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    UNKNOWN = "UNKNOWN"


class LabChampionState(StrEnum):
    """Known niche occupancy, separate from missing champion metadata."""

    ABSENT = "ABSENT"
    PRESENT = "PRESENT"


class LabGateBindings(LabModel):
    """Explicit original facts; None states that the producer has no such fact.

    Times are UTC nanoseconds. In particular, ``as_of_ns`` is an admitted fact supplied by
    the caller, never a clock read made while decoding or retrying an artifact. The job's
    full S8 context already retains its data, code, model and seed identities.
    """

    window: TimeWindow | None = None
    as_of_ns: Nanoseconds | None = None
    available_utc_ns: Nanoseconds | None = None
    matured_utc_ns: Nanoseconds | None = None
    quality: LabGateQuality | None = None
    candidate_version: Ref | None = None
    candidate_spec_sha256: Sha256Hex | None = None
    niche_ref: Ref | None = None
    champion_state: LabChampionState | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    champion_version: Ref | None = None
    champion_spec_sha256: Sha256Hex | None = None
    cost_profile: Profile | None = None
    stress_cost_multiplier: Annotated[RawDecimal, Field(gt=0)] | None = None
    calibration_ref: Ref | None = None
    units_ref: Ref | None = None
    calendar_ref: Ref | None = None
    sampling_ref: Ref | None = None
    dataset_s8_ref: Ref | None = None

    @model_validator(mode="after")
    def _champion_binding(self) -> Self:
        refs = (self.champion_version, self.champion_spec_sha256)
        if self.champion_state is LabChampionState.ABSENT and any(ref is not None for ref in refs):
            raise ValueError("an absent champion has no version or specification reference")
        if self.champion_state is LabChampionState.PRESENT and any(ref is None for ref in refs):
            raise ValueError("a present champion requires both original references")
        # Before champion_state existed, complete references already described a known
        # champion. Partial legacy metadata remains unknown; its original bytes stay valid.
        return self


class LabGatePolicySnapshot(LabModel):
    """Exact supplied evaluator and policy, with missing policy facts kept explicit."""

    promo: LabPromoValues
    limits: LabGateLimits
    policy_ref: Ref | None = None
    policy_sha256: Sha256Hex | None = None
    evaluator_ref: Ref | None = None


class LabGateOrigin(LabModel):
    """The original lab_trial_event row and its particular persisted ingest audit anchor."""

    batch_id: Ref
    trial_ref: Ref
    event_id: Ref
    ingest_audit_sequence: _AuditSequence
    ingest_audit_hash: Sha256Hex
    ingested_utc_ns: Nanoseconds
    job: JobSpec
    seal: RunSeal | None

    @model_validator(mode="after")
    def _exact_job(self) -> Self:
        if self.trial_ref != self.job.trial_ref:
            raise ValueError("gate origin trial belongs to its exact registered job")
        if self.seal is not None and self.seal.job_sha256 != self.job.digest():
            raise ValueError("gate origin seal belongs to its exact registered job")
        return self


class LabGateInputV1(LabModel):
    """Original per-trial evaluation input plus one immutable outer binding snapshot."""

    origin: LabGateOrigin
    registered_batch_json: Annotated[StrictStr, Field(min_length=1)]
    core_report: ReportRecord | None
    policy: LabGatePolicySnapshot
    bindings: LabGateBindings

    @model_validator(mode="after")
    def _original_input(self) -> Self:
        data = self.registered_batch_json.encode("utf-8")
        if canonical_bytes(loads_strict(data)) != data:
            raise ValueError("gate input retains the original whole canonical batch document")
        if hashlib.sha256(data).hexdigest() != self.origin.batch_id:
            raise ValueError("gate family document retains its original registered batch identity")
        if self.core_report is not None:
            self.core_report.require_job(self.origin.job)
        if (
            self.bindings.window is not None
            and self.bindings.window != self.origin.job.experiment.window
        ):
            raise ValueError("gate window belongs to the exact original registered experiment")
        calibration = self.origin.job.context.calibration_ref
        if calibration is not None and self.bindings.calibration_ref not in {None, calibration}:
            raise ValueError("gate calibration reference retains the original S8 context")
        return self


def evaluation_id(snapshot: LabGateInputV1) -> str:
    """Hash original report/origin/family and exact policy, excluding outer bindings only."""
    original = snapshot.model_dump(mode="python", exclude={"bindings"}, warnings="error")
    return hashlib.sha256(canonical_bytes(plain_object(original))).hexdigest()


def _input_ref(evaluation: str, artifact: str) -> str:
    return f"{_INPUT_REF_PREFIX}{evaluation}:{artifact}"


def artifact_ref(snapshot: LabGateInputV1) -> str:
    """Bounded audit input reference for this exact evaluation and full binding snapshot."""
    return _input_ref(evaluation_id(snapshot), snapshot.digest())


def _policy_incomplete(policy: LabGatePolicySnapshot) -> bool:
    return (
        policy.policy_ref is None
        or policy.policy_sha256 is None
        or policy.evaluator_ref is None
        or policy.limits.max_drawdown_fraction is None
        or any(getattr(policy.promo, field) is None for field in LabPromoValues.model_fields)
    )


def _status(snapshot: LabGateInputV1, result: LabGateResult | None) -> LabGateStatus:
    bindings = snapshot.bindings
    champion_fields = {"champion_state", "champion_version", "champion_spec_sha256"}
    champion_known = bindings.champion_state is LabChampionState.ABSENT or (
        bindings.champion_version is not None and bindings.champion_spec_sha256 is not None
    )
    if (
        snapshot.core_report is None
        or snapshot.origin.seal is None
        or result is None
        or _policy_incomplete(snapshot.policy)
        or any(
            getattr(bindings, field) is None
            for field in LabGateBindings.model_fields
            if field not in champion_fields
        )
        or not champion_known
        or bindings.quality is LabGateQuality.UNKNOWN
    ):
        return LabGateStatus.UNKNOWN
    as_of = bindings.as_of_ns
    available = bindings.available_utc_ns
    matured = bindings.matured_utc_ns
    if (
        bindings.quality is LabGateQuality.INCOMPLETE
        or (as_of is not None and available is not None and available > as_of)
        or (as_of is not None and matured is not None and matured > as_of)
        or (as_of is not None and bindings.window is not None and bindings.window.end_ns > as_of)
    ):
        return LabGateStatus.INSUFFICIENT_DATA
    return LabGateStatus(result.verdict.value)


class LabGateReportV1(LabModel):
    """Content-bound immutable LAB_GATE_EVALUATED_V1 audit payload, before its audit receipt."""

    action: Literal["LAB_GATE_EVALUATED_V1"] = LAB_GATE_EVALUATED_V1
    input_ref: Ref
    evaluation_id: Sha256Hex
    artifact_id: Sha256Hex
    snapshot: LabGateInputV1
    gate_result: LabGateResult | None
    status: LabGateStatus

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        evaluation = evaluation_id(self.snapshot)
        artifact = self.snapshot.digest()
        if (
            self.evaluation_id != evaluation
            or self.artifact_id != artifact
            or self.input_ref != _input_ref(evaluation, artifact)
        ):
            raise ValueError("gate artifact identities bind its original input and full snapshot")
        if self.status is not _status(self.snapshot, self.gate_result):
            raise ValueError("gate evidence status follows its saved facts and original result")
        return self


def build_report(snapshot: LabGateInputV1, gate_result: LabGateResult | None) -> LabGateReportV1:
    """Wrap an already obtained numerical result; never invoke or replay its evaluator."""
    evaluation = evaluation_id(snapshot)
    artifact = snapshot.digest()
    return LabGateReportV1(
        input_ref=_input_ref(evaluation, artifact),
        evaluation_id=evaluation,
        artifact_id=artifact,
        snapshot=snapshot,
        gate_result=gate_result,
        status=_status(snapshot, gate_result),
    )


def decode_report(data: bytes, *, max_bytes: int) -> LabGateReportV1:
    """Decode one bounded canonical payload; its original gate result is preserved as stored."""
    if type(data) is not bytes or type(max_bytes) is not int or max_bytes < 1:
        raise ValueError("gate payload requires exact bytes and a positive byte allocation")
    if not data or len(data) > max_bytes:
        raise ValueError("gate payload is empty or exceeds its byte allocation")
    report = LabGateReportV1.from_bytes(data)
    if report.canonical_bytes() != data:
        raise ValueError("gate payload must retain canonical JSON bytes")
    return report
