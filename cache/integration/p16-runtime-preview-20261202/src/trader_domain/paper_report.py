"""Native PAPER-gate DATA and its canonical audit-payload codec.

The original evidence/gate kernels own the numbers and verdict. This envelope
retains their typed results and original source bindings; it evaluates neither
the gate nor champion vetoes. Missing bindings remain UNKNOWN. No record here
is LIVE admission, a readiness lock or a financial effect.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Annotated, Final, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    StrictBool,
    StrictInt,
    StrictStr,
    model_validator,
)

from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.lab_vocab import Ref as NativeLabRef
from trader_domain.learn_observations import PaperObservation
from trader_domain.learn_records import TrainingOrigin
from trader_domain.live_ladder import (
    ConsistencyAction,
    ConsistencyReason,
    ConsistencyResult,
    ConsistencyVerdict,
)
from trader_domain.paper_evidence import PaperEvidence
from trader_domain.paper_gate import PaperGateFacts, PaperGateThresholds, PaperGateVerdict
from trader_domain.paper_readiness import ReadinessStatus
from trader_domain.risk_intent import RiskBook, StrategyVersionId
from trader_domain.risk_records import Sha256Hex

PAPER_GATE_EVALUATED_V1: Final = "PAPER_GATE_EVALUATED_V1"
# The existing PromotionDesk SourceDocument's maximum entire audit payload.
MAX_PAPER_REPORT_BYTES: Final = 262_144
# Existing V1 document coordinates retain their original 200-character ABI.
# They are opaque text; actual Lab projection fields retain their native type.
Ref = Annotated[StrictStr, Field(min_length=1, max_length=200)]
UtcNs = Annotated[StrictInt, Field(ge=0, le=(1 << 63) - 1)]
Count = Annotated[StrictInt, Field(ge=0)]


class _Data(BaseModel):
    # Original ConsistencyResult may retain a nonfinite binary64 z with UNKNOWN.
    # Its hex DATA encoding below has no JSON float; native financial/Decimal
    # constructors retain their own finite/range validation.
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, allow_inf_nan=True)


class PaperReportWindow(_Data):
    """Core UTC cuts only; exchange timestamps remain inside original observations."""

    window_ref: Ref
    from_utc_ns: UtcNs | None
    through_utc_ns: UtcNs | None
    as_of_ns: UtcNs
    available_ns: UtcNs | None
    matured_ns: UtcNs | None
    complete_history: StrictBool | None
    coverage_reason: Ref | None

    @model_validator(mode="after")
    def _chronology(self) -> Self:
        if (
            self.from_utc_ns is not None
            and self.through_utc_ns is not None
            and self.from_utc_ns > self.through_utc_ns
        ) or (self.through_utc_ns is not None and self.through_utc_ns > self.as_of_ns):
            raise ValueError("original PAPER window chronology differs from its Core UTC cut")
        return self


class PaperReportCoverage(_Data):
    """Original raw-training scan witness; this is not universal PAPER-history coverage."""

    coverage_scope: Literal["TRAINING_OBSERVATION_CUT"]
    scan_complete: StrictBool
    training_audit_highwater: Count | None
    pages: Count
    scanned_rows: Count
    next_cursor: StrictStr
    has_more: StrictBool
    max_pages: Annotated[StrictInt, Field(gt=0)]
    max_rows: Annotated[StrictInt, Field(gt=0)]


def _absent(value: object) -> bool:
    return value is None


class PaperStressSource(_Data):
    """Identity of an actual separate 2x-STRESS result, supplied by its owner."""

    source_ref: Ref
    payload_sha256: Sha256Hex
    book: Literal[RiskBook.PAPER]
    lineage_ref: Ref
    cost_model_version: NativeLabRef
    fill_model_version: Ref
    calibration_version: Ref
    multiplier: Literal[2]


class PaperFamilyMember(_Data):
    version_id: StrategyVersionId
    lineage_ref: Ref
    source_ref: Ref


class PaperRegisteredFamily(_Data):
    """Original registration/batch facts; a missing roster is not reconstructed."""

    family_ref: Ref
    batch_ref: Ref
    registration_source_ref: Ref
    members: tuple[PaperFamilyMember, ...] | None
    complete: StrictBool | None


class PaperReportBindings(_Data):
    policy_ref: Ref | None
    policy_sha256: Sha256Hex | None
    model_ref: Ref | None
    model_version: Ref | None
    spec_ref: Ref | None
    spec_sha256: Sha256Hex | None
    version_id: StrategyVersionId
    niche_ref: Ref | None
    champion_state: Literal["ABSENT", "PRESENT"] | None
    champion_ref: Ref | None
    source_origin: TrainingOrigin
    book: Literal[RiskBook.PAPER]
    cost_model_version: NativeLabRef
    fill_model_version: Ref | None
    calibration_version: Ref | None
    stress_2x: PaperStressSource | None
    sampling_convention: Ref | None
    calendar_convention: Ref | None
    unit_convention: Ref | None
    multiple_testing: Literal["ABSOLUTE", "E_LOND", "E_BH"] | None
    multiple_testing_source_ref: Ref | None
    family: PaperRegisteredFamily | None

    @model_validator(mode="after")
    def _identity(self) -> Self:
        if self.champion_state == "ABSENT" and self.champion_ref is not None:
            raise ValueError("an absent original niche champion cannot name a champion")
        if self.stress_2x is not None and (
            self.stress_2x.cost_model_version != self.cost_model_version
            or self.stress_2x.fill_model_version != self.fill_model_version
            or self.stress_2x.calibration_version != self.calibration_version
        ):
            raise ValueError(
                "STRESS2 source must retain the same original cost/fill/calibration versions"
            )
        return self

    def missing(self) -> tuple[str, ...]:
        names = (
            "policy_ref",
            "policy_sha256",
            "model_ref",
            "model_version",
            "spec_ref",
            "spec_sha256",
            "niche_ref",
            "champion_state",
            "fill_model_version",
            "calibration_version",
            "stress_2x",
            "sampling_convention",
            "calendar_convention",
            "unit_convention",
            "multiple_testing",
            "multiple_testing_source_ref",
        )
        missing = [name for name in names if getattr(self, name) is None]
        if self.champion_state == "PRESENT" and self.champion_ref is None:
            missing.append("champion_ref")
        return tuple(missing)


class PaperReportSource(_Data):
    """Original source/outcome references, including excluded and UNKNOWN rows."""

    observation: PaperObservation
    outcome_ref: NativeLabRef
    disposition: Literal["INCLUDED", "EXCLUDED"]
    reason: Ref | None


class PaperGateMeasurements(_Data):
    """Actual original measurement supplier's cut and ordered sample references.

    References retain source custody; no local hash or flag attests that a
    supplier exists. The Core owner supplies this record from that supplier.
    """

    source_ref: Ref
    payload_sha256: Sha256Hex
    window_ref: Ref
    from_utc_ns: UtcNs
    through_utc_ns: UtcNs
    as_of_ns: UtcNs
    bindings: PaperReportBindings
    sources: tuple[PaperReportSource, ...]
    facts: PaperGateFacts

    def bind_to(
        self,
        window: PaperReportWindow,
        bindings: PaperReportBindings,
        lineage_ref: str,
        sources: tuple[PaperReportSource, ...],
    ) -> None:
        if (
            (self.window_ref, self.from_utc_ns, self.through_utc_ns, self.as_of_ns)
            != (window.window_ref, window.from_utc_ns, window.through_utc_ns, window.as_of_ns)
            or self.bindings != bindings
            or self.sources != sources
            or self.facts.lineage_ref != lineage_ref
            or self.facts.champion_ref != bindings.champion_ref
        ):
            raise ValueError("original gate measurements belong to another source/window/sample")


class PaperGateArtifact(_Data):
    _legacy_wire: bytes | None = PrivateAttr(default=None)

    kind: Literal["PAPER_GATE_EVALUATED_V1"]
    artifact_id: Ref
    lineage_ref: Ref
    window: PaperReportWindow
    bindings: PaperReportBindings
    measurements: PaperGateMeasurements | None
    evidence: PaperEvidence | None
    facts: PaperGateFacts | None
    thresholds: PaperGateThresholds
    verdict: PaperGateVerdict | None
    sources: tuple[PaperReportSource, ...]
    after_id: StrictStr
    limit: Annotated[StrictInt, Field(gt=0)]
    returned_rows: Count
    duplicate_rows: Count
    coverage: PaperReportCoverage | None = Field(default=None, exclude_if=_absent)

    @model_validator(mode="after")
    def _bindings(self) -> Self:
        if self.evidence is not None and self.evidence.book is not RiskBook.PAPER:
            raise ValueError("PAPER report cannot pool another book")
        if self.facts is not None and (
            self.facts.lineage_ref != self.lineage_ref
            or self.facts.champion_ref != self.bindings.champion_ref
        ):
            raise ValueError("original gate facts belong to another lineage/champion")
        if self.verdict is not None and self.verdict.lineage_ref != self.lineage_ref:
            raise ValueError("original gate verdict belongs to another lineage")
        if (
            self.bindings.stress_2x is not None
            and self.bindings.stress_2x.lineage_ref != self.lineage_ref
        ):
            raise ValueError("original STRESS2 source belongs to another lineage")
        if self.measurements is not None:
            self.measurements.bind_to(self.window, self.bindings, self.lineage_ref, self.sources)
        return self

    @property
    def missing(self) -> tuple[str, ...]:
        missing = list(self.bindings.missing())
        missing.extend(
            name
            for name in ("evidence", "facts", "verdict", "measurements")
            if getattr(self, name) is None
        )
        family = self.bindings.family
        if self.bindings.multiple_testing == "E_BH" and (
            family is None
            or not family.members
            or family.complete is not True
            or not any(
                member.version_id == self.bindings.version_id
                and member.lineage_ref == self.lineage_ref
                for member in family.members
            )
        ):
            missing.append("registered_family")
        for name in ("from_utc_ns", "through_utc_ns", "available_ns", "matured_ns"):
            value = getattr(self.window, name)
            if value is None or (
                name in {"available_ns", "matured_ns"} and value > self.window.as_of_ns
            ):
                missing.append(name)
        return tuple(missing)

    @property
    def status(self) -> ReadinessStatus:
        """PAPER evidence DATA, never permission to trade or a LIVE readiness lock."""
        if self._legacy_wire is not None:
            value = loads_strict(self._legacy_wire)
            if isinstance(value, dict):
                return ReadinessStatus(value["status"])
        if self.verdict is None:
            return ReadinessStatus.UNKNOWN
        if self.verdict.overall is ReadinessStatus.FAIL:
            return ReadinessStatus.FAIL
        if self.missing:
            return ReadinessStatus.UNKNOWN
        return self.verdict.overall

    def payload(self) -> dict[str, object]:
        """All audit payload fields; native Decimal quantum is retained as text.

        The original consistency producer's binary64 z is exact hex text so the
        canonical JSON itself contains no float. No statistic is recomputed.
        """
        value: dict[str, object] = self.model_dump(mode="json")
        if self._legacy_wire is not None:
            original = loads_strict(self._legacy_wire)
            if not isinstance(original, dict):
                raise TypeError("original audit payload is not an object")
            return original
        _encode_consistency(value["facts"], self.facts)
        measured = value["measurements"]
        if self.measurements is not None and isinstance(measured, dict):
            _encode_consistency(measured["facts"], self.measurements.facts)
        _optional_observation_context(value)
        value["status"] = self.status.value
        value["missing"] = list(self.missing)
        return value

    def canonical_bytes(self) -> bytes:
        raw = canonical_bytes(self.payload())
        if len(raw) > MAX_PAPER_REPORT_BYTES:
            raise ValueError("PAPER report exceeds the original SourceDocument bound")
        return raw

    def payload_sha256(self) -> str:
        return canonical_sha256(self.payload())

    def _preserve_legacy_wire(self, raw: bytes) -> None:
        self._legacy_wire = raw

    @classmethod
    def from_bytes(cls, raw: bytes) -> Self:
        if type(raw) is not bytes or not 0 < len(raw) <= MAX_PAPER_REPORT_BYTES:
            raise ValueError("bounded native PAPER report bytes required")
        decoded = loads_strict(raw)
        if not isinstance(decoded, dict) or canonical_bytes(decoded) != raw:
            raise ValueError("canonical native PAPER report required")
        decoded.pop("status", None)
        decoded.pop("missing", None)
        consistency = _take_consistency(decoded.get("facts"))
        measured = decoded.get("measurements")
        measured_consistency = (
            _take_consistency(measured.get("facts")) if isinstance(measured, dict) else None
        )
        result = cls.model_validate_json(canonical_bytes(decoded), strict=True)
        updates: dict[str, object] = {}
        if consistency is not None:
            if result.facts is None:
                raise ValueError("original consistency requires its native facts")
            updates["facts"] = replace(result.facts, consistency=consistency)
        if measured_consistency is not None:
            if result.measurements is None:
                raise ValueError("original measured consistency requires its source facts")
            updates["measurements"] = PaperGateMeasurements.model_validate(
                {
                    **dict(result.measurements),
                    "facts": replace(result.measurements.facts, consistency=measured_consistency),
                },
                strict=True,
            )
        result = cls.model_validate({**dict(result), **updates}, strict=True)
        if result.canonical_bytes() != raw:
            # The first V1 producer recorded an extra complete-history UNKNOWN
            # in derived metadata. Preserve that historical payload/hash as
            # recorded; new reports do not impose that unrequested census.
            legacy = result.payload()
            missing = legacy["missing"]
            if result.coverage is not None or not isinstance(missing, list):
                raise ValueError("PAPER report codec did not retain the original canonical payload")
            missing.append("complete_history")
            if result.verdict is not None and result.verdict.overall is not ReadinessStatus.FAIL:
                legacy["status"] = ReadinessStatus.UNKNOWN.value
            if canonical_bytes(legacy) != raw:
                raise ValueError("PAPER report codec did not retain the original canonical payload")
            cls._preserve_legacy_wire(result, raw)
        return result


class PaperGateReceipt(_Data):
    """Actual committed Core AuditLog coordinates; not a synthetic SourceDocument."""

    artifact_id: Ref
    audit_sequence: Annotated[StrictInt, Field(ge=1)]
    payload_sha256: Sha256Hex


def _encode_consistency(value: object, facts: PaperGateFacts | None) -> None:
    if facts is None or facts.consistency is None:
        return
    if not isinstance(value, dict) or not isinstance(value["consistency"], dict):
        raise TypeError("native facts serialization is not an object")
    z = facts.consistency.z
    value["consistency"]["z"] = None if z is None else z.hex()


def _optional_observation_context(value: dict[str, object]) -> None:
    """New nullable projection fields must not change older artifact bytes."""
    groups = [value.get("sources")]
    measurements = value.get("measurements")
    if isinstance(measurements, dict):
        groups.append(measurements.get("sources"))
    for sources in groups:
        if not isinstance(sources, list):
            continue
        for source in sources:
            if not isinstance(source, dict) or not isinstance(source.get("observation"), dict):
                continue
            observation = source["observation"]
            for name in ("trade_intent_id", "decision_id"):
                if observation.get(name) is None:
                    observation.pop(name, None)


def _take_consistency(facts: object) -> ConsistencyResult | None:
    if not isinstance(facts, dict) or facts.get("consistency") is None:
        return None
    data = facts["consistency"]
    if not isinstance(data, dict) or set(data) != {"verdict", "action", "reason", "z"}:
        raise ValueError("original consistency record fields required")
    z = data["z"]
    if z is not None and type(z) is not str:
        raise ValueError("original binary64 consistency value must be hex text")
    result = ConsistencyResult(
        ConsistencyVerdict(data["verdict"]),
        ConsistencyAction(data["action"]),
        ConsistencyReason(data["reason"]),
        None if z is None else float.fromhex(z),
    )
    facts["consistency"] = None
    return result
