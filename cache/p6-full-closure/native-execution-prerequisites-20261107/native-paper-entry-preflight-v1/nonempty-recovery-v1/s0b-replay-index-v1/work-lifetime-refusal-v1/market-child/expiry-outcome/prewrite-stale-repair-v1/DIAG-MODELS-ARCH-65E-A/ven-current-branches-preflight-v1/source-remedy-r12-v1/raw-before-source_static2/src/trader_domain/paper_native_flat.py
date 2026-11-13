"""Native PAPER flat-pool DATA; neither funding nor a dispatch permission.

The positive wallet reference is the existing financial kernel's subtraction
base. Only the pool contributes seed cash. A flat instrument starts with no
posted allocation and no selected leverage; the Core's divisor of one is an
internal representation until an original settings action selects leverage.
"""

from types import FunctionType
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey, VenueId
from trader_domain.venues import _NATIVE_SEGMENT_SUPPLIER, _native_segment_operations

Positive = Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]
Nonnegative = Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]


class NativeFlatCapital(BaseModel):
    """Per-key accounting reference, with no per-key funded allocation."""

    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, revalidate_instances="always"
    )

    kind: Literal["NATIVE_FLAT_POOL_V1"]
    key: InstrumentKey
    wallet: Positive

    @property
    def isolated_collateral(self) -> Decimal:
        return Decimal(0)

    @property
    def leverage(self) -> int:
        """Unselected arithmetic divisor, never the public symbol setting."""
        return 1


class NativeFlatInstrumentGenesis(BaseModel):
    """A declared native instrument sharing its pool's bookkeeping base."""

    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, revalidate_instances="always"
    )

    kind: Literal["NATIVE_FLAT_POOL_V1"]
    profile: VenueProfile
    initial_wallet: Positive

    @model_validator(mode="after")
    def paper_only(self) -> Self:
        if (
            self.profile.capabilities.scope.book is not RiskBook.PAPER
            or self.profile.capabilities.scope.venue_id is not VenueId.BINANCE
        ):
            raise ValueError("native flat initialization supports funded Binance USD-M/USDT only")
        def original_segment_operations() -> tuple[FunctionType, FunctionType]:
            segment_role = _NATIVE_SEGMENT_SUPPLIER
            segment_size = 7
            if type(segment_role) is not tuple or len(segment_role) != segment_size:
                raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
            segment_current = segment_role[0]
            if (
                type(segment_current) is not FunctionType
                or _native_segment_operations is not segment_current
                or segment_current.__code__ is not segment_role[1]
                or segment_current.__globals__ is not segment_role[2]
                or segment_current.__closure__ is not segment_role[3]
                or segment_current.__defaults__ is not segment_role[5]
                or segment_current.__kwdefaults__ is not segment_role[6]
                or len(segment_current.__closure__ or ()) != len(segment_role[4])
                or any(cell.cell_contents is not value for cell, value in zip(segment_current.__closure__ or (), segment_role[4], strict=True))
            ):
                raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
            try:
                guard_operation, model_operation = segment_current()
            except ValueError as refusal:
                raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED") from refusal
            if type(guard_operation) is not FunctionType or type(model_operation) is not FunctionType:
                raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
            return guard_operation, model_operation
        require_binance_segment, _ = original_segment_operations()
        try:
            require_binance_segment(self.profile.key.segment)
        except ValueError:
            raise ValueError('native flat initialization supports funded Binance USD-M/USDT only') from None
        if (
            self.profile.key.segment is not ContractVenue.USD_M
            or self.profile.margin_asset != "USDT"
            or self.profile.commission_asset != "USDT"
        ):
            raise ValueError("native flat initialization supports funded Binance USD-M/USDT only")
        return self

    @property
    def isolated_collateral(self) -> Decimal:
        return Decimal(0)

    @property
    def leverage(self) -> int:
        return 1


class NativePaperAllocation(BaseModel):
    """Persisted selected setting and executed principal, never an approval."""

    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, revalidate_instances="always"
    )

    kind: Literal["NATIVE_FLAT_POOL_V1"]
    selected_leverage: Annotated[StrictInt, Field(ge=1)] | None
    principal: Nonnegative

    @model_validator(mode="after")
    def selected_before_posted(self) -> Self:
        if self.selected_leverage is None and self.principal != 0:
            raise ValueError("unselected native leverage cannot have posted principal")
        return self


def pristine_native_allocation() -> NativePaperAllocation:
    return NativePaperAllocation(
        kind="NATIVE_FLAT_POOL_V1", selected_leverage=None, principal=Decimal(0)
    )


def absent_native_allocation(value: object) -> bool:
    """Preserve every legacy wire field when the native variant is absent."""
    return value is None
