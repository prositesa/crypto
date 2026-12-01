"""Position-centred management DATA, distinct from a lost entry intent.

The native Core producer issues the operation horizon once, before its first I/O.
Its UTC readings belong to the Core call clock; exchange observation times remain
in the original management pack. Missing historical horizons grant no send authority.
Risk, Store and the native execution owner still perform their own current checks.
"""

from __future__ import annotations

from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StrictStr, model_validator

from trader_domain.brain_ids import RequestId, Sha256Hex
from trader_domain.brain_management import ManagementScopeV1
from trader_domain.canonical_json import content_id
from trader_domain.manage_review import ReviewV2Action, ReviewV2Position
from trader_domain.management_horizon import ManagementOperationHorizonV1
from trader_domain.recovered_primary import RecoveredAccountPosition
from trader_domain.risk_intent import RiskBook

__all__ = ("ManagementOperationHorizonV1", "RecoveredManagementRequest")

_DELIVERY_PATTERN = r"^rvd_[0-9A-HJKMNP-TV-Z]{26}$"


class RecoveredManagementRequest(BaseModel):
    """One actual recovered position and a journal-bound review directive.

    No strategy id, entry intent, PRIMARY row, original stop or original R is
    supplied or inferred. The optional horizon is absent for historical records;
    those records remain readable DATA, without permission to execute an action.
    """

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", hide_input_in_errors=True)

    position: RecoveredAccountPosition
    action: ReviewV2Position
    scope: ManagementScopeV1
    delivery_ref: Annotated[StrictStr, Field(pattern=_DELIVERY_PATTERN)]
    request_id: RequestId
    request_record_hash: Sha256Hex
    dispatch_record_hash: Sha256Hex
    invocation_record_hash: Sha256Hex
    result_record_hash: Sha256Hex
    horizon: ManagementOperationHorizonV1 | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def _bound_position(self) -> Self:
        position, action = self.position, self.action
        versions = {row.trade_ref: row.state_ver for row in self.scope.positions}
        if (
            position.retired
            or position.position.scope.book not in {RiskBook.LIVE, RiskBook.PAPER}
            or (action.trade_ref, action.state_ver) != (position.trade_ref, position.state_ver)
            or versions.get(position.trade_ref) != position.state_ver
            or action.action is ReviewV2Action.SET_TRAIL
        ):
            raise ValueError("management directive and actual open position differ")
        expected = content_id(
            "rvd_",
            {
                "request_record_hash": self.request_record_hash,
                "result_record_hash": self.result_record_hash,
            },
        )
        if self.delivery_ref != expected:
            raise ValueError("management delivery and original records differ")
        horizon = self.horizon
        if horizon is not None and (
            horizon.original_request_ref != self.scope.original_request_ref
            or horizon.deadline_utc_ns != self.scope.deadline_utc_ns
        ):
            raise ValueError("management horizon and original request differ")
        return self

    @property
    def intent_id(self) -> str:
        """Stable management identity; it never asserts the existence of an entry intent."""
        action = self.action
        return content_id(
            "ti_",
            {
                "kind": "RECOVERED_MANAGEMENT",
                "delivery_ref": self.delivery_ref,
                "review_id": self.scope.review_id,
                "trade_ref": action.trade_ref,
                "state_ver": action.state_ver,
                "action": action.action.value,
                "reduce_fraction": action.reduce_fraction,
                "stop_price": action.stop_price,
                "reason": action.reason.value,
                "data_used": action.data_used,
            },
        )

    @property
    def book(self) -> RiskBook:
        return self.position.position.scope.book
