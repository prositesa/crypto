"""OP11/OP12 rule-candidate records; syntax admission is never financial admission.

The wire reuses plan_record/plan_spec_of and the existing learning models. PAPER
retains the original covering Authority; SIMULATION structurally carries none.
Records are inspection/recovery DATA. Only a fresh RuleBook preparation can return
a current candidate; these bytes grant no RiskGate, journal, intake or OMS effect.
"""

from dataclasses import replace
from enum import StrEnum
from typing import Annotated, Self, cast

from pydantic import (
    BeforeValidator,
    Field,
    StrictInt,
    ValidationInfo,
    field_serializer,
    model_validator,
)

from trader_domain.arming import (
    ARM_ID_PREFIX,
    SIZE_FACTORS,
    Authority,
    CoverageMiss,
)
from trader_domain.canonical_json import CONTENT_ID_CHARS, CROCKFORD_ALPHABET
from trader_domain.lab_vocab import LabModel, Ref
from trader_domain.learn_adapt import AdaptId, CellBinding, CellKey, ParamSpec, RuleVersion
from trader_domain.plan_vocab import (
    AdmittedPlan,
    Fault,
    PlanOrigin,
    PlanRefusal,
    PlanSpec,
    admit_plan,
    plan_record,
    plan_spec_of,
    validate_plan,
)
from trader_domain.risk_intent import RiskBook


def _native_book(value: object, info: ValidationInfo) -> object:
    if info.mode == "python" and type(value) is not RiskBook:
        raise TypeError("book must be a native RiskBook")
    return value


def _native_plan(value: object, info: ValidationInfo) -> PlanSpec:
    if isinstance(value, PlanSpec):
        return value
    if info.mode == "json":
        parsed = plan_spec_of(value)
        if isinstance(parsed, PlanRefusal):
            raise ValueError("the plan record is refused by the original grammar")
        return parsed
    raise TypeError("plan must be a PlanSpec")


Book = Annotated[RiskBook, BeforeValidator(_native_book)]
Plan = Annotated[PlanSpec, BeforeValidator(_native_plan)]
Milliseconds = Annotated[StrictInt, Field(ge=0)]


class RuleStatus(StrEnum):
    CANDIDATE = "CANDIDATE"
    EXPIRED = "EXPIRED"
    INVALIDATED = "INVALIDATED"


class RuleEvidence(StrEnum):
    UNVALIDATED = "UNVALIDATED"
    HYPOTHETICAL = "HYPOTHETICAL"


class RuleReason(StrEnum):
    PLAN_INVALID = "PLAN_INVALID"
    PLAN_KIND = "PLAN_KIND"
    VERSION_MISMATCH = "VERSION_MISMATCH"
    UNREGISTERED_LINEAGE = "UNREGISTERED_LINEAGE"
    REGISTRATION_MISMATCH = "REGISTRATION_MISMATCH"
    VERSION_UNAVAILABLE = "VERSION_UNAVAILABLE"
    PARAMETER_MISSING = "PARAMETER_MISSING"
    PARAMETER_VALUE = "PARAMETER_VALUE"
    CELL_MISMATCH = "CELL_MISMATCH"
    CELL_UNAVAILABLE = "CELL_UNAVAILABLE"
    CELL_INACTIVE = "CELL_INACTIVE"
    ADAPTATION_CHANGED = "ADAPTATION_CHANGED"
    NO_AUTHORITY = "NO_AUTHORITY"
    AUTHORITY_CHANGED = "AUTHORITY_CHANGED"
    ORIGIN_CONFLICT = "ORIGIN_CONFLICT"
    CAPACITY = "CAPACITY"
    EXPIRED = "EXPIRED"
    RESTART_GAP = "RESTART_GAP"
    CALLER_INVALIDATED = "CALLER_INVALIDATED"


class RuleRequest(LabModel):
    """One caller's original setup/cycle identity and code-built conditional plan.

    origin_id is supplied, never derived from the current clock on a retry.
    registrations are the numeric bindings used by this code-built template; a
    discrete parameter such as crp3 n keeps its own approved RuleSpec validator.
    This record does not approve a catalogue or create missing strategy clauses.
    """

    origin_id: Ref
    book: Book
    plan: Plan
    version: RuleVersion
    registrations: tuple[ParamSpec, ...]
    cell: CellKey
    family: Ref
    cluster: Ref

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if self.book not in (RiskBook.PAPER, RiskBook.SIMULATION):
            raise ValueError("RuleBook creates only PAPER or SIMULATION candidates")
        names = tuple(item.name for item in self.registrations)
        if names != tuple(sorted(set(names))):
            raise ValueError("numeric registrations are unique in name order")
        return self

    @field_serializer("plan")
    def _plan_record(self, value: PlanSpec) -> dict[str, object]:
        return plan_record(value)


def evidence_for(book: RiskBook) -> RuleEvidence:
    if type(book) is not RiskBook:
        raise TypeError("book must be a native RiskBook")
    if book is RiskBook.PAPER:
        return RuleEvidence.UNVALIDATED
    if book is RiskBook.SIMULATION:
        return RuleEvidence.HYPOTHETICAL
    raise ValueError("RuleBook evidence is PAPER or SIMULATION only")


def _check_authority(authority: Authority) -> None:
    """Ordinary decoded authority fields; no source/defining-origin attestation."""
    body = authority.arm_id.removeprefix(ARM_ID_PREFIX)
    if (
        not authority.arm_id.startswith(ARM_ID_PREFIX)
        or len(body) != CONTENT_ID_CHARS
        or any(char not in CROCKFORD_ALPHABET for char in body)
    ):
        raise ValueError("authority needs the original arm_ identity")
    if authority.valid_until_ms < 0:
        raise ValueError("authority expiry is a non-negative int")
    if authority.size_factor not in SIZE_FACTORS:
        raise ValueError("authority factor is one of the original arming factors")
    if not authority.scope_value:
        raise ValueError("authority scope value is not empty")


class RuleRecord(LabModel):
    """An immutable materialization or its terminal disposition, never an execution pass.

    request preserves the original deadline. effective_until_ms can only shorten it.
    The PlanSpec authority enum names its required grammar kind; only this record
    authority field is an actual covering fact (always None in SIMULATION).
    A terminal expiry tombstone may have no adaptation/authority facts because it
    expired before materialization; absence is explicit, never a healthy substitute.
    """

    schema_version: Annotated[StrictInt, Field(ge=1, le=1)] = 1
    request: RuleRequest
    effective_until_ms: Milliseconds
    prepared_at_ms: Milliseconds
    adapt_set_id: AdaptId | None
    cell: CellBinding | None
    authority: Authority | None
    status: RuleStatus
    reason: RuleReason | None
    evidence: RuleEvidence

    @model_validator(mode="after")
    def _bindings(self) -> Self:
        original = self.request.plan
        if original.origin not in (PlanOrigin.RULE, PlanOrigin.FAST):
            raise ValueError("a rule record holds a code-rule plan")
        if (
            original.rv != self.request.version.rule_version_id
            or original.lineage_id != self.request.version.lineage_id
            or self.request.cell.lineage_id != original.lineage_id
        ):
            raise ValueError("record version, lineage and cell must match")
        if not original.activated_at_ms < self.effective_until_ms <= original.valid_until_ms:
            raise ValueError("effective expiry only shortens the original valid lifetime")
        faults = validate_plan(replace(original, valid_until_ms=self.effective_until_ms))
        if faults:
            raise ValueError("the effective plan must pass original syntax admission")
        return self

    @model_validator(mode="after")
    def _adaptation_and_status(self) -> Self:
        if self.evidence is not evidence_for(self.request.book):
            raise ValueError("evidence stays bound to its PAPER or SIMULATION book")
        if (self.cell is None) != (self.adapt_set_id is None):
            raise ValueError("adaptation cell and set reference are observed together")
        if self.cell is not None and self.cell.cell != self.request.cell:
            raise ValueError("record cell is the requested cell")
        if self.status is RuleStatus.CANDIDATE:
            if self.reason is not None or self.cell is None:
                raise ValueError("a candidate needs adaptation facts and no terminal reason")
            if self.request.book is RiskBook.PAPER and self.authority is None:
                raise ValueError("a PAPER candidate needs its actual covering authority")
        elif self.reason is None:
            raise ValueError("a terminal record names its reason")
        if self.status is RuleStatus.EXPIRED and self.reason is not RuleReason.EXPIRED:
            raise ValueError("an expired record has the expiry reason")
        if self.request.book is RiskBook.SIMULATION and self.authority is not None:
            raise ValueError("SIMULATION structurally carries no authority")
        if self.authority is not None:
            _check_authority(self.authority)
            if self.effective_until_ms > self.authority.valid_until_ms:
                raise ValueError("effective expiry cannot exceed original arming expiry")
        return self

    @property
    def admitted(self) -> AdmittedPlan:
        """Original grammar/id admission only; not P4 feasibility or durable admission."""
        return cast(
            "AdmittedPlan",
            admit_plan(replace(self.request.plan, valid_until_ms=self.effective_until_ms)),
        )


class RuleRefusal(LabModel):
    reason: RuleReason
    coverage_miss: CoverageMiss | None = None
    plan_faults: tuple[Fault, ...] = ()
