"""The normal-entry management command shared by Core and L0 consumers.

This is the same validated DATA previously defined in positions.manager. Its
original Core horizon, SYSTEM provenance and trigger cursor grant no authority
without the actual execution owner's checks.
"""

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Annotated

from pydantic import Field

from trader_domain.manage_vocab import (
    INTENT_ACTION_OF,
    ManageStep,
    PlannedTakeProfit,
    TakeProfitKind,
)
from trader_domain.management_horizon import ManagementOperationHorizonV1
from trader_domain.risk_intent import (
    MAX_REF_CHARS,
    MAX_TAKE_PROFITS,
    IntentAction,
    OrderKind,
    TradeIntent,
)


def validate_management_whole(value: int, name: str) -> None:
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a nonnegative native integer")


def validate_management_reference(value: str) -> None:
    if (
        type(value) is not str
        or not value
        or len(value) > MAX_REF_CHARS
        or any(not "!" <= c <= "~" for c in value)
    ):
        raise ValueError("event references must be nonempty printable ASCII")


@dataclass(frozen=True, slots=True, kw_only=True)
class ManagementRequest:
    """One SYSTEM code decision, to be checked again by P5 before dispatch.

    step.quantity is exact. The finite decimal REDUCE fraction rounds down if its
    rational is repeating; the execution port must never exceed step.quantity and
    must derive the actual step-aligned size using its existing P5 sizing path.
    decision_step is this command's ordinal in the original deciding evaluation;
    re-preparation preserves it when the intent id or even an exit action changes.
    operation_horizon retains the original Core call, not the trigger event or
    the DB wait bound. None is legacy DATA, never execution authority.
    """

    intent: TradeIntent
    state_ver: int
    step: ManageStep
    event_ref: str
    created_ns: int
    parent_decision_id: str
    decision_step: int
    source: str = "SYSTEM"
    operation_horizon: Annotated[
        ManagementOperationHorizonV1 | None, Field(exclude_if=lambda value: value is None)
    ] = None

    def __post_init__(self) -> None:
        validate_management_whole(self.state_ver, "request state version")
        validate_management_whole(self.created_ns, "request time")
        validate_management_whole(self.decision_step, "decision step")
        validate_management_reference(self.event_ref)
        validate_management_reference(self.parent_decision_id)
        object.__setattr__(self, "step", replace(self.step))
        if self.operation_horizon is not None and not isinstance(
            self.operation_horizon, ManagementOperationHorizonV1
        ):
            raise TypeError("native original management operation horizon required")
        if self.source != "SYSTEM" or self.intent.action is not INTENT_ACTION_OF[self.step.action]:
            raise ValueError("a management request carries its SYSTEM action")
        if self.parent_decision_id != self.intent.decision_id:
            raise ValueError("management must retain its parent decision provenance")
        if self.intent.trigger_ref != self.event_ref:
            raise ValueError("request and intent trigger differ")
        if self.intent.created_utc_ns != self.created_ns:
            raise ValueError("request and intent time differ")


@dataclass(frozen=True, slots=True, kw_only=True)
class TakeProfitRequest:
    """An actual ordinary TP Pending command, not a fabricated management step.

    Core saves its original planner parts and reserves their budget in the same
    FULL as this command. Risk still evaluates the real reducing TradeIntent;
    the existing execution owner checks the Pending/Core row, fresh source,
    Guard and original horizon before a native order can be placed.
    """

    intent: TradeIntent
    plan: PlannedTakeProfit
    kind: TakeProfitKind
    original_prices: tuple[Decimal, ...]
    held_quantity: Decimal
    state_ver: int
    event_ref: str
    source_event_ref: str
    created_ns: int
    parent_decision_id: str
    decision_step: int
    operation_horizon: ManagementOperationHorizonV1
    source: str = "SYSTEM"

    def __post_init__(self) -> None:
        if type(self.plan) is not PlannedTakeProfit or type(self.kind) is not TakeProfitKind:
            raise TypeError("actual original TP plan and frozen execution kind required")
        if (
            type(self.original_prices) is not tuple
            or not self.plan.target.through <= len(self.original_prices) <= MAX_TAKE_PROFITS
            or any(
                type(value) is not Decimal or not value.is_finite() or value <= 0
                for value in self.original_prices
            )
            or self.original_prices[self.plan.target.through - 1] != self.plan.target.price
        ):
            raise ValueError("the complete original TP planner price vector is required")
        if (
            type(self.held_quantity) is not Decimal
            or not self.held_quantity.is_finite()
            or self.held_quantity <= 0
            or self.plan.target.quantity > self.held_quantity
        ):
            raise ValueError("TP quantity is bounded by the actual positive owned quantity")
        for value, name in (
            (self.state_ver, "TP state version"),
            (self.created_ns, "TP request time"),
            (self.decision_step, "TP decision step"),
        ):
            validate_management_whole(value, name)
        for reference in (self.event_ref, self.source_event_ref, self.parent_decision_id):
            validate_management_reference(reference)
        if type(self.operation_horizon) is not ManagementOperationHorizonV1:
            raise TypeError("the original actual Core TP operation horizon is required")
        action = (
            IntentAction.CLOSE
            if self.plan.target.quantity == self.held_quantity
            else IntentAction.REDUCE
        )
        limit = self.kind is TakeProfitKind.REDUCE_ONLY_LIMIT
        if (
            self.source != "SYSTEM"
            or self.intent.action is not action
            or self.intent.decision_id != self.parent_decision_id
            or self.intent.trigger_ref != self.event_ref
            or self.intent.created_utc_ns != self.created_ns
            or self.intent.order_kind is not (OrderKind.LIMIT if limit else OrderKind.MARKET)
            or self.intent.entry_price != (self.plan.target.price if limit else None)
        ):
            raise ValueError("the actual TP financial intent and original planner command differ")


type ManagementCommand = ManagementRequest | TakeProfitRequest
