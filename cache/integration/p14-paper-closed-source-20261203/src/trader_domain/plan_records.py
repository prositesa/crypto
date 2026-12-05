"""Original P10 RuleRequest/type closure for the existing native code-rule composer.

This is the same module/class/codec, with no RuleBook, Stage, FIRE or financial authority.
The original full owner module may append its remaining contracts without a second schema.
"""

from typing import Annotated, Self

from pydantic import BeforeValidator, ValidationInfo, field_serializer, model_validator

from trader_domain.lab_vocab import LabModel, Ref
from trader_domain.learn_adapt import CellKey, ParamSpec, RuleVersion
from trader_domain.plan_vocab import PlanRefusal, PlanSpec, plan_record, plan_spec_of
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
