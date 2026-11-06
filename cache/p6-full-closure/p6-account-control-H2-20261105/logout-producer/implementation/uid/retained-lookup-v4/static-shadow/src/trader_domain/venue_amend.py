"""Version-1 durable amendment DATA; neither a dispatch capability nor authority.

The actual Store producer binds its existing observed row/revision and audit
sequence to one full native request. This does not assert vendor uniqueness,
current exchange truth, receipt of a write, or permission to retry one.
"""

from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, model_validator

from trader_domain.exec_ids import OWN_CLIENT_ID_RE, DispatchPurpose
from trader_domain.exec_machine import EvidenceSource, OrderState
from trader_domain.guard_wire import GateEnvelope
from trader_domain.risk_records import content_hash
from trader_domain.venue_models import (
    AmendRequest,
    Nonnegative,
    OrderSide,
    OrderStore,
    OrderType,
    Positive,
    Text,
    VenueScope,
)
from trader_domain.venues import InstrumentKey

Count = Annotated[StrictInt, Field(gt=0, le=9223372036854775807)]
Digest = Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]


def _fields(value: object, kind: type[BaseModel]) -> dict[str, object]:
    if type(value) is not kind or not isinstance(value, BaseModel):
        raise ValueError("AMEND_NATIVE_KIND_REQUIRED")
    if (
        set(vars(value)) != set(kind.model_fields)
        or value.__pydantic_extra__ is not None
        or value.__pydantic_private__ is not None
        or type(value.__pydantic_fields_set__) is not set
        or value.__pydantic_fields_set__ != set(kind.model_fields)
    ):
        raise ValueError("AMEND_NATIVE_FIELDS_REQUIRED")
    return dict(vars(value))


def native_request(value: object) -> AmendRequest:
    values = _fields(value, AmendRequest)
    values["scope"] = VenueScope.model_validate(_fields(values["scope"], VenueScope), strict=True)
    if values["envelope"] is not None and type(values["envelope"]) is not GateEnvelope:
        raise ValueError("AMEND_NATIVE_ENVELOPE_REQUIRED")
    # The existing request validators freshly copy native key/dispatch/envelope.
    # Python validation precedes canonicalization: unchecked bool/money text is not repaired.
    return AmendRequest.model_validate(values, strict=True)


def request_hash(value: object) -> str:
    return content_hash(native_request(value))


class DurableAmendContext(BaseModel):
    """Stored normal-entry facts and persistent modifyId bound to a request id/body."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    v: Annotated[StrictInt, Field(ge=1, le=1)]
    request_id: Annotated[StrictStr, Field(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")]
    request_sha256: Digest
    modify_id: Count
    order_revision: Count
    scope: VenueScope
    key: InstrumentKey
    client_id: Text
    order_id: Text
    side: OrderSide
    kind: OrderStore
    order_type: OrderType
    purpose: DispatchPurpose
    state: OrderState
    source: EvidenceSource
    quantity: Positive
    price: Positive
    cumulative_quantity: Nonnegative
    reduce_only: StrictBool

    @model_validator(mode="after")
    def _normal_entry_only(self) -> Self:
        if (
            self.key.segment is not self.scope.segment
            or OWN_CLIENT_ID_RE.fullmatch(self.client_id) is None
            or self.side not in {OrderSide.BUY, OrderSide.SELL}
            or self.kind is not OrderStore.ORDER
            or self.order_type is not OrderType.LIMIT
            or self.purpose is not DispatchPurpose.PRIMARY
            or self.state not in {OrderState.ACKED, OrderState.PARTIALLY_FILLED}
            or self.source not in {EvidenceSource.QUERY, EvidenceSource.STREAM}
            or self.reduce_only
            or self.cumulative_quantity > self.quantity
            or (self.state is OrderState.ACKED and self.cumulative_quantity != 0)
            or (
                self.state is OrderState.PARTIALLY_FILLED
                and not 0 < self.cumulative_quantity < self.quantity
            )
        ):
            raise ValueError("AMEND_NORMAL_OBSERVED_ENTRY_REQUIRED")
        return self

    def checked_for(self, proposed: AmendRequest, request_id: str) -> Self:
        checked = native_request(proposed)
        values = _fields(self, DurableAmendContext)
        values["scope"] = VenueScope.model_validate(
            _fields(values["scope"], VenueScope), strict=True
        )
        values["key"] = InstrumentKey(self.key.segment, self.key.symbol)
        current = type(self).model_validate(values, strict=True)
        if (
            current.request_id != request_id
            or current.request_sha256 != request_hash(checked)
            or current.scope != checked.scope
            or current.key != checked.key
            or (checked.client_id is not None and current.client_id != checked.client_id)
            or (checked.venue_order_id is not None and current.order_id != checked.venue_order_id)
        ):
            raise ValueError("AMEND_REQUEST_BINDING_REFUSED")
        return current
