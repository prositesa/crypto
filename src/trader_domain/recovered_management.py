"""Position-centred management DATA, distinct from a lost entry intent.

The native Core producer issues the operation horizon once, before its first I/O.
Its UTC readings belong to the Core call clock; exchange observation times remain
in the original management pack. Missing historical horizons grant no send authority.
Risk, Store and the native execution owner still perform their own current checks.
"""

from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING, Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StrictStr, model_validator

from trader_domain.brain_ids import RequestId, Sha256Hex
from trader_domain.brain_management import ManagementScopeV1
from trader_domain.canonical_json import content_id
from trader_domain.manage_eval import floor_step, minimum_remainder_exit
from trader_domain.manage_review import ReviewV2Action, ReviewV2Position
from trader_domain.manage_vocab import (
    STYLE_OF,
    ExitCategory,
    ManageAction,
    ManageFilters,
    ManageReason,
    ManageStep,
)
from trader_domain.management_horizon import ManagementOperationHorizonV1
from trader_domain.recovered_primary import RecoveredAccountPosition
from trader_domain.review_admissibility import review_action_refusal
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from trader_domain.risk_inputs import InstrumentRiskSpec

__all__ = (
    "ManagementOperationHorizonV1",
    "RecoveredManagementRequest",
    "management_filters_from_spec",
    "normalize_recovered_review",
)

_DELIVERY_PATTERN = r"^rvd_[0-9A-HJKMNP-TV-Z]{26}$"


def management_filters_from_spec(spec: InstrumentRiskSpec) -> ManageFilters:
    """Use the actual MARKET filters, without entry risk or an unknown-spec default.

    InstrumentRiskSpec's segment rules permit a None min_notional only for a
    known absent rule. ManageFilters represents that absence by disabled zero.
    A missing InstrumentRiskSpec is unknown and must not call this constructor.
    """
    return ManageFilters(
        tick=spec.tick,
        step=spec.market_step,
        min_qty=spec.market_min_qty,
        min_notional=Decimal(0) if spec.min_notional is None else spec.min_notional,
        contract_size=spec.contract_size,
    )


def normalize_recovered_review(
    position: RecoveredAccountPosition,
    advice: ReviewV2Position,
    filters: ManageFilters | None,
    *,
    mark: Decimal | None,
) -> ManageStep | None:
    """Apply the actual shared review/dust policy before Risk, with no entry R.

    The original ReviewV2Position stays unchanged. Only THESIS_INVALIDATED stop
    advice can be decided without original MFE/R/code-ceiling facts. A result of
    None is HOLD/unknown, never a fabricated profile or an executable approval.
    """
    if (advice.trade_ref, advice.state_ver) != (position.trade_ref, position.state_ver):
        raise ValueError("review normalization requires the actual position version")
    if position.retired or advice.action not in {
        ReviewV2Action.CLOSE,
        ReviewV2Action.REDUCE,
        ReviewV2Action.TIGHTEN_STOP,
    }:
        return None
    action = ManageAction(advice.action.value)
    if review_action_refusal(action, advice.reason) is not None:
        return None
    quantity = position.position.signed_quantity.copy_abs()
    stop = None
    reason = ManageReason.REVIEW_INVALIDATED
    if action is ManageAction.REDUCE:
        share = advice.reduce_fraction
        if share is None or mark is None or filters is None:
            return None
        rounded = floor_step(Fraction(share) * Fraction(quantity), Fraction(filters.step))
        action, quantity = minimum_remainder_exit(
            filters, Fraction(quantity), rounded, Fraction(mark)
        )
    elif action is ManageAction.TIGHTEN_STOP:
        stop, current = advice.stop_price, position.stop_price
        sign = 1 if position.position.signed_quantity > 0 else -1
        if (
            advice.reason is not ExitCategory.THESIS_INVALIDATED
            or stop is None
            or current is None
            or mark is None
            or filters is None
            or sign * (Fraction(stop) - Fraction(current)) <= 0
            or sign * (Fraction(mark) - Fraction(stop)) <= 0
            or Fraction(stop) % Fraction(filters.tick) != 0
        ):
            return None
        reason = ManageReason.REVIEW_TIGHTEN
    return ManageStep(
        action=action,
        reason=reason,
        category=advice.reason,
        style=STYLE_OF[action],
        stop=stop,
        quantity=quantity,
        activate_price=None,
        callback_rate=None,
    )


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
    final_command: ManageStep | None = Field(default=None, exclude_if=lambda value: value is None)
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
        command = self.final_command
        if command is not None:
            original = ManageAction(action.action.value)
            allowed = {original}
            if original is ManageAction.REDUCE:
                allowed.add(ManageAction.CLOSE)
            held = position.position.signed_quantity.copy_abs()
            if (
                command.action not in allowed
                or review_action_refusal(command.action, action.reason) is not None
                or command.category is not action.reason
                or command.quantity is None
                or not 0 < command.quantity <= held
                or (command.action is ManageAction.CLOSE and command.quantity != held)
                or (command.action is ManageAction.REDUCE and command.quantity >= held)
                or (
                    command.action is ManageAction.TIGHTEN_STOP
                    and (
                        action.reason is not ExitCategory.THESIS_INVALIDATED
                        or command.stop != action.stop_price
                        or command.quantity != held
                    )
                )
            ):
                raise ValueError("final management command differs from admissible original advice")
        return self

    @property
    def intent_id(self) -> str:
        """Stable management identity; it never asserts the existence of an entry intent."""
        action = self.action
        body: dict[str, object] = {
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
        }
        if self.final_command is not None:
            body.update(self.model_dump(mode="python", include={"final_command"}))
        return content_id("ti_", body)

    @property
    def book(self) -> RiskBook:
        return self.position.position.scope.book
