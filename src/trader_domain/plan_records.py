"""Original P10 RuleRequest/type closure for the existing native code-rule composer.

This is the same module/class/codec, with no RuleBook, Stage, FIRE or financial authority.
The original full owner module may append its remaining contracts without a second schema.
"""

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

from trader_domain.lab_vocab import LabModel, Ref
from trader_domain.learn_adapt import CellKey, ParamSpec, RuleVersion
from trader_domain.plan_eval import PlanState
from trader_domain.plan_intent import PlanAuthority, PlanIntentIds
from trader_domain.plan_stage_use import PlanStageUse
from trader_domain.plan_vocab import (
    AdmittedPlan,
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
