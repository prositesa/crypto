"""OP11/OP12 rule-candidate records; syntax admission is never financial admission.

The wire reuses plan_record/plan_spec_of and the existing learning models. PAPER
retains the original covering Authority; SIMULATION structurally carries none.
Records are inspection/recovery DATA. Only a fresh RuleBook preparation can return
a current candidate; these bytes grant no RiskGate, journal, intake or OMS effect.
"""

from dataclasses import replace
from decimal import Decimal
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
from trader_domain.plan_eval import PlanState
from trader_domain.plan_intent import PlanAuthority, PlanIntentIds
from trader_domain.plan_stage_use import PlanStageUse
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
from trader_domain.risk_intent import BUDGET_CLASS_OF, AdaptSetId, RiskBook, TradeIntent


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
        if self.book not in (RiskBook.PAPER, RiskBook.SIMULATION, RiskBook.BACKTEST):
            raise ValueError("RuleBook creates only PAPER, SIMULATION or BACKTEST candidates")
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
    if book in (RiskBook.SIMULATION, RiskBook.BACKTEST):
        return RuleEvidence.HYPOTHETICAL
    raise ValueError("RuleBook evidence is PAPER, SIMULATION or BACKTEST only")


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
        if (
            self.request.book in (RiskBook.SIMULATION, RiskBook.BACKTEST)
            and self.authority is not None
        ):
            raise ValueError("SIMULATION and BACKTEST structurally carry no authority")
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


class ExecutionPlanStatus(StrEnum):
    CREATED = "CREATED"
    ADMITTED = "ADMITTED"
    ARMED = "ARMED"
    SUSPENDED = "SUSPENDED"
    TRIGGERED = "TRIGGERED"
    COMPLETED = "COMPLETED"
    REFUSED = "REFUSED"
    EXPIRED = "EXPIRED"
    INVALIDATED = "INVALIDATED"


class ExecutionPlanRequest(LabModel):
    """The original conditional plan and complete existing financial entry template."""

    plan: Plan
    template: TradeIntent
    ids: PlanIntentIds
    family: Ref
    cluster: Ref
    adapt_set_id: Ref

    @model_validator(mode="after")
    def _paper_entry(self) -> Self:
        if self.template.book is not RiskBook.PAPER:
            raise ValueError("this execution book is PAPER only")
        if validate_plan(self.plan):
            raise ValueError("plan must pass the existing grammar")
        if self.template.strategy_version_id != self.ids.strategy_version_id:
            raise ValueError("strategy version is supplied by the same registry")
        return self

    @field_serializer("plan")
    def _serialize_plan(self, value: PlanSpec) -> dict[str, object]:
        return plan_record(value)

    @property
    def admitted(self) -> AdmittedPlan:
        return cast("AdmittedPlan", admit_plan(self.plan))


class ExecutionPlanRecord(LabModel):
    """Journal state; decoding never rearms, re-admits or dispatches a plan."""

    schema_version: Annotated[StrictInt, Field(ge=1, le=1)] = 1
    request: ExecutionPlanRequest
    revision: Annotated[StrictInt, Field(ge=0)]
    status: ExecutionPlanStatus
    observed_utc_ns: Annotated[StrictInt, Field(ge=0)]
    authority: PlanAuthority | None
    not_after_utc_ns: Annotated[StrictInt, Field(ge=0)]
    evaluator_state: PlanState
    fire_seq: StrictInt | None
    fire_ref_price: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)] | None = None
    fire_adapt_set_id: AdaptSetId | None = None
    fire_stage_use: PlanStageUse | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    intent: TradeIntent | None
    reason: Ref | None

    @model_validator(mode="after")
    def _lifecycle(self) -> Self:
        until = self.request.plan.valid_until_ms * 1_000_000
        if self.not_after_utc_ns > until:
            raise ValueError("a record never extends the original plan deadline")
        if self.authority is not None and self.not_after_utc_ns > self.authority.not_after(
            self.request.admitted
        ):
            raise ValueError("deadline cannot exceed the observed registered authority")
        if (
            self.status
            in (
                ExecutionPlanStatus.ADMITTED,
                ExecutionPlanStatus.ARMED,
                ExecutionPlanStatus.TRIGGERED,
                ExecutionPlanStatus.COMPLETED,
            )
            and self.authority is None
        ):
            raise ValueError("an executable PAPER state requires observed authority")
        if self.status in (ExecutionPlanStatus.TRIGGERED, ExecutionPlanStatus.COMPLETED):
            if (
                self.fire_seq is None
                or self.intent is None
                or self.fire_ref_price is None
                or self.fire_adapt_set_id is None
            ):
                raise ValueError("a triggered record retains its original fire and intent")
            intent = self.intent
            # The executable-state check above already requires this authority.
            authority = cast("PlanAuthority", self.authority)
            if (
                intent.lineage_id != self.request.plan.lineage_id
                or intent.plan_id != self.plan_id
                or intent.budget_class is not BUDGET_CLASS_OF[self.request.plan.authority]
                or intent.authority_size_factor != authority.factor
                or intent.not_after_utc_ns != self.not_after_utc_ns
                or intent.fire_ref_price != self.fire_ref_price
                or intent.adapt_set_id != self.fire_adapt_set_id
            ):
                raise ValueError("retained fire facts must equal the original OP2 intent")
            stage_use = self.fire_stage_use
            if stage_use is not None and (
                stage_use.context.plan_id != self.plan_id
                or stage_use.context.fire_seq != self.fire_seq
                or stage_use.context.ids != self.request.ids
                or stage_use.context.instrument != self.request.template.instrument_key
                or stage_use.context.instrument != intent.instrument_key
                or stage_use.context.fire_utc_ns != intent.created_utc_ns
                or stage_use.context.ids.strategy_version_id != intent.strategy_version_id
                or stage_use.context.ids.decision_id != intent.decision_id
                or stage_use.context.ids.opportunity_id != intent.opportunity_id
                or intent.trigger_ref != f"{self.plan_id}#{stage_use.context.ids.occurrence}"
            ):
                raise ValueError("stage-use coordinates must match the original triggered record")
        elif (
            self.intent is not None
            or self.fire_seq is not None
            or self.fire_ref_price is not None
            or self.fire_adapt_set_id is not None
            or self.fire_stage_use is not None
        ):
            raise ValueError("only triggered/completed states retain a fire")
        if (
            self.status
            in (
                ExecutionPlanStatus.REFUSED,
                ExecutionPlanStatus.EXPIRED,
                ExecutionPlanStatus.INVALIDATED,
                ExecutionPlanStatus.SUSPENDED,
            )
            and self.reason is None
        ):
            raise ValueError("a refusal/terminal/suspended state records its real reason")
        return self

    @property
    def plan_id(self) -> str:
        return self.request.admitted.plan_id


class PlanTransition(LabModel):
    """One exact next revision prepared for the existing Store transaction."""

    previous_revision: Annotated[StrictInt, Field(ge=0)]
    record: ExecutionPlanRecord

    @model_validator(mode="after")
    def _next_revision(self) -> Self:
        if self.record.revision != self.previous_revision + 1:
            raise ValueError("a pending transition is exactly the next original revision")
        return self


class PendingPlanFire(LabModel):
    """An immutable prepared batch, NOT evidence that TX1 committed.

    The primary is first and is the only TRIGGERED row. All peers are suspended
    in that same original PAPER symbol/book OCO group. The native P5 owner must
    persist every transition in its one TX1 before any venue effect.
    """

    transitions: Annotated[tuple[PlanTransition, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _one_fire(self) -> Self:
        first = self.transitions[0].record
        if first.status is not ExecutionPlanStatus.TRIGGERED or first.intent is None:
            raise ValueError("the first transition is the single exact retained FIRE")
        if (
            first.intent.book is not first.request.template.book
            or first.intent.reference_symbol != first.request.plan.symbol
            or first.intent.instrument_key != first.request.template.instrument_key
        ):
            raise ValueError("the pending intent is the primary original book and instrument")
        ids = [t.record.plan_id for t in self.transitions]
        if len(set(ids)) != len(ids):
            raise ValueError("a batch changes each original plan once")
        for transition in self.transitions[1:]:
            peer = transition.record
            if (
                peer.status is not ExecutionPlanStatus.SUSPENDED
                or peer.reason != "OCO_UNTIL_FLAT"
                or peer.request.template.book is not first.request.template.book
                or peer.request.plan.symbol != first.request.plan.symbol
            ):
                raise ValueError("every peer is a suspended member of the same original OCO group")
        return self

    @property
    def primary(self) -> ExecutionPlanRecord:
        return self.transitions[0].record

    @property
    def intent(self) -> TradeIntent:
        return cast("TradeIntent", self.primary.intent)

    @property
    def plan_id(self) -> str:
        return self.primary.plan_id
