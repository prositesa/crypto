"""Closed ordinary TP semantics saved in the original SYSTEM TX1.

These are immutable request facts. They grant no Core, Risk, Guard or venue
permission and do not turn an ACK or a request ordinal into a completed target.
"""

from dataclasses import replace
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.guard_wire import WriteRequest, decode
from trader_domain.manage_vocab import TakeProfitKind, TpSlice
from trader_domain.management_command import TakeProfitRequest
from trader_domain.risk_intent import RiskBook


class TakeProfitBindingV2(BaseModel):
    """The actual original Core command and its exact native SYSTEM request."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid", hide_input_in_errors=True)

    v: Literal[2] = 2
    key: DispatchKey
    request_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    command: TakeProfitRequest
    price_parameter: Literal["price", "triggerPrice"]

    @field_validator("v", mode="before")
    @classmethod
    def _native_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("the native TP binding version is required")
        return value

    @property
    def target(self) -> TpSlice:
        return self.command.plan.target

    @property
    def prior_through(self) -> int:
        return self.command.plan.prior_through

    def bind(self, record: DispatchRecord) -> TpSlice:
        wire = decode(WriteRequest, record.canonical_request)
        command = self.command
        parameter = "price" if command.kind is TakeProfitKind.REDUCE_ONLY_LIMIT else "triggerPrice"
        if (
            self.key != record.key
            or self.request_hash != record.request_hash
            or record.key.purpose is not DispatchPurpose.PROTECT_TP
            or record.key.intent_id != command.intent.intent_id
            or record.quantity != command.plan.target.quantity
            or record.trade_id != command.intent.trade_ref
            or record.scope.book is not RiskBook.PAPER
            or command.intent.book is not RiskBook.PAPER
            or record.instrument != command.intent.instrument_key
            or record.safety_exit
            or not record.reduce_only
            or self.price_parameter != parameter
            or wire.params.get(parameter) is None
            or Decimal(wire.params[parameter]) != command.plan.target.price
        ):
            raise ValueError("the original ordinary TP command and native request differ")
        return replace(command.plan.target)
