"""Immutable DATA copied from the original entry risk calculation.

No operand here is a grant, a reconstructed historical value or a new sizing
calculation. The surrounding verdict/approval/record binds the original intent,
inputs, derived statistics and policy. Missing durable Kelly references stay
missing; an actual kernel-start branch is distinct from a stored bucket.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr

from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import SizingBasis
from trader_domain.risk_records import ExactDecimal
from trader_domain.risk_sizing import KellyPhase

_Share = Annotated[ExactDecimal, Field(ge=0, le=1)]
_NonnegativeInt = Annotated[StrictInt, Field(ge=0)]


class _TraceData(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class UsedKellyState(_TraceData):
    """The exact state selected by _risk_fraction, including its actual origin."""

    source: Literal["STORED_BUCKET", "KERNEL_START"]
    phase: KellyPhase
    cap: _Share
    trades: _NonnegativeInt
    last_step_utc_ns: _NonnegativeInt
    state_ref: StrictStr | None = None


class UsedRiskMultiplier(_TraceData):
    """One applied multiplier in the original ordered product."""

    name: StrictStr
    value: _Share


class UsedRiskTrace(_TraceData):
    """Used request/caps/product/result, before later quantity and portfolio caps."""

    schema_version: Literal[1] = 1
    strategy_version_id: StrictStr
    requested_sizing_basis: SizingBasis
    requested_sizing_value: _Share
    requested_risk_fraction: _Share
    kelly: UsedKellyState
    kelly_cap: _Share
    per_trade_cap: _Share
    reentry_cap: _Share | None
    multipliers: tuple[UsedRiskMultiplier, ...]
    brake: _Share
    effective_risk_fraction: _Share
    binding_constraint: RiskCode | None
