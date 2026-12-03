"""The normal-entry management command shared by Core and L0 consumers.

This is the same validated DATA previously defined in positions.manager. Its
original Core horizon, SYSTEM provenance and trigger cursor grant no authority
without the actual execution owner's checks.
"""

from dataclasses import dataclass, replace
from typing import Annotated

from pydantic import Field

from trader_domain.manage_vocab import INTENT_ACTION_OF, ManageStep
from trader_domain.management_horizon import ManagementOperationHorizonV1
from trader_domain.risk_intent import MAX_REF_CHARS, TradeIntent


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
