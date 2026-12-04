"""Explicit immutable matching inputs (P5 E10/AMEND4; MV20 data seam).

No production venue profile is selected here. A caller supplies every filter,
fee, capability, contract conversion and labelled liquidation table. MV20 owns
production profiles; the pure simulator never infers them from a symbol.
"""

from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    field_validator,
    model_validator,
)

from trader_domain.contract_family import ContractFamily, QuantityUnit, quantity_unit_of
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT
from trader_domain.paper_queue import QueuePolicy
from trader_domain.risk_inputs import (
    BracketSource,
    BracketTable,
    segment_families,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import Text, VenueCapabilities
from trader_domain.venues import InstrumentKey


def _bounded_native(value: Decimal) -> Decimal:
    if (
        type(value) is not Decimal
        or len(value.as_tuple().digits) > DECIMAL_MAX_DIGITS
        or (value and abs(value.adjusted()) > DECIMAL_MAX_EXPONENT)
    ):
        raise ValueError("a native Decimal inside the supported financial range is required")
    return value


Number = Annotated[
    Decimal, Field(strict=True, allow_inf_nan=False), AfterValidator(_bounded_native)
]
Positive = Annotated[Number, Field(gt=0)]
Nonnegative = Annotated[Number, Field(ge=0)]
Rate = Annotated[Number, Field(gt=-1, lt=1)]


def _absent_market_filter(value: object) -> bool:
    return value is None


class ExternalMatchPolicy(BaseModel):
    """Original T0/T1 matcher selection; this carries no matching or money authority."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    tier: Literal["T0", "T1"]
    profile: Literal["BASE", "STRESS"]


class VenueProfile(BaseModel):
    """All facts needed by one instrument; no business setting has a default."""

    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, revalidate_instances="always"
    )

    profile_id: Text
    key: InstrumentKey
    family: ContractFamily
    qty_unit: QuantityUnit
    contract_value: Positive
    margin_asset: Text
    commission_asset: Text
    quantity_step: Positive
    minimum_quantity: Positive
    maximum_quantity: Positive
    market_quantity_step: Positive | None = Field(default=None, exclude_if=_absent_market_filter)
    market_minimum_quantity: Positive | None = Field(default=None, exclude_if=_absent_market_filter)
    market_maximum_quantity: Positive | None = Field(default=None, exclude_if=_absent_market_filter)
    price_tick: Positive
    minimum_notional: Nonnegative
    percent_price_down: Positive
    percent_price_up: Positive
    trigger_protect: Nonnegative
    market_take_bound: Annotated[Number, Field(gt=0, lt=1)]
    maker_fee: Rate
    taker_fee: Rate
    liquidation_fee: Annotated[Number, Field(ge=0, lt=1)]
    fee_source: Text
    funding_source: Text
    liquidation_model: Literal["SYNTHETIC_PAPER_ISOLATED"]
    brackets: BracketTable
    capabilities: VenueCapabilities
    latency_ns: Annotated[StrictInt, Field(ge=0)]
    maker_queue: QueuePolicy | None = Field(default=None, exclude_if=_absent_market_filter)
    external_match: ExternalMatchPolicy | None = Field(
        default=None, exclude_if=_absent_market_filter
    )

    @field_validator("key")
    @classmethod
    def _native_key(cls, value: InstrumentKey) -> InstrumentKey:
        if type(value) is not InstrumentKey:
            raise ValueError("profile requires the exact native instrument key")
        return InstrumentKey(value.segment, value.symbol)

    @model_validator(mode="after")
    def _market_filters(self) -> Self:
        """Legacy synthetic profiles omit these facts; native producers supply all three."""
        minimum = self.market_minimum_quantity
        maximum = self.market_maximum_quantity
        step = self.market_quantity_step
        if minimum is None and maximum is None and step is None:
            return self
        if minimum is None or maximum is None or step is None:
            raise ValueError("market quantity filters must be supplied together")
        if minimum > maximum:
            raise ValueError("market quantity bounds are ordered")
        if self.qty_unit is QuantityUnit.CONTRACT_INVERSE and step != step.to_integral_value():
            raise ValueError("inverse market steps are integer contracts")
        return self

    @model_validator(mode="after")
    def _matching_mode(self) -> Self:
        if self.external_match is not None and (
            self.maker_queue is not None
            or self.capabilities.scope.book not in {RiskBook.SIMULATION, RiskBook.BACKTEST}
        ):
            raise ValueError("external T0/T1 matching is isolated from PAPER and the T2 queue")
        return self

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.maker_queue is not None and self.maker_queue.quantity_step != self.quantity_step:
            raise ValueError("maker queue must use the original instrument quantity step")
        if self.family is ContractFamily.UNKNOWN or self.family not in segment_families(
            self.key.segment
        ):
            raise ValueError("matching needs an explicit known contract family")
        if self.qty_unit is not quantity_unit_of(self.key.segment):
            raise ValueError("quantity unit must match the listing segment")
        if self.qty_unit is QuantityUnit.BASE and self.contract_value != 1:
            raise ValueError("a base-unit quantity has contract conversion one")
        if (
            self.qty_unit is QuantityUnit.CONTRACT_INVERSE
            and self.quantity_step != self.quantity_step.to_integral_value()
        ):
            raise ValueError("inverse contract steps are integer contracts")
        if self.minimum_quantity > self.maximum_quantity:
            raise ValueError("quantity bounds are ordered")
        if not self.percent_price_down <= 1 <= self.percent_price_up:
            raise ValueError("percent-price bounds straddle mark")
        if (
            self.brackets.key != self.key
            or self.brackets.source is not BracketSource.SYNTHETIC_PAPER
        ):
            raise ValueError("E10 liquidation uses the instrument's labelled synthetic table")
        if self.capabilities.scope.segment is not self.key.segment:
            raise ValueError("capabilities must name this listing segment")
        if self.capabilities.qty_unit is not self.qty_unit:
            raise ValueError("quantity capability must be explicitly supplied")
        if self.margin_asset != self.commission_asset:
            raise ValueError("this isolated model settles fees in its margin asset")
        return self
